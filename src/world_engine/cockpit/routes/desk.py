"""The desk's routes: the thread of one day, its comments, the answers to its questions, its proposals and its unnamed people (TICKET-0133, C1, N1, O1, P1).

Sandbox only: every route refuses first (403), before any read. Reading a
comment calls the models in the request; the comment is committed before,
so a page reload loses nothing. The day must be the active world's, and
awaiting « Satisfaite » for anything that writes.
"""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session, select

from ...atelier_reads import day_state, passages
from ...db import get_session
from ...desk_agent import DeskStop, propose_character, run_comment
from ...desk_day import DeskDay, desk_day, germ_name, open_germs
from ...desk_kinds import DESK_KINDS
from ...desk_questions import MANY_STEPS
from ...desk_reads import comment_dict, corrected_passages, corrected_text, proposal_dict, thread, undecided
from ...journal_db import get_journal
from ...models import Batch, PassPlay, ProposedMutation
from ...models.journal import DeskComment, DeskDecision, DeskOption, DeskProposal
from ...sandbox import SANDBOX_ONLY_MESSAGE, SandboxOnly, require_sandbox
from ...writes import journal as _journal
from ..desk_apply import DeskRefused, accept, refuse
from .day_runs import _active_world_day

DAY_CLOSED = "Cette journée n'est plus à corriger."
COMMENT_NOT_FOUND = "Commentaire introuvable."
PROPOSAL_NOT_FOUND = "Proposition introuvable."
OLD_VERSION = "La journée a été rejouée depuis : ceci appartient à son ancienne version."
GERM_NOT_FOUND = "Cette personne de la journée a déjà été traitée."


def _sandbox_only() -> None:
    try:
        require_sandbox()
    except SandboxOnly as exc:
        raise HTTPException(status_code=403, detail=SANDBOX_ONLY_MESSAGE) from exc


router = APIRouter(dependencies=[Depends(_sandbox_only)])


def _open_day(batch_id: str, db: Session) -> PassPlay:
    pass_play = _active_world_day(batch_id, db)
    if day_state(pass_play) != "a_lire":
        raise HTTPException(status_code=409, detail=DAY_CLOSED)
    return pass_play


def _germ_dict(db: Session, jdb: Session, batch_id: str, mutation: ProposedMutation) -> dict:
    from .creator import germ_candidates

    made = [p for p in jdb.exec(select(DeskProposal).where(
        DeskProposal.batch_ref == batch_id, DeskProposal.kind == "personnage_creer",
        DeskProposal.status == "proposed").order_by(DeskProposal.created_at)).all()
        if p.payload.get("mutation_id") == mutation.id]
    payload = mutation.payload if isinstance(mutation.payload, dict) else {}
    return {
        "mutation_id": mutation.id, "name": germ_name(mutation), "sentence": payload.get("source_sentence"),
        "candidates": [{"entity_id": c["entity_id"], "name": c["name"], "reason": c["reason"]}
                       for c in germ_candidates(db, mutation)],
        "proposal": proposal_dict(made[-1]) if made else None,
    }


@router.get("/api/desk/sortes")
def kinds() -> dict:
    """The closed list, as the page's note shows it (N1)."""
    return {"kinds": [{"key": k.key, "label": k.label, "example": k.example} for k in DESK_KINDS]}


@router.get("/api/desk/jour/{batch_id}")
def day_desk(batch_id: str, db: Session = Depends(get_session), jdb: Session = Depends(get_journal)) -> dict:
    pass_play = _active_world_day(batch_id, db)
    batch, state = db.get(Batch, batch_id), day_state(pass_play)
    shown = corrected_passages(jdb, batch_id, passages(batch.final_result)) if state in ("a_lire", "publiee") else []
    editable = state == "a_lire"
    return {
        "batch_id": batch_id, "editable": editable, "passages": shown, "corrected_text": corrected_text(shown),
        "comments": thread(jdb, batch_id), "undecided": undecided(jdb, batch_id),
        "germs": [_germ_dict(db, jdb, batch_id, m) for m in open_germs(db, pass_play.id)] if editable else [],
    }


class CommentBody(BaseModel):
    batch_id: str
    text: str
    passage_number: Optional[int] = None


def _draft(db: Session):
    """The creator's character generator, goals included (writes nothing)."""
    from .creator import _generate_draft_with_l1

    return lambda brief: _generate_draft_with_l1("character", brief, db)


def _read(db: Session, jdb: Session, comment: DeskComment, day: DeskDay) -> dict:
    run_comment(db, jdb, comment, day, _draft(db))
    return comment_dict(jdb, comment)


@router.post("/api/desk/commentaires")
def add_comment(body: CommentBody, db: Session = Depends(get_session), jdb: Session = Depends(get_journal)) -> dict:
    day = desk_day(db, jdb, _open_day(body.batch_id, db))
    text = day.passage(body.passage_number)
    if body.passage_number is not None and text is None:
        raise HTTPException(status_code=422, detail="Ce passage n'existe pas.")
    try:
        comment = _journal.write_comment(
            jdb, world_ref=day.world_id, world_name=day.world_name, character_ref=day.character_id,
            character_name=day.character_name, batch_ref=day.batch_id, day_number=day.day_number, body=body.text,
            passage_number=body.passage_number, passage_text=text)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    jdb.commit()
    return _read(db, jdb, comment, day)


def _current(row: DeskComment | DeskProposal, jdb: Session) -> None:
    """G1 (TICKET-0134): a replaced version is read, never answered."""
    if row.generation != _journal.current_generation(jdb, row.batch_ref):
        raise HTTPException(status_code=409, detail=OLD_VERSION)


def _comment(comment_id: str, status: str, db: Session, jdb: Session) -> tuple[DeskComment, DeskDay]:
    comment = jdb.get(DeskComment, comment_id)
    if comment is None:
        raise HTTPException(status_code=404, detail=COMMENT_NOT_FOUND)
    day = desk_day(db, jdb, _open_day(comment.batch_ref, db))
    _current(comment, jdb)
    if comment.status != status:
        raise HTTPException(status_code=409, detail="Ce commentaire n'attend pas cela.")
    return comment, day


class AnswerBody(BaseModel):
    option_id: Optional[str] = None
    option_ids: list[str] = []  # for a step that takes several (TICKET-0137)


@router.post("/api/desk/commentaires/{comment_id}/repondre")
def answer(comment_id: str, body: AnswerBody, db: Session = Depends(get_session),
           jdb: Session = Depends(get_journal)) -> dict:
    """O1: the creator's answer to the step the model doubted."""
    comment, day = _comment(comment_id, "question", db, jdb)
    options = [jdb.get(DeskOption, i) for i in dict.fromkeys(body.option_ids or [body.option_id or ""])]
    decision = jdb.get(DeskDecision, options[0].decision_id) if options[0] is not None else None
    if decision is None or decision.comment_id != comment.id or decision.key is not None \
            or any(o is None or o.decision_id != decision.id for o in options) \
            or (len(options) > 1 and decision.step not in MANY_STEPS):
        raise HTTPException(status_code=422, detail="Cette réponse ne correspond pas à la question.")
    if decision.step in MANY_STEPS:
        _journal.answer_many(jdb, decision, options)
    else:
        _journal.answer_decision(jdb, decision, options[0])
    _journal.set_comment_status(jdb, comment, "thinking")
    jdb.commit()
    return _read(db, jdb, comment, day)


@router.post("/api/desk/commentaires/{comment_id}/relancer")
def retry(comment_id: str, db: Session = Depends(get_session), jdb: Session = Depends(get_journal)) -> dict:
    """A failed comment is read again from nothing; what it had proposed
    and she had not answered is closed."""
    comment, day = _comment(comment_id, "failed", db, jdb)
    for proposal in jdb.exec(select(DeskProposal).where(
            DeskProposal.comment_id == comment.id, DeskProposal.status == "proposed")).all():
        _journal.set_proposal_status(jdb, proposal, "refused", error="Remplacée par la relance.")
    _journal.forget_decisions(jdb, comment.id)
    _journal.set_comment_status(jdb, comment, "thinking")
    jdb.commit()
    return _read(db, jdb, comment, day)


def _proposal(proposal_id: str, db: Session, jdb: Session) -> tuple[DeskProposal, str]:
    proposal = jdb.get(DeskProposal, proposal_id)
    if proposal is None:
        raise HTTPException(status_code=404, detail=PROPOSAL_NOT_FOUND)
    _open_day(proposal.batch_ref, db)
    _current(proposal, jdb)
    return proposal, proposal.world_ref


@router.post("/api/desk/propositions/{proposal_id}/accepter")
def accept_one(proposal_id: str, db: Session = Depends(get_session), jdb: Session = Depends(get_journal)) -> dict:
    proposal, world_id = _proposal(proposal_id, db, jdb)
    try:
        accept(db, jdb, proposal, world_id)
    except DeskRefused as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return proposal_dict(proposal)


@router.post("/api/desk/propositions/{proposal_id}/refuser")
def refuse_one(proposal_id: str, db: Session = Depends(get_session), jdb: Session = Depends(get_journal)) -> dict:
    proposal, _world = _proposal(proposal_id, db, jdb)
    try:
        refuse(jdb, proposal)
    except DeskRefused as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return proposal_dict(proposal)


@router.post("/api/desk/commentaires/{comment_id}/tout-accepter")
def accept_all(comment_id: str, db: Session = Depends(get_session), jdb: Session = Depends(get_journal)) -> dict:
    """Every open proposal of the comment, in order; one refusal does not
    stop the next, and stays written on its proposal."""
    comment, _day = _comment(comment_id, "ready", db, jdb)
    for proposal in jdb.exec(select(DeskProposal).where(
            DeskProposal.comment_id == comment.id, DeskProposal.status == "proposed")
            .order_by(DeskProposal.created_at, DeskProposal.id)).all():
        try:
            accept(db, jdb, proposal, proposal.world_ref)
        except DeskRefused:
            continue
    return comment_dict(jdb, comment)


def _germ(batch_id: str, mutation_id: str, db: Session) -> tuple[PassPlay, ProposedMutation]:
    pass_play = _open_day(batch_id, db)
    mutation = next((m for m in open_germs(db, pass_play.id) if m.id == mutation_id), None)
    if mutation is None:
        raise HTTPException(status_code=409, detail=GERM_NOT_FOUND)
    return pass_play, mutation


@router.post("/api/desk/jour/{batch_id}/personnes/{mutation_id}/creer")
def draft_germ(batch_id: str, mutation_id: str, db: Session = Depends(get_session),
               jdb: Session = Depends(get_journal)) -> dict:
    """P1: a person the day proposed becomes a drafted fiche to accept."""
    from .creator import _compose_entity_creation_brief, _generate_draft_with_l1, germ_candidates

    pass_play, mutation = _germ(batch_id, mutation_id, db)
    payload = mutation.payload if isinstance(mutation.payload, dict) else {}
    near = tuple(c["entity_id"] for c in germ_candidates(db, mutation))
    answer_ = _generate_draft_with_l1("character", _compose_entity_creation_brief(payload, db), db, near)
    try:
        made = propose_character(jdb, desk_day(db, jdb, pass_play), answer_, mutation_id=mutation.id,
                                 location_id=payload.get("candidate_location_id"))
    except DeskStop as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    jdb.commit()
    return proposal_dict(made)


class AttachBody(BaseModel):
    entity_id: str


@router.post("/api/desk/jour/{batch_id}/personnes/{mutation_id}/rattacher")
def attach_person(batch_id: str, mutation_id: str, body: AttachBody, db: Session = Depends(get_session),
                  jdb: Session = Depends(get_journal)) -> dict:
    """The creator names the existing fiche herself: proposed and accepted
    in one click, so the journal keeps it like any other correction."""
    pass_play, mutation = _germ(batch_id, mutation_id, db)
    name = next((c["name"] for c in _germ_dict(db, jdb, batch_id, mutation)["candidates"]
                 if c["entity_id"] == body.entity_id), None)
    if name is None:
        raise HTTPException(status_code=422, detail="Cette fiche n'est pas proposée pour cette personne.")
    germ, day = germ_name(mutation), desk_day(db, jdb, pass_play)
    made = _journal.write_proposal(
        jdb, world_ref=day.world_id, batch_ref=batch_id, kind="personnage_rattacher", title=f"« {germ} » est {name}",
        payload={"mutation_id": mutation.id, "entity_id": body.entity_id}, before_text=germ, after_text=name)
    jdb.commit()
    try:
        accept(db, jdb, made, day.world_id)
    except DeskRefused as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return proposal_dict(made)


@router.post("/api/desk/jour/{batch_id}/personnes/{mutation_id}/ecarter")
def drop_person(batch_id: str, mutation_id: str, db: Session = Depends(get_session)) -> dict:
    """No fiche for this person: the day's proposal is rejected."""
    from .mutations import RejectBody, reject_mutation

    _pass_play, mutation = _germ(batch_id, mutation_id, db)
    reject_mutation(mutation.id, RejectBody(creator_notes="écartée au guichet"), db)
    return {"ok": True}

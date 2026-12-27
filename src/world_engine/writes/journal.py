"""The writers of the desk journal (TICKET-0133, J1): every row of `models/journal.py` is written here, and nowhere else.

Commit-free: the caller owns the commit. No canon, no world table. The
closed vocabularies are re-checked here as `ValueError` before the CHECK.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Optional

from sqlalchemy import func
from sqlmodel import Session, select

from ..models.journal import (
    CARD_NATURES, CARD_STATUSES, COMMENT_STATUSES, DECIDED_BY, PROPOSAL_KINDS, PROPOSAL_STATUSES, RUN_MODES,
    DeskCard, DeskComment, DeskDecision, DeskOption, DeskProposal, DeskRemoval, DeskRun,
)

MAX_COMMENT_CHARS = 2000
EMPTY_COMMENT = "Le commentaire est vide."
TOO_LONG = f"Le commentaire dépasse {MAX_COMMENT_CHARS} caractères."


def _one_of(value: str, allowed: tuple[str, ...], what: str) -> str:
    if value not in allowed:
        raise ValueError(f"desk journal: unknown {what} {value!r}")
    return value


def current_generation(jdb: Session, batch_ref: str) -> int:
    """The day's current version: 1 until it is replayed."""
    return jdb.exec(select(func.max(DeskRun.generation)).where(DeskRun.batch_ref == batch_ref)).one() or 1


def write_comment(
    jdb: Session, *, world_ref: str, world_name: str, character_ref: str, character_name: str, batch_ref: str,
    day_number: int, body: str, passage_number: Optional[int] = None, passage_text: Optional[str] = None,
) -> DeskComment:
    cleaned = (body or "").strip()
    if not cleaned:
        raise ValueError(EMPTY_COMMENT)
    if len(cleaned) > MAX_COMMENT_CHARS:
        raise ValueError(TOO_LONG)
    row = DeskComment(
        world_ref=world_ref, world_name=world_name, character_ref=character_ref, character_name=character_name,
        batch_ref=batch_ref, generation=current_generation(jdb, batch_ref), day_number=day_number, body=cleaned,
        passage_number=passage_number, passage_text=passage_text,
    )
    jdb.add(row)
    jdb.flush()
    return row


def set_comment_status(jdb: Session, comment: DeskComment, status: str, error: Optional[str] = None) -> None:
    comment.status = _one_of(status, COMMENT_STATUSES, "comment status")
    comment.error = error
    jdb.add(comment)


def write_decision(
    jdb: Session, *, comment_id: str, step: str, question: str, key: Optional[str], value: Optional[str],
    label: Optional[str], confidence: Optional[float], decided_by: Optional[str], model: Optional[str],
) -> DeskDecision:
    if decided_by is not None:
        _one_of(decided_by, DECIDED_BY, "decider")
    row = DeskDecision(comment_id=comment_id, step=step, question=question, key=key, value=value, label=label,
                       confidence=confidence, decided_by=decided_by, model=model)
    jdb.add(row)
    jdb.flush()
    return row


def write_options(jdb: Session, decision: DeskDecision, options: list[tuple[str, str, str]]) -> None:
    """`(key, value, label)` in rank order, for a decision the creator takes."""
    for rank, (key, value, label) in enumerate(options, start=1):
        option = DeskOption(decision_id=decision.id, rank=rank, key=key, value=value, label=label)
        jdb.add(option)


def answer_decision(jdb: Session, decision: DeskDecision, option: DeskOption) -> None:
    if decision.key is not None or option.decision_id != decision.id:
        raise ValueError("desk journal: this question does not await that answer")
    decision.key, decision.value, decision.label = option.key, option.value, option.label
    decision.decided_by = "nia"
    jdb.add(decision)


def _tick(jdb: Session, option: DeskOption) -> None:
    option.chosen = True
    jdb.add(option)


def answer_many(jdb: Session, decision: DeskDecision, options: list[DeskOption]) -> None:
    """The several options she ticked; the decision reads as their labels."""
    if decision.key is not None or not options or any(o.decision_id != decision.id for o in options):
        raise ValueError("desk journal: this question does not await that answer")
    ordered = sorted(options, key=lambda o: o.rank)
    for option in ordered:
        _tick(jdb, option)
    decision.key, decision.value = "plusieurs", str(len(ordered))
    decision.label, decision.decided_by = ", ".join(o.label for o in ordered), "nia"
    jdb.add(decision)


def forget_decisions(jdb: Session, comment_id: str) -> None:
    """« Relancer »: the comment is read again from nothing. Its decisions
    and options go; its proposals and cards stay."""
    for decision in jdb.exec(select(DeskDecision).where(DeskDecision.comment_id == comment_id)).all():
        for option in jdb.exec(select(DeskOption).where(DeskOption.decision_id == decision.id)).all():
            jdb.delete(option)
        jdb.flush()
        jdb.delete(decision)
    jdb.flush()


def write_proposal(
    jdb: Session, *, world_ref: str, batch_ref: str, kind: str, title: str, payload: dict[str, Any],
    comment_id: Optional[str] = None, before_text: Optional[str] = None, after_text: Optional[str] = None,
    note: Optional[str] = None, passage_number: Optional[int] = None, replay_of: Optional[str] = None,
) -> DeskProposal:
    row = DeskProposal(
        world_ref=world_ref, batch_ref=batch_ref, generation=current_generation(jdb, batch_ref), replay_of=replay_of,
        kind=_one_of(kind, PROPOSAL_KINDS, "proposal kind"), title=title, payload=payload, comment_id=comment_id, before_text=before_text, after_text=after_text, note=note,
        passage_number=passage_number,
    )
    jdb.add(row)
    jdb.flush()
    return row


def set_proposal_status(
    jdb: Session, proposal: DeskProposal, status: str, *, error: Optional[str] = None, result_ref: Optional[str] = None,
) -> None:
    proposal.status = _one_of(status, PROPOSAL_STATUSES, "proposal status")
    proposal.error = error
    if status in ("accepted", "refused"):
        proposal.decided_at = datetime.now(UTC)
        proposal.result_ref = result_ref
    jdb.add(proposal)


def write_card(
    jdb: Session, *, comment: DeskComment, nature: str, understood: str, reason: str, imagined_kind: str,
) -> DeskCard:
    row = DeskCard(
        comment_id=comment.id, nature=_one_of(nature, CARD_NATURES, "card nature"), world_name=comment.world_name,
        character_name=comment.character_name, day_number=comment.day_number, passage_text=comment.passage_text,
        request=comment.body, understood=understood, reason=reason, imagined_kind=imagined_kind,
    )
    jdb.add(row)
    jdb.flush()
    return row


def decide_card(jdb: Session, card: DeskCard, status: str, ticket_text: Optional[str] = None) -> None:
    if status == "ouverte" or card.status != "ouverte":
        raise ValueError("Cette fiche a déjà reçu une réponse.")
    card.status = _one_of(status, CARD_STATUSES, "card status")
    card.ticket_text = ticket_text
    card.decided_at = datetime.now(UTC)
    jdb.add(card)


def write_run(
    jdb: Session, *, world_ref: str, batch_ref: str, mode: str, directives: dict[str, Any], narrative: str,
) -> DeskRun:
    """A replay opens the day's next version; `narrative` is the text of the
    version it replaces, which is written too when it had no row yet."""
    generation = current_generation(jdb, batch_ref)
    replaced = jdb.exec(select(DeskRun).where(
        DeskRun.batch_ref == batch_ref, DeskRun.generation == generation)).first()
    if replaced is None:
        replaced = DeskRun(world_ref=world_ref, batch_ref=batch_ref, generation=generation, mode="initiale", directives={})
    replaced.narrative = narrative
    jdb.add(replaced)
    row = DeskRun(world_ref=world_ref, batch_ref=batch_ref, generation=generation + 1,
                  mode=_one_of(mode, RUN_MODES, "run mode"), directives=directives)
    jdb.add(row)
    jdb.flush()
    return row


def write_removal(
    jdb: Session, *, batch_ref: str, mutation_ref: str, mutation_type: str, label: str, detail: Optional[str],
    payload: Any, replay_of: Optional[str] = None,
) -> DeskRemoval:
    row = DeskRemoval(
        batch_ref=batch_ref, generation=current_generation(jdb, batch_ref), replay_of=replay_of,
        mutation_ref=mutation_ref, mutation_type=mutation_type, label=label, detail=detail, payload=payload)
    jdb.add(row)
    jdb.flush()
    return row


def forget_removal(jdb: Session, removal: DeskRemoval) -> None:
    """She keeps the effect after all, before any replay."""
    jdb.delete(removal)


def sweep_interrupted(jdb: Session) -> int:
    """At the sandbox's start: what a stopped server left half done becomes
    answerable again. Returns the number of rows changed."""
    count = 0
    for comment in jdb.exec(select(DeskComment).where(DeskComment.status == "thinking")).all():
        set_comment_status(jdb, comment, "failed", "Interrompu : le serveur s'est arrêté. Relance ce commentaire.")
        count += 1
    for proposal in jdb.exec(select(DeskProposal).where(DeskProposal.status == "applying")).all():
        set_proposal_status(jdb, proposal, "proposed", error=(
            "Interrompue pendant l'application : vérifie la fiche avant d'accepter de nouveau."))
        count += 1
    return count

"""What the desk shows: a day's thread, its passages as corrected, and the « Suivi » cards (TICKET-0133).

A day's reads are those of its current version, unless a `generation` is
named (TICKET-0134): a rewrite accepted on a replaced narrative never shows
on the next one. Reads of the journal only, and never a `payload` nor a
run's `directives` (INV-20).
"""

from __future__ import annotations

from typing import Optional

from sqlmodel import Session, select

from .desk_kinds import KIND_BY_KEY
from .desk_questions import MANY_STEPS
from .models.journal import DeskCard, DeskComment, DeskDecision, DeskOption, DeskProposal
from .writes.journal import current_generation

STEP_LABELS_FR: dict[str, str] = {
    "sorte": "Correction", "passage": "Passage", "suite": "À retenir aussi", "fiche": "Fiche", "facette": "Sorte d'information", "fait": "Fait",
    "recit": "Passage à réécrire", "qui": "Qui ressent", "envers": "Envers", "sentiment": "Sentiment", "force": "Force",
    "personne": "Personne de la journée", "moment": "Moment", "lieu": "Lieu", "lieux": "Lieux possibles",
}


def corrected_passages(jdb: Session, batch_ref: str, passages: list[str]) -> list[dict]:
    """`{number, text, original}` per passage: the last accepted rewrite of
    each number, `original` None while untouched."""
    rows = jdb.exec(
        select(DeskProposal)
        .where(DeskProposal.batch_ref == batch_ref, DeskProposal.generation == current_generation(jdb, batch_ref),
               DeskProposal.kind == "passage", DeskProposal.status == "accepted")
        .order_by(DeskProposal.decided_at, DeskProposal.id)
    ).all()
    latest = {row.passage_number: row.after_text for row in rows}
    return [{"number": n, "text": latest.get(n) or text, "original": text if latest.get(n) else None}
            for n, text in enumerate(passages, start=1)]


def corrected_text(passages: list[dict]) -> Optional[str]:
    """The narrative to publish, or None when nothing was rewritten."""
    if all(p["original"] is None for p in passages):
        return None
    return "\n\n".join(p["text"] for p in passages)


def proposal_dict(row: DeskProposal) -> dict:
    return {
        "id": row.id, "kind": row.kind, "kind_label": KIND_BY_KEY[row.kind].label, "title": row.title,
        "before": row.before_text, "after": row.after_text, "note": row.note, "status": row.status, "error": row.error,
        "passage_number": row.passage_number,
    }


def _question_dict(jdb: Session, decision: DeskDecision) -> dict:
    options = jdb.exec(select(DeskOption).where(DeskOption.decision_id == decision.id).order_by(DeskOption.rank)).all()
    return {"id": decision.id, "text": decision.question, "multiple": decision.step in MANY_STEPS,
            "options": [{"id": o.id, "label": o.label} for o in options]}


def comment_dict(jdb: Session, comment: DeskComment) -> dict:
    decisions = jdb.exec(select(DeskDecision).where(DeskDecision.comment_id == comment.id)
                         .order_by(DeskDecision.created_at, DeskDecision.id)).all()
    waiting = next((d for d in decisions if d.key is None), None)
    proposals = jdb.exec(select(DeskProposal).where(DeskProposal.comment_id == comment.id)
                         .order_by(DeskProposal.created_at, DeskProposal.id)).all()
    carded = jdb.exec(select(DeskCard.nature).where(DeskCard.comment_id == comment.id)).first()
    return {
        "id": comment.id, "passage_number": comment.passage_number, "body": comment.body, "status": comment.status,
        "error": comment.error,
        "understood": [{"step": STEP_LABELS_FR.get(d.step, d.step), "label": d.label, "by": d.decided_by}
                       for d in decisions if d.key is not None and d.label],
        "question": _question_dict(jdb, waiting) if waiting is not None else None,
        "proposals": [proposal_dict(p) for p in proposals],
        "sent_to_suivi": carded is not None, "card_nature": carded,
    }


def thread(jdb: Session, batch_ref: str, generation: Optional[int] = None) -> list[dict]:
    """The comments of one version of the day, the current one by default,
    oldest first."""
    wanted = generation if generation is not None else current_generation(jdb, batch_ref)
    rows = jdb.exec(select(DeskComment).where(DeskComment.batch_ref == batch_ref, DeskComment.generation == wanted)
                    .order_by(DeskComment.created_at, DeskComment.id)).all()
    return [comment_dict(jdb, row) for row in rows]


def carried(jdb: Session, batch_ref: str) -> list[dict]:
    """The corrections the last replay carried over, in its order: those that
    passed, and those that did not with their reason (TICKET-0134, C1)."""
    rows = jdb.exec(select(DeskProposal).where(
        DeskProposal.batch_ref == batch_ref, DeskProposal.generation == current_generation(jdb, batch_ref),
        DeskProposal.replay_of.is_not(None)).order_by(DeskProposal.created_at, DeskProposal.id)).all()
    return [proposal_dict(row) for row in rows]


def undecided(jdb: Session, batch_ref: str) -> int:
    """The day's proposals the creator has not answered."""
    return len(jdb.exec(select(DeskProposal.id).where(
        DeskProposal.batch_ref == batch_ref, DeskProposal.generation == current_generation(jdb, batch_ref),
        DeskProposal.status.in_(("proposed", "applying")))).all())


def card_dict(card: DeskCard) -> dict:
    return {
        "id": card.id, "nature": card.nature, "status": card.status, "world_name": card.world_name,
        "character_name": card.character_name, "day_number": card.day_number, "passage_text": card.passage_text,
        "request": card.request, "understood": card.understood, "reason": card.reason,
        "imagined_kind": card.imagined_kind, "ticket_text": card.ticket_text,
        "created_at": card.created_at.isoformat(),
    }


def cards(jdb: Session) -> list[dict]:
    """Every card: the open ones first, then the answered, newest first."""
    rows = jdb.exec(select(DeskCard).order_by(DeskCard.created_at.desc(), DeskCard.id)).all()
    return [card_dict(c) for c in sorted(rows, key=lambda c: c.status != "ouverte")]

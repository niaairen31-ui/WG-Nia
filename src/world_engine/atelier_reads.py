"""What the Atelier reads: a player character's days, the current one's declaration, passages and effects, and what still waits for the creator (TICKET-0132, L1, M1, P1).

Reads only: no model, no write, and no proposal payload (INV-20) -- an
effect shows its type, status, rationale and note, and whether the desk
can withdraw it (TICKET-0134). `passages` is the one
cut of a narrative into numbered passages: blank-line-separated blocks,
each step's band marker kept (`day_narration.assemble_beats`).
"""

from __future__ import annotations

import re
from typing import Optional

from sqlmodel import Session, select

from .day_run_reads import (
    CODE_LABELS_FR,
    STAGE_LABELS_FR,
    latest_failure,
    pending_proposals,
    unpublished_day,
)
from .models import Batch, PassPlay, ProposedMutation
from .sandbox import SANDBOX_MARKER

__all__ = [
    "DAY_STATES",
    "EFFECT_LABELS_FR",
    "EFFECT_STATUS_FR",
    "day_detail",
    "day_state",
    "day_summaries",
    "passages",
    "unpublished_day",
]

DAY_STATES: dict[str, str] = {
    "en_cours": "En calcul…",
    "a_lire": "À lire",
    "publiee": "Publiée",
    "en_echec": "En échec",
    "abandonnee": "Abandonnée",
}

EFFECT_LABELS_FR: dict[str, str] = {
    "relation_change": "Relation",
    "new_knowledge": "Nouveau savoir",
    "status_change": "État",
    "knowledge_change": "Savoir",
    "goal_change": "But",
    "npc_move": "Déplacement",
    "event_creation": "Événement",
    "resource_change": "Ressources",
    "agenda_step_change": "Étape d'un plan",
    "agenda_creation": "Nouveau plan",
    "agenda_delegation": "Délégation",
    "skill_progress": "Compétence",
    "quest_offer_creation": "Offre de quête",
    "entity_creation": "Nouvelle entité",
}

EFFECT_STATUS_FR: dict[str, str] = {
    "applied": "Appliqué",
    "approved": "À revoir",
    "proposed": "En attente de ta revue",
    "rejected": "Rejeté",
}

_PASSAGE_SEPARATOR = re.compile(r"\n\s*\n")


def passages(text: Optional[str]) -> list[str]:
    """The narrative cut into passages: blank-line-separated blocks,
    stripped, empties dropped; `[]` for None or blank."""
    if not text or not text.strip():
        return []
    return [part.strip() for part in _PASSAGE_SEPARATOR.split(text) if part.strip()]


def day_state(pass_play: PassPlay) -> str:
    """The Atelier's state of a day, from its status and publication."""
    status = pass_play.status
    if status in ("submitted", "resolving"):
        return "en_cours"
    if status == "resolved":
        return "publiee" if pass_play.published_at is not None else "a_lire"
    if status == "flagged":
        return "en_echec"
    if status == "abandoned":
        return "abandonnee"
    raise ValueError(f"unknown pass_play status: {status!r}")


def _head(batch: Batch, pass_play: PassPlay) -> dict:
    state = day_state(pass_play)
    return {
        "batch_id": batch.id,
        "day_number": batch.day_number,
        "state": state,
        "state_label": DAY_STATES[state],
    }


def day_summaries(db: Session, character_id: str) -> list[dict]:
    """The character's days, newest first (`day_number` desc, then
    `submitted_at` desc)."""
    rows = db.exec(
        select(Batch, PassPlay)
        .join(PassPlay, PassPlay.batch_id == Batch.id)
        .where(PassPlay.character_id == character_id)
        .order_by(Batch.day_number.desc(), PassPlay.submitted_at.desc())
    ).all()
    return [_head(batch, pass_play) for batch, pass_play in rows]


def _note(creator_notes: Optional[str]) -> Optional[str]:
    if not creator_notes:
        return None
    kept = [line for line in creator_notes.splitlines() if line != SANDBOX_MARKER]
    text = "\n".join(kept).strip()
    return text or None


def day_detail(db: Session, pass_play: PassPlay) -> dict:
    """One day as the Atelier shows it."""
    batch = db.get(Batch, pass_play.batch_id)
    head = _head(batch, pass_play)
    state = head["state"]
    if state == "en_cours":
        text = None
    elif pass_play.published_at is not None:
        text = pass_play.published_text
    else:
        text = batch.final_result
    rows = db.exec(
        select(ProposedMutation)
        .where(ProposedMutation.pass_play_id == pass_play.id)
        .order_by(ProposedMutation.proposed_at, ProposedMutation.id)
    ).all()
    effects = [{
        "id": row.id,
        "label": EFFECT_LABELS_FR.get(row.mutation_type, row.mutation_type),
        "removable": row.status == "applied" and row.mutation_type != "entity_creation",
        "status": row.status,
        "status_label": EFFECT_STATUS_FR.get(row.status, row.status),
        "rationale": row.rationale,
        "note": _note(row.creator_notes),
    } for row in rows]
    pending_creations = sum(
        1 for row in rows
        if row.mutation_type == "entity_creation" and row.status in ("proposed", "approved")
    )
    failure = None
    if state == "en_echec":
        last = latest_failure(db, pass_play.id)
        if last is not None:
            failure = {
                "stage_label": STAGE_LABELS_FR.get(last.stage, last.stage),
                "code_label": CODE_LABELS_FR.get(last.code, last.code),
                "reason": last.reason,
            }
    return {
        **head,
        "declared_action": pass_play.declared_action,
        "passages": passages(text),
        "effects": effects,
        "pending": pending_proposals(db, pass_play.id),
        "pending_creations": pending_creations,
        "failure": failure,
    }

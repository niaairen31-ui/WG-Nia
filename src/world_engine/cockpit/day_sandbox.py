"""In the sandbox only, a resolved day's proposals apply themselves through the review button's own path, with no review recorded (TICKET-0132, F1, P1; INV-72).

A day module (INV-71): it receives the day's `pass_play` id and reads no
active world. `entity_creation` waits for Création, where it is realized;
`quest_offer_creation` waits for the creator's confirmation of its secret
flags (INV-63); both are left `proposed`. Every other `proposed` row of the
day goes through `_approve_apply_and_commit` with no `ReviewCall`, the shape
`skill_progress` already uses (INV-15); a row whose apply fails is left
`approved` with its error, as the button leaves it. Each touched row gains a
`sandbox-auto` line in `creator_notes`, which tells it from a reviewed one.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlmodel import Session, select

from ..models import ProposedMutation
from ..sandbox import SANDBOX_MARKER, require_sandbox

AUTO_SKIPPED_TYPES: tuple[str, ...] = ("entity_creation", "quest_offer_creation")


def auto_apply_day(db: Session, pass_play_id: str) -> dict:
    """Apply the day's `proposed` rows, in proposal order; refuses outside
    the sandbox before any read. Returns the counts `applied`,
    `needs_attention` (left `approved` with its error) and `left`
    (skipped types, untouched)."""
    require_sandbox()
    from .routes.mutations import _append_note, _approve_apply_and_commit

    rows = db.exec(
        select(ProposedMutation)
        .where(ProposedMutation.pass_play_id == pass_play_id)
        .where(ProposedMutation.status == "proposed")
        .order_by(ProposedMutation.proposed_at, ProposedMutation.id)
    ).all()
    counts = {"applied": 0, "needs_attention": 0, "left": 0}
    for mut in rows:
        if mut.mutation_type in AUTO_SKIPPED_TYPES:
            counts["left"] += 1
            continue
        now = datetime.now(UTC)
        mut.reviewed_at = now
        mut.creator_notes = _append_note(mut.creator_notes, SANDBOX_MARKER)
        result = _approve_apply_and_commit(mut, db, now)
        if result.get("status") == "applied":
            counts["applied"] += 1
        else:
            counts["needs_attention"] += 1
    return counts

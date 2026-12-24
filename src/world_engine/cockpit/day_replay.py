"""What the day worker reads from the desk journal when it runs a day in the sandbox: what a replay must obey, and the effects the creator withdrew (TICKET-0134, A1, B1, F1).

A day module (INV-71). `directives_of` is asked before the resolution,
`withdraw_effects` after it and before the auto-apply (INV-72): a withdrawn
effect the replay proposes again is rejected through the creator's own
route, since withdrawing it was her click. A day never replayed gets
nothing from here.
"""

from __future__ import annotations

import json
from typing import Any, Optional

from sqlmodel import Session, select

from ..day_directives import DayDirectives, from_json
from ..journal_db import ensure_journal, journal_exists, open_journal
from ..models import ProposedMutation
from ..models.journal import DeskRemoval, DeskRun
from ..sandbox import require_sandbox
from ..writes.journal import current_generation

WITHDRAWN_NOTE = "Retiré par toi au guichet."


def directives_of(batch_id: str) -> Optional[DayDirectives]:
    """What the day's current version must obey, or None."""
    require_sandbox()
    if not journal_exists():
        return None
    ensure_journal()
    with open_journal() as jdb:
        run = jdb.exec(select(DeskRun).where(
            DeskRun.batch_ref == batch_id, DeskRun.generation == current_generation(jdb, batch_id))).first()
        return from_json(run.directives) if run is not None else None


def effect_key(mutation_type: str, payload: Any) -> str:
    """What recognises an effect from one run of a day to the next: the same
    plan and the same dice propose the same payload. An applied event's also
    holds what it changed, which its proposal did not."""
    if isinstance(payload, dict):
        payload = {k: v for k, v in payload.items() if k != "applied_changes"}
    return mutation_type + json.dumps(payload, sort_keys=True, ensure_ascii=False)


def withdraw_effects(db: Session, pass_play_id: str, batch_id: str) -> int:
    """Reject the day's proposals she withdrew on its earlier versions, one
    proposal per withdrawal; returns how many."""
    require_sandbox()
    if not journal_exists():
        return 0
    from .routes.mutations import RejectBody, reject_mutation

    ensure_journal()
    with open_journal() as jdb:
        rows = jdb.exec(select(DeskRemoval).where(
            DeskRemoval.batch_ref == batch_id, DeskRemoval.generation == current_generation(jdb, batch_id))).all()
        wanted = [effect_key(row.mutation_type, row.payload) for row in rows]
    count = 0
    for mutation in db.exec(select(ProposedMutation).where(
            ProposedMutation.pass_play_id == pass_play_id, ProposedMutation.status == "proposed")
            .order_by(ProposedMutation.proposed_at, ProposedMutation.id)).all():
        key = effect_key(mutation.mutation_type, mutation.payload)
        if key in wanted:
            wanted.remove(key)
            reject_mutation(mutation.id, RejectBody(creator_notes=WITHDRAWN_NOTE), db)
            count += 1
    return count

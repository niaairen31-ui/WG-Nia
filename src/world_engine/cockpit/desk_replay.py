"""« Rejouer la journée »: the sandbox goes back to before the day, her accepted corrections are put back, and the worker runs the day again (TICKET-0134, A1, C1, D1, E1, G1; INV-75).

`garder` starts from the snapshot taken before the resolution: the plan and
the dice stay, only what she corrected, blocked or withdrew changes the
day. `refaire` starts from the snapshot taken before the plan: everything
is done again. Either opens the day's next version in the journal, which
keeps the narrative she had read.

A correction accepted before the snapshot was taken is already in it; the
others go through `desk_apply.accept` again, in the order she accepted
them, the ids born of the first ones followed into the next. One that no
longer passes stays `proposed` with its reason: shown, never forced. A
rewritten passage is not carried, its narrative being gone, nor under
`refaire` a blocked step or a withdrawn effect, their plan being gone.

Two files, no common transaction: the version is flushed to the journal,
the database restored, then the journal committed; whatever happens after
the restore, the day is handed to the worker.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Optional

from sqlmodel import Session, select

from ..atelier_reads import passages
from ..day_directives import as_json, kept_from
from ..day_snapshot import RestoreFailed, Snapshot, latest, other_days_moved, restore, schema_moved
from ..desk_reads import corrected_passages
from ..models import Batch, Character, PassPlay, ProposedMutation
from ..models.journal import DeskProposal, DeskRemoval
from ..sandbox import require_sandbox
from ..writes import journal as _journal
from ..writes.pipeline import read_latest_resolution
from .day_runner import DayRunning, enqueue_day, no_day_running
from .desk_apply import DeskRefused, accept

KEEP, REDO = "garder", "refaire"
STAGE_OF: dict[str, str] = {KEEP: "resolve", REDO: "plan"}

NO_SNAPSHOT = "Il n'y a pas de copie d'avant cette journée : elle ne peut pas être rejouée."
OTHER_DAY = "Une autre journée a bougé depuis : revenir en arrière l'effacerait."
SCHEMA_MOVED = "Le bac à sable a changé de version depuis : cette journée ne peut plus être rejouée."
PLAN_GONE = "Le plan de la journée a été refait. Redis-le si l'action revient."


class ReplayRefused(ValueError):
    """The day cannot be replayed; the message is shown."""


def refusal(batch_id: str, mode: str) -> Optional[str]:
    """Why this day cannot be replayed that way, or None."""
    snapshot = latest(batch_id, STAGE_OF[mode])
    if snapshot is None:
        return NO_SNAPSHOT
    if schema_moved(snapshot):
        return SCHEMA_MOVED
    return OTHER_DAY if other_days_moved(snapshot) else None


def accepted_corrections(jdb: Session, batch_id: str) -> list[DeskProposal]:
    """The current version's accepted corrections a replay carries, in the
    order she accepted them: every kind but the rewritten passage."""
    return list(jdb.exec(select(DeskProposal).where(
        DeskProposal.batch_ref == batch_id, DeskProposal.generation == _journal.current_generation(jdb, batch_id),
        DeskProposal.status == "accepted", DeskProposal.kind != "passage")
        .order_by(DeskProposal.decided_at, DeskProposal.id)).all())


def removals(jdb: Session, batch_id: str) -> list[DeskRemoval]:
    """The effects withdrawn on the current version, oldest first."""
    return list(jdb.exec(select(DeskRemoval).where(
        DeskRemoval.batch_ref == batch_id, DeskRemoval.generation == _journal.current_generation(jdb, batch_id))
        .order_by(DeskRemoval.created_at, DeskRemoval.id)).all())


@dataclass(frozen=True)
class _Carried:
    """What one accepted correction was, read before the way back."""

    old: DeskProposal
    result_ref: Optional[str]
    decided_at: datetime


def _followed(value: Any, moved: dict[str, str]) -> Any:
    """`value` with every id born of an earlier correction replaced by the
    one its replay gave."""
    if isinstance(value, dict):
        return {k: _followed(v, moved) for k, v in value.items()}
    if isinstance(value, list):
        return [_followed(v, moved) for v in value]
    return moved.get(value, value) if isinstance(value, str) else value


def _dropped_people(db: Session, pass_play_id: str) -> list[str]:
    """The day's people she answered « Pas de fiche » for."""
    return list(db.exec(select(ProposedMutation.id).where(
        ProposedMutation.pass_play_id == pass_play_id, ProposedMutation.mutation_type == "entity_creation",
        ProposedMutation.status == "rejected")).all())


def _drop_again(db: Session, mutation_ids: list[str]) -> None:
    from .routes.mutations import RejectBody, reject_mutation

    for mutation_id in mutation_ids:
        mutation = db.get(ProposedMutation, mutation_id)
        if mutation is not None and mutation.status == "proposed":
            reject_mutation(mutation_id, RejectBody(creator_notes="écartée au guichet"), db)


def _reapply(db: Session, jdb: Session, world_id: str, mode: str, snapshot: Snapshot, carried: list[_Carried]) -> None:
    """Put each correction back on the restored database (module docstring)."""
    moved: dict[str, str] = {}
    for item in carried:
        old = item.old
        row = _journal.write_proposal(
            jdb, world_ref=old.world_ref, batch_ref=old.batch_ref, kind=old.kind, title=old.title,
            payload=_followed(old.payload, moved), before_text=old.before_text, after_text=old.after_text,
            note=None if old.kind == "action_impossible" else old.note,  # « prend effet en rejouant »: done
            passage_number=old.passage_number, replay_of=old.id)
        if old.kind == "action_impossible" and mode == REDO:
            _journal.set_proposal_status(jdb, row, "refused", error=PLAN_GONE)
            jdb.commit()
            continue
        if item.decided_at <= snapshot.taken_at:
            _journal.set_proposal_status(jdb, row, "accepted", result_ref=item.result_ref)
            jdb.commit()
            continue
        person = row.payload.get("mutation_id")
        if old.kind == "personnage_creer" and person and db.get(ProposedMutation, person) is None:
            row.payload = {**row.payload, "mutation_id": None}  # the new plan has its own unnamed people
        jdb.commit()
        try:
            accept(db, jdb, row, world_id)
        except DeskRefused:
            continue  # its reason is on the row
        if item.result_ref and row.result_ref:
            moved[item.result_ref] = row.result_ref


def replay(db: Session, jdb: Session, pass_play: PassPlay, mode: str) -> int:
    """Run the day again; the version opened. `ReplayRefused` leaves the
    database and the journal as they were."""
    require_sandbox()
    batch_id, world_id = pass_play.batch_id, db.get(Character, pass_play.character_id).world_id
    try:
        with no_day_running():
            reason = refusal(batch_id, mode)
            if reason is not None:
                raise ReplayRefused(reason)
            snapshot = latest(batch_id, STAGE_OF[mode])
            return _replay(db, jdb, pass_play, batch_id, world_id, mode, snapshot)
    except DayRunning as exc:
        raise ReplayRefused(str(exc)) from exc


def _replay(db: Session, jdb: Session, pass_play: PassPlay, batch_id: str, world_id: str, mode: str,
            snapshot: Snapshot) -> int:
    carried = [_Carried(p, p.result_ref, p.decided_at.replace(tzinfo=None)) for p in accepted_corrections(jdb, batch_id)]
    withdrawn = removals(jdb, batch_id) if mode == KEEP else []
    blocked = min(((c.old.payload["position"], c.old.payload["reason"]) for c in carried if c.old.kind == "action_impossible"),
                  default=None)
    sheet = (read_latest_resolution(pass_play) or {}).get("fact_sheet") or {}
    dropped = _dropped_people(db, pass_play.id)
    read = corrected_passages(jdb, batch_id, passages(db.get(Batch, batch_id).final_result))

    run = _journal.write_run(
        jdb, world_ref=world_id, batch_ref=batch_id, mode=mode, narrative="\n\n".join(p["text"] for p in read),
        directives=as_json(kept_from(sheet, blocked)) if mode == KEEP else {})
    generation = run.generation
    for row in withdrawn:
        _journal.write_removal(jdb, batch_ref=batch_id, mutation_ref=row.mutation_ref, mutation_type=row.mutation_type,
                               label=row.label, detail=row.detail, payload=row.payload, replay_of=row.id)
    db.close()
    try:
        restore(snapshot)
    except RestoreFailed as exc:
        jdb.rollback()
        raise ReplayRefused(str(exc)) from exc
    try:
        jdb.commit()
        _reapply(db, jdb, world_id, mode, snapshot, carried)
        _drop_again(db, dropped)
    finally:
        enqueue_day(batch_id)
    return generation

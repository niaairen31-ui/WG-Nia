"""« Rejouer la journée » and « Retirer cet effet »: the desk's routes on a day's versions (TICKET-0134, A1, E1, F1, G1).

Sandbox only, refused before any read (403), like `routes/desk.py`. A
replay answers at once: the worker runs the day.
"""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session, select

from ...atelier_reads import EFFECT_LABELS_FR, day_state, passages
from ...db import get_session
from ...desk_reads import carried, thread, undecided
from ...journal_db import get_journal
from ...models import ProposedMutation
from ...models.journal import DeskProposal, DeskRun
from ...writes import journal as _journal
from ..desk_replay import KEEP, REDO, ReplayRefused, accepted_corrections, refusal, removals, replay
from .day_runs import _active_world_day
from .desk import _open_day, _sandbox_only

router = APIRouter(dependencies=[Depends(_sandbox_only)])

EFFECT_NOT_FOUND = "Cet effet ne peut pas être retiré."


@router.get("/api/desk/jour/{batch_id}/rejouer")
def replay_state(batch_id: str, db: Session = Depends(get_session), jdb: Session = Depends(get_journal)) -> dict:
    """What a replay would do, what waits for one, and the versions replaced."""
    editable = day_state(_active_world_day(batch_id, db)) == "a_lire"
    corrections, gone = accepted_corrections(jdb, batch_id), removals(jdb, batch_id)
    generation = _journal.current_generation(jdb, batch_id)
    rewritten = jdb.exec(select(DeskProposal.id).where(
        DeskProposal.batch_ref == batch_id, DeskProposal.generation == generation, DeskProposal.kind == "passage",
        DeskProposal.status == "accepted")).all()
    waiting = [p for p in corrections if p.kind == "action_impossible" and p.replay_of is None]
    waiting += [r for r in gone if r.replay_of is None]
    replaced = jdb.exec(select(DeskRun).where(DeskRun.batch_ref == batch_id, DeskRun.narrative.is_not(None))
                        .order_by(DeskRun.generation.desc())).all()
    return {
        "generation": generation, "editable": editable, "waiting": len(waiting), "carried": carried(jdb, batch_id),
        "refusals": {mode: refusal(batch_id, mode) if editable else None for mode in (KEEP, REDO)},
        "kept": {"corrections": [p.title for p in corrections], "removals": [" — ".join(t for t in (r.label, r.detail) if t) for r in gone]},
        "lost": {"passages": len(rewritten), "undecided": undecided(jdb, batch_id)},
        "withdrawn": [{"mutation_id": r.mutation_ref, "label": r.label, "detail": r.detail, "carried": r.replay_of is not None}
                      for r in gone],
        "versions": [{"generation": run.generation, "passages": passages(run.narrative),
                      "comments": thread(jdb, batch_id, run.generation)} for run in replaced],
    }


class ReplayBody(BaseModel):
    mode: Literal["garder", "refaire"]


@router.post("/api/desk/jour/{batch_id}/rejouer")
def replay_day(batch_id: str, body: ReplayBody, db: Session = Depends(get_session),
               jdb: Session = Depends(get_journal)) -> dict:
    pass_play = _open_day(batch_id, db)
    try:
        return {"ok": True, "generation": replay(db, jdb, pass_play, body.mode)}
    except ReplayRefused as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/api/desk/jour/{batch_id}/effets/{mutation_id}/retirer")
def withdraw(batch_id: str, mutation_id: str, db: Session = Depends(get_session),
             jdb: Session = Depends(get_journal)) -> dict:
    """F1: nothing changes now; the next replay rejects this effect."""
    pass_play = _open_day(batch_id, db)
    mutation = db.get(ProposedMutation, mutation_id)
    if mutation is None or mutation.pass_play_id != pass_play.id or mutation.status != "applied" \
            or mutation.mutation_type == "entity_creation":
        raise HTTPException(status_code=409, detail=EFFECT_NOT_FOUND)
    if not any(r.mutation_ref == mutation_id for r in removals(jdb, batch_id)):
        _journal.write_removal(
            jdb, batch_ref=batch_id, mutation_ref=mutation_id, mutation_type=mutation.mutation_type,
            label=EFFECT_LABELS_FR.get(mutation.mutation_type, mutation.mutation_type), detail=mutation.rationale,
            payload=mutation.payload)
        jdb.commit()
    return {"ok": True}


@router.post("/api/desk/jour/{batch_id}/effets/{mutation_id}/remettre")
def restore_effect(batch_id: str, mutation_id: str, db: Session = Depends(get_session),
                   jdb: Session = Depends(get_journal)) -> dict:
    """She keeps the effect after all: the next replay lets it through."""
    _open_day(batch_id, db)
    found = next((r for r in removals(jdb, batch_id) if r.mutation_ref == mutation_id), None)
    if found is None:
        raise HTTPException(status_code=404, detail=EFFECT_NOT_FOUND)
    _journal.forget_removal(jdb, found)
    jdb.commit()
    return {"ok": True}

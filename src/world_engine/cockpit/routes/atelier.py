"""The Atelier's routes: the environment, and the active player character's days in the sandbox (TICKET-0132, L1).

`GET /api/environment` answers in every environment. The two Atelier
routes refuse outside the sandbox first, before any read, so outside it no
400 or 409 is ever answered. The player character comes from the one
resolver (INV-70). Actions go through the existing routes: the declaration
(`POST /api/day/declare`) and the day worker's (`/api/day-runs/...`).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from ... import db as _dbmod
from ...atelier_reads import day_detail, day_summaries, unpublished_day
from ...db import get_session
from ...models import Batch, Entity, PassPlay
from ...models import Session as GameSession
from .. import crud as _crud

router = APIRouter()

ATELIER_SANDBOX_ONLY = "L'Atelier n'existe que dans le bac à sable."
DAY_NOT_FOUND = "Journée introuvable."


def _require_sandbox_route() -> None:
    if not _dbmod.IS_SANDBOX:
        raise HTTPException(status_code=403, detail=ATELIER_SANDBOX_ONLY)


@router.get("/api/environment")
def environment() -> dict:
    return {"sandbox": bool(_dbmod.IS_SANDBOX)}


@router.get("/api/atelier")
def atelier(db: Session = Depends(get_session)) -> dict:
    _require_sandbox_route()
    world_id = _crud._world_id(db)
    character = _crud._player_character(db, world_id)
    entity = db.get(Entity, character.id)
    current = unpublished_day(db, character.id)
    return {
        "character": {"id": character.id, "name": entity.name if entity else None},
        "days": day_summaries(db, character.id),
        "current": day_detail(db, current) if current is not None else None,
    }


@router.get("/api/atelier/jour/{batch_id}")
def atelier_day(batch_id: str, db: Session = Depends(get_session)) -> dict:
    _require_sandbox_route()
    world_id = _crud._world_id(db)
    character = _crud._player_character(db, world_id)
    pass_play = db.exec(
        select(PassPlay)
        .join(Batch, Batch.id == PassPlay.batch_id)
        .join(GameSession, GameSession.id == Batch.session_id)
        .where(Batch.id == batch_id, GameSession.world_id == world_id,
               PassPlay.character_id == character.id)
    ).first()
    if pass_play is None:
        raise HTTPException(status_code=404, detail=DAY_NOT_FOUND)
    return day_detail(db, pass_play)

"""« Mettre à jour le monde »: the active world, from the sandbox to prod (TICKET-0135; INV-76).

One route. A question to the creator is an answer, not an error:
`{ok: false, ask: true, message}`; she sends it again with `even_if_moved`.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session

from ...db import get_session
from ...models import World
from .. import crud as _crud
from ..world_sync import SyncAsks, SyncRefused, update_world

router = APIRouter()


class SyncBody(BaseModel):
    even_if_moved: bool = False


@router.post("/api/monde/mettre-a-jour")
def sync_active_world(body: SyncBody, db: Session = Depends(get_session)) -> dict:
    world = db.get(World, _crud._world_id(db))
    try:
        done = update_world(db, world, even_if_moved=body.even_if_moved)
    except SyncAsks as exc:
        return {"ok": False, "ask": True, "message": str(exc)}
    except SyncRefused as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"ok": True, "changed": done.changed, "message": done.message}

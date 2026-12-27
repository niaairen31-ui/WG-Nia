"""Author CRUD — discoverable details, the location map graph, and
location hierarchy browse.

Split out of `cockpit/crud.py` (TICKET-0027, BRIEF-0027-d) — pure move,
no logic change.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session as DbSession, select

from ...db import get_session
from ...entity_author import generate_npc_goals
from ...gathering import close_open_memberships
from ...ledger import get_balance, list_entries
from ...ollama_client import OllamaError, ping
from ...models import (
    Agenda,
    AgendaStep,
    BASE_SKILL_DOMAINS,
    Character,
    DiscoverableDetail,
    Entity,
    Event,
    Faction,
    FactionMembership,
    FactionRole,
    GoalAgendaLink,
    GoalPrerequisite,
    Item,
    Knowledge,
    Ledger,
    Location,
    LocationTypeCatalog,
    NpcPrice,
    PromptTemplate,
    PromptVariable,
    ProposedMutation,
    Relation,
    SCHEDULE_PHASES,
    Skill,
    SkillDefinition,
    World,
)
from ...prompt_registry import PROMPT_REGISTRY, effective_model
from ...prompt_store import current_prompt, get_version, list_versions
from ...schedule_reads import unresolved_npcs, where_is, who_is_at
from ...tick_normalize import _EVENT_TYPES
from ...writes.zone_promotion import promotion_preview
from ...relation_orientation import MAP_TOPOLOGY_TYPES
from ...zone_rules import ZoneRefusal, is_zone, require_visitable, zone_ids
from ...writes import (
    KNOWLEDGE_LEVELS,
    NPC_GOAL_HORIZONS,
    NPC_GOAL_PREREQUISITE_TYPES,
    PromptValidationError,
    detach_goal_agenda_link,
    upsert_location_type,
    write_agenda,
    write_agenda_status,
    write_agenda_step,
    write_agenda_step_status,
    write_event,
    write_event_update,
    write_faction_role,
    write_goal_agenda_link,
    write_knowledge,
    write_ledger_entry,
    write_membership,
    write_npc_goal,
    write_npc_goal_prerequisites,
    write_npc_goal_status,
    write_npc_prices,
    write_prompt_version,
    write_relation,
    write_skill_rank,
)

from ._router import router
from ._shared import _get_entity, _iso, _world_id


ACCESS_LEVELS = ("hidden", "ambient")


def _detail_dict(d: DiscoverableDetail) -> dict:
    return {
        "id": d.id,
        "world_id": d.world_id,
        "location_id": d.location_id,
        "subject": d.subject,
        "content": d.content,
        "access_level": d.access_level,
        "discovery_threshold": d.discovery_threshold,
        "discovered": d.discovered,
        "signpost_group": d.signpost_group,
        "created_at": _iso(d.created_at),
        "updated_at": _iso(d.updated_at),
    }


@router.get("/locations/{location_id}/discoverable-details")
def list_discoverable_details(
    location_id: str, db: DbSession = Depends(get_session)
) -> list[dict]:
    """List all discoverable details for a location (creator view)."""
    _get_entity(db, location_id)
    rows = db.exec(
        select(DiscoverableDetail)
        .where(DiscoverableDetail.location_id == location_id)
        .order_by(DiscoverableDetail.created_at, DiscoverableDetail.id)
    ).all()
    return [_detail_dict(d) for d in rows]


class DiscoverableDetailBody(BaseModel):
    world_id: str
    subject: str
    content: str
    access_level: str = "hidden"
    discovery_threshold: int = 0
    signpost_group: Optional[str] = None


@router.post("/locations/{location_id}/discoverable-details")
def create_discoverable_detail(
    location_id: str,
    body: DiscoverableDetailBody,
    db: DbSession = Depends(get_session),
) -> dict:
    """Seed a new discoverable detail on a location (creator direct write).
    A zone is refused (TICKET-0101, Q1): nobody is ever there to find it."""
    _get_entity(db, location_id)
    try:
        require_visitable(db, location_id, what="Détail découvrable")
    except ZoneRefusal as exc:
        raise HTTPException(409, str(exc))
    if body.access_level not in ACCESS_LEVELS:
        raise HTTPException(422, f"access_level must be one of {ACCESS_LEVELS}")
    if not (0 <= body.discovery_threshold <= 12):
        raise HTTPException(422, "discovery_threshold must be between 0 and 12")
    detail = DiscoverableDetail(
        world_id=body.world_id,
        location_id=location_id,
        subject=body.subject,
        content=body.content,
        access_level=body.access_level,
        discovery_threshold=body.discovery_threshold,
        signpost_group=body.signpost_group,
    )
    db.add(detail)
    db.commit()
    db.refresh(detail)
    return _detail_dict(detail)


class DiscoverableDetailPatchBody(BaseModel):
    subject: Optional[str] = None
    content: Optional[str] = None
    access_level: Optional[str] = None
    discovery_threshold: Optional[int] = None
    discovered: Optional[bool] = None
    signpost_group: Optional[str] = None
    clear_signpost_group: bool = False  # explicit flag — signpost_group=None alone means "no change"


@router.put("/discoverable-details/{detail_id}")
def update_discoverable_detail(
    detail_id: str,
    body: DiscoverableDetailPatchBody,
    db: DbSession = Depends(get_session),
) -> dict:
    """Edit a discoverable detail (creator direct write).

    `discovered` is normally read-only (flipped by _apply_mutation on approve),
    but the creator can reset it to False to re-enable re-discovery.
    """
    detail = db.get(DiscoverableDetail, detail_id)
    if detail is None:
        raise HTTPException(404, f"DiscoverableDetail {detail_id!r} not found")
    if body.access_level is not None and body.access_level not in ACCESS_LEVELS:
        raise HTTPException(422, f"access_level must be one of {ACCESS_LEVELS}")
    if body.discovery_threshold is not None and not (0 <= body.discovery_threshold <= 12):
        raise HTTPException(422, "discovery_threshold must be between 0 and 12")
    if body.subject is not None:
        detail.subject = body.subject
    if body.content is not None:
        detail.content = body.content
    if body.access_level is not None:
        detail.access_level = body.access_level
    if body.discovery_threshold is not None:
        detail.discovery_threshold = body.discovery_threshold
    if body.discovered is not None:
        detail.discovered = body.discovered
    if body.clear_signpost_group:
        detail.signpost_group = None
    elif body.signpost_group is not None:
        detail.signpost_group = body.signpost_group
    detail.updated_at = datetime.now(UTC)
    db.add(detail)
    db.commit()
    db.refresh(detail)
    return _detail_dict(detail)


@router.delete("/discoverable-details/{detail_id}")
def delete_discoverable_detail(
    detail_id: str, db: DbSession = Depends(get_session)
) -> dict:
    """Delete a discoverable detail (creator direct write — hard delete)."""
    detail = db.get(DiscoverableDetail, detail_id)
    if detail is None:
        raise HTTPException(404, f"DiscoverableDetail {detail_id!r} not found")
    db.delete(detail)
    db.commit()
    return {"deleted": detail_id}


# TICKET-0101 (M1): a top-level zone (no parent) is drawn larger than a
# nested one; every other node takes the primitive's default radius.
TOP_ZONE_RADIUS = 30
GRAPH_MODES = ("visitable", "zones", "ego")


@router.get("/locations/graph")
def get_locations_graph(
    mode: str = Query(default="visitable"),
    center: Optional[str] = Query(default=None),
    db: DbSession = Depends(get_session),
) -> dict:
    """The Lieux graph, read-only, creator surface (TICKET-0101, M1):

    - `visitable` (default): the travel map -- active visitable locations,
      `connects_to` edges between two of them.
    - `zones`: active zones, `borde` edges between two of them; a zone
      without a parent carries `r = TOP_ZONE_RADIUS`.
    - `ego`: the zone `center`, larger, and its active children, with every
      geographic edge among them; a `center` that is not a zone answers no
      node and `empty_text` « Ouvrez une zone. ».

    Nodes: `{id, name, coord_x, coord_y, is_zone[, r]}`; edges: `{id,
    entity_a_id, entity_b_id, direction, kind}` (`kind` = relation type)."""
    if mode not in GRAPH_MODES:
        raise HTTPException(422, f"mode must be one of {GRAPH_MODES}")
    world_id = _world_id(db)
    rows = db.exec(
        select(Entity, Location)
        .join(Location, Location.id == Entity.id)
        .where(Entity.type == "location", Entity.world_id == world_id, Entity.status == "active")
        .order_by(Entity.name)
    ).all()
    zones = zone_ids(db, world_id)
    if mode == "visitable":
        keep, edge_types = {e.id for e, _ in rows if e.id not in zones}, ("connects_to",)
    elif mode == "zones":
        keep, edge_types = {e.id for e, _ in rows if e.id in zones}, ("borde",)
    elif center not in zones:
        return {"nodes": [], "edges": [], "empty_text": "Ouvrez une zone."}
    else:
        keep = {center} | {e.id for e, loc in rows if loc.parent_location_id == center}
        edge_types = MAP_TOPOLOGY_TYPES

    def radius(e: Entity, loc: Location) -> dict:
        big = e.id == center if mode == "ego" else (e.id in zones and loc.parent_location_id is None)
        return {"r": TOP_ZONE_RADIUS} if big else {}

    nodes = [
        {"id": e.id, "name": e.name, "coord_x": loc.coord_x, "coord_y": loc.coord_y,
         "is_zone": e.id in zones, **radius(e, loc)}
        for e, loc in rows if e.id in keep
    ]
    rels = db.exec(
        select(Relation).where(Relation.world_id == world_id, Relation.type.in_(edge_types))
    ).all()
    edges = [
        {"id": r.id, "entity_a_id": r.entity_a_id, "entity_b_id": r.entity_b_id,
         "direction": r.direction, "kind": r.type}
        for r in rels
        if r.entity_a_id in keep and r.entity_b_id in keep
    ]
    return {"nodes": nodes, "edges": edges}


@router.get("/locations")
def list_locations(db: DbSession = Depends(get_session)) -> list[dict]:
    """All locations (every status) with hierarchy fields — read-only, creator browse."""
    world_id = _world_id(db)
    rows = db.exec(
        select(Entity, Location)
        .join(Location, Location.id == Entity.id)
        .where(Entity.type == "location")
        .where(Entity.world_id == world_id)
        .order_by(Entity.name)
    ).all()
    return [
        {
            "id": e.id,
            "name": e.name,
            "parent_location_id": loc.parent_location_id,
            "location_type": loc.location_type,
            "status": e.status,
        }
        for e, loc in rows
    ]


def _location_type_dict(row: LocationTypeCatalog) -> dict:
    return {
        "name": row.name,
        "classification": row.classification,
        "default_width": row.default_width,
        "default_height": row.default_height,
    }


@router.get("/location-types")
def list_location_types(db: DbSession = Depends(get_session)) -> list[dict]:
    """The classified location_type catalog for the active world (TICKET-0039,
    BRIEF-0039-b) — read-only, creator surface backing the type picker."""
    world_id = _world_id(db)
    rows = db.exec(
        select(LocationTypeCatalog)
        .where(LocationTypeCatalog.world_id == world_id)
        .order_by(LocationTypeCatalog.name)
    ).all()
    return [_location_type_dict(r) for r in rows]


class LocationTypeBody(BaseModel):
    name: str
    classification: Optional[str] = None
    default_width: Optional[float] = None
    default_height: Optional[float] = None


@router.post("/location-types")
def create_or_classify_location_type(
    body: LocationTypeBody, db: DbSession = Depends(get_session)
) -> dict:
    """Upsert one `location_type_catalog` row for the active world (TICKET-0039,
    BRIEF-0039-b) — the classification prompt's persist step."""
    world_id = _world_id(db)
    try:
        row = upsert_location_type(
            db, world_id=world_id, name=body.name,
            classification=body.classification, changed_by="creator",
            default_width=body.default_width, default_height=body.default_height,
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    db.commit()
    db.refresh(row)
    return _location_type_dict(row)


def _schedule_npc_brief(npc_id: str, db: DbSession) -> dict:
    entity = db.get(Entity, npc_id)
    return {"npc_id": npc_id, "name": entity.name if entity else npc_id}


@router.get("/locations/{location_id}/neighbours")
def get_location_neighbours(location_id: str, db: DbSession = Depends(get_session)) -> list[dict]:
    """The active locations linked to `location_id` by a geographic relation
    (`connects_to` or `borde`), each with `is_zone` -- read-only, the
    neighbour checkboxes offered when a child is created (TICKET-0101, K)."""
    _get_entity(db, location_id)
    rels = db.exec(
        select(Relation).where(
            Relation.type.in_(MAP_TOPOLOGY_TYPES),
            (Relation.entity_a_id == location_id) | (Relation.entity_b_id == location_id),
        )
    ).all()
    other_ids = {r.entity_b_id if r.entity_a_id == location_id else r.entity_a_id for r in rels}
    rows = db.exec(
        select(Entity).where(Entity.id.in_(other_ids), Entity.type == "location", Entity.status == "active")
        .order_by(Entity.name)
    ).all() if other_ids else []
    return [{"id": e.id, "name": e.name, "is_zone": is_zone(db, e.id)} for e in rows]


@router.get("/locations/{location_id}/promotion-preview")
def get_promotion_preview(
    location_id: str,
    child_id: Optional[str] = Query(default=None),
    db: DbSession = Depends(get_session),
) -> dict:
    """What `location_id` gaining `child_id` (or any first child) would move
    -- read-only, the dialog's source (TICKET-0101, S1). The same dict a
    refused write returns in its 409 detail (`promotion_preview`)."""
    _get_entity(db, location_id)
    return promotion_preview(db, location_id, child_id=child_id)


@router.get("/locations/{location_id}/schedule")
def get_location_schedule(location_id: str, db: DbSession = Depends(get_session)) -> dict:
    """F1 — "qui est ici, par phase" (T-C1's read-only counterpart), the
    compensating control for B1: with no coverage check on `npc_schedule`,
    an empty phase must be visible to the author before a player walks into
    one. Four phase groups, always. `is_present` is computed here by
    comparing the phase to the active world's `current_phase` — the one
    phase equal to `current_phase` resolves through `where_is`'s
    PRESENT_PRECEDENCE, the other three through FUTURE_PRECEDENCE.
    `unresolved`, per phase, is B1's own signal: the NPCs that resolve
    nowhere for that phase."""
    _get_entity(db, location_id)
    world = db.get(World, _world_id(db))
    current_phase = world.current_phase

    phases = []
    for phase in SCHEDULE_PHASES:
        is_present = phase == current_phase
        npcs = []
        for npc_id in who_is_at(location_id, phase, db, is_present=is_present):
            entity = db.get(Entity, npc_id)
            resolution = where_is(npc_id, phase, db, is_present=is_present)
            npcs.append({"npc_id": npc_id, "name": entity.name if entity else npc_id, "source": resolution.source,
                         "no_fixed_place": len(resolution.places) > 1})
        unresolved = [
            _schedule_npc_brief(npc_id, db)
            for npc_id in unresolved_npcs(phase, db, is_present=is_present)
        ]
        phases.append({"phase": phase, "is_present": is_present, "npcs": npcs, "unresolved": unresolved})

    return {"location_id": location_id, "current_phase": current_phase, "phases": phases}

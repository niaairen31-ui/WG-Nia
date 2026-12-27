"""Full-replace curated-config canon-write chokepoints (TICKET-0028,
BRIEF-0028-b — decomposed from `writes.py`). Pure moves, no logic change —
none of these three functions were baselined.

- `write_npc_prices(...)`               : full-replace `npc_price` rows
  (TICKET-0025, BRIEF-0025-a — replaces `entity.metadata['price_list']`,
  BRIEF-20). Curated config (faction_role family): no `change_history`,
  hard delete of the prior rows is the sanctioned edit.
- `write_world_laws(...)`               : full-replace `world_law` rows
  (TICKET-0025, BRIEF-0025-b — replaces `world.fundamental_laws` JSON).
  `position` is list order; same curated-config discipline.
- `write_location_obstacles(...)`       : full-replace `obstacle` +
  `obstacle_vertex` rows (TICKET-0029, BRIEF-0029-a — intra-location wall
  geometry). Same curated-config discipline: no `change_history`,
  delete-then-insert inside the caller's transaction.
- `write_location_doors(...)`           : full-replace `door` rows
  (TICKET-0034, BRIEF-0034-a — inter-location passage geometry). Same
  curated-config discipline: no `change_history`, delete-then-insert
  inside the caller's transaction. A door is the spatial manifestation of
  a `connects_to` edge (B1): rejected at write when no active edge touches
  both locations.
- `upsert_location_type(...)`           : per-row upsert of one
  `location_type_catalog` row (TICKET-0039, BRIEF-0039-a — classified
  interior/exterior type registry). Same curated-config discipline (no
  `change_history`), but NOT a full-replace: this is an upsert-one, never a
  `DELETE FROM location_type_catalog`. A decided classification is never
  overwritten with NULL.
- `upsert_conversation_window_config(...)` : upsert-one of the one
  `conversation_window_config` row per world (TICKET-0050, BRIEF-0050-a —
  creator-tunable NPC dialogue context window). Same curated-config
  discipline as `upsert_location_type`: no `change_history`, fetch-or-create,
  partial update (only non-None fields applied).
- `write_npc_schedule(...)`              : full-replace `npc_schedule` rows
  (TICKET-0074, BRIEF-0074-a — standing per-phase location default). Same
  curated-config discipline as `write_location_doors`: no `change_history`,
  delete-then-insert inside the caller's transaction. Sparse by decision
  (B1): an empty `rows` list is legal.
- `upsert_skill_rank(...)`              : upsert-one of a world's
  `skill_rank` row for one rank (TICKET-0106, BRIEF-0106-C — the rank's
  name and the default points to leave it). Same curated-config discipline
  as `upsert_conversation_window_config`: no `change_history`,
  fetch-or-create, never a DELETE.
"""

from __future__ import annotations

import math
from datetime import UTC, datetime
from typing import Optional

from sqlalchemy import text
from sqlmodel import Session, select

from ..encounters import record_encounter
from ..passages import record_passages
from ..models import (
    Character,
    ConversationWindowConfig,
    Door,
    Entity,
    LocationTypeCatalog,
    NpcPrice,
    NpcSchedule,
    Obstacle,
    ObstacleVertex,
    Relation,
    SCHEDULE_PHASES,
    SkillRank,
    World,
    WorldLaw,
)
from ..skill_ranks import MAX_RANK, RANKS
from ..zone_rules import require_visitable


def write_npc_prices(
    db: Session,
    *,
    entity: Character,
    prices: dict[str, int],
    changed_by: str,
) -> list[NpcPrice]:
    """Full-replace `npc_price` rows for one NPC. Caller adds the returned
    rows to the session and commits.

    Deletes every existing `npc_price` row for `entity`, then inserts one
    row per `(tag, amount)` pair — the same read-merge-write CONTRACT the
    Tarifs editor already had, now backed by a relational full-replace
    instead of a JSON blob reassignment.
    """
    clean: list[tuple[str, int]] = []
    for tag, amount in prices.items():
        tag = str(tag).strip()
        if not tag:
            raise ValueError("write_npc_prices: tag must be a non-empty string")
        if not isinstance(amount, int) or isinstance(amount, bool) or amount < 0:
            raise ValueError(f"write_npc_prices: amount for {tag!r} must be an int >= 0")
        clean.append((tag, amount))

    db.execute(text("DELETE FROM npc_price WHERE entity_id = :entity_id"), {"entity_id": entity.id})
    rows: list[NpcPrice] = []
    for tag, amount in clean:
        row = NpcPrice(world_id=entity.world_id, entity_id=entity.id, tag=tag, amount=amount)
        db.add(row)
        rows.append(row)
    return rows


def write_world_laws(
    db: Session,
    *,
    world: World,
    laws: list[str],
    changed_by: str,
) -> list[WorldLaw]:
    """Full-replace `world_law` rows for one world. Caller adds the
    returned rows to the session and commits.

    Strips empties; `position` is list order (no reordering UI exists
    today).
    """
    clean = [law.strip() for law in laws if law and law.strip()]

    db.execute(text("DELETE FROM world_law WHERE world_id = :world_id"), {"world_id": world.id})
    new_rows: list[WorldLaw] = []
    for position, law in enumerate(clean):
        row = WorldLaw(world_id=world.id, position=position, text_=law)
        db.add(row)
        new_rows.append(row)
    return new_rows


def write_location_obstacles(
    db: Session,
    *,
    world_id: str,
    location_id: str,
    obstacles: list[list[tuple[float, float]]],
    changed_by: str,
) -> list[Obstacle]:
    """Full-replace `obstacle` + `obstacle_vertex` rows for one location.
    Caller adds the returned rows to the session and commits.

    Each item in `obstacles` is an ordered list of `(x, y)` vertex tuples
    forming one closed polygon — validated all-or-nothing before any write:
    each obstacle needs >= 3 vertices, and every coordinate must be a finite
    float (NaN/inf rejected). `vertex_order` is emitted by enumeration
    (0..n-1), so contiguity is by construction. NO bounds-containment
    validation here — the collision endpoint (ticket 0030) is the sole judge
    of space.
    """
    clean: list[list[tuple[float, float]]] = []
    for polygon in obstacles:
        if len(polygon) < 3:
            raise ValueError(
                f"write_location_obstacles: obstacle has {len(polygon)} vertex/vertices, needs >= 3"
            )
        vertices: list[tuple[float, float]] = []
        for x, y in polygon:
            fx, fy = float(x), float(y)
            if not (math.isfinite(fx) and math.isfinite(fy)):
                raise ValueError(f"write_location_obstacles: non-finite vertex ({x!r}, {y!r})")
            vertices.append((fx, fy))
        clean.append(vertices)

    db.execute(
        text(
            "DELETE FROM obstacle_vertex WHERE obstacle_id IN "
            "(SELECT id FROM obstacle WHERE location_id = :location_id)"
        ),
        {"location_id": location_id},
    )
    db.execute(
        text("DELETE FROM obstacle WHERE location_id = :location_id"),
        {"location_id": location_id},
    )

    new_obstacles: list[Obstacle] = []
    for vertices in clean:
        obstacle = Obstacle(world_id=world_id, location_id=location_id)
        db.add(obstacle)
        new_obstacles.append(obstacle)
        for vertex_order, (x, y) in enumerate(vertices):
            db.add(ObstacleVertex(obstacle_id=obstacle.id, vertex_order=vertex_order, x=x, y=y))
    return new_obstacles


def _validate_doors_payload(
    db: Session,
    *,
    world_id: str,
    location_id: str,
    doors: list[dict],
) -> list[tuple[str, float, float]]:
    """All-or-nothing validation for a `write_location_doors` payload. Returns
    the cleaned `(target_location_id, x, y)` tuples, or raises `ValueError` on
    the first offending item -- non-empty target, no self-target, no duplicate
    target within one payload, finite coordinates, the target is an active
    location of the same world, and (B1) an active `connects_to` relation
    touches both endpoints. READ ONLY: performs no write. Extracted verbatim
    from `write_location_doors` at TICKET-0038 to hold R1 (80-line ceiling);
    the delete-then-insert stays in the writer.
    """
    clean: list[tuple[str, float, float]] = []
    seen_targets: set[str] = set()
    for item in doors:
        target_location_id = str(item.get("target_location_id") or "").strip()
        if not target_location_id:
            raise ValueError("write_location_doors: target_location_id must be a non-empty string")
        if target_location_id == location_id:
            raise ValueError("write_location_doors: a door cannot target its own location")
        if target_location_id in seen_targets:
            raise ValueError(f"write_location_doors: duplicate target_location_id {target_location_id!r}")
        seen_targets.add(target_location_id)

        fx, fy = float(item.get("x")), float(item.get("y"))
        if not (math.isfinite(fx) and math.isfinite(fy)):
            raise ValueError(f"write_location_doors: non-finite point ({item.get('x')!r}, {item.get('y')!r})")

        target = db.get(Entity, target_location_id)
        if (
            target is None
            or target.type != "location"
            or target.status != "active"
            or target.world_id != world_id
        ):
            raise ValueError(
                f"write_location_doors: target_location_id {target_location_id!r} is not an active "
                "location of this world"
            )

        # B1 gate: an active connects_to relation must touch both endpoints,
        # in either column order — read both orders exactly as
        # play.py:847 _location_neighbours does. Not refactored to share
        # code (decision D1 of BRIEF-19 stands; this is the fourth
        # connects_to reader).
        rel_a = db.exec(
            select(Relation).where(
                Relation.type == "connects_to",
                Relation.entity_a_id == location_id,
                Relation.entity_b_id == target_location_id,
            )
        ).first()
        rel_b = db.exec(
            select(Relation).where(
                Relation.type == "connects_to",
                Relation.entity_a_id == target_location_id,
                Relation.entity_b_id == location_id,
            )
        ).first()
        if rel_a is None and rel_b is None:
            raise ValueError(
                f"write_location_doors: no active connects_to relation between {location_id!r} "
                f"and {target_location_id!r}"
            )

        clean.append((target_location_id, fx, fy))

    return clean


def write_location_doors(
    db: Session,
    *,
    world_id: str,
    location_id: str,
    doors: list[dict],
    changed_by: str,
) -> list[Door]:
    """Full-replace `door` rows for one location. Caller adds the returned
    rows to the session and commits.

    Each item is `{"target_location_id": str, "x": float, "y": float}` —
    validated all-or-nothing before any write: non-empty target, no
    self-target, finite coordinates, no duplicate target within one
    payload (defense in depth — `idx_door_target` is the structural
    guard), the target must be an active location of the same world, and
    (B1) an active `connects_to` relation must touch both `location_id`
    and `target_location_id` — a door is the spatial manifestation of a
    `connects_to` edge, never its source.

    # NO GEOMETRY VALIDATION HERE, BY DESIGN. This site does not check that
    # the door's point is inside bounds or outside an obstacle — not as an
    # oversight, and not merely because "the collision endpoint is the sole
    # judge of space" (write_location_obstacles' rule). A write-time
    # geometry check could not stay true: the creator may edit bounds or
    # obstacles afterwards and strand a door inside a wall without touching
    # this table. Only a READ-TIME fallback is sound, and it lives in
    # cockpit/spatial_doors.py::resolve_spawn (BRIEF-0034-b). The relational
    # gates above (target active, connects_to live) can go stale the same
    # way, which is why B1 pairs them with a read-time filter at the same
    # site. REPORT ONLY if this feels wrong during execution; do not add a
    # geometry check.
    """
    clean = _validate_doors_payload(
        db, world_id=world_id, location_id=location_id, doors=doors
    )

    db.execute(
        text("DELETE FROM door WHERE location_id = :location_id"),
        {"location_id": location_id},
    )

    new_doors: list[Door] = []
    for target_location_id, x, y in clean:
        row = Door(world_id=world_id, location_id=location_id, target_location_id=target_location_id, x=x, y=y)
        db.add(row)
        new_doors.append(row)
    return new_doors


def upsert_location_type(
    db: Session,
    *,
    world_id: str,
    name: str,
    classification: Optional[str],
    changed_by: str,
    default_width: Optional[float] = None,
    default_height: Optional[float] = None,
) -> LocationTypeCatalog:
    """Upsert one `location_type_catalog` row. Caller adds the returned row
    to the session and commits.

    Case-insensitive lookup by `(world_id, name)`. If a row exists, its
    `classification` is updated ONLY when the incoming `classification` is
    non-NULL — a decided classification is never overwritten with NULL. If
    none exists, a new row is inserted. This is an upsert-ONE, NOT a
    full-replace: never `DELETE FROM location_type_catalog`. `default_width`/
    `default_height` follow the same never-overwrite-with-NULL posture as
    `classification`, and must be both set or both NULL.
    """
    name = name.strip()
    if not name:
        raise ValueError("upsert_location_type: name must be a non-empty string")
    if classification not in ("interior", "exterior", None):
        raise ValueError(f"upsert_location_type: invalid classification {classification!r}")
    if (default_width is None) != (default_height is None):
        raise ValueError(
            "upsert_location_type: default_width and default_height must be both set or both NULL"
        )
    if default_width is not None and not (math.isfinite(default_width) and default_width > 0):
        raise ValueError("upsert_location_type: default_width must be a finite number > 0")
    if default_height is not None and not (math.isfinite(default_height) and default_height > 0):
        raise ValueError("upsert_location_type: default_height must be a finite number > 0")

    folded = name.casefold()
    existing = None
    for row in db.exec(
        select(LocationTypeCatalog).where(LocationTypeCatalog.world_id == world_id)
    ).all():
        if row.name.casefold() == folded:
            existing = row
            break

    if existing is not None:
        if classification is not None:
            existing.classification = classification
        if default_width is not None:
            existing.default_width = default_width
        if default_height is not None:
            existing.default_height = default_height
        db.add(existing)
        return existing

    new_row = LocationTypeCatalog(
        world_id=world_id, name=name, classification=classification,
        default_width=default_width, default_height=default_height,
    )
    db.add(new_row)
    return new_row


def upsert_conversation_window_config(
    db: Session,
    *,
    world_id: str,
    word_budget: Optional[int] = None,
    verbatim_turns: Optional[int] = None,
    summary_enabled: Optional[bool] = None,
) -> ConversationWindowConfig:
    """Upsert the one `conversation_window_config` row for `world_id`.
    Caller adds the returned row to the session and commits.

    Fetch-or-create; applies only the non-None fields (partial update) — an
    omitted field never overwrites the existing/default value. Rejects
    `word_budget <= 0` and `verbatim_turns <= 0` fail-closed, before any
    write. This is an upsert-ONE, NOT a full-replace (`upsert_location_type`
    precedent): never `DELETE FROM conversation_window_config`.
    """
    if word_budget is not None and word_budget <= 0:
        raise ValueError("upsert_conversation_window_config: word_budget must be > 0")
    if verbatim_turns is not None and verbatim_turns <= 0:
        raise ValueError("upsert_conversation_window_config: verbatim_turns must be > 0")

    existing = db.exec(
        select(ConversationWindowConfig).where(ConversationWindowConfig.world_id == world_id)
    ).first()

    if existing is not None:
        if word_budget is not None:
            existing.word_budget = word_budget
        if verbatim_turns is not None:
            existing.verbatim_turns = verbatim_turns
        if summary_enabled is not None:
            existing.summary_enabled = summary_enabled
        existing.updated_at = datetime.now(UTC)
        db.add(existing)
        return existing

    new_row = ConversationWindowConfig(
        world_id=world_id,
        **({"word_budget": word_budget} if word_budget is not None else {}),
        **({"verbatim_turns": verbatim_turns} if verbatim_turns is not None else {}),
        **({"summary_enabled": summary_enabled} if summary_enabled is not None else {}),
    )
    db.add(new_row)
    return new_row


def _require_standing_goal(db: Session, npc_id: str, standing_goal_id: str) -> None:
    # Raw SQL, not the NpcGoal ORM class: N1 (npc_goal_read.py) scopes
    # ORM/content access to context-assembly modules; a write-time FK
    # + business-rule probe is a different kind of access, same as
    # `write_npc_schedule`'s own DELETE.
    goal_row = db.execute(
        text("SELECT npc_id, kind FROM npc_goal WHERE id = :id"), {"id": standing_goal_id},
    ).first()
    if goal_row is None or goal_row.npc_id != npc_id or goal_row.kind != "standing":
        raise ValueError(
            f"write_npc_schedule: standing_goal_id {standing_goal_id!r} is not a "
            f"'standing' npc_goal belonging to {npc_id!r}"
        )


def write_npc_schedule(
    db: Session,
    *,
    world_id: str,
    npc_id: str,
    rows: list[dict],
    changed_by: str,
) -> list[NpcSchedule]:
    """Full-replace `npc_schedule` rows for one NPC. Caller adds the
    returned rows to the session and commits.

    Each item is `{"phase": str, "location_id": str, "standing_goal_id":
    str | None}` — validated all-or-nothing before any write: `phase` in
    `SCHEDULE_PHASES`; several items may share a phase, one per place (the
    NPC has no fixed place then, TICKET-0137), never the same place twice
    (defense in depth — `idx_npc_schedule_npc_phase_place` is the structural
    guard) and never two occupations for one phase;
    `location_id` resolves to an ACTIVE, non-zone location of the same world
    (zone: `ZoneRefusal`, a `ValueError`), and `standing_goal_id`, when
    present, is a `kind == "standing"` `npc_goal` row of `npc_id`.

    An empty `rows` list is legal and means "this NPC has no schedule" —
    the delete runs, nothing is inserted (B1, sparse table).
    """
    clean: list[tuple[str, str, Optional[str]]] = []
    occupations: dict[str, Optional[str]] = {}
    for item in rows:
        phase = str(item.get("phase") or "").strip()
        location_id = str(item.get("location_id") or "").strip()
        standing_goal_id = item.get("standing_goal_id") or None

        if phase not in SCHEDULE_PHASES:
            raise ValueError(f"write_npc_schedule: invalid phase {phase!r}")
        if any(phase == p and location_id == loc for p, loc, _goal in clean):
            raise ValueError(f"write_npc_schedule: the same place twice for {phase!r}")
        if occupations.setdefault(phase, standing_goal_id) != standing_goal_id:
            raise ValueError(f"write_npc_schedule: two occupations for {phase!r}")

        location = db.get(Entity, location_id)
        if (
            location is None
            or location.type != "location"
            or location.status != "active"
            or location.world_id != world_id
        ):
            raise ValueError(
                f"write_npc_schedule: location_id {location_id!r} is not an active "
                "location of this world"
            )
        require_visitable(db, location_id, what=f"Horaire ({phase})")

        if standing_goal_id is not None:
            _require_standing_goal(db, npc_id, standing_goal_id)
        clean.append((phase, location_id, standing_goal_id))

    _record_schedule_contacts(db, world_id=world_id, npc_id=npc_id, clean=clean)
    db.execute(text("DELETE FROM npc_schedule WHERE npc_id = :npc_id"), {"npc_id": npc_id})

    new_rows: list[NpcSchedule] = []
    for phase, location_id, standing_goal_id in clean:
        row = NpcSchedule(
            world_id=world_id,
            npc_id=npc_id,
            phase=phase,
            location_id=location_id,
            standing_goal_id=standing_goal_id,
        )
        db.add(row)
        new_rows.append(row)
    return new_rows


def _record_schedule_contacts(
    db: Session, *, world_id: str, npc_id: str, clean: list[tuple[str, str, Optional[str]]]
) -> None:
    """Before the old rows go: the encounters the new schedule makes, and the
    passages of every place the old or the new schedule names. A schedule
    names places without moving anyone, so naming a place and dropping it
    are both contacts of this moment (TICKET-0105, BRIEF-0105-B, L1)."""
    previous = db.exec(select(NpcSchedule.location_id).where(NpcSchedule.npc_id == npc_id)).all()
    _record_schedule_encounters(db, world_id=world_id, npc_id=npc_id, clean=clean)
    record_passages(db, world_id=world_id, entity_id=npc_id,
                    location_ids=list(previous) + [loc for _phase, loc, _goal in clean])


def _record_schedule_encounters(
    db: Session, *, world_id: str, npc_id: str, clean: list[tuple[str, str, Optional[str]]]
) -> None:
    """Record a `schedule` encounter between `npc_id` and every other NPC
    holding a row at the same exact `(location_id, phase)` (Q10a/Q11a)."""
    for phase, location_id, _goal in clean:
        others = db.exec(
            select(NpcSchedule.npc_id).where(
                NpcSchedule.world_id == world_id,
                NpcSchedule.location_id == location_id,
                NpcSchedule.phase == phase,
                NpcSchedule.npc_id != npc_id,
            )
        ).all()
        for other_id in set(others):
            record_encounter(
                db, world_id=world_id, a_id=npc_id, b_id=other_id, source="schedule",
            )


def upsert_skill_rank(
    db: Session,
    *,
    world_id: str,
    rank: int,
    label: str,
    points_to_next: Optional[int],
    trial_to_next: bool = False,
) -> SkillRank:
    """Upsert the `skill_rank` row of one (world, rank). Caller commits.

    `label` is stripped and must be non-empty; `points_to_next` is a
    positive integer below MAX_RANK and None at MAX_RANK (the table's own
    CHECK, raised here as `ValueError` before any write). Fetch-or-create:
    never a DELETE (TICKET-0106, BRIEF-0106-C).
    `trial_to_next`: leaving this rank asks a trial (TICKET-0116, B1); never
    at the top rank.
    """
    if not isinstance(trial_to_next, bool):
        raise ValueError(f"upsert_skill_rank: trial_to_next must be a boolean, got {trial_to_next!r}")
    if rank == MAX_RANK and trial_to_next:
        raise ValueError("upsert_skill_rank: the top rank has no trial")
    if rank not in RANKS:
        raise ValueError(f"upsert_skill_rank: rank {rank!r} is not one of {RANKS}")
    label = (label or "").strip()
    if not label:
        raise ValueError("upsert_skill_rank: label must be a non-empty string")
    if rank == MAX_RANK and points_to_next is not None:
        raise ValueError("upsert_skill_rank: the top rank has no next rank")
    if rank < MAX_RANK and (not isinstance(points_to_next, int) or isinstance(points_to_next, bool)
                            or points_to_next < 1):
        raise ValueError(f"upsert_skill_rank: points_to_next must be an integer >= 1, got {points_to_next!r}")
    row = db.exec(select(SkillRank).where(SkillRank.world_id == world_id, SkillRank.rank == rank)).first()
    if row is None:
        row = SkillRank(world_id=world_id, rank=rank, label=label, points_to_next=points_to_next,
                        trial_to_next=trial_to_next)
    else:
        row.label = label
        row.points_to_next = points_to_next
        row.trial_to_next = trial_to_next
        row.updated_at = datetime.now(UTC)
    db.add(row)
    return row

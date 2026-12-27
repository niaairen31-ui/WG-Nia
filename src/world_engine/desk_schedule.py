"""The desk's reads for « Changer l'horaire »: the moments of the day it may name, the places it may offer, and the schedule it proposes in words (TICKET-0137, A1, B2).

Reads only. A place offered is always one a character can stand in: a zone
is named by nobody's schedule (INV-21).
"""

from __future__ import annotations

from typing import Iterable, Optional

from sqlmodel import Session, select

from .desk_day import DeskDay
from .desk_questions import Candidate
from .lore_write_draft import named_entity_ids
from .models import SCHEDULE_PHASES, Character, Entity, Location
from .schedule_reads import schedule_rows
from .schedule_text import PHASE_LABELS_FR, occupation_text, slot_words
from .zone_rules import zone_ids

ALL_DAY = "journee"


def phases_of(moment: str) -> tuple[str, ...]:
    return SCHEDULE_PHASES if moment == ALL_DAY else (moment,)


def player_ids(db: Session, world_id: str) -> tuple[str, ...]:
    """The world's player characters: they have no schedule."""
    return tuple(db.exec(select(Character.id).where(
        Character.world_id == world_id, Character.character_type != "npc")).all())


def world_places(db: Session, world_id: str) -> list[Candidate]:
    """Every place of the world where someone can be, by name, with the zone
    it lies in."""
    zones = zone_ids(db, world_id)
    rows = db.exec(select(Entity, Location.parent_location_id).join(Location, Location.id == Entity.id).where(
        Entity.world_id == world_id, Entity.type == "location", Entity.status == "active")).all()
    names = {entity.id: entity.name for entity, _parent in rows}
    out = []
    for entity, parent in sorted(rows, key=lambda r: (r[0].name.casefold(), r[0].id)):
        if entity.id not in zones:
            out.append(Candidate(entity.id, f"{entity.name} ({names[parent]})" if parent in names else entity.name))
    return out


def _among(places: list[Candidate], ids: Iterable[Optional[str]]) -> list[Candidate]:
    by_id = {p.value: p for p in places}
    return [by_id[i] for i in dict.fromkeys(ids) if i in by_id]


def named_places(db: Session, day: DeskDay, places: list[Candidate], comment: str) -> list[Candidate]:
    """The places the comment itself names, in its order."""
    return _among(places, named_entity_ids(db, day.world_id, comment))


def likely_places(db: Session, day: DeskDay, places: list[Candidate], comment: str, passage: Optional[str]) -> list[Candidate]:
    """What to offer her first: the places the comment names, then its
    passage, then where the character stands, then the day's."""
    text = passage if passage is not None else "\n\n".join(day.passages)
    return _among(places, [*named_entity_ids(db, day.world_id, comment), *named_entity_ids(db, day.world_id, text),
                           day.location_id, *day.entity_ids])


def proposed_text(db: Session, npc_id: str, phases: Iterable[str], place_ids: list[str], occupation: Optional[str]) -> str:
    """The moments as they would read; without a new occupation each keeps
    its own."""
    names = [db.get(Entity, i).name for i in place_ids]
    lines = []
    for phase in phases:
        held = schedule_rows(db, npc_id, phase)
        doing = occupation or (occupation_text(db, held[0].standing_goal_id) if held else None)
        lines.append(f"{PHASE_LABELS_FR[phase].capitalize()} : {slot_words(names, doing)}")
    return "\n".join(lines)

"""Who is usually found where the day happens, when, and doing what: the narrator may then bring them in (TICKET-0137, C1).

The places are the one the character stands in, then those the day names.
Read from the schedules at resolution, so a schedule corrected at the desk
shows as soon as the day is replayed. A non-public NPC never appears
(INV-02), nor anyone's volition: only the occupation of his schedule.
"""

from __future__ import annotations

import dataclasses

from sqlmodel import Session

from .day_narration_guard import extract_names
from .day_resolve import FactSheet, NamedRef
from .models import Character, Entity
from .schedule_reads import schedules_at
from .schedule_text import occupation_text, when_fr

MAX_HABIT_PEOPLE = 8


def with_habits(db: Session, fact_sheet: FactSheet, character: Character) -> FactSheet:
    """`fact_sheet` with `habits`, its people and places made nameable; the
    same object when nobody is usually there."""
    places = [character.current_location_id, *(ref.entity_id for ref in fact_sheet.locations)]
    said: dict[str, dict[tuple[str, str], list[str]]] = {}
    for place_id in dict.fromkeys(p for p in places if p):
        for row in schedules_at(db, fact_sheet.world_id, place_id):
            if row.npc_id not in said and len(said) == MAX_HABIT_PEOPLE:
                continue
            doing = occupation_text(db, row.standing_goal_id) or ""
            said.setdefault(row.npc_id, {}).setdefault((place_id, doing), []).append(row.phase)
    if not said:
        return fact_sheet
    habits, names = [], set()
    for npc_id, slots in said.items():
        person = db.get(Entity, npc_id).name
        names.add(person)
        lines = []
        for (place_id, doing), phases in slots.items():
            place = db.get(Entity, place_id).name
            names |= {place} | extract_names(doing)
            lines.append(f"{when_fr(phases)}, « {place} »" + (f" : {doing}" if doing else ""))
        habits.append((NamedRef(npc_id, person), " ; ".join(lines)))
    return dataclasses.replace(fact_sheet, habits=tuple(habits),
                               authorised_names=fact_sheet.authorised_names | names)

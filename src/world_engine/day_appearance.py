"""What the day's character sees of the people the narrator may name: their `physique` and `tenue`, as he knows them (TICKET-0133, I1)."""

from __future__ import annotations

import dataclasses

from sqlmodel import Session

from .day_narration_guard import extract_names
from .day_resolve import FactSheet
from .facet_reads import joined, known_facts_of

APPEARANCE_FACETS: tuple[str, ...] = ("physique", "tenue")
MAX_APPEARANCE_CHARS = 400


def with_appearances(db: Session, fact_sheet: FactSheet, character_id: str) -> FactSheet:
    people = [(character_id, fact_sheet.character_name)]
    named = dict.fromkeys([*fact_sheet.npcs, *(ref for ref, _text in fact_sheet.habits)])
    people += [(ref.entity_id, ref.name) for ref in named if ref.entity_id != character_id]
    seen: list[tuple[str, str]] = []
    names: set[str] = set()
    for entity_id, name in people:
        text = joined(known_facts_of(db, perceiver_id=character_id, entity_id=entity_id,
                                     facets=APPEARANCE_FACETS), sep=" ")
        if not text:
            continue
        text = " ".join(text.split())[:MAX_APPEARANCE_CHARS]
        seen.append((name, text))
        names |= extract_names(text)
    if not seen:
        return fact_sheet
    return dataclasses.replace(fact_sheet, appearances=tuple(seen),
                               authorised_names=fact_sheet.authorised_names | names)

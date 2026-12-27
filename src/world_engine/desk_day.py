"""The day the desk reads: its passages as corrected, its people, its open germs, and the fiches a comment may be about (TICKET-0133).

Reads only. The world and the character come from the day, as the caller
resolved it; no active world is read here.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from sqlmodel import Session, select

from .atelier_reads import passages
from .day_narration import BAND_MARKERS
from .day_resolve import BLOCKED_BAND
from .desk_questions import MAX_CANDIDATES, Candidate
from .desk_reads import corrected_passages
from .facet_reads import facts_of
from .facets import DESCRIPTIVE_FACETS, FACETS
from .lore_write_draft import named_entity_ids
from .models import Batch, Character, Entity, PassPlay, ProposedMutation, World
from .writes.pipeline import read_latest_resolution

TYPE_LABELS_FR: dict[str, str] = {"character": "personne", "location": "lieu", "faction": "faction", "item": "objet"}
FACT_FACETS: tuple[str, ...] = tuple(name for name in FACETS if name in DESCRIPTIVE_FACETS)


@dataclass(frozen=True)
class DeskDay:
    world_id: str
    world_name: str
    character_id: str
    character_name: str
    batch_id: str
    day_number: int
    passages: tuple[str, ...]            # corrections included, in order
    entity_ids: tuple[str, ...]          # the day's fact sheet: persons, then places
    germs: tuple[tuple[str, str], ...]   # (mutation id, name), the open person germs
    location_id: Optional[str]           # where the character is
    steps: tuple[str, ...] = ()          # the objectives the day walked, in order

    def step_of(self, number: int) -> Optional[int]:
        """The step (position, 0 first) a passage tells: a step's text opens
        with its band marker and may run over several passages. None when
        the narrative has no markers."""
        opened = sum(self._marker(p) is not None for p in self.passages[:number])
        return opened - 1 if opened and opened <= len(self.steps) else None

    def is_blocked(self, position: int) -> bool:
        markers = [m for m in map(self._marker, self.passages) if m is not None]
        return markers[position] == BAND_MARKERS[BLOCKED_BAND]

    @staticmethod
    def _marker(passage: str) -> Optional[str]:
        return next((m for m in BAND_MARKERS.values() if passage.startswith(m)), None)

    def passage(self, number: Optional[int]) -> Optional[str]:
        return self.passages[number - 1] if number is not None and 1 <= number <= len(self.passages) else None


def open_germs(db: Session, pass_play_id: str) -> list[ProposedMutation]:
    """The day's `entity_creation` rows not yet realized nor rejected."""
    return list(db.exec(
        select(ProposedMutation)
        .where(ProposedMutation.pass_play_id == pass_play_id, ProposedMutation.mutation_type == "entity_creation",
               ProposedMutation.status.in_(("proposed", "approved")))
        .order_by(ProposedMutation.proposed_at, ProposedMutation.id)
    ).all())


def germ_name(mutation: ProposedMutation) -> str:
    payload = mutation.payload if isinstance(mutation.payload, dict) else {}
    return str(payload.get("name") or "").strip() or "personne sans nom"


def germ_place(db: Session, mutation_id: Optional[str]) -> Optional[str]:
    """Where the day met this person, or None."""
    mutation = db.get(ProposedMutation, mutation_id) if mutation_id else None
    payload = mutation.payload if mutation is not None and isinstance(mutation.payload, dict) else {}
    return payload.get("candidate_location_id")


def desk_day(db: Session, jdb: Session, pass_play: PassPlay) -> DeskDay:
    batch = db.get(Batch, pass_play.batch_id)
    character = db.get(Character, pass_play.character_id)
    sheet = (read_latest_resolution(pass_play) or {}).get("fact_sheet") or {}
    refs = [r["id"] for key in ("npcs", "habits", "locations") for r in sheet.get(key, [])]
    current = corrected_passages(jdb, batch.id, passages(batch.final_result))
    return DeskDay(
        world_id=character.world_id, world_name=db.get(World, character.world_id).name,
        character_id=character.id, character_name=db.get(Entity, character.id).name,
        batch_id=batch.id, day_number=batch.day_number, passages=tuple(p["text"] for p in current),
        entity_ids=tuple(dict.fromkeys(refs)),
        germs=tuple((m.id, germ_name(m)) for m in open_germs(db, pass_play.id)),
        location_id=character.current_location_id,
        steps=tuple(s["objective"] for s in sheet.get("steps", [])),
    )


def entity_candidates(db: Session, day: DeskDay, comment: str, passage: Optional[str],
                      types: tuple[str, ...] = tuple(TYPE_LABELS_FR), exclude: tuple[str, ...] = ()) -> list[Candidate]:
    """The fiches a comment may be about, the likeliest first: those it
    names, those its passage (or the whole narrative) names, the day's, the
    character, his place, then the world's factions."""
    text = passage if passage is not None else "\n\n".join(day.passages)
    character = db.get(Character, day.character_id)
    factions = db.exec(select(Entity.id).where(
        Entity.world_id == day.world_id, Entity.type == "faction", Entity.status == "active").order_by(Entity.name)).all()
    ordered = [*named_entity_ids(db, day.world_id, comment), *named_entity_ids(db, day.world_id, text),
               *day.entity_ids, day.character_id, character.current_location_id, *factions]
    out: list[Candidate] = []
    for entity_id in dict.fromkeys(i for i in ordered if i and i not in exclude):
        entity = db.get(Entity, entity_id)
        if entity is None or entity.status != "active" or entity.world_id != day.world_id or entity.type not in types:
            continue
        out.append(Candidate(entity.id, f"{entity.name} ({TYPE_LABELS_FR[entity.type]})"))
    return out[:MAX_CANDIDATES - 1]


def fact_candidates(db: Session, entity_id: str, facet: Optional[str] = None) -> list[Candidate]:
    """The descriptive facts of a fiche, « Facette : texte » (creator-only
    facts excluded, `facet_reads`)."""
    rows = facts_of(db, entity_id=entity_id, facets=(facet,) if facet else FACT_FACETS)
    return [Candidate(r.fact_id, f"{FACETS[r.facet].label} : {r.content}") for r in rows]


def facet_candidates(present: Optional[set[str]] = None) -> list[Candidate]:
    return [Candidate(name, f"{FACETS[name].label}. {FACETS[name].description}")
            for name in FACT_FACETS if present is None or name in present]

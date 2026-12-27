"""What an NPC's schedule says in words: a moment of the day, where he is then, and what he usually does there (TICKET-0137).

Reads only. The one module that turns `npc_schedule.standing_goal_id` into
its text for the day's narrator (`day_habits`) and for the desk's proposals:
a STANDING goal, the occupation anyone may see, never a volition.
"""

from __future__ import annotations

from typing import Iterable, Optional

from sqlmodel import Session, select

from .models import SCHEDULE_PHASES, Entity, NpcGoal
from .schedule_reads import schedule_rows

PHASE_LABELS_FR: dict[str, str] = {"matin": "matin", "apres-midi": "après-midi", "soir": "soir", "nuit": "nuit"}
WHEN_FR: dict[str, str] = {"matin": "le matin", "apres-midi": "l'après-midi", "soir": "le soir", "nuit": "la nuit"}
ALL_DAY_FR = "à toute heure"
NOTHING_FR = "rien de prévu"


def when_fr(phases: Iterable[str]) -> str:
    """« le matin et le soir »; every moment is « à toute heure »."""
    named = [WHEN_FR[p] for p in SCHEDULE_PHASES if p in set(phases)]
    if len(named) == len(SCHEDULE_PHASES):
        return ALL_DAY_FR
    return named[0] if len(named) == 1 else ", ".join(named[:-1]) + " et " + named[-1]


def occupation_text(db: Session, goal_id: Optional[str]) -> Optional[str]:
    """The occupation's words, None without one or once it is closed."""
    goal = db.get(NpcGoal, goal_id) if goal_id else None
    if goal is None or goal.kind != "standing" or goal.status != "active":
        return None
    return " ".join(goal.description.split())


def occupation_id(db: Session, npc_id: str, words: str) -> Optional[str]:
    """The NPC's active occupation already saying exactly this, or None."""
    wanted = " ".join(words.split()).casefold()
    goals = db.exec(select(NpcGoal).where(
        NpcGoal.npc_id == npc_id, NpcGoal.kind == "standing", NpcGoal.status == "active")
        .order_by(NpcGoal.created_at, NpcGoal.id)).all()
    return next((g.id for g in goals if " ".join(g.description.split()).casefold() == wanted), None)


def slot_words(place_names: list[str], occupation: Optional[str]) -> str:
    """One moment: its place, or « sans lieu fixe (…) », then the occupation."""
    if not place_names:
        return NOTHING_FR
    names = sorted(place_names, key=str.casefold)
    where = names[0] if len(names) == 1 else f"sans lieu fixe ({', '.join(names)})"
    return f"{where} — {occupation}" if occupation else where


def slots_text(db: Session, npc_id: str, phases: Iterable[str]) -> str:
    """The NPC's present schedule for these moments, one line each."""
    lines = []
    for phase in (p for p in SCHEDULE_PHASES if p in set(phases)):
        rows = schedule_rows(db, npc_id, phase)
        names = [db.get(Entity, r.location_id).name for r in rows]
        words = slot_words(names, occupation_text(db, rows[0].standing_goal_id) if rows else None)
        lines.append(f"{PHASE_LABELS_FR[phase].capitalize()} : {words}")
    return "\n".join(lines)

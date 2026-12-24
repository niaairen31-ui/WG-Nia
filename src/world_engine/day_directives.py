"""What a replayed day must obey: the dice it keeps and the action the creator declared impossible (TICKET-0134, A1, B1).

Pure: built by the replay from the day's own fact sheet, kept as JSON on
the journal's `desk_run`, read by `day_resolve.resolve_steps`. A step is
named by its position among the steps the day walks -- the same snapshot
gives the same steps in the same order -- and kept dice also check its
objective, so a roll never lands on another step.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

Dice = tuple[int, int]


@dataclass(frozen=True)
class DayDirectives:
    dice: tuple[tuple[str, Optional[Dice]], ...] = ()  # (objective, its roll) per step, in order
    blocked: Optional[tuple[int, str]] = None          # (position, why, in French)

    def dice_for(self, position: int, objective: str) -> Optional[Dice]:
        """The roll kept for that step, or None: it rolls."""
        if position >= len(self.dice) or self.dice[position][0] != objective:
            return None
        return self.dice[position][1]


def kept_from(fact_sheet: dict, blocked: Optional[tuple[int, str]]) -> DayDirectives:
    """The directives of a day replayed on its own plan and dice."""
    return DayDirectives(
        dice=tuple((s["objective"], tuple(s["dice"]) if s.get("dice") else None) for s in fact_sheet.get("steps") or []),
        blocked=blocked)


def as_json(directives: DayDirectives) -> dict[str, Any]:
    return {"dice": [[objective, list(roll) if roll else None] for objective, roll in directives.dice],
            "blocked": list(directives.blocked) if directives.blocked else None}


def from_json(raw: dict[str, Any]) -> Optional[DayDirectives]:
    """None when nothing constrains the day (its first run, or a new plan)."""
    dice = tuple((objective, tuple(roll) if roll else None) for objective, roll in raw.get("dice") or [])
    blocked = tuple(raw["blocked"]) if raw.get("blocked") else None
    return DayDirectives(dice, blocked) if dice or blocked else None

"""The desk's questions: each decision as one closed choice, worded once for the agent and the bench (TICKET-0133, C1, O1).

Pure: no database, no model. A builder takes `Candidate`s the code already
chose and codes them `<prefix>1`, `<prefix>2`... (a model never sees an
id); `resolve` turns the answered code back into the candidate, or None
for `NONE_KEY`. `MAX_CANDIDATES` plus the « none » option fill the 26
options a decision takes.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Optional

from .decision_client import Option, Question
from .desk_kinds import (
    INTENSITY_LABELS_FR, OUT_OF_LIST, OUT_OF_LIST_DESCRIPTION, RELATION_LABELS_FR, offered_kinds,
)

NONE_KEY = "aucun"
YES, NO = "oui", "non"
MAX_CANDIDATES = 25
MAX_LABEL_CHARS = 220

# O1: the same step, asked to the creator. `recit` is never asked.
ASKED_FR: dict[str, str] = {
    "sorte": "Quelle correction demandes-tu ?",
    "passage": "De quel passage parles-tu ?",
    "personne": "De quelle personne de la journée parles-tu ?",
    "fiche": "De quelle fiche parles-tu ?",
    "facette": "Quelle sorte d'information est-ce ?",
    "fait": "De quel fait parles-tu ?",
    "qui": "Qui ressent quelque chose ?",
    "envers": "Envers qui ?",
    "sentiment": "Quel sentiment ?",
    "force": "Avec quelle force ?",
}


@dataclass(frozen=True)
class Candidate:
    value: str   # the real id (or number, or facet name); never shown to the model
    label: str   # French


@dataclass(frozen=True)
class Coded:
    """A question over candidates, and the way back from its codes."""

    question: Question
    values: dict[str, Candidate]

    def resolve(self, key: str) -> Optional[Candidate]:
        return self.values.get(key)


def _short(text: str) -> str:
    folded = " ".join(text.split())
    return folded if len(folded) <= MAX_LABEL_CHARS else folded[: MAX_LABEL_CHARS - 1] + "…"


def coded(prefix: str, instructions: str, candidates: Iterable[Candidate], none_label: str) -> Coded:
    """At most `MAX_CANDIDATES`, first wins on a repeated value, `NONE_KEY` last."""
    values: dict[str, Candidate] = {}
    seen: set[str] = set()
    for candidate in candidates:
        if candidate.value in seen or len(values) == MAX_CANDIDATES:
            continue
        seen.add(candidate.value)
        values[f"{prefix}{len(values) + 1}"] = candidate
    options = tuple(Option(key, _short(c.label)) for key, c in values.items())
    if not options:
        raise ValueError("a coded question needs at least one candidate")
    return Coded(Question(instructions, options + (Option(NONE_KEY, none_label),)), values)


def state(comment: str, passage: Optional[str], *, day: Optional[str] = None,
          understood: Optional[dict] = None) -> dict:
    """What every decision reads: the comment, the passage it is attached
    to, the whole narrative when it is attached to the day, and what is
    already decided."""
    out: dict = {"commentaire": comment.strip()}
    if passage is not None:
        out["passage_commente"] = passage.strip()
    elif day is not None:
        out["recit_de_la_journee"] = day.strip()
    if understood:
        out["deja_decide"] = understood
    return out


def kind_question(has_germ: bool) -> Question:
    options = tuple(Option(k.key, f"{k.label}. {k.description} Exemple : « {k.example} »")
                    for k in offered_kinds(has_germ))
    return Question(
        "La créatrice du monde commente le récit d'une journée. Quelle correction demande-t-elle ?",
        options + (Option(OUT_OF_LIST, OUT_OF_LIST_DESCRIPTION),))


def narrative_question() -> Question:
    return Question(
        "Une fois cette correction faite dans les fiches, le passage commenté dit-il encore quelque chose "
        "de faux ?",
        (Option(YES, "Oui : le passage contredit la correction, il faut le réécrire."),
         Option(NO, "Non : le passage reste juste tel quel.")))


def entity_question(candidates: Iterable[Candidate], *, asking: str = "De qui ou de quoi parle la correction ?") -> Coded:
    return coded("e", asking, candidates, "Aucune de ces fiches.")


def passage_question(passages: list[str]) -> Coded:
    return coded("p", "De quel passage du récit parle le commentaire ?",
                 (Candidate(str(n), text) for n, text in enumerate(passages, start=1)), "Aucun de ces passages.")


def fact_question(candidates: Iterable[Candidate]) -> Coded:
    return coded("f", "Quel fait déjà écrit sur cette fiche la correction vise-t-elle ?", candidates,
                 "Aucun de ces faits.")


def facet_question(candidates: Iterable[Candidate]) -> Coded:
    return coded("t", "De quelle sorte d'information s'agit-il ?", candidates, "Aucune de ces sortes.")


def germ_question(candidates: Iterable[Candidate]) -> Coded:
    return coded("g", "De quelle personne sans fiche de la journée parle le commentaire ?", candidates,
                 "Aucune de ces personnes.")


def relation_question() -> Question:
    return Question("Que ressent la première personne envers la seconde, d'après le commentaire ?",
                    tuple(Option(key, label) for key, label in RELATION_LABELS_FR.items()))


def intensity_question() -> Question:
    return Question("Avec quelle force ?",
                    tuple(Option(key, label) for key, (_value, label) in INTENSITY_LABELS_FR.items()))

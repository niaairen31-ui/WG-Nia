"""The desk's words: the passage, the fact, the occupation, the name, the missing rule and the « Suivi » card a writing model gives once every choice is made (TICKET-0133).

Each function is one `prompt_call.call_json` on its own usage, its answer
checked by code; a wrong shape raises `LlmParseError`. Nothing is written.
"""

from __future__ import annotations

import re
from typing import Optional

from sqlmodel import Session

from . import prompt_call
from .day_narration_guard import extract_names
from .desk_kinds import DESK_KINDS
from .llm_parse import LlmParseError
from .lore_resolve import normalize_surface
from .ollama_client import chat

MAX_NAME_CHARS = 80
MAX_OCCUPATION_CHARS = 200
_MARKER = re.compile(r"^\s*(\[[^\[\]]*\])\s*")
_BLANK_LINES = re.compile(r"\n\s*\n+")


def _text(parsed: dict, key: str, usage: str) -> str:
    value = parsed.get(key)
    if not isinstance(value, str) or not value.strip():
        raise LlmParseError(f"{usage}: « {key} » est vide")
    return value.strip()


def clean_passage(written: str, original: str) -> str:
    """One passage, never two: blank lines folded, brackets dropped, and the
    original's band marker put back by code."""
    body = _BLANK_LINES.sub("\n", written.replace("[", "").replace("]", "")).strip()
    if not body:
        raise LlmParseError("desk_passage: « texte » est vide")
    marker = _MARKER.match(original)
    return f"{marker.group(1)} {body}" if marker else body


def new_names(written: str, *known: str) -> list[str]:
    """Names the rewrite uses that none of the `known` texts holds."""
    words = set(normalize_surface(" ".join(known)).split())
    return sorted(n for n in extract_names(written) if not set(normalize_surface(n).split()) <= words)


def write_passage(db: Session, world_id: str, *, passage: str, comment: str, correction: str) -> str:
    parsed = prompt_call.call_json(db, "desk_passage", {
        "passage": _MARKER.sub("", passage), "comment": comment, "correction": correction or "(aucune)",
    }, None, chat, world_id=world_id)
    return clean_passage(_text(parsed, "texte", "desk_passage"), passage)


def write_fact(db: Session, world_id: str, *, entity: str, facet: str, before: Optional[str], comment: str,
               passage: str) -> str:
    parsed = prompt_call.call_json(db, "desk_fact", {
        "entity": entity, "facet": facet, "before": before or "(rien d'écrit)", "comment": comment, "passage": passage,
    }, None, chat, world_id=world_id)
    return " ".join(_text(parsed, "texte", "desk_fact").split())


def write_name(db: Session, world_id: str, *, entity: str, comment: str) -> str:
    """The new name; it must be in the comment, as the creator wrote it."""
    parsed = prompt_call.call_json(db, "desk_name", {"entity": entity, "comment": comment}, None, chat,
                                   world_id=world_id)
    name = " ".join(_text(parsed, "nom", "desk_name").split())
    if len(name) > MAX_NAME_CHARS or normalize_surface(name) not in normalize_surface(comment):
        raise LlmParseError("desk_name: le nom rendu n'est pas dans le commentaire")
    return name


def write_occupation(db: Session, world_id: str, *, entity: str, when: str, before: str, comment: str,
                     passage: str) -> Optional[str]:
    """What the person usually does then, one short sentence; None when the
    comment only says where."""
    parsed = prompt_call.call_json(db, "desk_occupation", {
        "entity": entity, "when": when, "before": before, "comment": comment, "passage": _MARKER.sub("", passage),
    }, None, chat, world_id=world_id)
    words = parsed.get("occupation")
    if not isinstance(words, str):
        raise LlmParseError("desk_occupation: « occupation » n'est pas un texte")
    return " ".join(words.split())[:MAX_OCCUPATION_CHARS].rstrip(" .") or None


def write_rule(db: Session, world_id: str, *, comment: str, action: str, passage: str) -> dict[str, str]:
    """Why an action is impossible (`raison`, a clause the narrator reads)
    and the rule that would have said so (`compris`, `regle`)."""
    parsed = prompt_call.call_json(db, "desk_rule", {
        "comment": comment, "action": action, "passage": _MARKER.sub("", passage),
    }, None, chat, world_id=world_id)
    out = {key: _text(parsed, key, "desk_rule") for key in ("raison", "compris", "regle")}
    out["raison"] = " ".join(out["raison"].replace("[", "").replace("]", "").split()).rstrip(" .")
    return out


def write_card_text(db: Session, world_id: str, *, comment: str, passage: str) -> dict[str, str]:
    parsed = prompt_call.call_json(db, "desk_card", {
        "comment": comment, "passage": passage, "kinds": "\n".join(f"- {k.label}" for k in DESK_KINDS),
    }, None, chat, world_id=world_id)
    return {key: _text(parsed, key, "desk_card") for key in ("compris", "pourquoi", "sorte")}

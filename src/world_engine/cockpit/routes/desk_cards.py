"""The desk's « Suivi » cards: the requests outside the closed list, read and answered from the sandbox and from prod alike (TICKET-0133, C1, R2).

The one place prod touches the desk journal: it reads the cards and
writes their answer, nothing else. A journal that does not exist yet reads
as no card, and is never created from here.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from ...desk_reads import card_dict, cards
from ...desk_ticket import ticket_text
from ...journal_db import ensure_journal, journal_exists, open_journal
from ...models.journal import DeskCard
from ...writes.journal import decide_card

router = APIRouter()

CARD_NOT_FOUND = "Fiche introuvable."


@router.get("/api/desk/fiches")
def list_cards() -> dict:
    if not journal_exists():
        return {"cards": []}
    ensure_journal()
    with open_journal() as jdb:
        return {"cards": cards(jdb)}


def _answer(card_id: str, status: str) -> dict:
    if not journal_exists():
        raise HTTPException(status_code=404, detail=CARD_NOT_FOUND)
    ensure_journal()
    with open_journal() as jdb:
        card = jdb.get(DeskCard, card_id)
        if card is None:
            raise HTTPException(status_code=404, detail=CARD_NOT_FOUND)
        try:
            decide_card(jdb, card, status, ticket_text(card) if status == "acceptee" else None)
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        jdb.commit()
        return card_dict(card)


@router.post("/api/desk/fiches/{card_id}/accepter")
def accept_card(card_id: str) -> dict:
    """« Accepté »: the card keeps the text to paste in the chat."""
    return _answer(card_id, "acceptee")


@router.post("/api/desk/fiches/{card_id}/refuser")
def refuse_card(card_id: str) -> dict:
    return _answer(card_id, "refusee")

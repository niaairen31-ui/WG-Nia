"""The text « Accepter » gives on a « Suivi » card: one request outside the desk's list, or one missing rule (TICKET-0134), ready to paste in the planning chat (TICKET-0133, C1).

Pure: the card's own words in a fixed frame, no model. The frame names the
list as it stood, so the chat knows what the desk could already do.
"""

from __future__ import annotations

from .desk_kinds import DESK_KINDS
from .models.journal import DeskCard

TITLES: dict[str, str] = {
    "nouvelle_sorte": "Ajouter une sorte de correction au guichet",
    "regle_manquante": "Ajouter une règle manquante",
}

FRAMES: dict[str, tuple[str, str]] = {
    "nouvelle_sorte": ("Pourquoi la liste ne suffit pas", "La sorte qu'il imagine"),
    "regle_manquante": ("Pourquoi l'action aurait dû être impossible", "La règle qu'il imagine"),
}


def ticket_text(card: DeskCard) -> str:
    passage = card.passage_text or "(commentaire sur toute la journée)"
    kinds = ", ".join(k.label.lower() for k in DESK_KINDS)
    why, wanted = FRAMES[card.nature]
    return (
        f"J'ouvre un ticket : {TITLES[card.nature]} — {card.imagined_kind}\n\n"
        f"Ma demande, telle que je l'ai écrite :\n« {card.request} »\n\n"
        f"Où : monde {card.world_name}, {card.character_name}, jour {card.day_number}.\n"
        f"Le passage que je commentais :\n« {passage} »\n\n"
        f"Ce que l'agent a compris : {card.understood}\n"
        f"{why} : {card.reason}\n"
        f"{wanted} : {card.imagined_kind}\n\n"
        f"Ce que le guichet sait déjà faire : {kinds}.\n\n"
        "Fais la RECON sur main, dis-moi ce qui existe déjà pour écrire cela, puis propose-moi les choix à "
        "trancher en blocs A/B/C avant de rédiger le ticket."
    )

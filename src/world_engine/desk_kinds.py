"""The desk's closed list: every kind of correction the Atelier's agent may propose, and the confidence floor under which it asks the creator (TICKET-0133, C1, N1, O1).

Pure data, stdlib only: the bench script, the agent and the page's note
read the same entries, so the list Nia sees is the list the agent has. A
request that fits no kind is `OUT_OF_LIST`: it becomes a card in « Suivi ».
"""

from __future__ import annotations

from dataclasses import dataclass

OUT_OF_LIST = "hors_liste"

# O1: under this confidence, the desk asks the creator instead of choosing.
CONFIDENCE_FLOOR = 0.6


@dataclass(frozen=True)
class DeskKind:
    key: str
    label: str        # French, shown in the page's note and on a proposal
    description: str  # French, what the decision model reads
    example: str      # French, one request as the creator would write it
    needs_germ: bool = False  # offered only while the day has an open germ


DESK_KINDS: tuple[DeskKind, ...] = (
    DeskKind(
        "passage", "Réécrire un passage",
        "Changer seulement le texte du récit : le ton, la longueur, un détail de scène, un dialogue, "
        "ce qu'un personnage fait dans ce passage. Rien ne change dans les fiches du monde.",
        "Ajoute des détails sur l'odeur de l'atelier."),
    DeskKind(
        "fait_modifier", "Modifier un fait",
        "Corriger une information durable déjà écrite sur une fiche : la tenue, le physique, la "
        "description, l'histoire ou le caractère d'une personne, d'un lieu ou d'une faction.",
        "Sa cape est rouge, pas bleue."),
    DeskKind(
        "fait_ajouter", "Ajouter un fait",
        "Ajouter une information durable nouvelle sur une personne, un lieu, une faction, ou sur le monde "
        "en général.",
        "On sait que l'intendante collectionne les clés."),
    DeskKind(
        "fait_retirer", "Retirer un fait",
        "Enlever d'une fiche une information qui ne devrait pas y être, sans la remplacer.",
        "Enlève l'idée qu'il a peur du feu."),
    DeskKind(
        "horaire", "Changer l'horaire",
        "Dire où une personne se trouve d'habitude, ou ce qu'elle y fait d'habitude, à un moment de la "
        "journée : son horaire, sa routine, sa tournée, son poste, ses heures de travail.",
        "Le matin, la cuisinière prépare le pain au réfectoire."),
    DeskKind(
        "renommer", "Renommer",
        "Donner un autre nom à une personne, un lieu, une faction ou un objet qui existe déjà.",
        "Maître Oren devrait s'appeler Orven."),
    DeskKind(
        "relation", "Changer une relation",
        "Changer ce qu'une personne ou une faction ressent envers une autre : amitié, peur, rivalité, "
        "intérêt, ou sa force.",
        "Elle devrait se méfier de lui maintenant."),
    DeskKind(
        "personnage_creer", "Créer un personnage",
        "Faire exister une nouvelle personne qui n'a pas encore de fiche.",
        "Le vendeur mérite une vraie fiche."),
    DeskKind(
        "personnage_rattacher", "Rattacher à une fiche existante",
        "Dire qu'une personne sans nom de la journée est en fait quelqu'un qui a déjà une fiche.",
        "Le garde du portail, c'est Bram.", needs_germ=True),
    DeskKind(
        "action_impossible", "Déclarer une action impossible",
        "Dire qu'une action de la journée n'aurait jamais dû pouvoir se faire : le personnage n'en a pas la "
        "force, le rang, le droit ou le moyen, ou le monde ne le permet pas.",
        "Il n'aurait jamais dû pouvoir soulever ce rocher."),
)

KIND_BY_KEY: dict[str, DeskKind] = {kind.key: kind for kind in DESK_KINDS}

OUT_OF_LIST_LABEL = "Autre chose : envoyer dans « Suivi »"
OUT_OF_LIST_DESCRIPTION = (
    "Aucune de ces corrections ne convient : une règle générale du jeu ou du monde, un objet, de l'argent, "
    "une quête, une compétence, un rang, un nouveau lieu ou une nouvelle faction, supprimer quelqu'un."
)

RELATION_LABELS_FR: dict[str, str] = {
    "ally": "Alliance, amitié, confiance",
    "enemy": "Hostilité, rivalité",
    "fear": "Peur",
    "fascination": "Fascination, admiration",
    "shared_secret": "Complicité autour d'un secret",
    "instrumentalizes": "Se sert de l'autre",
    "interest": "Intérêt, curiosité",
    "indifference": "Indifférence",
    "rejection": "Rejet, mépris",
    "passive_attention": "Surveille de loin, méfiance",
    "other": "Autre sentiment",
}

INTENSITY_LABELS_FR: dict[str, tuple[int, str]] = {
    "faible": (25, "Faible"),
    "moyenne": (50, "Moyenne"),
    "forte": (75, "Forte"),
    "extreme": (95, "Extrême"),
}


def offered_kinds(has_germ: bool) -> tuple[DeskKind, ...]:
    """The kinds a comment may be read as: `needs_germ` ones only while the
    day has an open germ."""
    return tuple(kind for kind in DESK_KINDS if has_germ or not kind.needs_germ)

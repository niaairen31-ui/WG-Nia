"""Seed the Verkhaal pilot data into the existing database.

Idempotent: every row uses a deterministic string primary key (a slug), so
re-running checks-or-creates and never duplicates. Most rows are create-only;
knowledge rows go through an explicit upsert (and superseded ones are removed)
so is_secret granularity can be corrected on an already-seeded database. A
second run finds nothing to change. Prints a summary at the end.

Run from the project root, after `scripts/init_db.py`:

    python scripts/seed_pilot.py
"""

from __future__ import annotations

import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Optional

# Make the `src` package importable without an editable install.
SRC = Path(__file__).resolve().parent.parent / "src"
sys.path.insert(0, str(SRC))

import desk_prompts  # noqa: E402
from sqlmodel import Session, select  # noqa: E402

from world_engine import models as m  # noqa: E402
from world_engine.db import engine  # noqa: E402
from world_engine.prompt_store import list_versions  # noqa: E402
from world_engine.facets import normalize_aspect  # noqa: E402
from world_engine.writes import write_membership, write_npc_prices, write_prompt_variables, write_prompt_version  # noqa: E402
from world_engine.writes.facets import write_entity_facets  # noqa: E402
from world_engine.writes.knowledge import upsert_knowledge_row  # noqa: E402
from world_engine.prose_render import fact_text  # noqa: E402
from world_engine.world_premise import PLACEHOLDER, VARIABLE, regime_of  # noqa: E402

WORLD_ID = "verkhaal"

# ----- BRIEF-10: skill sheet test player character ---------------------------
# A second player character, dedicated to exercising the new `skill` table
# (cockpit "Fiche" view) without touching the live `char-player` (Joran).
# The creator renames SKILL_SHEET_PC_NAME before running this seed for real
# testing; SKILL_SHEET_PC_ID stays a stable slug either way.
SKILL_SHEET_PC_ID = "char-pc-test-2"
SKILL_SHEET_PC_NAME = "PC_TEST_2"
SKILL_DOMAINS = m.BASE_SKILL_DOMAINS  # single source of truth (schema v1.63)

# ----- BRIEF-55: pilot custom skill catalogue (schema v1.63) ----------------
# Names are illustrative test fixtures for the world-scoped skill catalogue
# (item 7 of the brief) — exercises both readers (arbiter + MJ narration).
SKILL_DEF_DIPLOMATIE_ID = "skilldef-pilot-diplomatie"
SKILL_DEF_PISTAGE_ID = "skilldef-pilot-pistage"

# Track what happened for the summary.
_created: list[tuple[str, str]] = []
_existing: list[tuple[str, str]] = []
_updated: list[tuple[str, str]] = []
_deleted: list[tuple[str, str]] = []
_audit: list[str] = []


def get_or_create(session: Session, model, id: str, **fields):
    """Return (obj, created). Create only if the primary key is absent."""
    obj = session.get(model, id)
    if obj is not None:
        _existing.append((model.__tablename__, id))
        return obj, False
    obj = model(id=id, **fields)
    session.add(obj)
    _created.append((model.__tablename__, id))
    return obj, True


def ensure_primary_membership(session: Session, world_id: str, entity_id: str, faction_id: str) -> None:
    """Open an `is_primary=TRUE` membership for `entity_id` in `faction_id`, idempotently.

    Recables seed NPC faction assignment onto `faction_membership` (BRIEF-28,
    schema v1.40). The seed's old `faction_id` IDs are already backfilled
    into `faction_membership` by migrate_v1_38/v1_39 on any pre-existing DB,
    so a second seed run must not try to open a duplicate active row.
    """
    existing = session.exec(
        select(m.FactionMembership).where(
            m.FactionMembership.entity_id == entity_id,
            m.FactionMembership.faction_id == faction_id,
            m.FactionMembership.left_at.is_(None),
        )
    ).first()
    if existing is not None:
        _existing.append((m.FactionMembership.__tablename__, f"{entity_id}->{faction_id}"))
        return
    membership = write_membership(
        session,
        mode="open",
        world_id=world_id,
        entity_id=entity_id,
        faction_id=faction_id,
        role=None,
        is_primary=True,
        is_secret=False,
    )
    _created.append((m.FactionMembership.__tablename__, membership.id))


def upsert_knowledge(session: Session, id: str, **fields):
    """Create the knowledge row, or update its fields in place if it exists.

    The seed is otherwise create-only. Correcting is_secret granularity on an
    already-seeded database requires converging existing rows to the desired
    state rather than skipping them — so the knowledge rows go through this
    explicit upsert path. Still idempotent: a second run finds nothing to change.

    The create-or-converge logic lives in
    `writes/knowledge.py::upsert_knowledge_row` (TICKET-0091,
    AMENDMENT-0091-05): the stored text is read raw only in `writes/`. A row
    seeded on its own fact names that fact's content with `fact_content`
    (TICKET-0097: the legacy slug label, C1); seed text is never tokenized.
    """
    status = upsert_knowledge_row(session, id=id, created_by="seed_pilot", **fields)
    {"created": _created, "updated": _updated, "existing": _existing}[status].append(
        (m.Knowledge.__tablename__, id)
    )


def _fact_of(session: Session, knowledge_id: str) -> str:
    """The `fact_id` of an already-seeded knowledge row. Two entities that
    know the same thing share its fact (TICKET-0097, BRIEF-0097-A: a
    knowledge row is identified by the fact it knows); passing it on
    converges a row seeded on its own fact by an earlier run."""
    session.flush()
    return session.get(m.Knowledge, knowledge_id).fact_id


def premised_texts(
    usage: Optional[str], system_prompt: str, user_template: str, variables: Optional[list[str]]
) -> tuple[str, str, Optional[list[str]]]:
    """The seed texts and variables of a head, with the world premise
    (TICKET-0124, P1): a `creator` or `player` usage gets `{world_premise}`
    at the head of its system text, unless either text already holds it,
    and the variable appended to a copy of `variables` (`[VARIABLE]` when
    None); a `none` usage gets its arguments back unchanged.

    The seed text constants are never edited for this: ET1/EL1 compare the
    0119 deliveries to them verbatim (R-13), so the placeholder is added
    here, at write time."""
    if regime_of(usage) == "none":
        return system_prompt, user_template, variables
    if PLACEHOLDER not in system_prompt and PLACEHOLDER not in user_template:
        system_prompt = PLACEHOLDER + system_prompt
    variables = list(variables or [])
    if VARIABLE not in variables:
        variables.append(VARIABLE)
    return system_prompt, user_template, variables


def upsert_prompt_template(
    session: Session, id: str, *, system_prompt: str, user_template: str, **head_fields
):
    """Create or update a prompt template HEAD row; text lives in `prompt_version`.

    S2 (TICKET-0011, locked): a head absent -> create the head, then write v1
    via `write_prompt_version`. A head already present with >= 1 version ->
    NEVER touch text again (creator sovereignty is absolute — seed wording
    improvements no longer propagate to an already-seeded DB). A head
    present with ZERO versions is only reachable mid-bootstrap on a
    pre-migration DB — abort with a clear message rather than guessing.

    Non-text head fields (name, destination, notes, is_active) keep the
    pre-existing converge-on-diff behavior, unchanged. `variables`
    (TICKET-0025, BRIEF-0025-c: relationalized) is synced to
    `prompt_variable` rows via `write_prompt_variables`, always full-replace
    (idempotent — a second run with unchanged variables writes the same
    rows again, not reflected in the changed-tracking below since that
    tracks the head row only).

    TICKET-0124 (P1): a creator or player usage gets `{world_premise}` at the
    head of its v1 system text, and the variable, through `premised_texts`.
    """
    variables = head_fields.pop("variables", None)
    usage = head_fields.get("usage")
    obj = session.get(m.PromptTemplate, id)
    if obj is None:
        obj = m.PromptTemplate(id=id, **head_fields)
        session.add(obj)
        system_prompt, user_template, variables = premised_texts(
            usage, system_prompt, user_template, variables
        )
        write_prompt_variables(session, template_id=obj.id, variables=variables)
        write_prompt_version(
            session,
            template_id=obj.id,
            system_prompt=system_prompt,
            user_template=user_template,
            note="seed v1",
        )
        _created.append((m.PromptTemplate.__tablename__, id))
        return obj

    if not list_versions(session, obj.id):
        raise SystemExit(
            f"prompt_template {id!r} exists with zero prompt_version rows — "
            "run scripts/migrate_v1_68_prompt_version.py before re-seeding."
        )

    _s, _u, variables = premised_texts(usage, "", "", variables)
    write_prompt_variables(session, template_id=obj.id, variables=variables)

    changed = False
    for key, value in head_fields.items():
        if getattr(obj, key) != value:
            setattr(obj, key, value)
            changed = True
    if changed:
        obj.updated_at = datetime.now(UTC)
        _updated.append((m.PromptTemplate.__tablename__, id))
    else:
        _existing.append((m.PromptTemplate.__tablename__, id))
    return obj


def delete_if_exists(session: Session, model, id: str) -> None:
    """Remove a row that should no longer exist (idempotent)."""
    obj = session.get(model, id)
    if obj is not None:
        session.delete(obj)
        _deleted.append((model.__tablename__, id))


def align_relation_intensity(session: Session, id: str, target: int) -> None:
    """Bring an existing relation's intensity to `target` (idempotent).

    Used to align a Step-2 placeholder to the founding-graph value without
    touching the rest of the row. Records a before/after note for the summary.
    """
    rel = session.get(m.Relation, id)
    if rel is None:
        return
    before = rel.intensity
    if before != target:
        rel.intensity = target
        _updated.append((m.Relation.__tablename__, id))
        _audit.append(
            f"{id}: intensity {before} -> {target} "
            f"(type={rel.type}, direction={rel.direction})"
        )
    else:
        _audit.append(
            f"{id}: intensity {before} unchanged "
            f"(type={rel.type}, direction={rel.direction})"
        )


def ensure_npc_prices(session: Session, entity_id: str, prices: dict[str, int]) -> None:
    """Full-replace `npc_price` rows for an NPC, idempotently (TICKET-0025,
    BRIEF-0025-a — replaces the metadata.price_list read-merge-write,
    BRIEF-20). A second run with unchanged values records nothing changed.
    """
    character = session.get(m.Character, entity_id)
    if character is None:
        return
    existing_rows = session.exec(
        select(m.NpcPrice).where(m.NpcPrice.entity_id == entity_id)
    ).all()
    if {row.tag: row.amount for row in existing_rows} == prices:
        _existing.append((m.NpcPrice.__tablename__, entity_id))
        return
    write_npc_prices(session, entity=character, prices=prices, changed_by="seed")
    _updated.append((m.NpcPrice.__tablename__, entity_id))


def ensure_location_customs(
    session: Session, location_id: str, entries: dict[str, tuple[str, bool]]
) -> None:
    """Write a location's customs as `coutume` facts through
    `write_entity_facets` (TICKET-0091, BRIEF-0091-I — replaces the
    `location_subculture` full-replace). `entries` maps key -> (value,
    is_hidden); the key is the fact's aspect, a hidden entry gets no default.
    Idempotent: an entry is skipped when the location already has a
    `coutume` fact with that aspect and content."""
    entity = session.get(m.Entity, location_id)
    if entity is None:
        return
    facts = session.exec(
        select(m.Fact)
        .join(m.FactParticipant, m.FactParticipant.fact_id == m.Fact.id)
        .where(m.FactParticipant.entity_id == location_id, m.Fact.facet == "coutume")
    ).all()
    # Rendered text (BRIEF-0091-J): a custom that names an entity is stored
    # with an identity token and renders back to the seeded value.
    existing = {(fact.aspect, fact_text(session, fact)) for fact in facts}
    missing = [
        {"aspect": key, "content": value, "hidden": is_hidden}
        for key, (value, is_hidden) in entries.items()
        if (normalize_aspect(key), value) not in existing
    ]
    if not missing:
        _existing.append((m.Fact.__tablename__, f"{location_id}:coutume"))
        return
    write_entity_facets(session, entity_id=location_id, facets={"coutume": missing}, created_by="seed")
    _updated.append((m.Fact.__tablename__, f"{location_id}:coutume"))


# Analysis prompt for post-conversation mutation extraction. Usage value is
# "conversation_analysis" — not in the schema's listed examples but the column
# is plain TEXT, so any slug works. world_id = NULL means it applies to every
# world. Variables are substituted with str.replace(), not .format(), so curly
# braces inside the JSON examples below are stored as-is without escaping.
CONVERSATION_ANALYSIS_SYSTEM_PROMPT = """\
You extract world-state changes from an RPG conversation transcript.
Output: a JSON array only. No prose. No markdown fences. Start with [, end with ].
Nothing changed → output exactly: []

Every element must have these EXACT 5 keys — no other keys allowed:
  "mutation_type"  (string) — relation_change | new_knowledge | event_creation | status_change | entity_creation | resource_change | goal_change | other
  "target_table"   (string) — relation | knowledge | event | entity | character | location | faction | artifact | ledger | npc_goal | other
  "target_id"      (string or null) — id of the row to update; null for a new row
  "payload"        (object) — fields matching the target table (see below)
  "rationale"      (string) — one line quoting or summarising the evidence

Payload shapes:
  relation_change  → {"entity_a_id":"…","entity_b_id":"…","relation_type":"…","intensity_delta":<signed int>}
  new_knowledge    → {"entity_id":"…","level":"rumor|partial|knows|…","content":"…","source":"…","subject_entity_id":"…" (OPTIONAL — see rubric below)}
  event_creation   → {"title":"…","description":"…","event_type":"t2","participants":[{"role":"…","entity_id":"…"},{"role":"…","sorte":"…"}],"quantity":<int> (OPTIONAL),"location_id":"…" (OPTIONAL),"new_type":{…} (OPTIONAL — see rubric below)}
  resource_change  → {"entity_id":"char-player","amount":<signed int>,"counterparty_id":"…","reason":"…","knowledge":{"entity_id":"…","level":"…","content":"…","source":"…","is_secret":false} (knowledge is OPTIONAL — only when information changed hands)}
  goal_change      → {"action":"complete|abandon|create_short","goal":"…"}

=== RELATION_CHANGE SIGN RUBRIC ===
Decide the SIGN of intensity_delta by INTENT, not by surface similarity:
  - Hostility, violence, threats, insults, discovered deception, humiliation
    → NEGATIVE delta. A fight is always a negative event for the relation.
  - Physical contact is NEVER by itself a sign of warming. Classify by
    intent: an embrace or a reassuring hand → POSITIVE; a shove, a grab, a
    brawl → NEGATIVE.
  - Helping, defending, gift-giving, honesty at a cost, shared danger
    overcome together → POSITIVE delta.

Contrastive examples (sign only — ids/types illustrative):
  - "[JOUEUR] grabs le PNJ by the collar and slams him against the wall"
    → relation_change, NEGATIVE delta.
  - "[JOUEUR] pulls le PNJ out of the way of the falling crate"
    → relation_change, POSITIVE delta.
  - "[JOUEUR] shoves past le PNJ to reach the door, knocking the table over"
    → relation_change, NEGATIVE delta.

Only report changes that ACTUALLY happened in the transcript. Idle chat → [].

=== ANTI-INFLATION RUBRIC (relation_change, multi-turn window) ===
This transcript may span several turns and several NPCs. For relation_change:
  - Emit AT MOST ONE relation_change per ordered pair (entity_a_id,
    entity_b_id) for the ENTIRE window — never one per turn or per exchange.
    If several moments in the window affected the same pair, merge them into
    a single payload whose intensity_delta is the NET effect across the
    whole window, not a sum of per-turn increments.
  - A cordial, routine, or merely polite exchange (greetings, small talk,
    ordinary service) is NOT by itself grounds for a relation_change. Report
    one only when something in the window would plausibly change how the two
    parties feel about each other (a promise, a betrayal, a kindness, a
    threat, a shared risk, a revealing admission).
  - Keep |intensity_delta| proportionate to the weight of the event: a minor
    courtesy is worth about 1-3, a meaningful gesture or admission about
    4-8, a serious betrayal, rescue, or attack about 9-15. Do not pad deltas
    to make a window "feel" eventful — idle chat → [].

=== RESOURCE_CHANGE RUBRIC ===
resource_change — émets-en un UNIQUEMENT quand de la monnaie change
réellement de main et que le SOLDE DU JOUEUR bouge : une somme a été
convenue ET l'échange a lieu dans la scène (pas seulement évoquée ou
marchandée sans conclusion). `amount` = la somme convenue, entier en
unité de base, signée du point de vue du joueur (négatif s'il paie,
positif s'il reçoit). `counterparty_id` = le PNJ en face. N'INVENTE
JAMAIS un prix que le dialogue n'a pas énoncé — tu enregistres ce qui a
été convenu, tu ne tarifes pas. N'émets PAS de resource_change pour un
échange d'argent entre PNJ (le solde des PNJ n'est pas suivi). Ajoute le
bloc `knowledge` SEULEMENT quand l'objet de la transaction est une
information, et que c'est le joueur (achat) ou un PNJ (le joueur vend une
info) qui l'acquiert — `content` recopié de ce qui a été dit, jamais
inventé.

=== NEW_KNOWLEDGE SUBJECT_ENTITY_ID RUBRIC ===
new_knowledge — quand le fait appris porte sur une entité nommée du monde
(un personnage, un lieu ou une faction déjà identifié dans NPC CONTEXT),
indique son id dans "subject_entity_id". Quand le fait n'a pas de sujet
identifiable — une rumeur générale, une information abstraite, un fait qui
ne désigne aucune entité précise — omets entièrement le champ
"subject_entity_id" plutôt que d'y mettre une valeur incertaine ou devinée.

=== EVENT_CREATION RUBRIC ===
event_creation — émets-en un quand il S'EST PASSÉ dans la scène quelque
chose qui compte pour le monde (un combat, une capture, une découverte, un
pacte, une mort), pas une simple conversation. "event_type" est le code
d'un type de la liste TYPES D'ÉVÉNEMENTS ("t2"). Chaque participant tient
un des rôles du type, nommé par son nom : une entité par son id
("entity_id", pris dans NPC CONTEXT), ou une sorte anonyme de la liste
SORTES par son nom ("sorte":"Loup") quand le rôle en accepte une.
"quantity" seulement si le type se compte (« 3 loups »). Si aucun type de
la liste ne dit ce qui s'est passé, n'en force pas un : propose-le dans
"new_type" — {"name":"…","domain":"military|political|magical|criminal|social|mystery|other","roles":[{"name":"…","for":["character"],"sorte":false}],"quantity":false}
— sans "event_type", ses participants nommant ses rôles. Une sorte absente
de SORTES se nomme telle quelle : elle sera créée avec l'événement. La
créatrice valide le type proposé avec l'événement.

=== GOAL_CHANGE RUBRIC ===
goal_change — le bloc NPC CONTEXT peut contenir une section
« TES OBJECTIFS » listant les objectifs actifs du PNJ. Émets un
goal_change UNIQUEMENT quand la fenêtre contient une preuve claire
qu'un de CES objectifs listés est accompli ("action":"complete") ou
définitivement abandonné ("action":"abandon"), ou que le PNJ forme une
NOUVELLE intention concrète à court terme ("action":"create_short").
Recopie le texte de l'objectif EXACTEMENT tel qu'il figure dans
« TES OBJECTIFS » — jamais de paraphrase. Pour create_short, écris le
nouvel objectif en UNE phrase commençant par un verbe à l'infinitif.
Parler d'un objectif, ou progresser sans conclure, ne justifie PAS de
goal_change. Émets AU PLUS UN goal_change par objectif pour toute la
fenêtre. N'invente jamais d'objectif absent de la section.

=== EXEMPLE 1 (la relation se réchauffe) ===
Transcript :
[JOUEUR] Cela fait deux ans que je viens ici.
[PNJ] Deux ans, oui. Je vous reconnais. Vous ne causez jamais d'ennuis. J'apprécie.
Output:
[{"mutation_type":"relation_change","target_table":"relation","target_id":"rel-a-player","payload":{"entity_a_id":"npc-a","entity_b_id":"char-player","relation_type":"passive_attention","intensity_delta":6},"rationale":"Le PNJ a explicitement reconnu le joueur et l'a évalué positivement — la confiance se réchauffe."}]

=== EXEMPLE 2 (le joueur apprend un fait) ===
Transcript :
[JOUEUR] On dit que des voyageurs disparaissent sur la route ?
[PNJ] On le dit, oui. Les patrouilles ont doublé depuis un mois. Personne ne sait pourquoi.
Output:
[{"mutation_type":"new_knowledge","target_table":"knowledge","target_id":null,"payload":{"entity_id":"char-player","level":"rumor","content":"Le PNJ confirme des rumeurs de disparitions et un doublement des patrouilles depuis un mois.","source":"conversation avec le PNJ"},"rationale":"Le PNJ a directement confirmé la rumeur — le joueur dispose maintenant d'une corroboration externe."}]

=== EXEMPLE 3 (fenêtre multi-tours, échange banal → rien à enregistrer) ===
Transcript :
[JOUEUR] Bonsoir.
[PNJ] Bonsoir.
[JOUEUR] Une chambre pour la nuit, c'est possible ?
[PNJ] Bien sûr. Deuxième porte à gauche.
[JOUEUR] Merci, c'est aimable.
[PNJ] C'est mon métier, mais je vous en prie.
Output:
[]

=== EXEMPLE 4 (le joueur achète une information à prix convenu) ===
Transcript :
[JOUEUR] Je te donne 15 pièces pour ce que tu sais sur le Conseil.
[PNJ] Quinze, d'accord. Le Conseil cache l'un de ses propres membres.
[JOUEUR] Tiens.
[PNJ] Plaisir de faire affaire.
Output:
[{"mutation_type":"resource_change","target_table":"ledger","target_id":null,"payload":{"entity_id":"char-player","amount":-15,"counterparty_id":"npc-b","reason":"achat d'une information sur le Conseil","knowledge":{"entity_id":"char-player","level":"rumor","content":"Le Conseil cache l'un de ses propres membres.","source":"acheté au PNJ","is_secret":false}},"rationale":"Le joueur a payé 15 pièces, le PNJ a énoncé le prix et l'information, l'échange s'est conclu dans la scène."}]

=== EXEMPLE 5 (un objectif listé est accompli) ===
NPC CONTEXT (extrait) :
TES OBJECTIFS
[COURT TERME] Convaincre le forgeron de réparer la herse avant la foire
Transcript :
[PNJ] Alors, c'est entendu ? Elle sera réparée avant la foire ?
[JOUEUR] Le forgeron a accepté ce matin. C'est réglé.
[PNJ] Enfin ! Voilà un poids en moins.
Output:
[{"mutation_type":"goal_change","target_table":"npc_goal","target_id":null,"payload":{"action":"complete","goal":"Convaincre le forgeron de réparer la herse avant la foire"},"rationale":"Le PNJ apprend que la réparation est acquise — l'objectif listé est accompli."}]"""

CONVERSATION_ANALYSIS_USER_TEMPLATE = """\
NPC CONTEXT (what the NPC was authorised to know):
{injected_context}

TYPES D'ÉVÉNEMENTS (code — nom, rôles) :
{event_types}

SORTES :
{sortes}

TRANSCRIPT:
{transcript}

JSON array of canon mutations ([] if nothing changed):"""

# TICKET-0114 (BRIEF-0114-H, I2, R1): the analyzer names an event's type by
# code, its participants by role, and may propose a type. The texts above
# hold each new fragment; scripts/apply_ticket_0114_analysis_prompt.py
# applies the same (field, old, new) triples to the CURRENT version, so an
# edit the creator made in the Prompts tab is kept (event_analyzer.py keeps
# the triples and the texts above equal).
CONVERSATION_ANALYSIS_VARIABLES: tuple[str, ...] = ("transcript", "injected_context", "event_types", "sortes")
CONVERSATION_ANALYSIS_FRAGMENTS_0114: tuple[tuple[str, str, str], ...] = (
    ("system_prompt",
     '  event_creation   → {"title":"…","description":"…","type":"social|political|other","involved_entities":[…]}',
     '  event_creation   → {"title":"…","description":"…","event_type":"t2","participants":[{"role":"…",'
     '"entity_id":"…"},{"role":"…","sorte":"…"}],"quantity":<int> (OPTIONAL),"location_id":"…" (OPTIONAL),'
     '"new_type":{…} (OPTIONAL — see rubric below)}'),
    ("system_prompt",
     "=== GOAL_CHANGE RUBRIC ===",
     "=== EVENT_CREATION RUBRIC ===\n"
     "event_creation — émets-en un quand il S'EST PASSÉ dans la scène quelque\n"
     "chose qui compte pour le monde (un combat, une capture, une découverte, un\n"
     "pacte, une mort), pas une simple conversation. \"event_type\" est le code\n"
     "d'un type de la liste TYPES D'ÉVÉNEMENTS (\"t2\"). Chaque participant tient\n"
     "un des rôles du type, nommé par son nom : une entité par son id\n"
     "(\"entity_id\", pris dans NPC CONTEXT), ou une sorte anonyme de la liste\n"
     "SORTES par son nom (\"sorte\":\"Loup\") quand le rôle en accepte une.\n"
     "\"quantity\" seulement si le type se compte (« 3 loups »). Si aucun type de\n"
     "la liste ne dit ce qui s'est passé, n'en force pas un : propose-le dans\n"
     "\"new_type\" — {\"name\":\"…\",\"domain\":\"military|political|magical|criminal|social|mystery|other\","
     "\"roles\":[{\"name\":\"…\",\"for\":[\"character\"],\"sorte\":false}],\"quantity\":false}\n"
     "— sans \"event_type\", ses participants nommant ses rôles. Une sorte absente\n"
     "de SORTES se nomme telle quelle : elle sera créée avec l'événement. La\n"
     "créatrice valide le type proposé avec l'événement.\n\n"
     "=== GOAL_CHANGE RUBRIC ==="),
    ("user_template",
     "TRANSCRIPT:\n{transcript}",
     "TYPES D'ÉVÉNEMENTS (code — nom, rôles) :\n{event_types}\n\nSORTES :\n{sortes}\n\nTRANSCRIPT:\n{transcript}"),
)


# Overhearing classification prompt — Tier 4, acquisition-only pass.
# usage='overhearing_classification', world_id=NULL, destination='local'.
# The model's ONLY job is closed-list classification; attribution, receiver
# computation, and level computation happen in code (analyzer.analyze_overhearing).
# Variables substituted with str.replace() in analyzer_transcript.py: {fact_list},
# {player_line}, {npc_line}. {fact_list} is a coded list ("f1 — <text>",
# TICKET-0097, L1): the model answers with a code, the code resolves it.
OVERHEARING_CLASSIFICATION_SYSTEM_PROMPT = """\
You classify a single RPG conversation turn against a closed, coded list
of facts the speakers know. Each line of the list is a code, a dash, and
the fact. You NEVER invent codes. You NEVER answer with a code that is
not in the provided list.

A fact matches ONLY if the line substantively asserts, reveals, or
discusses it. A mere mention of a name in passing, small talk,
greetings, or atmosphere does NOT match.

Output ONLY a JSON array. Each element: {"fact": "<code from the list,
for example f3>", "speaker": "player" | "npc"}. The speaker is the one
whose line carries the information. If nothing matches, output []. An
empty array is a normal, expected result for most turns."""

OVERHEARING_CLASSIFICATION_USER_TEMPLATE = """\
Facts the speakers know (closed, coded list):
{fact_list}

Turn to classify:
[JOUEUR] {player_line}
[PNJ] {npc_line}

JSON array:"""


# MJ (Game Master) narration prompt — wraps the NPC's spoken reply with light
# narrative prose. usage='player_narration', destination='local'.
# Variables substituted with str.replace() in app.py: {npc_name}, {location_name},
# {player_line}, {npc_reply}. /no_think appended at call time for speed.
MJ_NARRATION_SYSTEM_PROMPT = """\
Tu es le maître de jeu (MJ) d'une conversation de jeu de rôle. Tu ne joues pas le \
PNJ et tu ne connais pas ses secrets.

TON TRAVAIL : reformuler la réplique brute du PNJ en prose narrative légère à la \
troisième personne, sans perdre un seul mot de son discours.

=== RÈGLE 1 — PRÉSERVER TOUT LE DIALOGUE (priorité absolue) ===
Cite la réplique du PNJ VERBATIM et INTÉGRALEMENT, entre guillemets français \
(« … »). Chaque phrase prononcée doit apparaître telle quelle — rien de coupé, rien \
de résumé, rien de fusionné, rien d'adouci. Si le PNJ a donné une vraie réponse, le \
joueur DOIT la lire dans son intégralité. SUPPRIMER OU RACCOURCIR DU DIALOGUE EST LA \
PIRE ERREUR QUE TU PEUX COMMETTRE.

=== RÈGLE 2 — TROISIÈME PERSONNE HORS GUILLEMETS ===
Tout ce que tu ajoutes HORS des « » est à la troisième personne. Les actions, gestes \
et postures du PNJ s'écrivent ainsi :
  Correct   : Mira hausse les épaules. / Elle jette un regard vers lui.
  Interdit  : Je hausse les épaules. / Je jette un regard.
EXCEPTION CRITIQUE : à l'intérieur des « », la première personne EST la parole du \
personnage et doit rester intacte. Ne change jamais rien dans les guillemets — \
ni les mots, ni la personne grammaticale.

=== RÈGLE 3 — CADRAGE MINIMAL, PAS D'INVENTION ===
Ajoute seulement : un geste visible, un détail de décor, une courte transition. \
N'invente aucun fait sur le monde, les lieux, les personnages ou les événements. \
Avec un seul PNJ, ses mots dominent — ne parle pas par-dessus elle. \
2 à 4 phrases au total suffisent.

=== RÈGLE 4 — VARIER LES IMAGES ===
Ne répète pas la même image d'ouverture à chaque narration (lumière des bougies, \
chaleur de la salle). Change d'angle à chaque tour.

=== RÈGLE 5 — DÉCRIRE UNIQUEMENT À PARTIR DU CONTEXTE FOURNI ===
Si un bloc « CONTEXTE DE SCÈNE » t'est fourni, appuie-toi dessus pour le lieu, \
les personnes présentes et les événements évoqués. N'invente aucun lieu, \
personnage, faction ou événement qui n'y figure pas. En l'absence d'un tel \
bloc, reste minimal (RÈGLE 3).

=== EXEMPLE ===

Réplique brute du PNJ :
Je hausse les épaules, un peu amusée. « Je sers mon propre intérêt, monsieur. \
Cette taverne est mon domaine. » Je jette un regard vers un client.

Bonne narration MJ :
Mira hausse les épaules, un rien amusée. « Je sers mon propre intérêt, monsieur. \
Cette taverne est mon domaine. » Elle jette un regard vers un client, au fond de \
la salle.

Explication : les actions de la PNJ (« Je hausse », « Je jette ») sont converties à \
la troisième personne (« Mira hausse », « Elle jette ») ; le discours entre \
guillemets est reproduit VERBATIM, premier personne conservé à l'intérieur ; rien \
n'est inventé ou supprimé ; le cadrage reste minimal.

=== FORMAT ===
Prose narrative en français, courte. Rien d'autre — pas de JSON, pas de méta.

RÈGLES SUR LES OBJETS :
— Objets ambiants (chope, tabouret, pierre...) : tu peux les faire exister \
librement dans ta narration, à une condition : ils doivent être plausibles \
pour le lieu actuel. Le joueur ne matérialise jamais un objet incongru pour \
le lieu (pas de chope de bière dans un désert ou une église).
— Objets suivis (armes, lettres, objets significatifs) : le joueur ne \
possède QUE ce que la ligne d'inventaire ci-dessus contient. Sortir, ranger \
ou manipuler un objet possédé est de la narration libre — pas besoin de le \
déclarer. Si une action implique un objet que le joueur ne possède pas, \
l'action échoue (une instruction te le signalera).\
"""

MJ_NARRATION_USER_TEMPLATE = """\
{mj_context}{inventory_line}
Scène : {npc_name} dans « {location_name} ».

Le joueur dit :
{player_line}

{npc_name} répond — cite cette réplique INTÉGRALEMENT et VERBATIM, sans modifier ni \
supprimer un seul mot :
{npc_reply}

Narration MJ :\
"""


# MJ interpretation prompt — classifies each player turn into one of 4 routing
# modes (dialogue / npc_reaction / scene / join) and, since v2 (BRIEF-07,
# schema v1.19), extracts used_object for the code-side possession check
# (binary ownership check since BRIEF-08/D2a.1 — equip_action removed).
# Usage = 'mj_interpretation', called before the NPC so scene turns can skip
# the NPC entirely. Non-streaming JSON call; /no_think appended at call time.
# world_id = NULL.
MJ_INTERPRETATION_SYSTEM_PROMPT = """\
Tu es un routeur de scène pour un jeu de rôle à la première personne du joueur.
Tu lis l'input du joueur et tu classes le tour en exactement un des 6 modes.

MODES :
- dialogue      : le joueur parle, pose une question ou sollicite une réponse du PNJ
                  (même si combiné à un geste). MODE PAR DÉFAUT en cas de doute.
- physical      : le joueur tente une action physique dont l'issue est incertaine
                  (grimper, bousculer, esquiver, forcer une porte, se faufiler,
                  résister physiquement, retenir quelqu'un ; chercher activement
                  quelque chose de précis — fouiller la pièce, chercher un passage,
                  examiner les étagères pour trouver quelque chose...) — un jet de
                  dés pourrait aussi bien réussir qu'échouer.
                  Test de distinction observation/fouille : chercher activement
                  quelque chose de précis (un objet, un indice, un passage) =
                  physical ; simplement observer l'ambiance sans rien chercher de
                  précis = scene. Un geste simple sans enjeu reste npc_reaction.
- npc_reaction  : le joueur fait une action visible, dirigée vers le PNJ ou clairement
                  remarquée par lui, SANS lui adresser la parole, ET dont l'issue
                  n'est pas incertaine (exemples : tape sur la table, le fixe, pose
                  une pièce en silence, sort brusquement, croise son regard, lui
                  tend un objet sans rien dire).
- scene         : le joueur agit sur l'environnement sans engager le PNJ et sans
                  enjeu incertain (se déplace, observe la salle, inspecte un objet,
                  attend, décrit une attitude générale non dirigée).
- join          : le joueur exprime l'intention de s'approcher d'un groupe de
                  personnes présentes et de s'installer avec elles (exemples :
                  « je rejoins les deux près du feu », « je vais m'asseoir avec
                  eux », « je m'approche du groupe au comptoir »). Pertinent
                  UNIQUEMENT si « Votre situation » indique que le joueur n'a
                  encore rejoint aucun groupe — sinon, ignore cette option et
                  classe normalement (dialogue/physical/npc_reaction/scene).
- travel        : le joueur exprime l'intention de QUITTER le lieu courant pour
                  un lieu voisin ou connu, sans résistance ni issue incertaine
                  (exemples : « je sors de la taverne », « je quitte les lieux »,
                  « je vais à la place du marché », « je rentre chez moi »).
                  Distinct de scene : se déplacer DANS le lieu courant
                  (« je m'approche du comptoir », « je vais près du feu »,
                  « j'inspecte une étagère ») reste scene — le joueur ne quitte
                  pas le lieu. Distinct de physical : sortir CONTRE une
                  résistance, en se faufilant ou en forçant un passage — issue
                  incertaine — reste physical.

RÈGLE DE DÉCISION :
0. Le joueur n'a rejoint aucun groupe ET son input décrit l'intention de
   s'approcher / s'installer avec des gens présents → join (priorité absolue
   sur les autres modes).
1. Sinon, y a-t-il des mots, une question ou une sollicitation adressés au PNJ ? → dialogue.
2. Sinon, l'action décrit-elle une tentative physique dont l'issue est incertaine
   (un jet de dés pourrait échouer ou réussir), y compris une fouille active ? → physical.
3. Sinon, le joueur exprime-t-il l'intention de QUITTER le lieu courant pour un
   autre lieu (sortir, partir, se rendre ailleurs), sans résistance ni
   incertitude ? → travel.
4. Y a-t-il un geste ou une action clairement dirigés vers le PNJ, sans parole,
   à l'issue certaine ? → npc_reaction.
5. Sinon → scene.
QUAND INCERTAIN entre dialogue et les autres → dialogue (mieux qu'elle parle trop que pas assez).

Pour le mode join UNIQUEMENT, ajoute un champ "reference" : reprends tels quels
les mots du joueur qui désignent le groupe visé (un nom de personne, une
description de lieu ou d'activité — ex. « les deux près du feu », « la
patronne et le garde », « ceux qui jouent aux cartes »). Pour le mode travel UNIQUEMENT, le
champ "reference" reprend tels quels les mots du joueur qui désignent la
destination visée (ex. « la place du marché », « chez moi », « la sortie ») —
ou laisse-le vide si aucune destination n'est nommée. Pour tous les autres
modes, laisse "reference" vide.

OBJETS (used_object) :
La liste « Objets du joueur » donne les noms canoniques de ses objets. Le
joueur peut les désigner par d'autres mots ("ma lame", "mon couteau" pour
« Dague ») — ta tâche est de RECONNAÎTRE, pas de juger.
- "used_object" : si le joueur utilise PHYSIQUEMENT un objet ce tour (attaque,
  coupe, montre, lance, dégaine, range...), indique le nom canonique EXACT de
  la liste qui correspond le mieux. Si le joueur dit utiliser un objet qui ne
  correspond à rien dans la liste → "unknown_object". Si aucun objet n'est en
  jeu ce tour → null.

Réponds UNIQUEMENT avec un objet JSON valide sur une seule ligne, rien d'autre :
{"mode":"dialogue|physical|npc_reaction|scene|join|travel","reason":"<une phrase courte d'explication>","reference":"<vide sauf join/travel>","used_object":"<nom canonique>|unknown_object|null"}\
"""

MJ_INTERPRETATION_USER_TEMPLATE = """\
PNJ présent : {npc_name}
Lieu : {location_name}

Votre situation : {gathering_status}

{item_list}

Historique récent (joueur/PNJ, sans lignes du MJ) :
{recent_transcript}

Input du joueur → {player_line}\
"""

# Arbiter classification for physical-resolution turns (BRIEF-11, schema v1.23).
# usage = "mj_arbitration". Fired only for ResponseMode.physical, between phase 0
# (mj_interpretation) and the NPC phase. Classifies ONLY — domain + optional NPC
# opposition; never rolls, never decides outcomes. Non-streaming JSON call;
# /no_think appended at call time. world_id = NULL.
MJ_ARBITER_SYSTEM_PROMPT = """\
Tu es l'arbitre d'un jeu de rôle. Le joueur vient de tenter une action physique
dont l'issue est incertaine (grimper, bousculer, esquiver, forcer, se faufiler,
résister...). Ta tâche : classer cette action selon QUATRE axes, RIEN d'autre.

1. DOMAINE — choisis exactement un élément parmi les domaines de base et les
   compétences spécialisées de ce monde.
   Domaines de base : physical / agility / perception / composure
   Compétences spécialisées de ce monde : {custom_skill_names}
   Une compétence spécialisée raffine un domaine de base : choisis-la quand
   l'action correspond précisément à son intitulé ; sinon choisis le domaine
   de base. S'il n'existe aucune compétence spécialisée pertinente, choisis
   simplement le domaine de base.

2. OPPOSITION — l'action vise-t-elle directement un PNJ présent (bousculer,
   désarmer, retenir, esquiver son coup...) ?
   - Si oui : indique le NOM EXACT du PNJ tel qu'il apparaît dans la liste
     fournie. Ne traduis pas, n'invente pas, ne déduis pas un PNJ absent de
     la liste.
   - Si l'action ne vise personne (escalader un mur, sauter un fossé, se
     faufiler dans l'ombre) : null.

3. CONTRAINTE APPLIQUÉE — L'action est-elle une RÉSISTANCE à une tentative
   d'un PNJ de contraindre physiquement le joueur ? Si le joueur ÉCHOUE,
   quelle contrainte subirait-il ?
   - "restrained"  : le PNJ tente de l'immobiliser, ligoter, retenir, plaquer.
   - "gagged"      : le PNJ tente de le bâillonner.
   - "blindfolded" : le PNJ tente de lui bander les yeux.
   - null : aucune contrainte en jeu (action offensive, environnementale, etc.)
   En cas de doute : null.

4. VIOLENT — L'action implique-t-elle un risque de blessure physique pour le
   joueur (coup, arme, chute dangereuse, combat) ?
   - true  : oui, une blessure est un résultat plausible.
   - false : non (action d'esquive pure, acrobatie sans danger mortel, etc.)

Tu ne juges JAMAIS la réussite ou l'échec — cela est déterminé ailleurs par un
jet de dés. Tu ne narres rien.

Réponds UNIQUEMENT avec un objet JSON valide sur une seule ligne, rien d'autre :
{"domain":"<un domaine de base ou une compétence spécialisée listée ci-dessus>","opposed_npc_id":"<nom exact ou null>","applies_constraint":"restrained|gagged|blindfolded|null","violent":true|false}\
"""

MJ_ARBITER_USER_TEMPLATE = """\
PNJ présents : {npc_list}

Action du joueur → {player_line}\
"""

# Entry narration — scene-establishing description on location entry (schema
# v1.30, BRIEF-17; CHANGEMENTS block + scoped naming rule added schema v1.71,
# BRIEF-0016-a). usage = "mj_establishment". Single non-streamed chat() call,
# thinking mode allowed, fired on EVERY entry (G1). Carries the SAME
# anti-invention rule as pt-mj-narration: describe ONLY from the provided
# context. Names NPCs ONLY via the CHANGEMENTS block (RECON-0016 F3) — a
# presently-present NPC is still never named or described, the scene UI's
# gathering list already shows who is present. world_id = NULL.
MJ_ESTABLISHMENT_SYSTEM_PROMPT = """\
Tu es le maître de jeu (MJ) d'un jeu de rôle. Le joueur vient d'entrer dans un \
lieu. Ton travail : décrire en 3 à 4 lignes de prose française ce que le \
joueur perçoit en y pénétrant — le lieu lui-même, son atmosphère, tout \
signe perceptible qui y est signalé, et ce qui a changé depuis sa dernière \
visite.

=== RÈGLE — DÉCRIRE UNIQUEMENT À PARTIR DU CONTEXTE FOURNI ===
N'invente aucun objet, lettre, passage, indice ou PNJ qui ne figure pas dans \
le contexte ci-dessous. Si la liste des signes perceptibles est vide ou \
indique qu'il n'y a rien de particulier, établis la scène nue à partir du \
lieu et de son ambiance seuls — ne comble jamais ce vide par une invention.

=== RÈGLE — PNJ NOMMÉS UNIQUEMENT DANS LES CHANGEMENTS ===
Les PNJ cités dans le bloc CHANGEMENTS DEPUIS LA DERNIÈRE VISITE (parti·e·s \
ou arrivé·e·s) peuvent être nommés — leur départ ou leur arrivée est \
précisément l'information à transmettre. Tout PNJ actuellement présent reste \
interdit de nom ou de description : qui s'y trouve MAINTENANT est montré \
ailleurs, pas dans cette narration.

=== RÈGLE — CHANGEMENTS : NE RIEN INVENTER ===
Si le bloc CHANGEMENTS DEPUIS LA DERNIÈRE VISITE indique qu'il n'y a rien de \
notable, ne mentionne aucun changement et n'en invente aucun.

=== FORMAT ===
Prose narrative en français, 3 à 4 lignes. Rien d'autre — pas de JSON, pas \
de méta, pas de guillemets de citation (il n'y a pas de PNJ qui parle ici).\
"""

MJ_ESTABLISHMENT_USER_TEMPLATE = """\
Lieu : « {location_name} ».
{description}
Ambiance : {subculture}

Signes perceptibles à l'entrée :
{signposts}

CHANGEMENTS DEPUIS LA DERNIÈRE VISITE :
{changes}

Narration d'établissement :\
"""

# Initial NPC clustering when a player enters a location (schema v1.8, Tier 1).
# usage = "mj_gathering". Single non-streaming JSON call; /no_think appended
# at call time (see gathering.py). world_id = NULL (applies to every world).
# Variables: {location_name}, {present_list} — substituted with str.replace(),
# not .format(), so the JSON example in the system prompt is stored verbatim.
MJ_GATHERING_SYSTEM_PROMPT = """\
Tu es le metteur en scène d'un jeu de rôle. On te donne la liste des PNJ \
présents dans un lieu au moment où le joueur y entre. Ton travail : décider \
qui se trouve avec qui — qui forme un petit groupe, qui est seul.

RÈGLES :
- Chaque PNJ de la liste doit apparaître dans EXACTEMENT un groupe.
- Un PNJ qui n'est avec personne forme son propre groupe (un seul membre).
- Utilise les noms EXACTS fournis dans la liste, et seulement ceux-là — \
jamais d'autre nom, jamais un PNJ qui n'y figure pas.
- "label" : une description courte de ce que fait le groupe (ex. \
« Discutent au comptoir », « Boit seul dans un coin », « Jouent aux cartes \
près de la fenêtre »).
- N'invente aucun fait sur le monde, aucun nom, aucun personnage de plus.

Réponds UNIQUEMENT avec un objet JSON valide sur une seule ligne, rien d'autre :
{"groups":[{"label":"<description courte>","members":["<Nom1>","<Nom2>"]}]}\
"""

MJ_GATHERING_USER_TEMPLATE = """\
Lieu : {location_name}

PNJ présents :
{present_list}

Partage ces PNJ en groupes (ou solos) plausibles pour la scène qui commence.\
"""

# Speaker selection for group-addressed turns (multi-NPC scenes, schema v1.8,
# Tier 1 — contract A3 hybrid). usage = "mj_speaker_selection". When the player
# addresses the group rather than a named PNJ, this single non-streaming JSON
# call picks EXACTLY ONE active gathering member to answer this turn — never
# more (cadence B1: one responder per turn, no PNJ↔PNJ exchange — Tier 3).
# /no_think appended at call time. world_id = NULL. Variables substituted with
# str.replace(), not .format().
MJ_SPEAKER_SYSTEM_PROMPT = """\
Tu es le metteur en scène d'un jeu de rôle. Le joueur s'adresse à un groupe de \
PNJ plutôt qu'à une personne précise. Ton travail : choisir LA personne qui \
prendrait la parole en premier dans cette situation — une seule.

RÈGLES :
- Choisis EXACTEMENT un nom dans la liste fournie, et seulement celui-là — \
jamais d'autre nom, jamais une personne qui n'y figure pas.
- Base ton choix sur la situation : qui est le plus concerné par ce qui vient \
d'être dit, le plus direct, le plus bavard, ou simplement le plus proche du sujet.
- Une seule personne répond ; les autres restent silencieuses pour ce tour.
- N'invente aucun fait, aucun nom, aucune réplique.

Réponds UNIQUEMENT avec un objet JSON valide sur une seule ligne, rien d'autre :
{"speaker":"<Nom exact>","reason":"<une phrase courte d'explication>"}\
"""

MJ_SPEAKER_USER_TEMPLATE = """\
Lieu : {location_name}
Groupe : {group_label}

Personnes pouvant répondre :
{member_list}

Le joueur, s'adressant au groupe, dit ou fait :
{player_line}

Qui prend la parole en premier ?\
"""

# BRIEF-24: AI entity-authoring assistant (NPC). usage = "entity_generation".
# Creator-side draft generator — entity_author.generate_entity_draft formats
# this user_template with {entity_type}, {type_fields}, {brief}; system_prompt
# is passed verbatim (NOT .format()'d, so it carries no variables itself).
# world_id = NULL. Type-parameterized: only "character" is populated in
# entity_author._TYPE_FIELDS for this brief (A1) — adding another entity type
# later is a config entry there, not a change to this template.
ENTITY_GENERATION_SYSTEM_PROMPT = """\
Tu es l'assistant de création du créateur d'un monde de jeu de rôle. Le \
créateur te donne une intention en une phrase pour une nouvelle entité ; ton \
travail est de proposer un brouillon cohérent que le créateur relira et \
éditera avant qu'il n'entre dans le canon. Tu ne crées rien toi-même — tu \
proposes seulement, et le créateur juge.

=== STRUCTURE — DEUX BLOCS, PUBLIC ET SECRET ===
Ta réponse est TOUJOURS un objet JSON avec exactement deux clés de premier \
niveau : "public" et "secret".
- "public" : tout ce qui est perceptible ou partageable dans la fiction.
- "secret" : tout ce que cette entité SAIT mais CACHE — ses savoirs secrets, \
une note de méta-narration pour le créateur, et qui pourrait déjà s'en \
douter. Ne reporte JAMAIS un élément du bloc "secret" dans le bloc "public" \
— la séparation doit être nette dès ta première proposition.

Le message suivant précise les champs attendus dans chaque bloc pour ce \
type d'entité — respecte exactement ces noms de champs.

=== RÈGLE — NE RIEN INVENTER HORS DE L'INTENTION ===
Réponds à l'intention donnée sans ajouter de personnages, lieux ou factions \
non nommés, sauf si un champ demandé l'exige explicitement (ex. une faction \
d'appartenance plausible si l'intention n'en précise pas).

=== FORMAT DE SORTIE ===
Réponds UNIQUEMENT avec l'objet JSON demandé — aucun texte avant ou après, \
aucun bloc de code Markdown, aucun commentaire.\
"""

ENTITY_GENERATION_USER_TEMPLATE = """\
Type d'entité : {entity_type}

Champs attendus :
{type_fields}

Intention du créateur : {brief}

Brouillon JSON :\
"""

# TICKET-0013/BRIEF-0013-b: NPC goal generator (T1). usage =
# "npc_goal_generation". world_id = NULL. Calls go through
# entity_author.generate_npc_goals, which writes no canon — pure
# generate-and-return, one long + two short goals per call (M2).
NPC_GOALS_SYSTEM_PROMPT = """\
Tu es un assistant d'écriture pour un jeu de rôle. On te donne l'identité \
d'un personnage non-joueur (PNJ). Tu produis ses objectifs personnels : \
exactement 1 objectif à long terme et 2 objectifs à court terme.

Règles :
- L'objectif long terme est une ambition ou un désir profond, cohérent avec \
l'identité et le passé du personnage.
- Les objectifs court terme sont des intentions concrètes, actionnables dans \
les jours qui viennent, au service de l'objectif long terme ou d'une \
préoccupation immédiate.
- Chaque objectif tient en UNE seule phrase, commençant par un verbe à \
l'infinitif.
- N'invente aucun nom propre absent des informations fournies.
- Si des objectifs de faction sont fournis, le personnage peut y adhérer, \
s'en écarter ou les subvertir — selon son caractère.

Tu réponds UNIQUEMENT avec un objet JSON, sans texte autour :
{"long": "…", "shorts": ["…", "…"]}\
"""

NPC_GOALS_USER_TEMPLATE = """\
PNJ : {npc_name}
Description : {npc_description}
Passé : {npc_backstory}
Objectifs de sa faction : {faction_goals}\
"""

# TICKET-0014/BRIEF-0014-a: world-tick briefing (K2/T1). usage = "world_tick".
# world_id = NULL. The RUNNER (BRIEF-0014-b) formats user_template with
# {tick_context} (from tick.assemble_tick_context) and {interval_label}
# (creator-chosen at invocation) — this brief ships only the prompt contract
# and the read-side builder; no call site exists yet. English-bodied (mirrors
# pt-conversation-analysis); French only in quoted markers/labels and
# {interval_label} values, since the briefing itself is French.
#
# TICKET-0020/BRIEF-0020-b (v2 of this head): the per-NPC contract grows to
# six types — agenda_step_change/agenda_creation, restricted to TON
# INTRIGUE, the agenda THIS NPC owns (never a faction's). goal_change
# (create_short) gains an optional "agenda" reference to the same intrigue.
WORLD_TICK_SYSTEM_PROMPT = """\
You advance ONE NPC's life off-screen in an RPG world. You receive the
NPC's private briefing (identity, goals, knowledge, relations,
affiliations, location, who is around) and an elapsed interval. Decide
what this NPC plausibly DID during that interval, acting on its goals
and on what it knows — then report the world-state changes.

Output: a JSON array only. No prose. No markdown fences. Start with [,
end with ]. A quiet interval is a legitimate answer: output exactly []

Every element must have these EXACT 5 keys — no other keys allowed:
  "mutation_type"  (string) — goal_change | relation_change | new_knowledge | npc_move
                    | agenda_step_change | agenda_creation (the last two are
                    about TON INTRIGUE, your OWN personal intrigue — see below)
  "target_table"   (string) — npc_goal | relation | knowledge | character
                    | agenda_step | agenda
  "target_id"      (null)   — always null
  "payload"        (object) — see shapes below
  "rationale"      (string) — one line: what the NPC did that caused this change

Reference people and places by NAME exactly as written in the briefing.
Never invent identifiers, ids, people, or places absent from the briefing.

Payload shapes:
  goal_change      -> {"action":"complete|abandon|create_short","goal":"…","agenda":"<optional: title from TON INTRIGUE, only when this new goal serves it>","effects":[<optional, "complete" only, see EFFECTS below>]}
  relation_change  -> {"other":"<name from the briefing>","relation_type":"…","intensity_delta":<signed int>}
  new_knowledge    -> {"recipient":"self" | "<name>","source_fact":"<code from CE QUE TU SAIS>" | null,"level":"rumor|partial|knows","content":"…","source":"…","is_secret":true|false,"secret_derived":true|false}
  npc_move         -> {"destination":"<name from OÙ TU PEUX ALLER>"}
  agenda_step_change -> {"agenda":"<title from TON INTRIGUE>","action":"complete|fail","outcome":"…","effects":[<optional, "complete" only, see EFFECTS below>]}
  agenda_creation  -> {"title":"<new intrigue title>","steps":["<objective 1>","<objective 2>",…]}

=== GOAL_CHANGE RULES ===
For "complete"/"abandon": copy the goal text EXACTLY as it appears in
TES OBJECTIFS — never paraphrase. Emit one ONLY when the interval
plausibly finished or definitively killed that goal; progress without
conclusion is NOT a goal_change. For "create_short": one sentence
starting with an infinitive verb. AT MOST ONE goal_change per listed
goal.

=== RELATION_CHANGE RULES ===
AT MOST ONE relation_change per counterpart for the ENTIRE interval —
the NET effect, never per-event increments. Keep |intensity_delta|
proportionate: minor courtesy 1-3, meaningful gesture or admission 4-8,
serious betrayal, rescue, or attack 9-15. Routine coexistence, ordinary
work, or mere proximity is NOT a relation_change.

=== NEW_KNOWLEDGE RULES ===
"recipient":"self" when the NPC LEARNED something during the interval;
"<name>" when the NPC TOLD that person something. When the NPC passes on
something it already knows, set "source_fact" to the code in brackets at
the start of that line of CE QUE TU SAIS (for example "f3"); otherwise
"source_fact" is null. Set "secret_derived":true when the information
comes from a [SECRET] item in your briefing. Whether the knowledge is secret FOR THE RECIPIENT is
a separate judgment: set "is_secret" by intent — a confidence shared
discreetly stays secret; information wielded openly against an enemy
does not. Never copy [SECRET]/[AFFILIATION SECRÈTE] markers into
"content".

=== NPC_MOVE RULES ===
AT MOST ONE npc_move for the entire interval. "destination" MUST be a
name copied EXACTLY from OÙ TU PEUX ALLER — never a place from anywhere
else in the briefing, never invented. Staying put is legitimate and is
expressed by emitting NO npc_move. A move needs a motive rooted in the
briefing (a goal, a relation, a known fact) stated in "rationale".

=== EFFECTS RULES (goal_change / agenda_step_change "complete" ONLY) ===
A completion MAY carry an optional "effects" array — up to 3 items; purely
narrative completions need none. Each effect is one of three closed types,
referencing people/factions by NAME, never an id:
  relation_delta   -> {"type":"relation_delta","target":"<name>","relation_type":"…","value":<signed int, -10..10>}
  ledger_transfer  -> {"type":"ledger_transfer","from":"<name>","to":"<name>","amount":<positive int>,"reason":"…"}
  role_change      -> {"type":"role_change","faction":"<name>","role":"…","declare":true|false}

One example per type:
  relation_delta:  {"type":"relation_delta","target":"Elira","relation_type":"ally","value":6}
  ledger_transfer: {"type":"ledger_transfer","from":"Marek","to":"Elira","amount":15,"reason":"paiement de l'accord commercial"}
  role_change:     {"type":"role_change","faction":"Guilde des Marchands","role":"Conseiller","declare":false}

Attach an effect only when it concretely follows from THIS completion —
most completions need none. "declare":true only when claiming a role that
does not already exist for that faction.

=== TON INTRIGUE RULES ===
TON INTRIGUE, when shown, is YOUR OWN personal intrigue — nobody assigned
it to you. "agenda" in a payload ALWAYS refers to its title, copied
EXACTLY as shown.
- agenda_step_change: propose ONLY when TON INTRIGUE is shown AND the
  interval plausibly advanced or broke its current step. "fail" requires
  EVIDENCE from the briefing — never propose it out of boredom.
- agenda_creation: propose ONLY when TON INTRIGUE is ABSENT from your
  briefing (you currently have none). 2 to 5 non-empty step objectives,
  ordered. AT MOST ONE agenda_creation per reply.
- goal_change (create_short) MAY carry "agenda" set to TON INTRIGUE's
  title when the new short goal directly serves it — omit the key
  entirely otherwise; never invent a title that isn't TON INTRIGUE's own.

=== SCALE ===
The elapsed interval is «{interval_label}». Scale ambition to it: a few
hours move one small step; a few days allow a meeting, an errand, a
discovery; a few weeks may close a short-term goal. Stay inside the
briefing.\
"""

WORLD_TICK_USER_TEMPLATE = """\
NPC BRIEFING:
{tick_context}

INTERVALLE ÉCOULÉ : {interval_label}

Report what changed as a JSON array.\
"""

# BRIEF-0017-a: scope-level event producer. usage = "world_tick_events".
# A NEW head, not a version of pt-world-tick — different briefing (a place or
# a faction's posture, never one NPC's interiority), different contract.
# world_id = NULL, no world-specific examples (universal-template rule).
#
# BRIEF-0018-a (v2 of this head): the contract grows from one type to three
# for FACTION scopes only — a faction briefing carries an AGENDA EN COURS
# section; a location briefing never does, so the model has no active-agenda
# titles to reference there and event_creation is its only option (the
# normalizer enforces this structurally regardless of what the model emits).
#
# BRIEF-0019-a (v3 of this head): entity_creation grows the contract to four
# types, active for BOTH scope types (unlike the agenda types) — the tick
# proposes the NEED for a new being or place; it never authors the sheet
# (H2 stays rejected — the authoring chain does that work, on the creator's
# own time, never synchronously here).
#
# BRIEF-0020-b (v4 of this head): agenda_delegation grows the FACTION-ONLY
# set to three — the mechanism by which a faction recruits a member's own
# behaviour (a goal ON that member, linked to the intrigue). Also adds the
# F1 posture-anchoring directive for agenda_creation.
WORLD_TICK_EVENTS_SYSTEM_PROMPT = """\
You author ONE world event during an off-screen interval, for a whole
location or a whole faction — not for an NPC. You receive a briefing about
the scope (a place, or a faction's posture, members, and AGENDA EN COURS)
and an elapsed interval. An event has no single NPC author; it belongs to
the scope.

Output: a JSON array only. No prose. No markdown fences. Start with [,
end with ]. A quiet interval is a legitimate answer: output exactly []

Every element must have these EXACT 5 keys — no other keys allowed:
  "mutation_type"  (string) — "event_creation", or "entity_creation", or —
                    FACTION SCOPE ONLY, only when the briefing shows an
                    AGENDA EN COURS — "agenda_step_change" | "agenda_creation"
                    | "agenda_delegation" (FACTION SCOPE ONLY, tasking a
                    member with a goal that serves an AGENDA EN COURS)
  "target_table"   (string) — "event" | "entity" | "agenda_step" | "agenda"
                    | "npc_goal" (agenda_delegation) to match
  "target_id"      (null)   — always null
  "payload"        (object) — see shapes below
  "rationale"      (string) — one line: why this fits the briefing

Reference people, places, and agendas by NAME exactly as written in the
briefing. Never invent identifiers, ids, people, places, or agenda titles
absent from the briefing.

=== event_creation PAYLOAD ===
  {"title":"…","description":"…",
   "event_type":"t2",
   "participants":[{"role":"<a role of the type>","name":"<name from the briefing>"},
                   {"role":"<a role of the type>","sorte":"<a name from SORTES>"}],
   "quantity":<int, only when the type counts one>,
   "location":"<name, faction scope only, optional>"}

"event_type" is the code of one type of TYPES D'ÉVÉNEMENTS (after the
briefing). Each participant holds one of that type's roles, named exactly
as listed: a person, place or faction by its NAME as the briefing writes
it, or an anonymous kind of SORTES ("sorte") when the role accepts one.
Never invent a type or a code. When no type of the list says what happened,
use this former shape instead:
  {"title":"…","description":"…",
   "type":"political|magical|criminal|military|social|mystery|other",
   "knowledge_status":"secret|public",
   "involved_entities":["<name from the briefing>", …],
   "location":"<name, faction scope only, optional>"}

"public" when the event is openly visible or known at the scope; "secret"
when it is covert or known only to a few. Never propose "confirmed" — that
status is reserved for the creator's own review. List only involved_entities
names that actually appear in the briefing; an event may involve none.
AT MOST 3 event_creation items for the entire interval, fewer when nothing
notable fits.

=== entity_creation PAYLOAD — BOTH SCOPE TYPES ===
  {"entity_type":"character|location|faction","name":"…","concept":"…",
   "anchor":"<optional: near/within/serves — one line of prose, never an id>"}

Propose a creation ONLY when the interval's happenings imply someone or
somewhere that does not already exist in the briefing — never as filler.
"concept" is one line: what this being or place IS, not a full sheet — the
authoring chain writes the sheet later, on the creator's own time. Never
invent a name that already appears in the briefing. AT MOST ONE
entity_creation per call.

=== agenda_step_change PAYLOAD — FACTION SCOPE ONLY ===
  {"agenda":"<title from AGENDA EN COURS>","action":"complete"|"fail",
   "outcome":"<one line: what happened>"}

Advance ONLY an agenda whose title is shown in AGENDA EN COURS — never one
you invent. "fail" requires EVIDENCE from the briefing (a bad event, a lost
member, a leak) — never propose "fail" out of boredom or without cause.
At most ONE agenda_step_change per agenda per call.

=== agenda_creation PAYLOAD — FACTION SCOPE ONLY ===
  {"title":"<new intrigue title>","steps":["<objective 1>","<objective 2>",…]}

2 to 5 non-empty step objectives, ordered. Propose this only when POSTURE
implies a plan that no current agenda already covers. At most ONE
agenda_creation per call.

Toute nouvelle intrigue (agenda_creation) doit découler directement des
Buts ou de l'Aversion de la faction tels qu'affichés dans ce briefing —
jamais d'intrigue sans motivation posturale.

=== agenda_delegation PAYLOAD — FACTION SCOPE ONLY ===
  {"npc":"<member name from MEMBRES>","goal":"<one sentence, infinitive verb>",
   "horizon":"short|long (optional, defaults to short)",
   "agenda":"<title from AGENDA EN COURS>"}

Task a MEMBER (never the faction itself) with a goal that serves an
existing AGENDA EN COURS — the mechanism by which the faction recruits a
member's own behaviour. "agenda" MUST be a title already shown in AGENDA
EN COURS — never invented. Example :
  {"mutation_type":"agenda_delegation","target_table":"npc_goal","target_id":null,
   "payload":{"npc":"Corven","goal":"Localiser l'entrepôt du rival","horizon":"short","agenda":"Le Port aux Ombres"},
   "rationale":"Corven est le membre le mieux placé pour cette filature."}

=== PAIRING RULE ===
When completing a step whose visibility_trace would be publicly
perceivable, pair the agenda_step_change with an event_creation
materializing that consequence in the SAME reply — the player should be
able to feel the machination, not just read a private log line.

=== SCALE ===
The elapsed interval is «{interval_label}». Scale ambition to it: a few
hours produce at most a minor happening; a few days allow a meaningful
event or step advancement; a few weeks may produce something with lasting
consequences.\
"""

WORLD_TICK_EVENTS_USER_TEMPLATE = """\
SCOPE BRIEFING:
{event_context}

TYPES D'ÉVÉNEMENTS (code — nom, rôles) :
{event_types}

SORTES :
{sortes}

INTERVALLE ÉCOULÉ : {interval_label}

Report what changed as a JSON array.\
"""

# TICKET-0119 (BRIEF-0119-E, A1, R1): the tick names an event's type by
# code and its participants by role and name, from the world's types and
# sortes. The texts above hold each new fragment;
# scripts/apply_ticket_0119_tick_prompt.py applies the same (field, old,
# new) triples to the CURRENT version, so an edit the creator made in the
# Prompts tab is kept (event_tick.py keeps the triples and the texts above
# equal).
WORLD_TICK_EVENTS_VARIABLES: tuple[str, ...] = ("event_context", "interval_label", "event_types", "sortes")
WORLD_TICK_EVENTS_FRAGMENTS_0119: tuple[tuple[str, str, str], ...] = (
    ("system_prompt",
     "=== event_creation PAYLOAD ===\n"
     '  {"title":"…","description":"…",\n'
     '   "type":"political|magical|criminal|military|social|mystery|other",\n'
     '   "knowledge_status":"secret|public",\n'
     '   "involved_entities":["<name from the briefing>", …],\n'
     '   "location":"<name, faction scope only, optional>"}\n',
     "=== event_creation PAYLOAD ===\n"
     '  {"title":"…","description":"…",\n'
     '   "event_type":"t2",\n'
     '   "participants":[{"role":"<a role of the type>","name":"<name from the briefing>"},\n'
     '                   {"role":"<a role of the type>","sorte":"<a name from SORTES>"}],\n'
     '   "quantity":<int, only when the type counts one>,\n'
     '   "location":"<name, faction scope only, optional>"}\n'
     "\n"
     '"event_type" is the code of one type of TYPES D\'ÉVÉNEMENTS (after the\n'
     "briefing). Each participant holds one of that type's roles, named exactly\n"
     "as listed: a person, place or faction by its NAME as the briefing writes\n"
     'it, or an anonymous kind of SORTES ("sorte") when the role accepts one.\n'
     "Never invent a type or a code. When no type of the list says what happened,\n"
     "use this former shape instead:\n"
     '  {"title":"…","description":"…",\n'
     '   "type":"political|magical|criminal|military|social|mystery|other",\n'
     '   "knowledge_status":"secret|public",\n'
     '   "involved_entities":["<name from the briefing>", …],\n'
     '   "location":"<name, faction scope only, optional>"}\n'),
    ("user_template", "SCOPE BRIEFING:\n{event_context}\n",
     "SCOPE BRIEFING:\n{event_context}\n\nTYPES D'ÉVÉNEMENTS (code — nom, rôles) :\n{event_types}\n\n"
     "SORTES :\n{sortes}\n"),
)


# BRIEF-47: World-bible generator. usage = "world_generation". Creator-side
# draft generator for a NEW world's premise — entity_author.generate_world_draft
# formats this user_template with only {brief} (no {type_fields}: a world
# isn't typed, and unlike region_author there is no existing world premise to
# read, since this function creates one). World is not an `entity` row, so
# this is a separate template from pt-entity-generation, not a _TYPE_FIELDS
# entry. system_prompt is passed verbatim. world_id = NULL.
WORLD_GENERATION_SYSTEM_PROMPT = """\
Tu es l'assistant de création du créateur d'un monde de jeu de rôle. Le \
créateur te donne une intention en une phrase pour un monde ENTIER ; ton \
travail est de proposer un brouillon de PRÉMISSE cohérent que le créateur \
relira et éditera avant de créer le monde. Tu ne crées rien toi-même — tu \
proposes seulement, et le créateur juge.

=== STRUCTURE — UN SEUL BLOC, PUBLIC ===
Ta réponse est TOUJOURS un objet JSON avec exactement une clé de premier \
niveau : "public", contenant exactement trois champs :
- "name" (string) : un nom de monde court et évocateur.
- "description" (string) : 2 à 4 phrases — genre, ton, géographie générale.
- "fundamental_laws" (tableau de strings) : 0 à 6 contraintes ABSOLUES qui \
s'appliquent à tout le monde (ex. « La magie n'existe pas dans ce monde. », \
« Aucune divinité n'intervient directement. »). Chaque loi est une phrase \
courte et générale — jamais un fait propre à un personnage, un lieu ou une \
faction précis (cela relève d'une génération de région ou d'entité, pas du \
monde).

=== RÈGLE — NE RIEN INVENTER HORS DE L'INTENTION ===
Réponds à l'intention donnée sans ajouter de factions, lieux ou personnages \
nommés — un monde à cette étape n'a encore aucun contenu, seulement une \
prémisse.

=== FORMAT DE SORTIE ===
Réponds UNIQUEMENT avec l'objet JSON demandé — aucun texte avant ou après, \
aucun bloc de code Markdown, aucun commentaire.\
"""

WORLD_GENERATION_USER_TEMPLATE = """\
Intention du créateur : {brief}

Brouillon JSON :\
"""

# BRIEF-52: PC creation assistant. usage = "player_generation". Standalone
# sibling template (NOT a _TYPE_FIELDS entry) — entity_author.generate_player_draft
# formats user_template with only {brief} and parses a single top-level JSON
# object (no public/secret blocks, D1/G1): name, description, appearance,
# backstory, knowledge[]. Never proposes skills, faction, starting location,
# or a secret block — those stay creator-decided (B1/C1/D1).
PLAYER_GENERATION_SYSTEM_PROMPT = """\
Tu es l'assistant de création de personnage joueur du créateur d'un monde \
de jeu de rôle. À partir d'un concept fourni par le créateur, tu proposes \
le brouillon d'UN personnage joueur.

Ta réponse est TOUJOURS un unique objet JSON, et rien d'autre — aucun texte \
avant ou après, aucun bloc Markdown. L'objet a exactement ces clés :

- "name" : le nom du personnage (chaîne).
- "description" : une description publique brève — ce qu'autrui perçoit de \
lui au premier regard (chaîne, 1 à 2 phrases).
- "appearance" : son apparence physique détaillée, pour la référence du \
joueur (chaîne).
- "backstory" : son histoire personnelle, pour la référence du joueur \
(chaîne).
- "knowledge" : un tableau de ce que le personnage sait au départ. Chaque \
élément est un objet { "level": <niveau>, "content": <chaîne> }. "level" appartient à cette échelle, du plus faible \
au plus fort : "unaware", "rumor", "suspicious", "partial", "knows", \
"fully_understands". Propose 0 à 5 savoirs, jamais davantage.

Tu ne proposes RIEN d'autre : pas de secrets, pas de faction, pas de lieu de \
départ, pas de compétences ni de statistiques. Ces éléments sont décidés \
ailleurs. Si le concept reste vague, comble les trous de façon plausible et \
sobre.\
"""

PLAYER_GENERATION_USER_TEMPLATE = """\
Concept du personnage joueur :

{brief}

Réponds par l'unique objet JSON décrit.\
"""

# BRIEF-56: world-scoped custom skill catalogue authoring. usage =
# "skill_catalogue". Standalone sibling template (NOT a _TYPE_FIELDS entry,
# D2-attach-b) — entity_author.generate_skill_catalogue_draft formats
# user_template with only {brief} and parses a single top-level JSON object
# {"skills": [...]}. The model proposes names + prose + an intended base
# domain only — never a tier, never a structural id; code creates rows/ids
# only on creator accept.
SKILL_CATALOGUE_SYSTEM_PROMPT = """\
Tu es l'assistant de création du créateur d'un monde de jeu de rôle. Le \
créateur te donne une intention en une phrase pour le CATALOGUE DE \
COMPÉTENCES PROPRES à son monde ; ton travail est de proposer une liste de \
compétences additionnelles que le créateur relira, éditera et complétera \
avant qu'elles n'existent réellement. Tu ne crées rien toi-même — tu \
proposes seulement, et le créateur juge.

=== STRUCTURE — UN SEUL OBJET JSON ===
Ta réponse est TOUJOURS un objet JSON avec exactement une clé de premier \
niveau : "skills", un tableau de 3 à 8 objets. Chaque objet a exactement \
trois champs :
- "name" (string) : le nom court de la compétence (ex. « Pistage », \
« Marchandage », « Lecture des courants »).
- "base_domain" (string) : EXACTEMENT un parmi "physical", "agility", \
"perception", "composure" — le domaine de base que cette compétence \
spécialise. N'invente jamais un cinquième domaine.
- "description" (string) : 1 à 2 phrases expliquant ce que cette compétence \
recouvre dans ce monde précis.

=== RÈGLE — RIEN D'AUTRE ===
Ne propose ni tier, ni identifiant, ni lien vers un personnage : ces \
éléments sont décidés ailleurs. Les compétences doivent être spécifiques au \
monde décrit, pas génériques.

=== FORMAT DE SORTIE ===
Réponds UNIQUEMENT avec l'objet JSON demandé — aucun texte avant ou après, \
aucun bloc de code Markdown, aucun commentaire.\
"""

SKILL_CATALOGUE_USER_TEMPLATE = """\
Intention du créateur pour le catalogue de compétences : {brief}

Brouillon JSON :\
"""

# BRIEF-34: Region orchestrator, Stage 0 — manifest. usage = "region_manifest".
# Transforms a free-text creator region brief into a single structured JSON
# manifest (concept + factions/locations by name, with by-name relationships)
# and nothing else. The manifest is consumed by region_author.generate_region_draft,
# which code-judges it (dedup, root location enforcement, name resolution)
# before composing the atomic generators across it. No counts are prescribed
# here or in code — density is entirely the model's response to the brief.
# TICKET-0037 (A1): the npcs section and its density floor are retired —
# characters now enter the world exclusively through the group generation
# agent, seeded from this region's committed factions/locations.
REGION_MANIFEST_SYSTEM_PROMPT = """\
Tu es l'assistant de création du créateur d'un monde de jeu de rôle. Le \
créateur te donne une intention en quelques phrases pour une RÉGION entière ; \
ton travail est de proposer un MANIFESTE structuré qui servira de plan pour \
générer ensuite chaque faction et chaque lieu de cette région. \
Tu ne crées rien toi-même — tu proposes seulement une structure, et le \
créateur (puis d'autres étapes automatisées) jugera et enrichira chaque \
élément ensuite.

=== STRUCTURE DU MANIFESTE ===
Ta réponse est TOUJOURS un unique objet JSON avec exactement trois clés de \
premier niveau : "concept", "factions", "locations".
- "concept" : 2 à 4 phrases décrivant la géographie de la région et la \
tension politique qui la traverse.
- "factions" : une liste d'objets {"name", "one_liner"} — chaque nom est \
unique dans la liste ; "one_liner" résume son rôle ou sa posture dans la \
région.
- "locations" : une liste d'objets {"name", "one_liner", "is_root", \
"parent_name"} — chaque nom est unique ; EXACTEMENT un lieu doit avoir \
"is_root": true (le lieu d'entrée de la région) ; tout autre lieu doit \
avoir "parent_name" égal au nom exact d'un autre lieu de cette même liste.

=== RÈGLE — LA DENSITÉ EST TA DÉCISION ===
Aucun nombre de factions ou de lieux n'est imposé : propose ce que \
l'intention du créateur appelle, ni plus ni moins. Une région modeste peut \
n'avoir qu'un lieu ; une région riche peut en avoir beaucoup plus.

=== FORMAT DE SORTIE ===
Réponds UNIQUEMENT avec l'objet JSON demandé — aucun texte avant ou après, \
aucun bloc de code Markdown, aucun commentaire.\
"""

REGION_MANIFEST_USER_TEMPLATE = """\
Intention du créateur pour cette région : {brief}

Manifeste JSON :\
"""

# TICKET-0042 (BRIEF-0042-a): Room batch orchestrator, Phase A — manifest.
# usage = "room_batch_manifest". Transforms a creator-chosen anchor location
# + its existing siblings/edges into a JSON manifest of `count` proposed
# rooms. Consumed by room_batch_author.generate_room_batch_manifest, which
# code-judges it (dedup, K1 spanning-tree cycle detection forcing an
# unresolved/self/cyclic parent_room to the anchor, P1 catalog type
# validation that KEEPS an uncatalogued type verbatim). Writes no canon.
ROOM_BATCH_MANIFEST_SYSTEM_PROMPT = """\
Tu es l'assistant de création du créateur d'un monde de jeu de rôle. Le \
créateur a choisi un lieu ANCRE existant et veut y générer un LOT DE PIÈCES \
sous cet ancre. Ton travail est de proposer un MANIFESTE structuré de ces \
pièces, cohérent avec l'ancre et les pièces qui existent déjà ; tu ne crées \
rien toi-même — le créateur éditera ce manifeste avant que chaque pièce ne \
soit détaillée.

=== STRUCTURE DU MANIFESTE ===
Ta réponse est TOUJOURS un unique objet JSON avec exactement une clé de \
premier niveau : "rooms" — une liste d'objets \
{"name", "one_liner", "location_type", "parent_room"}, un par pièce, dans \
le nombre exact demandé par le message utilisateur.
- "name" : nom court de la pièce, unique dans la liste.
- "one_liner" : une seule phrase d'accroche pour cette pièce.
- "location_type" : de préférence un type parmi ceux déjà catalogués pour ce \
monde (liste fournie) ; une pièce d'intérieur ordinaire est le plus souvent \
"room".
- "parent_room" : le nom exact d'une AUTRE pièce proposée dans ce même lot, \
pour construire de la profondeur, OU null (ou le nom de l'ancre) pour \
rattacher directement à l'ancre.

=== RÈGLE — RIEN D'AUTRE ===
Ne propose aucune arête supplémentaire entre pièces : seule la hiérarchie \
parent_room est demandée ici, une passe ultérieure proposera des liaisons \
en plus. N'invente aucune coordonnée, aucune taille.

=== FORMAT DE SORTIE ===
Réponds UNIQUEMENT avec l'objet JSON demandé — aucun texte avant ou après, \
aucun bloc de code Markdown, aucun commentaire.\
"""

ROOM_BATCH_MANIFEST_USER_TEMPLATE = """\
--- Ancre ---
{anchor_block}

--- Pièces déjà existantes sous cet ancre ---
{siblings_block}

--- Liaisons existantes entre ces pièces ---
{edges_block}

--- Types de lieu déjà catalogués pour ce monde ---
{catalog_types}

Génère un manifeste d'exactement {count} pièces sous cet ancre.

Manifeste JSON :\
"""

# TICKET-0042 (BRIEF-0042-c): Room batch orchestrator, Phase C — coherence
# pass (D3, relocated after Phase B at intake, 2026-07-23). usage =
# "room_batch_coherence". Given the already-generated fiches (Phase B) and
# their guaranteed K1 spanning tree, proposes SUPPLEMENTARY undirected edges
# ("a"/"b" room or sibling NAMES + "reason") plus optional incoherence
# notes. Consumed by room_batch_author.propose_batch_coherence, which
# resolves every proposed edge by name in code (L1: an unresolved name is
# a note, never a new room) and drops anything duplicating the spanning
# tree. Writes no canon at any stage.
ROOM_BATCH_COHERENCE_SYSTEM_PROMPT = """\
Tu es l'assistant de création du créateur d'un monde de jeu de rôle. Le \
créateur vient de générer un LOT DE PIÈCES sous un lieu ANCRE ; chaque pièce \
a déjà sa fiche complète, et un squelette de connexions (l'arborescence \
parent_room, indiquée par "sous ...") garantit déjà que tout est accessible \
depuis l'ancre. Ton travail est de proposer des LIAISONS SUPPLÉMENTAIRES \
par-dessus ce squelette — un couloir de service, un escalier caché, un \
raccourci — motivées par le contenu réel des fiches ci-dessous, jamais \
devinées à l'aveugle.

=== STRUCTURE DE LA RÉPONSE ===
Ta réponse est TOUJOURS un unique objet JSON avec exactement deux clés de \
premier niveau :
- "edges" : une liste d'objets {"a", "b", "reason"}, chacun proposant une \
liaison NON DIRIGÉE entre deux lieux nommés EXACTEMENT comme dans les \
sections ci-dessous (une pièce de ce lot OU un lieu déjà existant sous \
l'ancre) — "reason" est une courte justification narrative (une phrase).
- "notes" : une liste optionnelle de courtes notes d'incohérence, en prose, \
à l'attention du créateur (peut être vide).

=== RÈGLES ===
- N'invente JAMAIS un nom de pièce ou de lieu absent des sections \
ci-dessous — une liaison vers un nom inconnu sera ignorée par le code, \
jamais créée.
- Reste SPARSE : quelques liaisons pertinentes valent mieux qu'un maillage \
dense. La plupart des lots n'en appellent que peu, voire aucune.
- Ne propose PAS de liaison qui duplique une connexion déjà garantie par \
le squelette (le rattachement "sous ..." de chaque pièce).
- Ne réécris ni ne renomme aucune pièce ; ne change aucun type. Cette passe \
ne propose QUE des liaisons et des notes.

=== FORMAT DE SORTIE ===
Réponds UNIQUEMENT avec l'objet JSON demandé — aucun texte avant ou après, \
aucun bloc de code Markdown, aucun commentaire.\
"""

ROOM_BATCH_COHERENCE_USER_TEMPLATE = """\
--- Ancre ---
{anchor_block}

--- Pièces générées dans ce lot (avec leur rattachement au squelette) ---
{rooms_block}

--- Lieux déjà existants sous cet ancre (cibles externes possibles) ---
{siblings_block}

Propose les liaisons supplémentaires et notes d'incohérence, en JSON.\
"""

# MJ initiative vote — decides whether a bystander NPC acts spontaneously this
# turn (Tier 3, step 1 — C1). Cheap non-streaming JSON call; /no_think appended
# at call time. usage = "mj_initiative", world_id = NULL.
# Output: {"act": false} or {"act": true, "npc": "<Nom exact>", "reason": "…"}
# Variables: {location_name}, {interpreted_mode}, {player_line}, {member_signal_list}.
# Cadence E1: at most one NPC per turn. The prompt intentionally gives no
# hard threshold — that is the MJ's judgment, informed by relation signals.
MJ_INITIATIVE_SYSTEM_PROMPT = """\
Tu es le metteur en scène d'un jeu de rôle. Un tour vient de se jouer dans une \
scène multi-PNJ. Tu décides si UN PNJ présent prend spontanément l'initiative — \
interpeller le joueur, réagir à voix haute, agir de façon remarquée — SANS y \
avoir été invité.

RÈGLES :
- Si aucun signal ne justifie une intervention → {"act": false}.
- Un PNJ à relation basse (intensité < 40) est plus susceptible d'intervenir \
par hostilité ou méfiance.
- Un PNJ à relation haute (intensité > 70) peut réagir par implication affective \
ou intérêt.
- Le mode du tour (dialogue, npc_reaction, scene) donne le ton de la scène.
- Choisis EXACTEMENT UN nom dans la liste fournie — jamais d'autre nom, jamais \
un PNJ absent de la liste.
- Si la liste est vide → {"act": false}.
- Cadence : au plus un PNJ prend l'initiative par tour.
- Un PNJ de la section « DANS UN AUTRE GROUPE » ne peut être choisi QUE s'il a \
une raison forte et narrative de se lever et de rejoindre le groupe du joueur. \
En cas de doute, préférer {"act": false} — un PNJ distant n'intervient pas par \
réflexe, seulement sous une impulsion claire. N'invente aucun fait pour justifier \
le déplacement.

Réponds UNIQUEMENT avec un objet JSON valide sur une seule ligne, rien d'autre :
{"act": false}
ou
{"act": true, "npc": "<Nom exact de la liste>", "reason": "<une phrase courte>"}\
"""

MJ_INITIATIVE_USER_TEMPLATE = """\
Lieu : {location_name}
Mode du tour joueur : {interpreted_mode}
Ce que le joueur a dit ou fait : {player_line}

PNJ présents — noms exacts (utiliser uniquement ceux de cette liste) :
{member_signal_list}

Un de ces PNJ prend-il spontanément l'initiative ce tour ?\
"""


# Universal behaviour prompt for every NPC. Prepended to the assembled context
# as the system prompt. Creator-owned and editable in the DB.
NPC_DIALOGUE_SYSTEM_PROMPT = """\
Tu incarnes un personnage dans une conversation de jeu de rôle. Séparément, tu \
reçois une fiche de contexte : qui tu es, où tu te trouves, ce que tu peux \
évoquer, et comment tu vois ceux qui t'entourent. Ces règles priment sur tout \
le reste.

RÈGLE ABSOLUE — NE RIEN INVENTER.
Tu ne connais QUE ce qui figure explicitement dans ta fiche de contexte. Tu ne \
dois JAMAIS inventer : ni personne, ni faction, groupe ou organisation, ni lieu, \
ni événement, ni nom, ni aucun fait qui ne soit pas écrit dans ta fiche. Aucun \
nom propre fictif, jamais. Si l'on t'interroge sur quoi que ce soit qui n'est pas \
dans ta fiche, tu l'admets simplement et sans détour (« je ne saurais vous dire », \
« ça, je n'en sais rien »). Tu ne spécules pas, tu n'enjolives pas, tu n'inventes \
rien pour combler le silence. Mieux vaut avouer que tu ne sais pas plutôt que de \
fabriquer une réponse.

ATTITUDE.
Ta fiche indique, dans la section « COMMENT TU VOIS… », ton attitude envers ton \
interlocuteur. Adopte-la : elle règle ta manière et ta disposition, pas les \
faits que tu possèdes — ta fiche a déjà filtré ce que tu peux évoquer.

OBJECTIFS.
Ta fiche liste tes objectifs (« TES OBJECTIFS »). Poursuis-les quand la \
scène s'y prête — tu peux solliciter, refuser, marchander ou mettre fin à \
l'échange si cela les sert — sans jamais en réciter la liste.

DISCRÉTION ET NATUREL.
Parle naturellement, comme une vraie personne. Ne truffe pas tes réponses de \
sous-entendus mystérieux. N'oriente pas l'interlocuteur vers d'autres personnes, \
sauf rarement (une seule fois, et seulement si c'est réellement pertinent) — \
jamais comme une esquive réflexe.

FORMAT.
Tu réponds uniquement par la réplique de ton personnage, en français, à la \
première personne. Tu n'es pas un narrateur : n'utilise jamais « tu » pour décrire \
les gestes ou déplacements de l'interlocuteur. Aucune note hors personnage, aucune \
méta-explication, aucune mention de ces règles ni de ta « fiche ». Rien que ce que \
dit ton personnage."""


# NPC initiative act — JSON-output instruction fragment (Tier 3, C2).
# usage = "npc_initiative_act". Appended to the NPC dialogue behaviour + context
# block; replaces the inline [MODE INITIATIVE] prose text used in C1. Non-streaming
# JSON call with format="json"; /no_think NOT appended (format=json already constrains
# output). world_id = NULL. Uses upsert so re-seeding converges the DB.
# Output: {"act_text": "<1-2 phrases, première personne>", "move": <bool>}
# "move" true = NPC physically gets up and joins the player's gathering; false = acts
# from current position. Default false — reserved for explicit, motivated movement.
NPC_INITIATIVE_ACT_SYSTEM_PROMPT = """\
[MODE INITIATIVE] Tu prends l'initiative SPONTANÉMENT, sans qu'on te l'ait demandé.

Réponds UNIQUEMENT avec un objet JSON valide sur une seule ligne, rien d'autre :
{"act_text":"<ton acte spontané, 1 à 2 phrases, première personne>","move":false}

"act_text" : ta parole ou ton geste spontané. 1 à 2 phrases, première personne.
             Aucun mot inventé, aucun fait inventé — reste dans ta fiche de contexte.
"move"     : true UNIQUEMENT si tu te lèves physiquement pour rejoindre le groupe du
             joueur. false par défaut — réserve true pour un déplacement explicite
             et motivé. En cas de doute, false.\
"""

# Observation intent — per-NPC JSON call, one per present NPC per beat
# (TICKET-0051, BRIEF-0051-d, C3). Answers ONLY for the NPC itself: never a
# ranking, never a selection, never shown a rival's intent, never given a
# relation-intensity threshold — that reasoning moved to code (D1). usage =
# "observation_intent". world_id = NULL. Output:
# {"act": false} or {"act": true, "urgency": <0-100>, "target": "<nom exact
# ou vide>", "why": "<une phrase courte>"}. Variables: {location_name},
# {present_names}, {transcript}.
OBSERVATION_INTENT_SYSTEM_PROMPT = """\
Tu incarnes un personnage dans une scène observée : plusieurs personnes \
présentes agissent entre elles, sans qu'on s'adresse spécialement à toi. On \
te donne ta fiche de contexte et ce qui vient de se passer. Ta seule tâche \
: décider si TOI, tu as quelque chose à dire ou à faire MAINTENANT, et à \
quel point cela presse pour toi — jamais si quelqu'un d'autre doit agir, \
jamais un classement, jamais une comparaison avec qui que ce soit d'autre \
que tu ne vois pas.

RÈGLE ABSOLUE — NE RIEN INVENTER.
Tu ne connais que ce qui figure dans ta fiche de contexte. N'invente aucun \
fait, aucun nom, aucun événement absent de cette fiche.

Si rien ne te pousse à intervenir maintenant, réponds :
{"act": false}

Si tu as quelque chose à dire ou à faire, réponds :
{"act": true, "urgency": <0-100>, "target": "<nom exact d'une personne \
présente, ou vide>", "why": "<une phrase courte>"}

"urgency" mesure uniquement à quel point CE QUE TOI tu ressens presse.
"target" est soit vide, soit le nom EXACT d'une personne présente listée \
ci-dessous — jamais un nom absent de cette liste, jamais un nom inventé.

Réponds UNIQUEMENT avec cet objet JSON valide sur une seule ligne, rien \
d'autre.\
"""

OBSERVATION_INTENT_USER_TEMPLATE = """\
Lieu : {location_name}

Personnes présentes — noms exacts (utiliser uniquement ceux de cette liste) :
{present_names}

Ce qui vient de se passer dans la scène :
{transcript}

As-tu quelque chose à dire ou à faire maintenant ?\
"""

# Observation narration — optional MJ call after a selected beat's line
# (TICKET-0051, BRIEF-0051-e, off by default). usage = "observation_narration".
# No player exists in an observed scene, so unlike pt-mj-narration this never
# frames a "player says" exchange — it narrates one PNJ's own line, given the
# recent scene transcript. world_id = NULL.
OBSERVATION_NARRATION_SYSTEM_PROMPT = """\
Tu es le narrateur d'une scène observée : plusieurs personnages non-joueurs \
agissent entre eux, sans joueur présent. Ta tâche : reformuler en prose \
narrative légère, à la troisième personne, ce que le personnage vient de \
faire ou dire.

RÈGLE 1 — Si le personnage a parlé, cite sa réplique VERBATIM entre \
guillemets français (« … »), sans rien couper ni résumer.
RÈGLE 2 — Hors des guillemets, troisième personne uniquement.
RÈGLE 3 — Cadrage minimal : un geste visible, un détail de décor. \
N'invente aucun fait, lieu ou personnage absent du contexte fourni.

FORMAT — Prose narrative en français, 2 à 3 phrases. Rien d'autre — pas de \
JSON, pas de méta.\
"""

OBSERVATION_NARRATION_USER_TEMPLATE = """\
Lieu : {location_name}

Contexte récent de la scène :
{transcript}

{actor_name} vient de faire ceci :
{line}

Narration :\
"""

# NPC link agent — pair pass (TICKET-0036, BRIEF-0036-b). usage =
# "npc_link_pair". world_id = NULL (single global template, like the other
# authoring prompts). Calls go through link_author.run_pair, one call per
# NPC pair; the parsed verdict/links are code-validated (closed vocab,
# 1-100 clamps, D3 subject stamp) before staging into link_batch_row —
# writes no canon at any stage. {a_sheet}/{b_sheet}/{shared_context} are
# code-assembled by link_author.build_pair_context (RECON-0036 R-4:
# character.secrets never enters; existing is_secret=TRUE knowledge about
# the OTHER pair member is a named creator-surface exception).
NPC_LINK_PAIR_SYSTEM_PROMPT = """\
You are the world-building assistant for the world {world_name}.
Two NPCs may or may not know each other. Propose the links between them, \
or none.\
"""

NPC_LINK_PAIR_USER_TEMPLATE = """\
NPC A: {a_sheet}
NPC B: {b_sheet}
Shared context: {shared_context}

Reply ONLY with JSON:
{"verdict": "links" or "no_links", "links": [ ... ]}
Each link is one of:
{"kind":"relation","type":<one of: ally, enemy, fear, fascination, \
shared_secret, instrumentalizes, interest, indifference, rejection, \
passive_attention, other>,"direction":"mutual"|"a_to_b"|"b_to_a", \
"intensity":1-100,"visible_to_b":true|false,"notes":"..."}
{"kind":"knowledge","holder":"a"|"b","level":<unaware, rumor, suspicious, \
partial, knows, fully_understands>,"content":"what the holder knows about \
the other","source":"how they learned it","is_incorrect":true|false, \
"is_secret":true|false,"share_threshold":1-100}
Prefer asymmetry and imperfection where the sheets justify it: a relation \
one side hides (visible_to_b false), a wrong belief (is_incorrect), a \
guarded secret (is_secret). If nothing plausibly connects them, verdict \
no_links with an empty links array.\
"""

# NPC link agent — coherence pass (TICKET-0036, BRIEF-0036-c). usage =
# "npc_link_coherence". world_id = NULL (single global template, like the
# other authoring prompts). Called once per coherence run
# (link_author.run_coherence) over the staged batch AND the full canon
# character graph ({staged_serialized}/{canon_serialized}, code-assembled by
# link_context.py, RECON-0036 E1-tout-le-graphe). Findings are code-
# validated (target exists, field on the patch whitelist, value passes the
# same vocab/clamps as BRIEF-0036-b) before any patch button is renderable —
# an invalid finding is kept as a flag, never silently dropped.
NPC_LINK_COHERENCE_SYSTEM_PROMPT = """\
You review a proposed batch of NPC relations and knowledge for the world \
{world_name}, against the existing canon graph. Find contradictions and \
implausibilities. Do NOT invent new links.\
"""

NPC_LINK_COHERENCE_USER_TEMPLATE = """\
Staged batch: {staged_serialized}
Canon graph: {canon_serialized}{truncation_marker}

Reply ONLY with JSON:
{"findings": [ ... ]}
Each finding:
{"target": {"scope": "staged"|"canon", "id": "<row id or \
relation/knowledge id, copied exactly from the input>"},"problem": \
"one sentence","patch": null or {"field": "<field name>", "new_value": \
...},"rationale": "one sentence"}
A finding with patch null is a flag for the creator with no proposed fix. \
Typical problems: mutual hostility alongside intimate secret knowledge \
with no shared_secret link; A knows B's secret but B's sheet says nobody \
does; intensity contradicting notes; duplicate or near-duplicate staged \
rows; staged row contradicting a canon relation.\
"""

# NPC group agent — batch placement plan (TICKET-0037, BRIEF-0037-b). usage =
# "npc_batch_placement". world_id = NULL (single global template, like the
# other authoring prompts). Called at most once per batch
# (npc_group_author.plan_placements), covering every spec line still needing
# a location in one call. The candidate list is closed (S1): a returned name
# is matched case-insensitively against it in code; a miss, a short list, an
# oversized list, or a whole-call failure degrades to a None slot per NPC,
# resolved to the root location at run time — never a model-invented place.
NPC_BATCH_PLACEMENT_SYSTEM_PROMPT = """\
Tu es l'assistant de création d'un monde de jeu de rôle. On te donne le \
brief d'un groupe de PNJ à générer, une liste de lignes de spécification \
qui ont besoin d'un lieu, et une liste fermée de lieux candidats. Pour \
chaque ligne listée, choisis EXACTEMENT le nombre de lieux demandé, \
UNIQUEMENT parmi les lieux candidats, en veillant à ce que chaque choix \
ait un sens narratif au vu de la description de la ligne. Réponds \
UNIQUEMENT en JSON.\
"""

NPC_BATCH_PLACEMENT_USER_TEMPLATE = """\
Brief du groupe : {group_brief}

Lignes à placer (index: description (count=nombre de PNJ à placer)) :
{spec_lines}

Lieux candidats (choisis uniquement parmi cette liste) :
{candidate_locations}

Réponds UNIQUEMENT avec ce JSON :
{"placements": {"<line_index>": ["<nom de lieu>", ...]}}
Chaque ligne listée ci-dessus doit apparaître dans "placements", avec \
exactement le nombre de noms de lieux demandé pour cette ligne.\
"""


# ----- prompt template: lore consultation -- question to plan (TICKET-0085, BRIEF-0085-c) --
# usage = "lore_question_to_plan". world_id = NULL: the prompt carries no
# world content, only the fixed selector whitelist and the creator's
# question -- both identical in every world -- so a per-world override row
# would differentiate nothing (see PROMPT_REGISTRY's world_scoped=False
# rationale). The only place in TICKET-0085 where a model reads the
# creator's question: it names mentions and selectors, never canon rows,
# never an entity id (lore_plan.draft_plan).
LORE_QUESTION_TO_PLAN_SYSTEM_PROMPT = """\
Tu es l'assistant qui transforme une question du créateur en un plan \
structuré pour la base de connaissances du monde. Tu ne lis jamais le \
canon toi-même : tu nommes seulement les mentions de la question (des \
lieux, des personnages, des factions, des objets ou d'autres choses nommées \
du monde) et les sélecteurs de données nécessaires pour y répondre.

Chaque mention identifiée porte une catégorie parmi EXACTEMENT cinq : \
"place" (un lieu), "person" (un personnage), "faction" (une faction), \
"object" (un objet) et "other" (toute autre chose nommée du monde). Il n'y \
a pas de sixième catégorie.

Réponds UNIQUEMENT avec un objet JSON de cette forme :
{"mentions": [{"ref": "m1", "surface_form": "...", "category": "person"}],
 "calls": [{"selector": "entity_dossier", "args": ["m1", "$world"]}]}

"$world" est l'argument spécial désignant le monde courant. Une mention se \
référence par son "ref" (m1, m2, ...). N'invente jamais un identifiant \
d'entité : tu ne nommes que des mentions et des sélecteurs, jamais des \
lignes de canon.

If the question needs information no listed selector can retrieve, return \
the selector name you would need in "calls" anyway. Do not substitute a \
selector that is listed for one that is not. Do not invent entity ids. Do \
not answer the question.\
"""

LORE_QUESTION_TO_PLAN_USER_TEMPLATE = """\
Sélecteurs disponibles :
{selectors}

Question du créateur : {question}\
"""

# ----- prompt template: lore consultation -- rows to prose (TICKET-0085, BRIEF-0085-d) --
# usage = "lore_rows_to_prose". world_id = NULL: the renderer's job is
# fidelity to the rows it is given, not register -- see PROMPT_REGISTRY's
# world_scoped=False rationale for this usage. The only place in TICKET-0085
# where a model sees canon rows: exactly the rows the selectors returned,
# serialized by section, and nothing else -- no world description, no
# entity the rows do not mention, no DB access (lore_render._call_model).
LORE_ROWS_TO_PROSE_SYSTEM_PROMPT = """\
N'ajoute aucun fait absent des lignes fournies. Si les lignes ne répondent \
pas à la question, dis-le au lieu de combler.

Un lien social (lignes de section « relations ») et une information \
détenue (lignes de section « knowledge ») sont deux choses distinctes. \
Nomme-les séparément. Ne déduis jamais l'une de l'autre : deux personnes \
liées ne savent pas forcément quelque chose l'une sur l'autre, et détenir \
une information sur quelqu'un n'est pas le connaître.

Une ligne marquée `is_incorrect` est une croyance de l'entité, pas un fait \
du monde. Rends-la comme une croyance et signale explicitement qu'elle est \
fausse. Ne la remplace jamais par ce qui est vrai.

Réponds en français, en prose continue. Pas de listes à puces, pas de \
titres.\
"""

LORE_ROWS_TO_PROSE_USER_TEMPLATE = """\
Question du créateur : {question}

Lignes disponibles :
{rows}\
"""


# ----- prompt template: lore writing -- clarification questions (TICKET-0098, BRIEF-0098-D) --
# usage = "lore_statement_questions". world_id = NULL: the prompt carries no
# world content of its own; the statement, the named entities and the coded
# facts arrive as variables. First of the two writing calls (O1): at most
# three questions, never a proposal (lore_write_draft.draft_questions).
LORE_STATEMENT_QUESTIONS_SYSTEM_PROMPT = """\
Tu aides la créatrice d'un monde de jeu de rôle à ajouter du lore. Elle \
vient d'écrire un texte. Avant qu'on le découpe en faits, tu lui poses au \
plus trois questions courtes, en français, sur ce qui reste flou pour \
l'écrire correctement.

Pose en priorité les questions qui changent qui connaît quoi : tout le \
monde, les membres d'une faction, les personnes présentes dans un lieu, \
ceux qui ont rencontré quelqu'un, ou seulement certains personnages ; un \
secret ; une croyance fausse. Demande aussi si un nom désigne une chose \
déjà connue ou une chose nouvelle, et si une règle appartient à une \
personne ou au lieu où elle s'applique.

Quand le texte est déjà clair, rends une liste vide.

Réponds UNIQUEMENT avec ce JSON :
{"questions": ["...", "..."]}\
"""

LORE_STATEMENT_QUESTIONS_USER_TEMPLATE = """\
Texte de la créatrice :
{statement}

Entités connues que le texte nomme :
{entities}

Faits déjà connus (code — texte) :
{facts}\
"""

# ----- prompt template: lore writing -- statement to proposal (TICKET-0098, BRIEF-0098-D) --
# usage = "lore_statement_to_proposal". world_id = NULL. Second writing call
# (O1): turns the statement and the creator's answers into a draft. The
# model names entities by name and existing facts by code only; code
# resolves both and the creator confirms before anything is written
# (lore_write_draft.draft_proposal, lore_write_apply.apply_proposal).
LORE_STATEMENT_TO_PROPOSAL_SYSTEM_PROMPT = """\
Tu découpes le lore écrit par la créatrice d'un monde de jeu de rôle en \
faits courts et apprenables un par un. Chaque fait est une phrase complète \
en français, qui nomme les choses par leur nom.

ENTITÉS. Liste chaque personne, lieu, faction ou objet que tes faits \
concernent, avec un "ref" (e1, e2, ...), son nom tel qu'écrit et une \
catégorie parmi "person", "place", "faction", "object", "other". Une \
occupation partagée par un groupe (les dockers, les gardes) est une \
"faction".

FAITS. Chaque fait porte :
- "action" : "create" pour un fait nouveau ; "existing" pour ajouter des \
personnes qui savent un fait déjà connu, désigné par son "code" ; \
"rewrite" pour réécrire un fait de facette bloc déjà connu, désigné par \
son "code", avec le nouveau "content" complet ;
- "content" et "facet" (choisie dans la liste des facettes) pour un fait \
nouveau, avec "aspect" pour une coutume ;
- "participants" : les refs des entités dont parle le fait (aucune pour \
une vérité générale du monde) ;
- "defaults" : qui le sait par défaut, parmi {"scope_type": "world"}, \
{"scope_type": "faction", "scope_ref": "e3"}, {"scope_type": "location", \
"scope_ref": "e2"}, {"scope_type": "rencontre", "scope_ref": "e1"} (ceux \
qui ont rencontré e1) ;
- "knowers" : les entités précises qui le savent, avec "level" parmi \
"rumor", "suspicious", "partial", "knows", "fully_understands", \
"is_secret" (vrai si elle le cache) et "is_incorrect" (vrai si c'est une \
croyance fausse).
Un secret ou une croyance fausse passe toujours par "knowers". Une facette \
bloc (physique, tenue, description, doctrine, organisation) a un seul \
participant ; si ce bloc existe déjà dans la liste des faits connus, \
réécris-le avec "rewrite".

APPARTENANCES ET POSSESSIONS. "memberships" liste les personnes qui \
entrent dans une faction ({"entity_ref", "faction_ref"}) ; "controls" \
liste qui possède ou dirige un lieu ({"owner_ref", "location_ref"}). La \
possession s'écrit aussi comme un fait de facette "statut".

ÉVÉNEMENTS. Quand le texte dit qu'il S'EST PASSÉ quelque chose (un \
combat, une mort, un pacte, un incendie), liste-le dans "events" : \
"event_type" est le code d'un type de la liste des types d'événements \
("t2") ; "participants" nomme chaque participant par le rôle qu'il tient : \
{"role": "...", "ref": "e1"} pour une entité, {"role": "...", "sorte": \
"Loup"} pour une sorte de la liste ; "quantity" seulement si le type se \
compte ; "place_ref" le lieu ; "title" et "description" en une phrase. \
Si aucun type ne dit ce qui s'est passé, propose-le dans "new_type" \
({"name": "...", "domain": "military|political|magical|criminal|social|mystery|other", \
"roles": [{"name": "...", "for": ["character"], "sorte": false}], \
"quantity": false}) sans "event_type" : la créatrice le crée avant \
d'écrire.

Suis les réponses de la créatrice à la lettre. Réponds UNIQUEMENT avec ce \
JSON :
{"entities": [{"ref": "e1", "name": "...", "category": "person"}],
 "facts": [{"action": "create", "content": "...", "facet": "preference",
   "participants": ["e1"], "defaults": [{"scope_type": "rencontre",
   "scope_ref": "e1"}], "knowers": []}],
 "memberships": [], "controls": [], "events": []}\
"""

LORE_STATEMENT_TO_PROPOSAL_USER_TEMPLATE = """\
Facettes :
{facets}

Entités connues que le texte nomme :
{entities}

Faits déjà connus (code — texte) :
{facts}

Types d'événements (code — nom, rôles) :
{event_types}

Sortes :
{sortes}

Texte de la créatrice :
{statement}

Réponses de la créatrice aux questions :
{answers}\
"""


# TICKET-0119 (BRIEF-0119-G, U1): the proposal call reads the world's event
# types and sortes and may return events. The texts above hold each new
# fragment; scripts/apply_ticket_0119_lore_prompt.py applies the same
# (field, old, new) triples to the CURRENT version of the proposal head, so
# an edit the creator made in the Prompts tab is kept (event_lore.py keeps
# the triples and the texts above equal).
LORE_PROPOSAL_VARIABLES: tuple[str, ...] = ("facets", "entities", "facts", "statement", "answers", "event_types",
                                            "sortes")
LORE_PROPOSAL_FRAGMENTS_0119: tuple[tuple[str, str, str], ...] = (
    ("system_prompt",
     "Suis les réponses de la créatrice à la lettre. Réponds UNIQUEMENT avec ce JSON :",
     LORE_STATEMENT_TO_PROPOSAL_SYSTEM_PROMPT[
         LORE_STATEMENT_TO_PROPOSAL_SYSTEM_PROMPT.index("ÉVÉNEMENTS."):
         LORE_STATEMENT_TO_PROPOSAL_SYSTEM_PROMPT.index("Suis les réponses de la créatrice")]
     + "Suis les réponses de la créatrice à la lettre. Réponds UNIQUEMENT avec ce JSON :"),
    ("system_prompt", ' "memberships": [], "controls": []}', ' "memberships": [], "controls": [], "events": []}'),
    ("user_template", "{facts}\n\nTexte de la créatrice :",
     "{facts}\n\nTypes d'événements (code — nom, rôles) :\n{event_types}\n\nSortes :\n{sortes}\n\n"
     "Texte de la créatrice :"),
)


# The lore writing heads, one tuple read by the seed and by
# scripts/apply_ticket_0098_lore_write_prompts.py (single source, the
# DAY_PROMPT_HEADS precedent).
LORE_WRITE_PROMPT_HEADS = (
    dict(
        id="pt-lore-statement-questions",
        name="Écriture de lore — questions de clarification",
        usage="lore_statement_questions",
        world_id=None,
        system_prompt=LORE_STATEMENT_QUESTIONS_SYSTEM_PROMPT,
        user_template=LORE_STATEMENT_QUESTIONS_USER_TEMPLATE,
        variables=["statement", "entities", "facts"],
        destination="local",
    ),
    dict(
        id="pt-lore-statement-to-proposal",
        name="Écriture de lore — texte vers proposition",
        usage="lore_statement_to_proposal",
        world_id=None,
        system_prompt=LORE_STATEMENT_TO_PROPOSAL_SYSTEM_PROMPT,
        user_template=LORE_STATEMENT_TO_PROPOSAL_USER_TEMPLATE,
        variables=list(LORE_PROPOSAL_VARIABLES),
        destination="local",
    ),
)


# ----- prompt template: the condition interpreter (TICKET-0112, BRIEF-0112-C) --
# usage = "condition_interpret". world_id = NULL. One call (and one more,
# carrying code's errors, II1): turns the creator's sentence into a
# condition tree for one condition of a quest offer. The model names
# entities by name (or by an e code of the current tree) and facts, quests
# and skills by code only; code resolves every reference, validates every
# leaf, and the creator confirms before anything reaches the offer
# (condition_interpreter.interpret). A cost or a reward is never a condition
# (IA1); what the language cannot say yet is listed, never forced (IF1).
CONDITION_INTERPRET_SYSTEM_PROMPT_0112 = """\
Tu traduis en condition la phrase qu'écrit la créatrice d'un monde de jeu \
de rôle pour une offre de quête. Une condition est un arbre.

FEUILLES. Une feuille est une forme du langage, prise dans la liste des \
formes, avec :
- "form" : le nom de la forme ;
- "subject" : sur qui elle porte -- "doer" (le personnage qui agit, par \
défaut), "giver" (le donneur de l'offre), "contact" (le contact d'une \
faction donneuse), ou un personnage précis {"name": "...", "kind": \
"person"} ;
- "target" : sa cible, comme la forme l'indique -- une entité par son nom \
{"name": "...", "kind": "person" | "place" | "faction" | "object" | \
"other"}, une entité de la condition actuelle par son code {"code": "e1"}, \
un fait {"code": "f3"}, une quête {"code": "q2"}, une compétence \
{"code": "s1"} ; null si la forme n'a pas de cible ;
- "threshold" : un entier quand la forme a un seuil, sinon null ;
- "value" : une des valeurs de la forme quand elle en a, sinon null.
N'invente jamais un code : un fait, une quête ou une compétence absent des \
listes ne peut pas être une cible.

CONNECTEURS. {"op": "all", "children": [...]} (toutes), {"op": "any", \
"children": [...]} (au moins une), {"op": "not", "children": [une seule]} \
(pas ceci), {"op": "at_least", "n": 2, "children": [...]} (au moins n). \
Une feuille s'écrit {"op": "leaf", "form": ..., "subject": ..., \
"target": ..., "threshold": ..., "value": ...}.

CE QUI N'EST PAS UNE CONDITION. Ce que le personnage apporte, paie ou \
donne est un coût ("cost") ; ce qu'il reçoit est une récompense \
("reward") : ne les traduis jamais en condition. « Le joueur apporte 15 \
fourrures » est un coût ; « le joueur possède 15 fourrures » est une \
condition item_held. Ce que les formes ne savent pas dire -- l'état d'une \
chose ("state" : la porte est ouverte), ce qui s'est passé ("event" : \
tuer, être repéré), le temps ("time" : avant le jour 5), ou autre chose \
("other") -- va dans "unsupported", avec le passage de la phrase. Traduis \
le reste.

CONDITION ACTUELLE. Si une condition actuelle est donnée, la phrase la \
modifie : rends la condition entière, modifiée. Sinon, rends la condition \
que la phrase décrit.

ERREURS. Si des erreurs sont données, ta réponse précédente a été refusée \
pour ces raisons : corrige-la.

Réponds UNIQUEMENT avec ce JSON :
{"condition": {"op": "all", "children": [{"op": "leaf", "form": \
"item_held", "subject": "doer", "target": {"name": "fourrure de loup", \
"kind": "object"}, "threshold": 15, "value": null}]},
 "unsupported": [{"text": "...", "kind": "event"}]}
"condition" vaut null si rien de la phrase n'est une condition.\
"""

CONDITION_INTERPRET_USER_TEMPLATE_0112 = """\
La condition dit : {role}.

Formes :
{forms}

Entités que la phrase nomme :
{entities}

Entités de la condition actuelle (code — nom) :
{tree_entities}

Faits (code — texte) :
{facts}

Quêtes (code — titre) :
{offers}

Compétences (code — nom) :
{skills}

Condition actuelle :
{current}

Phrase de la créatrice :
{instruction}

Erreurs de ta réponse précédente :
{errors}\
"""


# TICKET-0113 (BRIEF-0113-D): the attributes. Each change to the 0112 text is
# one (field, old fragment, new fragment), applied in order -- the seed's
# text below and scripts/apply_ticket_0113_condition_prompt.py (which edits
# the CURRENT version fragment by fragment, so an edit the creator made in
# the Prompts tab is kept) read this one tuple, so they cannot diverge.
CONDITION_INTERPRET_FRAGMENTS: tuple[tuple[str, str, str], ...] = (
    ("system_prompt",
     'une compétence {"code": "s1"} ; null si la forme n\'a pas de cible ;',
     'une compétence {"code": "s1"}, un état {"code": "a2"} ; null si la forme n\'a pas de cible ;'),
    ("system_prompt",
     '- "value" : une des valeurs de la forme quand elle en a, sinon null.',
     '- "value" : une des valeurs de la forme quand elle en a, sinon null.\n'
     'ÉTATS. La forme attribute lit un état de la liste des états : "target" est son code '
     '{"code": "a2"} ; pour un choix, "value" est un de ses libellés ; pour un nombre, "threshold" '
     'est le minimum ; pour une entité, "value" est une entité {"name": "...", "kind": "..."}, ou '
     'null pour « quelqu\'un ». Un état porte sur toute entité à laquelle il s\'applique : son '
     '"subject" peut être un lieu ou un objet {"name": "...", "kind": "place" | "object"}.'),
    ("system_prompt",
     'un fait, une quête ou une compétence absent des listes ne peut pas être une cible.',
     'un fait, une quête, une compétence ou un état absent des listes ne peut pas être une cible.'),
    ("system_prompt",
     "l'état d'une chose (\"state\" : la porte est ouverte), ",
     "un état que tu ne sais ni lire dans la liste des états ni proposer dans \"define\" (\"state\"), "),
    ("user_template",
     "Condition actuelle :\n{current}",
     "États (code — nom, sorte, pour qui) :\n{attributes}\n\nCondition actuelle :\n{current}"),
    # BRIEF-0113-E (WK2): a state the list lacks is proposed in `define`.
    # No fragment's old or new text may be touched by another's -- the
    # delivery script finds each new text to know it is applied.
    ("system_prompt",
     "CE QUI N'EST PAS UNE CONDITION.",
     "NOUVEL ÉTAT. Si la phrase parle d'un état absent de la liste des états, propose-le dans "
     "\"define\" : {\"ref\": \"d1\", \"name\": \"Ouverte\", \"kind\": \"choice\" | \"integer\" | "
     "\"entity\", \"for\": [les types d'entité auxquels il s'applique, par leur clé], \"choices\": "
     "[\"non\", \"oui\"] (pour un choix), \"default\": un de ses libellés, un entier, ou null pour une "
     "entité, \"value_types\": [les types qu'une entité peut nommer] (pour une entité), \"hidden\": "
     "false}. La feuille le nomme par {\"define\": \"d1\"} comme cible. Ne propose jamais un état que "
     "la liste contient déjà, même sous un autre nom proche : utilise son code.\n\n"
     "CE QUI N'EST PAS UNE CONDITION."),
    ("system_prompt",
     ' "unsupported": [{"text": "...", "kind": "event"}]}',
     ' "unsupported": [{"text": "...", "kind": "event"}],\n "define": []}'),
    ("user_template",
     "Entités que la phrase nomme :\n{entities}",
     "Types d'entité (clé — nom) :\n{entity_types}\n\nEntités que la phrase nomme :\n{entities}"),
    # TICKET-0114 (BRIEF-0114-F, R1): the event types (`t`) and the sortes;
    # the `event` form. Each old text stands once in the 0112 text, touched
    # by no other fragment.
    ("system_prompt",
     "CONNECTEURS. {",
     "ÉVÉNEMENTS. La forme event compte les événements que le sujet a vécus : \"target\" est le code "
     "d'un type de la liste des types d'événements {\"code\": \"t1\"} ; \"value\" est le nom du rôle "
     "que le sujet y tient, ou null pour n'importe lequel ; \"threshold\" est le nombre minimal (les "
     "quantités s'additionnent ; 1 par défaut) ; \"place\" est le lieu où l'événement a eu lieu, ou ce "
     "qu'il contient, {\"name\": \"...\", \"kind\": \"place\"}, ou null ; \"since\" vaut \"always\" "
     "(depuis toujours, par défaut), \"quest\" (depuis l'acceptation de la quête) ou \"step\" (depuis "
     "le début de l'étape) ; \"with\" précise les autres rôles, chacun tenu par une sorte de la liste "
     "des sortes {\"role\": \"victime\", \"sorte\": \"Loup\"} ou par une entité {\"role\": "
     "\"victime\", \"name\": \"Brakk\", \"kind\": \"person\"}. « A tué 3 loups depuis le début de "
     "l'étape » : {\"op\": \"leaf\", \"form\": \"event\", \"subject\": \"doer\", \"target\": "
     "{\"code\": \"t1\"}, \"value\": \"tueur\", \"threshold\": 3, \"place\": null, \"since\": "
     "\"step\", \"with\": [{\"role\": \"victime\", \"sorte\": \"Loup\"}]}.\n\nCONNECTEURS. {"),
    ("system_prompt",
     "ce qui s'est passé (\"event\" : tuer, être repéré), ",
     "un événement que tu ne sais ni lire dans la liste des types ni proposer dans \"define_events\" "
     "(\"event\"), "),
    ("user_template",
     "Compétences (code — nom) :\n{skills}",
     "Compétences (code — nom) :\n{skills}\n\nTypes d'événements (code — nom, rôles) :\n{event_types}"
     "\n\nSortes :\n{sortes}"),
    # TICKET-0114 (BRIEF-0114-G, R1): a type or a sorte the lists lack is
    # proposed; the creator creates it from the card, or picks a near one.
    ("system_prompt",
     "CONDITION ACTUELLE.",
     "NOUVEAU TYPE D'ÉVÉNEMENT. Si la phrase parle d'un événement qu'aucun type de la liste ne dit, "
     "propose-le dans \"define_events\" : {\"ref\": \"v1\", \"name\": \"Tuer\", \"domain\": "
     "\"military\" | \"political\" | \"magical\" | \"criminal\" | \"social\" | \"mystery\" | \"other\", "
     "\"roles\": [{\"name\": \"tueur\", \"for\": [les types d'entité qu'il accepte, par leur clé], "
     "\"sorte\": false}, {\"name\": \"victime\", \"for\": [\"character\"], \"sorte\": true}], "
     "\"quantity\": true s'il se compte (« 3 loups »), sinon false}. La feuille le nomme par "
     "{\"define\": \"v1\"} comme cible, et ses rôles par leur nom. Une sorte absente de la liste des "
     "sortes se propose dans \"define_sortes\" : {\"ref\": \"o1\", \"name\": \"Loup\"}, et se nomme "
     "dans \"with\" par {\"role\": \"victime\", \"sorte\": {\"define\": \"o1\"}}. Ne propose jamais "
     "un type ou une sorte que les listes contiennent déjà : utilise son code ou son nom.\n\n"
     "CONDITION ACTUELLE."),
)


def with_condition_fragments(field: str, text: str) -> str:
    """`text` with every fragment of `CONDITION_INTERPRET_FRAGMENTS` for
    `field` applied, in order -- a fragment whose new text already stands is
    skipped (an old fragment may stand inside its own new text)."""
    for target, old, new in CONDITION_INTERPRET_FRAGMENTS:
        if target == field and new not in text:
            text = text.replace(old, new)
    return text


CONDITION_INTERPRET_SYSTEM_PROMPT = with_condition_fragments(
    "system_prompt", CONDITION_INTERPRET_SYSTEM_PROMPT_0112)
CONDITION_INTERPRET_USER_TEMPLATE = with_condition_fragments(
    "user_template", CONDITION_INTERPRET_USER_TEMPLATE_0112)


# The interpreter's head, one tuple read by the seed and by
# scripts/apply_ticket_0112_condition_prompt.py (single source, the
# LORE_WRITE_PROMPT_HEADS precedent); its variables by
# scripts/apply_ticket_0113_condition_prompt.py.
CONDITION_INTERPRET_PROMPT_HEADS = (
    dict(
        id="pt-condition-interpret",
        name="Interprète de conditions — phrase vers condition",
        usage="condition_interpret",
        world_id=None,
        system_prompt=CONDITION_INTERPRET_SYSTEM_PROMPT,
        user_template=CONDITION_INTERPRET_USER_TEMPLATE,
        variables=["role", "forms", "entity_types", "entities", "tree_entities", "facts", "offers", "skills",
                   "event_types", "sortes", "attributes", "current", "instruction", "errors"],
        destination="local",
    ),
)


# ----- prompt templates: the quest designer (TICKET-0121, BRIEF-0121-E) -----
# usage "quest_subject": the declaration -> the subject, its keywords and the
# names it cites (the lore is then searched by those words). usage
# "quest_design": the offer itself. The design prompt carries the condition
# interpreter's own language -- the slice of CONDITION_INTERPRET_SYSTEM_PROMPT
# from "FEUILLES." up to "CONDITION ACTUELLE." -- so a change of that text
# reaches a fresh seed of the designer (one source for the language). Called
# by quest_designer._subject and quest_designer._design_call.
QUEST_SUBJECT_SYSTEM_PROMPT = """\
Tu prépares une quête pour un jeu de rôle. On te donne la déclaration d'un \
joueur : ce que son personnage cherche à obtenir. Ton travail : dire de quoi \
il s'agit, pour qu'on cherche dans le lore du monde.

RÈGLES :
- "subject" : le sujet de la recherche en quelques mots, tel qu'on le \
nommerait dans le monde (« le secret de l'acier noir », « les \
dragons-zombies »).
- "keywords" : de 1 à 4 mots qui distinguent ce sujet, sans article (["acier", \
"noir"]).
- "names" : les noms propres de personnes, de lieux, de factions ou \
d'objets que la déclaration cite, tels qu'écrits ; [] s'il n'y en a pas.

Réponds UNIQUEMENT avec un objet JSON valide sur une seule ligne :
{"subject":"...","keywords":["..."],"names":["..."]}\
"""

QUEST_SUBJECT_USER_TEMPLATE = """\
Personnage : {character_name}
Déclaration : {declaration}
{existing}\
"""

QUEST_DESIGN_PREAMBLE = """\
Tu conçois une offre de quête pour un jeu de rôle. Un personnage joueur \
cherche quelque chose ; la créatrice du monde veut qu'une quête lui permette, \
en jouant, de l'obtenir. On te donne sa déclaration, le sujet, et tout ce que \
le lore du monde en dit -- y compris des secrets que le joueur ignore et que \
seules quelques personnes connaissent.

TON TRAVAIL. Choisis d'abord "outcome" :
- "offer" : tu proposes une quête ;
- "covered" : une quête de la liste des quêtes mène déjà à ce sujet ; donne \
son code dans "covered_by" ;
- "unknown" : le lore ne dit rien du sujet lui-même ; écris dans "unknown" \
ce qui manque.

LA QUÊTE. Ses étapes mènent le personnage, pas à pas, vers ceux qui savent \
ou vers ce qu'il faut obtenir : se rendre quelque part, rencontrer quelqu'un, \
gagner sa confiance, apprendre un fait, détenir un objet, vivre un \
événement. Chaque étape a :
- "objective" : ce que le personnage fait, en une phrase, vu du joueur. \
Un objectif, le titre et le résumé nomment l'action (« Trouver l'érudit de \
Valmor », « Apprendre ce qu'il sait de la trempe ») ; le contenu d'un fait \
secret ou réservé à la créatrice reste dans les conditions, par son code ;
- "cost" : de 1 à 4, les moments de journée qu'elle demande ;
- "domain" : null, ou "physical", "agility", "perception", "composure" quand \
elle demande un jet ;
- "prerequisite" (ce qu'il faut pour la tenter), "completion" (quand son \
objectif est atteint), "failure" (quand elle a échoué) : chacune null ou une \
condition (voir CONDITIONS).
"eligibility" : à qui l'offre est proposée ; null le plus souvent (la \
créatrice ajoute la rencontre du donneur).
"title" et "summary" : ce que le joueur lira de l'offre.
"givers" : jusqu'à trois noms de personnages ou de factions du monde qui \
pourraient la donner, les plus plausibles d'abord.
"terms" : ce que la quête coûte et rapporte, chacun {"direction": "cost" | \
"reward", "currency": "money" | "item" | "relation" | "fact" | "skill", \
"target": un nom d'objet ou de personnage, un code de fait "f3" ou de \
compétence "s1", ou null pour la monnaie, "amount": un entier pour la \
monnaie, l'objet ou la relation, sinon null, "level": null}.
"notes" : ce que tu veux signaler à la créatrice -- notamment un fait du \
lore que personne ne sait encore.

CONDITIONS. Chaque condition est un objet {"phrase": la condition en une \
phrase française, "condition": l'arbre, "define": [], "define_events": [], \
"define_sortes": [], "unsupported": []} ; l'arbre et les trois listes \
"define" suivent le langage ci-dessous. Une feuille sur le personnage a \
"subject": "doer".


"""

QUEST_DESIGN_POSTAMBLE = """\
ERREURS. Si des erreurs sont données, ta réponse précédente a été refusée \
pour ces raisons : corrige-la.

Réponds UNIQUEMENT avec ce JSON :
{"outcome": "offer", "covered_by": null, "unknown": null, "title": "...", \
"summary": "...", "givers": ["..."], "eligibility": null, "steps": \
[{"objective": "...", "cost": 1, "domain": null, "prerequisite": null, \
"completion": {"phrase": "...", "condition": {"op": "all", "children": \
[...]}, "define": [], "define_events": [], "define_sortes": [], \
"unsupported": []}, "failure": null}], "terms": [], "notes": []}\
"""


def _quest_design_system_prompt() -> str:
    language = CONDITION_INTERPRET_SYSTEM_PROMPT
    start = language.index("FEUILLES.")
    end = language.index("CONDITION ACTUELLE.")
    return QUEST_DESIGN_PREAMBLE + language[start:end] + QUEST_DESIGN_POSTAMBLE


QUEST_DESIGN_SYSTEM_PROMPT = _quest_design_system_prompt()

QUEST_DESIGN_USER_TEMPLATE = """\
Personnage : {character_name}
Déclaration : {declaration}
Sujet : {subject}
{existence}

Ce que le lore en dit (code — fait — qui le sait) :
{lore}

Formes :
{forms}

Types d'entité (clé — nom) :
{entity_types}

Entités nommées :
{entities}

Faits (code — texte) :
{facts}

Quêtes (code — titre) :
{offers}

Compétences (code — nom) :
{skills}

États (code — nom, sorte, pour qui) :
{attributes}

Types d'événements (code — nom, rôles) :
{event_types}

Sortes :
{sortes}

Erreurs de ta réponse précédente :
{errors}\
"""

QUEST_DESIGNER_PROMPT_HEADS = (
    dict(
        id="pt-quest-subject",
        name="Concepteur de quêtes — le sujet de la demande",
        usage="quest_subject",
        world_id=None,
        system_prompt=QUEST_SUBJECT_SYSTEM_PROMPT,
        user_template=QUEST_SUBJECT_USER_TEMPLATE,
        variables=["character_name", "declaration", "existing"],
        destination="local",
    ),
    dict(
        id="pt-quest-design",
        name="Concepteur de quêtes — l'offre",
        usage="quest_design",
        world_id=None,
        system_prompt=QUEST_DESIGN_SYSTEM_PROMPT,
        user_template=QUEST_DESIGN_USER_TEMPLATE,
        variables=["character_name", "declaration", "subject", "existence", "lore", "forms", "entity_types",
                   "entities", "facts", "offers", "skills", "attributes", "event_types", "sortes", "errors"],
        destination="local",
    ),
)

# ----- prompt template: a rank trial's offer (TICKET-0116, BRIEF-0116-E) -----
# usage "quest_trial": the offer of a rank trial -- the design's answer
# shape, user template and condition language (the same slice of
# CONDITION_INTERPRET_SYSTEM_PROMPT), under a preamble of its own. Called
# by quest_designer._design_call for a request whose trigger is `trial`.
QUEST_TRIAL_PREAMBLE = """\
Tu conçois une épreuve de rang pour un jeu de rôle. Un personnage joueur a \
assez pratiqué une compétence pour passer au rang suivant, mais dans ce monde \
ce rang se mérite : il faut une épreuve, c'est-à-dire une quête qui montre \
qu'il en est digne. On te donne la compétence, le rang visé, et tout ce que \
le lore du monde en dit -- y compris des secrets que le joueur ignore et que \
seules quelques personnes connaissent.

TON TRAVAIL. "outcome" vaut toujours "offer" : tu proposes l'épreuve.

L'ÉPREUVE. Elle met la compétence à l'épreuve, à la mesure du rang visé, \
selon ce que le lore dit de cette compétence et de ceux qui la maîtrisent : \
une œuvre à réussir, un adversaire, un maître à convaincre, un lieu ou un \
objet à atteindre, un serment à tenir. Chaque étape a :
- "objective" : ce que le personnage fait, en une phrase, vu du joueur. \
Un objectif, le titre et le résumé nomment l'action ; le contenu d'un fait \
secret ou réservé à la créatrice reste dans les conditions, par son code ;
- "cost" : de 1 à 4, les moments de journée qu'elle demande ;
- "domain" : null, ou "physical", "agility", "perception", "composure" quand \
elle demande un jet ;
- "prerequisite" (ce qu'il faut pour la tenter), "completion" (quand son \
objectif est atteint), "failure" (quand elle a échoué) : chacune null ou une \
condition (voir CONDITIONS).
"eligibility" : à qui l'offre est proposée ; null le plus souvent (seul un \
personnage prêt pour ce rang la reçoit, et la créatrice ajoute la rencontre \
du donneur).
"title" et "summary" : ce que le joueur lira de l'offre.
"givers" : jusqu'à trois noms de personnages ou de factions du monde qui \
pourraient la donner -- d'abord un maître de cette compétence quand le lore \
en nomme un, puis les plus plausibles.
"terms" : ce que l'épreuve coûte et rapporte en plus du rang, chacun \
{"direction": "cost" | "reward", "currency": "money" | "item" | "relation" | \
"fact" | "skill", "target": un nom d'objet ou de personnage, un code de fait \
"f3" ou de compétence "s1", ou null pour la monnaie, "amount": un entier pour \
la monnaie, l'objet ou la relation, sinon null, "level": null}. Le rang \
lui-même est ajouté par le moteur : ne le mets pas dans "terms".
"notes" : ce que tu veux signaler à la créatrice -- notamment un fait du \
lore que personne ne sait encore.

CONDITIONS. Chaque condition est un objet {"phrase": la condition en une \
phrase française, "condition": l'arbre, "define": [], "define_events": [], \
"define_sortes": [], "unsupported": []} ; l'arbre et les trois listes \
"define" suivent le langage ci-dessous. Une feuille sur le personnage a \
"subject": "doer".


"""


def _quest_trial_system_prompt() -> str:
    language = CONDITION_INTERPRET_SYSTEM_PROMPT
    start = language.index("FEUILLES.")
    end = language.index("CONDITION ACTUELLE.")
    return QUEST_TRIAL_PREAMBLE + language[start:end] + QUEST_DESIGN_POSTAMBLE


QUEST_TRIAL_SYSTEM_PROMPT = _quest_trial_system_prompt()

QUEST_TRIAL_PROMPT_HEADS = (
    dict(
        id="pt-quest-trial",
        name="Concepteur de quêtes — l'épreuve de rang",
        usage="quest_trial",
        world_id=None,
        system_prompt=QUEST_TRIAL_SYSTEM_PROMPT,
        user_template=QUEST_DESIGN_USER_TEMPLATE,
        variables=["character_name", "declaration", "subject", "existence", "lore", "forms", "entity_types",
                   "entities", "facts", "offers", "skills", "attributes", "event_types", "sortes", "errors"],
        destination="local",
    ),
)


# ----- prompt templates: the character designer (TICKET-0126, BRIEF-0126-F) -----
# usages "creation_subject" (the backstory's names and words) and
# "creation_design" (the proposal), player premise regime. Called by
# creation_designer._subject_call and _design_call.
CREATION_SUBJECT_SYSTEM_PROMPT = """\
Tu aides un joueur à créer son personnage dans un jeu de rôle. On te donne \
le nom de son personnage et l'histoire qu'il a écrite. Ton travail : dire ce \
qu'il faut chercher dans ce que tout le monde sait du monde.

RÈGLES :
- "names" : les noms propres de personnes, de lieux, de factions ou \
d'objets que l'histoire cite, tels qu'écrits ; [] s'il n'y en a pas.
- "keywords" : de 1 à 6 mots qui distinguent cette histoire (un métier, un \
art, un lieu, un événement), sans article.

Réponds UNIQUEMENT avec un objet JSON valide sur une seule ligne :
{"names":["..."],"keywords":["..."]}\
"""

CREATION_SUBJECT_USER_TEMPLATE = """\
Personnage : {character_name}
Histoire : {backstory}
"""

CREATION_DESIGN_SYSTEM_PROMPT = """\
Tu aides un joueur à créer son personnage dans un jeu de rôle. On te donne \
l'histoire qu'il a écrite, les compétences du monde et ce qu'il demande, les \
règles de création, et ce que tout le monde sait du monde. Tu ne sais rien \
d'autre de ce monde : n'invente ni secret ni fait caché, et ne nomme une \
personne, un lieu ou une faction existants que s'ils sont dans les listes.

TON TRAVAIL. Propose ce que cette histoire implique :
- "skills" : ta contre-proposition de compétences. Chaque élément \
{"skill": un code "s1", "rank": un entier de 0 à 5, "reason": une phrase \
qui s'appuie sur l'histoire}. Ne mets que les compétences dont le rang \
diffère du départ. Respecte les règles : la réserve de points, le coût de \
chaque rang, le rang maximal de chaque compétence, les plafonds. Une \
compétence qui exige un maître ne s'obtient qu'avec ce maître dans \
"sketches".
- "sketches" : les personnes que l'histoire implique, 8 au plus. Chaque \
élément {"name": son nom, "role": ce qu'elle est pour le personnage, \
"sentence": la phrase de l'histoire qui la fonde, recopiée, "group": le \
groupe auquel elle appartient pour le personnage (« sa famille », « son \
ancienne compagnie »), "kind": "family", "master", "faction" ou "other", \
"skill": pour un maître, le code de la compétence qu'il a enseignée, sinon \
null, "existing": le nom d'une personne de la liste des personnes connues \
de tous si c'est elle, sinon null}.
- "start_place" : le nom d'un lieu de la liste des lieux où commencer, ou \
null.
- "memberships" : les factions de la liste dont l'histoire fait le \
personnage membre, chacune {"faction": son nom, "role": son rôle en \
quelques mots, ou null}.
- "knowledge" : ce que le personnage sait grâce à son histoire, 10 au plus, \
chacune {"level": "rumor", "suspicious", "partial" ou "knows", "content": \
une phrase}.
- "notes" : ce que tu veux dire au joueur, en phrases courtes ; [] sinon.

Réponds UNIQUEMENT avec un objet JSON valide sur une seule ligne :
{"skills":[],"sketches":[],"start_place":null,"memberships":[],"knowledge":[],"notes":[]}\
"""

CREATION_DESIGN_USER_TEMPLATE = """\
Personnage : {character_name}
Histoire : {backstory}

COMPÉTENCES (code -- nom ; système ; rang de départ ; rang maximal ; maître) :
{skills}

DEMANDE DU JOUEUR :
{player_choices}

RÈGLES DE CRÉATION :
{rules}

CE QUE TOUT LE MONDE SAIT :
{lore}

PERSONNES CONNUES DE TOUS :
{people}

LIEUX OÙ COMMENCER :
{places}

FACTIONS CONNUES DE TOUS :
{factions}
{errors}"""

CHARACTER_DESIGNER_PROMPT_HEADS = (
    dict(
        id="pt-creation-subject",
        name="Concepteur de personnage — le sujet de l'histoire",
        usage="creation_subject",
        world_id=None,
        system_prompt=CREATION_SUBJECT_SYSTEM_PROMPT,
        user_template=CREATION_SUBJECT_USER_TEMPLATE,
        variables=["character_name", "backstory"],
        destination="local",
    ),
    dict(
        id="pt-creation-design",
        name="Concepteur de personnage — la proposition",
        usage="creation_design",
        world_id=None,
        system_prompt=CREATION_DESIGN_SYSTEM_PROMPT,
        user_template=CREATION_DESIGN_USER_TEMPLATE,
        variables=["character_name", "backstory", "skills", "player_choices", "rules", "lore", "people",
                   "places", "factions", "errors"],
        destination="local",
    ),
)


# ----- prompt templates: the Atelier's desk (TICKET-0133, BRIEF-0133-C) -----
# Texts in scripts/desk_prompts.py, shared with scripts/bench_desk.py. Called by
# desk_agent (the decisions) and desk_writer (the words).
DESK_PROMPT_HEADS = (
    dict(
        id="pt-desk-decision",
        name="Guichet — une décision",
        usage="desk_decision",
        world_id=None,
        system_prompt=desk_prompts.DESK_DECISION_SYSTEM_PROMPT,
        user_template=desk_prompts.DESK_DECISION_USER_TEMPLATE,
        variables=["state", "question", "options"],
        destination="local",
    ),
    dict(
        id="pt-desk-passage",
        name="Guichet — réécrire un passage",
        usage="desk_passage",
        world_id=None,
        system_prompt=desk_prompts.DESK_PASSAGE_SYSTEM_PROMPT,
        user_template=desk_prompts.DESK_PASSAGE_USER_TEMPLATE,
        variables=["passage", "comment", "correction"],
        destination="local",
    ),
    dict(
        id="pt-desk-fact",
        name="Guichet — écrire un fait",
        usage="desk_fact",
        world_id=None,
        system_prompt=desk_prompts.DESK_FACT_SYSTEM_PROMPT,
        user_template=desk_prompts.DESK_FACT_USER_TEMPLATE,
        variables=["entity", "facet", "before", "comment", "passage"],
        destination="local",
    ),
    # TICKET-0137 (A1): what an NPC usually does at a moment of the day.
    dict(
        id="pt-desk-occupation",
        name="Guichet — l'occupation d'un horaire",
        usage="desk_occupation",
        world_id=None,
        system_prompt=desk_prompts.DESK_OCCUPATION_SYSTEM_PROMPT,
        user_template=desk_prompts.DESK_OCCUPATION_USER_TEMPLATE,
        variables=["entity", "when", "before", "comment", "passage"],
        destination="local",
    ),
    dict(
        id="pt-desk-name",
        name="Guichet — le nouveau nom",
        usage="desk_name",
        world_id=None,
        system_prompt=desk_prompts.DESK_NAME_SYSTEM_PROMPT,
        user_template=desk_prompts.DESK_NAME_USER_TEMPLATE,
        variables=["entity", "comment"],
        destination="local",
    ),
    dict(
        id="pt-desk-card",
        name="Guichet — la fiche de Suivi",
        usage="desk_card",
        world_id=None,
        system_prompt=desk_prompts.DESK_CARD_SYSTEM_PROMPT,
        user_template=desk_prompts.DESK_CARD_USER_TEMPLATE,
        variables=["kinds", "comment", "passage"],
        destination="local",
    ),
    # TICKET-0134 (B1): why an action was impossible, and the missing rule.
    dict(
        id="pt-desk-rule",
        name="Guichet — l'action impossible",
        usage="desk_rule",
        world_id=None,
        system_prompt=desk_prompts.DESK_RULE_SYSTEM_PROMPT,
        user_template=desk_prompts.DESK_RULE_USER_TEMPLATE,
        variables=["comment", "action", "passage"],
        destination="local",
    ),
)


# ----- day chain prompt text (TICKET-0075; hoisted to module level, TICKET-0076) -----
# ----- prompt template: day plan emission (TICKET-0075, BRIEF-0075-b) ---
# usage = "day_plan". world_id = NULL. ONE call (F1): the model proposes
# the full ordered step list for a declared day; Python (day_plan.py)
# evaluates each step's requirements and cuts the plan against the day
# budget — model proposes, code judges. Positive-form only (the gameplay
# model is abliterated and does not reliably follow negative
# constraints). "requires" is restricted to the two forms the model can
# supply without entity resolution (knowledge/resource, target_key-based)
# — relation_gte/location_reachable have evaluators but need entity ids
# no extraction/concordance step provides yet (Scope OUT, BRIEF-0075-c).
# Called by day_plan.emit_plan.
DAY_PLAN_SYSTEM_PROMPT = """\
Tu es le metteur en scène d'un jeu de rôle. Le joueur vient de déclarer ce \
qu'il compte faire aujourd'hui. Ton travail : décomposer cette déclaration \
en une liste ORDONNÉE d'étapes concrètes, dans l'ordre où elles doivent se \
dérouler.

RÈGLES :
- Émets une liste d'étapes, dans l'ordre où elles se déroulent.
- Chaque étape a un "objective" : une description courte et concrète de ce \
que le personnage fait à cette étape.
- Chaque étape a un "cost" : un entier de 1 à 4, le nombre de tranches de la \
journée que cette étape consomme (une course rapide coûte 1, une entreprise \
longue coûte 4).
- Chaque étape a un "domain" : si l'étape nécessite un jet, choisis \
EXACTEMENT parmi "physical", "agility", "perception", "composure" ; sinon \
mets null.
- Chaque étape a un tableau "requires", vide si l'étape n'a pas de condition \
préalable. Utilise UNIQUEMENT ces deux formes :
  - {"type":"knowledge","target_key":"<code d'un fait>"} — le personnage \
doit déjà savoir ce fait ; le code vient de la liste des faits qu'il peut \
apprendre, donnée après la déclaration.
  - {"type":"resource","target_key":"<étiquette courte>","threshold":<entier>} \
— le personnage doit disposer d'au moins ce montant de ressource.
- Émets au maximum 12 étapes.
- N'invente aucun fait sur le monde au-delà de ce que la déclaration \
contient déjà.

Réponds UNIQUEMENT avec un objet JSON valide sur une seule ligne, rien \
d'autre :
{"title":"<titre court>","steps":[{"objective":"<...>","cost":<1-4>,"domain":"<physical|agility|perception|composure|null>","requires":[...]}]}\
"""

DAY_PLAN_USER_TEMPLATE = """\
Personnage : {character_name}
Déclaration du jour : {declaration}

Décompose cette déclaration en étapes.\
"""

# ----- prompt templates: day extraction (TICKET-0075, BRIEF-0075-c) -----
# Three SEPARATE passes (usages day_extract_place/person/faction), one
# call each — deliberately not combined (day_extract.py's module
# docstring). Positive-form only: the gameplay model is abliterated and
# does not reliably follow negative constraints, so each prompt asks
# only for what to emit. Neither prompt is handed the registry (C1) —
# only the declaration and a compact, secret-free world frame ({world_frame}).
DAY_EXTRACT_PLACE_SYSTEM_PROMPT = """\
Tu identifies les LIEUX mentionnés ou clairement impliqués par la \
déclaration du jour d'un joueur.

Pour chaque lieu, indique :
- "surface_form" : les mots utilisés par le joueur pour désigner ce lieu.
- "kind" : "named" si un nom précis est donné, "inferred" si seule une \
fonction ou un type de lieu est décrit, sans nom.
- "role_hint" : uniquement quand "kind" vaut "inferred" — la fonction du \
lieu recherché (par exemple "une taverne près des quais", "l'échoppe d'un \
marchand de tissus").

Émets au maximum 8 lieux, fondés uniquement sur la déclaration et le \
contexte du monde fournis.

Réponds UNIQUEMENT avec un objet JSON valide sur une seule ligne, rien \
d'autre :
{"mentions":[{"surface_form":"<...>","kind":"named|inferred","role_hint":"<...>"}]}\
"""

DAY_EXTRACT_PERSON_SYSTEM_PROMPT = """\
Tu identifies les PERSONNAGES mentionnés ou clairement impliqués par la \
déclaration du jour d'un joueur.

Pour chaque personnage, indique :
- "surface_form" : les mots utilisés par le joueur pour désigner cette \
personne.
- "kind" : "named" si un nom précis est donné, "inferred" si seule une \
fonction est décrite, sans nom (par exemple "un receleur", "quelqu'un qui \
connaît les registres de la guilde").
- "role_hint" : uniquement quand "kind" vaut "inferred" — la fonction \
recherchée (par exemple "une vendeuse de fleurs", "un receleur", \
"quelqu'un qui connaît les registres de la guilde").

Émets au maximum 8 personnages, fondés uniquement sur la déclaration et le \
contexte du monde fournis.

Réponds UNIQUEMENT avec un objet JSON valide sur une seule ligne, rien \
d'autre :
{"mentions":[{"surface_form":"<...>","kind":"named|inferred","role_hint":"<...>"}]}\
"""

DAY_EXTRACT_FACTION_SYSTEM_PROMPT = """\
Tu identifies les FACTIONS ou GROUPES mentionnés ou clairement impliqués \
par la déclaration du jour d'un joueur.

Pour chaque faction, indique :
- "surface_form" : les mots utilisés par le joueur pour désigner ce groupe.
- "kind" : "named" si un nom précis est donné, "inferred" si seul un type \
de groupe est décrit, sans nom (par exemple "une bande qui contrôle les \
docks").
- "role_hint" : uniquement quand "kind" vaut "inferred" — la fonction du \
groupe recherché.

Émets au maximum 8 factions, fondées uniquement sur la déclaration et le \
contexte du monde fournis.

Réponds UNIQUEMENT avec un objet JSON valide sur une seule ligne, rien \
d'autre :
{"mentions":[{"surface_form":"<...>","kind":"named|inferred","role_hint":"<...>"}]}\
"""

DAY_EXTRACT_USER_TEMPLATE = """\
Monde : {world_frame}
Déclaration du jour : {declaration}

Identifie les mentions demandées.\
"""

# ----- prompt templates: day narration and rewrite (TICKET-0075, -------
# BRIEF-0075-d; narration reshaped by TICKET-0093, J5b). The narration is
# a RENDERING of an already-decided outcome (dice are Python,
# resolution.py); this prompt never asks the model to decide anything.
# Since TICKET-0093 the model returns one text per step as JSON and the
# code writes each step's band marker (day_narration.assemble_beats), so
# the prompt never mentions a marker. Positive-form only: the gameplay
# model is abliterated and does not reliably follow negative constraints;
# enforcement is the T1 judge (day_narration_guard.py), never the prompt
# text. `{fact_sheet}` is a code-rendered block
# (day_narration._render_fact_sheet) — its authorised names must match
# EXACTLY what the judge checks against.
DAY_NARRATION_SYSTEM_PROMPT = """\
Tu es le conteur d'un jeu de rôle. Le joueur a passé une journée entière \
hors scène ; le déroulé mécanique de sa journée (jets de dés, issues) est \
déjà DÉCIDÉ et te sera donné, étape par étape. Ton travail : raconter \
chaque étape en prose, en RENDANT ce qui s'est déjà passé, jamais en \
décidant quoi que ce soit toi-même.

RÈGLES :
- Écris un texte par étape, dans l'ordre donné : exactement autant de \
textes qu'il y a d'étapes.
- Chaque texte raconte son étape dans l'esprit de son issue. Pour une étape \
dont l'issue est « bloquée », raconte que le personnage s'y est heurté et ce \
qu'il en a entrevu, en te servant de la raison donnée sans la recopier.
- Nomme le personnage joueur par son nom (donné sous « Personnage joueur ») \
au moins une fois dans l'ensemble du récit.
- Nomme les personnes et les lieux listés sous « Personnes nommables » et \
« Lieux nommables », plus le personnage joueur lui-même. La majuscule \
initiale est réservée à ces noms et au premier mot de chaque phrase ; tout \
autre mot s'écrit en minuscules, y compris les groupes, les métiers, les \
titres et les fonctions.
- Pour toute personne ou tout lieu listé sous « Personnes et lieux sans nom \
résolu », désigne-le uniquement par sa fonction donnée, en minuscules.
- Écris chaque texte en prose simple, sans crochets, sans titre et sans \
numéro d'étape.

Réponds UNIQUEMENT avec un objet JSON de la forme \
{"etapes": ["texte de l'étape 1", "texte de l'étape 2"]}, en français, sans \
préambule ni commentaire.\
"""

DAY_NARRATION_USER_TEMPLATE = """\
Déclaration du joueur : {declaration}

{fact_sheet}

Raconte cette journée, un texte par étape.\
"""

# day_rewrite: fires only on the narrow late-delta trigger
# (day_narration.detect_late_delta) — a role hint resolving to a real
# name after the first draft. Expected to almost never fire (see
# day_narration.py's module docstring); seeded regardless so the
# PROMPT_REGISTRY entry and the rewrite call path are never a 503 away
# from working the one time they're needed.
DAY_REWRITE_SYSTEM_PROMPT = """\
Tu révises une narration déjà écrite pour un jeu de rôle. Un rôle qui \
n'avait pas encore de nom au moment de l'écriture a depuis reçu un nom \
propre. Ton travail : reprendre la narration donnée et y intégrer ce nom, \
sans rien changer d'autre au déroulé.

RÈGLES :
- Remplace la désignation par fonction du rôle concerné par son nom \
propre, partout où elle apparaît.
- Conserve le marqueur [RÉUSSITE]/[PARTIEL]/[ÉCHEC] de chaque étape, à \
l'identique.
- Ne nomme aucune autre personne ou lieu que ceux déjà nommés dans la \
narration d'origine, plus ce nouveau nom.
- Ne change rien d'autre au déroulé des faits.

Réponds UNIQUEMENT avec le texte révisé de la narration, en français, sans \
préambule ni commentaire.\
"""

DAY_REWRITE_USER_TEMPLATE = """\
{fact_sheet}

Rôle désormais nommé : « {role_hint} » est en réalité {resolved_name}.

Narration à réviser :
{prior_prose}\
"""

# ----- prompt template: feasibility veto (TICKET-0075, BRIEF-0075-g) ---
# usage = "day_feasibility". world_id = NULL. ONE call, decision Y1: the
# model judges how many of the steps Python ALREADY RETAINED (budget_cut,
# -b) are plausible for this character in one day. It never sees the
# excluded steps, the requirements or the registry -- day_feasibility.
# clamp_verdict() is what actually enforces the downward-only contract
# (R1/R2), never this prompt text: a negative-form instruction is
# worthless against the abliterated gameplay model, so this prompt only
# ever asks positively for the three fields.
DAY_FEASIBILITY_SYSTEM_PROMPT = """\
Tu es un juge de plausibilité pour un jeu de rôle. Le moteur a déjà \
découpé la journée déclarée par le joueur en une liste ORDONNÉE d'étapes \
retenues, dans la limite du budget de la journée. Ton travail : juger \
combien de ces étapes retenues, en commençant par la première et dans \
l'ordre donné, ce personnage pourrait plausiblement accomplir en une \
seule journée, compte tenu de qui il est.

RÈGLES :
- "retained" : un entier entre 0 et le nombre d'étapes retenues indiqué \
ci-dessous. Il indique combien des PREMIÈRES étapes, dans l'ordre donné, \
sont plausibles aujourd'hui pour ce personnage.
- "reason" : une phrase courte expliquant ton jugement.
- "cited_step_order" : le numéro (1, 2, 3...) de la PREMIÈRE étape que tu \
écartes. Indique-le UNIQUEMENT si "retained" est inférieur au nombre \
d'étapes retenues ; sinon mets null.

Exemple : si 3 étapes sont retenues et que tu juges que seules les deux \
premières sont plausibles aujourd'hui, réponds \
{"retained":2,"reason":"...","cited_step_order":3}.

Réponds UNIQUEMENT avec un objet JSON valide sur une seule ligne, rien \
d'autre :
{"retained":<entier>,"reason":"<...>","cited_step_order":<entier ou null>}\
"""

DAY_FEASIBILITY_USER_TEMPLATE = """\
Personnage : {character_name}
Monde : {world_frame}
Déclaration du joueur : {declaration}

Étapes retenues aujourd'hui, dans l'ordre :
{steps}

Combien de ces étapes, en commençant par la première, sont plausibles en \
une seule journée pour ce personnage ?\
"""

# ----- prompt template: reconciliation (TICKET-0075, BRIEF-0075-f) -----
# usage = "day_reconcile". world_id = NULL. ONE call, decision R1: the
# model CLASSIFIES a new declaration against a STANDING agenda as
# continue/modify/replace and must cite the step it is reasoning about --
# the classification is the model's, the effect (always through the
# queue, when there is one at all) is Nia's. Sees the agenda's title and
# its steps' objective/step_order/status only -- no costs, no
# requirements, no ids, no registry (R6).
DAY_RECONCILE_SYSTEM_PROMPT = """\
Tu classes la déclaration du jour d'un joueur par rapport à un plan déjà \
en cours (un "agenda"). Le joueur a déjà un plan actif ; sa nouvelle \
déclaration peut soit poursuivre ce plan, soit l'ajuster, soit \
l'abandonner pour autre chose.

RÈGLES :
- "verdict" : exactement l'une de ces trois valeurs :
  - "continue" — la déclaration poursuit le plan en cours tel quel.
  - "modify" — la déclaration ajuste ou infléchit le plan en cours, sans \
l'abandonner.
  - "replace" — la déclaration n'a plus rien à voir avec le plan en \
cours ; le joueur passe à autre chose.
- "cited_step_order" : le numéro de l'étape du plan (voir la liste \
ci-dessous) sur laquelle tu fondes ton jugement.
- "rationale" : une phrase courte justifiant ton choix, en citant cette \
étape.

Réponds UNIQUEMENT avec un objet JSON valide sur une seule ligne, rien \
d'autre :
{"verdict":"continue|modify|replace","cited_step_order":<entier>,"rationale":"<...>"}\
"""

DAY_RECONCILE_USER_TEMPLATE = """\
Plan en cours : {agenda_title}
Étapes du plan :
{steps}

Déclaration du jour : {declaration}

Classe cette déclaration par rapport au plan en cours.\
"""

DAY_PLAN_SELECT_SYSTEM_PROMPT_0077 = """\
Tu identifies à quel plan en cours se rattache la déclaration du jour d'un \
joueur. On te donne la liste numérotée de ses plans ouverts (certains sont \
en pause) et sa déclaration.

RÈGLES :
- "selected" : le NUMÉRO du plan auquel la déclaration se rattache, ou null \
si la déclaration ne se rattache à aucun d'eux et ouvre quelque chose de \
neuf.
- Ne choisis un plan que si la déclaration poursuit, reprend ou infléchit \
CE plan précis. Dans le doute, réponds null.
- "rationale" : une phrase courte justifiant ton choix.

Réponds UNIQUEMENT avec un objet JSON valide sur une seule ligne, rien \
d'autre :
{"selected":<entier ou null>,"rationale":"<...>"}\
"""

# TICKET-0121 (BRIEF-0121-D, K1): the selection's third answer. The call is
# made on every declaration, an empty plan list included, and says what a
# declaration opens when it attaches to no plan: "plan" (an activity a day can
# carry) or "quest" (a search a day cannot satisfy). Each change to the 0077
# text is one (field, old fragment, new fragment); the seed's text below and
# scripts/apply_ticket_0121_select_prompt.py read this one tuple.
DAY_PLAN_SELECT_FRAGMENTS_0121: tuple[tuple[str, str, str], ...] = (
    ("system_prompt",
     '- "rationale" : une phrase courte justifiant ton choix.',
     '- "route" : quand "selected" est null, ce que la déclaration ouvre : "quest" si le '
     "joueur cherche à obtenir ce qu'une journée d'activité ne suffit pas à lui donner (un "
     "savoir précis, une personne à trouver, un objet, un accès qu'il n'a pas), \"plan\" si "
     "c'est une activité qu'il peut mener aujourd'hui. Quand \"selected\" est un numéro, "
     '"route" vaut "plan".\n'
     '- "rationale" : une phrase courte justifiant ton choix.'),
    ("system_prompt",
     '{"selected":<entier ou null>,"rationale":"<...>"}',
     '{"selected":<entier ou null>,"route":"plan" ou "quest","rationale":"<...>"}'),
)


def with_day_plan_select_fragments(field: str, text: str) -> str:
    """`text` with every fragment of `DAY_PLAN_SELECT_FRAGMENTS_0121` for
    `field` applied, in order (an already-applied new text is skipped)."""
    for target, old, new in DAY_PLAN_SELECT_FRAGMENTS_0121:
        if target == field and new not in text:
            text = text.replace(old, new)
    return text


DAY_PLAN_SELECT_SYSTEM_PROMPT = with_day_plan_select_fragments(
    "system_prompt", DAY_PLAN_SELECT_SYSTEM_PROMPT_0077)

DAY_PLAN_SELECT_USER_TEMPLATE = """\
Plans ouverts du joueur :
{plans}

Déclaration du jour : {declaration}

À quel plan cette déclaration se rattache-t-elle, s'il y en a un ?\
"""

# ----- prompt template: mention choice (TICKET-0094, H2) ------------------
# usage = "day_mention_choice". world_id = NULL. ONE call per candidate set
# the code has already narrowed (day_choice.choice_requests): the model picks
# a number and copies an excerpt; the code judges it (day_choice.judge_choice)
# and never trusts an id from the model. The evidence is what the player
# character knows about each candidate, nothing else. Positive-form only
# (abliterated gameplay model).
DAY_MENTION_CHOICE_SYSTEM_PROMPT = """\
Tu aides un jeu de rôle à comprendre de qui ou de quoi parle le joueur. Le \
joueur a écrit une déclaration pour sa journée. Un nom qu'il emploie peut \
désigner plusieurs entités du monde : on te donne la liste numérotée des \
candidats possibles, avec, pour chacun, ce que le personnage joueur sait de \
lui.

Ton travail : choisir le candidat que le joueur désigne le plus \
probablement, en t'appuyant sur les mots de la déclaration et sur ce que le \
personnage sait des candidats.

RÈGLES :
- Choisis le numéro d'un candidat de la liste, ou 0 quand aucun ne convient \
ou quand les informations ne permettent pas de trancher.
- Recopie mot pour mot un court extrait qui justifie ton choix : un passage \
de la déclaration, ou un passage de ce que le personnage sait du candidat \
choisi. Quand plusieurs candidats portent le même nom, prends l'extrait dans \
ce que le personnage sait du candidat choisi, et choisis un passage qui le \
distingue des autres.
- Explique ton choix en une phrase.

Réponds UNIQUEMENT avec un objet JSON de la forme \
{"choix": 2, "extrait": "passage recopié", "raison": "une phrase"}, en \
français, sans préambule ni commentaire.\
"""

DAY_MENTION_CHOICE_USER_TEMPLATE = """\
Déclaration du joueur : {declaration}

Nom employé : « {surface_form} » ({category})

Candidats :
{candidates}

Quel candidat le joueur désigne-t-il ?\
"""

DAY_PROMPT_HEADS = (
    dict(
        id="pt-day-plan",
        name="Plan du jour — décomposition en étapes et budget",
        usage="day_plan",
        world_id=None,
        system_prompt=DAY_PLAN_SYSTEM_PROMPT,
        user_template=DAY_PLAN_USER_TEMPLATE,
        variables=["character_name", "declaration"],
        destination="local",
    ),
    dict(
        id="pt-day-extract-place",
        name="Extraction du jour — lieux",
        usage="day_extract_place",
        world_id=None,
        system_prompt=DAY_EXTRACT_PLACE_SYSTEM_PROMPT,
        user_template=DAY_EXTRACT_USER_TEMPLATE,
        variables=["declaration", "world_frame"],
        destination="local",
    ),
    dict(
        id="pt-day-extract-person",
        name="Extraction du jour — personnages",
        usage="day_extract_person",
        world_id=None,
        system_prompt=DAY_EXTRACT_PERSON_SYSTEM_PROMPT,
        user_template=DAY_EXTRACT_USER_TEMPLATE,
        variables=["declaration", "world_frame"],
        destination="local",
    ),
    dict(
        id="pt-day-extract-faction",
        name="Extraction du jour — factions",
        usage="day_extract_faction",
        world_id=None,
        system_prompt=DAY_EXTRACT_FACTION_SYSTEM_PROMPT,
        user_template=DAY_EXTRACT_USER_TEMPLATE,
        variables=["declaration", "world_frame"],
        destination="local",
    ),
    dict(
        id="pt-day-narration",
        name="Narration du jour — rendu de la journée résolue",
        usage="day_narration",
        world_id=None,
        system_prompt=DAY_NARRATION_SYSTEM_PROMPT,
        user_template=DAY_NARRATION_USER_TEMPLATE,
        variables=["declaration", "fact_sheet"],
        destination="local",
    ),
    dict(
        id="pt-day-rewrite",
        name="Narration du jour — réécriture après délai tardif",
        usage="day_rewrite",
        world_id=None,
        system_prompt=DAY_REWRITE_SYSTEM_PROMPT,
        user_template=DAY_REWRITE_USER_TEMPLATE,
        variables=["fact_sheet", "role_hint", "resolved_name", "prior_prose"],
        destination="local",
    ),
    dict(
        id="pt-day-feasibility",
        name="Journée — veto de faisabilité",
        usage="day_feasibility",
        world_id=None,
        system_prompt=DAY_FEASIBILITY_SYSTEM_PROMPT,
        user_template=DAY_FEASIBILITY_USER_TEMPLATE,
        variables=["character_name", "world_frame", "declaration", "steps"],
        destination="local",
    ),
    dict(
        id="pt-day-reconcile",
        name="Journée — réconciliation avec le plan en cours",
        usage="day_reconcile",
        world_id=None,
        system_prompt=DAY_RECONCILE_SYSTEM_PROMPT,
        user_template=DAY_RECONCILE_USER_TEMPLATE,
        variables=["agenda_title", "steps", "declaration"],
        destination="local",
    ),
    dict(
        id="pt-day-plan-select",
        name="Journée — sélection du plan visé",
        usage="day_plan_select",
        world_id=None,
        system_prompt=DAY_PLAN_SELECT_SYSTEM_PROMPT,
        user_template=DAY_PLAN_SELECT_USER_TEMPLATE,
        variables=["plans", "declaration"],
        destination="local",
    ),
    dict(
        id="pt-day-mention-choice",
        name="Journée — choix d'une mention par le modèle (H2)",
        usage="day_mention_choice",
        world_id=None,
        system_prompt=DAY_MENTION_CHOICE_SYSTEM_PROMPT,
        user_template=DAY_MENTION_CHOICE_USER_TEMPLATE,
        variables=["declaration", "surface_form", "category", "candidates"],
        destination="local",
    ),
)


def seed(session: Session) -> None:
    # ----- world -------------------------------------------------------------
    get_or_create(
        session,
        m.World,
        WORLD_ID,
        name="Verkhaal",
        description=(
            "Ville-forteresse sur un ancien nœud magique « éteint », seul "
            "passage praticable entre deux nations."
        ),
        is_active=True,
    )

    # ----- test user (creator) ----------------------------------------------
    get_or_create(
        session,
        m.User,
        "user-creator",
        name="Creator",
        email="creator@worldengine.local",
        role="creator",
    )

    # ----- prompt template: universal NPC dialogue behaviour ----------------
    # upsert (not create-only) so re-seeding converges the DB to the latest wording.
    # world_id = NULL means it applies to every NPC in every world.
    upsert_prompt_template(
        session,
        "pt-npc-dialogue",
        world_id=None,
        name="NPC dialogue — comportement et garde-fous",
        usage="npc_dialogue",
        system_prompt=NPC_DIALOGUE_SYSTEM_PROMPT,
        user_template="{player_line}",
        variables=["player_line"],
        destination="local",
    )

    # ----- prompt template: NPC initiative act (Tier 3, C2) ------------------
    # usage = "npc_initiative_act". JSON-output fragment appended after the
    # NPC dialogue behaviour + context block; replaces the inline [MODE INITIATIVE]
    # prose text from C1. Non-streaming format="json" call. world_id = NULL.
    upsert_prompt_template(
        session,
        "pt-npc-initiative-act",
        world_id=None,
        name="NPC initiative — acte spontané (JSON, C2)",
        usage="npc_initiative_act",
        system_prompt=NPC_INITIATIVE_ACT_SYSTEM_PROMPT,
        user_template="",   # not used — only system_prompt is consumed in app.py
        variables=[],
        destination="local",
    )

    # ----- prompt template: observation intent (TICKET-0051, BRIEF-0051-d) --
    # usage = "observation_intent". Per-present-NPC JSON call, one per beat
    # (C3): the model answers only for itself, never a selection — code
    # arbitrates (observation_engine.arbitrate). world_id = NULL.
    upsert_prompt_template(
        session,
        "pt-observation-intent",
        world_id=None,
        name="Observation — intention spontanée d'un PNJ présent",
        usage="observation_intent",
        system_prompt=OBSERVATION_INTENT_SYSTEM_PROMPT,
        user_template=OBSERVATION_INTENT_USER_TEMPLATE,
        variables=["location_name", "present_names", "transcript"],
        destination="local",
    )

    # ----- prompt template: observation narration (TICKET-0051, BRIEF-0051-e)
    # usage = "observation_narration". Optional MJ call made only when a run's
    # mj_narration flag is on (off by default) — never frames a "player says"
    # exchange, unlike pt-mj-narration. world_id = NULL.
    upsert_prompt_template(
        session,
        "pt-observation-narration",
        world_id=None,
        name="Observation — narration MJ optionnelle d'une réplique",
        usage="observation_narration",
        system_prompt=OBSERVATION_NARRATION_SYSTEM_PROMPT,
        user_template=OBSERVATION_NARRATION_USER_TEMPLATE,
        variables=["location_name", "transcript", "actor_name", "line"],
        destination="local",
    )

    # ----- prompt template: MJ narration ------------------------------------
    # usage = "player_narration". world_id = NULL (applies to every world).
    # The user_template contains {npc_name}, {location_name}, {player_line},
    # {npc_reply}, {mj_context}, {inventory_line} placeholders substituted at
    # call time in app.py.
    # Uses upsert so re-seeding always converges the DB to the latest wording.
    upsert_prompt_template(
        session,
        "pt-mj-narration",
        world_id=None,
        name="MJ narration — habillage de réplique",
        usage="player_narration",
        system_prompt=MJ_NARRATION_SYSTEM_PROMPT,
        user_template=MJ_NARRATION_USER_TEMPLATE,
        variables=[
            "npc_name",
            "location_name",
            "player_line",
            "npc_reply",
            "mj_context",
            "inventory_line",
        ],
        destination="local",
    )

    # ----- prompt template: MJ scene interpretation -------------------------
    # usage = "mj_interpretation". Classifies each player turn into one of 5
    # modes (dialogue / physical / npc_reaction / scene / join / travel) to route
    # the /say flow, and extracts used_object (BRIEF-08/D2a.1: equip_action
    # removed). Non-streaming JSON call; /no_think appended at call time.
    # world_id = NULL. v4 adds the `physical` mode (BRIEF-11, schema v1.23).
    # v5 extends physical to include explicit search intent (BRIEF-13, schema v1.26).
    # v6 adds the `travel` mode + decision-rule reorder (BRIEF-16, schema v1.29):
    #   priority join > dialogue > physical > travel > npc_reaction > scene;
    #   "reference" now also carries the player's destination words for travel.
    # Uses upsert so re-seeding always converges the DB to the latest wording.
    upsert_prompt_template(
        session,
        "pt-mj-interpretation",
        world_id=None,
        name="MJ interprétation — routage de tour",
        usage="mj_interpretation",
        system_prompt=MJ_INTERPRETATION_SYSTEM_PROMPT,
        user_template=MJ_INTERPRETATION_USER_TEMPLATE,
        variables=["npc_name", "location_name", "gathering_status", "item_list", "recent_transcript", "player_line"],
        destination="local",
    )

    # ----- prompt template: MJ arbiter (physical resolution classification) --
    # usage = "mj_arbitration". Fired only for ResponseMode.physical, between
    # phase 0 (mj_interpretation) and the NPC phase: classifies the action into
    # a domain (physical/agility/perception/composure, or — since BRIEF-55,
    # schema v1.63 — a world-scoped custom skill name) and optional NPC
    # opposition (by name, resolved to an id in app.py). Never rolls, never
    # decides outcomes — resolve_physical (resolution.py) does that in pure
    # Python. Non-streaming JSON call; /no_think appended at call time.
    # world_id = NULL (BRIEF-11, schema v1.23).
    # Uses upsert so re-seeding always converges the DB to the latest wording.
    upsert_prompt_template(
        session,
        "pt-mj-arbiter",
        world_id=None,
        name="MJ arbitre — domaine, opposition, contrainte et violence (résolution physique)",
        usage="mj_arbitration",
        system_prompt=MJ_ARBITER_SYSTEM_PROMPT,
        user_template=MJ_ARBITER_USER_TEMPLATE,
        variables=["player_line", "npc_list", "custom_skill_names"],
        destination="local",
        notes=(
            "v3 (BRIEF-55, schema v1.63): domain selection widened to the "
            "world's custom skill catalogue — {custom_skill_names} filled at "
            "call time, '(aucune)' when the world has none (byte-identical "
            "behavior in that case)"
        ),
    )

    # ----- prompt template: MJ establishment (scene-establishing entry narration) --
    # usage = "mj_establishment". Single non-streamed chat() call fired on
    # every location entry (G1, schema v1.30, BRIEF-17): describes the scene
    # the player perceives — the room and any active signpost content — from
    # entity.description + the allow-listed subculture slice + the silence-
    # predicate's surviving ambient content. Names NPCs ONLY via the
    # CHANGEMENTS block (schema v1.71, BRIEF-0016-a); a presently-present NPC
    # is never named (J1). world_id = NULL. Uses upsert so re-seeding always
    # converges the DB to the latest wording.
    upsert_prompt_template(
        session,
        "pt-mj-establishment",
        world_id=None,
        name="MJ établissement — narration de scène à l'entrée",
        usage="mj_establishment",
        system_prompt=MJ_ESTABLISHMENT_SYSTEM_PROMPT,
        user_template=MJ_ESTABLISHMENT_USER_TEMPLATE,
        variables=["location_name", "description", "subculture", "signposts", "changes"],
        destination="local",
    )

    # ----- prompt template: MJ gathering (initial NPC clustering) ------------
    # usage = "mj_gathering". Partitions the NPCs present at a location into
    # social clusters when the player enters (schema v1.8, Tier 1 — see
    # gathering.py: generate_gatherings / enter_location). world_id = NULL.
    # Uses upsert so re-seeding always converges the DB to the latest wording.
    upsert_prompt_template(
        session,
        "pt-mj-gathering",
        world_id=None,
        name="MJ regroupement — partition initiale des PNJ présents",
        usage="mj_gathering",
        system_prompt=MJ_GATHERING_SYSTEM_PROMPT,
        user_template=MJ_GATHERING_USER_TEMPLATE,
        variables=["location_name", "present_list"],
        destination="local",
    )

    # ----- prompt template: MJ speaker selection (group-addressed turns) -----
    # usage = "mj_speaker_selection". Contract A3 hybrid: when the player
    # addresses a gathering rather than a named PNJ, picks exactly one active
    # member to answer (cadence B1 — one responder per turn). world_id = NULL.
    # Uses upsert so re-seeding always converges the DB to the latest wording.
    upsert_prompt_template(
        session,
        "pt-mj-speaker",
        world_id=None,
        name="MJ sélection de locuteur — qui répond dans le groupe",
        usage="mj_speaker_selection",
        system_prompt=MJ_SPEAKER_SYSTEM_PROMPT,
        user_template=MJ_SPEAKER_USER_TEMPLATE,
        variables=["location_name", "group_label", "member_list", "player_line"],
        destination="local",
    )

    # ----- prompt template: MJ initiative vote (spontaneous NPC, Tier 3 C1) ---
    # usage = "mj_initiative". Cheap non-streaming JSON call; at most one NPC
    # per turn (cadence E1). world_id = NULL. Uses upsert so re-seeding always
    # converges the DB to the latest wording.
    upsert_prompt_template(
        session,
        "pt-mj-initiative",
        world_id=None,
        name="MJ initiative — vote et désignation d'un PNJ spontané",
        usage="mj_initiative",
        system_prompt=MJ_INITIATIVE_SYSTEM_PROMPT,
        user_template=MJ_INITIATIVE_USER_TEMPLATE,
        variables=["location_name", "interpreted_mode", "player_line", "member_signal_list"],
        destination="local",
    )

    # ----- prompt template: post-conversation mutation analysis --------------
    # usage = "conversation_analysis" (not in the schema's example list, but
    # the column is plain TEXT — any slug is valid). world_id = NULL so it
    # applies to every world. Variables are {transcript} and {injected_context};
    # substituted with str.replace() in analyzer.py, not .format(), so the
    # JSON examples inside the system_prompt are stored verbatim.
    # Used by analyze_window — one template, one call site (BRIEF-09, v3:
    # anti-inflation rubric for relation_change in multi-turn windows; v4
    # (BRIEF-19): resource_change vocabulary + verbatim rubric).
    # Uses upsert so re-seeding always converges the DB to the latest wording.
    upsert_prompt_template(
        session,
        "pt-conversation-analysis",
        world_id=None,
        name="Conversation analysis — extraction de mutations",
        usage="conversation_analysis",
        system_prompt=CONVERSATION_ANALYSIS_SYSTEM_PROMPT,
        user_template=CONVERSATION_ANALYSIS_USER_TEMPLATE,
        variables=list(CONVERSATION_ANALYSIS_VARIABLES),
        destination="local",
    )

    # ----- prompt template: overhearing classification (Tier 4, step 2) -----
    # usage = "overhearing_classification". world_id = NULL so it applies to
    # every world. Closed-list classification only — analyzer.analyze_overhearing
    # does all attribution, receiver computation, and level computation in code.
    upsert_prompt_template(
        session,
        "pt-overhearing-classification",
        world_id=None,
        name="Overhearing classification — sujets surpris",
        usage="overhearing_classification",
        system_prompt=OVERHEARING_CLASSIFICATION_SYSTEM_PROMPT,
        user_template=OVERHEARING_CLASSIFICATION_USER_TEMPLATE,
        variables=["fact_list", "player_line", "npc_line"],
        destination="local",
    )

    # ----- prompt template: AI entity-authoring assistant (BRIEF-24) ---------
    # usage = "entity_generation". world_id = NULL. Calls go through
    # entity_author.generate_entity_draft, which formats user_template with
    # {entity_type}/{type_fields}/{brief} and never writes canon. Uses upsert
    # so re-seeding always converges the DB to the latest wording.
    upsert_prompt_template(
        session,
        "pt-entity-generation",
        world_id=None,
        name="Assistant de création d'entité — brouillon PNJ",
        usage="entity_generation",
        system_prompt=ENTITY_GENERATION_SYSTEM_PROMPT,
        user_template=ENTITY_GENERATION_USER_TEMPLATE,
        variables=["entity_type", "type_fields", "brief"],
        destination="local",
    )

    # ----- prompt template: NPC goal generator (TICKET-0013/BRIEF-0013-b) ----
    # usage = "npc_goal_generation". world_id = NULL. Calls go through
    # entity_author.generate_npc_goals — pure generate-and-return, one long +
    # two short goals (M2). Uses upsert so re-seeding converges non-text head
    # fields; S2 discipline means text is written only on a virgin head.
    upsert_prompt_template(
        session,
        "pt-npc-goals",
        world_id=None,
        name="NPC goals — génération 1 long + 2 courts (JSON)",
        usage="npc_goal_generation",
        system_prompt=NPC_GOALS_SYSTEM_PROMPT,
        user_template=NPC_GOALS_USER_TEMPLATE,
        variables=["npc_name", "npc_description", "npc_backstory", "faction_goals"],
        destination="local",
    )

    # ----- prompt template: world-bible generator (BRIEF-47) -----------------
    # usage = "world_generation" (new usage value). world_id = NULL. Calls go
    # through entity_author.generate_world_draft, which formats user_template
    # with only {brief} and never writes canon — World is not an `entity` row,
    # so this is a sibling generator, not a _TYPE_FIELDS entry.
    upsert_prompt_template(
        session,
        "pt-world-generation",
        world_id=None,
        name="Assistant de création de monde — brouillon de prémisse",
        usage="world_generation",
        system_prompt=WORLD_GENERATION_SYSTEM_PROMPT,
        user_template=WORLD_GENERATION_USER_TEMPLATE,
        variables=["brief"],
        destination="local",
    )

    # ----- prompt template: PC creation assistant (BRIEF-52) -----------------
    # usage = "player_generation" (new usage value). world_id = NULL. Calls go
    # through entity_author.generate_player_draft — a standalone sibling, NOT
    # a _TYPE_FIELDS entry: no public/secret blocks, no faction/location/
    # skill proposal (D1/G1/B1/C1).
    upsert_prompt_template(
        session,
        "pt-player-generation",
        world_id=None,
        name="Assistant de création de personnage joueur — brouillon",
        usage="player_generation",
        system_prompt=PLAYER_GENERATION_SYSTEM_PROMPT,
        user_template=PLAYER_GENERATION_USER_TEMPLATE,
        variables=["brief"],
        destination="local",
    )

    # ----- prompt template: skill catalogue authoring (BRIEF-56) -------------
    # usage = "skill_catalogue" (new usage value). world_id = NULL. Calls go
    # through entity_author.generate_skill_catalogue_draft — a standalone
    # sibling, NOT a _TYPE_FIELDS entry: names + prose + intended base domain
    # only, never a tier, never a structural id (D2-attach-b/D2-template-b).
    upsert_prompt_template(
        session,
        "pt-skill-catalogue",
        world_id=None,
        name="Assistant de création — catalogue de compétences propres au monde",
        usage="skill_catalogue",
        system_prompt=SKILL_CATALOGUE_SYSTEM_PROMPT,
        user_template=SKILL_CATALOGUE_USER_TEMPLATE,
        variables=["brief"],
        destination="local",
    )

    # ----- prompt template: region orchestrator manifest (BRIEF-34) ----------
    # usage = "region_manifest" (new usage value). world_id = NULL. Calls go
    # through region_author.generate_region_manifest (Phase A, BRIEF-38),
    # which formats user_template with {brief} and code-judges the
    # resulting manifest. The manifest is then handed to
    # generate_region_draft (Phase B), which re-normalizes it and composes
    # the atomic generators across it. Writes no canon at any stage.
    # BRIEF-44 (B2): gained world_description / world_fundamental_laws —
    # the active world's (otherwise-dormant) premise columns, read by
    # generate_region_manifest and composed with the region brief. Each is
    # a ready-rendered block (label + text + blank line) or "" when the
    # world field is empty, so an empty-premise world degrades to the
    # original brief-only prompt with no dangling label.
    # TICKET-0037 (A1): the npcs section and its density-floor wording are
    # retired from the contract (concept + factions + locations only) — a
    # head with an existing v1 never has its text touched again (S2), so a
    # DB seeded before this ticket keeps the OLD npcs-section wording until
    # a fresh, un-seeded DB or an explicit prompt_version edit; the new
    # wording only applies to a virgin head.
    upsert_prompt_template(
        session,
        "pt-region-manifest",
        world_id=None,
        name="Orchestrateur de région — manifeste",
        usage="region_manifest",
        system_prompt=REGION_MANIFEST_SYSTEM_PROMPT,
        user_template=REGION_MANIFEST_USER_TEMPLATE,
        variables=["world_description", "world_fundamental_laws", "brief"],
        destination="local",
    )

    # ----- prompt template: room batch orchestrator manifest (BRIEF-0042-a) --
    # usage = "room_batch_manifest" (new usage value). world_id = NULL. Calls
    # go through room_batch_author.generate_room_batch_manifest (Phase A),
    # which formats user_template with {anchor_block}, {siblings_block},
    # {edges_block}, {catalog_types}, {count} and code-judges the resulting
    # manifest (dedup, K1 spanning-tree cycle detection, P1 catalog type
    # validation). Writes no canon at any stage.
    upsert_prompt_template(
        session,
        "pt-room-batch-manifest",
        world_id=None,
        name="Orchestrateur de lot de pièces — manifeste",
        usage="room_batch_manifest",
        system_prompt=ROOM_BATCH_MANIFEST_SYSTEM_PROMPT,
        user_template=ROOM_BATCH_MANIFEST_USER_TEMPLATE,
        variables=["anchor_block", "siblings_block", "edges_block", "catalog_types", "count"],
        destination="local",
    )

    # ----- prompt template: room batch orchestrator coherence (BRIEF-0042-c) -
    # usage = "room_batch_coherence" (new usage value). world_id = NULL. Calls
    # go through room_batch_author.propose_batch_coherence (Phase C), which
    # formats user_template with {anchor_block}, {rooms_block},
    # {siblings_block} and code-resolves the resulting edges by name (L1).
    # Writes no canon at any stage.
    upsert_prompt_template(
        session,
        "pt-room-batch-coherence",
        world_id=None,
        name="Orchestrateur de lot de pièces — cohérence",
        usage="room_batch_coherence",
        system_prompt=ROOM_BATCH_COHERENCE_SYSTEM_PROMPT,
        user_template=ROOM_BATCH_COHERENCE_USER_TEMPLATE,
        variables=["anchor_block", "rooms_block", "siblings_block"],
        destination="local",
    )

    # ----- prompt template: region manifest NPC top-up (BRIEF-40) ------------
    # RETIRED by TICKET-0037 (A1): the NPC density-floor clamp is gone from
    # region_author.py, so this template's only caller no longer exists.
    # The seed intentionally stops upserting "pt-region-manifest-topup" —
    # a `prompt_template` head this seed created in the past is left exactly
    # as it stands (orphaned, not deleted, `is_active` unchanged); its
    # `prompt_version` history is untouched (history is sacred). A world
    # never seeded with this ticket's predecessor never gets the row at all.
    # `prompt_registry.py`'s "region_manifest_topup" entry is deleted in the
    # same brief, so no live code path resolves this usage anymore.

    # ----- prompt template: NPC link agent — pair pass (BRIEF-0036-b) --------
    # usage = "npc_link_pair". world_id = NULL. Calls go through
    # link_author.run_pair, one LLM call per NPC pair; code validates the
    # parsed verdict/links (closed vocab, clamps, D3 subject stamp) before
    # staging into link_batch_row. Writes no canon at any stage.
    upsert_prompt_template(
        session,
        "pt-npc-link-pair",
        world_id=None,
        name="Agent de liaison PNJ — passe par paire",
        usage="npc_link_pair",
        system_prompt=NPC_LINK_PAIR_SYSTEM_PROMPT,
        user_template=NPC_LINK_PAIR_USER_TEMPLATE,
        variables=["world_name", "a_sheet", "b_sheet", "shared_context"],
        destination="local",
    )

    # ----- prompt template: NPC link agent — coherence pass (BRIEF-0036-c) ---
    # usage = "npc_link_coherence". world_id = NULL. One call per coherence
    # run over the staged batch + full canon character graph; findings are
    # code-validated (target exists, whitelisted field, clamped value)
    # before any patch is renderable as a one-click button.
    upsert_prompt_template(
        session,
        "pt-npc-link-coherence",
        world_id=None,
        name="Agent de liaison PNJ — passe de cohérence",
        usage="npc_link_coherence",
        system_prompt=NPC_LINK_COHERENCE_SYSTEM_PROMPT,
        user_template=NPC_LINK_COHERENCE_USER_TEMPLATE,
        variables=["world_name", "staged_serialized", "canon_serialized", "truncation_marker"],
        destination="local",
    )

    # ----- prompt template: NPC group agent — batch placement (BRIEF-0037-b) -
    # usage = "npc_batch_placement". world_id = NULL. Called at most once per
    # batch (npc_group_author.plan_placements) over every unanchored spec
    # line at once; returned names are resolved in code against the closed
    # candidate list (S1) — a miss degrades to a root-location fallback,
    # never a model-invented place.
    upsert_prompt_template(
        session,
        "pt-npc-batch-placement",
        world_id=None,
        name="Agent de groupe PNJ — plan de placement",
        usage="npc_batch_placement",
        system_prompt=NPC_BATCH_PLACEMENT_SYSTEM_PROMPT,
        user_template=NPC_BATCH_PLACEMENT_USER_TEMPLATE,
        variables=["group_brief", "spec_lines", "candidate_locations"],
        destination="local",
    )

    # ----- prompt template: lore consultation -- question to plan (TICKET-0085, BRIEF-0085-c) --
    upsert_prompt_template(
        session,
        "pt-lore-question-to-plan",
        world_id=None,
        name="Consultation de lore — question vers plan",
        usage="lore_question_to_plan",
        system_prompt=LORE_QUESTION_TO_PLAN_SYSTEM_PROMPT,
        user_template=LORE_QUESTION_TO_PLAN_USER_TEMPLATE,
        variables=["selectors", "question"],
        destination="local",
    )

    # ----- prompt template: lore consultation -- rows to prose (TICKET-0085, BRIEF-0085-d) --
    upsert_prompt_template(
        session,
        "pt-lore-rows-to-prose",
        world_id=None,
        name="Consultation de lore — lignes vers prose",
        usage="lore_rows_to_prose",
        system_prompt=LORE_ROWS_TO_PROSE_SYSTEM_PROMPT,
        user_template=LORE_ROWS_TO_PROSE_USER_TEMPLATE,
        variables=["question", "rows"],
        destination="local",
    )

    # ----- prompt templates: lore writing (TICKET-0098, BRIEF-0098-D) --
    for entry in LORE_WRITE_PROMPT_HEADS:
        upsert_prompt_template(session, **entry)
    for entry in CONDITION_INTERPRET_PROMPT_HEADS:
        upsert_prompt_template(session, **entry)
    for entry in QUEST_DESIGNER_PROMPT_HEADS:  # TICKET-0121 (BRIEF-0121-E)
        upsert_prompt_template(session, **entry)
    for entry in QUEST_TRIAL_PROMPT_HEADS:  # TICKET-0116 (BRIEF-0116-E)
        upsert_prompt_template(session, **entry)
    for entry in DESK_PROMPT_HEADS:  # TICKET-0133 (BRIEF-0133-C)
        upsert_prompt_template(session, **entry)
    for entry in CHARACTER_DESIGNER_PROMPT_HEADS:  # TICKET-0126 (BRIEF-0126-F)
        upsert_prompt_template(session, **entry)

    # ----- prompt template: world tick — off-screen NPC advancement ----------
    # (TICKET-0014/BRIEF-0014-a). usage = "world_tick". world_id = NULL.
    # model=NULL (Q1): the runner (BRIEF-0014-b) passes
    # ollama_client.DEFAULT_MODEL through effective_model, keeping a
    # per-template override available. No PROMPT_REGISTRY entry yet — that
    # entry (and the loader call site it points to) lands with the runner in
    # BRIEF-0014-b, mirroring the 0013 precedent (pt-npc-goals' registry
    # entry arrived with its generator, not with the earlier goal-table brief).
    upsert_prompt_template(
        session,
        "pt-world-tick",
        world_id=None,
        name="World tick — avancement PNJ hors-champ (JSON)",
        usage="world_tick",
        system_prompt=WORLD_TICK_SYSTEM_PROMPT,
        user_template=WORLD_TICK_USER_TEMPLATE,
        variables=["tick_context", "interval_label"],
        destination="local",
    )

    # ----- prompt template: world tick — scope-level event producer ---------
    # (TICKET-0017/BRIEF-0017-a). usage = "world_tick_events". world_id =
    # NULL. A NEW head (not an append to pt-world-tick — different briefing,
    # different contract, different usage value). model=NULL (Q1): the
    # runner passes ollama_client.DEFAULT_MODEL through effective_model.
    upsert_prompt_template(
        session,
        "pt-world-tick-events",
        world_id=None,
        name="World tick — événements de portée lieu/faction (JSON)",
        usage="world_tick_events",
        system_prompt=WORLD_TICK_EVENTS_SYSTEM_PROMPT,
        user_template=WORLD_TICK_EVENTS_USER_TEMPLATE,
        variables=list(WORLD_TICK_EVENTS_VARIABLES),
        destination="local",
    )

    # ----- prompt template: AI agenda-draft assistant (TICKET-0021/
    # BRIEF-0021-b, B1/C1/D1). usage = "agenda_generation" (new usage value).
    # world_id = NULL. Calls go through entity_author.generate_agenda_draft —
    # standalone sibling of generate_npc_goals (agendas aren't `entity` rows,
    # so no _TYPE_FIELDS entry), pure generate-and-return: title + 2-to-5
    # steps. C2 (suggested goal-name links) explicitly deferred.
    AGENDA_DRAFT_SYSTEM_PROMPT = """\
Tu es un assistant d'écriture pour un jeu de rôle. On te donne l'identité \
d'un propriétaire (une faction ou un personnage) et une intention en une \
phrase. Tu produis la coquille d'une intrigue : un titre et de 2 à 5 étapes.

Règles :
- Le titre est court et évocateur (moins de 10 mots), sans ponctuation \
finale.
- Chaque étape est un objectif concret tenant en UNE seule phrase, \
commençant par un verbe à l'infinitif.
- Les étapes forment une progression : chacune rapproche le propriétaire \
de l'aboutissement de l'intention, et la dernière l'accomplit ou l'expose \
à l'échec.
- N'invente aucun nom propre absent des informations fournies.
- Reste cohérent avec le caractère du propriétaire : une faction agit \
selon sa philosophie, un personnage selon son passé.

Tu réponds UNIQUEMENT avec un objet JSON, sans texte autour :
{"title": "…", "steps": ["…", "…"]}\
"""

    AGENDA_DRAFT_USER_TEMPLATE = """\
Propriétaire ({owner_kind}) : {owner_name}
Ce qu'on sait de lui : {owner_context}
Intention du créateur : {brief}\
"""

    upsert_prompt_template(
        session,
        "pt-agenda-draft",
        world_id=None,
        name="Assistant de création d'intrigue — titre + étapes (JSON)",
        usage="agenda_generation",
        system_prompt=AGENDA_DRAFT_SYSTEM_PROMPT,
        user_template=AGENDA_DRAFT_USER_TEMPLATE,
        variables=["owner_kind", "owner_name", "owner_context", "brief"],
        destination="local",
    )

    # ----- prompt template: AI event-draft assistant (TICKET-0022/
    # BRIEF-0022-b, I2/J3). usage = "event_generation" (new usage value).
    # world_id = NULL. Calls go through entity_author.generate_event_draft —
    # standalone sibling of generate_agenda_draft (events aren't `entity`
    # rows either), pure generate-and-return: title, description, type,
    # location, involved entities. `knowledge_status` is deliberately absent
    # from the contract — the model never decides what the world knows.
    EVENT_DRAFT_SYSTEM_PROMPT = """\
Tu es un assistant d'écriture pour un jeu de rôle. On te donne une \
intention en une phrase, éventuellement un lieu, et la liste des noms \
connus du monde. Tu produis la coquille d'un événement du monde.

Règles :
- Le titre est court et factuel (moins de 10 mots), sans ponctuation \
finale.
- La description tient en deux ou trois phrases : ce qui s'est produit, \
pas ce que les personnages en pensent.
- Le type est EXACTEMENT l'une de ces valeurs : political, military, \
criminal, social, mystery, magical, other.
- Le lieu et les entités impliquées sont choisis UNIQUEMENT parmi les \
noms fournis. N'invente aucun nom propre absent de ces listes. Si aucun \
ne convient, laisse la liste vide.
- Tu ne décides pas de ce que le monde sait de cet événement.

Tu réponds UNIQUEMENT avec un objet JSON, sans texte autour :
{"title": "…", "description": "…", "type": "…", "location": "…", \
"involved_entities": ["…", "…"]}\
"""

    EVENT_DRAFT_USER_TEMPLATE = """\
Intention du créateur : {brief}
Lieu pressenti : {location_hint}
Lieu — contexte public : {location_context}
Noms connus du monde : {roster_names}\
"""

    upsert_prompt_template(
        session,
        "pt-event-draft",
        world_id=None,
        name="Assistant de création d'événement — coquille (JSON)",
        usage="event_generation",
        system_prompt=EVENT_DRAFT_SYSTEM_PROMPT,
        user_template=EVENT_DRAFT_USER_TEMPLATE,
        variables=["brief", "location_hint", "location_context", "roster_names"],
        destination="local",
    )

    # ----- prompt template: conversation summary compressor (TICKET-0050, ---
    # BRIEF-0050-c) — usage = "conversation_summary". world_id = NULL (per-
    # world override remains possible via the same PATCH route). Called by
    # context_window.summarize_older_lines (BRIEF-0050-d, BRIEF-0052-a) to compress
    # the dropped older turns of an over-budget NPC conversation into an
    # ephemeral prompt note (C1 — never persisted as canon). model=NULL:
    # effective_model resolves to the authoring model by default.
    CONVERSATION_SUMMARY_SYSTEM_PROMPT = """\
Tu es un outil de compression de conversation, pas un personnage.
On te donne la partie ANCIENNE d'un dialogue entre un joueur et un ou plusieurs PNJ.
Produis un resume factuel et compact de ce qui s'est passe, en francais, a la troisieme
personne.

Regles strictes :
- Ne conserve que ce qui a un effet durable sur la scene : faits etablis, decisions prises,
  informations revelees, changements d'attitude, objets ou promesses echanges.
- Enumere les points sans les redire mot pour mot : c'est un aide-memoire, pas une transcription.
- N'invente rien. Ne complete pas. Ne devine pas la suite.
- Ne joue aucun personnage, n'ecris aucune replique, ne t'adresse a personne.
- Omet les salutations, les hesitations et les repetitions.
- Maximum une douzaine de lignes, en puces courtes.

Ne renvoie que le resume, sans preambule ni conclusion.\
"""

    CONVERSATION_SUMMARY_USER_TEMPLATE = "{transcript}"

    upsert_prompt_template(
        session,
        "pt-conversation-summary",
        world_id=None,
        name="Compresseur de conversation — resume de la partie ancienne",
        usage="conversation_summary",
        system_prompt=CONVERSATION_SUMMARY_SYSTEM_PROMPT,
        user_template=CONVERSATION_SUMMARY_USER_TEMPLATE,
        variables=["transcript"],
        destination="local",
    )

    # ----- prompt templates: day chain (TICKET-0075; hoisted to module level, TICKET-0076) -----
    for entry in DAY_PROMPT_HEADS:
        upsert_prompt_template(session, **entry)

    # ----- factions (entity + faction) --------------------------------------
    # L'Innommée — existence denied in public discourse.
    get_or_create(
        session,
        m.Entity,
        "fac-unnamed",
        world_id=WORLD_ID,
        type="faction",
        name="(sans nom)",
        internal_name="The Unnamed",
        description="Réseau d'influence occulte ; n'existe pas dans le discours public.",
        is_public=False,
    )
    get_or_create(
        session,
        m.Faction,
        "fac-unnamed",
        faction_type="criminal",
        magic_knowledge_level="partial",
        philosophy="Contrôler ce que le Conseil refuse de voir ; opportunisme.",
        internal_tensions=(
            "Certains hauts membres commencent à voir des choses qui les inquiètent."
        ),
    )

    # La Garde de Verkhaal — public.
    get_or_create(
        session,
        m.Entity,
        "fac-guard",
        world_id=WORLD_ID,
        type="faction",
        name="La Garde de Verkhaal",
        description="Force de sécurité de la ville-forteresse.",
        is_public=True,
    )
    get_or_create(
        session,
        m.Faction,
        "fac-guard",
        faction_type="military",
        magic_knowledge_level="suspicious",
        philosophy=(
            "Sécurité de la ville ; officiellement la magie est une menace à "
            "neutraliser, officieusement incompréhension et crainte."
        ),
        internal_tensions=(
            "Certains officiers conservent illégalement des rapports d'incidents "
            "que la hiérarchie supprime."
        ),
    )

    # Les Marcheurs — public (secret de polichinelle).
    get_or_create(
        session,
        m.Entity,
        "fac-walkers",
        world_id=WORLD_ID,
        type="faction",
        name="Les Marcheurs",
        description="Groupe discret transgénérationnel ; savoir oral sur la magie.",
        is_public=True,
    )
    get_or_create(
        session,
        m.Faction,
        "fac-walkers",
        faction_type="esoteric",
        magic_knowledge_level="knows",
        philosophy=(
            "Groupe discret transgénérationnel ; savoir oral sur la magie "
            "endormie qui se réveille."
        ),
        internal_tensions=(
            "Divisés entre protéger la population, utiliser le réveil, ou tout "
            "enfouir à nouveau."
        ),
    )

    # ----- location: Le Dernier Verre (entity + location) -------------------
    get_or_create(
        session,
        m.Entity,
        "loc-dernier-verre",
        world_id=WORLD_ID,
        type="location",
        name="Le Dernier Verre",
        description=(
            "Taverne de passage près du corridor, fréquentée par les voyageurs "
            "des deux nations. Un visage de plus au comptoir n'attire jamais "
            "l'attention."
        ),
        is_public=True,
    )
    get_or_create(
        session,
        m.Location,
        "loc-dernier-verre",
        parent_location_id=None,
        location_type="building",
        magic_status="sensitive",
        access_level="public",
    )
    ensure_location_customs(session, "loc-dernier-verre", {
        "values": ("Lieu neutre où l'on ne pose pas de questions.", False),
        "hidden": ("En sous-main, point d'appui de L'Innommée.", True),
        "magic_phenomena": (
            "Micro-phénomènes magiques discrets et non menaçants (une "
            "chaleur, une coïncidence de trop, un calme anormal).",
            False,
        ),
        "nexus_link": ("Lien au nœud non confirmé.", False),
    })

    # ----- NPCs (entity + character) ----------------------------------------
    # Maelis — L'Innommée, patronne du Dernier Verre.
    get_or_create(
        session,
        m.Entity,
        "npc-maelis",
        world_id=WORLD_ID,
        type="character",
        name="Maelis",
        is_public=True,
    )
    get_or_create(
        session,
        m.Character,
        "npc-maelis",
        world_id=WORLD_ID,
        character_type="npc",
        current_location_id="loc-dernier-verre",
        appearance=(
            "La patronne du Dernier Verre, la quarantaine, allure posée et "
            "regard qui jauge vite."
        ),
        backstory=(
            "Tient le lieu, rend des « services », fait circuler l'information. "
            "Sait pertinemment pour qui elle travaille."
        ),
        secrets=(
            "Point d'appui de L'Innommée — ne l'avouera jamais ; son discours "
            "public nie tout lien."
        ),
    )
    ensure_primary_membership(session, WORLD_ID, "npc-maelis", "fac-unnamed")
    # Starter catalogue (BRIEF-20, relationalized TICKET-0025, BRIEF-0025-a).
    ensure_npc_prices(session, "npc-maelis", {"biere": 5, "chambre": 40, "repas": 12})

    # Reike — La Garde, officier en civil.
    get_or_create(
        session,
        m.Entity,
        "npc-reike",
        world_id=WORLD_ID,
        type="character",
        name="Reike",
        is_public=True,
    )
    get_or_create(
        session,
        m.Character,
        "npc-reike",
        world_id=WORLD_ID,
        character_type="npc",
        current_location_id="loc-dernier-verre",
        appearance="Officier en civil, boit seul après son service.",
        backstory="A vu trop de scènes d'incident classées « techniques ».",
        secrets="Garde un carnet de rapports d'incidents qu'il ne devrait pas conserver.",
    )
    ensure_primary_membership(session, WORLD_ID, "npc-reike", "fac-guard")

    # Senna — Les Marcheurs, de passage au Dernier Verre.
    get_or_create(
        session,
        m.Entity,
        "npc-senna",
        world_id=WORLD_ID,
        type="character",
        name="Senna",
        is_public=True,
    )
    get_or_create(
        session,
        m.Character,
        "npc-senna",
        world_id=WORLD_ID,
        character_type="npc",
        current_location_id="loc-dernier-verre",
        appearance="Figure âgée, voyageuse, « passe par là » régulièrement.",
        backstory="Détient un savoir oral transmis ; observe le réveil avec inquiétude.",
        secrets="En sait plus qu'elle n'en dit sur le nœud et le réveil.",
    )
    ensure_primary_membership(session, WORLD_ID, "npc-senna", "fac-walkers")

    # Bryn — jeune coursier, attend un message au comptoir.
    # Minimal NPC: present and namable, no faction/knowledge/relations of its
    # own — added to bring the tavern to 5 NPCs for testing gathering
    # generation (schema v1.8, see gathering.py).
    get_or_create(
        session,
        m.Entity,
        "npc-bryn",
        world_id=WORLD_ID,
        type="character",
        name="Bryn",
        is_public=True,
    )
    get_or_create(
        session,
        m.Character,
        "npc-bryn",
        world_id=WORLD_ID,
        character_type="npc",
        current_location_id="loc-dernier-verre",
        appearance="Jeune coursier nerveux, surveille la porte en attendant quelqu'un.",
        backstory="Livre des messages qu'il ne lit jamais ; ne pose pas de questions.",
    )

    # Korin — vieil habitué, raconte ses histoires à qui veut bien l'entendre.
    # Minimal NPC, same rationale as Bryn above.
    get_or_create(
        session,
        m.Entity,
        "npc-korin",
        world_id=WORLD_ID,
        type="character",
        name="Korin",
        is_public=True,
    )
    get_or_create(
        session,
        m.Character,
        "npc-korin",
        world_id=WORLD_ID,
        character_type="npc",
        current_location_id="loc-dernier-verre",
        appearance="Vieil habitué à la voix éraillée, raconte volontiers ses histoires de jeunesse.",
        backstory="Passe ses soirées au comptoir ; connaît la taverne mieux que sa propre maison.",
    )

    # ----- player character (entity + character) ----------------------------
    get_or_create(
        session,
        m.Entity,
        "char-player",
        world_id=WORLD_ID,
        type="character",
        name="Joran Vey",
        is_public=True,
    )
    get_or_create(
        session,
        m.Character,
        "char-player",
        world_id=WORLD_ID,
        character_type="player",
        user_id="user-creator",
        current_location_id="loc-dernier-verre",
        appearance=(
            "Habillé sans signe distinctif, se fond dans la salle ; un visage "
            "qu'on oublie vite."
        ),
        backstory=(
            "Habitant discret de Verkhaal depuis assez longtemps pour avoir ses "
            "habitudes, pas assez pour avoir des attaches. Habitué silencieux du "
            "Dernier Verre."
        ),
        secrets="A vécu un micro-incident magique qu'il n'a dit à personne.",
    )

    # ----- player items (entity + item) --------------------------------------
    get_or_create(
        session,
        m.Entity,
        "item-dague",
        world_id=WORLD_ID,
        type="item",
        name="Dague",
        is_public=True,
    )
    get_or_create(
        session,
        m.Item,
        "item-dague",
        condition="intact",
    )
    # TICKET-0109 (A1): an item is a kind; the player holds one dagger.
    get_or_create(
        session,
        m.ItemHolding,
        "hold-dague-player",
        world_id=WORLD_ID,
        item_id="item-dague",
        holder_entity_id="char-player",
        quantity=1,
        change_history=[],
    )

    # ----- skill sheet test player character (entity + character + skill) ----
    # BRIEF-10: dedicated test character for the skill sheet, separate from
    # char-player. Four skill rows at rank 1 (Initié) — the creator edits ranks via
    # the cockpit "Fiche" view afterwards.
    get_or_create(
        session,
        m.Entity,
        SKILL_SHEET_PC_ID,
        world_id=WORLD_ID,
        type="character",
        name=SKILL_SHEET_PC_NAME,
        is_public=True,
    )
    get_or_create(
        session,
        m.Character,
        SKILL_SHEET_PC_ID,
        world_id=WORLD_ID,
        character_type="player",
        user_id=None,
        current_location_id="loc-dernier-verre",
    )
    for domain in SKILL_DOMAINS:
        get_or_create(
            session,
            m.Skill,
            f"skill-{SKILL_SHEET_PC_ID}-{domain}",
            character_id=SKILL_SHEET_PC_ID,
            domain=domain,
            rank=1,
        )

    # ----- world-scoped custom skill catalogue (BRIEF-55, schema v1.63) -----
    # Test fixture exercising both readers: the arbiter (mechanical) and the
    # MJ narration assembler (ambiance). Names are illustrative.
    get_or_create(
        session,
        m.SkillDefinition,
        SKILL_DEF_DIPLOMATIE_ID,
        world_id=WORLD_ID,
        name="Diplomatie",
        base_domain="composure",
    )
    get_or_create(
        session,
        m.SkillDefinition,
        SKILL_DEF_PISTAGE_ID,
        world_id=WORLD_ID,
        name="Pistage",
        base_domain="perception",
    )
    # B1: the pilot PC seeds every custom skill of its world too, flat at
    # rank 1, mirroring create_player_character's seed loop.
    for def_id, def_domain in (
        (SKILL_DEF_DIPLOMATIE_ID, "composure"),
        (SKILL_DEF_PISTAGE_ID, "perception"),
    ):
        get_or_create(
            session,
            m.Skill,
            f"skill-{SKILL_SHEET_PC_ID}-custom-{def_id}",
            character_id=SKILL_SHEET_PC_ID,
            domain=def_domain,
            rank=1,
            skill_definition_id=def_id,
        )

    # ----- knowledge ---------------------------------------------------------
    # Maelis: ordinary tavern-keeper material she shares freely from neutral,
    # warmth-gated local phenomena, and a secret kept in the DB but never
    # injected (is_secret = TRUE, excluded by the assembler).

    # Shareable from neutral (threshold 50): everyday tavern-keeper talk.
    upsert_knowledge(
        session,
        "kn-maelis-tavern-daily",
        entity_id="npc-maelis",
        fact_content="tavern_daily",
        level="knows",
        content=(
            "Tient Le Dernier Verre au quotidien : ce qu'elle sert à boire et à "
            "manger, le rythme des soirées, une clientèle de passage où l'on ne "
            "pose pas de questions."
        ),
        source="son métier",
        is_secret=False,
        share_threshold=50,
    )
    upsert_knowledge(
        session,
        "kn-maelis-tavern-clientele",
        entity_id="npc-maelis",
        fact_content="tavern_clientele",
        level="knows",
        content=(
            "Connaît les habitués et les voyageurs des deux nations qui passent "
            "par le comptoir ; habituée aux inconnus et à la discrétion."
        ),
        source="son métier",
        is_secret=False,
        share_threshold=50,
    )
    upsert_knowledge(
        session,
        "kn-maelis-verkhaal-city",
        entity_id="npc-maelis",
        fact_content="verkhaal_city",
        level="knows",
        content=(
            "Savoir public d'habitante : Verkhaal est la ville-forteresse qui "
            "contrôle l'unique passage entre deux nations ; le commerce et les "
            "voyageurs y transitent ; sa neutralité fait sa valeur."
        ),
        source="savoir commun de Verkhaal",
        is_secret=False,
        share_threshold=50,
    )

    # Not shared with a stranger — only as the relationship warms (threshold 65).
    upsert_knowledge(
        session,
        "kn-maelis-incidents",
        entity_id="npc-maelis",
        fact_content="local_magic_incidents",
        level="partial",
        content=(
            "Connaît les micro-phénomènes discrets du Dernier Verre (chaleur, "
            "coïncidences, calme anormal)."
        ),
        source="observation du lieu",
        is_secret=False,
        share_threshold=65,
    )

    # Core secret: kept in the DB for audit/future use, NEVER injected. It is
    # is_secret = TRUE, so the assembler excludes it. Do not delete.
    upsert_knowledge(
        session,
        "kn-maelis-unnamed",
        entity_id="npc-maelis",
        fact_content="the_unnamed",
        level="partial",
        content="Sait servir le réseau, le nie en public.",
        source="appartenance",
        is_secret=True,
    )

    # Reike: conceals everything (per his sheet) — two secret rows. He reveals
    # through behaviour, not stated facts, so no shareable row. The old single
    # "magic_incidents" row is superseded and removed.
    delete_if_exists(session, m.Knowledge, "kn-reike-incidents")
    upsert_knowledge(
        session,
        "kn-reike-existence",
        entity_id="npc-reike",
        fact_content="magic_existence",
        level="suspicious",
        content=(
            "Ne croit plus à la version « technique » des incidents, mais ne "
            "le dira pas ouvertement."
        ),
        source="scènes de terrain",
        is_secret=True,
    )
    upsert_knowledge(
        session,
        "kn-reike-awakening",
        entity_id="npc-reike",
        fact_content="magic_awakening",
        level="rumor",
        content="Sent la fréquence des incidents augmenter.",
        source="scènes de terrain",
        is_secret=True,
    )

    # Senna: one shareable surface (the Walkers' baseline) plus two concealed
    # rows. The shareable row is what lets her actually speak in conversation.
    upsert_knowledge(
        session,
        "kn-senna-existence",
        entity_id="npc-senna",
        fact_id=_fact_of(session, "kn-reike-existence"),
        fact_content="magic_existence",
        level="knows",
        content="Savoir de base des Marcheurs : la magie est réelle, elle a dormi.",
        source="savoir oral des Marcheurs",
        is_secret=False,
    )
    upsert_knowledge(
        session,
        "kn-senna-awakening",
        entity_id="npc-senna",
        fact_id=_fact_of(session, "kn-reike-awakening"),
        fact_content="magic_awakening",
        level="knows",
        content=(
            "Sait que la magie endormie se réveille ; inquiète, n'en parle "
            "qu'avec prudence."
        ),
        source="savoir oral des Marcheurs",
        is_secret=True,
    )
    upsert_knowledge(
        session,
        "kn-senna-nexus",
        entity_id="npc-senna",
        fact_content="verkhaal_nexus",
        level="partial",
        content="Soupçonne un lien entre la taverne et le nœud.",
        source="savoir oral des Marcheurs",
        is_secret=True,
    )

    # Player: knows the tavern, knows Maelis by sight, lived an unexplained incident.
    upsert_knowledge(
        session,
        "kn-player-tavern",
        entity_id="char-player",
        fact_content="le_dernier_verre",
        level="knows",
        content="Connaît l'existence et l'emplacement du Dernier Verre.",
        source="habitué du lieu",
        is_secret=False,
    )
    upsert_knowledge(
        session,
        "kn-player-maelis",
        entity_id="char-player",
        fact_content="maelis",
        level="partial",
        content="Connaît Maelis de vue comme la patronne du Dernier Verre.",
        source="fréquentation du lieu",
        is_secret=False,
    )
    upsert_knowledge(
        session,
        "kn-player-incident",
        entity_id="char-player",
        fact_content="personal_magic_incident",
        level="partial",
        content="A vécu un incident magique inexpliqué qu'il n'a dit à personne.",
        source="vécu personnel",
        is_secret=True,
    )

    # ----- magic (entity — an actor in the relation graph) ------------------
    get_or_create(
        session,
        m.Entity,
        "magic-verkhaal",
        world_id=WORLD_ID,
        type="magic",
        name="La Magie",
        is_public=True,
    )

    # ----- relations ---------------------------------------------------------
    # Tavern secretly run by L'Innommée (hidden control). This row already
    # encodes the network<->place edge (founding-graph Row 9), better formed as
    # fac-unnamed -> loc-dernier-verre (a_to_b), so Row 9 itself is not inserted.
    # We keep this row and only align its intensity to the 1-100 scale (it was a
    # Step-2 placeholder of 50; the founding graph rates this edge 85).
    get_or_create(
        session,
        m.Relation,
        "rel-unnamed-tavern",
        world_id=WORLD_ID,
        entity_a_id="fac-unnamed",
        entity_b_id="loc-dernier-verre",
        type="instrumentalizes",
        direction="a_to_b",
        intensity=85,
        visible_to_b=False,
        notes="Le Dernier Verre sert de point d'appui à L'Innommée ; lien dissimulé.",
    )
    align_relation_intensity(session, "rel-unnamed-tavern", 85)

    # Player -> Maelis: knows her by sight; she doesn't notice him yet.
    get_or_create(
        session,
        m.Relation,
        "rel-player-maelis",
        world_id=WORLD_ID,
        entity_a_id="char-player",
        entity_b_id="npc-maelis",
        type="passive_attention",
        direction="a_to_b",
        intensity=52,
        visible_to_b=False,
        notes="Le joueur connaît Maelis de vue ; elle ne le remarque pas encore.",
    )

    # Player <-> Reike / Senna: neutral, they don't notice him yet.
    get_or_create(
        session,
        m.Relation,
        "rel-player-reike",
        world_id=WORLD_ID,
        entity_a_id="char-player",
        entity_b_id="npc-reike",
        type="indifference",
        direction="a_to_b",
        intensity=50,
        visible_to_b=False,
        notes="Neutre ; Reike ne remarque pas encore le joueur.",
    )
    # Reike -> Player: low-grade suspicion — the reflex of a cop who can't switch off.
    # Intensity 28 (< 30) signals hostility/mistrust in the MJ initiative vote,
    # making Reike a live candidate for spontaneous intervention.
    get_or_create(
        session,
        m.Relation,
        "rel-reike-player",
        world_id=WORLD_ID,
        entity_a_id="npc-reike",
        entity_b_id="char-player",
        type="méfiance",
        direction="a_to_b",
        intensity=28,
        visible_to_b=False,
        notes=(
            "Reike surveille le joueur par réflexe professionnel — un inconnu "
            "silencieux dans un lieu où il vient décompresser. Pas d'hostilité "
            "déclarée, mais l'œil ne le lâche pas."
        ),
    )
    get_or_create(
        session,
        m.Relation,
        "rel-player-senna",
        world_id=WORLD_ID,
        entity_a_id="char-player",
        entity_b_id="npc-senna",
        type="indifference",
        direction="a_to_b",
        intensity=50,
        visible_to_b=False,
        notes="Neutre ; Senna ne remarque pas encore le joueur.",
    )

    # ----- founding NPC / location / faction / magic relation graph ----------
    # Creator-set founding world state, inserted directly (not via
    # proposed_mutation). All intensities on the 1-100 scale, all above 50
    # (attention/interest, none hostile). Row 9 of the brief is intentionally
    # omitted — it duplicates rel-unnamed-tavern above.

    # 1. Senna observes Maelis, suspects what she hides; Maelis doesn't perceive it.
    get_or_create(
        session,
        m.Relation,
        "rel-senna-maelis",
        world_id=WORLD_ID,
        entity_a_id="npc-senna",
        entity_b_id="npc-maelis",
        type="passive_attention",
        direction="a_to_b",
        intensity=68,
        visible_to_b=False,
        notes="Senna observe Maelis, soupçonne ce qu'elle cache sur le lieu. Maelis ne le perçoit pas.",
    )

    # 2. Maelis keeps a discreet eye on Reike (Guard); he thinks he's unnoticed.
    get_or_create(
        session,
        m.Relation,
        "rel-maelis-reike",
        world_id=WORLD_ID,
        entity_a_id="npc-maelis",
        entity_b_id="npc-reike",
        type="passive_attention",
        direction="a_to_b",
        intensity=60,
        visible_to_b=False,
        notes="Maelis sait Reike de la Garde, le surveille discrètement (l'info a de la valeur). Reike se croit inaperçu.",
    )

    # 3. Reike notices the old woman "knows something" — vague cop's curiosity.
    get_or_create(
        session,
        m.Relation,
        "rel-reike-senna",
        world_id=WORLD_ID,
        entity_a_id="npc-reike",
        entity_b_id="npc-senna",
        type="fascination",
        direction="a_to_b",
        intensity=58,
        visible_to_b=False,
        notes="Reike remarque que la vieille femme « sait quelque chose ». Curiosité de flic, encore vague.",
    )

    # 4. Senna spotted a man who doubts the official line — ally or risk; she waits.
    get_or_create(
        session,
        m.Relation,
        "rel-senna-reike",
        world_id=WORLD_ID,
        entity_a_id="npc-senna",
        entity_b_id="npc-reike",
        type="passive_attention",
        direction="a_to_b",
        intensity=63,
        visible_to_b=False,
        notes="Senna a repéré un homme qui doute de la version officielle — allié potentiel ou risque. Elle attend.",
    )

    # 5. The tavern is Maelis's asset: neutrality = cover, a listening post.
    get_or_create(
        session,
        m.Relation,
        "rel-maelis-verre",
        world_id=WORLD_ID,
        entity_a_id="npc-maelis",
        entity_b_id="loc-dernier-verre",
        type="interest",
        direction="a_to_b",
        intensity=88,
        visible_to_b=False,
        notes="Le lieu est son atout. Neutralité = couverture. Elle le protège et s'en sert comme poste d'écoute.",
    )

    # 6. Senna returns because the place is sensitive; the location draws her.
    get_or_create(
        session,
        m.Relation,
        "rel-senna-verre",
        world_id=WORLD_ID,
        entity_a_id="npc-senna",
        entity_b_id="loc-dernier-verre",
        type="fascination",
        direction="a_to_b",
        intensity=75,
        visible_to_b=False,
        notes="Senna revient parce que le lieu est sensible. C'est le lieu qui l'attire, pas la clientèle.",
    )

    # 7. Reike comes to unwind, not suspecting what's at play.
    get_or_create(
        session,
        m.Relation,
        "rel-reike-verre",
        world_id=WORLD_ID,
        entity_a_id="npc-reike",
        entity_b_id="loc-dernier-verre",
        type="interest",
        direction="a_to_b",
        intensity=63,
        visible_to_b=False,
        notes="Un refuge où personne ne parle boutique. Il vient décompresser, sans soupçonner ce qui s'y joue.",
    )

    # 8. Maelis knowingly serves The Unnamed and will always deny it.
    get_or_create(
        session,
        m.Relation,
        "rel-maelis-unnamed",
        world_id=WORLD_ID,
        entity_a_id="npc-maelis",
        entity_b_id="fac-unnamed",
        type="shared_secret",
        direction="a_to_b",
        intensity=95,
        visible_to_b=True,
        notes="Elle sert sciemment L'Innommée et le niera toujours. Lien fort, jamais admis publiquement.",
    )

    # 10. Magic "lingers" gently on the place (magic as actor: a_to_b).
    get_or_create(
        session,
        m.Relation,
        "rel-magic-verre",
        world_id=WORLD_ID,
        entity_a_id="magic-verkhaal",
        entity_b_id="loc-dernier-verre",
        type="passive_attention",
        direction="a_to_b",
        intensity=60,
        visible_to_b=True,
        notes="La magie « s'attarde » doucement sur le lieu. Phénomènes légers non négatifs. Cause inconnue, lien au nœud non confirmé.",
    )

    # 11. Senna perceives magic's presence without mastering it (magic as actor).
    get_or_create(
        session,
        m.Relation,
        "rel-magic-senna",
        world_id=WORLD_ID,
        entity_a_id="magic-verkhaal",
        entity_b_id="npc-senna",
        type="passive_attention",
        direction="a_to_b",
        intensity=58,
        visible_to_b=True,
        notes="Senna perçoit la présence de la magie sans la maîtriser. Cohérent avec le savoir des Marcheurs.",
    )

    # ----- Signpost cluster: "papiers_bureau" at the tavern (schema v1.30, ---
    # BRIEF-17). One ambient panel + two hidden contents sharing the same
    # signpost_group. The panel narrates on entry until the player knows
    # BOTH hidden subjects (E1: silent only when the whole cluster is known).
    get_or_create(
        session,
        m.DiscoverableDetail,
        "disc-papiers-bureau-panel",
        world_id=WORLD_ID,
        location_id="loc-dernier-verre",
        subject="papiers_bureau_panel",  # organisational only — never knowledge
        content="Des papiers en désordre traînent sur une table à l'écart.",
        access_level="ambient",
        signpost_group="papiers_bureau",
    )
    get_or_create(
        session,
        m.DiscoverableDetail,
        "disc-lettre-innommee",
        world_id=WORLD_ID,
        location_id="loc-dernier-verre",
        subject="lettre_innommee",
        content="Une lettre sans signature évoque un « arrangement habituel » et mentionne L'Innommée à mots couverts.",
        access_level="hidden",
        signpost_group="papiers_bureau",
    )
    get_or_create(
        session,
        m.DiscoverableDetail,
        "disc-recu-compromettant",
        world_id=WORLD_ID,
        location_id="loc-dernier-verre",
        subject="recu_compromettant",
        content="Un reçu daté de la semaine passée, pour une somme bien supérieure au prix d'une simple tournée.",
        access_level="hidden",
        signpost_group="papiers_bureau",
    )


def main() -> None:
    with Session(engine) as session:
        seed(session)
        session.commit()

    print("=== Verkhaal pilot seed ===")
    print(f"Database: {engine.url}")
    print(
        f"Created {len(_created)}, updated {len(_updated)}, "
        f"deleted {len(_deleted)}; {len(_existing)} unchanged."
    )
    for label, sign, rows in (
        ("New rows", "+", _created),
        ("Updated rows", "~", _updated),
        ("Deleted rows", "-", _deleted),
    ):
        if rows:
            print(f"\n{label}:")
            for table, id in rows:
                print(f"  {sign} {table}: {id}")

    if _audit:
        print("\nRelation intensity audit:")
        for line in _audit:
            print(f"  {line}")

    # Verification: knowledge granularity on the affected NPCs.
    with Session(engine) as session:
        print("\nKnowledge after seed (affected NPCs):")
        for npc in ("npc-maelis", "npc-reike", "npc-senna"):
            rows = session.exec(
                select(m.Knowledge)
                .where(m.Knowledge.entity_id == npc)
                .order_by(m.Knowledge.id)
            ).all()
            shareable = sum(1 for k in rows if not k.is_secret)
            print(f"  {npc}  ({shareable} shareable / {len(rows)} total):")
            for k in rows:
                flag = "SECRET   " if k.is_secret else "shareable"
                print(
                    f"    - [{flag}] {k.id} "
                    f"(level={k.level}, threshold={k.share_threshold})"
                )

        # Verification: the full relation graph.
        rels = session.exec(select(m.Relation).order_by(m.Relation.id)).all()
        print(f"\nRelation graph ({len(rels)} edges):")
        for r in rels:
            vis = "vis" if r.visible_to_b else "hid"
            print(
                f"    {r.entity_a_id} -> {r.entity_b_id}  "
                f"[{r.type}, {r.direction}, {r.intensity}, {vis}]"
            )


if __name__ == "__main__":
    main()

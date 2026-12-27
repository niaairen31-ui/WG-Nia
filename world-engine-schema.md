# WORLD ENGINE — Database Schema

Current schema version: v2.35
Append-only history: world-engine-schema-changelog.md (repo root)

-----

## SCHEMA PRINCIPLES

- **Everything is an entity.** Characters, factions, locations, concepts, magic itself — all take part in the same system of relations and knowledge.
- **Magic is an actor.** It has outgoing relations toward other entities. It chooses; it does not merely undergo.
- **History is sacred.** Nothing is overwritten. Successive states are preserved.
- **Creator control is structural.** Approval checkpoints live in the schema, not only in application logic.
- **One mutation pipeline.** Pass-plays and live conversations both produce proposed mutations; nothing touches world state until the creator approves.

-----

## TABLES

-----

### `world`

The root of everything. Each world is an independent instance of the engine.

```sql
CREATE TABLE world (
  id                    TEXT PRIMARY KEY,
  name                  TEXT NOT NULL,
  description           TEXT,
  tone                  TEXT,                -- creator-set « Ton et style » (v2.30, TICKET-0124, B2); read by the world premise
  open_to_players       BOOLEAN NOT NULL DEFAULT FALSE,  -- creator-set « Ouvert aux joueurs » (v2.31, TICKET-0125, C1); player shell lists it
  is_active             BOOLEAN NOT NULL DEFAULT FALSE,
                                       -- the single globally-active world (v1.54)
  current_phase         TEXT NOT NULL DEFAULT 'matin'
                          CHECK (current_phase IN ('matin','apres-midi','soir','nuit')),
                                       -- creator-set day-cycle phase (v1.92, TICKET-0074,
                                       -- T-A1). Per-world; advancing it writes only this
                                       -- column -- no tick, no cascade.
  active_pc_id          TEXT REFERENCES character(id) ON DELETE SET NULL,
                                       -- creator-set « PJ actif » (v2.34, TICKET-0128, A1)
  created_at            DATETIME DEFAULT CURRENT_TIMESTAMP,
  updated_at            DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- At most one ACTIVE world across the whole database.
CREATE UNIQUE INDEX idx_world_one_active ON world(is_active) WHERE is_active = TRUE;
```

-----

### `world_law`

Position-ordered fundamental laws (schema v1.78, TICKET-0025, BRIEF-0025-b
— replaces `world.fundamental_laws` JSON). One row per law, in
creation-form order. Curated config, same family as `faction_role`: no
`change_history`. Written ONLY via `writes.write_world_laws`. Edited from
the « Monde » page through `PUT /api/worlds/{world_id}` (v2.30,
TICKET-0124, W1) -- still a full replace with no `change_history` (W2
deferred).

```sql
CREATE TABLE world_law (
  id       TEXT PRIMARY KEY,
  world_id TEXT NOT NULL REFERENCES world(id),
  position INTEGER NOT NULL DEFAULT 0,
  text     TEXT NOT NULL
);
CREATE UNIQUE INDEX idx_world_law_position ON world_law(world_id, position);
```

-----

### `entity`

Central table. Anything that can have relations or knowledge is an entity.

```sql
CREATE TABLE entity (
  id            TEXT PRIMARY KEY,
  world_id      TEXT NOT NULL REFERENCES world(id),
  type          TEXT NOT NULL,
                -- character | faction | location | concept | magic | artifact | item | other
  name          TEXT NOT NULL,
  internal_name TEXT,                  -- creator-only name (ex: "The Unnamed")
  is_public     BOOLEAN DEFAULT TRUE,  -- FALSE = existence denied or secret
  status        TEXT DEFAULT 'active', -- active | inactive | destroyed | missing
  created_at    DATETIME DEFAULT CURRENT_TIMESTAMP,
  updated_at    DATETIME DEFAULT CURRENT_TIMESTAMP
);
```
-- Descriptive prose is not a column (schema v2.06, TICKET-0091): an
-- entity's description is a `description` fact (`fact.facet`), the entity
-- its one participant — see `fact` and `src/world_engine/facets.py`.

-----

### `character`

Extension of entity for characters (players and NPCs).

```sql
CREATE TABLE character (
  id              TEXT PRIMARY KEY REFERENCES entity(id),
  world_id        TEXT NOT NULL REFERENCES world(id),
                                                  -- denormalized from
                                                  -- entity.world_id (same
                                                  -- pattern as
                                                  -- relation.world_id) —
                                                  -- needed because the
                                                  -- one-PC-per-user-per-world
                                                  -- index lives on this
                                                  -- table (schema v1.57,
                                                  -- BRIEF-46)
  character_type  TEXT NOT NULL,                -- player | npc
  user_id         TEXT,                         -- NULL for NPCs
  current_location_id TEXT REFERENCES entity(id),
  vital_status    TEXT DEFAULT 'alive'          -- alive | dead | missing | unknown
);
-- physical_tier (v1.77) was dropped at v2.16 (TICKET-0107): an NPC's
-- non-zero tier became its `physical` skill row.
```
-- Descriptive prose is not a column (schema v2.06, TICKET-0091):
-- appearance -> `physique` fact, backstory -> `histoire`, aversion ->
-- `aversion`. The creator's meta-narrative (formerly `character.secrets`)
-- is a `histoire` fact with no default plus one `knowledge` row for the
-- character itself, `subject='creator_meta'`, `level='unaware'`,
-- `is_secret=TRUE` — the character never knows it, and facet reads exclude
-- it by query construction. What a character knows-but-conceals is modeled
-- as `knowledge` rows with `is_secret = TRUE`, structurally excluded by the
-- assembler.

-----

### `npc_price`

Seller tariff lines (schema v1.77, TICKET-0025, BRIEF-0025-a — replaces
`entity.metadata['price_list']`, BRIEF-20). Curated config, same family as
`faction_role`: no `change_history` column, full-replace writes, hard
delete of a line is the sanctioned edit. Read by the seller-tariff block of
`assemble_npc_context`; written ONLY via `writes.write_npc_prices` (creator
Tarifs editor).

```sql
CREATE TABLE npc_price (
  id         TEXT PRIMARY KEY,
  world_id   TEXT NOT NULL REFERENCES world(id),
  entity_id  TEXT NOT NULL REFERENCES entity(id),
  tag        TEXT NOT NULL,
  amount     INTEGER NOT NULL
);
CREATE UNIQUE INDEX idx_npc_price_tag
  ON npc_price(entity_id, tag COLLATE NOCASE);
```

-----

### `location`

Extension of entity for locations. Supports hierarchy (city > district > building).

```sql
CREATE TABLE location (
  id                TEXT PRIMARY KEY REFERENCES entity(id),
  parent_location_id TEXT REFERENCES entity(id), -- NULL = root location
  location_type     TEXT,
                    -- city | district | building | natural | underground | other
  magic_status      TEXT DEFAULT 'inert',
                    -- inert | sensitive | active | nexus
  coord_x           REAL,      -- map position (schema v1.78, TICKET-0025)
  coord_y           REAL,      -- was coordinates JSON {x,y}; NULL = unplaced
  access_level      TEXT,     -- public | restricted | secret
  bounds_width      REAL,      -- playable-area bounds (schema v1.80, TICKET-0029)
  bounds_height     REAL       -- NULL = no spatial mode. Same local space as
                    -- obstacle_vertex, NOT coord_x/coord_y above.
);
```

-----

### `location_type_catalog`

Classified interior/exterior type registry (schema v1.84, TICKET-0039,
BRIEF-0039-a). One row per `location_type` string, per world.
`classification` is the ONLY interior/exterior signal in the engine: door
kind is derived from the two endpoints' classification, and street-access
checks read it. NULL classification = not yet decided — inert for door
derivation until the creator classifies it via the type picker. Curated
config, but NOT full-replace: this is a per-row upsert catalog, written
ONLY via `writes.upsert_location_type`, which never overwrites a decided
classification with NULL.

`default_width`/`default_height` (schema v1.85, TICKET-0040, BRIEF-0040-a)
are the size template for a location born with this type: the ONLY source
of birth bounds, applied ONCE at creation and never retroactive to an
existing location. Both NULL or both set, enforced by
`writes.upsert_location_type`; a type with no template leaves bounds NULL
(no spatial mode). Same local coordinate space as `obstacle_vertex`.

```sql
CREATE TABLE location_type_catalog (
  id             TEXT PRIMARY KEY,
  world_id       TEXT NOT NULL REFERENCES world(id),
  name           TEXT NOT NULL,
  classification TEXT,        -- interior | exterior | NULL (not yet classified)
  default_width  REAL,        -- size template, world-meters; NULL = no template
  default_height REAL,        -- size template, world-meters; NULL = no template
  created_at     DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX idx_location_type_catalog_name
  ON location_type_catalog(world_id, name COLLATE NOCASE);
```

-----

### `entity_type`

Per-world runtime-type registry (schema v1.87, TICKET-0044, BRIEF-0044-b —
socle of the governed runtime-DDL constructor, A1/Dgov1). World-scoped
config, `location_type_catalog` family (a plain PK, not the entity-extension
shape) — one row per runtime type the constructor has materialized as an
`ext_<slug>` physical table. `status` reserves `quarantined` for B1
(BRIEF-0044-e) now so that step needs no ALTER; `retired` is the soft-retire
value (Ddrop1 — never a `DROP`). `write_authorities`/`ai_proposable` are
Dgov1 governance columns: present now, unpopulated, with NO reader until
0047 — a deliberate, ticket-spanning exception to "no structure without a
reader", taken to avoid an ALTER on this central table every subsequent
ticket. This step ships the table only — no writer, no DDL emission
(BRIEF-0044-c).

```sql
CREATE TABLE entity_type (
  id                TEXT PRIMARY KEY,
  world_id          TEXT NOT NULL REFERENCES world(id),
  name              TEXT NOT NULL,
  slug              TEXT NOT NULL,
  physical_table    TEXT NOT NULL CHECK (physical_table GLOB 'ext_*'),
  status            TEXT NOT NULL DEFAULT 'active',
                    -- active | retired | quarantined
  write_authorities JSON NOT NULL DEFAULT '[]',  -- reserved, Dgov1, no reader yet
  ai_proposable     BOOLEAN NOT NULL DEFAULT FALSE,  -- reserved, Dgov1, no reader yet
  created_by        TEXT,
  created_at        DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_entity_type_world ON entity_type(world_id);
CREATE UNIQUE INDEX idx_entity_type_slug
  ON entity_type(world_id, slug COLLATE NOCASE);
CREATE UNIQUE INDEX idx_entity_type_physical_table ON entity_type(physical_table);
```

-----

### `entity_type_history`

Append-only DDL-event log (schema v1.87, TICKET-0044, BRIEF-0044-b — A1,
`ledger` family). History is sacred, now at the schema grain: append-only by
construction, no `change_history` column — the rows ARE the history. Only
`type_created` is produced at the socle; the remaining `event` values are
reserved (present in the CHECK now so 0045/BRIEF-0044-e need no ALTER).
Source for B1 quarantine and C2 reconciliation (later briefs of this
ticket).

```sql
CREATE TABLE entity_type_history (
  id                   TEXT PRIMARY KEY,
  world_id             TEXT NOT NULL REFERENCES world(id),
  entity_type_id       TEXT NOT NULL REFERENCES entity_type(id),
  event                TEXT NOT NULL,
                       -- type_created | trait_added | type_retired |
                       -- type_quarantined | type_restored
  definition_snapshot  JSON NOT NULL,  -- full definition at the instant of the event
  physical_table       TEXT NOT NULL,
  ddl_text             TEXT,           -- exact DDL emitted for this event
  changed_by           TEXT,
  created_at           DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_entity_type_history_type ON entity_type_history(entity_type_id);
```

-----

### `entity_trait`

Materialized trait projection (schema v1.88, TICKET-0045, BRIEF-0045-a).
Which `entity_type` has checked which trait — NOT the trait definition
(that lives in code, `traits.py`) and NOT an entity-extension row, a
projection join row only. `trait_key` legality is a code-plane property
verified by `trait_registry_projection.py`, NOT a SQL CHECK — a CHECK would
duplicate the vocabulary across code and DDL and need an ALTER every time a
trait is added. Reader is the projection check plus the constructor UI
(TICKET-0046). Not history: a creator un-checking a trait is an
`entity_type` DDL event recorded in `entity_type_history` (`trait_added`),
not a `change_history` column here. Socle traits (`traits.socle_traits()`,
`describable` today) are implicit on every entity_type and NEVER appear as
a row here — guaranteed at read time, not projected (BRIEF-0045-d); a
socle trait_key in this table is a `trait_registry_projection.py` FAIL.

```sql
CREATE TABLE entity_trait (
  id             TEXT PRIMARY KEY,
  entity_type_id TEXT NOT NULL REFERENCES entity_type(id),
  trait_key      TEXT NOT NULL,
  created_by     TEXT,
  created_at     DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_entity_trait_type ON entity_trait(entity_type_id);
CREATE UNIQUE INDEX idx_entity_trait_unique
  ON entity_trait(entity_type_id, trait_key);
```

-----

### `obstacle` / `obstacle_vertex`

Intra-location wall geometry (schema v1.80, TICKET-0029, BRIEF-0029-a).
First step of the spatial / Play mode workstream — the server can judge
movement against this (collision endpoint, ticket 0030) and the client can
draw it (canvas renderer, ticket 0032); nothing here moves. Curated config,
same family as `faction_role`: no `change_history`, full-replace writes via
`writes.write_location_obstacles` only. One obstacle = one closed polygon,
stored as ordered vertex rows (`agenda_step.step_order` precedent) — NEVER a
JSON list. v1 obstacles are 4-vertex rectangles; real polygons later add
vertex rows only, never a schema rewrite.

**COORDINATE SPACE:** per-location local coordinates. Origin at the
top-left of the playable area, x rightward, y DOWNWARD (canvas-native).
Nominal unit: 1.0 = one world-meter. This space is DISTINCT from
`location.coord_x` / `coord_y` (v1.78), which place the location on the
WORLD map — never mix the two. Rectangle→vertex expansion emits the 4
corners CLOCKWISE from the top-left corner (declared convention, not
structurally enforced).

```sql
CREATE TABLE obstacle (
  id          TEXT PRIMARY KEY,
  world_id    TEXT NOT NULL REFERENCES world(id),
  location_id TEXT NOT NULL REFERENCES entity(id),
  created_at  DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_obstacle_location ON obstacle(location_id);

CREATE TABLE obstacle_vertex (
  id            TEXT PRIMARY KEY,
  obstacle_id   TEXT NOT NULL REFERENCES obstacle(id),
  vertex_order  INTEGER NOT NULL,
  x             REAL NOT NULL,
  y             REAL NOT NULL
);
CREATE UNIQUE INDEX idx_obstacle_vertex_order
  ON obstacle_vertex(obstacle_id, vertex_order);
```

-----

### `door`

Inter-location passage, spatial side (schema v1.81, TICKET-0034,
BRIEF-0034-a). Curated config, same family as `faction_role`: no
`change_history`, full-replace writes via `writes.write_location_doors`
only.

**ONE ROW PER SIDE.** A passage between A and B is two rows: (A -> B) and
(B -> A), each carrying the point in ITS OWN location's local space.
Pairing is DERIVED at arrival — "the door of B that points back at A" —
and made unambiguous BY `idx_door_target`, not by a defended invariant.
The consequence is deliberate: at most one door per ordered pair of
locations.

**TERMINAL BY CONTRACT:** no table may take a foreign key on `door.id`.
The A1 -> A2 escalation (one `passage` row carrying both endpoints,
needed the day two passages must join the same pair of locations) is a
mechanical self-join ONLY while nothing references a door by id. This is
enforced by `tooling/verify/checks/door_terminal.py`, not by memory.

A door is the SPATIAL MANIFESTATION of a `connects_to` edge, never its
source: `write_location_doors` REJECTS a target with no active
`connects_to` edge; the play-side reader FILTERS doors whose edge later
disappeared. The map stays the world's traversability truth. Neither side
cascades or deletes.

**COORDINATE SPACE:** per-location local coordinates — the
`obstacle_vertex` space (origin top-left, x rightward, y DOWNWARD, 1.0 =
one world-meter), NOT `location.coord_x` / `coord_y` (world map). `x, y`
is the door's point in `location_id`'s space; the counterpart row carries
its own point in the counterpart's space. Nothing at the write site judges
whether that point is inside a wall.

```sql
CREATE TABLE door (
  id                 TEXT PRIMARY KEY,
  world_id           TEXT NOT NULL REFERENCES world(id),
  location_id        TEXT NOT NULL REFERENCES entity(id),
  target_location_id TEXT NOT NULL REFERENCES entity(id),
  x                  REAL NOT NULL,
  y                  REAL NOT NULL,
  created_at         DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX idx_door_target
  ON door(location_id, target_location_id);
```

-----

### `faction`

Extension of entity for factions.

```sql
CREATE TABLE faction (
  id                    TEXT PRIMARY KEY REFERENCES entity(id),
  faction_type          TEXT,
                        -- government | criminal | military | esoteric | other
  magic_knowledge_level TEXT DEFAULT 'unaware',
                        -- unaware | suspicious | partial | knows | understands
  parent_faction_id     TEXT REFERENCES entity(id),
                        -- containment tree, mirror of location.parent_location_id.
                        -- NULL = root faction. DORMANT (BRIEF-26, schema v1.38):
                        -- no assembler or guard traverses it yet — creator-CRUD
                        -- only, metadata-config category, no change_history (same
                        -- as location_type / coord_x / coord_y).
  scope                 TEXT
                        -- global | national | regional | local | other.
                        -- DORMANT: descriptive scale label, NOT derived from
                        -- tree depth. No code reads it yet.
);
CREATE INDEX idx_faction_parent ON faction(parent_faction_id);
```
-- Descriptive prose is not a column (schema v2.06, TICKET-0091):
-- philosophy -> `doctrine` fact, internal_structure -> `organisation`,
-- internal_tensions -> `tension`, goals -> `visee`, aversion -> `aversion`.
-- `scope` stays: it is a mechanic, not prose.

-----

### `faction_role`

Declared role vocabulary of a faction (schema v1.76, TICKET-0024,
BRIEF-0024-d — corrective). Replaces the disconnected pair
`faction.role_capacities` (JSON, BRIEF-0024-a) + `entity.metadata['roles']`
(JSON, BRIEF-31) with one relational table: informations in columns and
tables, not JSON blobs. Public by construction (BRIEF-31 lineage) — safe to
expose to prompts and player-facing reads. Closed vocabulary for the AI
path (K1: `role_change` rejects an undeclared role unless `declare:true`,
L2). Curated config, same family as `faction_type` / `philosophy` — no
`change_history` column; case-uniqueness is the unique index's job, not a
code-side casefold check.

```sql
CREATE TABLE faction_role (
  id           TEXT PRIMARY KEY,
  world_id     TEXT NOT NULL REFERENCES world(id),
  faction_id   TEXT NOT NULL REFERENCES faction(id),
  name         TEXT NOT NULL,
  description  TEXT,
  max_holders  INTEGER,        -- NULL = unlimited
  position     INTEGER NOT NULL DEFAULT 0,   -- display order
  created_at   DATETIME DEFAULT CURRENT_TIMESTAMP,
  created_by   TEXT NOT NULL
);
CREATE UNIQUE INDEX idx_faction_role_name
  ON faction_role(faction_id, name COLLATE NOCASE);
  -- Structural: case-duplicate role names are schema-impossible for the
  -- same faction. writes.write_faction_role is the sole chokepoint;
  -- mode="rename" (T1) closes+reopens every ACTIVE faction_membership row
  -- whose true `role` casefold-matches the old name, preserving
  -- cover_role/is_primary/is_secret; mode="delete" (S1) is a guarded hard
  -- delete, blocked while any active membership still holds the role.
```

-----

### `faction_membership`

Durable member <-> faction roster (schema v1.39, BRIEF-27). Mirror of
`gathering_member`'s roster shape, but **durable** — no `session_id`,
membership persists across sessions (`gathering_member` is session-ephemeral
co-presence; this table is the long-lived relationship).

```sql
CREATE TABLE faction_membership (
  id          TEXT PRIMARY KEY,
  world_id    TEXT NOT NULL REFERENCES world(id),
  entity_id   TEXT NOT NULL REFERENCES entity(id),  -- the member (a character, by intent)
  faction_id  TEXT NOT NULL REFERENCES entity(id),  -- the faction
  role        TEXT,            -- creator-authored TRUE label (e.g. "espion").
                               -- Creator-only — never read by any prompt
                               -- assembler when cover_role is set (schema
                               -- v1.41, BRIEF-30).
  cover_role  TEXT,            -- prompt-facing façade role (e.g. "membre").
                               -- NULL by default. read_public_memberships
                               -- resolves cover_role ?? role; the true role
                               -- never crosses that accessor when a cover
                               -- is set (schema v1.41, BRIEF-30).
  is_primary  BOOLEAN DEFAULT FALSE,  -- the member's identifying faction.
  is_secret   BOOLEAN DEFAULT FALSE,  -- the mole. DORMANT: present but its
                               -- exclusion is NOT enforced this step (no
                               -- reader exists). The first reader MUST
                               -- filter is_secret=FALSE for every
                               -- non-creator context, by query construction.
  joined_at   DATETIME DEFAULT CURRENT_TIMESTAMP,
  left_at     DATETIME         -- NULL = active. Roster predicate, single
                               -- source: a membership is active iff
                               -- left_at IS NULL. Rows are NEVER deleted or
                               -- edited in place — only closed (left_at set).
);
CREATE INDEX idx_faction_membership_entity  ON faction_membership(entity_id);
CREATE INDEX idx_faction_membership_faction ON faction_membership(faction_id);
-- Structural guards (enforce by construction, not by instruction):
CREATE UNIQUE INDEX idx_membership_one_primary
  ON faction_membership(entity_id) WHERE is_primary = TRUE AND left_at IS NULL;
CREATE UNIQUE INDEX idx_membership_unique_active
  ON faction_membership(entity_id, faction_id) WHERE left_at IS NULL;
```
-- NOTE: `entity_id`/`faction_id` carry no `CHECK` on type (loose typing,
-- consistent with the rest of the schema) — membership is character->faction
-- by INTENT, not enforced. Faction-in-faction containment is
-- `parent_faction_id`'s job (schema v1.38), not this table.
-- NOTE: append/close only, by construction — no `change_history` column. A
-- role or primary-status change is close (set `left_at`) + reopen (a new
-- row); the closed-row sequence IS the history.
-- NOTE: `role`/`is_secret` are DORMANT — stored, creator-editable
-- (`writes.write_membership`), read by no assembler. No reader, no
-- structural secret-exclusion this step (Scope OUT, BRIEF-27); both are the
-- next, separate brief.

-----

### `relation`

The universal relation graph. Works between any entities.

```sql
CREATE TABLE relation (
  id                  TEXT PRIMARY KEY,
  world_id            TEXT NOT NULL REFERENCES world(id),
  entity_a_id         TEXT NOT NULL REFERENCES entity(id),
  entity_b_id         TEXT NOT NULL REFERENCES entity(id),
  type                TEXT NOT NULL,
                      -- ally | enemy | fear | fascination |
                      -- shared_secret | instrumentalizes | interest |
                      -- indifference | rejection | passive_attention | other |
                      -- connects_to | controls
                      -- `debt` retired at v2.19 (TICKET-0110, I2): « X owes
                      -- Y » is a `debt` row; `write_relation` refuses it.
  direction           TEXT DEFAULT 'mutual',
                      -- mutual | a_to_b | b_to_a
                      -- NOTE: magic relations = always a_to_b
                      --       (magic chooses, not the other way around)
  intensity           INTEGER DEFAULT 50 CHECK (intensity BETWEEN 1 AND 100),
                      -- single axis: 1 = actively works/spends to harm,
                      -- 50 = neutral/indifferent, 100 = actively works/spends to help.
                      -- Direction and strength are intentionally one number:
                      -- words and actions push it up or down, and that value
                      -- directly drives the entity's attitude.
                      -- CLAMP on apply: a delta must never push below 1 or above 100
                      -- (e.g. +20 on a relation at 95 settles at 100, not 115).
  visible_to_b        BOOLEAN DEFAULT TRUE,
                      -- FALSE = entity_b does not feel or know
  notes               TEXT,
  created_at          DATETIME DEFAULT CURRENT_TIMESTAMP,
  last_evolved_at     DATETIME DEFAULT CURRENT_TIMESTAMP,
  change_history      JSON DEFAULT '[]'  -- archived evolutions
);
```
-- NOTE: `connects_to` (location<->location map topology) and `controls`
--       (controller -> controlled asset, schema v1.38/BRIEF-26) are
--       structurally isolated relation types. Both carry a MEANINGLESS
--       structural `intensity=50` default with no social significance.
--       Every gameplay reader of `relation` keyed on a character/player id
--       is structurally blind to them (their endpoints are non-character
--       entities). `controls` is direction='a_to_b' (controller is
--       entity_a, asset is entity_b); reading "who controls asset X" = the
--       entity_a of `controls` rows whose entity_b = X — several rows means
--       shared/contested control, no special handling. Any future
--       world-wide relation scan MUST explicitly exclude both
--       type='connects_to' and type='controls'.
-- NOTE (schema v2.04, TICKET-0090): a social relation (any `type` outside
--       `connects_to`/`controls`) is always `direction='a_to_b'`, with
--       `entity_a` the perceiver (who feels) and `entity_b` the target.
--       `idx_relation_oriented_social` allows at most one social row per
--       oriented pair (A->B and B->A are two independent rows). Every social
--       relation carries exactly one typed `lien` fact (`fact.relation_id`,
--       `default_level='unaware'`). `visible_to_b` is dead weight, kept for
--       one ticket and read by no play path: who knows the feeling is carried
--       by the `knowledge` rows on the lien fact.
-- NOTE (schema v2.12, TICKET-0101): `borde` is the second location map
--       topology type, structurally isolated like `connects_to`. A location
--       with at least one active child is a ZONE (derived from
--       `location.parent_location_id`, never stored). `connects_to` joins two
--       visitable (childless) locations and is the only traversable link;
--       `borde` is the link whenever a zone is an endpoint, never traversed.
--       The type is derived from the endpoints at write time; a `borde` row
--       carries one typed fact ("A borde B.", `default_level='knows'`). A
--       zone that loses its last child keeps its `borde` rows.

-----

### `fact`

The spine: anything that can be known (schema v1.98, TICKET-0082,
BRIEF-0082-b). A fact is one proposition. It is EITHER a typed row that
already exists (`relation` | `event` | `world_law` — at most one FK set,
`ck_fact_spine_exclusive`) OR free-standing (every typed FK NULL), in which
case `fact_participant` carries its arity: zero participants for a
world-level statement, one for a statement about a single entity, three for
a secret shared by three conspirators. There is NO `entity_id` column here
on purpose — an arity-1 fact is a nu spine plus one `fact_participant` row,
exactly one way to say each thing. `content` is the TRUTH; a degraded or
false belief lives on the `knowledge` row that points here
(`knowledge.is_incorrect`), never on the fact. `situation_id` is
deliberately absent: the `situation` table does not exist yet.

`facet` (schema v2.05, TICKET-0091, BRIEF-0091-A) says what kind of
statement the fact is: a key of the code registry `facets.py::FACETS`,
never a CHECK (Q2a). A typed fact carries its FK's facet (`lien`,
`evenement`, `loi`); NULL only on free facts created before TICKET-0091,
never written again (`writes/facts.py::create_fact` refuses NULL).
`aspect` is a normalized (stripped, casefolded) qualifier within the facet,
e.g. `values` for a `coutume` (Q12d).

```sql
CREATE TABLE fact (
  id               TEXT PRIMARY KEY,
  world_id         TEXT NOT NULL REFERENCES world(id),
  relation_id      TEXT REFERENCES relation(id),
  event_id         TEXT REFERENCES event(id),
  world_law_id     TEXT REFERENCES world_law(id),
  content          TEXT NOT NULL,   -- the canonical statement of the fact
  facet            TEXT,            -- facets.py key; NULL = predates v2.05
  aspect           TEXT,            -- normalized qualifier within the facet
  default_level    TEXT NOT NULL DEFAULT 'unaware'
                   CHECK (default_level IN
                     ('unaware','rumor','suspicious','partial','knows','fully_understands')),
  created_at       DATETIME DEFAULT CURRENT_TIMESTAMP,
  created_by       TEXT NOT NULL,
  change_history   JSON DEFAULT '[]',
  CHECK ((relation_id IS NOT NULL) + (event_id IS NOT NULL) + (world_law_id IS NOT NULL) <= 1)
);
CREATE INDEX idx_fact_world ON fact(world_id);
CREATE INDEX idx_fact_relation ON fact(relation_id);
CREATE INDEX idx_fact_event ON fact(event_id);
CREATE INDEX idx_fact_world_law ON fact(world_law_id);
```

-----

### `fact_participant`

Arity for a free-standing fact — never for a typed one. Enforced in code
by `writes/facts.py` (`attach_participants`), not by a CHECK constraint: the
rule spans two tables, which SQLite cannot express.

```sql
CREATE TABLE fact_participant (
  id               TEXT PRIMARY KEY,
  world_id         TEXT NOT NULL REFERENCES world(id),
  fact_id          TEXT NOT NULL REFERENCES fact(id),
  entity_id        TEXT NOT NULL REFERENCES entity(id),
  role             TEXT,            -- creator-authored label
  position         INTEGER NOT NULL DEFAULT 0
);
CREATE UNIQUE INDEX idx_fact_participant_unique ON fact_participant(fact_id, entity_id);
CREATE INDEX idx_fact_participant_entity ON fact_participant(entity_id);
```

-----

### `fact_default`

Scoped default knowledge level (schema v1.99, TICKET-0082, BRIEF-0082-c,
G2a): a secret known by an entire faction, or by everyone standing in a
location, without one stored `knowledge` row per knower. Resolution
(`knowledge_resolve.py::resolve_knowledge_level`), most specific first: a
stored `knowledge` row wins outright; then the nearest `location`-scoped
default up the entity's `parent_location_id` chain; then, across every
ACTIVE faction membership, the HIGHEST `world`-scoped default; then
`fact.default_level`. A faction scope uses the faction's `entity.id`
directly — `faction.id` is already a FK to `entity.id`, so `scope_id` needs
no second column and no polymorphic type tag. Ships empty; the creator
surface (`cockpit/crud/knowledge.py`) is its first writer. Scope
`rencontre` (schema v2.05, TICKET-0091, BRIEF-0091-A): `scope_id` is an
entity; the fact is known to that entity's acquaintances (the `rencontre`
registry) at `level`. Since TICKET-0105 (BRIEF-0105-D) a `rencontre`,
`location` or `faction` default is known only through a contact AT OR AFTER
the row's `created_at` -- an encounter (`rencontre.last_at`), a passage in
the place or a place inside it (`passage.last_at`), a membership open or
closed after it -- or a contact right now; what is learned stays learned,
and among several such defaults the HIGHEST level wins
(`knowledge_resolve.py` docstring).

```sql
CREATE TABLE fact_default (
  id               TEXT PRIMARY KEY,
  world_id         TEXT NOT NULL REFERENCES world(id),
  fact_id          TEXT NOT NULL REFERENCES fact(id),
  scope_type       TEXT NOT NULL
                   CHECK (scope_type IN ('world','faction','location','rencontre')),
  scope_id         TEXT REFERENCES entity(id),
                   -- NULL only when scope_type = 'world'
  level            TEXT NOT NULL
                   CHECK (level IN
                     ('unaware','rumor','suspicious','partial','knows','fully_understands')),
  created_at       DATETIME DEFAULT CURRENT_TIMESTAMP,
  created_by       TEXT NOT NULL,
  CHECK ((scope_type = 'world' AND scope_id IS NULL) OR
         (scope_type <> 'world' AND scope_id IS NOT NULL))
);
CREATE UNIQUE INDEX idx_fact_default_unique ON fact_default(fact_id, scope_type, scope_id);
CREATE INDEX idx_fact_default_fact ON fact_default(fact_id);
```

-----

### `knowledge`

What each entity knows — structured and injectable into prompts.
`fact_id` (schema v1.98, TICKET-0082, BRIEF-0082-b) anchors each row to the
fact it is knowledge OF. From v2.09 (TICKET-0097, BRIEF-0097-A) a row is
unique per `(entity_id, fact_id)`: what an entity knows is identified by the
fact it knows (`idx_knowledge_entity_fact`). The free-text `subject` column
was dropped in v2.10 (BRIEF-0097-G); the name of what is known is the fact's
content, and what it is about is the fact's participants.

```sql
CREATE TABLE knowledge (
  id               TEXT PRIMARY KEY,
  entity_id        TEXT NOT NULL REFERENCES entity(id),
  fact_id          TEXT NOT NULL REFERENCES fact(id),
  level            TEXT NOT NULL,
                   -- unaware | rumor | suspicious | partial | knows | fully_understands
  content          TEXT,            -- what exactly it knows
  source           TEXT,            -- how it learned it
  is_incorrect     BOOLEAN DEFAULT FALSE,  -- knows but it's wrong
  is_secret        BOOLEAN DEFAULT FALSE,  -- does not share
  share_threshold  INTEGER DEFAULT 50 CHECK (share_threshold BETWEEN 1 AND 100),
                   -- minimum NPC→interlocutor relation intensity (1–100) required
                   -- for the NPC to share this row in conversation. Ignored when
                   -- is_secret = TRUE (secrets are never shared, whatever the relation).
  acquired_at      DATETIME DEFAULT CURRENT_TIMESTAMP,
  updated_at       DATETIME DEFAULT CURRENT_TIMESTAMP,
  session_id       TEXT,            -- acquired during which session
  change_history   JSON DEFAULT '[]'  -- archived previous states, mirror of
                     --                  relation.change_history
);
-- NOTE: when the NPC has no relation toward the interlocutor, the assembler
--       treats the relation as neutral (intensity 50). A row therefore shares
--       by default (threshold 50) and only becomes warmth-gated when its
--       share_threshold is raised above 50.
```

-----

### `npc_goal`

NPC volition (schema v1.69, TICKET-0013/BRIEF-0013-a; `kind` added v1.91,
TICKET-0073). Read ONLY by `assemble_npc_context` (the `TES OBJECTIFS` and
`POURQUOI TU ES ICI` sections), the tick briefing, the initiative vote and
`_mutation_goal_change_close` — `assemble_mj_context` never reads this table
(structural exclusion, N1).

```sql
CREATE TABLE npc_goal (
  id              TEXT PRIMARY KEY,
  world_id        TEXT NOT NULL REFERENCES world(id),
  npc_id          TEXT NOT NULL REFERENCES entity(id),
  description     TEXT NOT NULL,   -- immutable after insert (see NOTE below)
  horizon         TEXT NOT NULL CHECK (horizon IN ('short','long')),
  kind            TEXT NOT NULL DEFAULT 'volition'
                    CHECK (kind IN ('volition','standing')),
                    -- volition | standing (TICKET-0073, G2) — see NOTE below
  status          TEXT NOT NULL DEFAULT 'active'
                    CHECK (status IN ('active','completed','abandoned')),
  created_at      DATETIME DEFAULT CURRENT_TIMESTAMP,
  updated_at      DATETIME DEFAULT CURRENT_TIMESTAMP,
  change_history  JSON DEFAULT '[]'  -- archived previous states, mirror of
                    --                  knowledge.change_history
  -- CHECK (kind <> 'standing' OR horizon = 'long')  -- ck_npc_goal_standing_horizon
);
CREATE INDEX idx_npc_goal_npc_status ON npc_goal(npc_id, status);
```
-- NOTE: description is immutable after insert; a changed goal is a closed
--       goal plus a new row. Status transitions are one-way, active ->
--       closed only (completed | abandoned) — a closed goal is never
--       reopened; a revived goal is a new row.
-- NOTE (v1.91, TICKET-0073, G2): `kind='volition'` is in-scene volition —
--       everything this table held before v1.91. `kind='standing'` is
--       background volition (an occupation, a trade, a pastime): no
--       terminal state, never closed by play, creator-CRUD authored only,
--       and implies `horizon='long'` (ck_npc_goal_standing_horizon). Every
--       in-scene reader filters on `kind` explicitly; the CHECK is defence
--       in depth. Standing rows render in their own section
--       (`POURQUOI TU ES ICI`), framed as a reason for presence rather than
--       a current action (M1), and add an `ici pour=` fragment to the
--       initiative signal line — never merged with a volition goal.

-----

### `npc_schedule`

Standing per-phase location default (schema v1.92, TICKET-0074,
BRIEF-0074-a). Curated config, same family as `location_type_catalog` /
`world_law`: no `change_history`, written ONLY via
`writes.write_npc_schedule` (full-replace per NPC). Sparse by decision
(B1) — absence of a row is legal; `schedule_reads.py::where_is` supplies
the fallback. One row for a phase is a fixed place; several are a phase
without one: the NPC may be found at any of them (v2.35, TICKET-0137), and
they share one `standing_goal_id` (writer-enforced). `standing_goal_id`, when set, must reference an `npc_goal`
row belonging to the same `npc_id` with `kind='standing'` (writer-enforced,
not a DB constraint — SQLite CHECK cannot cross-reference another table's
row).

```sql
CREATE TABLE npc_schedule (
  id                TEXT PRIMARY KEY,
  world_id          TEXT NOT NULL REFERENCES world(id),
  npc_id            TEXT NOT NULL REFERENCES entity(id),
  phase             TEXT NOT NULL CHECK (phase IN ('matin','apres-midi','soir','nuit')),
  location_id       TEXT NOT NULL REFERENCES entity(id),
  standing_goal_id  TEXT REFERENCES npc_goal(id),
  created_at        DATETIME DEFAULT CURRENT_TIMESTAMP,
  updated_at        DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX idx_npc_schedule_npc_phase_place ON npc_schedule(npc_id, phase, location_id);
CREATE INDEX idx_npc_schedule_location_phase ON npc_schedule(location_id, phase);
```
-- NOTE: no calendrical axis in v1 (A1a) — `phase` is a pure day-cycle,
--       never widened with `day_kind` if a calendar lands
--       later (SQLite treats NULLs as DISTINCT inside a UNIQUE index, so
--       that widening would silently lose the one-row-per-NPC-phase-place
--       guarantee). The correct future path is the `faction_membership`
--       partial-unique idiom: one partial UNIQUE `WHERE day_kind IS NULL`,
--       one `WHERE day_kind IS NOT NULL`.

-----

### `goal_prerequisite`

`npc_goal` completion gate (schema v1.79, TICKET-0025, BRIEF-0025-c —
replaces `npc_goal.prerequisites` JSON). Closed vocabulary (K1) enforced
by CHECK: v1 accepts ONLY `relation_gte`. Creator-CRUD authored only
(`writes.write_npc_goal_prerequisites`, BRIEF-0024-a's editor). Read by
`_apply_mutation`'s `goal_change complete` judge and the per-NPC tick
briefing (BRIEF-0024-b).

```sql
CREATE TABLE goal_prerequisite (
  id               TEXT PRIMARY KEY,
  world_id         TEXT NOT NULL REFERENCES world(id),
  goal_id          TEXT NOT NULL REFERENCES npc_goal(id),
  type             TEXT NOT NULL CHECK (type IN ('relation_gte')),
  target_entity_id TEXT NOT NULL REFERENCES entity(id),
  threshold        INTEGER NOT NULL CHECK (threshold BETWEEN 1 AND 100)
);
CREATE UNIQUE INDEX idx_goal_prerequisite_unique
  ON goal_prerequisite(goal_id, type, target_entity_id);
```

-----

### `ledger`

Conserved currency, append-only (schema v1.31, BRIEF-18). Balance is `SUM(amount)` per `entity_id`, computed at read time — no stored balance, no `CHECK`.

```sql
CREATE TABLE ledger (
  id              TEXT PRIMARY KEY,
  world_id        TEXT NOT NULL REFERENCES world(id),
  entity_id       TEXT NOT NULL REFERENCES entity(id),  -- whose balance moves
  amount          INTEGER NOT NULL,        -- signed: + credit, − debit; world base unit
  counterparty_id TEXT REFERENCES entity(id),           -- the other party (filled, not double-written)
  reason          TEXT,                    -- "pécule de départ", "correction prix"
  source_type     TEXT,                    -- creator | correction | conversation | pass_play | tick | quest (v2.18 settlement) | debt, service (v2.19)
                                            -- ('conversation' written by
                                            -- _apply_mutation's resource_change
                                            -- branch, BRIEF-19/v1.32; 'pass_play'
                                            -- still unused; 'tick' written by
                                            -- _apply_mutation's ledger_transfer
                                            -- completion effect, schema v1.75,
                                            -- TICKET-0024/BRIEF-0024-c, M1)
  conversation_id TEXT REFERENCES conversation(id),
  pass_play_id    TEXT REFERENCES pass_play(id),
  session_id      TEXT REFERENCES session(id),
  created_at      DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_ledger_entity  ON ledger(entity_id);
CREATE INDEX idx_ledger_session ON ledger(session_id);
```
-- NOTE: INSERT-only. No UPDATE, no DELETE, ever, on any write path — a
--       mistake is corrected with a new compensating line
--       (source_type='correction'), never by editing or deleting a row.
--       counterparty_id is filled for the registre's legibility but never
--       triggers a second ledger row (decision A1, no PNJ double-entry).

-----

### `session`

A period of play. Pass-plays and live conversations attach to it.

```sql
CREATE TABLE session (
  id              TEXT PRIMARY KEY,
  world_id        TEXT NOT NULL REFERENCES world(id),
  number          INTEGER NOT NULL,
  title           TEXT,
  started_at      DATETIME,
  ended_at        DATETIME,
  status          TEXT DEFAULT 'open',
                  -- open | closed | archived
  summary         TEXT,             -- written after the fact
  creator_notes   TEXT              -- creator-only
);
```

-----

### `batch`

Grouping of pass-plays for consolidated processing.

```sql
CREATE TABLE batch (
  id                    TEXT PRIMARY KEY,
  session_id            TEXT NOT NULL REFERENCES session(id),
  day_number            INTEGER NOT NULL DEFAULT 0,
                        -- the day IS the batch ordinal (L1), scoped to its
                        -- session (U1); allocated by writes.write_batch as
                        -- max(day_number) + 1 per session_id
  status                TEXT DEFAULT 'pending',
                        -- pending | local_analysis | ready_checkpoint_1 |
                        -- approved_checkpoint_1 | sent_to_claude |
                        -- received_from_claude | ready_checkpoint_2 |
                        -- approved_checkpoint_2 | applied
  local_summary         TEXT,          -- day narration draft (repurposed
                        -- BRIEF-0075-d; formerly "summary generated by
                        -- local AI" for the abandoned checkpoint pipeline)
  message_to_claude     TEXT,          -- editable at checkpoint 1 (vestigial,
                        -- abandoned Claude-checkpoint pipeline; zero writers)
  claude_raw_response   TEXT,          -- raw Claude API response (vestigial,
                        -- abandoned Claude-checkpoint pipeline; zero writers)
  final_result          TEXT,          -- day narration, accepted post-judge
                        -- (repurposed BRIEF-0075-d; formerly "edited at
                        -- checkpoint 2" for the abandoned checkpoint pipeline)
  creator_notes         TEXT,
  created_at            DATETIME DEFAULT CURRENT_TIMESTAMP,
  processed_at          DATETIME,
  applied_at            DATETIME
);
-- idx_batch_session_day: UNIQUE (session_id, day_number).
```

-----

### `pass_play`

An action declared by a player between two sessions. `agenda_id` (schema
v1.95, TICKET-0077/BRIEF-0077-a) records which day plan this pass advanced —
written once, at plan time, never rewritten. NULL for every pre-v1.95 row and
for a day that never reached plan emission; `/resolve` falls back to the
player's active agenda in that case (no backfill).

```sql
CREATE TABLE pass_play (
  id                  TEXT PRIMARY KEY,
  batch_id            TEXT NOT NULL REFERENCES batch(id),
  session_id          TEXT NOT NULL REFERENCES session(id),
  character_id        TEXT NOT NULL REFERENCES entity(id),
  agenda_id           TEXT REFERENCES agenda(id),  -- BRIEF-0077-a
  declared_action     TEXT NOT NULL,    -- player free text
  injected_context    JSON,             -- world state snapshot at deposit time
  creator_notes       TEXT,
  status              TEXT DEFAULT 'submitted',
                      -- submitted | analyzed | batched | applied | rejected
  batch_order         INTEGER,
  history             JSON DEFAULT '[]', -- all successive versions
  submitted_at        DATETIME DEFAULT CURRENT_TIMESTAMP,
  applied_at          DATETIME,
  quest_id            TEXT REFERENCES quest(id),
                      -- pinned at the declaration (v2.34, TICKET-0128, Q1)
  published_text      TEXT,             -- the narrative the player reads (v2.34, TICKET-0128, C′2)
  published_at        DATETIME
                      -- published iff set; never replayed after (v2.34, TICKET-0128, T1)
);
-- NOTE: the old `local_proposal` column is removed.
-- Proposed changes now live in `proposed_mutation` (one pass-play can spawn several).
```

`status`: submitted | resolving | resolved | flagged | abandoned (v2.34) — `flagged`
when the chain failed (`day_run_failure`), `abandoned` when the creator gave it up.

-----

### `day_run_failure`

One row per failed run of a day's chain (schema v2.34, TICKET-0128, L1): the
stage, a closed code, the reason as text. The day turns `flagged`.
Append-only; non-canon; deleted with its world.

```sql
CREATE TABLE day_run_failure (
  id                  TEXT PRIMARY KEY,
  world_id            TEXT NOT NULL REFERENCES world(id),
  pass_play_id        TEXT NOT NULL REFERENCES pass_play(id),
  stage               TEXT NOT NULL,
  code                TEXT NOT NULL,
  reason              TEXT NOT NULL,
  created_at          DATETIME DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT ck_day_run_failure_stage CHECK (stage IN ('plan','resolve')),
  CONSTRAINT ck_day_run_failure_code CHECK (code IN
    ('model_failed','blocked','rejected','refused','crashed','interrupted'))
);

CREATE INDEX idx_day_run_failure_pass_play ON day_run_failure(pass_play_id, created_at);
CREATE INDEX idx_day_run_failure_world ON day_run_failure(world_id, created_at);
```

-----

### `day_rewrite`

One row per generation of one declaration's rendering (schema v1.97,
TICKET-0081, BRIEF-0081-b — decisions A2'/B2/J2): the literal text
`day_plan_select.select_plan`/`day_plan.emit_plan` were actually handed, built
by the pure `day_rewrite.render` (no model call) from the declaration's own
words plus a line per resolved mention naming the entity. `generation` starts
at 1 and is incremented only by the reconciliation paths (`modify`/`replace`)
that re-emit a plan against the same rendered text — append-only, no row on
this table is ever UPDATEd or DELETEd.

```sql
CREATE TABLE day_rewrite (
  id              TEXT PRIMARY KEY,
  world_id        TEXT NOT NULL REFERENCES world(id),
  pass_play_id    TEXT NOT NULL REFERENCES pass_play(id),
  generation      INTEGER NOT NULL CHECK (generation >= 1),
  rendered_text   TEXT NOT NULL,
  created_at      DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX idx_day_rewrite_pass_generation
  ON day_rewrite(pass_play_id, generation);
```

-----

### `day_mention_resolution`

The facts behind one `day_rewrite`: one row per resolved mention,
`ordinal`-ordered (schema v1.97, TICKET-0081, BRIEF-0081-b). Read back by the
resolve path (`day_rewrite.load_latest`) to reconstruct a `ConcordanceResult`
without re-running extraction, and surfaced in `/api/day/{id}/plan`'s
`concordance.rewrite` block. Append-only, same discipline as `day_rewrite`.

**NOTE — `ambiguous` is deliberately not a storable verdict.** An ambiguous
mention 409s the plan route before any write, so a stored ambiguity would
mean that guard was bypassed.

```sql
CREATE TABLE day_mention_resolution (
  id              TEXT PRIMARY KEY,
  world_id        TEXT NOT NULL REFERENCES world(id),
  rewrite_id      TEXT NOT NULL REFERENCES day_rewrite(id),
  ordinal         INTEGER NOT NULL,
  category        TEXT NOT NULL CHECK (category IN ('place','person','faction')),
  surface_form    TEXT NOT NULL,
  kind            TEXT NOT NULL CHECK (kind IN ('named','inferred')),
  role_hint       TEXT,
  verdict         TEXT NOT NULL CHECK (verdict IN ('matched','cast','unmatched')),
  entity_id       TEXT REFERENCES entity(id),
  rung            TEXT,
  cast_basis      TEXT,
  CHECK (
    (verdict NOT IN ('matched','cast') OR (entity_id IS NOT NULL AND rung IS NOT NULL))
    AND (verdict <> 'cast' OR cast_basis IS NOT NULL)
    AND (verdict <> 'unmatched' OR entity_id IS NULL)
  )
);
CREATE UNIQUE INDEX idx_day_mention_resolution_rewrite
  ON day_mention_resolution(rewrite_id, ordinal);
```

-----

### `day_mention_choice`

The H2 choice record (schema v2.07, TICKET-0094, BRIEF-0094-A): one row per
model call that chose among the candidates the code narrowed for one named
mention of a day declaration — `trigger` says why the call happened
(`ambiguous`: 2+ candidates at one rung; `near`: only partial/near
candidates among the perceiver's own surfaces). Every call is stored with its
verdict and reason, including refused ones (`rejected` by the judge,
`declined` by the model, `failed` technically) and on the 409 path too.
Append-only, same discipline as `day_rewrite`. Read by the review loop (K1,
TICKET-0095). Non-canon.

```sql
CREATE TABLE day_mention_choice (
  id                 TEXT PRIMARY KEY,
  world_id           TEXT NOT NULL REFERENCES world(id),
  pass_play_id       TEXT NOT NULL REFERENCES pass_play(id),
  category           TEXT NOT NULL CHECK (category IN ('place','person','faction')),
  surface_form       TEXT NOT NULL,
  trigger            TEXT NOT NULL CHECK (trigger IN ('ambiguous','near')),
  candidate_ids      TEXT NOT NULL,   -- JSON array, display order
  evidence_fact_ids  TEXT NOT NULL,   -- JSON array, facts shown to the model
  verdict            TEXT NOT NULL CHECK (verdict IN ('accepted','rejected','declined','failed')),
  chosen_entity_id   TEXT REFERENCES entity(id),
  excerpt            TEXT,
  reason             TEXT,
  verdict_detail     TEXT,
  attempts           INTEGER NOT NULL CHECK (attempts IN (1, 2)),
  created_at         DATETIME DEFAULT CURRENT_TIMESTAMP,
  CHECK (
    (verdict <> 'accepted' OR chosen_entity_id IS NOT NULL)
    AND (verdict NOT IN ('declined','failed') OR chosen_entity_id IS NULL)
  )
);
CREATE INDEX idx_day_mention_choice_pass ON day_mention_choice(pass_play_id);
CREATE INDEX idx_day_mention_choice_world_verdict ON day_mention_choice(world_id, verdict);
```

**NOTE — the two JSON columns are an audit copy (v2.08, TICKET-0095).**
`day_mention_choice_candidate` and `day_mention_choice_evidence` hold the same
ids as rows; nothing in `src/` reads the JSON (`choice_review.py` R0).

-----

### `day_mention_choice_candidate`

A candidate row is the `ordinal`-th candidate shown to the model for one
`day_mention_choice` (schema v2.08, TICKET-0095, BRIEF-0095-A). Append-only
(W2), non-canon.

```sql
CREATE TABLE day_mention_choice_candidate (
  id         TEXT PRIMARY KEY,
  choice_id  TEXT NOT NULL REFERENCES day_mention_choice(id),
  ordinal    INTEGER NOT NULL CHECK (ordinal >= 1),
  entity_id  TEXT NOT NULL REFERENCES entity(id)
);
CREATE UNIQUE INDEX idx_day_mention_choice_candidate_choice
  ON day_mention_choice_candidate(choice_id, ordinal);
```

-----

### `day_mention_choice_evidence`

An evidence row is the `ordinal`-th fact shown to the model for one
`day_mention_choice`, flattened across candidates in display order (the JSON
order) (schema v2.08, TICKET-0095, BRIEF-0095-A). Append-only (W2),
non-canon.

```sql
CREATE TABLE day_mention_choice_evidence (
  id         TEXT PRIMARY KEY,
  choice_id  TEXT NOT NULL REFERENCES day_mention_choice(id),
  ordinal    INTEGER NOT NULL CHECK (ordinal >= 1),
  fact_id    TEXT NOT NULL    -- no FK: a descriptive fact can be hard-deleted (R-04)
);
CREATE UNIQUE INDEX idx_day_mention_choice_evidence_choice
  ON day_mention_choice_evidence(choice_id, ordinal);
```

-----

### `day_mention_review`

A review row is Nia's verdict on one choice (schema v2.08, TICKET-0095,
BRIEF-0095-A): `agreed` → `entity_id` is the model's choice; `disagreed` →
`entity_id` is the entity she picked, or NULL for "no known entity" (H2).
`appellation_fact_id` / `appellation_scope` are set only when an appellation
was actually written. `choice_id` is NOT unique: "one review per choice" is
the route's rule (J1), so a later re-review needs no rebuild (A1).
Append-only (W2), non-canon.

```sql
CREATE TABLE day_mention_review (
  id                   TEXT PRIMARY KEY,
  world_id             TEXT NOT NULL REFERENCES world(id),
  choice_id            TEXT NOT NULL REFERENCES day_mention_choice(id),
  verdict              TEXT NOT NULL CHECK (verdict IN ('agreed','disagreed')),
  entity_id            TEXT REFERENCES entity(id),
  appellation_fact_id  TEXT,  -- no FK: the appellation can be hard-deleted later (R-04)
  appellation_scope    TEXT CHECK (appellation_scope IS NULL
                                   OR appellation_scope IN ('rencontre','world','none')),
  created_at           DATETIME DEFAULT CURRENT_TIMESTAMP,
  CHECK (
    (verdict <> 'agreed' OR entity_id IS NOT NULL)
    AND (appellation_fact_id IS NULL OR entity_id IS NOT NULL)
    AND ((appellation_fact_id IS NULL) = (appellation_scope IS NULL))
  )
);
CREATE INDEX idx_day_mention_review_choice ON day_mention_review(choice_id);
```

-----

### `lore_entry`

The lore writing path's source record (schema v2.11, TICKET-0098,
BRIEF-0098-B, decisions B2 + M1): one row per statement the creator committed
from the Lore shell's writing panel — her text as written (`statement`), the
model's clarification questions (`questions`, one per line) and her free-text
answers (`answers`); both NULL when the clarification round was skipped.
Append-only. Non-canon: it records where canon rows came from, it is never
read as world truth.

```sql
CREATE TABLE lore_entry (
  id          TEXT PRIMARY KEY,
  world_id    TEXT NOT NULL REFERENCES world(id),
  statement   TEXT NOT NULL,
  questions   TEXT,
  answers     TEXT,
  created_at  DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_lore_entry_world ON lore_entry(world_id, created_at);
```

-----

### `lore_entry_row`

One row per canon row a `lore_entry` commit created or updated (schema v2.11,
TICKET-0098, BRIEF-0098-B, M1), so a story can be reread with everything it
produced. `row_id` carries no FK: it points into the table `row_table` names.
`updated` marks a `bloc` fact rewritten in place, or a state an event Lore
declared changed (`attribute_value`, v2.26, TICKET-0119). Append-only; the bulk undo
of an entry is a later ticket (M2).

```sql
CREATE TABLE lore_entry_row (
  id         TEXT PRIMARY KEY,
  entry_id   TEXT NOT NULL REFERENCES lore_entry(id),
  row_table  TEXT NOT NULL CHECK (row_table IN ('entity','fact','fact_participant',
               'fact_default','knowledge','relation','faction_membership','event',
               'event_participant','attribute_value','attribute_change')),
  row_id     TEXT NOT NULL,
  action     TEXT NOT NULL CHECK (action IN ('created','updated'))
);
CREATE UNIQUE INDEX idx_lore_entry_row_entry
  ON lore_entry_row(entry_id, row_table, row_id);
```

-----

### `lore_usage_event`

The Lore shell's usage journal (schema v2.13, TICKET-0103, BRIEF-0103-A,
decisions A2 + B1 + C1 + D1 + F2 + I1): one row per step of a use of the Lore
shell — writing (`questions`, `draft`, `commit`) or consultation (`ask`,
`resolve`) — grouped by `attempt_id`, the id the panel holds for one use.
`payload` is what the step received and answered, as it was; `model_calls`
is every model exchange of the step (prompt version, model, rendered system
prompt and user message, raw output, error). `outcome` is `ok`, `unavailable`
(Ollama down), `parse_error` (the model's reply did not parse) or `refused`
(the request was refused after it reached the model or the apply step).
Kept for an offline analysis of the tool: its sole reader is
`scripts/export_lore_usage.py`; nothing in the application reads it back.
Perspective questions (v2.31, TICKET-0125) are journaled as kind
`perspective`, steps `perspective_ask` / `perspective_resolve`, with who
asked and the lines withheld. Character-designer calls (v2.32, TICKET-0126)
are journaled as kind `creation`, steps `creation_subject` /
`creation_design`.

Not a world's table (I1): `world_ref` and `world_name` record the world the
step ran in, without a FK, so the journal outlives a deleted world and stays
out of `delete_world_cascade` by construction. `lore_entry_ref` names, without
a FK, the `lore_entry` a successful commit wrote — set on exactly that step.
Append-only: no UPDATE, no DELETE. Non-canon.

```sql
CREATE TABLE lore_usage_event (
  id              TEXT PRIMARY KEY NOT NULL,
  attempt_id      TEXT NOT NULL,
  world_ref       TEXT NOT NULL,
  world_name      TEXT NOT NULL,
  kind            TEXT NOT NULL,
  step            TEXT NOT NULL,
  outcome         TEXT NOT NULL,
  payload         JSON NOT NULL,
  model_calls     JSON NOT NULL DEFAULT '[]',
  lore_entry_ref  TEXT,
  created_at      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT ck_lore_usage_event_step CHECK (
    (kind = 'write' AND step IN ('questions','draft','commit'))
    OR (kind = 'consult' AND step IN ('ask','resolve'))
    OR (kind = 'perspective' AND step IN ('perspective_ask','perspective_resolve'))
    OR (kind = 'creation' AND step IN ('creation_subject','creation_design'))),
  CONSTRAINT ck_lore_usage_event_outcome CHECK (
    outcome IN ('ok','unavailable','parse_error','refused')),
  CONSTRAINT ck_lore_usage_event_entry CHECK (
    (lore_entry_ref IS NOT NULL) = (step = 'commit' AND outcome = 'ok'))
);
CREATE INDEX idx_lore_usage_event_attempt ON lore_usage_event(attempt_id, created_at);
CREATE INDEX idx_lore_usage_event_world ON lore_usage_event(world_ref, created_at);
```

-----

### `condition_draft`

The condition interpreter's journal (schema v2.21, TICKET-0112, BRIEF-0112-B,
decision IH1): one row per proposal of the interpreter -- the creator's
`instruction` for one condition of a quest offer (`role`: `eligibility`,
`prerequisite`, `completion` or, since v2.24, `failure`), grouped by `attempt_id`, the id the editor
holds for one use. `payload` is what the proposal started from and became
(`current`, `pending`, `mentions`, `bindings`, `proposed`, `notes`,
`errors`); `model_calls` is every model exchange of it (prompt version,
model, rendered messages, raw output, error); `retried` says the model was
asked once more after code refused its first answer (II1).

`outcome` moves along `writes/condition_drafts.CONDITION_DRAFT_MOVES` only.
A proposal starts `proposed` (insertable), `needs_choice` (a name to pick
first), `refused` (nothing insertable), `unavailable` (Ollama down) or
`parse_error`; `needs_choice` becomes `proposed`, `refused` or `discarded`
once the creator picks; `proposed` becomes `inserted` or `discarded`; an
`inserted` proposal becomes `saved` when the offer holding it is saved --
`offer_ref` names that offer and `saved_as_proposed` says whether the saved
tree is the proposed one; both are set on exactly that outcome. `decided_at`
is the time of the last move. The conditions series' acceptance rate (D1)
reads `outcome` and `saved_as_proposed`.

Not a world's table (the I1 posture of `lore_usage_event`): `world_ref` and
`world_name` record the world without a FK, so the journal outlives a
deleted world and stays out of `delete_world_cascade` by construction;
`offer_ref` names its offer without a FK. Never deleted. Non-canon.

```sql
CREATE TABLE condition_draft (
  id                 TEXT PRIMARY KEY NOT NULL,
  attempt_id         TEXT NOT NULL,
  world_ref          TEXT NOT NULL,
  world_name         TEXT NOT NULL,
  role               TEXT NOT NULL,
  instruction        TEXT NOT NULL,
  outcome            TEXT NOT NULL,
  retried            BOOLEAN NOT NULL DEFAULT 0,
  offer_ref          TEXT,
  saved_as_proposed  BOOLEAN,
  payload            JSON NOT NULL,
  model_calls        JSON NOT NULL DEFAULT '[]',
  created_at         DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  decided_at         DATETIME,
  CONSTRAINT ck_condition_draft_role CHECK (
    role IN ('eligibility','prerequisite','completion','failure')),   -- failure: v2.24
  CONSTRAINT ck_condition_draft_outcome CHECK (
    outcome IN ('proposed','needs_choice','refused','unavailable','parse_error',
                'inserted','discarded','saved')),
  CONSTRAINT ck_condition_draft_saved CHECK (
    (offer_ref IS NOT NULL) = (outcome = 'saved')
    AND (saved_as_proposed IS NOT NULL) = (outcome = 'saved'))
);
CREATE INDEX idx_condition_draft_attempt ON condition_draft(attempt_id, created_at);
CREATE INDEX idx_condition_draft_world ON condition_draft(world_ref, created_at);
```

-----

### `quest_request`

A quest the creator is asked to design (schema v2.28, TICKET-0121,
BRIEF-0121-B, decision L1): one row per agenda step that needs a quest --
a day routed to one (`trigger = 'route'`), a step blocked (`'blocked'`), a
knowledge nobody can anchor (`'dropped'`) -- worked through by the creator:
designed, asked about, written into the lore, proposed, set aside. One
request per step (`idx_quest_request_step` is unique).

`status` is `new` (waits for the designer), `asking` (the subject is
unknown, the existence question is shown), `writing_lore` (answered
`exists` or `absent`, the Lore panel is open for it), `proposed` (a
`quest_offer_creation` -- `mutation_id` -- exists), `covered` (an open
offer already covers it -- `offer_id`) or `dropped` (the creator set it
aside). A proposal's fate -- approved or rejected -- is that
`proposed_mutation`'s `status`, never a second column here.
`existence_answer` is `exists`, `absent` or `already` (the lore already says
it). `change_history` holds every former state, never rendered in any UI
surface.

A `trial` request (v2.29, TICKET-0116) is born of a player character's skill
ready for a rank that asks a trial -- no day, no step (`pass_play_id`,
`agenda_step_id` NULL), its `skill_key` (a base domain or a skill definition
id) and `target_rank` instead; `ck_quest_request_origin` ties each trigger
to its columns.

Written only by `writes/quest_requests.py`, which never commits. Non-canon;
deleted with its world (`delete_world_cascade`).

```sql
CREATE TABLE quest_request (
  id                  TEXT PRIMARY KEY NOT NULL,
  world_id            TEXT NOT NULL REFERENCES world(id),
  character_id        TEXT NOT NULL REFERENCES entity(id),
  pass_play_id        TEXT REFERENCES pass_play(id),      -- NULL for a trial (v2.29)
  agenda_step_id      TEXT REFERENCES agenda_step(id),    -- NULL for a trial (v2.29)
  trigger             TEXT NOT NULL,
  declaration         TEXT NOT NULL,
  subject             TEXT,
  status              TEXT NOT NULL DEFAULT 'new',
  existence_answer    TEXT,
  creator_text        TEXT,
  existing_entity_id  TEXT REFERENCES entity(id),
  lore_entry_id       TEXT REFERENCES lore_entry(id),
  mutation_id         TEXT REFERENCES proposed_mutation(id),
  offer_id            TEXT REFERENCES quest_offer(id),
  note                TEXT,
  skill_key           TEXT,                               -- a trial's skill (v2.29)
  target_rank         INTEGER,                            -- the rank a trial waits for (v2.29)
  created_at          DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at          DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  change_history      JSON NOT NULL DEFAULT '[]',
  CONSTRAINT ck_quest_request_trigger CHECK (
    trigger IN ('route','blocked','dropped','trial')),
  CONSTRAINT ck_quest_request_status CHECK (
    status IN ('new','asking','writing_lore','proposed','covered','dropped')),
  CONSTRAINT ck_quest_request_answer CHECK (
    existence_answer IS NULL OR existence_answer IN ('exists','absent','already')),
  CONSTRAINT ck_quest_request_origin CHECK (
    (trigger = 'trial' AND skill_key IS NOT NULL AND target_rank BETWEEN 1 AND 5
     AND pass_play_id IS NULL AND agenda_step_id IS NULL)
    OR (trigger <> 'trial' AND skill_key IS NULL AND target_rank IS NULL
     AND pass_play_id IS NOT NULL AND agenda_step_id IS NOT NULL))
);
CREATE INDEX idx_quest_request_world ON quest_request(world_id, created_at);
CREATE UNIQUE INDEX idx_quest_request_step ON quest_request(agenda_step_id);
CREATE INDEX idx_quest_request_trial ON quest_request(world_id, skill_key, target_rank);
```

-----

### `pc_draft`

A player's character draft (schema v2.32, TICKET-0126, BRIEF-0126-B, B1):
one draft per player and world while it is not approved
(`idx_pc_draft_open`). `status` is `draft` (the player writes it),
`submitted` (waits for the creator), `returned` (sent back with
`creator_note`) or `approved`. `start_location_set_by` says who chose the
start location: the `player` or the `designer`.

Non-canon, pending: nothing here reaches canon before the creator approves
it (TICKET-0129). Relational by INV-20: the player sees and edits every
row. Written only by `writes/pc_drafts.py`, which never commits; deleted
with its world (`delete_world_cascade`). No `change_history`.

```sql
CREATE TABLE pc_draft (
  id                     TEXT PRIMARY KEY NOT NULL,
  world_id               TEXT NOT NULL REFERENCES world(id),
  user_id                TEXT NOT NULL REFERENCES user(id),
  status                 TEXT NOT NULL DEFAULT 'draft',
  name                   TEXT NOT NULL DEFAULT '',
  story                  TEXT NOT NULL DEFAULT '',  -- the player's story (not `backstory`: lore_as_facts R1)
  start_location_id      TEXT REFERENCES entity(id),
  start_location_set_by  TEXT,
  creator_note           TEXT,
  submitted_at           DATETIME,
  review_location_id     TEXT REFERENCES entity(id),  -- the creator's starting place; NULL keeps the player's (v2.33, TICKET-0129)
  character_id           TEXT REFERENCES entity(id),  -- the character the approval wrote; NULL until then (v2.33, TICKET-0129)
  created_at             DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at             DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT ck_pc_draft_status CHECK (
    status IN ('draft','submitted','returned','approved')),
  CONSTRAINT ck_pc_draft_set_by CHECK (
    start_location_set_by IS NULL OR start_location_set_by IN ('player','designer'))
);
CREATE INDEX idx_pc_draft_world ON pc_draft(world_id);
CREATE UNIQUE INDEX idx_pc_draft_open ON pc_draft(world_id, user_id)
  WHERE status <> 'approved';
```

-----

### `pc_draft_skill`

A skill rank of a draft (schema v2.32, TICKET-0126): asked by the player
(`player_rank`, with its `justification`) and/or set by the designer
(`designer_rank`, with its `designer_reason`). `skill_key` is a base domain
or a `skill_definition` id, without a FK (the `quest_request` precedent): a
deleted definition leaves a key the creation check reports. One row per
(draft, skill).

```sql
CREATE TABLE pc_draft_skill (
  id               TEXT PRIMARY KEY NOT NULL,
  draft_id         TEXT NOT NULL REFERENCES pc_draft(id),
  world_id         TEXT NOT NULL REFERENCES world(id),
  skill_key        TEXT NOT NULL,
  player_rank      INTEGER,
  designer_rank    INTEGER,
  justification    TEXT,
  designer_reason  TEXT,
  CONSTRAINT ck_pc_draft_skill_ranks CHECK (
    (player_rank IS NULL OR player_rank BETWEEN 0 AND 5)
    AND (designer_rank IS NULL OR designer_rank BETWEEN 0 AND 5)),
  CONSTRAINT ck_pc_draft_skill_some CHECK (
    player_rank IS NOT NULL OR designer_rank IS NOT NULL)
);
CREATE UNIQUE INDEX idx_pc_draft_skill_key ON pc_draft_skill(draft_id, skill_key);
```

-----

### `pc_draft_sketch`

A person of a draft's backstory (schema v2.32, TICKET-0126): `family`, a
`master` who taught a skill (`skill_key` set exactly then), a `faction`
contact, or `other`; `existing_entity_id` when it names a character already
in the world. `origin` is `player` or `designer`.

```sql
CREATE TABLE pc_draft_sketch (
  id                  TEXT PRIMARY KEY NOT NULL,
  draft_id            TEXT NOT NULL REFERENCES pc_draft(id),
  world_id            TEXT NOT NULL REFERENCES world(id),
  position            INTEGER NOT NULL,
  name                TEXT NOT NULL,
  role                TEXT NOT NULL DEFAULT '',
  sentence            TEXT NOT NULL DEFAULT '',
  group_label         TEXT NOT NULL DEFAULT '',
  kind                TEXT NOT NULL,
  skill_key           TEXT,
  existing_entity_id  TEXT REFERENCES entity(id),
  origin              TEXT NOT NULL,
  review_action       TEXT,                          -- NULL undecided, else create | attach | drop (v2.33, TICKET-0129)
  review_entity_id    TEXT REFERENCES entity(id),    -- the existing character an `attach` names (v2.33, TICKET-0129)
  review_relation_type TEXT NOT NULL DEFAULT 'ally', -- the relation the approval writes (v2.33, TICKET-0129)
  review_intensity    INTEGER NOT NULL DEFAULT 60,   -- that relation's intensity, 1-100 (v2.33, TICKET-0129)
  CONSTRAINT ck_pc_draft_sketch_kind CHECK (
    kind IN ('family','master','faction','other')),
  CONSTRAINT ck_pc_draft_sketch_master CHECK (
    (kind = 'master') = (skill_key IS NOT NULL)),
  CONSTRAINT ck_pc_draft_sketch_origin CHECK (origin IN ('player','designer')),
  -- v2.33, TICKET-0129: the creator's review choice, its entity, its intensity
  CONSTRAINT ck_pc_draft_sketch_review_action CHECK (
    review_action IS NULL OR review_action IN ('create','attach','drop')),
  CONSTRAINT ck_pc_draft_sketch_review_entity CHECK (
    (review_action IS 'attach') = (review_entity_id IS NOT NULL)),
  CONSTRAINT ck_pc_draft_sketch_review_intensity CHECK (
    review_intensity BETWEEN 1 AND 100)
);
CREATE INDEX idx_pc_draft_sketch_draft ON pc_draft_sketch(draft_id);
```

-----

### `pc_draft_membership`

A faction a draft's character would belong to (schema v2.32, TICKET-0126),
with an optional `role`. One row per (draft, faction).

```sql
CREATE TABLE pc_draft_membership (
  id          TEXT PRIMARY KEY NOT NULL,
  draft_id    TEXT NOT NULL REFERENCES pc_draft(id),
  world_id    TEXT NOT NULL REFERENCES world(id),
  faction_id  TEXT NOT NULL REFERENCES entity(id),
  role        TEXT,
  origin      TEXT NOT NULL,
  review_dropped BOOLEAN NOT NULL DEFAULT 0,  -- the creator dropped it from the approval (v2.33, TICKET-0129)
  CONSTRAINT ck_pc_draft_membership_origin CHECK (origin IN ('player','designer'))
);
CREATE UNIQUE INDEX idx_pc_draft_membership_faction
  ON pc_draft_membership(draft_id, faction_id);
```

-----

### `pc_draft_knowledge`

A line a draft's character would know (schema v2.32, TICKET-0126), at a
level: `rumor`, `suspicious`, `partial` or `knows`.

```sql
CREATE TABLE pc_draft_knowledge (
  id        TEXT PRIMARY KEY NOT NULL,
  draft_id  TEXT NOT NULL REFERENCES pc_draft(id),
  world_id  TEXT NOT NULL REFERENCES world(id),
  position  INTEGER NOT NULL,
  level     TEXT NOT NULL,
  content   TEXT NOT NULL,
  origin    TEXT NOT NULL,
  CONSTRAINT ck_pc_draft_knowledge_level CHECK (
    level IN ('rumor','suspicious','partial','knows')),
  CONSTRAINT ck_pc_draft_knowledge_origin CHECK (origin IN ('player','designer'))
);
CREATE INDEX idx_pc_draft_knowledge_draft ON pc_draft_knowledge(draft_id);
```

-----

### `skill_resolution`

```sql
-- One row per arbiter classification (v2.02, TICKET-0084). APPEND-ONLY: no
-- UPDATE site, no DELETE site, enforced by
-- verify/checks/skill_resolution_append_only.py. verdict 'base' = the
-- arbiter named a base domain; 'matched' = it named a skill_definition of
-- this world; 'unmatched' = it named neither and was clamped to the
-- physical fallback -- a hole in the world, read by Creation's gaps view.
-- 'unmatched' NEVER refuses a turn. Not a canon table.
CREATE TABLE skill_resolution (
  id                   TEXT PRIMARY KEY,
  world_id             TEXT NOT NULL REFERENCES world(id),
  conversation_id      TEXT NOT NULL REFERENCES conversation(id),
  surface_form         TEXT NOT NULL,
  verdict              TEXT NOT NULL CHECK (verdict IN ('base','matched','unmatched')),
  base_domain          TEXT,
  skill_definition_id  TEXT REFERENCES skill_definition(id),
  created_at           DATETIME DEFAULT CURRENT_TIMESTAMP,
  CHECK (
    (verdict <> 'base' OR (base_domain IS NOT NULL AND skill_definition_id IS NULL))
    AND (verdict <> 'matched' OR (skill_definition_id IS NOT NULL AND base_domain IS NULL))
    AND (verdict <> 'unmatched' OR (skill_definition_id IS NULL AND base_domain IS NULL))
  )
);
CREATE INDEX idx_skill_resolution_world_verdict ON skill_resolution(world_id, verdict);
CREATE INDEX idx_skill_resolution_conversation ON skill_resolution(conversation_id);
```

-----

### `gathering`

An ephemeral social cluster: who is standing together at a location, for the
duration of a session. Attached to the session, not to the world's lasting
state — its only durable trace is the `proposed_mutation` rows it produces
(forming or dissolving a gathering is not itself a canon mutation).

```sql
CREATE TABLE gathering (
  id            TEXT PRIMARY KEY,
  world_id      TEXT NOT NULL REFERENCES world(id),
  session_id    TEXT NOT NULL REFERENCES session(id),
  location_id   TEXT NOT NULL REFERENCES entity(id),
  label         TEXT,             -- generated by the MJ (descriptive, not canon)
  status        TEXT DEFAULT 'open',
                -- open | dissolved
  created_at    DATETIME DEFAULT CURRENT_TIMESTAMP,
  dissolved_at  DATETIME
);
```

-----

### `gathering_member`

The roster of a gathering — also doubles as the participant list for any
conversation attached to it. Earshot is `left_at IS NULL`; rows are never
deleted, only closed off, so the roster's history stays intact.

```sql
CREATE TABLE gathering_member (
  id            TEXT PRIMARY KEY,
  gathering_id  TEXT NOT NULL REFERENCES gathering(id),
  entity_id     TEXT NOT NULL REFERENCES entity(id),
  joined_at     DATETIME DEFAULT CURRENT_TIMESTAMP,
  left_at       DATETIME          -- NULL = still present; never erased
);
```

-----

### `conversation`

A live player ↔ NPC exchange, anchored to a location and a session.

```sql
CREATE TABLE conversation (
  id               TEXT PRIMARY KEY,
  world_id         TEXT NOT NULL REFERENCES world(id),
  session_id       TEXT NOT NULL REFERENCES session(id),
  location_id      TEXT REFERENCES entity(id),         -- where it happens
  player_id        TEXT NOT NULL REFERENCES entity(id), -- the player character
  npc_id           TEXT REFERENCES entity(id),         -- optional seed/focus NPC;
                                                        -- participants now derive
                                                        -- from the gathering roster
  gathering_id     TEXT REFERENCES gathering(id),      -- the social cluster present
  status           TEXT DEFAULT 'open',
                   -- open | closed | archived
  injected_context JSON,    -- snapshot of the NPC context used to drive dialogue
                            -- (what the NPC was allowed to know — for audit/replay)
  started_at       DATETIME DEFAULT CURRENT_TIMESTAMP,
  ended_at         DATETIME,
  last_analyzed_turn INTEGER NOT NULL DEFAULT 0,
                            -- high-water mark for window analysis
                            -- (analyze_window): conversation_message rows with
                            -- turn_order <= this value have already been
                            -- analyzed. 0 = never analyzed.
  scene_state       JSON NOT NULL DEFAULT '{}'
                            -- EPHEMERAL combat/constraint state, scoped to
                            -- this conversation. Cleared on close. NOT canon.
                            -- Structure: {constraints: ["gagged"|"restrained"|
                            -- "blindfolded"], condition: "unharmed"|"bruised"|
                            -- "injured"|"neutralized", frozen: false,
                            -- history: [<snapshots>]}
                            -- Every write appends the previous state to
                            -- history[] before overwriting (history is sacred).
);
```

-----

### `conversation_message`

Each line in a conversation, in order. The raw transcript the AI later analyzes to propose mutations.

```sql
CREATE TABLE conversation_message (
  id              TEXT PRIMARY KEY,
  conversation_id TEXT NOT NULL REFERENCES conversation(id),
  turn_order      INTEGER NOT NULL,        -- sequence within the conversation
  speaker         TEXT NOT NULL,           -- player | npc | mj
                                           --   player : canonical player turn
                                           --   npc    : canonical NPC reply (buffered,
                                           --            never streamed raw to player)
                                           --   mj     : MJ narration prose (presentation
                                           --            layer — what the player sees)
  speaker_id      TEXT REFERENCES entity(id),  -- which entity spoke (NULL for mj)
  content         TEXT NOT NULL,           -- the line itself
  created_at      DATETIME DEFAULT CURRENT_TIMESTAMP
);
-- turn_order layout per player turn:
--   N   → player (canonical)
--   N+1 → npc    (canonical; ABSENT for scene turns — NPC was not called)
--   N+2 → mj     (presentation)
-- Analysis reads only player + npc rows; mj rows are never fed to the model.
-- For scene turns npc_reply="" → mini-transcript ends "[PNJ] " → analyzer
-- returns [] (correct: no world-state change in a pure environment action).
```

-----

### `conversation_window_config`

Creator-tunable NPC dialogue context window (schema v1.89, TICKET-0050,
BRIEF-0050-a). One row per world; absence is legal — the code reader
(`conversation_window.load_conversation_window_config`) applies in-memory
defaults and never inserts a row on read. Curated config, same family as
`location_type_catalog`: no `change_history`, written ONLY via
`writes.upsert_conversation_window_config` (upsert-one, never a
`DELETE FROM conversation_window_config`).

`word_budget` and `verbatim_turns` govern the sliding-summary NPC-dialogue
window (brief b/d): `verbatim_turns` counts player/npc MESSAGE rows, not
exchanges (6 = 3 exchanges). `summary_enabled` gates the sliding-summary
recovery above budget; the K-verbatim cap and scene tail always apply
regardless of this flag (M1 — enables a live A/B of summary vs cap-only).

```sql
CREATE TABLE conversation_window_config (
  id              TEXT PRIMARY KEY,
  world_id        TEXT NOT NULL REFERENCES world(id),
  word_budget     INTEGER NOT NULL DEFAULT 1200,
  verbatim_turns  INTEGER NOT NULL DEFAULT 6,
  summary_enabled BOOLEAN NOT NULL DEFAULT 1,
  updated_at      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX idx_conversation_window_config_world
  ON conversation_window_config(world_id);
```

-----

### `proposed_mutation`

A single atomic change to world state, awaiting creator approval. Produced by both pass-plays and live conversations — the unified validation pipeline.

```sql
CREATE TABLE proposed_mutation (
  id              TEXT PRIMARY KEY,
  world_id        TEXT NOT NULL REFERENCES world(id),

  -- source: exactly one of these is set (world_tick sets NEITHER FK below;
  -- tick_id is its anchor — schema v1.70, TICKET-0014/BRIEF-0014-b)
  source_type     TEXT NOT NULL,           -- pass_play | conversation | world_tick
  pass_play_id    TEXT REFERENCES pass_play(id),
  conversation_id TEXT REFERENCES conversation(id),
  tick_id         TEXT,                    -- one UUID per run_world_tick invocation

  -- what kind of change
  mutation_type   TEXT NOT NULL,
                  -- relation_change | new_knowledge | knowledge_change |
                  -- event_creation | status_change | entity_creation |
                  -- resource_change | goal_change | npc_move | other
                  -- (item_update, the equip toggle, retired at v2.18 with
                  -- item.equipped -- TICKET-0109; no row of it was ever
                  -- produced since BRIEF-08)
                  -- (goal_change targets npc_goal — TICKET-0013/BRIEF-0013-c)
                  -- (npc_move targets character.current_location_id,
                  -- tick-only producer, no schema bump — TICKET-0015/
                  -- BRIEF-0015-a)
  target_table    TEXT,                    -- table the change applies to
  target_id       TEXT,                    -- row affected (NULL if creation)
  payload         JSON NOT NULL,           -- the proposed change, structured
  original_payload JSON,                   -- v2.27: the payload as its producer wrote it,
                                           -- kept the first time the creator approves an
                                           -- edited one; NULL while nobody edited it

  -- control
  status          TEXT DEFAULT 'proposed',
                  -- proposed | approved | rejected | applied
  rationale       TEXT,                    -- why the AI proposed it (raw draft text)
  creator_notes   TEXT,                    -- creator edit/justification
  proposed_by     TEXT DEFAULT 'local_ai', -- local_ai_window    : window analysis
                                           --                      (analyze_window, v1.21).
                                           --                      Fires at scene-boundary
                                           --                      triggers (conversation
                                           --                      close, location
                                           --                      transition, gathering
                                           --                      dissolution) and the
                                           --                      manual Analyze button.
                                           --                      Owns ALL mutation
                                           --                      types, including
                                           --                      relation_change (one
                                           --                      per pair per window —
                                           --                      see anti-inflation
                                           --                      rubric).
                                           -- local_ai_overhearing : Tier 4 overhearing
                                           --                      pass (new_knowledge
                                           --                      acquisitions and
                                           --                      knowledge_change
                                           --                      upgrades, v1.17)
                                           -- local_ai_tick      : world tick
                                           --                      (run_world_tick, v1.70).
                                           --                      Manual, scoped, creator-
                                           --                      triggered off-screen NPC
                                           --                      advancement. Owns
                                           --                      goal_change |
                                           --                      relation_change |
                                           --                      new_knowledge |
                                           --                      npc_move only (closed
                                           --                      contract, TICKET-0015/
                                           --                      BRIEF-0015-a); rows
                                           --                      share a tick_id, both FKs
                                           --                      above NULL.
                                           -- interpretation     : /say interpretation
                                           --                      phase (item_update,
                                           --                      equip toggle) — dormant
                                           --                      since BRIEF-08/D2a.1,
                                           --                      no live producer; tag
                                           --                      remains on existing
                                           --                      applied rows
                                           -- local_ai           : legacy — final-pass
                                           --                      analysis
                                           --                      (analyze_conversation,
                                           --                      removed in v1.21).
                                           --                      No longer produced;
                                           --                      historical rows
                                           --                      preserved.
                                           -- local_ai_immediate : legacy — per-turn
                                           --                      analysis
                                           --                      (analyze_single_turn,
                                           --                      removed in v1.21).
                                           --                      No longer produced;
                                           --                      historical rows
                                           --                      preserved.
                                           -- claude | creator
  proposed_at     DATETIME DEFAULT CURRENT_TIMESTAMP,
  reviewed_at     DATETIME,
  applied_at      DATETIME
);
-- status = 'applied' is set only after the creator approves AND the change is
-- written to the real table. Until then, world state is untouched.
```

`entity_creation` (TICKET-0019/BRIEF-0019-a, no schema change) has a
two-stage lifecycle distinct from every other type: approval does NOT apply
it. `status` stays `approved` (response `pending_realization`) —
`_apply_mutation` has no branch for this type at all; `target_id` is always
NULL and `target_table` is always `"entity"` (the germ,
`{entity_type, name, concept, anchor?}`, carries no id whatsoever).
Realization happens later, on the creator's own time, via the Création
tab's "Créations en attente" strip: the pure authoring chain drafts a sheet
from the germ, and the creator's own `create_entity` commit (the OTHER
sanctioned canon-write path) creates the entity — a separate, guarded
follow-up commit then stamps this row's `payload.created_entity_id` and
flips `status` to `applied`; a linkage guard failure never rolls back the
entity. Produced by the scope-level `world_tick` call (both location and
faction scopes, `ENTITY_CREATION_QUOTA = 1`, own budget) and, dormantly, by
conversation analysis (a shapeless payload tolerated at the pending-list
read side rather than normalized).

`original_payload` (v2.27, TICKET-0115) is written once, by
`writes/mutation_reviews.py`, the first time the creator approves a payload
she edited: the proposal as its producer wrote it, beside `payload`, the
proposal as she approved it. Never rendered in any UI surface (an audit
snapshot, `change_history`'s posture in `json_ui_boundary.py`).

-----

### `mutation_review` / `mutation_review_change`

The creator's review of a proposal, round by round (v2.27, TICKET-0115,
BRIEF-0115-A). Written only by `writes/mutation_reviews.py`, from the four
review paths of `cockpit/routes/mutations.py` (approve, reject, and both in
batch); append-only. World tables: the cascade deletes them with their
world, like the proposal they review. Non-canon.

```sql
CREATE TABLE mutation_review (
  id            TEXT PRIMARY KEY,
  world_id      TEXT NOT NULL REFERENCES world(id),
  mutation_id   TEXT NOT NULL REFERENCES proposed_mutation(id),
  round         INTEGER NOT NULL,   -- 1, 2, ... per proposal (CHECK >= 1): a
                                    -- « Needs attention » proposal approved again
                                    -- is its second round
  action        TEXT NOT NULL,      -- approve | reject
  via           TEXT NOT NULL,      -- unit | batch
  status_after  TEXT NOT NULL,      -- applied | approved | rejected
                                    -- (CHECK: rejected exactly when action = reject)
  edited        BOOLEAN NOT NULL DEFAULT 0,  -- the creator changed the payload
                                    -- (CHECK: only an approve, only unit)
  step_verdict  TEXT,               -- an agenda_step_change only: met | unmet |
                                    -- unknown (the step's completion for complete,
                                    -- its failure for fail, judged before the
                                    -- apply) | none (no such condition) |
                                    -- not_judged (no step, no character owner,
                                    -- no action); NULL for every other type
  reviewed_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX idx_mutation_review_round ON mutation_review(mutation_id, round);
CREATE INDEX idx_mutation_review_world ON mutation_review(world_id, reviewed_at);

CREATE TABLE mutation_review_change (
  id            TEXT PRIMARY KEY,
  world_id      TEXT NOT NULL REFERENCES world(id),
  review_id     TEXT NOT NULL REFERENCES mutation_review(id),
  path          TEXT NOT NULL,      -- participants[Cible].entity_id, title, steps[2]
  field         TEXT NOT NULL,      -- the path without its keys: participants[].entity_id
  kind          TEXT NOT NULL,      -- added | removed | changed
  before_value  TEXT,               -- a scalar as JSON text; NULL when added, or
  after_value   TEXT                -- when the value is a whole element
);
CREATE UNIQUE INDEX idx_mutation_review_change_path ON mutation_review_change(review_id, path);
CREATE INDEX idx_mutation_review_change_field ON mutation_review_change(world_id, field);
```

What changed is computed by `review_diff.py` between the payload stored
before the call and the one approved: an empty value (absent, null, empty
text, list or object) equals an absent one; `type_name` (the name the card
shows for `type_id`) and the keys an apply writes (`applied_changes`,
`created_entity_id`) are never compared; a list's elements pair by their
natural key (`participants` by role, `state_changes` by entity and state,
`scopes` by kind and target, `roles` by name, `effects` by type), a list of
plain values as a set, `steps` by position. A proposal reviewed before
v2.27 has no `mutation_review` row.

-----

### `event`

What happens in the world -- the event journal (TICKET-0114). One happening
of one of the world's event types (`event_type`, required since v2.25): its
title and description, its place, how many when its type counts (`quantity`,
1 or more), the session and day it was proposed in (`session_id`,
`batch_id`, E1: the calendar of TICKET-0120 places it from them). Its
participants by role are `event_participant`; who knows it is its fact's
knowledge and scopes (`fact.event_id`, facet `evenement`, its title then its
description): each character taking part holds a `knowledge` row at
`knows`, secret or not as said (X1), and the fact's `fact_default` rows are
its type's scopes made concrete unless the event says its own (W1).

Written only by `writes/events.py` -- from the creator's journal
(`cockpit/crud/events.py`) and from `_apply_mutation`'s `event_creation`, a
model's proposal the creator approved (`event_payloads.py` reads its
payload, typed or not). Never deleted (C3): a retraction empties its scopes.
A model reads only an event whose type enters the chronicle: the MJ of Play
the ones the player knows, the world tick the ones everyone knows (a
`world` scope) -- `event_reads.py`.

v2.25 (BRIEF-0114-D) dropped `type` (a type's `domain` now),
`knowledge_status` (the fact's knowledge and scopes say it, v2.24 converted
it), `has_magic_impact`, `consequences` and `occurred_at` (no reader, no
value), and the table `event_entity` (its rows became `event_participant`
at v2.24).

```sql
CREATE TABLE event (
  id           TEXT PRIMARY KEY,
  world_id     TEXT NOT NULL REFERENCES world(id),
  session_id   TEXT REFERENCES session(id),
  batch_id     TEXT REFERENCES batch(id),
  type_id      TEXT NOT NULL REFERENCES event_type(id),
  title        TEXT NOT NULL,
  description  TEXT,
  location_id  TEXT REFERENCES entity(id),
  quantity     INTEGER CHECK (quantity IS NULL OR quantity >= 1),
  recorded_at  DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_event_world ON event(world_id);
CREATE INDEX idx_event_type ON event(type_id);
```

-----

### `event_type`

One type of event of one world (v2.24, TICKET-0114, BRIEF-0114-A; F1, B1,
N1). « Tuer », « Repérer », « Pacte »: the creator names what can happen in
her world, the vocabulary grows by data, never by code. `domain` is one of
the seven former `event.type` categories (F1). `counts_quantity`: an event
of it carries a quantity (D1). `in_chronicle`: its events enter the
chronicle the models read (Q1). `participants_secret`: by default, its
participants keep it secret (X1, each participant's own knowledge row
says so). Retired, never deleted; retiring is refused while a condition
names it. Its name is no other type's of its world (compared case- and
accent-blind by the writer, case-blind by the index). Written only by
`writes/event_types.py`.

```sql
CREATE TABLE event_type (
  id                   TEXT PRIMARY KEY,
  world_id             TEXT NOT NULL REFERENCES world(id),
  name                 TEXT NOT NULL,
  domain               TEXT NOT NULL DEFAULT 'other'
                         CHECK (domain IN ('political','magical','criminal','military','social','mystery','other')),
  counts_quantity      BOOLEAN NOT NULL DEFAULT 0,
  in_chronicle         BOOLEAN NOT NULL DEFAULT 1,
  participants_secret  BOOLEAN NOT NULL DEFAULT 0,
  status               TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','retired')),
  created_at           DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at           DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX idx_event_type_name ON event_type(world_id, name COLLATE NOCASE);
```

-----

### `event_type_role`

The roles of an event type (C1), in `position` order -- « tueur »,
« victime ». `accepts_sorte`: a sorte may fill it (D1). A role dropped from
the type is retired, never deleted, and refused while an event or a
condition names it.

```sql
CREATE TABLE event_type_role (
  id             TEXT PRIMARY KEY,
  world_id       TEXT NOT NULL REFERENCES world(id),
  type_id        TEXT NOT NULL REFERENCES event_type(id),
  name           TEXT NOT NULL,
  position       INTEGER NOT NULL DEFAULT 0,
  accepts_sorte  BOOLEAN NOT NULL DEFAULT 0,
  status         TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','retired'))
);
CREATE UNIQUE INDEX idx_event_type_role_name ON event_type_role(type_id, name COLLATE NOCASE);
```

-----

### `event_type_role_type`

The entity types a role accepts (C1; the `attribute_definition_type`
shape): a built-in type or a runtime type's slug. Replaced whole by the
writer, which refuses to drop a type a participant holds.

```sql
CREATE TABLE event_type_role_type (
  id           TEXT PRIMARY KEY,
  world_id     TEXT NOT NULL REFERENCES world(id),
  role_id      TEXT NOT NULL REFERENCES event_type_role(id),
  entity_type  TEXT NOT NULL
);
CREATE UNIQUE INDEX idx_event_type_role_type_unique ON event_type_role_type(role_id, entity_type);
```

-----

### `event_type_scope`

Who learns an event of the type (K-a, W1), besides its participants: its
place (`location`, learned on visiting it), everyone (`world`), the
acquaintances of a role's entity (`rencontre`), the faction a role names
(`faction`) -- each at a knowledge `level`. No row: the participants only.
When an event is written, each row becomes a `fact_default` on its fact,
which the event may change.

```sql
CREATE TABLE event_type_scope (
  id          TEXT PRIMARY KEY,
  world_id    TEXT NOT NULL REFERENCES world(id),
  type_id     TEXT NOT NULL REFERENCES event_type(id),
  scope_kind  TEXT NOT NULL CHECK (scope_kind IN ('location','world','rencontre','faction')),
  role_id     TEXT REFERENCES event_type_role(id),
  level       TEXT NOT NULL DEFAULT 'knows'
                CHECK (level IN ('unaware','rumor','suspicious','partial','knows','fully_understands')),
  CHECK ((scope_kind IN ('rencontre','faction')) = (role_id IS NOT NULL))
);
CREATE INDEX idx_event_type_scope_type ON event_type_scope(type_id);
```

-----

### `event_sorte`

An anonymous kind of a world (D1) -- « loup », « bandit » -- that fills a
role accepting sortes, with the event's quantity: no wolf needs to be an
entity to be counted. Retired, never deleted; retiring is refused while a
condition names it.

```sql
CREATE TABLE event_sorte (
  id          TEXT PRIMARY KEY,
  world_id    TEXT NOT NULL REFERENCES world(id),
  name        TEXT NOT NULL,
  status      TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','retired')),
  created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX idx_event_sorte_name ON event_sorte(world_id, name COLLATE NOCASE);
```

-----

### `event_participant`

Who took part in one event, in which role (V1): an entity or a sorte,
exactly one. It replaced `event_entity` (v1.79-v2.24, dropped at v2.25).
Written only by
`writes/events.py`.

```sql
CREATE TABLE event_participant (
  id         TEXT PRIMARY KEY,
  world_id   TEXT NOT NULL REFERENCES world(id),
  event_id   TEXT NOT NULL REFERENCES event(id),
  role_id    TEXT NOT NULL REFERENCES event_type_role(id),
  entity_id  TEXT REFERENCES entity(id),
  sorte_id   TEXT REFERENCES event_sorte(id),
  position   INTEGER NOT NULL DEFAULT 0,
  CHECK ((entity_id IS NOT NULL) + (sorte_id IS NOT NULL) = 1)
);
CREATE INDEX idx_event_participant_event ON event_participant(event_id, position);
CREATE INDEX idx_event_participant_entity ON event_participant(entity_id);
CREATE UNIQUE INDEX idx_event_participant_unique_entity
  ON event_participant(event_id, role_id, entity_id) WHERE entity_id IS NOT NULL;
CREATE UNIQUE INDEX idx_event_participant_unique_sorte
  ON event_participant(event_id, role_id, sorte_id) WHERE sorte_id IS NOT NULL;
```

-----

### `event_type_effect`

What an event of the type does to the state of the world (M-c, schema
v2.26, TICKET-0119): the entity in `role_id` takes, for the state
`definition_id` (one of the world's) or `system_key` (`sys:vital_status`,
`sys:status` -- E1; `Magie` stays the creator's), exactly one value:
`choice_id` (a definition's choice), `system_value` (a system state's stored
value), `integer_value` (set, or added when `mode` is `add`, D3), or the
entity of the role `value_role_id` (« Occupé par = l'Usurpateur »). Which
value fits the state's kind is `writes/event_types.py`'s rule. An effect only
PRE-FILLS the changes of an event's proposal, which the creator keeps, edits
or drops; nothing holds it, so a type's effects are replaced whole. A
definition an effect names is not retired, its kind does not change, and a
choice it names stays (`writes/attributes.py`).

```sql
CREATE TABLE event_type_effect (
  id             TEXT PRIMARY KEY,
  world_id       TEXT NOT NULL REFERENCES world(id),
  type_id        TEXT NOT NULL REFERENCES event_type(id),
  role_id        TEXT NOT NULL REFERENCES event_type_role(id),
  definition_id  TEXT REFERENCES attribute_definition(id),
  system_key     TEXT,
  mode           TEXT NOT NULL DEFAULT 'set' CHECK (mode IN ('set','add')),
  choice_id      TEXT REFERENCES attribute_choice(id),
  system_value   TEXT,
  integer_value  INTEGER,
  value_role_id  TEXT REFERENCES event_type_role(id),
  position       INTEGER NOT NULL DEFAULT 0,
  CHECK ((definition_id IS NOT NULL) + (system_key IS NOT NULL) = 1),
  CHECK ((choice_id IS NOT NULL) + (system_value IS NOT NULL) + (integer_value IS NOT NULL)
         + (value_role_id IS NOT NULL) = 1),
  CHECK (mode = 'set' OR integer_value IS NOT NULL)
);
CREATE INDEX idx_event_type_effect_type ON event_type_effect(type_id, position);
CREATE INDEX idx_event_type_effect_definition ON event_type_effect(definition_id);
```

-----

### `artifact`

Magical or historically significant objects.

```sql
CREATE TABLE artifact (
  id                TEXT PRIMARY KEY REFERENCES entity(id),
  owner_id          TEXT REFERENCES entity(id),
  location_id       TEXT REFERENCES entity(id),
  origin            TEXT,
  known_properties  JSON,           -- what it does (or what people think it does)
  actual_behavior   JSON,           -- creator-only
  status            TEXT DEFAULT 'unknown',
                    -- unknown | studied | understood | active | dormant | destroyed
  magic_link        TEXT            -- relationship to magic (if applicable)
);
```

-----

### `item`

A KIND of object (schema v1.18; a kind since v2.18, TICKET-0109,
BRIEF-0109-A, A1) -- « Fourrure de loup », « Dague ». Extension of entity
for type `item`. Who holds how many of it is `item_holding`; the kind
carries its condition and its indicative `value` (units of the quest
economy, never a price). `owner_id`, `location_id`, `equipped` and their
CHECK were dropped at v2.18. `artifact` stays reserved for the unique,
magical or historic object.

```sql
CREATE TABLE item (
  id         TEXT PRIMARY KEY REFERENCES entity(id),
  condition  TEXT NOT NULL DEFAULT 'intact',
  value      INTEGER NOT NULL DEFAULT 1 CHECK (value >= 0)
);
```

-----

### `item_holding`

Who holds how many of an item (v2.18, A1). The holder is any entity of the
world: a character, a faction, or a location (an object lying somewhere is
held by that place; a zone never receives one -- `require_visitable`). One
row per (item, holder); a row at 0 is kept, never deleted, and reads as
absent. Written only by `writes.write_holding`, which appends the previous
quantity to `change_history`. Read by the MJ's inventory line, the Play
possession check (held at least once), the sheets' « Objets » panel and the
zone promotion (a place's holdings move to its first child).

```sql
CREATE TABLE item_holding (
  id                TEXT PRIMARY KEY,
  world_id          TEXT NOT NULL REFERENCES world(id),
  item_id           TEXT NOT NULL REFERENCES item(id),
  holder_entity_id  TEXT NOT NULL REFERENCES entity(id),
  quantity          INTEGER NOT NULL DEFAULT 0 CHECK (quantity >= 0),
  updated_at        DATETIME DEFAULT CURRENT_TIMESTAMP,
  change_history    JSON NOT NULL DEFAULT '[]'
);
CREATE UNIQUE INDEX idx_item_holding_pair ON item_holding(item_id, holder_entity_id);
CREATE INDEX idx_item_holding_holder ON item_holding(holder_entity_id);
```

-----

### `skill_system`

World-authored body of skill rules — magic, technology, ritual, ... (schema
v2.01, TICKET-0084). One row = one named body of rules for one world. No
`status`, `roll_spec`, or any mechanical column: a world without magic
simply owns no row of this table.

```sql
CREATE TABLE skill_system (
  id           TEXT PRIMARY KEY,
  world_id     TEXT NOT NULL REFERENCES world(id),
  name         TEXT NOT NULL,
  description  TEXT,                   -- rendered as the group subtitle (F2)
  points_to_rank_1  INTEGER,           -- points to reach rank n, for every skill
  points_to_rank_2  INTEGER,           -- of this system (v2.15); NULL = the
  points_to_rank_3  INTEGER,           -- world's default (skill_rank)
  points_to_rank_4  INTEGER,
  points_to_rank_5  INTEGER,
  trial_to_rank_1  BOOLEAN,            -- reaching rank n asks a trial (v2.29); NULL = inherited
  trial_to_rank_2  BOOLEAN,
  trial_to_rank_3  BOOLEAN,
  trial_to_rank_4  BOOLEAN,
  trial_to_rank_5  BOOLEAN,
  visible_at_creation     BOOLEAN,     -- creation (v2.32): NULL = inherited
  max_rank_at_creation    INTEGER,
  cap_raised_at_creation  INTEGER,
  cap_held_at_creation    INTEGER,
  created_at   DATETIME DEFAULT CURRENT_TIMESTAMP,
  updated_at   DATETIME DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT ck_skill_system_rank_points CHECK (
    (points_to_rank_1 IS NULL OR points_to_rank_1 >= 1) AND (points_to_rank_2 IS NULL OR points_to_rank_2 >= 1)
    AND (points_to_rank_3 IS NULL OR points_to_rank_3 >= 1) AND (points_to_rank_4 IS NULL OR points_to_rank_4 >= 1)
    AND (points_to_rank_5 IS NULL OR points_to_rank_5 >= 1))
);
CREATE UNIQUE INDEX idx_skill_system_world_name
  ON skill_system(world_id, name);
CREATE INDEX idx_skill_system_world ON skill_system(world_id);
```

-- NOTE: written only from creator CRUD (`POST`/`PUT`/`DELETE
-- /api/skill-systems`, `cockpit/crud/skills.py`) — never by a migration.
-- `DELETE` is fail-closed: it refuses while any `skill_definition` still
-- carries this row's id, unlike `DELETE /skill-definitions` which deletes
-- its dependents.

-----

### `skill_definition`

World-scoped custom skill catalogue (schema v1.63, BRIEF-55). One row = one
custom skill definition for one world; each specialises exactly one of the
four base domains (decision A1). Names only this round — `description` is
authored in chantier 2 and read by no consumer yet.

```sql
CREATE TABLE skill_definition (
  id           TEXT PRIMARY KEY,
  world_id     TEXT NOT NULL REFERENCES world(id),
  name         TEXT NOT NULL,
  base_domain  TEXT NOT NULL,          -- specialises exactly one base domain
               CHECK (base_domain IN ('physical','agility','perception','composure')),
  system_id    TEXT REFERENCES skill_system(id) ON DELETE RESTRICT,
  description  TEXT,                   -- prose; authored in chantier 2, NOT
                                       -- read by any consumer this round
  points_to_rank_1  INTEGER,           -- points to reach rank n for this skill
  points_to_rank_2  INTEGER,           -- (v2.15); NULL = its system's value,
  points_to_rank_3  INTEGER,           -- then the world's (skill_rank)
  points_to_rank_4  INTEGER,
  points_to_rank_5  INTEGER,
  trial_to_rank_1  BOOLEAN,            -- reaching rank n asks a trial (v2.29); NULL = inherited
  trial_to_rank_2  BOOLEAN,
  trial_to_rank_3  BOOLEAN,
  trial_to_rank_4  BOOLEAN,
  trial_to_rank_5  BOOLEAN,
  visible_at_creation   BOOLEAN,       -- creation (v2.32): NULL = inherited
  max_rank_at_creation  INTEGER,
  requires_master   BOOLEAN NOT NULL DEFAULT 0,  -- learned only from a master (v2.16)
  created_at   DATETIME DEFAULT CURRENT_TIMESTAMP,
  updated_at   DATETIME DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT ck_skill_definition_rank_points CHECK (
    (points_to_rank_1 IS NULL OR points_to_rank_1 >= 1) AND (points_to_rank_2 IS NULL OR points_to_rank_2 >= 1)
    AND (points_to_rank_3 IS NULL OR points_to_rank_3 >= 1) AND (points_to_rank_4 IS NULL OR points_to_rank_4 >= 1)
    AND (points_to_rank_5 IS NULL OR points_to_rank_5 >= 1))
);
CREATE UNIQUE INDEX idx_skill_definition_world_name
  ON skill_definition(world_id, name);
CREATE INDEX idx_skill_definition_world ON skill_definition(world_id);
CREATE INDEX idx_skill_definition_system ON skill_definition(system_id);
```

-- NOTE: `UNIQUE(world_id, name)` is the structural guard that makes a name a
-- stable per-world identifier for the MJ-narration vocabulary and the
-- arbiter's candidate list. `base_domain`'s CHECK references the canonical
-- list `BASE_SKILL_DOMAINS` (`models.py`) — the single source of truth for
-- the four base domains (decision 3).

-- system_id: the body of rules this skill belongs to (v2.01, TICKET-0084).
-- NULL = unaffiliated. A world where magic does not exist simply owns no
-- magic skill_system row, and therefore no magic skill_definition rows --
-- existence is row presence, never a flag. This column is an axis ORTHOGONAL
-- to base_domain: it does not add a domain, and the standing guard (domains
-- are strictly physical/sensory, social abilities are NEVER skill domains)
-- is unamended by it.

-----

### `skill`

The player character's skill sheet (schema v1.22) — physical/sensory domains
with a rank, the points earned within it (v2.15, replacing `tier`) and full
change history. `skill_definition_id` added
schema v1.63 distinguishes a base-domain row (NULL) from a custom-skill row
(set).

```sql
CREATE TABLE skill (
  id                    TEXT PRIMARY KEY,
  character_id          TEXT NOT NULL REFERENCES entity(id),
  domain                TEXT NOT NULL,
                        -- physical | agility | perception | composure
  rank                  INTEGER NOT NULL DEFAULT 1 CHECK (rank BETWEEN 0 AND 5),
                        -- 0 Inexpérimenté | 1 Initié | 2 Apprenti |
                        -- 3 Confirmé | 4 Expert | 5 Maître (names: skill_rank);
                        -- 2d6 modifier = skill_ranks.RANK_MODIFIERS[rank]
                        -- (-1, 0, +1, +2, +2, +3) -- v2.15, replaces tier
  xp                    INTEGER NOT NULL DEFAULT 0 CHECK (xp >= 0),
                        -- points earned within the current rank (U2)
  change_history        JSON DEFAULT '[]',  -- archived previous states, same
                                             -- pattern as relation.change_history
  skill_definition_id    TEXT REFERENCES skill_definition(id) ON DELETE RESTRICT,
                        -- NULL for the four base-domain rows; set for a
                        -- custom-skill row. `domain` always carries the
                        -- definition's base_domain (so bands/display/CHECK
                        -- keep working); the display name is read by join
                        -- to skill_definition.name, never copied onto this
                        -- row — rename-safe by construction. ON DELETE
                        -- RESTRICT is a structural floor only (chantier 2
                        -- owns the real delete/cascade UX).
  taught_by_id          TEXT REFERENCES entity(id),
                        -- the master who taught it (v2.16); NULL when
                        -- seeded or granted without a master
  created_at            DATETIME DEFAULT CURRENT_TIMESTAMP,
  updated_at            DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_skill_character ON skill(character_id);
```

-- NOTE: a player character holds the four base rows and one row per
-- skill definition that does not require a master; a row for a
-- requires_master definition exists only once taught (v2.16). An NPC holds
-- only the rows the creator gives it; a base domain it has no row for
-- reads Initié (+0) (skill_access.py). Domains are strictly physical/sensory: social
-- abilities (persuasion, deception, charm) are NEVER skill domains — they
-- belong to the free-dialogue layer and the relation graph. This is a
-- standing design guard, not a deferral.


-----

### `skill_rank`

A world's rank ladder (schema v2.15, TICKET-0106): the name the world gives
each of the six ranks and the default points a skill needs to leave it.
At most one row per (world, rank); a missing row reads the engine default
(`skill_ranks.DEFAULT_RANK_LABELS`, `DEFAULT_POINTS_TO_NEXT`: 5, 10, 20, 40,
80). A skill system's or a skill definition's `points_to_rank_<n>` overrides
it, the most specific value winning. `trial_to_next` (v2.29, TICKET-0116)
says that leaving the rank asks a trial; a skill system's or definition's
`trial_to_rank_<n>` overrides it, the most specific value winning, and a
world asks no trial by default.

```sql
CREATE TABLE skill_rank (
  id              TEXT PRIMARY KEY,
  world_id        TEXT NOT NULL REFERENCES world(id),
  rank            INTEGER NOT NULL CHECK (rank BETWEEN 0 AND 5),
  label           TEXT NOT NULL,
  points_to_next  INTEGER,              -- NULL only for rank 5
  trial_to_next   BOOLEAN NOT NULL DEFAULT 0,  -- leaving this rank asks a trial (v2.29)
  updated_at      DATETIME DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT ck_skill_rank_points CHECK (
    (rank = 5 AND points_to_next IS NULL) OR (rank < 5 AND points_to_next >= 1))
);
CREATE UNIQUE INDEX idx_skill_rank_world_rank ON skill_rank(world_id, rank);
```

-- NOTE: curated config, no change_history; written only by
-- `writes.upsert_skill_rank` (creator CRUD), read by
-- `skill_ranks.world_ladder`, which never writes on read.
-----

### `creation_rules`

A world's character creation rules (schema v2.32, TICKET-0126,
BRIEF-0126-B, J1'): the `pool` of points a player spends, the cost to reach
each rank (`cost_to_rank_1..5`), a cap on how many skills may sit at each
rank (`cap_at_rank_0` for Inexpérimenté, `cap_at_rank_2..5` for Apprenti to
Maître; NULL = no cap), the highest rank a new character may hold
(`max_rank`), how many skills that require a master it may hold
(`max_master_skills`), and whether skills are visible at creation by
default (`skills_visible`). One row per world; a missing row is every
default. A skill system's `visible_at_creation`, `max_rank_at_creation`,
`cap_raised_at_creation`, `cap_held_at_creation` and a skill definition's
`visible_at_creation`, `max_rank_at_creation` override them, NULL
inheriting: the definition, then its system, then this row.

```sql
CREATE TABLE creation_rules (
  id                 TEXT PRIMARY KEY NOT NULL,
  world_id           TEXT NOT NULL REFERENCES world(id),
  pool               INTEGER NOT NULL DEFAULT 6,
  cost_to_rank_1     INTEGER NOT NULL DEFAULT 1,
  cost_to_rank_2     INTEGER NOT NULL DEFAULT 1,
  cost_to_rank_3     INTEGER NOT NULL DEFAULT 2,
  cost_to_rank_4     INTEGER NOT NULL DEFAULT 3,
  cost_to_rank_5     INTEGER NOT NULL DEFAULT 4,
  cap_at_rank_0      INTEGER DEFAULT 2,   -- NULL = no cap
  cap_at_rank_2      INTEGER,
  cap_at_rank_3      INTEGER,
  cap_at_rank_4      INTEGER,
  cap_at_rank_5      INTEGER,
  max_rank           INTEGER NOT NULL DEFAULT 5,
  max_master_skills  INTEGER NOT NULL DEFAULT 1,
  skills_visible     BOOLEAN NOT NULL DEFAULT 1,
  updated_at         DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT ck_creation_rules_values CHECK (
    pool >= 0 AND max_rank BETWEEN 1 AND 5 AND max_master_skills >= 0
    AND cost_to_rank_1 >= 0 AND cost_to_rank_2 >= 0 AND cost_to_rank_3 >= 0
    AND cost_to_rank_4 >= 0 AND cost_to_rank_5 >= 0
    AND (cap_at_rank_0 IS NULL OR cap_at_rank_0 >= 0) AND (cap_at_rank_2 IS NULL OR cap_at_rank_2 >= 0)
    AND (cap_at_rank_3 IS NULL OR cap_at_rank_3 >= 0) AND (cap_at_rank_4 IS NULL OR cap_at_rank_4 >= 0)
    AND (cap_at_rank_5 IS NULL OR cap_at_rank_5 >= 0))
);
CREATE UNIQUE INDEX idx_creation_rules_world ON creation_rules(world_id);
```

-- NOTE: One row per world; a missing row is every default. A cap of NULL
-- is no cap. Curated config, no change_history; written only by
-- `writes.creation_rules.write_creation_rules`, read only by
-- `creation_rules.py`, which never writes on read.
-----

### `discoverable_detail`

Pre-seeded hidden content per location, revealed by explicit perception
searches (schema v1.26, BRIEF-13). `ambient` rows additionally form
**signpost clusters** with grouped `hidden` content, read by the code-side
silence predicate on location entry (schema v1.30, BRIEF-17).

```sql
CREATE TABLE discoverable_detail (
  id                  TEXT PRIMARY KEY,
  world_id            TEXT NOT NULL REFERENCES world(id),
  location_id         TEXT NOT NULL REFERENCES entity(id),
  subject             TEXT NOT NULL,   -- short tag, e.g. "lettre_innommee"
  content             TEXT NOT NULL,   -- what the player learns on discovery
  access_level        TEXT NOT NULL DEFAULT 'hidden',
                      -- ambient | hidden
                      -- ambient : revealed passively on location entry, no
                      --           roll. ACTIVE since v1.30 — read by the
                      --           code-side silence predicate
                      --           (`active_signposts`), never by an assembler.
                      -- hidden  : requires an explicit search + a successful
                      --           perception roll to reveal
  discovery_threshold INTEGER NOT NULL DEFAULT 0 CHECK (discovery_threshold BETWEEN 0 AND 12),
                      -- ACTIVE (N1): the minimum 2d6+modifier roll total
                      -- required to reveal. Applied as a candidate filter on
                      -- explicit perception searches in _stream(): a detail
                      -- is selectable only when discovery_threshold <= roll
                      -- total. The gate runs only on partial/success
                      -- (total >= 7), so 0-6 all mean "any successful
                      -- search"; 7-12 carve out harder finds up to a
                      -- near-max roll. All candidates above threshold ->
                      -- no row -> [FOUILLE INFRUCTUEUSE] (no leak). Same
                      -- philosophy as knowledge.share_threshold.
  discovered          BOOLEAN NOT NULL DEFAULT FALSE,
                      -- flips TRUE when a discovery new_knowledge mutation for
                      -- this detail is APPLIED (creator-approved), not at
                      -- propose time. Ambient rows never flip this (they are
                      -- never "discovered" — their visibility is the cluster
                      -- predicate below).
  fact_id             TEXT REFERENCES fact(id),
                      -- v2.09 (TICKET-0097, BRIEF-0097-A): the fact an
                      -- approved discovery of this detail attaches the
                      -- player's knowledge to. NULL until the first approved
                      -- discovery creates it (content = this row's content).
  signpost_group      TEXT,
                      -- NULL = no cluster. Clusters one `ambient` panel row
                      -- with N `hidden` content rows that carry the SAME
                      -- signpost_group value (schema v1.30, BRIEF-17, D1: one
                      -- signpost groups N contents, each content in exactly
                      -- one group — no N↔N).
  created_at          DATETIME DEFAULT CURRENT_TIMESTAMP,
  updated_at          DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_discoverable_location ON discoverable_detail(location_id);
CREATE INDEX idx_discoverable_world ON discoverable_detail(world_id);
CREATE INDEX idx_discoverable_signpost_group ON discoverable_detail(signpost_group);
```

-- NOTE (narrowed in v1.30 — see world-engine-schema-changelog.md): this table is NEVER read by any
-- context assembler (assemble_mj_context, assemble_npc_context, or any
-- prompt-building path). `hidden` content remains fully excluded from every
-- assembler; it reaches a model only via the explicit post-selection
-- injection in _stream() on a partial/success perception search. `ambient`
-- content is the one consciously narrowed exception: it is read, but only by
-- a pure code predicate (`active_signposts`, context.py) that runs BEFORE any
-- assembler and returns ONLY surviving ambient `content` strings — never a
-- `subject` or `signpost_group`, never through `assemble_mj_context` itself.

-----

### `user`

System accounts (creator + players).

```sql
CREATE TABLE user (
  id            TEXT PRIMARY KEY,
  name          TEXT NOT NULL,
  email         TEXT UNIQUE,
  role          TEXT NOT NULL DEFAULT 'player',
                -- creator | game_master | player
  created_at    DATETIME DEFAULT CURRENT_TIMESTAMP,
  is_active     BOOLEAN DEFAULT TRUE
);
-- NOTE on role toggle: a creator account may act in player mode for testing.
-- Injected context depends on the ACTIVE ROLE, not the account: in player mode
-- the app injects only what the player character is meant to know — secrets are
-- hidden from view. This is the same mechanism multiplayer reuses later.
```

-----

### `schema_meta`

Static-plane schema version (C2 two-plane governance, schema v1.86,
TICKET-0044). Singleton row (`CHECK (id = 1)`) recording the DB's applied
static schema version. Migration-only infra, never canon — the ONLY writer
is `scripts/migrate_v1_86_schema_meta.py` (plus `scripts/init_db.py`'s
virgin-head seed). Read by the cockpit's fail-closed boot guard
(`cockpit/app.py`) against `schema_version.EXPECTED_STATIC_SCHEMA_VERSION`;
app startup refuses when the row is absent or the version disagrees. This
is the STATIC plane only — the per-world runtime-type manifest
(`entity_type`, plane 2) is a separate concern and never writes here.

```sql
CREATE TABLE schema_meta (
  id             INTEGER PRIMARY KEY CHECK (id = 1),
  static_version TEXT NOT NULL,
  updated_at     DATETIME DEFAULT CURRENT_TIMESTAMP
);
```

-----

### `prompt_template`

Head/identity row — accessible and editable by the creator. Text lives
exclusively in `prompt_version` (schema v1.68, TICKET-0011); "current" =
`MAX(version_number)` for the head, no pointer column.

```sql
CREATE TABLE prompt_template (
  id               TEXT PRIMARY KEY,
  world_id         TEXT REFERENCES world(id),
  name             TEXT NOT NULL,
  usage            TEXT NOT NULL,
                   -- pass_play_analysis | lore_coherence | event_generation |
                   -- player_narration | session_summary | npc_dialogue |
                   -- conversation_analysis | mj_interpretation |
                   -- overhearing_classification | mj_arbitration |
                   -- mj_establishment | entity_generation | region_manifest |
                   -- mj_gathering | mj_speaker_selection | mj_initiative |
                   -- npc_initiative_act | observation_intent |
                   -- world_generation | player_generation |
                   -- skill_catalogue | other
  destination      TEXT DEFAULT 'local',
                   -- local | claude_api | both
  model            TEXT,            -- NULL = code decides (default_model);
                   -- non-NULL = creator override, consumed by
                   -- prompt_registry.effective_model (BRIEF-0008-a, v1.67)
  is_active        BOOLEAN DEFAULT TRUE,
  notes            TEXT,
  updated_at       DATETIME DEFAULT CURRENT_TIMESTAMP
);
```

-----

### `prompt_variable`

Declared template variables (schema v1.79, TICKET-0025, BRIEF-0025-c —
replaces `prompt_template.variables` JSON). One row per declared name.
Read by `writes.write_prompt_version`'s C1 fail-closed placeholder
validation (every `{identifier}` in the template text must be declared
here). Curated config: no `change_history`.

```sql
CREATE TABLE prompt_variable (
  id                 TEXT PRIMARY KEY,
  prompt_template_id TEXT NOT NULL REFERENCES prompt_template(id),
  name               TEXT NOT NULL
);
CREATE UNIQUE INDEX idx_prompt_variable_unique
  ON prompt_variable(prompt_template_id, name);
```

-----

### `prompt_version`

Append-only prompt text history (schema v1.68, TICKET-0011). No UPDATE, no
DELETE, ever. The sole read path is `prompt_store.current_prompt`/
`get_version`/`list_versions`; the sole write path is
`writes.write_prompt_version`.

```sql
CREATE TABLE prompt_version (
  id                  TEXT PRIMARY KEY,
  prompt_template_id  TEXT NOT NULL REFERENCES prompt_template(id),
  version_number      INTEGER NOT NULL,
  system_prompt       TEXT NOT NULL,
  user_template       TEXT NOT NULL,   -- user message template (with variables)
  note                TEXT,            -- optional creator note; restore autofills
  created_at          DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX idx_prompt_version_head_number
  ON prompt_version(prompt_template_id, version_number);
CREATE INDEX idx_prompt_version_head ON prompt_version(prompt_template_id);
```

-----

### `visit`

Player location entries, append-only (schema v1.71, TICKET-0016/BRIEF-0016-a).
Anchors the player's last entry per location so `enter_scene` can compute a
return-visit delta (NPCs arrived/departed, public events since). No UPDATE,
no DELETE, ever — a correction is impossible by construction (there is
nothing to correct; a row is a snapshot in time). Born empty on migration —
no backfill, every location counts as a first visit once. NOT a canon table
(`canon_write_policy.txt`) — written directly from `enter_scene`, same
bookkeeping status as `gathering`/`gathering_member`.

```sql
CREATE TABLE visit (
  id                TEXT PRIMARY KEY,
  world_id          TEXT NOT NULL REFERENCES world(id),
  player_id         TEXT NOT NULL REFERENCES entity(id),
  location_id       TEXT NOT NULL REFERENCES entity(id),
  entered_at        DATETIME DEFAULT CURRENT_TIMESTAMP,
  present_npc_ids   JSON   -- public NPC ids present at the moment of entry
);
CREATE INDEX idx_visit_player_location ON visit(player_id, location_id, entered_at);
```

-----

### `rencontre`

Encounter registry (schema v2.05, TICKET-0091, BRIEF-0091-A): one row per
UNORDERED entity pair that has met — `entity_lo_id` < `entity_hi_id`,
compared as strings; the earliest known encounter wins. Derived from play
traces (visit, gathering, conversation) and authored state (schedule,
relation), never edited by hand, never deleted. `last_at` (schema v2.14,
TICKET-0105) is the pair's last contact: set to `first_at` on creation and
moved forward by every later encounter except a `relation` one -- the only
column ever updated, only by `encounters.py`. Nullable in SQL (SQLite adds
no NOT NULL column without a constant default); the v2.14 migration dated
every existing row with its own time. NOT a canon
table (`canon_write_policy.txt`) — non-canon bookkeeping like `visit`, with
one writer (`encounters.py`). Read by the `rencontre` scope of
`fact_default`. `source` in `ENCOUNTER_SOURCES` (`models/ephemeral.py`):
`visit`, `gathering`, `conversation`, `schedule`, `relation`, `pc_creation`
(an approved character's backstory people, v2.33, TICKET-0129; a tuple, no
CHECK); `source_ref` is the id of that row.

```sql
CREATE TABLE rencontre (
  id                TEXT PRIMARY KEY,
  world_id          TEXT NOT NULL REFERENCES world(id),
  entity_lo_id      TEXT NOT NULL REFERENCES entity(id),
  entity_hi_id      TEXT NOT NULL REFERENCES entity(id),
  first_at          DATETIME NOT NULL,
  source            TEXT NOT NULL,
  source_ref        TEXT,
  last_at           DATETIME          -- last contact (v2.14); filled by every writer
);
CREATE UNIQUE INDEX idx_rencontre_pair ON rencontre(entity_lo_id, entity_hi_id);
CREATE INDEX idx_rencontre_hi ON rencontre(entity_hi_id);
```

-----

### `passage`

Place registry (schema v2.14, TICKET-0105, BRIEF-0105-A): one row per
(character, location) pair; `last_at` is the last moment the character was
there -- entering it, leaving it, or a schedule naming it. Written only by
`passages.py`, from every placement write, never deleted except by the world
cascade. NOT a canon table -- non-canon bookkeeping like `visit` and
`rencontre`. Read by the `location` tier of `knowledge_resolve.py`: a
`location` default is known to whoever was in its place, or in a place
inside it, after the default was written.

```sql
CREATE TABLE passage (
  id                TEXT PRIMARY KEY,
  world_id          TEXT NOT NULL REFERENCES world(id),
  entity_id         TEXT NOT NULL REFERENCES entity(id),
  location_id       TEXT NOT NULL REFERENCES entity(id),
  last_at           DATETIME NOT NULL
);
CREATE UNIQUE INDEX idx_passage_entity_location ON passage(entity_id, location_id);
CREATE INDEX idx_passage_location ON passage(location_id);
```

-----

### `unresolved_mention`

Name-resolution worklist (schema v2.05, TICKET-0091, BRIEF-0091-A): a name
written into canon prose that the server could not bind to exactly one
entity. Exactly one of `fact_id`, `knowledge_id` is set (guarded by the
writer, `writes/mentions.py`). `reason` is `ambigu` or `inconnu`.
`resolved_at` set with a `resolved_entity_id` = resolved; `resolved_at` set
with a NULL `resolved_entity_id` = dismissed. NOT a canon table; no JSON
column.

```sql
CREATE TABLE unresolved_mention (
  id                  TEXT PRIMARY KEY,
  world_id            TEXT NOT NULL REFERENCES world(id),
  fact_id             TEXT REFERENCES fact(id),
  knowledge_id        TEXT REFERENCES knowledge(id),
  surface             TEXT NOT NULL,
  reason              TEXT NOT NULL,   -- 'ambigu' | 'inconnu'
  category            TEXT,
  created_at          DATETIME DEFAULT CURRENT_TIMESTAMP,
  resolved_at         DATETIME,
  resolved_entity_id  TEXT REFERENCES entity(id)
);
CREATE INDEX idx_unresolved_mention_world_open ON unresolved_mention(world_id, resolved_at);
```

-----

### `agenda`

Structured intrigue (schema v1.72, TICKET-0018/BRIEF-0018-a; owner unlock
schema v1.73, TICKET-0020/BRIEF-0020-a; `paused` schema v1.95, TICKET-0077/
BRIEF-0077-a). `owner_entity_id` is FK-shaped for A2 (location owners stay
rejected) but `write_agenda` enforces an ACTIVE owner of type `faction` OR
`character` — the write helper, not the column, carries the constraint.
Factions keep unlimited concurrent agendas; a `character` owner may hold AT
MOST ONE active agenda at a time (the one-active-personal-agenda invariant),
now enforced at BOTH canon-write sites that can produce an `active` agenda —
`write_agenda` at creation and `write_agenda_status` at transition. A
`character` owner may additionally hold any number of `paused` agendas — a
day plan set aside and resumable later, never terminal, deliberately absent
from `_AGENDA_GOAL_CASCADE_MAP` so parking never cascades onto a linked
`npc_goal`. The tick's faction-scoped scope-event call reads active agendas
via `AGENDA EN COURS` and proposes `agenda_step_change`/`agenda_creation`,
reviewed like any other `proposed_mutation`; the creator authors/edits
agendas directly (first dedicated non-entity CRUD surface,
`/api/agendas`). Per-NPC tick readers for character-owned agendas are
BRIEF-0020-b.

```sql
CREATE TABLE agenda (
  id                TEXT PRIMARY KEY,
  world_id          TEXT NOT NULL REFERENCES world(id),
  owner_entity_id   TEXT NOT NULL REFERENCES entity(id),
  title             TEXT NOT NULL,
  status            TEXT NOT NULL DEFAULT 'active'
                      CHECK (status IN ('active','paused','completed','failed','abandoned')),
  created_at        DATETIME DEFAULT CURRENT_TIMESTAMP,
  updated_at        DATETIME DEFAULT CURRENT_TIMESTAMP,
  change_history    JSON DEFAULT '[]'  -- archived previous states, mirror of
                      --                 npc_goal.change_history
);
CREATE INDEX idx_agenda_owner_status ON agenda(owner_entity_id, status);
```

-----

### `agenda_step`

Ordered step of an `agenda`, schema v1.72, TICKET-0018/BRIEF-0018-a. The
model never addresses a step directly — it names the agenda by TITLE; the
active step is always derived in code (this table's partial unique index
guarantees at most one). `started_at` (v2.24, TICKET-0114, F1): when the
step became active, the « depuis le début de l'étape » window of an `event`
leaf; NULL on a step activated before v2.24, whose quest's `accepted_at`
stands in. Advancement (`complete` -> next step active / agenda
completed; `fail` -> whole agenda failed) is CODE, at apply.

`cost`/`domain` (schema v1.94, TICKET-0075, BRIEF-0075-b): day-plan budget
metadata. NULL for every pre-v1.94 (NPC) step — no backfill; populated only
by the day-plan chain. `cost` = day-budget slots consumed (1-4); `domain` =
the `resolve_physical` domain, or NULL when the step needs no roll. No
location column here or ever (the positional wall,
BRIEF-0074-a-amendment-1) — a `location_reachable` leaf of its `condition`
(v2.20) carries a location on the CONDITION, never on the step.

```sql
CREATE TABLE agenda_step (
  id                TEXT PRIMARY KEY,
  agenda_id         TEXT NOT NULL REFERENCES agenda(id),
  step_order        INTEGER NOT NULL,
  objective         TEXT NOT NULL,
  status            TEXT NOT NULL DEFAULT 'pending'
                      CHECK (status IN ('pending','active','completed','failed')),
  outcome           TEXT,
  visibility_trace  TEXT,
  cost              INTEGER CHECK (cost IS NULL OR cost BETWEEN 1 AND 4),
  domain            TEXT,
  created_at        DATETIME DEFAULT CURRENT_TIMESTAMP,
  updated_at        DATETIME DEFAULT CURRENT_TIMESTAMP,
  change_history    JSON DEFAULT '[]',
  started_at        DATETIME          -- v2.24
);
CREATE INDEX idx_agenda_step_agenda ON agenda_step(agenda_id, step_order);
-- STRUCTURAL invariant (RECON-0018 F2): at most ONE active step per agenda,
-- enforced by SQLite itself — never by discipline.
CREATE UNIQUE INDEX idx_agenda_step_one_active
  ON agenda_step(agenda_id) WHERE status = 'active';
```

-----

### `condition`

One condition, owned by exactly one of an offer (its eligibility), an offer
step or an agenda step (its prerequisite, or its completion) -- schema
v2.20, TICKET-0111, BRIEF-0111-C (decisions A1, I1, O-a). It replaced
`agenda_step_requirement` (v1.94) and `quest_offer_requirement` (v2.17): the
migration turned each owner's rows into one tree, `all` of them. At most one
condition per owner and role. `completion` (M1) is shown in Journée and in
« Déclarer accomplie », never acted on by the engine; `failure` (v2.24,
TICKET-0114, H1) likewise -- when the step has failed, shown, never acting.
Curated plan metadata,
the requirement rows' family: no `change_history`; a save replaces a
condition whole. Written only by `writes.conditions.write_condition` (and
`delete_offer_conditions` before an offer is saved); read by
`conditions.read_condition`.

```sql
CREATE TABLE condition (
  id                   TEXT PRIMARY KEY,
  world_id             TEXT NOT NULL REFERENCES world(id),
  role                 TEXT NOT NULL CHECK (role IN ('eligibility','prerequisite','completion','failure')),
  quest_offer_id       TEXT REFERENCES quest_offer(id),
  quest_offer_step_id  TEXT REFERENCES quest_offer_step(id),
  agenda_step_id       TEXT REFERENCES agenda_step(id),
  created_at           DATETIME DEFAULT CURRENT_TIMESTAMP,
  CHECK ((quest_offer_id IS NOT NULL) + (quest_offer_step_id IS NOT NULL) + (agenda_step_id IS NOT NULL) = 1),
  CHECK ((quest_offer_id IS NOT NULL) = (role = 'eligibility'))
);
CREATE UNIQUE INDEX idx_condition_offer ON condition(quest_offer_id, role);
CREATE UNIQUE INDEX idx_condition_offer_step ON condition(quest_offer_step_id, role);
CREATE UNIQUE INDEX idx_condition_agenda_step ON condition(agenda_step_id, role);
```

-----

### `condition_node`

One node of a condition's tree (v2.20, O-a: rows, never JSON). A connector
-- `all`, `any`, `not` (one child), `at_least` (`n` of its children) -- or
a leaf carrying one form (`condition_forms.REQUIREMENT_TYPES`) and its
arguments: its subject (a role bound when judged -- `doer`, `giver`,
`contact` -- or one character, P1; any entity for `attribute`, v2.23), its
target (an entity or a key), a
threshold, a value. `parent_id` and `position` give the tree its shape; the
root has no parent. No CHECK names a form: the vocabulary is a code-plane
property (the `entity_trait.trait_key` precedent), held by the one writer,
which refuses an unknown form, a target outside the world or an ill-shaped
tree before any row. Meanings of the forms: `relation_gte` reads what the
TARGET feels toward the subject; `resource` the subject's money (one
currency per world, `target_key` a label); `has_met` an encounter row;
`faction_member` an active membership; `skill_rank_gte` a rank held (1-5);
`quest_state` a quest taken from the offer `target_key` whose agenda is in
`value` (`open`, `completed`, `failed`, `abandoned`); `has_debt_to` /
`no_debt_to` an open debt toward the target or none; `item_held` at least
`threshold` of the item held; `attribute` (v2.23, replacing
`vital_status`) one attribute of its subject, `target_key` a definition id
or a system key (`sys:vital_status`, `sys:status`, `sys:magic_status`):
equal to the choice `value`, at least `threshold` for an integer, equal to
`target_entity_id` for an entity -- or set, with none. THE POSITIONAL WALL holds:
`location_reachable`'s target lives on the leaf, never on `agenda_step`.

```sql
CREATE TABLE condition_node (
  id                 TEXT PRIMARY KEY,
  world_id           TEXT NOT NULL REFERENCES world(id),
  condition_id       TEXT NOT NULL REFERENCES condition(id),
  parent_id          TEXT REFERENCES condition_node(id),
  position           INTEGER NOT NULL DEFAULT 0,
  op                 TEXT NOT NULL CHECK (op IN ('all','any','not','at_least','leaf')),
  n                  INTEGER,
  form               TEXT,
  subject_role       TEXT CHECK (subject_role IS NULL OR subject_role IN ('doer','giver','contact')),
  subject_entity_id  TEXT REFERENCES entity(id),
  target_entity_id   TEXT REFERENCES entity(id),
  target_key         TEXT,
  threshold          INTEGER,
  value              TEXT,
  since              TEXT CHECK (since IS NULL OR since IN ('always','quest','step')),   -- v2.24
  CHECK ((op = 'leaf') = (form IS NOT NULL)),
  CHECK (op = 'leaf' OR (subject_role IS NULL AND subject_entity_id IS NULL AND target_entity_id IS NULL
                         AND target_key IS NULL AND threshold IS NULL AND value IS NULL AND since IS NULL)),
  CHECK (op <> 'leaf' OR ((subject_role IS NULL) <> (subject_entity_id IS NULL))),
  CHECK ((op = 'at_least') = (n IS NOT NULL) AND (n IS NULL OR n >= 1))
);
CREATE INDEX idx_condition_node_condition ON condition_node(condition_id, parent_id, position);
```

`since` (v2.24, TICKET-0114, F1): since when a leaf counts what happened --
`always`, since its quest was accepted (`quest`), since its step became
active (`step`); NULL on every leaf that counts nothing.

-----

### `condition_node_filter`

A leaf's filters on the other roles of its event type (v2.24, TICKET-0114,
BRIEF-0114-A): « un loup », « à Ombreval » -- one row per role, filled by an
entity or a sorte, exactly one. Rows, never JSON (INV-20); written only by
`writes.conditions.write_condition`.

```sql
CREATE TABLE condition_node_filter (
  id         TEXT PRIMARY KEY,
  world_id   TEXT NOT NULL REFERENCES world(id),
  node_id    TEXT NOT NULL REFERENCES condition_node(id),
  role_id    TEXT NOT NULL REFERENCES event_type_role(id),
  entity_id  TEXT REFERENCES entity(id),
  sorte_id   TEXT REFERENCES event_sorte(id),
  position   INTEGER NOT NULL DEFAULT 0,
  CHECK ((entity_id IS NOT NULL) + (sorte_id IS NOT NULL) = 1)
);
CREATE INDEX idx_condition_node_filter_node ON condition_node_filter(node_id);
```

-----

### `quest_offer`

A quest the creator authored (schema v2.17, TICKET-0108, BRIEF-0108-A, E1).
The giver is a character or a faction of the world (H1). `status`: `open`
(proposed to whoever is eligible) or `closed` (proposed to no one); an
offer is never deleted. `repeatable` (L1): a repeatable offer may be
accepted again once the last quest taken from it is over; any other offer
once per character. Its steps and conditions are replaced whole on save
(the `npc_price` full-replace precedent); the offer row keeps a
`change_history`. Written only by `writes.write_quest_offer`.
`contact_entity_id` (v2.19, TICKET-0110, X1): when the giver is a faction,
the active member who speaks for it -- the person a debt born of the offer
is linked to; NULL for a character giver, optional for a faction.

```sql
CREATE TABLE quest_offer (
  id               TEXT PRIMARY KEY,
  world_id         TEXT NOT NULL REFERENCES world(id),
  giver_entity_id  TEXT NOT NULL REFERENCES entity(id),
  contact_entity_id TEXT REFERENCES entity(id),   -- v2.19
  title            TEXT NOT NULL,
  summary          TEXT,
  repeatable       BOOLEAN NOT NULL DEFAULT 0,
  status           TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','closed')),
  created_at       DATETIME DEFAULT CURRENT_TIMESTAMP,
  updated_at       DATETIME DEFAULT CURRENT_TIMESTAMP,
  change_history   JSON NOT NULL DEFAULT '[]'
);
CREATE INDEX idx_quest_offer_world ON quest_offer(world_id);
```

-----

### `quest_offer_step`

One step of an offer, in order (v2.17). Copied to `agenda_step` when the
offer is accepted, with its conditions: `cost` and `domain` mean what they
mean there.

```sql
CREATE TABLE quest_offer_step (
  id          TEXT PRIMARY KEY,
  world_id    TEXT NOT NULL REFERENCES world(id),
  offer_id    TEXT NOT NULL REFERENCES quest_offer(id),
  step_order  INTEGER NOT NULL,
  objective   TEXT NOT NULL,
  cost        INTEGER NOT NULL CHECK (cost BETWEEN 1 AND 4),
  domain      TEXT
);
CREATE UNIQUE INDEX idx_quest_offer_step_order ON quest_offer_step(offer_id, step_order);
```

-----

### `quest`

An offer a character accepted (v2.17, B1): the link to the agenda the
acceptance created, born `paused` (A1) -- one open plan among the player's,
which a day selects or the player pins. A quest's state is its agenda's
status (M1: `active`/`paused` open, `completed`, `failed`, `abandoned`).
Written by `writes.accept_quest`; `settled_at` (v2.18, TICKET-0109, D1) is
set once, by « déclarer accomplie », when the quest's terms were applied --
the only column written after creation.

```sql
CREATE TABLE quest (
  id            TEXT PRIMARY KEY,
  world_id      TEXT NOT NULL REFERENCES world(id),
  offer_id      TEXT NOT NULL REFERENCES quest_offer(id),
  character_id  TEXT NOT NULL REFERENCES entity(id),
  agenda_id     TEXT NOT NULL REFERENCES agenda(id),
  accepted_at   DATETIME DEFAULT CURRENT_TIMESTAMP,
  settled_at    DATETIME                  -- v2.18: set once, at « déclarer accomplie »
);
CREATE UNIQUE INDEX idx_quest_agenda ON quest(agenda_id);
CREATE INDEX idx_quest_character ON quest(character_id);
CREATE INDEX idx_quest_offer ON quest(offer_id);
```

-----

### `quest_offer_term`

A cost or a reward of an offer (v2.18, TICKET-0109, B1). `direction`:
`cost` (what the character gives to settle the quest) or `reward` (what he
receives). `currency`: `money`, `item`, `relation`, `fact`, `skill`, `rank`
(v2.29).
`counterparty_entity_id` NULL = the offer's giver. `amount`: coins, items,
or relation points; `item_id`, `fact_id`, `skill_key` (a base domain or a
skill definition id) name the target; `level` is the knowledge level a fact
reward gives (NULL = `knows`). A `rank` term (v2.29, TICKET-0116) is a
reward only -- `skill_key` names the skill, `amount` the rank it gives
(1-5). Replaced whole with the offer's steps on save. Written only by
`writes.write_quest_offer`.

```sql
CREATE TABLE quest_offer_term (
  id                      TEXT PRIMARY KEY,
  world_id                TEXT NOT NULL REFERENCES world(id),
  offer_id                TEXT NOT NULL REFERENCES quest_offer(id),
  term_order              INTEGER NOT NULL,
  direction               TEXT NOT NULL CHECK (direction IN ('cost','reward')),
  currency                TEXT NOT NULL CHECK (currency IN ('money','item','relation','fact','skill','rank')),
  counterparty_entity_id  TEXT REFERENCES entity(id),
  item_id                 TEXT REFERENCES item(id),
  fact_id                 TEXT REFERENCES fact(id),
  skill_key               TEXT,
  amount                  INTEGER,
  level                   TEXT,
  CHECK (
    (currency NOT IN ('money','item','relation') OR (amount IS NOT NULL AND amount >= 1))
    AND (currency <> 'item' OR item_id IS NOT NULL)
    AND (currency <> 'fact' OR fact_id IS NOT NULL)
    AND (currency <> 'skill' OR skill_key IS NOT NULL)
    AND (currency <> 'rank' OR (direction = 'reward' AND skill_key IS NOT NULL AND amount BETWEEN 1 AND 5))
  )
);
CREATE INDEX idx_quest_offer_term_offer ON quest_offer_term(offer_id);
```

-----

### `quest_term`

An accepted quest's own copy of its offer's terms (v2.18, B1): editing the
offer never changes a bargain already struck. Same columns and CHECKs as
`quest_offer_term`, `quest_id` (REFERENCES `quest`) in place of `offer_id`;
index `idx_quest_term_quest`. Written only by `writes.accept_quest`;
immutable.

-----

### `quest_economy`

A world's rates of the indicative unit (v2.18, C1/E1): one row per world,
the `conversation_window_config` precedent. Each column NULL, or no row,
reads the code's default (`quest_value.DEFAULT_RATES`: money 1, relation
point 1, fact 5, skill 20; band 100-150 %); an item's rate is its own
`value`. The unit is a display -- never converted, never spent. Written
only by `writes.upsert_quest_economy`. `debt_fact_relation` and
`debt_skill_relation` (v2.19, TICKET-0110): what the creditor's regard
toward the debtor falls by when a debt's fact or skill can no longer be
delivered because he already holds it (defaults 10 and 20).

```sql
CREATE TABLE quest_economy (
  id             TEXT PRIMARY KEY,
  world_id       TEXT NOT NULL REFERENCES world(id),
  rate_money     INTEGER,
  rate_relation  INTEGER,
  rate_fact      INTEGER,
  rate_skill     INTEGER,
  band_low_pct   INTEGER,
  band_high_pct  INTEGER,
  debt_fact_relation   INTEGER,           -- v2.19
  debt_skill_relation  INTEGER,           -- v2.19
  updated_at     DATETIME DEFAULT CURRENT_TIMESTAMP,
  CHECK (every column IS NULL OR >= 0)
);
CREATE UNIQUE INDEX idx_quest_economy_world ON quest_economy(world_id);
```

-----

### `debt`

What one entity owes another (v2.19, TICKET-0110, BRIEF-0110-A, J2). Born
of a service asked of a character (`origin = 'service'`, S2), of a quest
settled on credit (`'quest'`, A2, with `origin_quest_id`), or of the
creator's hand (`'creator'`). The debtor is a character; the creditor a
character or a faction (J1). A faction creditor always names its contact,
an active member (X1); a character creditor never does (writer-checked).
`reason` is an optional motive, carried into the fact (V1). `is_secret`
(F-b1) makes both parties' knowledge rows secret. `fact_id` is the debt's
fact: a free `information` fact whose participants are the debtor, the
creditor and the contact (F-a); the debtor and the creditor (his contact
for a faction) learn it at `knows`, and a faction's members know a debt
that is not secret through a `faction` default (U1). What is owed lives in
`debt_term` (C2); its indicative value is computed at read, never stored.
A debt is SETTLED or FORGIVEN, never deleted: `status` leaves `open` once,
with `closed_at` and, for a remission, `closed_note`; the fact receives a
`changement` then. This table is the one way to say « X owes Y » (I2).
Written only by `writes/debts.py`.

```sql
CREATE TABLE debt (
  id                 TEXT PRIMARY KEY,
  world_id           TEXT NOT NULL REFERENCES world(id),
  debtor_entity_id   TEXT NOT NULL REFERENCES entity(id),
  creditor_entity_id TEXT NOT NULL REFERENCES entity(id),
  contact_entity_id  TEXT REFERENCES entity(id),
  origin             TEXT NOT NULL CHECK (origin IN ('service','quest','creator')),
  origin_quest_id    TEXT REFERENCES quest(id),
  reason             TEXT,
  is_secret          BOOLEAN NOT NULL DEFAULT 0,
  fact_id            TEXT NOT NULL REFERENCES fact(id),
  status             TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','settled','forgiven')),
  created_at         DATETIME DEFAULT CURRENT_TIMESTAMP,
  closed_at          DATETIME,
  closed_note        TEXT,
  CHECK (debtor_entity_id <> creditor_entity_id),
  CHECK ((origin = 'quest') = (origin_quest_id IS NOT NULL)),
  CHECK ((status = 'open') = (closed_at IS NULL))
);
CREATE INDEX idx_debt_world ON debt(world_id);
CREATE INDEX idx_debt_debtor ON debt(debtor_entity_id);
CREATE INDEX idx_debt_creditor ON debt(creditor_entity_id);
```

-----

### `debt_term`

One thing a debt owes (v2.19, C2/T1), in order. `currency`: `money` and
`item` count (`amount`); `fact` is delivered -- the debtor must know it,
the creditor (his contact for a faction) learns it; `skill` is taught --
the debtor must be at Maître in a skill definition. No relation term:
regard is not repaid. When the receiver already holds the fact or the
skill, that term is settled by his regard toward the debtor falling by the
world's `debt_fact_relation` or `debt_skill_relation`. Written with its
debt; immutable.

```sql
CREATE TABLE debt_term (
  id          TEXT PRIMARY KEY,
  world_id    TEXT NOT NULL REFERENCES world(id),
  debt_id     TEXT NOT NULL REFERENCES debt(id),
  term_order  INTEGER NOT NULL,
  currency    TEXT NOT NULL CHECK (currency IN ('money','item','fact','skill')),
  item_id     TEXT REFERENCES item(id),
  fact_id     TEXT REFERENCES fact(id),
  skill_key   TEXT,
  amount      INTEGER,
  CHECK (
    (currency NOT IN ('money','item') OR (amount IS NOT NULL AND amount >= 1))
    AND (currency <> 'item' OR item_id IS NOT NULL)
    AND (currency <> 'fact' OR fact_id IS NOT NULL)
    AND (currency <> 'skill' OR skill_key IS NOT NULL)
  )
);
CREATE INDEX idx_debt_term_debt ON debt_term(debt_id);
```

-----

### `attribute_definition`

One attribute of a world -- the state of the world (v2.22, TICKET-0113,
BRIEF-0113-A; WA3, WB2, WC1, WH1). « Maudit », « Ouvert », « Niveau
d'alerte », « Occupé par »: the creator defines it, every entity of a type
it names holds one value of it. `kind` is `choice` (one of its labels,
`attribute_choice`), `integer` (`default_integer` its default) or `entity`
(another entity of a type `attribute_definition_type` names on its `value`
side; empty by default). WC1: an entity with no `attribute_value` row reads
the default -- nothing is written on read. `is_hidden` (WH1): a condition on
it never writes it out on a player surface. A definition is retired, never
deleted; retiring is refused while a condition names it (WJ2). The states
the canon already keeps -- `character.vital_status`, `entity.status`,
`location.magic_status` -- are read in place as system attributes
(`attributes.SYSTEM_ATTRIBUTES`), never rows here; no definition may take a
system attribute's name, nor another definition's of its world (compared
case- and accent-blind by the writer, case-blind by the index). Written
only by `writes/attributes.py`.

```sql
CREATE TABLE attribute_definition (
  id               TEXT PRIMARY KEY,
  world_id         TEXT NOT NULL REFERENCES world(id),
  name             TEXT NOT NULL,
  kind             TEXT NOT NULL CHECK (kind IN ('choice','integer','entity')),
  default_integer  INTEGER,
  is_hidden        BOOLEAN NOT NULL DEFAULT 0,
  status           TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','retired')),
  created_at       DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at       DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CHECK (kind = 'integer' OR default_integer IS NULL)
);
CREATE UNIQUE INDEX idx_attribute_definition_name ON attribute_definition(world_id, name COLLATE NOCASE);
```

-----

### `attribute_definition_type`

The entity types a definition applies to (`side = 'holder'`, WB2: one
« Maudit » for characters and items alike) and, for an `entity` kind, the
types its value may name (`side = 'value'`). `entity_type` is a built-in
type or a runtime type's slug (`entity.type`). Curated config: the writer
replaces a definition's rows whole, refusing to drop a type an entity
holding a value, or a condition, still uses.

```sql
CREATE TABLE attribute_definition_type (
  id             TEXT PRIMARY KEY,
  world_id       TEXT NOT NULL REFERENCES world(id),
  definition_id  TEXT NOT NULL REFERENCES attribute_definition(id),
  side           TEXT NOT NULL CHECK (side IN ('holder','value')),
  entity_type    TEXT NOT NULL
);
CREATE UNIQUE INDEX idx_attribute_definition_type_unique
  ON attribute_definition_type(definition_id, side, entity_type);
```

-----

### `attribute_choice`

The labels of a `choice` definition, in `position` order; exactly one
active label is the default (`is_default`, the partial index). A label
dropped from the list is retired, never deleted -- a value's history may
name it -- and refused while a value or a condition holds it.

```sql
CREATE TABLE attribute_choice (
  id             TEXT PRIMARY KEY,
  world_id       TEXT NOT NULL REFERENCES world(id),
  definition_id  TEXT NOT NULL REFERENCES attribute_definition(id),
  label          TEXT NOT NULL,
  position       INTEGER NOT NULL DEFAULT 0,
  is_default     BOOLEAN NOT NULL DEFAULT 0,
  status         TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','retired')),
  CHECK (is_default = 0 OR status = 'active')
);
CREATE UNIQUE INDEX idx_attribute_choice_label ON attribute_choice(definition_id, label COLLATE NOCASE);
CREATE UNIQUE INDEX idx_attribute_choice_one_default ON attribute_choice(definition_id) WHERE is_default = 1;
```

-----

### `attribute_value`

One entity's current value of one definition: a choice, an integer, or an
entity -- none of the three only for an `entity` kind left empty. One row
per (definition, entity), never deleted; each write appends an
`attribute_change`.

```sql
CREATE TABLE attribute_value (
  id               TEXT PRIMARY KEY,
  world_id         TEXT NOT NULL REFERENCES world(id),
  definition_id    TEXT NOT NULL REFERENCES attribute_definition(id),
  entity_id        TEXT NOT NULL REFERENCES entity(id),
  choice_id        TEXT REFERENCES attribute_choice(id),
  integer_value    INTEGER,
  entity_value_id  TEXT REFERENCES entity(id),
  updated_at       DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CHECK ((choice_id IS NOT NULL) + (integer_value IS NOT NULL) + (entity_value_id IS NOT NULL) <= 1)
);
CREATE UNIQUE INDEX idx_attribute_value_pair ON attribute_value(definition_id, entity_id);
CREATE INDEX idx_attribute_value_entity ON attribute_value(entity_id);
```

-----

### `attribute_change`

The history of a value (WD1), append-only -- the rows ARE the history, no
`change_history` column: the value before (the definition's default when
the entity held none) and after, in the columns of its kind; `kind` is
`correction` (it was always so) or `changement` (the world changed), the
vocabulary of `writes.facts.FACT_CHANGE_KINDS`, chosen by the creator at
each write; `changed_by` who made it; `event_id` the event that made a
`changement` (M-c, v2.26, TICKET-0119), NULL for the creator's own edit.

```sql
CREATE TABLE attribute_change (
  id                TEXT PRIMARY KEY,
  world_id          TEXT NOT NULL REFERENCES world(id),
  value_id          TEXT NOT NULL REFERENCES attribute_value(id),
  kind              TEXT NOT NULL CHECK (kind IN ('correction','changement')),
  changed_by        TEXT NOT NULL,
  before_choice_id  TEXT REFERENCES attribute_choice(id),
  before_integer    INTEGER,
  before_entity_id  TEXT REFERENCES entity(id),
  after_choice_id   TEXT REFERENCES attribute_choice(id),
  after_integer     INTEGER,
  after_entity_id   TEXT REFERENCES entity(id),
  changed_at        DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  event_id          TEXT REFERENCES event(id)
);
CREATE INDEX idx_attribute_change_value ON attribute_change(value_id, changed_at);
CREATE INDEX idx_attribute_change_event ON attribute_change(event_id);
```

-----

### `goal_agenda_link`

Many-to-many tie between an `npc_goal` and the `agenda` intrigue(s) it
serves (B3 grain: the AGENDA, never the step — a goal may serve several
intrigues at once), schema v1.73, TICKET-0020/BRIEF-0020-a. No
`change_history`: link rows are immutable facts whose only transition is
the soft detach, fully audited by `detached_at`/`detached_by` (the
`faction_membership.left_at` precedent) — there is no DELETE path.
`write_agenda_status` cascades onto linked goals when an agenda exits
`active` (E2+M1 mapping: `completed` -> goal `completed`; `failed`/
`abandoned` -> goal `abandoned`), but ONLY for a goal whose link to the
closing agenda is its LAST still-active parent link (last-parent rule) —
a goal with another active link survives. Cascaded transitions go through
`write_npc_goal_status` with `changed_by='cascade:agenda:<id>:<status>'`.

```sql
CREATE TABLE goal_agenda_link (
  id            TEXT PRIMARY KEY,
  world_id      TEXT NOT NULL REFERENCES world(id),
  goal_id       TEXT NOT NULL REFERENCES npc_goal(id),
  agenda_id     TEXT NOT NULL REFERENCES agenda(id),
  created_at    DATETIME DEFAULT CURRENT_TIMESTAMP,
  created_by    TEXT NOT NULL,   -- 'creator' or 'mutation:<id>'
  detached_at   DATETIME,        -- NULL = active, never erased
  detached_by   TEXT
);
CREATE INDEX idx_goal_agenda_link_goal ON goal_agenda_link(goal_id);
CREATE INDEX idx_goal_agenda_link_agenda ON goal_agenda_link(agenda_id);
-- STRUCTURAL invariant: at most one ACTIVE link per goal/agenda pair,
-- enforced by SQLite itself (idx_membership_unique_active precedent) — a
-- detached pair may be re-attached.
CREATE UNIQUE INDEX idx_goal_agenda_link_active
  ON goal_agenda_link(goal_id, agenda_id) WHERE detached_at IS NULL;
```

-----

### `link_batch`

-- NOTE: link_batch / link_batch_row are EPHEMERAL stratum
(TICKET-0036): staging for the NPC link agent. Never listed in
canon_write_policy.txt, never a proposed_mutation, never
creator-CRUD-reviewed as canon. Purge of closed batches (retention:
last 2) is legal by construction -- the append-only generation
journal under ~/.world_engine/link_agent_journal/ carries long
memory. History-is-sacred governs canon, not this plumbing.

```sql
CREATE TABLE link_batch (
  id               TEXT PRIMARY KEY,
  world_id         TEXT NOT NULL REFERENCES world(id),
  status           TEXT NOT NULL DEFAULT 'open',
                   -- open | committed | abandoned
  scope            JSON NOT NULL,
                   -- {root_location_ids, expanded_location_ids,
                   --  npc_ids, pair_count}
  pairs_total      INTEGER NOT NULL DEFAULT 0,
  pairs_done       INTEGER NOT NULL DEFAULT 0,
  coherence_status TEXT,          -- NULL | ran | partial
  coherence_findings JSON DEFAULT '[]',
  created_at       DATETIME DEFAULT CURRENT_TIMESTAMP,
  closed_at        DATETIME
);
```

-----

### `link_batch_row`

One staged relation/knowledge proposal (or an explicit "no links" verdict)
between a pair of NPCs in an open or closed `link_batch`. Ephemeral
stratum, same non-canon status as `link_batch` (see NOTE above).

```sql
CREATE TABLE link_batch_row (
  id          TEXT PRIMARY KEY,
  batch_id    TEXT NOT NULL REFERENCES link_batch(id),
  pair_a_id   TEXT NOT NULL REFERENCES entity(id),
  pair_b_id   TEXT NOT NULL REFERENCES entity(id),
  kind        TEXT NOT NULL,   -- relation | knowledge | no_links
  payload     JSON NOT NULL,   -- full proposed field set; {} for no_links
  row_status  TEXT NOT NULL DEFAULT 'proposed',
              -- proposed | edited | rejected | committed
  created_at  DATETIME DEFAULT CURRENT_TIMESTAMP,
  updated_at  DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_link_batch_row_batch ON link_batch_row(batch_id);
```

-----

### `npc_batch`

-- NOTE: npc_batch / npc_batch_row are EPHEMERAL stratum
(TICKET-0037): staging for the NPC group agent. Never listed in
canon_write_policy.txt, never a proposed_mutation, never
creator-CRUD-reviewed as canon. Purge of closed batches (retention:
last 2) is legal by construction -- the append-only generation
journal under ~/.world_engine/npc_agent_journal/ carries long
memory. History-is-sacred governs canon, not this plumbing.

A batch with `pc_draft_id` is a creator review batch (v2.33, TICKET-0129):
one open per draft and group (`idx_npc_batch_review_open`), written to canon
only by the character approval.

```sql
CREATE TABLE npc_batch (
  id          TEXT PRIMARY KEY,
  world_id    TEXT NOT NULL REFERENCES world(id),
  status      TEXT NOT NULL DEFAULT 'open',
              -- open | committed | abandoned
  scope       JSON NOT NULL,
              -- {root_location_id, expanded_location_ids, lines,
              --  group_brief}
              -- lines = [{count, description, faction_id, location_id}]
              -- (faction_id/location_id nullable)
  npcs_total  INTEGER NOT NULL DEFAULT 0,
  npcs_done   INTEGER NOT NULL DEFAULT 0,
  created_at  DATETIME DEFAULT CURRENT_TIMESTAMP,
  closed_at   DATETIME,
  pc_draft_id    TEXT REFERENCES pc_draft(id),  -- set only on a review batch (v2.33, TICKET-0129)
  pc_group_label TEXT                           -- the sketches' group_label (v2.33, TICKET-0129)
);
-- one open review batch per draft and group (v2.33, TICKET-0129)
CREATE UNIQUE INDEX idx_npc_batch_review_open ON npc_batch(pc_draft_id, pc_group_label)
  WHERE status = 'open' AND pc_draft_id IS NOT NULL;
```

-----

### `npc_batch_row`

One staged NPC draft (or an explicit generation failure) produced by a
spec line in an open or closed `npc_batch`. Ephemeral stratum, same
non-canon status as `npc_batch` (see NOTE above).

```sql
CREATE TABLE npc_batch_row (
  id          TEXT PRIMARY KEY,
  batch_id    TEXT NOT NULL REFERENCES npc_batch(id),
  line_index  INTEGER NOT NULL,   -- which spec line produced this NPC
  kind        TEXT NOT NULL,      -- draft | failed
  payload     JSON NOT NULL,
              -- full draft (public/secret), resolved location_id, goals
              -- block, notes list; {} + reason for failed
  row_status  TEXT NOT NULL DEFAULT 'proposed',
              -- proposed | edited | rejected | committed
  created_at  DATETIME DEFAULT CURRENT_TIMESTAMP,
  updated_at  DATETIME DEFAULT CURRENT_TIMESTAMP,
  pc_draft_sketch_id TEXT  -- the sketch a review row develops; no FK (v2.33, TICKET-0129)
);
CREATE INDEX idx_npc_batch_row_batch ON npc_batch_row(batch_id);
```

-----

### `observation_run`

Observed-scene instrumentation (schema v1.90, TICKET-0051, BRIEF-0051-a): a
creator watches NPCs act among themselves rather than playing. Telemetry,
never canon — absent from `canon_write_policy.txt`'s `[CANON_TABLES]`. The
single write chokepoint is `observation_writes.py`; a lasting consequence of
an observed run reaches the world only through `proposed_mutation` under
creator approval, exactly like a played scene. Append-only except this
table's own terminal `status`/`stop_reason`/`ended_at`, set exactly once by
`close_observation_run`.

```sql
CREATE TABLE observation_run (
  id                 TEXT PRIMARY KEY,
  world_id           TEXT NOT NULL REFERENCES world(id),
  location_id        TEXT NOT NULL REFERENCES entity(id),
  gathering_id       TEXT REFERENCES gathering(id),
  player_presence    TEXT NOT NULL DEFAULT 'absent',
                                       -- absent | silent | active
  max_beats          INTEGER NOT NULL,
  quiescence_limit   INTEGER NOT NULL,
  mj_narration       BOOLEAN NOT NULL DEFAULT FALSE,
  cooldown_beats     INTEGER NOT NULL,
  debt_weight        REAL NOT NULL,
  propensity_mode    TEXT NOT NULL,     -- flat | relation_weighted
  model              TEXT NOT NULL,
  status             TEXT NOT NULL DEFAULT 'running',
                                       -- running | completed | stopped | failed
  stop_reason        TEXT,             -- max_beats | quiescence | creator_stop | error
  started_at         DATETIME DEFAULT CURRENT_TIMESTAMP,
  ended_at           DATETIME
);
CREATE INDEX idx_observation_run_world    ON observation_run(world_id);
CREATE INDEX idx_observation_run_location ON observation_run(location_id);

-- NOTE: player_presence is a closed vocabulary, not a boolean, because a
--       SILENT player is still an AUDITOR for disclosure gating (E2) while
--       an ABSENT one is not. Only 'absent' is implemented at v1.90;
--       'silent' and 'active' are named deferrals (TICKET-0051, H2) and the
--       runner refuses them explicitly rather than silently treating them
--       as 'absent'.
-- NOTE: cooldown_beats / debt_weight / propensity_mode are pinned PER RUN,
--       not read from code constants, so that two runs separated by a tuning
--       pass remain attributable. They are not a replay mechanism: the world
--       mutates under play and bit-exact replay is out of scope by decision.
```

-----

### `observation_run_template`

Per-usage prompt pinning (L): which template `id` + `version` a run used for
each prompt usage, so two runs separated by a template edit stay comparable.

```sql
CREATE TABLE observation_run_template (
  id            TEXT PRIMARY KEY,
  run_id        TEXT NOT NULL REFERENCES observation_run(id),
  usage         TEXT NOT NULL,
  template_id   TEXT NOT NULL,
  version       INTEGER NOT NULL
);
CREATE UNIQUE INDEX idx_observation_run_template_unique
  ON observation_run_template(run_id, usage);
```

-----

### `observation_beat`

One row per beat of an observed run.

```sql
CREATE TABLE observation_beat (
  id             TEXT PRIMARY KEY,
  run_id         TEXT NOT NULL REFERENCES observation_run(id),
  beat_index     INTEGER NOT NULL,
  outcome        TEXT NOT NULL,        -- acted | silence | degraded | event
  actor_id       TEXT REFERENCES entity(id),
  line           TEXT,
  mj_narration   TEXT,
  created_at     DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX idx_observation_beat_unique
  ON observation_beat(run_id, beat_index);

-- NOTE: outcome is explicit and never inferred from actor_id being NULL.
--       'silence'  = every candidate declined (a datum: passivity mode (a))
--       'degraded' = every intent call failed (a bug, not a datum)
--       'event'    = a creator-injected event line (no NPC actor)
--       Conflating the first two would let a JSON parse failure be read as
--       "the NPCs are passive" — the exact misreading this table exists to
--       prevent.
```

-----

### `observation_intent`

One row per NPC per beat, ALWAYS written, including on a failed model call.

```sql
CREATE TABLE observation_intent (
  id                TEXT PRIMARY KEY,
  run_id            TEXT NOT NULL REFERENCES observation_run(id),
  beat_id           TEXT NOT NULL REFERENCES observation_beat(id),
  npc_id            TEXT NOT NULL REFERENCES entity(id),
  act               BOOLEAN NOT NULL DEFAULT FALSE,
  urgency           INTEGER,
  target_id         TEXT REFERENCES entity(id),
  why               TEXT,
  propensity        REAL NOT NULL,
  cooldown_active   BOOLEAN NOT NULL,
  debt_score        REAL NOT NULL,
  final_score       REAL NOT NULL,
  selected          BOOLEAN NOT NULL DEFAULT FALSE,
  call_status       TEXT NOT NULL,     -- ok | parse_error | timeout | error
  latency_ms        INTEGER,
  raw_response      TEXT,
  created_at        DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX idx_observation_intent_unique
  ON observation_intent(beat_id, npc_id);
CREATE INDEX idx_observation_intent_run ON observation_intent(run_id);

-- NOTE: there is deliberately NO not_selected_reason column. A candidate can
--       be excluded by cooldown AND by debt AND by arbitration at once; a
--       single-valued reason would force a precedence and destroy the rest of
--       the information. The COMPONENTS are stored (propensity,
--       cooldown_active, debt_score, final_score) and the reason is DERIVED
--       at read time by a documented precedence:
--         act = FALSE                       -> no_intent
--         cooldown_active = TRUE            -> cooldown
--         selected = FALSE, debt_score < 0  -> debt
--         otherwise                         -> lost_arbitration
--       The arbitration is therefore reconstructible, not merely reported.
-- NOTE: a row is written for every candidate on every beat, including when
--       the model call fails (call_status != 'ok'). A missing row is a bug,
--       never a silent decline.
-- NOTE: latency_ms and raw_response have a DIFFERENT reader from the rest of
--       this table: run feasibility (does a 5-NPC / 30-beat run stay
--       tractable) and parse diagnosis. They are not scene-analysis columns.
```

-----

### `observation_mutation_link`

Provenance without altering a canon table: joins a `proposed_mutation` back
to the run/beat that produced it. `proposed_by = 'observed_scene'` on the
`proposed_mutation` row carries the FILTER; this table carries the JOIN.

```sql
CREATE TABLE observation_mutation_link (
  id            TEXT PRIMARY KEY,
  run_id        TEXT NOT NULL REFERENCES observation_run(id),
  beat_id       TEXT REFERENCES observation_beat(id),
  mutation_id   TEXT NOT NULL REFERENCES proposed_mutation(id)
);
CREATE UNIQUE INDEX idx_observation_mutation_link_unique
  ON observation_mutation_link(mutation_id);
```

**Writer (BRIEF-0051-e, no schema change).** `observation_runner.py`'s
`produce_run_proposals` is the first and only writer of this table (via
`observation_writes.link_observation_mutation`): once per closed run, one
row per proposal the -c seam returns over that run's transcript, `beat_id`
left NULL (provenance is at the run grain here, not per-beat).

**`proposed_mutation.payload["source"]` format boundary (BRIEF-0051-c, no
schema change).** The overhearing pass (`proposed_by = 'local_ai_overhearing'`)
writes a `"source"` key inside `payload` for provenance. Rows written before
schema v1.90 carry `overheard:{conversation_id}:{speaker_id}`; rows written
from v1.90 onward carry `overheard:{speaker_id}` only — the
`conversation_id` segment was a duplicate of the `conversation_id` column,
which the caller now always populates (`analyzer.py`'s `analyze_window` /
`analyze_overhearing`). History is append-only: existing rows are never
migrated to the new format; a reader must not assume either shape.

-----

## INDEXES

Created alongside the tables. They change nothing functionally — they keep the
most frequent lookups fast as data grows. Add them now while the database is empty.

```sql
-- entities scoped to a world, and by type
CREATE INDEX idx_entity_world        ON entity(world_id);
CREATE INDEX idx_entity_type         ON entity(type);

-- "everything entity X knows"
CREATE INDEX idx_knowledge_entity    ON knowledge(entity_id);

-- "the fact this knowledge row is about" (schema v1.98, BRIEF-0082-b)
CREATE INDEX idx_knowledge_fact      ON knowledge(fact_id);

-- one row per (entity, fact) (schema v2.09, TICKET-0097, BRIEF-0097-A)
CREATE UNIQUE INDEX idx_knowledge_entity_fact ON knowledge(entity_id, fact_id);

-- fact spine lookups (schema v1.98, BRIEF-0082-b)
CREATE INDEX idx_fact_world               ON fact(world_id);
CREATE INDEX idx_fact_relation            ON fact(relation_id);
CREATE INDEX idx_fact_event               ON fact(event_id);
CREATE INDEX idx_fact_world_law           ON fact(world_law_id);
CREATE UNIQUE INDEX idx_fact_participant_unique ON fact_participant(fact_id, entity_id);
CREATE INDEX idx_fact_participant_entity  ON fact_participant(entity_id);

-- scoped default knowledge level lookups (schema v1.99, BRIEF-0082-c)
CREATE UNIQUE INDEX idx_fact_default_unique ON fact_default(fact_id, scope_type, scope_id);
CREATE INDEX idx_fact_default_fact          ON fact_default(fact_id);

-- "this NPC's active goals" (schema v1.69, BRIEF-0013-a)
CREATE INDEX idx_npc_goal_npc_status ON npc_goal(npc_id, status);

-- "every relation touching entity X" (both directions)
CREATE INDEX idx_relation_a          ON relation(entity_a_id);
CREATE INDEX idx_relation_b          ON relation(entity_b_id);
CREATE INDEX idx_relation_world      ON relation(world_id);
-- at most one social row per oriented pair (schema v2.04, TICKET-0090;
-- `borde` excluded since v2.12, TICKET-0101)
CREATE UNIQUE INDEX idx_relation_oriented_social
  ON relation(entity_a_id, entity_b_id)
  WHERE type NOT IN ('connects_to','borde','controls');

-- character lookups by location and owning user
CREATE INDEX idx_character_location  ON character(current_location_id);
CREATE INDEX idx_character_user      ON character(user_id);
CREATE INDEX idx_character_world     ON character(world_id);

-- one player character per user per world (BRIEF-46), multiplayer-safe
CREATE UNIQUE INDEX idx_character_one_pc_per_user_world
  ON character(world_id, user_id) WHERE character_type = 'player';

-- location hierarchy traversal
CREATE INDEX idx_location_parent     ON location(parent_location_id);

-- gatherings: by location (who's clustered where) and by session
CREATE INDEX idx_gathering_location  ON gathering(location_id);
CREATE INDEX idx_gathering_session   ON gathering(session_id);

-- gathering rosters: by group and by member entity
CREATE INDEX idx_gathering_member_group  ON gathering_member(gathering_id);
CREATE INDEX idx_gathering_member_entity ON gathering_member(entity_id);

-- conversations attached to a gathering
CREATE INDEX idx_conversation_gathering ON conversation(gathering_id);

-- conversation transcript, fetched in order
CREATE INDEX idx_message_conversation ON conversation_message(conversation_id);

-- the mutation review queue, filtered by status and source
CREATE INDEX idx_mutation_status     ON proposed_mutation(status);
CREATE INDEX idx_mutation_passplay   ON proposed_mutation(pass_play_id);
CREATE INDEX idx_mutation_conversation ON proposed_mutation(conversation_id);
CREATE INDEX idx_mutation_tick       ON proposed_mutation(tick_id);

-- pass-plays grouped into a batch
CREATE INDEX idx_passplay_batch      ON pass_play(batch_id);

-- events and conversations scoped to a session / world
CREATE INDEX idx_event_world         ON event(world_id);
CREATE INDEX idx_conversation_world  ON conversation(world_id);

-- items: by owner (carried/equipped) and by location (lying around)
CREATE INDEX idx_item_owner    ON item(owner_id);
CREATE INDEX idx_item_location ON item(location_id);

-- skill sheet rows, by character
CREATE INDEX idx_skill_character ON skill(character_id);

-- discoverable details: by location (search reveals), by world, and by
-- signpost cluster (entry-narration silence predicate)
CREATE INDEX idx_discoverable_location ON discoverable_detail(location_id);
CREATE INDEX idx_discoverable_world    ON discoverable_detail(world_id);
CREATE INDEX idx_discoverable_signpost_group ON discoverable_detail(signpost_group);

-- "the player's latest visit to this location" (schema v1.71, BRIEF-0016-a)
CREATE INDEX idx_visit_player_location ON visit(player_id, location_id, entered_at);

-- encounter registry and name worklist (schema v2.05, BRIEF-0091-A)
CREATE UNIQUE INDEX idx_rencontre_pair ON rencontre(entity_lo_id, entity_hi_id);
CREATE INDEX idx_rencontre_hi ON rencontre(entity_hi_id);
CREATE INDEX idx_unresolved_mention_world_open ON unresolved_mention(world_id, resolved_at);

-- place registry: one row per (character, location) (schema v2.14, BRIEF-0105-A)
CREATE UNIQUE INDEX idx_passage_entity_location ON passage(entity_id, location_id);
CREATE INDEX idx_passage_location ON passage(location_id);

-- agendas: by owner + status (schema v1.72, BRIEF-0018-a)
CREATE INDEX idx_agenda_owner_status ON agenda(owner_entity_id, status);

-- agenda steps: ordered within an agenda, and the one-active-step invariant
CREATE INDEX idx_agenda_step_agenda ON agenda_step(agenda_id, step_order);
CREATE UNIQUE INDEX idx_agenda_step_one_active
  ON agenda_step(agenda_id) WHERE status = 'active';

-- character creation (v2.32)
CREATE UNIQUE INDEX idx_creation_rules_world ON creation_rules(world_id);
CREATE INDEX idx_pc_draft_world ON pc_draft(world_id);
CREATE UNIQUE INDEX idx_pc_draft_open ON pc_draft(world_id, user_id)
  WHERE status <> 'approved';
CREATE UNIQUE INDEX idx_pc_draft_skill_key ON pc_draft_skill(draft_id, skill_key);
CREATE INDEX idx_pc_draft_sketch_draft ON pc_draft_sketch(draft_id);
CREATE UNIQUE INDEX idx_pc_draft_membership_faction
  ON pc_draft_membership(draft_id, faction_id);
CREATE INDEX idx_pc_draft_knowledge_draft ON pc_draft_knowledge(draft_id);
```

-----

## KEY RELATIONS

```
world
  └── entity (everything)
        ├── character
        ├── faction
        ├── location (hierarchical)
        └── artifact

entity ←→ entity : relation (universal graph)
entity  →  knowledge (what it knows)

session
  ├── batch
  │     └── pass_play (per character) ──┐
  └── conversation (live)               │
        └── conversation_message        │
        └──────────────────────────────► proposed_mutation (unified pipeline)
                                          │
                                  creator approval → applied to world

session → event
batch   → event
```

-----

## MIGRATION NOTES

**Local phase:** SQLite, single file, zero configuration.

**Multiplayer phase:** migration to Supabase.

- `TEXT PRIMARY KEY` with UUIDs is compatible on both sides.
- `JSON` columns become `JSONB` in PostgreSQL — performance gain.
- Only environment variables change, not application code.

-----



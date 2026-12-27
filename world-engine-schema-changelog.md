# world-engine-schema — CHANGELOG

Append-only history of `world-engine-schema.md`, extracted verbatim
(BRIEF-0001-a, no schema change). Newest entry first. The current
version number lives ONLY in `world-engine-schema.md`
(`Current schema version:` line); this file is the log, never the
source of "what version are we at". As of v1.86 (TICKET-0044, BRIEF-0044-a)
the version ALSO lives in the `src/world_engine/schema_version.py` code
constant `EXPECTED_STATIC_SCHEMA_VERSION` — the doc line and the constant
are kept equal by `tooling/verify/checks/schema_version_agreement.py`; the
doc remains the human-facing source, the constant is what the fail-closed
boot guard checks against the stored `schema_meta` row.

## CHANGELOG

- **v2.35** — TICKET-0137, BRIEF-0137-A: an NPC may have no fixed place at
  a moment of the day. `npc_schedule` holds one row per NPC, phase and
  place: the unique index `idx_npc_schedule_npc_phase` (npc_id, phase)
  gives way to `idx_npc_schedule_npc_phase_place` (npc_id, phase,
  location_id). `migrate_v2_35_schedule_places.py` changes no row.
- **v2.34** — TICKET-0128, BRIEF-0128-A: several player characters and
  the player's days. `world` gains `active_pc_id` (FK `character`, ON
  DELETE SET NULL); `pass_play` gains `quest_id` (FK `quest`),
  `published_text` and `published_at`; `PASS_PLAY_STATUSES` adds
  `abandoned` (no CHECK); new table `day_run_failure` (stage, closed
  code, reason, two CHECKs, two indexes), cascaded with its world.
  `migrate_v2_34_player_day.py` publishes every day already resolved
  with the narrator's text (W1), once.
- **v2.33** — TICKET-0129, BRIEF-0129-B: the creator reviews a
  submitted character. `pc_draft` gains `review_location_id` (her
  starting place) and `character_id` (the character the approval
  wrote); `pc_draft_sketch` gains `review_action` (create, attach,
  drop), `review_entity_id`, `review_relation_type` ('ally'),
  `review_intensity` (60) and three CHECKs (the table is rebuilt);
  `pc_draft_membership` gains `review_dropped`; `npc_batch` gains
  `pc_draft_id`, `pc_group_label` and the partial unique index
  `idx_npc_batch_review_open`; `npc_batch_row` gains
  `pc_draft_sketch_id` (no FK). `rencontre.source` admits
  `pc_creation` (a tuple, no CHECK). `migrate_v2_33_creator_review.py`
  writes no other data.
- **v2.32** — TICKET-0126, BRIEF-0126-B: a world sets its character
  creation rules, and a player's character draft is stored relationally.
  New `creation_rules` (one row per world: the pool, the cost to reach
  each rank, a cap per rank for Inexpérimenté and Apprenti to Maître, the
  maximum rank, the number of skills that require a master, whether
  skills are visible by default; a missing row is every default).
  `skill_system` gains `visible_at_creation`, `max_rank_at_creation`,
  `cap_raised_at_creation`, `cap_held_at_creation`; `skill_definition`
  gains `visible_at_creation`, `max_rank_at_creation` (nullable: NULL
  inherits). New `pc_draft`, `pc_draft_skill`, `pc_draft_sketch`,
  `pc_draft_membership`, `pc_draft_knowledge` (non-canon, pending). The
  Lore journal is rebuilt: its step CHECK admits `kind = 'creation'`
  with `creation_subject` and `creation_design`; rows are copied
  unchanged. `migrate_v2_32_character_creation.py` writes no other data.
- **v2.31** — TICKET-0125, BRIEF-0125-B: a world opens to players, and
  the Lore journal admits the perspective kind. `world` gains
  `open_to_players` (BOOLEAN NOT NULL DEFAULT 0, C1). `lore_usage_event` is
  rebuilt: its step CHECK admits `kind = 'perspective'` with steps
  `perspective_ask` and `perspective_resolve` (H1-c); rows are copied
  unchanged. `migrate_v2_31_player_entry.py` writes no other data.
- **v2.30** — TICKET-0124, BRIEF-0124-A: a world has a tone. `world`
  gains `tone` (TEXT, nullable: the creator's « Ton et style », read by
  every generator through the world premise).
  `migrate_v2_30_world_tone.py` writes no data.
- **v2.29** — TICKET-0116, BRIEF-0116-A: a rank may ask a trial, and a
  trial is a quest. `skill_rank` gains `trial_to_next` (BOOLEAN, default
  0: leaving this rank asks a trial); `skill_system` and
  `skill_definition` gain `trial_to_rank_1` .. `trial_to_rank_5`
  (nullable: NULL inherits, the most specific value winning).
  `quest_offer_term` and `quest_term` are rebuilt, their CHECKs admitting
  a sixth currency, `rank` -- a reward only, naming a skill and the rank
  it gives (1-5). `quest_request` is rebuilt: its day and step become
  optional; the trigger `trial` (a player character's skill ready for a
  rank that asks a trial) carries `skill_key` and `target_rank`;
  `ck_quest_request_origin` ties each trigger to its columns;
  `idx_quest_request_trial` indexes (world, skill, rank).
  `migrate_v2_29_rank_trials.py` writes no data: every row is kept, and
  no rank asks a trial.

- **v2.28** — TICKET-0121, BRIEF-0121-B: a quest request is a row.
  `quest_request` (one row per agenda step the creator is asked to design a
  quest for: its trigger -- a day routed to a quest, a step blocked, a
  knowledge nobody can anchor --, the declaration, a status, the existence
  answer, and the lore entry, proposal and offer it led to; one request per
  step; `change_history` keeps every former state).
  `migrate_v2_28_quest_requests.py` writes no data.
- **v2.27** — TICKET-0115, BRIEF-0115-A: the creator's review of a
  proposal, round by round. `proposed_mutation` gains `original_payload`
  (JSON, nullable: the payload as its producer wrote it, kept the first time
  the creator approves an edited one). `mutation_review` (one row per review
  call: round, approve or reject, unit or batch, the status it left, edited
  or not, an `agenda_step_change`'s verdict) and `mutation_review_change`
  (one row per value changed in a round: path, field, kind, a scalar's
  before and after). `migrate_v2_27_mutation_reviews.py` writes no data; a
  proposal reviewed before v2.27 has no review row.
- **v2.26** — TICKET-0119, BRIEF-0119-A: what an event does to the state of
  the world. `event_type_effect` (an event type's effects: the role whose
  entity changes, the state -- a world's definition, or `État vital` /
  `Statut` --, and the value it takes: a choice, an integer set or added, or
  the entity of another role; they pre-fill an event's proposal).
  `attribute_change` gains `event_id` (the event that made a change) and
  `idx_attribute_change_event`. `lore_entry_row` is rebuilt, its
  `row_table` CHECK gaining `event`, `event_participant`, `attribute_value`
  and `attribute_change`. `migrate_v2_26_event_effects.py` writes no data,
  refuses a database older than v2.25, and moves `schema_meta` to v2.26.
- **v2.25** — TICKET-0114, BRIEF-0114-D: the journal drops what it no
  longer reads. `event` is rebuilt without `type` (a type's `domain` now),
  `knowledge_status` (who knows an event is its fact's knowledge and
  scopes), `has_magic_impact`, `consequences` and `occurred_at` (no reader,
  no value); `type_id` is required and `quantity` checked (1 or more);
  `idx_event_type` is added. `event_entity` is dropped (its rows became
  `event_participant` at v2.24). `migrate_v2_25_event_columns.py` first
  types any event left untyped exactly as v2.24 does, refuses a database
  older than v2.24 or an `event_entity` row no participant twins, and moves
  `schema_meta` to v2.25.
- **v2.24** — TICKET-0114, BRIEF-0114-A: the event journal's vocabulary.
  `event_type` (a world's type of event: its name, its domain -- one of the
  seven former categories --, whether it counts a quantity, enters the
  chronicle, is kept secret by its participants by default; retired never
  deleted), `event_type_role` (its roles, in order; a role may accept a
  sorte), `event_type_role_type` (the entity types a role accepts),
  `event_type_scope` (who learns an event of it: its place, everyone, the
  acquaintances or the faction of a role, at a level), `event_sorte` (a
  world's anonymous kinds), `event_participant` (who took part, in which
  role: an entity or a sorte) and `condition_node_filter` (an `event`
  leaf's filters on the other roles). `event` gains `type_id` and
  `quantity`, `agenda_step` gains `started_at`; `condition` and
  `condition_draft` are rebuilt with the role `failure`, `condition_node`
  with a `since` column.
  `migrate_v2_24_event_journal.py` types every event by its former category
  (the world's type named after it, one role « Impliqué »), moves its
  `event_entity` rows into `event_participant`, gives it its fact (a
  `world` default at `knows` when it was `public` or `confirmed`), refuses
  a database older than v2.23 and moves `schema_meta` to v2.24.
- **v2.23** — TICKET-0113, BRIEF-0113-B: no table change. The condition
  form `vital_status` is retired: its leaves become `attribute` leaves
  reading the system attribute `sys:vital_status` (`target_key`), subject
  and `value` kept. `attribute` reads one attribute of its subject -- any
  entity the attribute applies to -- and compares it to a label (`value`),
  an integer (`threshold`, « or more ») or an entity (`target_entity_id`, or
  none for anyone). `migrate_v2_23_attribute_leaves.py` converts the
  leaves, refuses a database older than v2.22 and moves `schema_meta` to
  v2.23.
- **v2.22** — TICKET-0113, BRIEF-0113-A: the state of the world.
  `attribute_definition` (a world's attribute: its name, its kind --
  `choice`, `integer` or `entity` --, its default, hidden or not, active or
  retired), `attribute_definition_type` (the entity types it applies to, and
  those an `entity` value may name), `attribute_choice` (a choice's labels,
  one the default, retired never deleted), `attribute_value` (one entity's
  value) and `attribute_change` (its history, append-only, each row a
  `correction` or a `changement`) are added. The states the canon already
  keeps are read in place as system attributes, never copied.
  `migrate_v2_22_attributes.py` creates the five tables empty, refuses a
  database older than v2.21 and moves `schema_meta` to v2.22 only.
- **v2.21** — TICKET-0112, BRIEF-0112-B: the condition interpreter's
  journal. `condition_draft` (one row per proposal: the creator's
  instruction for one condition of an offer, what the model answered and
  code made of it, its outcome -- proposed, needs a name picked, refused,
  unavailable, unparsable, then inserted, discarded or saved with the offer,
  and whether it was saved as proposed) is added, without `world_id` and
  without FK. `migrate_v2_21_condition_draft.py` creates it empty and
  refuses a database older than v2.20.
- **v2.20** — TICKET-0111, BRIEF-0111-C: the condition language. `condition`
  (one per owner and role: an offer's eligibility, an offer step's or an
  agenda step's prerequisite or completion) and `condition_node` (a tree of
  `all`/`any`/`not`/`at_least` connectors over leaves carrying one form, its
  subject, target, threshold and value) are added; `agenda_step_requirement`
  and `quest_offer_requirement` are dropped, every row converted into a leaf
  of `all`, in its insertion order, judged on the one who acts.
  `quest_completed` becomes `quest_state` with the value `completed`; the
  forms `item_held` and `vital_status` are new. No CHECK names a form any
  more: the vocabulary is the writer's (`writes.conditions`).
- **v2.19** — TICKET-0110, BRIEF-0110-A: debts. `debt` (debtor, creditor,
  a faction creditor's contact, origin, reason, secrecy, its fact, status
  open/settled/forgiven -- never deleted) and `debt_term` (money, items, a
  fact to deliver, a skill to teach) are added. `agenda_step_requirement`'s
  and `quest_offer_requirement`'s two CHECKs gain `has_debt_to` and
  `no_debt_to` (an entity target). `quest_offer.contact_entity_id` and
  `quest_economy.debt_fact_relation`/`debt_skill_relation` are added. The
  relation type `debt` is retired in code. `migrate_v2_19_debts.py`
  rebuilds the three tables whose CHECK changes, adds the column, creates
  the two tables, and refuses a database older than v2.18.
- **v2.18** — TICKET-0109, BRIEF-0109-A: objects held in quantity, quest
  terms, the quest economy. `item` becomes a kind: `owner_id`,
  `location_id`, `equipped` and `ck_item_equipped_owner` dropped, `value`
  added (default 1). `item_holding` (who holds how many; a character, a
  faction or a place), `quest_offer_term`, `quest_term`, `quest_economy` are
  added, and `quest.settled_at`. `migrate_v2_18_quest_terms.py` gives each
  item one holding for its owner, else its place, rebuilds `item` from the
  model, creates the four tables, and refuses a database older than v2.17.
- **v2.17** — TICKET-0108, BRIEF-0108-A: quest offers and quests.
  `quest_offer`, `quest_offer_step`, `quest_offer_requirement` and `quest`
  are added. `agenda_step_requirement`'s two CHECKs gain four forms
  (`has_met`, `faction_member`, `skill_rank_gte`, `quest_completed`), which
  only the creator authors; `quest_offer_requirement` carries the same two
  CHECK texts. `migrate_v2_17_quests.py` rebuilds `agenda_step_requirement`
  from the model (rows copied), creates the four tables, and refuses a
  database older than v2.16.
- **v2.16** — TICKET-0107, BRIEF-0107-A: NPC skill sheets and skills
  learned from a master. `skill_definition.requires_master` (default 0) and
  `skill.taught_by_id` (FK `entity`, nullable) are added; an NPC holds skill
  rows. `character.physical_tier` is dropped: `migrate_v2_16_npc_skills.py`
  turns every NPC's non-zero tier into its `physical` row
  (`TIER_TO_RANK`), refuses a database older than v2.15 or a SQLite older
  than 3.35.
- **v2.15** — TICKET-0106, BRIEF-0106-A: a skill has a rank and points.
  `skill.tier` (-1..2) becomes `skill.rank` (0..5: Inexpérimenté, Initié,
  Apprenti, Confirmé, Expert, Maître) plus `skill.xp`; the dice modifier is
  `skill_ranks.RANK_MODIFIERS[rank]` (-1, 0, +1, +2, +2, +3), so each
  former tier keeps its roll. `skill_system` and `skill_definition` gain
  `points_to_rank_1..5` (NULL = inherit); `skill_rank` holds a world's rank
  names and default points. `migrate_v2_15_skill_ranks.py` rebuilds the
  three skill tables from the models (tier -1/0/1/2 -> rank 0/1/2/3, xp 0),
  creates `skill_rank` empty, and refuses a database older than v2.14.
- **v2.14** — TICKET-0105, BRIEF-0105-A: what a character keeps of a fact.
  `passage` (one row per character and location, with the last time the
  character was there) and `rencontre.last_at` (the last contact of a pair,
  nullable in SQL). `migrate_v2_14_passage.py` gives every one-participant
  `tenue` fact with no default the `rencontre` default its facet now
  presets, dates every encounter with the migration's own time, fills
  `passage` from current locations, NPC schedules and visits, and refuses a
  database older than v2.13.
- **v2.13** — TICKET-0103, BRIEF-0103-A: `lore_usage_event`, the Lore
  shell's usage journal (one row per writing or consultation step, with its
  payload and model exchanges, grouped by `attempt_id`). No `world_id` and no
  FK (I1): it outlives a deleted world. `migrate_v2_13_lore_usage.py` creates
  it empty and refuses a database older than v2.12.
- **v2.12** — TICKET-0101, BRIEF-0101-D: `borde`, the geographic link that
  touches a zone. `idx_relation_oriented_social` is rebuilt with the
  predicate `type NOT IN ('connects_to','borde','controls')`;
  `migrate_v2_12_zone_borde.py` retypes every `connects_to` touching a
  location that already has an active child to `borde` in place (row and
  fact history kept), reports what already sits in a zone without moving
  it, and refuses a database older than v2.11. No table or column change.
- **v2.11** — TICKET-0098, BRIEF-0098-B: the lore writing path's source
  record — `lore_entry` (the creator's statement, the clarification
  questions and her answers) and `lore_entry_row` (one row per canon row a
  commit created or updated). Additive, zero rows;
  `migrate_v2_11_lore_entry.py` refuses a database older than v2.10.
- **v2.10** — TICKET-0097, BRIEF-0097-G: `knowledge.subject` and
  `idx_knowledge_subject` dropped. `migrate_v2_10_drop_knowledge_subject.py`
  refuses to run before v2.09, and while a row's subject is neither
  `creator_meta`, nor its fact's content, nor backed by a participant.
- **v2.09** — TICKET-0097, BRIEF-0097-A: knowledge identity by fact —
  `idx_knowledge_entity_fact`, a UNIQUE index on `knowledge(entity_id,
  fact_id)`, and `discoverable_detail.fact_id` (nullable FK to `fact`).
  `migrate_v2_09_knowledge_identity.py` refuses a world whose `subject`
  spreads over several facts (`creator_meta` excepted), absorbs duplicated
  `(entity_id, fact_id)` rows into their highest-level twin (history
  appended), gives every `npc:<id>` fact its entity as participant (and the
  identity token as content for a uuid id), and rekeys `knowledge` day gates
  from a subject to its fact id. `knowledge.subject` is untouched; v2.10
  drops it.
- **v2.08** — TICKET-0095, BRIEF-0095-A: the K1 review record —
  `day_mention_choice_candidate` and `day_mention_choice_evidence` (a
  choice's candidates and evidence as rows, backfilled from the JSON
  columns, which stay as an audit copy) and `day_mention_review`
  (append-only, zero rows).
- **v2.07** — TICKET-0094, BRIEF-0094-A: `day_mention_choice`, the
  H2 choice record (additive table, two indexes, zero rows).
- **v2.06** — TICKET-0091, BRIEF-0091-I: lore as facts — relocation and
  drop. Every filled prose cell became one descriptive `fact` (text
  unchanged, outer whitespace trimmed only, L2), `created_by =
  'migrate_v2_06'`, the source entity as its one participant:
  `entity.description` -> `description` (`world`/`knows` default when
  `entity.is_public`), `character.appearance` -> `physique` (`rencontre`/
  `knows`, scope_id = the character), `character.backstory` -> `histoire`,
  `character.aversion` -> `aversion`, `character.secrets` -> `histoire` plus
  one `knowledge` row for the character itself (`subject='creator_meta'`,
  `level='unaware'`, `is_secret=1`), `faction.philosophy` -> `doctrine`
  (`world`/`knows`), `faction.internal_structure` -> `organisation`,
  `faction.internal_tensions` -> `tension`, `faction.goals` -> `visee`,
  `faction.aversion` -> `aversion` (no default unless stated), and each
  `location_subculture` row -> `coutume` with `aspect = lower(trim(key))`
  and a `location`/`knows` default at the location unless `is_hidden`. On a
  prod copy: 1197 facts (318 / 181 / 180 / 167 / 35 / 46 / 43 / 46 / 43 /
  42 / 96 in that order), 595 defaults (363 world, 181 rencontre, 51
  location), 35 `creator_meta` rows. Dropped: the ten columns
  (`ALTER TABLE ... DROP COLUMN`; `faction.scope` stays, a mechanic) and
  the `location_subculture` table with `idx_location_subculture_key`.
  D3b' control query printed, not merged: 78 groups of identical
  `(world_id, facet, content)` among the migrated facts. Migration:
  `scripts/migrate_v2_06_lore_as_facts.py`, one transaction, post-checks
  (one fact per filled source cell) before any drop; idempotent — a second
  run prints zeros.
- **v2.05** — TICKET-0091, BRIEF-0091-A: facets, encounters table, fact
  chokepoint. `fact` gains `facet TEXT` and `aspect TEXT` (`ALTER TABLE ...
  ADD COLUMN`, no CHECK — the vocabulary is the code registry
  `src/world_engine/facets.py::FACETS`, Q2a). Typed facts backfilled:
  `lien` where `relation_id` is set (298 on a prod copy), `evenement` where
  `event_id`, `loi` where `world_law_id` (0 each); free facts stay NULL (316
  on a prod copy) — NULL means "predates TICKET-0091" and
  `writes/facts.py::create_fact` now refuses it. `fact_default`'s
  `ck_fact_default_scope_type` widened to
  `('world','faction','location','rencontre')` by a table rebuild — the
  first of the series: new table from the model's DDL, every column of
  `PRAGMA table_info(fact_default)` copied, old table dropped, rename,
  `idx_fact_default_unique` and `idx_fact_default_fact` re-created; FKs on
  throughout; row count checked equal before COMMIT (0 rows on prod).
  New non-canon tables: `rencontre` (encounter registry, one row per
  unordered pair, `idx_rencontre_pair` unique, `idx_rencontre_hi`) and
  `unresolved_mention` (name-resolution worklist,
  `idx_unresolved_mention_world_open`); both born empty, no JSON column.
  Migration: `scripts/migrate_v2_05_facets_encounters.py`, one
  transaction, post-checks before COMMIT (fact_default row count, no typed
  fact with NULL facet); idempotent — a second run prints zeros.
- **v2.04** — TICKET-0090, BRIEF-0090-b: perceiver-oriented relations.
  New partial unique index `idx_relation_oriented_social` ON
  `relation(entity_a_id, entity_b_id) WHERE type NOT IN
  ('connects_to','controls')`: at most one social row per oriented pair
  (A->B and B->A are independent rows); `CREATE INDEX` only, no table
  rebuild. Orientation normalization: every social row is now
  `direction='a_to_b'` with `entity_a` the perceiver — the 14 `b_to_a` rows
  had their endpoints swapped and the 67 `mutual` rows were each split into
  two rows (the original plus a mirror with the same `type`, `intensity`,
  `notes`, `visible_to_b`, `created_at`, `last_evolved_at`); every changed
  row records its previous endpoints and direction in `change_history`
  (`{"migration": "v2.04", "was": {...}}`; a mirror carries `split_from`).
  Lien facts: one typed `fact` per social relation (240 on a prod copy),
  content `"{name_a} éprouve « {type} » envers {name_b}."`,
  `default_level='unaware'`, `created_by='migrate_v2_04'`. The 2
  `connects_to` edges without a fact were backfilled with v2.00's content
  and `default_level='knows'`. The 40 `a_to_b` rows with
  `visible_to_b=TRUE` were converted into 40 `knowledge` rows for
  `entity_b` on the lien fact (`level='knows'`,
  `source='migrate_v2_04 (visible_to_b)'`); the 6 `b_to_a` TRUE rows are
  reported by name, not converted; the 67 `mutual` values are dropped.
  `relation.visible_to_b` is NOT dropped — the column stays, read by no
  play path, for one ticket. `controls` rows are untouched. Migration:
  `scripts/migrate_v2_04_oriented_relations.py`, one transaction,
  pre-checks (unknown direction, duplicated oriented pair, a social
  relation with two facts) and post-checks before COMMIT; idempotent — a
  second run prints zeros and changes no row.
- **v2.03** — TICKET-0084, BRIEF-0084-e: `world.magic_status` dropped —
  the ticket's only destructive step, its own migration, its own commit.
  The column had no reader, no creator surface, and one writer
  (`scripts/seed_pilot.py`); `skill_system` row presence now answers "does
  magic exist here" (B3), and a world-level magic column would have offered
  a second, conflicting answer to the same question. `location.magic_status`
  is untouched — it keeps its documented posture (unplugged from prompts by
  D3, stored shape kept). Migration:
  `scripts/migrate_v2_03_drop_world_magic_status.py`
  (`ALTER TABLE world DROP COLUMN magic_status`, same technique as
  `migrate_v1_40_drop_character_faction_id.py`); idempotent — reports the
  column already absent and exits 0 on a second run; prints every world's
  prior value before dropping, and checksums `id`/`name`/`is_active`/
  `current_phase` before and after, aborting on any mismatch rather than
  repairing. Destroyed values (dev DB, 11 worlds): `verkhaal`/Verkhaal =
  `awakening`; all 10 other worlds = `dormant` (the schema default, never
  set by a creator). New G1 check: `verify/checks/no_world_magic_status.py`,
  which also asserts `location.magic_status` is untouched, so the check
  cannot pass vacuously.
- **v2.02** — TICKET-0084, BRIEF-0084-c: `skill_resolution`, the action
  lexicon's audit trail. One new table: `skill_resolution` (`id, world_id,
  conversation_id, surface_form, verdict, base_domain, skill_definition_id,
  created_at`; `ck_skill_resolution_verdict` restricts `verdict` to
  `'base'|'matched'|'unmatched'`; `ck_skill_resolution_shape` enforces the
  per-verdict column shape — `base` carries `base_domain` only, `matched`
  carries `skill_definition_id` only, `unmatched` carries neither;
  `idx_skill_resolution_world_verdict`, `idx_skill_resolution_conversation`).
  Append-only: no UPDATE site, no DELETE site, enforced by
  `verify/checks/skill_resolution_append_only.py`, which also confirms the
  table is absent from `canon_write_policy.txt`'s `[CANON_TABLES]` — it is
  telemetry, not canon, same posture as `day_mention_resolution`/
  `observation_run`. The clamp formerly sealed inside
  `cockpit/play_physical.py::_arbitrate` moves to the new shared module
  `src/world_engine/skill_lexicon.py`: `judge` (pure, no DB) classifies an
  arbiter's raw domain string against the base domains and the world's
  `skill_definition` catalogue — `base` (a base domain), `matched` (a
  catalogue skill, `skill_definition_id` set), or `unmatched` (clamped to
  the `physical` fallback, never refused, never surfaced to the player — a
  hole in the world for Creation's gaps view, BRIEF-0084-d); `record`
  inserts the verdict; `lexicon_terms` reads the world's skill names for
  prompt injection. `_arbitrate` itself stops clamping and returns the raw
  domain, including two literal failure sentinels (`__arbiter_error__` on
  a bad-JSON/Ollama-error/timeout, `__arbiter_empty__` on a blank domain
  field) so the recorded verdict tells "the arbiter failed" apart from "the
  arbiter named something unrecognised" — both still resolve the turn on
  `physical`, byte-for-byte as before this step. Migration
  (`scripts/migrate_v2_02_skill_resolution.py`) creates the table and its
  two indexes only, purely additive: zero rows created (post-check
  verified). The day chain is NOT wired to this table this round (L1): a
  resolution row is anchored by `conversation_id` alone, and the day-chain
  arm is paid for by the ticket that wires it.
- **v2.01** — TICKET-0084, BRIEF-0084-a: `skill_system`, the world-authored
  body of skill rules (magic, technology, ritual, ...). One new table:
  `skill_system` (`id, world_id, name, description, created_at, updated_at`;
  UNIQUE `(world_id, name)`; no `status`/`roll_spec`/any mechanical column —
  a world without magic owns no row). One new nullable column:
  `skill_definition.system_id`, FK to `skill_system(id)` ON DELETE
  RESTRICT, `idx_skill_definition_system` — NULL for every existing row
  (unaffiliated), set only by creator CRUD from here on.
  `ck_skill_definition_base_domain` and `BASE_SKILL_DOMAINS` are untouched:
  no fifth base domain, `system_id` is an axis orthogonal to `base_domain`.
  Creator surface: `GET/POST/PUT/DELETE /api/skill-systems`
  (`cockpit/crud/skills.py`) — `DELETE` is fail-closed (409 while any
  `skill_definition` still carries the system's id), the deliberate
  asymmetry with `DELETE /skill-definitions`, which deletes its dependents.
  `POST`/`PUT /api/skill-definitions` gain `system_id`, validated against
  the active world (422 otherwise); the existing tier-0 PC backfill on
  `POST` is unchanged. Migration (`scripts/migrate_v2_01_skill_system.py`)
  creates the table and the column only, purely additive: zero rows
  created, zero rows updated, zero rows deleted (post-check verified). Its
  reader (Creation-side grouping) ships in BRIEF-0084-b.
- **v2.00** — TICKET-0082, BRIEF-0082-d: `connects_to` facts, the
  known-reachability floor. No new tables or columns — data only. First
  version under the rollover convention decided at QUESTION-TICKET-0082
  (block 1): `MINOR=99 -> MAJOR+1, MINOR=00`. Migration
  `scripts/migrate_v2_00_connects_to_facts.py` inserts one typed `fact`
  (`relation_id` set, zero `fact_participant` rows — `ck_fact_spine_
  exclusive` forbids participants on a typed fact) per existing
  `connects_to` relation, `content` a generated French statement
  (`"{name_a} communique avec {name_b}."`), `default_level = 'knows'` —
  every edge arrives already known, so the knowledge-filtered graph is
  identical to the truth graph for every entity on arrival; behaviour
  preserved by construction, no default lowered by this step. History is
  sacred: the migration never touches a `relation` row (checksum-verified
  pre/post).
- **v1.99** — TICKET-0082, BRIEF-0082-c: `fact_default`, scoped default
  knowledge levels (G2a). One new table: `fact_default` (`id, world_id,
  fact_id, scope_type, scope_id, level, created_at, created_by`; CHECK
  `ck_fact_default_scope_type` — `scope_type IN ('world','faction',
  'location')`; CHECK `ck_fact_default_scope_shape` — `scope_id` NULL iff
  `scope_type = 'world'`; CHECK `ck_fact_default_level` — the six-value
  level vocabulary; UNIQUE `(fact_id, scope_type, scope_id)`). A faction
  scope uses the faction's `entity.id` directly (`faction.id` is already an
  `entity.id` FK) — no second column, no polymorphic type tag. Resolution
  (`src/world_engine/knowledge_resolve.py::resolve_knowledge_level`), most
  specific first: a stored `knowledge` row wins outright (including
  `'unaware'`); then the nearest `location`-scoped default up the entity's
  `parent_location_id` chain; then, across every ACTIVE faction membership
  (`left_at IS NULL`), the HIGHEST `world`-scoped default; then
  `fact.default_level` (always present, so resolution is total — never
  `None`). `resolve_levels_for_entity` is the batch companion consumed once
  per context assembly. Three readers now union stored `knowledge` rows
  with resolved defaults (`context.py`'s NPC-speak and player-knowledge
  blocks, `tick_context.py`'s full-interiority knowledge block) — a
  resolved default renders `is_secret=False`, `share_threshold=50`, never
  persisted as a `knowledge` row. Creator surface: `GET/POST
  /api/facts/{fact_id}/defaults`, `DELETE /api/fact-defaults/{id}`
  (`cockpit/crud/knowledge.py`) — a duplicate `(fact_id, scope_type,
  scope_id)` returns 409. Ships empty; the creator surface is its first
  writer. Migration (`scripts/migrate_v1_99_fact_default.py`) creates the
  table and its indexes only, no backfill.
  Numbering convention change (not schema-touching on its own, recorded
  here for provenance): `CLAUDE.md`'s schema-version-assignment clause was
  replaced with a total function (`MINOR` 00-99 rolls `MAJOR`, no
  escalation branch) — see `tooling/questions/QUESTION-TICKET-0082.md`.

- **v1.98** — TICKET-0082, BRIEF-0082-b: the fact spine, `knowledge`'s
  structural anchor. Two new tables: `fact` (`id, world_id, relation_id,
  event_id, world_law_id, content, default_level, created_at, created_by,
  change_history`; CHECK `ck_fact_spine_exclusive` — at most one of
  `relation_id`/`event_id`/`world_law_id` set; CHECK `ck_fact_default_level`
  — the six-value level vocabulary) is a typed row (already exists) or a
  free-standing proposition; `fact_participant` (`id, world_id, fact_id,
  entity_id, role, position`; UNIQUE `(fact_id, entity_id)`) carries a
  free-standing fact's arity — zero, one, or several entities, never a
  typed fact's (enforced in code, `writes/facts.py::attach_participants`,
  a rule spanning two tables no CHECK can express). No `entity_id` column
  on `fact`: an arity-1 fact is a nu spine plus one `fact_participant` row,
  exactly one way to say each thing. `knowledge.fact_id` (NOT NULL, FK
  `fact.id`, `idx_knowledge_fact`) anchors every existing and future
  knowledge row to the fact it is knowledge OF; `knowledge.subject` and
  `idx_knowledge_subject` are untouched — the ten identity-key readers keep
  matching on the string, cutover deferred to a successor ticket (named in
  `ARCHITECTURE_DECISIONS.md`). Migration
  (`scripts/migrate_v1_98_fact_spine.py`) backfills one free-standing fact
  per distinct `(world, subject)` pair reachable through existing
  `knowledge` rows, then rebuilds `knowledge` with `fact_id` populated —
  row count and a `(id, entity_id, subject, level, content, acquired_at)`
  checksum both asserted unchanged, rolled back whole on any mismatch.
  `writes/knowledge.py::write_knowledge`'s create path auto-creates a
  free-standing fact (`content = subject`) when no `fact_id` is supplied,
  so every existing create call site (creator CRUD, `_apply_mutation`'s
  `new_knowledge`/`resource_change`, the link-agent batch commit, PC-creation
  draft knowledge) keeps working unchanged against the new NOT NULL column.

- **v1.97** — TICKET-0081, BRIEF-0081-b: two new tables, `day_rewrite` and
  `day_mention_resolution` (decisions A2'/B2/J2) — the declaration rewrite
  becomes a load-bearing, persisted artifact instead of a per-call, thrown-
  away `ConcordanceResult`. `day_rewrite` (`id, world_id, pass_play_id,
  generation, rendered_text, created_at`; UNIQUE `(pass_play_id,
  generation)`; CHECK `generation >= 1`) holds one row per generation of one
  declaration's rendering — the literal text `day_plan_select.select_plan`
  and `day_plan.emit_plan` are actually handed, built by the pure
  `day_rewrite.render` (no model call). `day_mention_resolution` (`id,
  world_id, rewrite_id, ordinal, category, surface_form, kind, role_hint,
  verdict, entity_id, rung, cast_basis`; UNIQUE `(rewrite_id, ordinal)`;
  CHECK `category IN ('place','person','faction')`; CHECK `kind IN
  ('named','inferred')`; CHECK `verdict IN ('matched','cast','unmatched')`;
  a shape CHECK tying `verdict` to which of `entity_id`/`rung`/`cast_basis`
  must be set) holds the facts behind it, one row per resolved mention.
  **`ambiguous` is deliberately not a storable verdict** — an ambiguous
  mention 409s the plan route before any write, so a stored ambiguity would
  mean that guard was bypassed. Both tables are append-only: no UPDATE, no
  DELETE, ever (`verify/checks/day_rewrite.py`'s W2). Three named readers:
  the enriched `/api/day/{id}/plan` API return (`concordance.rewrite`), the
  resolve path (`day_rewrite.load_latest`, which replaces re-running the
  three extraction model calls at `/resolve` time), and post-hoc diagnosis.
  `plan_context` (`day_concordance.py`) and `emit_plan`'s `concordance_
  summary` parameter are retired, their behavior absorbed by `day_rewrite.
  render`. `pass_play.declared_action` stays write-once and untouched;
  `feasibility_veto`, `reconcile` and `narrate` keep reading the raw
  declaration (Scope OUT — separate chantiers). Migration:
  `migrate_v1_97_day_rewrite.py`.

- **v1.96** — Added `Index("idx_knowledge_subject", "subject")` to `knowledge`
  (`CREATE INDEX idx_knowledge_subject ON knowledge(subject);`). TICKET-0078,
  BRIEF-0078-a: the sole reader of this index is
  `day_plan._anchorable_subjects` — the knowledge-gate anchoring lookup that
  decides whether a model-proposed `knowledge` requirement's `target_key`
  matches a real, learnable subject before the requirement is allowed to gate
  a day-plan step. Index-only migration, no table rebuild:
  `migrate_v1_96_knowledge_subject_index.py`.

- **v1.95** — Widened `agenda.status`'s `ck_agenda_status` CHECK from
  `('active','completed','failed','abandoned')` to `('active','paused',
  'completed','failed','abandoned')`, and added `pass_play.agenda_id`
  (nullable TEXT, FK `agenda.id`, indexed `idx_passplay_agenda`). TICKET-0077,
  BRIEF-0077-a: the parked-plan socle — a player may now hold several day
  plans (`agenda` rows), each independently `active` or `paused`, so an
  unrelated declaration no longer forces a 409 demanding the standing plan be
  abandoned outright. `paused` is a NON-TERMINAL state and is deliberately
  absent from `_AGENDA_GOAL_CASCADE_MAP` (`writes/goals_agendas.py`) —
  parking a plan cascades nothing onto any linked `npc_goal`, unlike
  `failed`/`abandoned`. The one-active-per-character-owner invariant is
  unchanged and now enforced at BOTH canon-write sites that can produce an
  `active` agenda (`write_agenda` at creation, `write_agenda_status` at
  transition) — closing a pre-existing gap where `PATCH /agendas/{id}` could
  reactivate a second agenda without the guard. `pass_play.agenda_id` records
  which plan a given day advanced (written once, at plan time, never
  rewritten); NULL for every pre-v1.95 row and for a day that never reached
  plan emission, with `/resolve` falling back to the player's active agenda
  in that case — no backfill. Migration: `migrate_v1_95_parked_plans.py`
  (idempotent; rebuilds `agenda` to pick up the widened CHECK following the
  `migrate_v1_8_gatherings.py` table-rebuild precedent, and adds the new
  `pass_play` column/index).

- **v1.94** — Added `agenda_step.cost` (INTEGER, CHECK `cost IS NULL OR cost
  BETWEEN 1 AND 4`) and `agenda_step.domain` (TEXT), both nullable, and a new
  table `agenda_step_requirement` (`id`, `world_id`, `step_id` FK
  `agenda_step.id`, `type` CHECK `type IN ('knowledge','relation_gte',
  'resource','location_reachable')`, nullable `target_entity_id` FK
  `entity.id`, nullable `target_key`, nullable `threshold`, a per-type shape
  CHECK, unique index on `(step_id, type, target_entity_id, target_key)`, no
  `change_history`). TICKET-0075, BRIEF-0075-b: the plan-emission-and-budget
  step. `cost`/`domain` are NULL for every pre-v1.94 (NPC) step — no
  backfill; populated only by the new `day_plan.py` chain
  (`emit_plan`/`budget_cut`/`evaluate_requirements`) via the new
  `writes.write_day_plan`. THE POSITIONAL WALL (BRIEF-0074-a-amendment-1)
  holds: `agenda_step` gains no location column, and `location_reachable`
  stores its target on the REQUIREMENT row, never the step — a requirement
  states "the player must be able to reach L", a precondition on the player,
  never a position of an NPC. `location_reachable`'s evaluator resolves
  reachability via a NEW, day-local `connects_to` BFS reader
  (`day_plan._day_reachable_ids`, unbounded, origin included) rather than
  reusing an existing one — decision D1 (BRIEF-19) stands: this is (per
  `tooling/briefs/BRIEF-0075-b-amendment-1-location-reachable-reader.md`)
  roughly the SEVENTH independent `connects_to` reader in the tree, each
  shaped for its own caller, dedup reported but never acted on. New
  `PROMPT_REGISTRY` usage `day_plan` (`surface="play"`, `world_scoped=True`,
  `dry_run_capable=True`), seeded template `pt-day-plan`. `POST
  /api/day/{batch_id}/plan` emits and persists a plan (one model call, F1);
  the response never carries `agenda_id` or `step_id`.
  **No new columns (TICKET-0075, BRIEF-0075-d, resolution/narration):**
  `batch.local_summary`/`batch.final_result` are REPURPOSED, not added —
  confirmed zero readers and zero writers for both (D3) before reuse.
  `local_summary` now holds the day-narration draft; `final_result` holds
  the post-judge accepted prose (identical to `local_summary` when the
  Scope IN item 4 rewrite never fires, which is the expected case).
  `batch.message_to_claude`/`batch.claude_raw_response` stay untouched,
  still vestigial, still zero writers. `batch.status` gains one new value,
  `resolved_awaiting_review` (`writes.pipeline.BATCH_RESOLVED_STATUS`) —
  legal without a schema change since the column carries no CHECK
  constraint on its vocabulary.

- **v1.93** — Added `batch.day_number` (INTEGER NOT NULL DEFAULT 0) and a
  unique index `idx_batch_session_day` on `(session_id, day_number)`.
  TICKET-0075, BRIEF-0075-a, decision U1: the day IS the batch ordinal
  (decision L1), and the ordinal is an explicit column, scoped to the
  session — two sessions may each hold a "day 1". Allocated only by the new
  `writes.write_batch` (`max(day_number) + 1` per `session_id`, or `1` for
  a session with none); no update path exists. Purely additive: every
  existing `batch` row takes the column default, then the migration's
  backfill branch assigns real per-session ordinals before the unique
  index is created (dead in this project's state — `batch` was empty at
  migration time). This step also opens `Batch`/`PassPlay` to their first
  reader: `POST /api/day/declare`, `GET /api/days`, `GET /api/day/{id}`
  (new `cockpit/routes/day.py`), backed by `writes/pipeline.py`
  (`write_batch`, `write_pass_play`, `PASS_PLAY_STATUSES`). `declared_action`
  is write-once by construction — no update path exists anywhere. No
  resolution, plan emission, or model call of any kind is introduced by
  this step. New shell-native surface `/journee` (`frontend/src/journee/`),
  a sibling of Play/Création/Observation.

- **v1.92** — Added `npc_schedule` (standing per-phase location default: `id`,
  `world_id`, `npc_id`, `phase` CHECK `phase IN ('matin','apres-midi','soir',
  'nuit')`, `location_id`, nullable `standing_goal_id` FK to `npc_goal`,
  `created_at`, `updated_at`; unique index on `(npc_id, phase)`, index on
  `(location_id, phase)`; no `change_history` — curated config, same family
  as `location_type_catalog`/`world_law`) and `world.current_phase` (TEXT NOT
  NULL DEFAULT 'matin', CHECK against the same four-value vocabulary —
  creator-set day-cycle phase, advanced without a tick or a cascade).
  TICKET-0074, BRIEF-0074-a. `npc_schedule` is written ONLY via
  `writes.write_npc_schedule` (full-replace per NPC) and read ONLY via the
  new `schedule_reads.py` (`where_is`/`who_is_at`/`unresolved_npcs`) — the
  time-relative precedence resolving an NPC's phase-scoped location from a
  present-facts branch (gathering > current location > schedule > unknown)
  and a future-predictions branch (schedule > last known position >
  unknown). No `agenda_step` term in either branch, by design: an agenda
  states an objective, never a place (see
  `tooling/briefs/BRIEF-0074-a-amendment-1-no-agenda-term.md`). Sparse by
  decision (B1): no seeding, no backfill. Purely additive: every existing
  `world` row takes the column default.

- **v1.91** — Added `npc_goal.kind` (TEXT NOT NULL DEFAULT 'volition',
  CHECK `kind IN ('volition','standing')` and CHECK
  `kind <> 'standing' OR horizon = 'long'`). `standing` rows are background
  volition — an occupation, a trade, a pastime — with no terminal state,
  authored by creator CRUD only. Every in-scene reader now filters on `kind`
  explicitly: the dialogue goal block, the tick briefing and the initiative
  vote render `volition` only, and `_mutation_goal_change_close` can no
  longer match a standing row, so no model-proposed `goal_change` can close
  an occupation. Standing rows render in their own dialogue section
  (`POURQUOI TU ES ICI`) as a reason for presence rather than a current
  action, and add a separate `ici pour=` fragment to the initiative signal
  line. Purely additive: existing rows take the default.

- **(no schema change — applicatif addendum)** — TICKET-0072, BRIEF-0072-a:
  engine concurrency posture only, no table/column touched. Fixes the
  "database is locked" crash on every Play NPC turn: BRIEF-0044-f's explicit
  `BEGIN` listener made every SELECT hold a `SHARED` lock for the life of its
  transaction under the default rollback journal, and the Play request
  session (bound for the whole `StreamingResponse`) held one for an entire
  SSE turn, so the nested `Session(engine)` persisting the NPC line could
  INSERT but never COMMIT — promotion to `EXCLUSIVE` waited on the reader,
  exhausted the busy timeout, and raised. Fix, in `src/world_engine/db.py`'s
  connect listener: `PRAGMA busy_timeout=5000` (declared as
  `_SQLITE_BUSY_TIMEOUT_MS` rather than inherited from pysqlite's driver
  default) and `PRAGMA journal_mode=WAL` (declared as `_SQLITE_JOURNAL_MODE`),
  asserted at connect time and fail-closed on any unexpected mode
  (`_SQLITE_JOURNAL_MODES_OK = ("wal", "memory")`). WAL removes the
  reader-blocks-writer conflict at its root while leaving BRIEF-0044-f's
  transactional-DDL guarantee intact — re-proved by
  `scripts/test_ddl_atomicity.py`, run unmodified. New
  `tooling/verify/checks/sqlite_concurrency.py` is the fail-closed, AST-plus-
  driver proof (posture declared, posture effective, a reader does not block
  a nested writer's commit, and a rollback-journal counterfactual is proven
  to still fail — the vacuity guard). BRIEF-0072-d (E1) closes the second
  failure mode WAL alone did not: the request session, pinned to a read
  snapshot for the life of the SSE stream, could still fail a WRITE with
  `SQLITE_BUSY_SNAPSHOT` (same "database is locked" text, immune to
  `busy_timeout`) once any other connection had committed since the pin.
  Two sites wrote on `ctx.db` inside the stream — `play_stream.py:110`
  (`_perform_travel`) and `play.py:390` (`_join_gathering`, via a
  caller-owned nested session; `_join_gathering` itself keeps its original
  signature and its other two callers, decision H1) — both now run on a
  `Session(engine)` of their own. New
  `tooling/verify/checks/stream_session_readonly.py` is the fail-closed,
  AST-only proof: no direct write and no write-by-delegation on the request
  session across the four Play modules, a transitively-closed writer set
  reaching into `context.py`/`context_window.py`/`analyzer.py`/`gathering.py`/
  `prompt_store.py`, a fail-closed rule on any request-session expression
  passed to a callee outside that declared set, and a rule forbidding any
  `ctx.conv.<attr> = ...` assignment (autoflush measured `True` on this
  session — such an assignment would silently flush an UPDATE into the
  pinned transaction, invisible to every call-site rule). See
  `tooling/standards/ARCHITECTURE_DECISIONS.md` — "ENGINE — SQLITE WAL
  CONCURRENCY POSTURE".

- **(no schema change — applicatif addendum)** — TICKET-0054, BRIEF-0054-b:
  faction membership creator-side role reassignment + capacity chokepoint
  (decisions D2/E1). New `POST /memberships/{id}/role`
  (`cockpit/crud/factions.py`): close + reopen the membership with the new
  role, never an UPDATE (`faction_membership` stays INSERT-only /
  close-only, BRIEF-27) — `cover_role`/`is_primary`/`is_secret` carried
  over from the closed row; a no-op (same role, any casing) writes
  nothing; a closed membership 409s. `max_holders` becomes fail-closed on
  both creator paths (open a membership, reassign a role) via a new shared
  `writes/factions.py::role_capacity_state` accessor (built on
  `active_role_counts`, moved verbatim from `crud/factions.py`'s
  `_active_role_counts` and made public); the AI `role_change` effect
  (`cockpit/mutations.py`) now calls the same accessor instead of its own
  inline counting loop, with byte-identical reject-message text
  (`role_closed_vocab.py` passes unmodified). No `force` override —
  raising `max_holders` in the roles editor is the sanctioned escape
  hatch. `faction_membership` and `faction_role` are unchanged since v1.39
  (TICKET-0024).
- **(no schema change — applicatif addendum)** — TICKET-0054, BRIEF-0054-a:
  faction roster server-side rank ordering (decisions A1/B1). Read-only
  step: `GET /entities/{id}/faction-roster` (`cockpit/crud/factions.py`)
  now sorts its rows into three buckets — declared roles by
  `faction_role.position` ascending, then roles borne by active members
  but never declared (alphabetical, casefold), then members with no role;
  within any bucket, `is_primary` first then oldest `joined_at`. Two new
  read-only response keys, `role_position` and `role_declared`, ship on
  this route only — `_membership_dict` (the character sheet's
  "Appartenances" reader) is untouched. `faction_membership` and
  `faction_role` are unchanged since v1.39 (TICKET-0024).
- **v1.90** — TICKET-0051, BRIEF-0051-a: observation socle — five tables,
  no writer call site yet beyond `observation_writes.py` (no loop, no model
  call, no UI this brief). `observation_run` (`id, world_id, location_id,
  gathering_id, player_presence, max_beats, quiescence_limit, mj_narration,
  cooldown_beats, debt_weight, propensity_mode, model, status, stop_reason,
  started_at, ended_at`; CHECK on `player_presence` (absent/silent/active,
  only `absent` implemented — H2), `propensity_mode` (flat/relation_weighted),
  `status` (running/completed/stopped/failed), `stop_reason`). Append-only
  except its own one-way terminal transition (`close_observation_run`).
  `observation_run_template` — per-usage prompt id/version pinning (L),
  UNIQUE `(run_id, usage)`. `observation_beat` — one row per beat, explicit
  `outcome` (acted/silence/degraded/event, CHECK) never inferred from
  `actor_id`, UNIQUE `(run_id, beat_index)`. `observation_intent` — one row
  per NPC per beat, ALWAYS written including on a failed call (`call_status`
  CHECK: ok/parse_error/timeout/error), UNIQUE `(beat_id, npc_id)`;
  deliberately NO `not_selected_reason` column (M1) — `propensity`,
  `cooldown_active`, `debt_score`, `final_score` are stored and the reason is
  derived at read time by documented precedence. `observation_mutation_link`
  — provenance join back to `proposed_mutation` (never a column on that
  canon table), UNIQUE `mutation_id`. None of the five tables are in
  `canon_write_policy.txt`'s `[CANON_TABLES]` — observation telemetry, not
  durable world canon; single write chokepoint
  `src/world_engine/observation_writes.py`. `list_mutations` (the
  creator-facing proposal queue) gained a NULL-safe exclusion of
  `proposed_by = 'observed_scene'` rows — duplicate-detection paths are
  untouched, and no producer exists yet (the filter is over an empty set).
- **v1.89** — TICKET-0050, BRIEF-0050-a: `conversation_window_config` —
  creator-tunable NPC dialogue context window, one row per world.
  `id, world_id, word_budget, verbatim_turns, summary_enabled, updated_at`.
  FK `world_id -> world.id`; UNIQUE index on `world_id`. Defaults
  `word_budget=1200`, `verbatim_turns=6` (message rows, not exchanges),
  `summary_enabled=1` (M1). Metadata-config category, same family as
  `location_type_catalog`: no `change_history`, written ONLY via the
  upsert-one `writes.upsert_conversation_window_config`. Absence of a row
  is legal — the reader (`conversation_window.load_conversation_window_config`,
  new module) applies in-memory defaults and never inserts on read. This
  step ships the table, writer, and reader only; no prompt-assembly change
  — see briefs (b)-(e).
- **v1.88** — TICKET-0045, BRIEF-0045-a: `entity_trait` — materialized
  projection table for the trait registry (A1). Records which
  `entity_type` has checked which trait; the trait DEFINITION lives in
  code (`traits.py`, BRIEF-0045-b), never in this table.
  `id, entity_type_id, trait_key, created_by, created_at`. FK
  `entity_type_id -> entity_type.id`; UNIQUE on
  `(entity_type_id, trait_key)`; non-unique index on `entity_type_id`.
  `trait_key` is a plain TEXT column with no SQL CHECK enumerating the
  vocabulary — legality is a code-plane property verified by
  `trait_registry_projection.py` (BRIEF-0045-c) against `traits.py`, never
  duplicated into DDL. No `change_history` column: this is a projection,
  not history — a creator un-checking a trait is an `entity_type` DDL
  event recorded in `entity_type_history` (`trait_added`) instead. Ships
  with NO writer, NO reader, and NO seeded rows this step — "no structure
  without a reader" holds across the ticket, closed by the projection
  check landing in the same ticket (BRIEF-0045-c). Migration:
  `scripts/migrate_v1_88_entity_trait.py` (guarded, idempotent, table +
  index existence, no seed). `scripts/seed_trait_keys.py` seeds nothing
  into the table — it verifies the table exists and is empty and prints
  the five canonical trait keys (`describable`, `spatial`, `knowable`,
  `secretable`, `mutable_by_ai`) for operator eyeballing.

- **(no schema change — applicatif addendum)** — TICKET-0044, BRIEF-0044-e:
  rollback quarantine (B1) for runtime entity types. New
  `scripts/rollback_quarantine.py` (danger_class: destructive_data, manual
  — no hook, no scheduler, no boot integration): quarantine rebuilds each
  live `ext_*` table under `_orphan_ext_*` WITHOUT the entity FK (SQLite
  has no `ALTER TABLE DROP CONSTRAINT`; a table the old code cannot see
  would otherwise block its `entity` deletes under `PRAGMA
  foreign_keys=ON`), copies every row, drops the original, flips
  `entity_type.status` to `quarantined`, appends a `type_quarantined`
  history row (both the status and the event were already reserved by
  BRIEF-0044-b, so no CHECK constraint changed). `--restore` rebuilds
  `ext_*` WITH the FK restored; a row whose `entity` survived the window
  re-attaches, a row whose `entity` was deleted during the window is
  parked in `_orphan_lost_ext_*` (created on demand) and counted — never
  silently dropped — with the count recorded on the `type_restored`
  history row. `_orphan_ext_*` stays reconciliation-green throughout
  (pattern-accounted by `schema_reconcile.py`, BRIEF-0044-d). New
  `scripts/test_rollback_quarantine.py` (the B1 reader) exercises the
  full quarantine -> simulated entity-delete -> restore cycle against a
  scratch DB, 18/18 assertions green. Rollback contract now stated
  verbatim in `CLAUDE.md` and `tooling/standards/ARCHITECTURE_DECISIONS.md`
  — "ENTITY-TYPE CONSTRUCTOR — rollback quarantine (B1)".

- **(no schema change — applicatif addendum)** — TICKET-0044, BRIEF-0044-d:
  physical-table reconciliation, C2 plane 2. New `schema_reconcile.py`
  accounts every physical table as static (`SQLModel.metadata`),
  registered runtime (`entity_type.physical_table`, any status), or
  pattern-accounted `_orphan_ext_*` quarantine table (BRIEF-0044-e) —
  anything else is corruption or a failed constructor write. Extends
  `cockpit/app.py`'s existing plane-1 boot hook (BRIEF-0044-a) with a
  sequential, fail-closed plane-2 check; also runnable standalone as
  `python -m world_engine.schema_reconcile`. New static check
  `schema_reconciliation.py` guards the mechanism, never the live DB.
  Live-tested against the dev DB: a hand-created stray `ext_zzz` table
  fails the CLI and refuses boot, both naming it; dropping it restores
  green. See `tooling/standards/ARCHITECTURE_DECISIONS.md` — "SCHEMA
  VERSION — two-plane governance (C2), plane 2".

- **(no schema change — applicatif addendum)** — TICKET-0044, BRIEF-0044-f:
  engine transaction semantics only, no table/column touched. Fixes A1 (the
  BRIEF-0044-c "(CREATE + 2 INSERTs) are one transaction" guarantee), which
  did not hold: pysqlite's default driver auto-commits any pending
  transaction the instant a DDL statement runs, so a `CREATE TABLE` inside
  `engine.begin()` survived a later `rollback()` even though the row
  INSERTs around it correctly did not (see
  `tooling/questions/QUESTION-TICKET-0044.md`). Fix, sqlite-guarded in
  `src/world_engine/db.py`: `dbapi_connection.isolation_level = None` on
  connect (disables the driver's own BEGIN/COMMIT management) plus a new
  `engine`-instance `"begin"` listener issuing an explicit
  `conn.exec_driver_sql("BEGIN")`, so DDL now joins the surrounding
  transaction like any other statement. `PRAGMA foreign_keys=ON` and every
  existing `migrate_*.py`/`init_db.py` DDL path re-verified unaffected.
  New `scripts/test_ddl_atomicity.py` is the engine-level proof. See
  `tooling/standards/ARCHITECTURE_DECISIONS.md` — "ENGINE — TRANSACTIONAL
  DDL ON SQLITE, UNBLOCKS A1".

- **v1.87** — TICKET-0044, BRIEF-0044-b: `entity_type` + `entity_type_history`
  — socle registry and schema-birth history for the governed runtime-DDL
  constructor (A1, Dgov1). This is plane 2 of the C2 two-plane governance
  design (v1.86 shipped plane 1, `schema_meta`) — a separate concern, no
  write path to `schema_meta`. `entity_type` (world-scoped config,
  `location_type_catalog` family — plain PK, not the entity-extension
  shape): `id, world_id, name, slug, physical_table, status,
  write_authorities, ai_proposable, created_by, created_at`.
  `physical_table` is CHECK-constrained `GLOB 'ext_*'` (Dname1
  belt-and-suspenders); `status` is CHECK `active | retired | quarantined`
  (Ddrop1 soft-retire; `quarantined` reserved for BRIEF-0044-e). UNIQUE on
  `(world_id, slug COLLATE NOCASE)` and on `physical_table`.
  `write_authorities`/`ai_proposable` are Dgov1 reserved governance
  columns — shipped unpopulated, with NO reader until 0047, a deliberate
  ticket-spanning exception to "no structure without a reader" (avoids an
  ALTER on this central table every subsequent ticket). `entity_type_history`
  (append-only, `ledger` family — no `change_history` column, the rows ARE
  the history): `id, world_id, entity_type_id, event, definition_snapshot,
  physical_table, ddl_text, changed_by, created_at`. `event` is CHECK
  `type_created | trait_added | type_retired | type_quarantined |
  type_restored` — only `type_created` is produced at the socle, the rest
  reserved so 0045/BRIEF-0044-e need no ALTER. Both tables ship with NO
  writer and NO seeding this step — the governed runtime-DDL writer lands in
  BRIEF-0044-c (same ticket), which also adds both tables to
  `canon_write_policy.txt`. Migration: `scripts/migrate_v1_87_entity_type.py`
  (guarded, idempotent, table + index existence, no seed).
  — *BRIEF-0044-c (application layer, no schema change)*: the governed
  runtime-DDL writer lands — `writes/schema.py::create_entity_type`, the
  socle's third structural-write authority (D2), creator-invoked only. One
  transaction, all-or-nothing (A1): `CREATE TABLE ext_<slug>` (closed
  column-type enum, Dcol1; mandatory shared PK
  `id TEXT PRIMARY KEY REFERENCES entity(id)`; no destructive-DDL path
  exists, Ddrop1) + the `entity_type` row + the `entity_type_history`
  `type_created` row. `slug`/`col_name` pass a closed identifier validator
  (Dname1) — reserved-word rejection, mandatory `ext_` prefix single-sourced
  as `EXT_PREFIX`. `canon_write_policy.txt` closes on both tables:
  `entity_type`/`entity_type_history` join `[CANON_TABLES]`,
  `create_entity_type` is their sole `[ALLOWED_SITES]` entry. New fail-closed
  static check `runtime_ddl_guard.py` enforces CREATE-only, enum-typed,
  single-sourced DDL over the module. No row write into any `ext_*` table
  yet (0046/0047). No migration — no static table added.

- **v1.86** — TICKET-0044, BRIEF-0044-a: `schema_meta` static-plane schema
  version + fail-closed boot guard (C2 two-plane governance, plane 1).
  Singleton table `schema_meta` (`id INTEGER PRIMARY KEY CHECK (id = 1)`,
  `static_version`, `updated_at`) — migration-only infra, never canon; the
  only writer is `scripts/migrate_v1_86_schema_meta.py` (plus
  `scripts/init_db.py`'s virgin-head seed). New code-side constant
  `src/world_engine/schema_version.py::EXPECTED_STATIC_SCHEMA_VERSION` is
  the code's expected static version; the cockpit boot guard
  (`cockpit/app.py` startup) refuses to start when `schema_meta` is absent
  or its `static_version` disagrees with the constant. This is the STATIC
  plane only — the per-world runtime-type manifest (`entity_type`, plane 2,
  BRIEF-0044-b/d) is a separate concern with no write path to `schema_meta`.
  New static verify gate `tooling/verify/checks/schema_version_agreement.py`
  checks the constant against this file's doc header.

- **v1.85** — TICKET-0040, BRIEF-0040-a: `location_type_catalog` size
  templates. Two new nullable REAL columns, `default_width` and
  `default_height` (world-meters, same local coordinate space as
  `obstacle_vertex`) — the ONLY source of a location's birth bounds: code
  reads these, a model never produces a number. Applied ONCE, at creation
  (`crud/entities.py::_create_entity_core`) — never a live link; a template
  change is never retroactive. Both NULL or both set, enforced by
  `writes.upsert_location_type` (extended with keyword-only
  `default_width`/`default_height`, posture identical to `classification`:
  on an existing row, assigned only when the incoming value is non-NULL —
  a decided template is never overwritten with NULL); a type with no
  template leaves bounds NULL (no spatial mode). Seeded by
  `migrate_v1_85_location_type_templates.py`: `room` ONLY, `6.0 x 5.0`,
  only where both columns are currently NULL — no other type is seeded.
  `GET /api/location-types` and `POST /api/location-types` pass the two
  fields through.

- **v1.84** — TICKET-0039, BRIEF-0039-a: classified `location_type_catalog`
  registry — first step of spatial creation + door materialization. New
  table `location_type_catalog` (`id, world_id, name, classification, created_at`)
  with UNIQUE index `idx_location_type_catalog_name (world_id, name COLLATE
  NOCASE)`. One row per `location_type` string per world; `classification`
  (`interior` | `exterior` | NULL) is the ONLY interior/exterior signal in
  the engine — door derivation (BRIEF-0039-c) and street-access checks
  (BRIEF-0039-e) read it; NULL = not yet classified, inert until the
  creator decides (BRIEF-0039-b prompts on next use). Curated config, but
  NOT full-replace: a per-row upsert catalog written ONLY via the new
  `writes.upsert_location_type` (25th sanctioned canon-write site) —
  case-insensitive lookup by `(world_id, name)`, inserts if absent, updates
  `classification` only when the incoming value is non-NULL (a decided
  classification is never downgraded to NULL). Seeded by
  `migrate_v1_84_location_type_catalog.py`: the 7 known defaults (exterior:
  `city`/`district`/`natural`; interior: `building`/`room`/`underground`;
  NULL: `other`) plus every distinct non-null `location.location_type`
  value already in use per world not already covered by the defaults
  (seeded NULL, awaiting creator classification). No reader consumes
  `classification` yet — that lands later in the same ticket
  (BRIEF-0039-c/d/e), a deliberate ticket-scoped exception to "no structure
  without a reader".
  — *BRIEF-0039-e (application layer, no schema change)*: the first reader
  of `classification` lands — `spatial_author.location_classification(db,
  *, world_id, location_id)`, the ONLY interior/exterior reader (D1),
  resolving a `location_type` case-insensitively against
  `location_type_catalog`; NULL type, uncatalogued type, or unclassified
  type all resolve to None. `commit_region` (`routes/regions.py`) gains the
  E1 SOFT note: a BUILDING SHELL (interior with an exterior parent, or an
  interior root) with no live `connects_to` neighbour classified exterior
  appends `"Batiment '{name}' sans acces exterieur-public - aucune porte ne
  donne sur un lieu exterieur."` to the response's `notes` list — purely
  advisory, never blocking the commit, never mutating. Two new fail-closed
  G1 gates on the door_terminal.py/single_canon_write.py FAILURES idiom:
  `tooling/verify/checks/door_coverage.py` (every active `connects_to` edge
  between active locations carries both directed `door` rows) and
  `tooling/verify/checks/location_type_classified.py` (every active
  location's `location_type` is catalogued with a non-NULL classification).

- **v1.83** — TICKET-0037, BRIEF-0037-a: NPC group agent, first step —
  ephemeral staging substrate for batch NPC drafting, replacing the region
  wizard's retired NPC machinery (retirement itself is BRIEF-0037-d, last).
  New tables `npc_batch` (`id, world_id, status, scope JSON, npcs_total,
  npcs_done, created_at, closed_at`) and `npc_batch_row` (`id, batch_id,
  line_index, kind, payload JSON, row_status, created_at, updated_at`) with
  index `idx_npc_batch_row_batch`. Both join the EPHEMERAL stratum alongside
  `link_batch`/`gathering`/`pass_play`: never listed in
  `canon_write_policy.txt`, never a `proposed_mutation`, never
  creator-CRUD-reviewed as canon. `scope` carries the same
  BFS-region-descent shape as `link_batch` (`root_location_id`,
  `expanded_location_ids`) plus the creator's spec (`lines`,
  `group_brief`); `npc_batch_row.payload` carries the full per-NPC draft
  (grain: one row per NPC, not per pair — G1 sibling-tables decision, never
  a generalization of `link_batch`). Closed batches
  (`committed`/`abandoned`) are purged to a last-2 retention at cockpit
  startup via the newly shared `_purge_closed_batches` helper (parametrized
  over both agents' batch/row model pairs) — legal by construction for
  ephemeral plumbing, since long memory of a run lives in the append-only
  journal under `~/.world_engine/npc_agent_journal/` instead. No LLM call,
  no generation loop, no commit endpoint yet (0037-b/c). An open `npc_batch`
  and an open `link_batch` may coexist — each table enforces its own 409.

- **v1.82** — TICKET-0036, BRIEF-0036-a: NPC link agent, first step —
  ephemeral staging substrate for batch relation/knowledge authoring. New
  tables `link_batch` (`id, world_id, status, scope JSON, pairs_total,
  pairs_done, coherence_status, coherence_findings JSON, created_at,
  closed_at`) and `link_batch_row` (`id, batch_id, pair_a_id, pair_b_id,
  kind, payload JSON, row_status, created_at, updated_at`) with index
  `idx_link_batch_row_batch`. Both join the EPHEMERAL stratum alongside
  `gathering`/`pass_play`: never listed in `canon_write_policy.txt`, never
  a `proposed_mutation`, never creator-CRUD-reviewed as canon. Closed
  batches (`committed`/`abandoned`) are purged to a last-2 retention at
  cockpit startup — legal by construction for ephemeral plumbing, not a
  "history is sacred" exception, since long memory of a run lives in the
  append-only journal under `~/.world_engine/link_agent_journal/` instead.
  No LLM call, no pair enumeration, no commit endpoint yet (0036-b/c).

- **v1.81** — TICKET-0034, BRIEF-0034-a: fifth step of the spatial / Play
  mode workstream — inter-location door geometry, storage and creator
  authoring only (resolution, spawn and travel are BRIEF-0034-b/-c/-d). New
  table `door` (`id, world_id, location_id (FK entity.id),
  target_location_id (FK entity.id), x, y, created_at`) with UNIQUE index
  `idx_door_target (location_id, target_location_id)` — ONE ROW PER SIDE
  (A1): a passage between A and B is two rows, each in its own location's
  local space, paired by DERIVATION at arrival and made unambiguous by the
  index, not a defended invariant. TERMINAL BY CONTRACT: no table may take
  an FK on `door.id` while A1 stands — the A1 -> A2 escalation (one
  `passage` row carrying both endpoints) is a named deferral, triggered
  only by a second passage needed between the same pair of locations.
  `door` is the SPATIAL MANIFESTATION of a `connects_to` edge, never its
  source (B1): `write_location_doors` rejects a target with no active
  `connects_to` edge at write time; the play-side reader filters doors
  whose edge later disappeared — no cascade, no delete on either side.
  Curated config, same family as `faction_role`: no `change_history`,
  full-replace writes via new sanctioned site `writes.write_location_doors`
  (24th `writes/` package site). Per-location local coordinate space,
  identical to `obstacle_vertex`'s (origin top-left, y DOWN, 1.0 = one
  world-meter) — DISTINCT from `location.coord_x`/`coord_y` (world-map
  placement). No write-time geometry validation (bounds/obstacle
  containment): a write-time check could not stay true against later
  bounds/obstacle edits, so only a read-time fallback is sound
  (BRIEF-0034-b). Migration `scripts/migrate_v1_81_door_geometry.py`:
  purely additive, no data copy, no seed rows; guards check table
  existence and index existence INDEPENDENTLY, so a partially applied
  prior run completes only the missing part rather than skipping wholesale.
- **v1.80** — TICKET-0029, BRIEF-0029-a: first step of the spatial / Play
  mode workstream — intra-location wall geometry storage, no readers yet
  (collision endpoint is ticket 0030, canvas renderer is ticket 0032). New
  tables `obstacle` (`id, world_id, location_id (FK entity.id), created_at`)
  with index `idx_obstacle_location (location_id)`, and `obstacle_vertex`
  (`id, obstacle_id (FK obstacle.id), vertex_order, x, y`) with structural
  unique index `idx_obstacle_vertex_order (obstacle_id, vertex_order)` —
  two relational tables on the `agenda`/`agenda_step` precedent (A1),
  ordered vertex rows, never `(x,y,w,h)` in the schema (B2). Curated config,
  same family as `faction_role`: no `change_history`, full-replace writes
  via new sanctioned site `writes.write_location_obstacles` (B1).
  `location.bounds_width` / `bounds_height` (REAL, nullable) added — NULL =
  no spatial mode (C-b1). Per-location local coordinate space: origin
  top-left, y DOWN (canvas-native), floats, nominal unit 1.0 = one
  world-meter — DISTINCT from `location.coord_x`/`coord_y` (world-map
  placement, v1.78) (C1). Creator authors rectangles through a form (x, y,
  width, height); the endpoint expands `rect` shorthand into 4 clockwise
  vertices from the top-left corner, and is polygon-ready (generic
  `vertices` lists, >= 3, also accepted) (D'1). Migration
  `scripts/migrate_v1_80_obstacle_geometry.py`: purely additive, no data
  copy, no seed rows; guards check column existence on `location` and table
  existence for the two new tables INDEPENDENTLY, so a partially applied
  prior run completes only the missing parts rather than skipping wholesale.
- **v1.79** — TICKET-0025, BRIEF-0025-c (final corrective step): new table
  `goal_prerequisite` (`id, world_id, goal_id (FK npc_goal.id), type CHECK
  IN ('relation_gte'), target_entity_id (FK entity.id), threshold CHECK
  BETWEEN 1 AND 100`) with structural unique index
  `idx_goal_prerequisite_unique (goal_id, type, target_entity_id)`,
  `npc_goal.prerequisites` DROPPED (E1, K1 closed vocabulary now a schema
  CHECK, not just code validation). New link table `event_entity` (`id,
  event_id (FK event.id), entity_id (FK entity.id)`) with unique index
  `idx_event_entity_unique (event_id, entity_id)`, `event.involved_entities`
  DROPPED (E1 — real FK integrity for the first time; the JSON array had
  none). New table `prompt_variable` (`id, prompt_template_id (FK
  prompt_template.id), name`) with unique index
  `idx_prompt_variable_unique (prompt_template_id, name)`,
  `prompt_template.variables` DROPPED (E1). Migration
  `scripts/migrate_v1_79_structured_editor_tables.py`: read-only
  validation pass first (malformed prerequisite items, non-list
  `involved_entities`, or non-string-list `variables` abort the whole
  migration), then copies prerequisites/involved_entities/variables into
  the new tables — unresolvable `involved_entities` ids are SKIPPED and
  counted in the migration log, not fatal (historical events may
  reference deleted-world debris) — then drops the three columns, one
  transaction. New fail-closed verify check
  `tooling/verify/checks/json_ui_boundary.py` (G1): CRUD registry volet
  (zero `"kind": "json"` fields), source-access volet (zero
  `metadata_`/`Column("metadata"` outside comments), JSON-column volet
  (every `Column(JSON` in `models.py` is a named, justified entry in
  `JSON_COLUMN_ALLOWLIST`). This closes TICKET-0025: no UI-visible field
  is backed by a JSON column anywhere in the schema, enforced structurally
  going forward rather than by a CLAUDE.md note (the TICKET-0024
  duplication-bug lesson this ticket was built to prevent from recurring).
- **v1.78** — TICKET-0025, BRIEF-0025-b: `character.secrets` changed
  JSON -> TEXT (plain prose, B1 — no reader ever consumed structure);
  `location.coord_x` / `coord_y` (REAL) added, `location.coordinates`
  DROPPED (A1); new table `location_subculture` (`id, world_id,
  location_id (FK entity.id), key, value, is_hidden`) with structural
  unique index `idx_location_subculture_key (location_id, key COLLATE
  NOCASE)`, `location.subculture` DROPPED (C1 — `is_hidden` makes the
  secret slice structurally excluded instead of cohabiting with public
  keys in one blob); new table `world_law` (`id, world_id, position,
  text`) with structural unique index `idx_world_law_position (world_id,
  position)`, `world.fundamental_laws` DROPPED (D1 — resolves the
  string-vs-array shape inconsistency between the manual create form and
  the AI draft). Migration
  `scripts/migrate_v1_78_dedicated_json_columns.py`: read-only validation
  pass first (non-flat `subculture`, malformed `coordinates`, or
  non-string/non-list `fundamental_laws` abort the whole migration,
  nothing written), then rewrites `character.secrets` (dicts/lists ->
  indented JSON text, JSON strings -> unquoted text, NULL stays NULL),
  copies `subculture` entries into `location_subculture` rows (`hidden`
  key -> `is_hidden = 1`), `coordinates.x`/`.y` into `coord_x`/`coord_y`,
  and `fundamental_laws` (newline-split string or list) into
  position-ordered `world_law` rows — then drops the three columns, one
  transaction. `writes.write_location_subculture` /
  `writes.write_world_laws` (full-replace, curated config, same family as
  `faction_role`) are the sole write paths. `context.py`'s two subculture
  readers (NPC setting line, MJ perception slice) and `tick.py`'s two
  location-briefing readers now query `location_subculture` with
  `is_hidden = FALSE` at query construction — exclusion is structural,
  never instructional.

  **Annotation (BRIEF-0025-d):** the migration above never applied on the
  live DB — its "flat string/number dict" validation rejected 37 of 42
  locations. A read-only census of live data (2026-07-13, all 52
  locations, 11 distinct shapes) established the real `subculture` shape:
  a flat dict over a fixed 4-key vocabulary (`hidden` / `values` /
  `magic_phenomena` / `nexus_link`), each value `str | bool | list[str]`.
  BRIEF-0025-d widened the validator to accept `str | bool | int | float |
  list[str]` and added representational coercion (bool -> `"true"`/
  `"false"`; list[str] -> `", ".join(items)`, empty list -> no row); no
  data was edited. The migration then applied cleanly.
- **v1.77** — TICKET-0025, BRIEF-0025-a: `character.physical_tier`
  (INTEGER NOT NULL DEFAULT 0) added; new table `npc_price` (`id, world_id,
  entity_id (FK entity.id), tag, amount`) with structural unique index
  `idx_npc_price_tag (entity_id, tag COLLATE NOCASE)`. `entity.metadata`
  column DROPPED. Standing directive (TICKET-0025, motivated by the
  TICKET-0024 duplication bug): no UI-visible data lives in JSON — the two
  keys still read from `entity.metadata` (`physical_tier`, the NPC sheet
  "Carrure" and the opposed-roll reader; `price_list`, the Tarifs editor
  and seller-tariff prompt injection) move to relational storage; the raw
  "Metadata (JSON)" form field is removed. Migration
  `scripts/migrate_v1_77_metadata_extraction.py`: read-only validation
  pass first (any entity metadata key other than `physical_tier` /
  `price_list`, or either key on a non-character entity, aborts the whole
  migration, nothing written), then copies `physical_tier` into the
  `character` row and `price_list` entries into `npc_price` rows, then
  drops the column — one transaction. `writes.write_npc_prices`
  (full-replace, curated config, same family as `faction_role`) is the
  sole `npc_price` write path.
- **v1.76** — TICKET-0024, BRIEF-0024-d (corrective): new table
  `faction_role` (`id, world_id, faction_id (FK faction.id), name,
  description, max_holders, position, created_at, created_by`) with
  structural unique index `idx_faction_role_name (faction_id, name COLLATE
  NOCASE)`. Replaces the disconnected `faction.role_capacities` (JSON,
  v1.74/BRIEF-0024-a) — column DROPPED — and `entity.metadata['roles']`
  (JSON, BRIEF-31) — key stripped from every faction's metadata by the
  migration. A RECON-after-the-fact found BRIEF-0024-a built
  `role_capacities` unaware of the pre-existing `metadata['roles']`
  structure; this corrective merges both sources into one relational
  table (creator doctrine: informations in columns and tables, not JSON
  blobs). Migration `scripts/migrate_v1_76_faction_role_table.py`: copies
  `metadata['roles']` entries in array order, merges `role_capacities`
  limits by casefold name match, aborts the whole migration on any
  casefold collision inside a single faction's sources (nothing written),
  strips the metadata key, drops the column — one transaction.
  `writes.write_faction_role` (`mode="create"/"update"/"rename"/"delete"`)
  replaces `write_faction_role_capacities`; `mode="rename"` (T1)
  closes+reopens every ACTIVE `faction_membership` row whose true `role`
  casefold-matches the old name; `mode="delete"` (S1) is a guarded hard
  delete, blocked while any active membership still holds the role.
  `_apply_mutation`'s `role_change` effect now resolves against
  `faction_role` rows (Python `.casefold()` match — SQLite's `NOCASE`/
  `lower()` is ASCII-only and would mishandle accented French role names).
- **v1.75** — TICKET-0024, BRIEF-0024-c: `ledger.source_type` enum gains
  `tick` (M1) — written by completion-effect `ledger_transfer` legs inside
  `_apply_mutation`. `faction.role_capacities`'s DORMANT note flips to
  LIVE: read by `_apply_mutation`'s `role_change` effect. No column shape
  change — documentation-only schema touch (enum value + dormancy status).
- **v1.74** — TICKET-0024, BRIEF-0024-a: `faction.role_capacities`
  (nullable JSON, per-role membership caps — `{"<role>": <int limit |
  null>}`) and `npc_goal.prerequisites` (nullable JSON, completion gate —
  `[{"type": "relation_gte", "target_entity_id", "threshold": 1-100}]`, v1
  accepts ONLY `relation_gte`). Both columns are DORMANT this step: stored
  and creator-editable via this brief's editors
  (`writes.write_faction_role_capacities`,
  `writes.write_npc_goal_prerequisites`), read by no AI-path code yet —
  `role_capacities`'s AI-path reader is BRIEF-0024-c's `role_change`
  effect; `prerequisites`'s reader is BRIEF-0024-b's completion judge and
  tick briefing.
- **v1.73** — New table `goal_agenda_link` (TICKET-0020, BRIEF-0020-a): a
  many-to-many tie between `npc_goal` and the `agenda` intrigue(s) it
  serves (B3 grain: the AGENDA, never the step). `id, world_id, goal_id
  (FK npc_goal.id), agenda_id (FK agenda.id), created_at, created_by
  ('creator' or 'mutation:<id>'), detached_at (nullable), detached_by
  (nullable)` — no `change_history` column; the link's only transition is
  the soft detach, fully audited by the two detach columns (the
  `faction_membership.left_at` precedent). Indexes
  `idx_goal_agenda_link_goal (goal_id)`,
  `idx_goal_agenda_link_agenda (agenda_id)`, and a STRUCTURAL partial
  unique `idx_goal_agenda_link_active (goal_id, agenda_id) WHERE
  detached_at IS NULL` — at most one ACTIVE link per pair, a detached pair
  may be re-attached (`idx_membership_unique_active` precedent).
  `write_goal_agenda_link`/`detach_goal_agenda_link` (`writes.py`) are the
  ONLY constructors/mutators — the former validates both endpoints are
  `active` and belong to the same world and rejects a duplicate active
  pair; there is no delete helper. `write_agenda`'s owner check unlocks:
  an ACTIVE `character`-type entity is now a valid `agenda.owner_entity_id`
  alongside `faction` (location owners stay rejected); a `character` owner
  is capped at ONE active agenda at a time (one-active-personal-agenda
  invariant, enforced in the same helper) — factions keep unlimited
  concurrent agendas, unchanged. `write_agenda_status` gains the E2+M1
  cascade: when an agenda's PREVIOUS status was `active` and it transitions
  to `completed`/`failed`/`abandoned`, every linked goal (`detached_at IS
  NULL`) whose link to THIS agenda is its LAST still-active parent link
  (last-parent rule) transitions via `write_npc_goal_status`
  (`completed` -> goal `completed`; `failed`/`abandoned` -> goal
  `abandoned`), snapshotted with `changed_by='cascade:agenda:<id>:<status>'`;
  a goal with another active link to a still-active agenda survives; links
  are never detached by the cascade. The cascade fires identically for
  tick-approved transitions and creator CRUD overrides (both route through
  `write_agenda_status`). Delivered via
  `scripts/migrate_v1_73_goal_agenda_link.py` (new-table shape, no
  backfill). `canon_write_policy.txt` gains `goal_agenda_link` plus
  ALLOWED_SITES entries for the two new write helpers. Readers (tick
  briefings, dialogue provenance, per-NPC agenda types, `agenda_delegation`)
  and the cockpit surface are BRIEF-0020-b/c — this step is schema + writes
  only.

- **BRIEF-0019-a** — No schema change. `entity_creation` added to
  `proposed_mutation.mutation_type` (targets `entity`, `target_id` always
  null — the germ carries no id at all). Two-stage lifecycle: the tick (or,
  dormantly, a conversation — `analyzer.py` accepted the type before this
  step but had no payload branch) proposes a thin germ
  (`entity_type`/`name`/`concept`/optional `anchor`); approval PARKS it
  (`status` stays `approved`, response `pending_realization`) rather than
  writing canon — `_apply_mutation` gains NO branch for this type, the
  approve endpoint (`cockpit/app.py`) short-circuits before its savepoint.
  Realization is on-demand: the Création tab's "Créations en attente" strip
  triggers `POST /api/creations/{id}/generate` (pure — composes a French
  brief in code, reuses the existing write-free `generate_entity_draft` + L1
  goals chain, now factored into a shared `_generate_draft_with_l1` helper
  used by both this route and `/api/entities/generate`); the creator's own
  `create_entity` (`cockpit/crud.py`) commit realizes the entity, then a
  separately-committed guarded linkage (`_link_entity_creation`) stamps
  `payload.created_entity_id` and flips `status` to `applied` — a linkage
  guard failure never rolls back the entity commit. Collision guard (any
  active entity, any type) runs twice: emit-time in `tick.py` (an
  actives-name index built once per scope call, both scope types) and fresh
  again at approval (canon-existence, never `tick_id` — the 0014 doctrine).
  `ENTITY_CREATION_QUOTA = 1`, its own seen-counter outside
  `SCOPE_EVENT_QUOTA`/the agenda caps. No `connects_to` auto-wiring, no auto
  faction-membership — `anchor` is prose, never resolved to an id. New
  VERSION of `pt-world-tick-events` (the germ shape + rules), delivered via
  `scripts/apply_ticket_0019_prompt_updates.py` (append-version, the head
  exists since 0017). New verify rules 15-18 in
  `tooling/verify/checks/world_tick.py`: the per-NPC contract stays closed
  to this type; `ENTITY_CREATION_QUOTA` bounds the emit loop; `_apply_mutation`
  never constructs an `Entity(...)` row; `_link_entity_creation` visibly
  guards `mutation_type`/`status`/created_entity_id-absence before flipping
  to applied.

- **v1.72** — Two new tables, `agenda` and `agenda_step` (TICKET-0018,
  BRIEF-0018-a): structured faction intrigues the world tick advances and
  proposes. `agenda`: `id, world_id, owner_entity_id (FK entity.id, A2-ready
  — location/NPC owners deferred), title, status
  (active|completed|failed|abandoned), created_at, updated_at, change_history
  (JSON)` + index `idx_agenda_owner_status (owner_entity_id, status)`.
  `agenda_step`: `id, agenda_id (FK agenda.id), step_order, objective, status
  (pending|active|completed|failed), outcome, visibility_trace, created_at,
  updated_at, change_history (JSON)` + index `idx_agenda_step_agenda
  (agenda_id, step_order)` + a STRUCTURAL partial unique index
  `idx_agenda_step_one_active (agenda_id) WHERE status = 'active'` — at most
  one active step per agenda, enforced by SQLite (the
  `idx_membership_one_primary` precedent), never by discipline. The model
  never addresses a step or agenda by id: it names the agenda by TITLE
  (resolved against a per-call `agendas_index`, FACTION SCOPE ONLY — a
  location scope's index is always empty, A1 doctrine); the active step is
  derived in code. `write_agenda`/`write_agenda_step`/
  `write_agenda_step_status`/`write_agenda_status` (`writes.py`) are the
  ONLY constructors of either table, shared by `_apply_mutation`'s two new
  branches (`agenda_step_change`, `agenda_creation`) and the first dedicated
  non-entity creator-CRUD surface (`GET/POST /api/agendas`,
  `PATCH /api/agendas/{id}`, `PATCH /api/agenda-steps/{id}` — an "Intrigues"
  cockpit panel). Advancement is CODE at apply: `complete` activates the
  next pending step by `step_order`, or completes the agenda when none
  remain; `fail` fails the WHOLE agenda (no per-step branching; creator can
  reactivate via PATCH). `agenda_creation` writes one agenda + its ordered
  steps in a single SAVEPOINT (step 1 born active — the approval/authoring
  act IS the activation); duplicate-guarded by canon-existence (an ACTIVE
  agenda for the same owner + normalized title); `agenda_step_change` needs
  no such guard — its apply-side active-status stale check is strictly
  stronger. The faction-scoped tick briefing gains an `AGENDA EN COURS`
  section (title, active step's objective + visibility_trace, last 2
  completed outcomes). Prompt `pt-world-tick-events` gains an appended
  version enumerating the two agenda types as FACTION-SCOPE ONLY. Delivered
  via `scripts/migrate_v1_72_agenda.py` (new-tables shape) and
  `scripts/apply_ticket_0018_prompt_updates.py` (append-version). Verify
  gains rules 12-14 in `tooling/verify/checks/world_tick.py` (agenda types
  isolated to the scope normalizer; step/agenda/owner ids forced, never
  read from a payload; the partial unique index is structurally present)
  and new `canon_write_policy.txt` entries for the four write helpers plus
  the creator-CRUD `update_agenda_step` route.

- **v1.71** — New table `visit` (append-only, BRIEF-0016-a): `id, world_id,
  player_id, location_id, entered_at, present_npc_ids (JSON)` + composite
  index `idx_visit_player_location (player_id, location_id, entered_at)`.
  Anchors the player's last entry per location. `enter_scene`
  (`cockpit/app.py`) writes a row ONLY inside its existing genuine-transition
  guard (`if not open_g:`); a code-computed diff against the previous row
  (`_compute_return_delta`) — NPCs arrived/departed by set-diff of public
  presence, plus public events since — rides into the existing
  `mj_establishment` entry narration as a new `{changes}` block. Departed
  NPC names resolve from `Entity` without the alive/active filter (their
  absence is public information the player already witnessed); the event
  leg applies the SAME `knowledge_status IN ('public','confirmed')`
  structural filter as the only other Event reader (`context.py`) and is a
  forward-reader (empty until an event producer ships). First visit, or a
  visit with nothing to report, sends no `{changes}` block — the model
  never sees an empty header to embroider on. No backfill: the table is
  born empty, every location counts as a first visit once. Prompt
  `pt-mj-establishment` gains an appended version: the "no NPC named" rule
  is scoped so only NPCs cited in the CHANGEMENTS block may be named.
  Delivered via `scripts/migrate_v1_71_visit.py` (new-table shape) and
  `scripts/apply_ticket_0016_prompt_updates.py` (append-version). New
  verify check `tooling/verify/checks/visit_delta.py`: `visit` is
  append-only and constructed only from `cockpit/app.py`; the delta's Event
  query textually references `knowledge_status`.

- **BRIEF-0017-a** — No schema change. `event` gains its first two
  producers (the table existed since the founding schema, unused). A
  scope-level `world_tick` call (location/faction-scoped invocations only;
  `"npcs"`-scoped never produces one) proposes `event_creation` mutations,
  quota-bounded (`SCOPE_EVENT_QUOTA = 3`, `tick.py`) via a new prompt head
  `pt-world-tick-events` (`usage='world_tick_events'`, world_id NULL).
  `_apply_mutation` (`cockpit/app.py`) implements the `event_creation`
  branch — awakening the analyzer's dormant conversation-sourced channel
  (`analyzer.py:324-330`) at the same time, since both payload generations
  (the tick's closed shape and the analyzer's minimal shape) route through
  the same new `write_event` helper (`writes.py`, the sole `Event(`
  construction site). The model may propose `knowledge_status`
  secret|public only; `confirmed` is creator-reserved, accepted only at
  apply time. Duplicate guard (`_find_applied_duplicate`) is
  canon-existence — same normalized title + `location_id`, same world —
  extended to the conversation-sourced branch too (not just the tick
  branch), so a `--force` re-analysis can't double an event either. Faction
  briefings extend the full-interiority tick exception (raw
  `FactionMembership`, never `read_public_memberships`) to this surface,
  re-logged. Delivered via `scripts/apply_ticket_0017_prompt_updates.py`
  (HEAD-ABSENT branch, the 0014 shape). New verify rules in
  `tooling/verify/checks/world_tick.py` (9-11): `event_creation` never
  enters the per-NPC closed contract; `SCOPE_EVENT_QUOTA` exists and is
  referenced by the emit loop; `location_id` joins the forced-attribution
  field set.

- **BRIEF-0015-a** — No schema change. `npc_move` added to
  `proposed_mutation.mutation_type` (targets `character`, tick-only
  producer; `proposed_mutation.mutation_type` is unconstrained TEXT and
  `tick_id` already exists since v1.70 — no migration). Lifts TICKET-0014's
  L3 movement deferral: a ticked NPC may relocate along the `connects_to`
  graph, radius scaled STRUCTURALLY by the invocation's interval label
  (`INTERVAL_HOP_RADIUS`, `tick.py` — 1 hop for "quelques heures", 3 for
  "quelques jours", the origin's connected component for "quelques
  semaines"). New briefing section `OÙ TU PEUX ALLER`
  (`assemble_tick_context`) lists the reachable candidate set; destination
  resolution reads ONLY that same set (`_normalize_tick_item`), never all
  locations. `analyzer._MUTATION_TYPE_MAP` stays byte-identical — a
  tick-local alias map (`_TICK_TYPE_ALIASES`) carries the extra vocabulary
  so conversation analysis and overhearing can never propose movement.
  `npc_id`/`from_location_id` are forced code-side at emit (rule-3
  pattern); `to_location_id` is resolved against the candidate set.
  Apply side (`_apply_mutation`, `cockpit/app.py`): a stale-from gate
  (`character.current_location_id != payload.from_location_id`) covers
  duplicate re-approval, cross-run tick duplicates, and a manual move since
  the proposal in one canon check, while still allowing a later legitimate
  A->B->A move; the write routes through the new `write_character_location`
  helper (`writes.py`, no `change_history` — `character` has none, the
  mutation row is the audit trail) and `close_open_memberships` closes the
  NPC's open gathering regardless of player co-presence (Nia's locked
  decision). `_find_applied_duplicate`'s tick branch gains a mirror
  `npc_move` clause. Prompt updates delivered via
  `scripts/apply_ticket_0015_prompt_updates.py` (append-version, the
  `pt-world-tick` head already exists since 0014).

- **v1.70** — `proposed_mutation.tick_id` (TEXT, nullable) + index
  `idx_mutation_tick` (TICKET-0014/BRIEF-0014-b). Third `source_type` value
  `world_tick`: both `pass_play_id` and `conversation_id` stay NULL for it —
  `tick_id` is that source's anchor, one UUID per `run_world_tick`
  invocation, shared by every row it writes. New `proposed_by` value
  `local_ai_tick`. Purely additive: `scripts/migrate_v1_70_tick_id.py`
  (idempotent, no backfill — existing rows are born NULL). Read by the
  duplicate-application guard's new tick branch (`_find_applied_duplicate`,
  `cockpit/app.py`) and the review-queue `TICK ·xxxx` badge
  (`_mutation_dict`, `renderCard`).

- **BRIEF-0013-c** — No schema change. `goal_change` added to
  `proposed_mutation.mutation_type` (targets `npc_goal`) — closes the
  TICKET-0013 behaviour loop. Emit side (`analyzer.py`): the model already
  sees the NPC's active goals verbatim via the `TES OBJECTIFS` section
  carried in `injected_context.assembled_context`; `_normalize_to_schema`
  forces `payload.npc_id` to `conv.npc_id` in code (never model-chosen) and
  coerces `action` (`complete`|`abandon`|`create_short`) through a small
  alias map. Apply side (`_apply_mutation`, `cockpit/app.py`): `complete`/
  `abandon` match an ACTIVE goal (either horizon) by exact normalized
  description text via `write_npc_goal_status`; `create_short` always
  inserts a SHORT goal via `write_npc_goal` — horizon is hard-coded, O1
  structural, no payload field can override it. `_find_applied_duplicate`
  gains a `goal_change` branch (same conversation + action + normalized
  goal text) — the opposite asymmetry from `knowledge_change`, which stays
  excluded. Initiative vote (R1, `cockpit/app.py`): `_signal_line` appends
  `, objectif=« … »` (80-char truncation) from each candidate's most
  recent ACTIVE short-term goal — long-term goals never enter the vote.
  Prompt updates delivered via a new one-shot script,
  `scripts/apply_ticket_0013_prompt_updates.py` (mirrors
  `apply_ticket_0012_prompt_rewrite.py`): `pt-npc-dialogue` gains an
  OBJECTIFS directive; `pt-conversation-analysis` gains the GOAL_CHANGE
  rubric + a fifth worked example. `verify/checks/prompt_lean.py` updated
  (5 EXEMPLE markers, 4 rubric headers). TICKET-0013 is now complete;
  TICKET-0014 (world-tick) is the named successor.

- **v1.69** — New table `npc_goal` (NPC interiority — in-scene volition,
  TICKET-0013/BRIEF-0013-a): `id`, `world_id` (FK), `npc_id` (FK entity),
  `description` (NOT NULL, immutable after insert), `horizon` CHECK IN
  ('short','long'), `status` CHECK IN ('active','completed','abandoned')
  DEFAULT 'active', `created_at`, `updated_at`, `change_history` JSON
  DEFAULT '[]'; index `idx_npc_goal_npc_status` on `(npc_id, status)`. A
  changed goal is a closed goal plus a new row — status transitions are
  one-way (`active` -> `completed`|`abandoned`), never reopened. Two new
  `writes.py` helpers are the sole write chokepoints: `write_npc_goal`
  (insert, active) and `write_npc_goal_status` (history-append then
  transition; raises on any transition other than the two allowed ones).
  New creator CRUD: `GET/POST /api/entities/{id}/goals`,
  `POST /api/goals/{id}/status` — NPC characters only (422 on a player
  character or an invalid transition). Character-sheet "Objectifs" block
  (NPC sheets only). New `assemble_npc_context` section `TES OBJECTIFS`
  (`H_GOALS`), placed right after `QUI TU ES`: the most recent active long
  goal + the 2 most recent active shorts (read-side LIMIT, no write-side
  cap), omitted entirely when the NPC has no active goals. N1 structural
  boundary: `assemble_mj_context` never reads `npc_goal` — enforced by a new
  static check, `verify/checks/npc_goal_read.py` (module allowlist + a scan
  asserting zero `NpcGoal`/`"npc_goal"` references inside the MJ block).
  `canon_write_policy.txt` gains `npc_goal` as a canon table with the two new
  helper sites. Migration: `scripts/migrate_v1_69_npc_goal.py` (purely
  additive). Scope OUT this step: the goal generator, the vote signal, the
  `goal_change` mutation type, and the dialogue directive — all BRIEF-0013-b/c.

- **v1.68** — New table `prompt_version` (append-only prompt text history,
  TICKET-0011/BRIEF-0011-a): `id`, `prompt_template_id` (FK), `version_number`,
  `system_prompt`, `user_template`, `note`, `created_at`; UNIQUE index on
  `(prompt_template_id, version_number)`. "Current" = `MAX(version_number)`
  per head — no pointer column. `prompt_template` drops `system_prompt`,
  `user_template`, `version` (F1) — those columns' text was backfilled into a
  `prompt_version` v1 row per head first
  (`scripts/migrate_v1_68_prompt_version.py`). New sole read accessor
  (`prompt_store.current_prompt`/`get_version`/`list_versions`) and sole
  write shape (`writes.write_prompt_version`, C1 fail-closed placeholder
  validation), wired at every prompt-text consumer. New API:
  `PATCH /api/prompts/{id}/text`, `GET /api/prompts/{id}/versions[/{n}]`,
  `POST /api/prompts/{id}/versions/{n}/restore`. Seed (`upsert_prompt_template`)
  writes v1 only on a virgin head — never touches text again once a version
  exists (S2). The 6 `.format()` call sites (`region_author.py`,
  `entity_author.py`) normalized to the same chained `.replace()` mechanic as
  every other call site (H1) — one substitution mechanism repo-wide. New
  verify check: `verify/checks/prompt_version.py`.

- **BRIEF-0009-a** — No schema change. Write path for the `prompt_template.
  model` column that shipped at v1.67 (BRIEF-0008-a): `PATCH
  /api/prompts/{prompt_id}/model` (fail-closed validation against the live
  Ollama tag list) and `GET /api/ollama/models`. Seeded rows stay `model =
  NULL` (S-null).

- **v1.67** — Additive column: `prompt_template.model TEXT NULL` (BRIEF-0008-a).
  NULL = code decides (the existing per-usage default); non-NULL = creator
  override, consumed by the new `prompt_registry.effective_model(template,
  default)` resolver, now wired at every templated `chat`/`chat_stream` call
  site (`entity_author.py`, `region_author.py`, `analyzer.py`, `gathering.py`,
  `cockpit/app.py`'s conversation-start/join model bindings and the
  establishment-narration call), with one named exemption: the `/say` turn's
  `model = injected.get("model", DEFAULT_MODEL)` call path (`app.py`'s `say`/
  `_stream` and the pass-through helpers they call) — wiring it would encode
  a `template.model` vs `injected_context["model"]` precedence, deferred to
  the write-path chantier. Fixed the stale `usage` enum comment (8 values
  were missing, including `region_manifest_topup`). No write path for `model`
  exists yet; the column is born NULL everywhere and runtime model selection
  is bit-identical to pre-v1.67 behavior. New verify check:
  `verify/checks/prompt_registry.py`.

- **v1.66** — No new tables or columns. Application-layer: Personnage joueur
  create form + BRIEF-52 generate panel gated behind a dedicated `pjCreateOpen`
  toggle and a PJ-specific `+ Nouveau` button (`#pj-create-block`), matching
  the NPC inline collapse-by-default pattern; the skill Fiche (`#skill-main`)
  stays rendered by default. NPC author path and `#creation-new-row` hide-list
  untouched (BRIEF-60).

- **v1.65** — No new tables or columns. Data migration
  (`migrate_v1_65_pc_skill_backfill.py`): backfills the four base `skill`
  rows (`tier=0`, `change_history='[]'`, `skill_definition_id=NULL`) for
  every `character_type='player'` entity missing any of them; covers all
  worlds; idempotent; retrofits PCs predating the create-route seed
  (BRIEF-46) — e.g. `char-player` / Joran Vey. No NPC rows, no
  custom-skill rows, no existing row mutated.

- **v1.64** — No new tables or columns. World-scoped custom skill catalogue
  — authoring + creator CRUD (BRIEF-56), chantier 2 of BRIEF-55. Locked
  decisions: D2-attach-b (standalone author call, not folded into the
  world-bible call), D2-template-b (dedicated `pt-skill-catalogue`
  template, `usage='skill_catalogue'`, `world_id=NULL`), D2-delete-cascade
  (delete is always possible — never `ON DELETE RESTRICT`-blocked — but
  carries no separate `change_history` snapshot of the deletion event; the
  creator-side type-"Oui" confirmation modal is the sole safeguard, same
  idiom as world block deletion), D2-backfill-yes (a new definition
  backfills a tier-0 `skill` row onto every existing player character of
  the world, in the same transaction as the create — keeps the
  catalogue<->PC alignment that the arbiter lookup depends on total).
  `entity_author.generate_skill_catalogue_draft` (standalone sibling to
  `generate_world_draft`/`generate_player_draft`, NOT a `_TYPE_FIELDS`
  entry) proposes `{name, base_domain, description}` rows only — never a
  tier, never a structural id; `_normalize_skill_catalogue` drops nameless
  rows and rows whose `base_domain` doesn't resolve against
  `BASE_SKILL_DOMAINS` (case-insensitive match, no fifth domain invented).
  `POST /api/skill-definitions/generate` (`cockpit/app.py`) delegates only
  to that function, writes nothing. Creator-CRUD dedicated router
  (`cockpit/crud.py`, the `skill`/`discoverable_detail`/`ledger` shape, NOT
  the generic composite entity editor — `skill_definition` has no
  `entity_id`): `GET/POST/PUT/DELETE /api/skill-definitions`, all
  world-scoped via `_world_id(db)`; `POST` validates `base_domain ∈
  BASE_SKILL_DOMAINS` and `UNIQUE(world_id, name)` (409 on conflict) and
  performs the backfill insert in the same transaction; `PUT` re-validates
  the same way and, when `base_domain` changes, also updates the `domain`
  column on every dependent `skill` row so 2d6 bands/CHECK/display stay
  consistent; `DELETE` removes every dependent `skill` row then the
  definition in one transaction. New "Compétences" Création sub-tab
  (`index.html`): AI-generate panel pre-fills an editable draft list
  (accept/edit/discard per row, manual add), plus the existing-definitions
  list (inline rename/re-base/re-word, delete with the type-"Oui" modal).
  Closes the chantier-2 deferral noted in BRIEF-55/v1.63's CHANGELOG entry
  (creator CRUD surface, AI authoring, delete/rename UX, `description`
  reader still N/A for in-play readers — Scope OUT unchanged: no NPC-side
  custom skills, no per-PC subset, no `description` injection into any
  prompt).
- **v1.63** — World-scoped custom skill catalogue, table + both readers
  (BRIEF-55). New table `skill_definition` (world-scoped; `name` + one
  specialised `base_domain`, CHECK against the four base domains;
  `UNIQUE(world_id, name)` — a name is a stable per-world identifier).
  `skill.skill_definition_id` (nullable FK, `ON DELETE RESTRICT`) added:
  NULL for the four base-domain rows, set for a custom-skill row; the
  display name is read by join, never copied — rename-safe by construction.
  Decision 3: the three independently-declared four-literal domain tuples
  (`cockpit/app.py` `_PHYSICAL_DOMAINS`, `cockpit/crud.py` and
  `seed_pilot.py` `SKILL_DOMAINS`) are consolidated into one constant,
  `BASE_SKILL_DOMAINS` (`models.py`), all three now importing it. B1 seed:
  `create_player_character` (`cockpit/app.py`) and the pilot PC seed
  (`seed_pilot.py`) both seed one `skill` row per `skill_definition` of the
  PC's world, flat at `tier=0`, right after the four base-domain rows — the
  model never proposes a tier. Reader A (mechanical, structural/
  deterministic): the arbiter's candidate set is now `BASE_SKILL_DOMAINS`
  plus the active world's `skill_definition.name` values, injected into
  `pt-mj-arbiter` (bumped to v3) via a `{custom_skill_names}` placeholder
  (`"(aucune)"` when the world has none — byte-identical arbiter behavior in
  that case); the domain clamp is widened to match. A returned custom name
  resolves via its `skill_definition.base_domain`: the PC's `skill` row is
  looked up by `skill_definition_id` (not `domain`), its `tier` feeds
  `resolve_physical` keyed on the resolved `base_domain` — the same
  `base_domain` also gates the perception-discovery check, so a
  perception-specialised custom skill still triggers discovery. The
  base-domain lookup path gained `AND skill_definition_id IS NULL` so it
  deterministically excludes custom rows. Reader B (ambiance, probabilistic
  nudge): `assemble_mj_context`/`format_mj_context` (`context.py`) gained a
  `COMPÉTENCES PROPRES À CE MONDE` section listing the active world's custom
  skill names only (no description, no tier, no per-PC data), world-scoped
  at query construction, omitted entirely when the world has none. MJ
  narration only — NPC dialogue is untouched. Pilot fixture: two
  `skill_definition` rows (`Diplomatie`/composure, `Pistage`/perception),
  seeded onto the PC_TEST_2 skill-sheet test character. Scope-OUT (chantier
  2, not built here): no creator CRUD surface, no AI authoring, no delete/
  rename UX beyond the `ON DELETE RESTRICT` floor, no `description` reader,
  no NPC-side custom skills, no per-PC subset (B2). `delete_world_cascade`
  (`writes.py`) gained `skill_definition` in its direct world_id-scoped
  delete list (after the existing subquery-based `skill` delete) so a world
  block deletion still removes every row scoped to it.
- **v1.62** — No new tables or columns. World block deletion (BRIEF-54):
  `DELETE /api/worlds/{world_id}` (`app.py`) hard-deletes a world and every
  row scoped to it — entities, relations, knowledge, ledger, sessions,
  gatherings, conversations, proposed mutations, events, discoverable
  details, and the world row itself — via `delete_world_cascade`
  (`writes.py`), the first delete-side helper in that module and the sole
  documented exception to "History is sacred". The cascade sets `PRAGMA
  defer_foreign_keys = ON` on the transaction before any DELETE so the
  self-referential columns (`location.parent_location_id`,
  `faction.parent_faction_id`, `character.current_location_id`) resolve
  without nulling; `prompt_template` rows are deleted scoped to `world_id`
  only — the 13 global `world_id IS NULL` seeds are untouched — and the
  `user` table is never touched. `_activate_world_core` (`app.py`,
  delete-path only) extracts the existing deactivate-all → flush →
  activate-one logic so the route can re-resolve `is_active` onto a
  survivor without violating `idx_world_one_active`. The route is one
  atomic transaction: deleting the active world re-activates the
  most-recently-created survivor; deleting the last world returns
  `remaining: 0` and the frontend force-opens the existing
  `worldCreateOpen()` creation modal (client-side only — no server-side
  redirect mechanism exists or was added). Frontend: a delete button next to
  `#world-selector` opens a click-away-protected confirm modal (B2′) where
  `Supprimer définitivement` stays disabled until the creator types `Oui`
  exactly.
- **v1.61** — No new tables or columns. Gathering lifecycle reconciliation
  (BRIEF-53): `close_open_memberships` (`gathering.py`) extracts
  `migrate_npc`'s inline B1-repair close (select `gathering_member` rows
  for an entity with `left_at IS NULL`, set `left_at = now`, never delete)
  into a reusable helper — `migrate_npc`'s net behavior is unchanged. The
  creator-CRUD entity editor (`update_entity`, `cockpit/crud.py`) now calls
  it when a `character`'s `current_location_id` actually changes, or when
  `entity.status` transitions away from `"active"`; `delete_entity`'s
  soft-delete calls it unconditionally. Writes no canon (gatherings are not
  canon) — no `_apply_mutation`, no `proposed_mutation`, no
  `change_history`. Defensively, `_active_members` (`cockpit/app.py`),
  `assemble_npc_context`'s H_COMPANY roster query, and
  `assemble_mj_context`'s co-presents query (`context.py`) each gained a
  join to `Character` plus `entity.status='active' AND
  vital_status='alive'`, mirroring `_present_npcs` — an entity-vivacity
  filter layered on top of the unchanged `gathering_member.left_at IS NULL`
  membership predicate, not a replacement of it. Selected columns / return
  shapes of all three reads are unchanged.
- **v1.60** — No new tables or columns. PC creation assistant (BRIEF-52):
  creator types a concept → the local author model proposes a draft
  (`entity.description` + `character.appearance`/`backstory` + `knowledge[]`
  only — A1; no `aversion`, `physical_tier`, faction, or starting location) →
  the creator edits the prose inline → accept extends the existing
  `POST /api/characters/player`. New `pt-player-generation` prompt template
  (`usage="player_generation"`) and standalone
  `entity_author.generate_player_draft(brief, db)` — a sibling to
  `generate_world_draft`, not a `_TYPE_FIELDS` entry, writes no canon, never
  calls `_create_entity_core`. New read-only route
  `POST /api/characters/player/generate` (`app.py`, beside
  `POST /api/worlds/generate`, deliberately not on the `crud.py` router).
  `PlayerCharacterCreateBody` gained `description`/`appearance`/`backstory`/
  `knowledge` (optional); PC knowledge rows are written through the
  sanctioned `writes.write_knowledge` helper with `is_secret=False` by
  construction (never `_normalize_knowledge`, which is NPC-only and forces
  `is_secret=True`); an unrecognised `level` defaults to `"rumor"` instead
  of 422ing. The 4-skill seed and the creator-picked starting location are
  untouched (B1/C1). Also closes the H1 structural hardening: the
  `H_COMPANY` co-presence query inside `assemble_npc_context`
  (`context.py`) gained a `Character.character_type != "player"` predicate,
  excluding a PC from any NPC's "AVEC QUI TU TE TROUVES" list by
  construction rather than by every caller's `interlocutor_id` convention —
  behaviorally a no-op today, since the player was already excluded
  downstream at every existing call site.
- **v1.59** — No new tables or columns. Application-layer: Lieux hierarchy
  browse (per-level type grouping, breadcrumb drill), read-only
  `GET /api/locations` (Entity ⋈ Location, all statuses, active-world
  scoped), and `room` added to the creator CRUD `location_type` options
  (BRIEF-51). `location_type` remains free text on the CRUD path; `room` is
  not offered to the generator.
- **v1.58** — World-bible generator (BRIEF-47): one-line seed → AI draft →
  pre-fills the existing "Nouveau monde" create form → unchanged
  `POST /api/worlds` accept. `entity_author.generate_world_draft(brief, db)`
  is a sibling to `generate_entity_draft`, not routed through it (World has
  no `entity_id` FK, so it is not a `_TYPE_FIELDS` entry); `db` is
  read-only there — its only use is the new `pt-world-generation` prompt
  template lookup. The model is prompted for `fundamental_laws` as a JSON
  array of short, world-spanning constraints; the function flattens it in
  Python to a numbered newline-joined string before returning, so the value
  reaching the form (and later the region-manifest reader) is always a flat
  string, never a list/dict. New route `POST /api/worlds/generate`
  (`app.py`, alongside `POST /api/entities/generate`) delegates only to
  `generate_world_draft` — writes nothing. New `index.html` "Générer avec
  l'IA" seed panel lives inside the existing `worldCreateOpen()` modal;
  `worldGenerateDraft()`/`worldApplyDraft()` pre-fill the same
  `world-create-name` / `-description` / `-laws` fields `worldCreateSubmit()`
  already reads — that submit function, `create_world`, and `WorldCreateBody`
  are untouched. No new World column, no edit/PATCH route — set-at-creation
  only. **No schema change** — additive `prompt_template` seed row only
  (`pt-world-generation`, `usage="world_generation"`, seeded via
  `scripts/seed_pilot.py`'s existing idempotent upsert).
- **v1.57** — Create-PC path: `POST /api/characters/player` (name +
  starting location, binds to the creator user, mirrors seed skill seeding)
  + `idx_character_one_pc_per_user_world` partial-unique (one PC per user
  per world, multiplayer-safe). Closes the create-world → generate →
  create-PC → play loop (BRIEF-46). Added `character.world_id TEXT NOT NULL
  REFERENCES world(id)` — denormalized from `entity.world_id` (same pattern
  as `relation.world_id`), needed because SQLite can't index across a join
  to `entity`; backfilled for every existing row. New route validates
  `current_location_id` is a `location` entity in the active world (400, no
  write, on a miss) before any write; creates the entity + `character` row
  + the four `skill` rows (physical, agility, perception, composure) at
  `tier=0` — the same rows the skill sheet and physical-resolution arbiter
  read off any PC. Exactly one `db.commit()`; `IntegrityError` from the
  partial-unique index (a second PC for the same world+user) surfaces as a
  clean `{"ok": false, "error": ...}`, not a 500. Cockpit gains a minimal
  create-PC form (name + starting-location dropdown) on the *Personnage
  joueur* sub-tab; on submit it re-calls `GET /api/bootstrap` so the UI
  picks up the new resolved PC. Migration: `scripts/migrate_v1_57.py`
  (idempotent — adds the column, backfills it, creates both indexes).
  Bugfix folded in: `GET /api/bootstrap` previously raised when the active
  world had no PC yet, which made a freshly created world unable to resolve
  even `world_id` — the create-PC form's location dropdown had nothing to
  scope to. It now catches that case and returns `player_id`/
  `current_location_id` as `null` instead, `world_id` always resolves.
- **v1.56** — De-hardcode `char-player` (BRIEF-45): player character resolved
  via `character_type='player'` scoped to the active world
  (`_player_character_id`); `GET /api/bootstrap` feeds the resolved id to the
  static cockpit JS (no server-side templating added); `analyzer.py`
  player-detection now keys on the resolved id. No schema change.
- **v1.55** — Generic world bootstrap (`POST /api/worlds`, empty
  auto-activated world, fresh UUID) + B2 premise reader: region manifest
  now reads the active world's `description` / `fundamental_laws`
  (previously dormant columns) and composes them with the region brief;
  `region_manifest` template gains `world_description` /
  `world_fundamental_laws` (version bumped). No new tables/columns. Note:
  world premise is public config, not a structural-exclusion exception.
- **v1.54** — Active world selection (BRIEF-43). Added `world.is_active
  BOOLEAN NOT NULL DEFAULT FALSE` and the partial unique index
  `idx_world_one_active` (`CREATE UNIQUE INDEX ... WHERE is_active = TRUE`),
  enforcing at most one active world at a time — same pattern as
  `faction_membership.is_primary`. `_world_id()` (`cockpit/crud.py`) now
  resolves `select(World).where(World.is_active == True)` instead of
  `select(World).first()`, and raises a 400 with the verbatim message
  "No active world. Activate a world before proceeding." if none is active
  — no more "guess the first unordered row." New route `POST
  /api/worlds/{world_id}/activate` (`cockpit/app.py`, not `crud.py` — it
  flips a selection flag, not narrative canon) deactivates every other
  world and activates the target in one transaction, with an explicit
  `db.flush()` between the two steps so the partial-unique index never
  sees two active rows at once; 404 on an unknown id; `{"ok": false,
  "error": ...}` + rollback on any other failure. New `GET /api/worlds`
  lists all worlds with their active flag. `seed_pilot.py` now seeds the
  pilot `"verkhaal"` world with `is_active=True`. Cockpit gains a header
  world-selector dropdown (`index.html`) — selection only, no create/
  delete. Migration: `scripts/migrate_v1_54.py` (idempotent; auto-activates
  the sole world row on a single-world database). Hard prerequisite for
  A1 (several worlds in one DB); until A1 lands, only one world is expected
  to exist.
- **v1.53** — Bugfix: harden the region manifest dedup comparison key,
  `_name_key` (BRIEF-42). **No schema/table/route/canon change.**
  `_dedupe_by_name` (`region_author.py`) deduped NPC/faction/location names
  on `name.strip().lower()` only, so byte-different renderings of the same
  name — apostrophe glyph (`'` U+0027 vs `'` U+2019/U+02BC), inner/
  non-breaking whitespace, Unicode accent-composition (NFC) — both survived
  as separate rows (RECON `RECON-duplicate-npc-name`, verdict H1; H2 — the
  A1 top-up merge and Phase-B re-submit's `_normalize_manifest` re-run —
  ruled out, that wiring was already correct). Fix: new module-level
  `_name_key(name)` (NFC normalize, fold apostrophe variants to `'`,
  collapse inner whitespace, lowercase) replaces the raw key. Behavior
  unchanged: still global-by-name, first-occurrence-wins, drop-later +
  note; the surviving row's stored `name` is still the original,
  unnormalized string. Shared helper, so factions and locations get the
  same hardening.
- **v1.52** — Region review: read-only full-sheet modal, R4a (BRIEF-41).
  **Client-only, no schema/table/route/canon change.** `cockpit/index.html`
  gains a single reusable modal (backdrop + container + swappable body) and
  `regionRenderSheet(type, localId)`, which reads `entry.result.draft`
  (already client-side in `regionDraft` since BRIEF-36) and renders the
  entity's full draft — every existing public field plus the secret block,
  in two labelled sections ("Public" / "Secret — caché en jeu") — with
  `faction_local_id`/`location_local_id` resolved to names. Opened by
  clicking an NPC/location/faction **name** in the review tree (a new
  click target structurally distinct from the existing accept/reject and
  link-confirm buttons). Pure client render: no new endpoint, no change to
  `/api/regions/generate` or `/api/regions/commit`, no fetch issued by the
  modal. Read-only — no inputs, no draft mutation; editing (D1/D2) and
  add-missing (B/C) remain deferred. Secrets are shown by design (the
  creator surface); in-play structural exclusion is enforced elsewhere (the
  accessors) and is untouched by this step.
- **v1.51** — Region NPC top-up clamp, A1 (BRIEF-40). **No schema/table/
  route change.** Adds one new prompt template, `pt-region-manifest-topup`
  (usage `region_manifest_topup`), seeded via `seed_pilot.py`'s existing
  `upsert_prompt_template` path. `region_author.py` gains two module
  constants (`MIN_NPCS_PER_FACTION = 4`, `MIN_FACTIONLESS = 4`, must stay
  in sync with the prose floor in `REGION_MANIFEST_SYSTEM_PROMPT`) and a
  clamp inside `generate_region_manifest` (Phase A): after the Stage-0
  manifest is parsed and normalized, code computes the NPC shortfall
  against the floor and, if non-zero, issues one targeted re-prompt to the
  same `AUTHOR_MODEL` for exactly the missing NPCs, merges them into the
  full manifest, and re-normalizes (never normalizes the partial top-up
  payload alone). One pass only — a residual shortfall is recorded as a
  note, not retried. A top-up failure degrades to a note; the primary
  manifest's success path is never aborted by it. This amends K1 (manifest
  was the *sole* density determinant) to a bounded add-only floor — see
  ARCHITECTURE_DECISIONS.md.
- **v1.50** — Region NPC density floor, prompt-text only (BRIEF-39). **No
  schema/table/route/function change.** The `region_manifest` template's
  `system_prompt` (`pt-region-manifest`, usage `region_manifest`) gains a
  density-floor instruction: at least 4 NPCs per faction and at least 4
  factionless NPCs per region. The floor is steered entirely through the
  Stage-0 prompt — no count-enforcement code was added to
  `region_author.py`. The floor is a soft target, not a guarantee.
- **v1.49** — Region two-phase pipeline, editable manifest checkpoint
  (BRIEF-38). **Application-layer only, no table/column/schema change, no
  canon-write semantics change** — reuses `pt-region-manifest` and the
  entity-generation templates as-is. `region_author.py`'s Stage-0 (the
  model call producing the manifest) is extracted into its own function,
  `generate_region_manifest(brief, db)`, returning
  `{ok, manifest, notes, skipped}` on success and the existing
  `{ok: false, error}` shape verbatim on every failure path (empty brief,
  missing template, template format error, Ollama error, malformed/non-JSON
  manifest) — a mechanical extraction, no behavior change. `generate_region_draft`
  is refactored to take an already-produced **manifest dict** instead of a
  brief; its first action re-runs the existing `_normalize_manifest` on the
  incoming dict and uses the result as authoritative (the client-edited
  manifest is advisory, the server re-derives), then runs Stages 1-3
  unchanged. New cockpit route `POST /api/regions/manifest`
  (`RegionGenerateBody`, Phase A) — writes no canon. `POST
  /api/regions/generate` is repurposed to accept `{manifest: dict}`
  (`RegionBuildBody`) instead of `{brief: str}` and calls the refactored
  Phase B — still writes no canon, response shape unchanged. Scope is C1 —
  one-liner *text* editing only at the checkpoint (no count/add/remove/
  rewiring); persistence is B1 — no draft/manifest store, the edited
  manifest is held client-side and re-sent, mirroring the commit route's
  posture. Cockpit UI: the Région sub-tab's generate trigger now stops at a
  checkpoint screen (`regionRenderManifest` — flat Factions/Lieux/PNJ lists,
  entity name read-only, one-liner editable) before a new "Générer les
  fiches" button (`regionBuild`) advances to the existing review tree
  (`regionRenderTree`, untouched); `regionRestart` now also clears the held
  manifest. The review tree, accept/reject cascade, link confirm/discard,
  and `/api/regions/commit` are all untouched.
- **v1.48** — Judgment-link wiring, chantier 3, closes the region loop
  (BRIEF-37). **No schema/table/column change, no new `RELATION_TYPE`** —
  reuses `connects_to`/`controls` and the commit-free `write_relation`
  (v1.31 area). `POST /api/regions/commit` gains **phase 4**, run after
  factions/locations/NPCs (stages 1-3) and before the existing single
  `db.commit()`: for each CONFIRMED `sensed_links` suggestion of the two
  wirable kinds — `connection` (writes `connects_to`, `direction="mutual"`,
  intensity `50`) and `faction` (writes `controls`, `entity_a_id`=faction,
  `entity_b_id`=location, `direction="a_to_b"` mandatory) — resolves the
  named target intra-region first (the local->real id map built this same
  call) then by DB exact-match scoped to the world (S1 — a new region can
  stitch into existing geography), never auto-creating a miss. `parent` /
  `other` `sensed_links` and NPC `shared_with` remain display-only, exactly
  as chantier 2 left them; no secret-membership channel exists yet (Q1), so
  none is wired. `RegionCommitBody` gains `confirmed_links: dict[str, bool]`
  (key `"<location_local_id>#<sensed_links index>"`, default unconfirmed —
  the creator opts links IN, the inverse of entity default-accept). The
  commit response gains `links: {written: [...], unresolved: [...]}`; a
  rejected/uncommitted source or target, or a self-link, writes nothing and
  is recorded as unresolved instead. Cockpit UI: each wirable `sensed_links`
  row in the D1 review tree's location nodes gets a confirm/discard toggle
  (`regionRenderLinkToggles`, `regionConfirmedLinks`); `parent`/`other` rows
  keep rendering as plain read-only notes.
- **v1.47** — Region review + atomic commit, chantier 2 (BRIEF-36). **No
  schema/table/column change, no new canon-write semantics** — reuses the
  commit-free cores added in v1.46. New cockpit route `POST
  /api/regions/commit` (`cockpit/app.py`, outside `crud.py`, same
  neighbourhood as `POST /api/regions/generate` but this route DOES write
  canon): takes a re-sent region draft tree + a raw per-entity accept/reject
  map (both untrusted client-held state, never server-persisted), re-derives
  the accept/reject cascade itself, and calls `_create_entity_core` /
  `_create_knowledge_core` directly in dependency order (factions ->
  locations, root first -> placeable NPCs + their knowledge) against one
  shared session with a single `db.commit()` at the end; any exception rolls
  back the whole batch. Only the structural skeleton is wired
  (`parent_location_id`, primary public `faction_membership`,
  `current_location_id`) — judgment-tier links (`connects_to`/`controls`/
  secret memberships/`shared_with`) stay read-only suggestions, deferred to
  chantier 3. New cockpit UI: a "Région" Création sub-tab (brief -> generate
  -> spatial review tree with per-entity accept/reject -> commit).
- **v1.46** — Commit-boundary seam, pre-step for atomic region commit
  (BRIEF-35). **No schema/table/column change, no canon-write-path semantics
  change** — application-layer only. `create_entity`, `create_knowledge`,
  and `open_entity_membership` (`cockpit/crud.py`) each split into a
  commit-free core (`_create_entity_core`, `_create_knowledge_core`,
  `_open_membership_core`) plus a thin route wrapper owning the single
  `db.commit()`/`db.refresh()`; only *when* the commit fires moves, not
  *what* is written. Single-entity creator-CRUD behaviour is unchanged (one
  commit per click, identical responses, identical 409 on a membership
  conflict); side effect: the character-with-primary-faction create path now
  commits once instead of twice.
- **v1.45** — Region orchestrator, chantier 1 (BRIEF-34). Application-layer
  only: **no new table or column, no canon-write path added**. New module
  `src/world_engine/region_author.py` (`generate_region_draft(brief, db)`)
  composes the existing atomic entity generator
  (`entity_author.generate_entity_draft`) across a four-stage pipeline
  (manifest -> factions -> locations -> NPCs) to turn a free-text creator
  region brief into an ephemeral **region draft** — a tree of per-entity
  drafts plus draft-local id references (`fac-N`/`loc-N`/`npc-N`), never
  persisted, never wired to real entity ids. New cockpit route `POST
  /api/regions/generate` (outside `crud.py`, no canon write, mirrors `POST
  /api/entities/generate`). The only schema-adjacent change is a new
  `prompt_template.usage` value, `region_manifest` (Stage 0's manifest
  template, `pt-region-manifest`, consuming only `{brief}`) — added to the
  `usage` comment enumeration on `prompt_template`. `entity_author.py` /
  `generate_entity_draft` / `_TYPE_FIELDS` are unmodified.
- **v1.44** — Aversion prose field, character live + faction dormant
  (BRIEF-33). New nullable `TEXT` column on both `character` and `faction`:
  `aversion`, the prose dual of `philosophy` — what an entity rejects or
  fears as a concept/category (technology, sunlight, magic, outsiders),
  never a named entity (that belongs to the relation graph). Both are
  creator-CRUD prose config (no `change_history`, written in place, like
  `philosophy`/`backstory`) and both are proposed by the entity generator
  (`entity_author.py`, `_TYPE_FIELDS` for `character` and `faction`).
  Asymmetric reader: `character.aversion` is read into the NPC dialogue
  prompt's `H_IDENTITY` block (`assemble_npc_context`), raw prose, no label
  prefix; `faction.aversion` is stored + proposed but read by NO assembler —
  public-tagged (injectable in principle) but dormant by minimal-first. A
  future faction-posture reader is its own brief and MUST route through
  `read_public_memberships` (the same accessor boundary that excludes
  secret affiliations and true `role`s from prompts) — it must not, as a
  side effect, resurrect `philosophy`/`description`/`internal_structure`
  into prompts. Migration: `scripts/migrate_v1_44_aversion.py`.

- **v1.43** — Faction generator (BRIEF-32). Application-layer only, no
  schema/column change: `entity_author.py` registers `faction` in
  `_TYPE_FIELDS`, reusing the `entity_generation` template unchanged
  (no new prompt template, no `proposed_mutation`). Field partition: `name`,
  `description`, `faction_type` (validated against the enum, falls back to
  `other`), `philosophy`, `internal_structure` are public/proposed;
  `roles` (`[{name,description}]`, ordered by rank, nameless rows dropped)
  is public/proposed into `entity.metadata['roles']` (v1.42 precedent);
  `internal_tensions` and `goals` are creator-only (secret block → typed
  columns, passthrough); `magic_knowledge_level`, `scope`, and
  `parent_faction_id` are never proposed (absent from `_TYPE_FIELDS`, stay
  at form defaults) — same structural-link invariant as
  `parent_location_id` for the location generator (v1.37). Accept path
  reuses the existing composite entity PUT/POST and the existing
  `authorFactionRolesDraft` editor — no new write code.

- **v1.42** — Faction roles vocabulary (BRIEF-31). No schema/column change:
  factions now use `entity.metadata['roles']`, a flat ordered list of
  `{name, description}` (array order = rank), following the
  `metadata.price_list` precedent (v1.33). Creator-CRUD config like
  `scope`/`goals`/`parent_faction_id` — no `change_history`, no
  snapshot. Authored via a structured editor on the faction sheet (no raw
  JSON). The NPC membership panel's free-text `role` input is now a
  `<select>` populated from the member's chosen faction's `roles` (names
  only, stored order) plus an "autre" escape hatch; `faction_membership.role`
  remains a free-text passthrough column — "autre" never writes back to
  `faction.metadata['roles']` (no auto-promotion). New read endpoint
  `GET /api/entities/{faction_id}/roles` (public org vocabulary, no
  secret-filtering). `writes.write_membership` untouched.
- **v1.41** — Cover-role mechanism for double agents (BRIEF-30). New
  nullable column `faction_membership.cover_role` — the prompt-facing
  façade role; the true `role` stays creator-only. `read_public_memberships`
  (`context.py`) now resolves `cover_role ?? role`, so the true role behind
  a cover never crosses the accessor into any prompt (own-context A1 today,
  any future third-party reader for free). No backfill — defaults NULL, so
  every existing membership renders unchanged (`NULL ?? role = role`). Set
  at OPEN time only; changing it is close + reopen, same as `role`. Espionage
  behaviour rides on `goals` prose authored by the creator, never a
  confessable label. Migration: `scripts/migrate_v1_41_cover_role.py`,
  idempotent.
- **v1.40** — Drop `character.faction_id` (BRIEF-28). The four v1.39
  consumers recabled onto `faction_membership` (active `is_primary=TRUE`
  row): `app.py`'s `list_npcs` queries `faction_membership` instead of
  `char.faction_id`; the composite create (`crud.py`'s `POST /api/entities`)
  strips `faction_id` from the `character` row INSERT and, after the entity
  commits, opens a primary membership via `writes.write_membership` when the
  payload carried one — creator authority, not an AI proposal path;
  `scripts/seed_pilot.py`'s five `faction_id=` kwargs replaced by a
  post-create `ensure_primary_membership` call (idempotent open). The
  cockpit's read-only "Faction (legacy)" character field is removed from
  `ENTITY_TYPE_REGISTRY` (the Appartenances sub-block is the only display).
  `entity_author.py` and its `index.html` draft pre-fill are untouched — the
  draft's transient `faction_id` key now flows only into the create-path
  membership write. Migration `scripts/migrate_v1_40_drop_character_faction_id.py`
  drops `idx_character_faction` then the column (`ALTER TABLE character DROP
  COLUMN faction_id`); pre-checks that every historical non-NULL
  `character.faction_id` has a matching `is_primary=TRUE` `faction_membership`
  row before dropping, aborts otherwise. No re-backfill. Scope OUT, unchanged:
  no membership reader wired into any context assembler; `role` / `is_secret`
  still unread; no AI `membership_change` mutation type.
  — *Reader A1: TES AFFILIATIONS (BRIEF-29, application layer, no schema
  change)*: new `read_public_memberships(entity_id, session)` in
  `context.py` — the single structural choke-point for `faction_membership`
  reaching any prompt, filtering `is_secret = FALSE` and `left_at IS NULL`
  in the query itself (no override parameter). `assemble_npc_context`
  injects its result as a "TES AFFILIATIONS" block (own public/active
  memberships, primary first then oldest-joined), placed immediately
  before the existing "TES TARIFS" block; header omitted entirely when the
  list is empty, mirroring the TES TARIFS empty-case idiom. No secret
  self-include — the holder's own secret membership stays out of its own
  prompt; espionage rides on `goals` prose, never a confessable affiliation
  label. `faction_membership` (v1.39) is otherwise unchanged.
- **v1.39** — Faction membership, C1 (BRIEF-27). New table
  `faction_membership` — durable member<->faction roster, the durable
  counterpart to session-ephemeral `gathering_member`: `id`, `world_id`,
  `entity_id`, `faction_id`, `role` (DORMANT), `is_primary`, `is_secret`
  (DORMANT), `joined_at`, `left_at`. Roster predicate, single source: active
  iff `left_at IS NULL`. Two structural guards, partial unique indexes:
  `idx_membership_one_primary` (at most one active primary per member),
  `idx_membership_unique_active` (no duplicate active membership in the
  same faction) — plus `idx_faction_membership_entity` /
  `idx_faction_membership_faction`. Append/close only — close + reopen for
  any role/primary change, no `change_history` column. Backfilled from
  every `character.faction_id` (one `is_primary=TRUE` row each,
  `scripts/migrate_v1_39_faction_membership.py`, idempotent). New
  `writes.write_membership(mode="open"/"close")` — the sole chokepoint,
  creator-CRUD only (no `_apply_mutation` branch this step). Cockpit:
  character sheet's "faction primaire" dropdown replaced by an
  Appartenances sub-block (list/add/close); faction sheet gains a read-only
  roster (secret members shown with badge — creator sees everything).
  `character.faction_id` is **retired-pending-follow-up**, not dropped:
  Scope IN #6's grep gate found consumers beyond the cockpit editor (now
  read-only, relabeled "legacy") and `idx_character_faction` — `app.py`'s
  `list_npcs` (NPC-selector display), `entity_author.py`'s AI-authoring
  assistant (resolves+sets `faction_id` on character creation, BRIEF-24),
  its cockpit pre-fill mirror in `index.html`, and
  `scripts/seed_pilot.py`'s seed data. The column and its index stay; the
  drop is deferred to a follow-up once those consumers migrate to
  `faction_membership`. No assembler reads `faction_membership`, `role`, or
  `is_secret` this step — the first reader and the structural
  `is_secret=FALSE` exclusion it requires are the next, separate brief.
- **v1.38** — Faction structure & resources (BRIEF-26). Three new `faction`
  columns — `parent_faction_id` (containment tree, mirror of
  `location.parent_location_id`), `scope` (descriptive scale label, NOT
  derived from tree depth), `goals` (prose) — plus `idx_faction_parent`.
  All three are DORMANT: placed-but-unread, the `equipped` pattern; no
  assembler or guard reads them. `controls` added to `RELATION_TYPES`
  (`crud.py`): controller (faction or any entity) → controlled asset,
  `direction='a_to_b'`, structurally isolated like `connects_to` (verbatim
  guard comment, every world-wide relation scan must exclude both). Faction
  treasury surfaced via the existing `ledger` + `GET/POST .../ledger`
  endpoints — zero schema, zero new route, creator-direct only; the
  character-only "Solde" cockpit block now also renders on the faction
  sheet. Cockpit Factions editor gains the three new fields (parent
  dropdown excludes self; full cycle detection deferred — nothing traverses
  the tree). Membership (roster, ranks, secret affiliation — C1) remains
  the next, separate step; `character.faction_id` untouched.
- **v1.37** — No new tables or columns. Application-layer: AI
  entity-authoring assistant extended to `location` (BRIEF-25).
  `_TYPE_FIELDS` gains the `location` key in `entity_author.py`;
  `pt-entity-generation`'s `{type_fields}` rendering covers `location` (the
  existing template row is reused, no new row created). `subculture`
  public/hidden segregation enforced structurally in the parser: the public
  region is filtered against the LIVE `_SAFE_SUBCULTURE_KEYS` constant
  (imported from `context.py`, never hardcoded), and `"hidden"` is reachable
  only from the model's `secret.subculture_hidden` field — the same
  intra-JSON doctrine as the `public`/`secret` block split. `location_type`
  validated against its enum (default `"other"` + note); `access_level`
  validated against its enum but left BLANK on a miss (never defaulted to a
  permissive value). `magic_status`/`coordinates`/`parent_location_id`/
  `connects_to`/`discoverable_detail` are all out of generation scope —
  the generator never proposes or writes any of them; a sensed parent,
  neighbour, or controlling faction surfaces only as a display-only
  `sensed_links` note. No `knowledge` rows are generated for locations.
  Création → Lieux gains the same one-shot generate affordance as NPC.
- **v1.36** — No new tables or columns. Application-layer: AI
  entity-authoring assistant (NPC). New module `entity_author.py`
  (`generate_entity_draft`, writes no canon); new template
  `pt-entity-generation` (`usage='entity_generation'`); new cockpit route
  `POST /api/entities/generate` (outside `crud.py`, no canon write); Création
  → NPC gains a one-shot generate affordance pre-filling the existing author
  form. `prompt_template.usage` comment gains `entity_generation`.
- **v1.35** — Activated `discoverable_detail.discovery_threshold` (no
  migration; column present since v1.26). Explicit perception searches now
  filter revelation candidates by `discovery_threshold <= roll total
  (2d6 + modifier)` via a fourth `.where()` clause in `_stream()`. Default 0
  preserves prior behaviour (any partial/success reveals). All candidates
  above threshold collapse into the existing `[FOUILLE INFRUCTUEUSE]` path —
  no new rubric, no leak of gated content. Doctrine refined: `partial` never
  withholds a reached detail but may fail to reach a higher-threshold one.
- **v1.34** — No new tables or columns. Infra: default DB path relocated out
  of the git working tree to an absolute `~/.world_engine/world_engine.db`
  (env override `WORLD_ENGINE_DATABASE_URL` preserved, top precedence);
  `db.py` now guarantees the carrier directory exists (`mkdir`) before any
  connection. Rationale: 2026-06-19 incident — a gitignored `.db` at the repo
  root was destroyed out-of-application; "history is sacred" protects rows,
  not the carrier file.
- **v1.33** — No new tables or columns. Pricing layer. New documented
  convention `entity.metadata.price_list` (`{tag: int}`, base-unit integers)
  marking a seller's firm catalogue — same metadata-config category as
  `physical_tier`/`coordinates` (no `change_history`; the sale audit trail is
  the ledger). `assemble_npc_context` injects a verbatim "TES TARIFS" block
  for any NPC with a non-empty `price_list` (the seller's own list only —
  never another entity's, never `assemble_mj_context`/player perception),
  serving as both firm catalogue and the reference scale for uncatalogued
  quotes. `npc_dialogue` bumped (+pricing rubric: catalogue prices firm and
  universal; uncatalogued items priced by the NPC on the catalogue's scale,
  relation-modulated, one price, no haggling; sell only what you have).
  Cockpit "Tarifs" editor (Création → NPC), creator-direct read-merge-write
  on `metadata` (no clobber, no `proposed_mutation`). `seed_pilot.py` seeds
  Maelis Vorne a starter `price_list`. **Pricing writes no canon** — a quote
  is free dialogue; the concluded exchange is a `resource_change` (step 2)
  through the checkpoint. *Deferred:* haggling/negotiation; relation-modulated
  catalogue prices; structured pricing call; Claude-routing for high-stakes
  quotes; ledger-driven pricing dataset; price→entity linkage; automatic
  price evolution (inflation/scarcity); NPC purchasing/inventories; per-world
  currency display name.
- **v1.32** — No new tables or columns. Application-layer: `resource_change`,
  the 6th implemented `proposed_mutation.mutation_type` (alongside
  `relation_change`, `new_knowledge`, `knowledge_change`, `status_change`,
  `item_update`). Two-leg payload — a mandatory monetary leg (`entity_id`,
  signed `amount` in base unit, `counterparty_id`, `reason`) and an OPTIONAL
  `knowledge` leg (fresh acquisition only). Owned by `analyze_window`
  (`proposed_by='local_ai_window'`); `pt-conversation-analysis` bumped to v4
  with a verbatim rubric (record only a STATED, concluded exchange that moves
  the PLAYER's balance — A1; never infer a price — that is step 3; never for
  NPC↔NPC money). `_apply_mutation` gains the branch: both legs in one
  SAVEPOINT (atomic), money via `writes.write_ledger_entry`
  (`source_type='conversation'`), knowledge via `writes.write_knowledge`.
  Guards: non-negative balance (read via `ledger.get_balance`) → Needs
  attention; knowledge-leg block-whole guard → Needs attention if the buyer
  already holds the subject (upgrade-by-purchase deferred) or an equivalent
  knowledge was already applied this conversation (scanning both applied
  `new_knowledge` and applied `resource_change` knowledge legs).
  `resource_change` is EXCLUDED from write-time dedup and from
  `_find_applied_duplicate` — the money leg accumulates like
  `relation_change`; knowledge-leg idempotency is enforced at apply only.
  **Known accepted gap (documented, not closed):** guard 4c is
  one-directional — a `resource_change` knowledge leg applied before a
  colliding `new_knowledge` (same conversation/entity/subject) is not caught,
  since the `new_knowledge` guard is deliberately left unextended; narrow
  (player-sells-to-an-overhearing-NPC only) and caught by creator review.
  **Deliberate exception:** this is the only apply branch that writes two
  canon tables. *Deferred:* knowledge_change leg (upgrade-by-purchase);
  pricing / `metadata.price_list` (step 3); tracked NPC purses (A2/A3);
  automation/auto-approval; ledger-as-pricing-dataset.
- **v1.31** — Economy foundation: `ledger` (append-only, currency only).
  New table `ledger` (`id`, `world_id` REFERENCES `world(id)`, `entity_id`
  REFERENCES `entity(id)`, `amount INTEGER NOT NULL` — signed, world base
  unit, `counterparty_id` REFERENCES `entity(id)` — filled but not
  double-written (decision A1), `reason`, `source_type` —
  creator | correction | conversation | pass_play (last two reserved for
  step 2), `conversation_id`, `pass_play_id`, `session_id`, `created_at`).
  Indexes `idx_ledger_entity`, `idx_ledger_session`. Balance =
  `SUM(amount)` per `entity_id` — no stored balance, no `CHECK`. **Ledger is
  append-only: INSERT-only on both canon-write paths; corrections are new
  compensating lines, never edits/deletes.** Single shared INSERT helper
  `writes.write_ledger_entry`; reads in `ledger.py`
  (`get_balance`, `list_entries`). Creator-direct writes via `crud.py`
  (`POST /api/ledger`, `GET /api/entities/{id}/ledger`, `GET /api/ledger`),
  god-mode (no non-negative guard). Cockpit: read-only "Registre" sub-tab +
  per-character balance block, creator-mode only. Amounts in the world base
  unit; the tiered display scale (e.g. 1 or = 100 argent = 10000 bronze) is
  a display + per-world-config concern, NOT storage. *Deferred:* AI-detected
  `resource_change` mutation + double-table info purchase (step 2); pricing
  / `metadata.price_list` (step 3); tracked NPC purses (A2/A3); explicit
  favors via a future `resource_type` column (zero-migration
  `ALTER … DEFAULT 'currency'`); ledger-as-pricing-dataset.
- **v1.30** — Signpost layer + scene-establishing narration on entry
  (BRIEF-17). File jumps v1_26 → v1_30: the intervening schema versions
  (v1.27 UI shell, v1.28 connects_to, v1.29 travel) required no DDL.
  New column `discoverable_detail.signpost_group TEXT` (nullable; NULL = no
  cluster) + `idx_discoverable_signpost_group` index. Both the `ambient`
  panel row and its grouped `hidden` content rows carry the SAME
  `signpost_group` value (D1: one signpost groups N contents, each content
  in exactly one group — no N↔N, deferred as D2). The `ambient` read path,
  DORMANT since v1.26, is now ACTIVE — but only via a code-side silence
  predicate (`active_signposts`, context.py), never by an assembler, and
  only its `content` (see the narrowed `discoverable_detail` NOTE above).
  E1: a signpost panel falls silent once the player holds a `knowledge` row
  (any level) for EVERY hidden subject in its cluster; partial knowledge
  still narrates. New entry-narration call in `enter_scene` (app.py):
  a single non-streamed `chat()` MJ call (`pt-mj-establishment`, new usage
  `mj_establishment`), fired on EVERY entry (G1 — no change-detection, that
  is G2, deferred), reading `entity.description` + the allow-listed
  `_SAFE_SUBCULTURE_KEYS` subculture slice + `active_signposts(...)`'s
  surviving content. Names no NPCs (J1). Wrapped in `try/except` — a failed
  or skipped call never blocks scene entry. `_scene_response` gains one field,
  `establishment: str | None`. Cockpit Lieux discoverable-details editor
  (C1): rows sharing a `signpost_group` render together under a group
  header with per-row ambient/hidden badges; `signpost_group` is editable on
  create and edit, round-trips through the CRUD endpoints. Deferrals: N↔N
  (D2), the pickable-object/`item` layer, G2 change-cadence, NPC-naming at
  entry (J2), `discovery_threshold` activation, opposed search, per-character
  discovery state — all unchanged from BRIEF-13.

- **v1.29** — No new tables or columns. Application-layer: `ResponseMode` gains
  `travel`; `pt-mj-interpretation` bumped to v6 (travel mode added, decision-rule
  reordered to `join > dialogue > physical > travel > npc_reaction > scene`;
  `reference` now also carries the player's destination words for travel).
  `_perform_travel(player_id, location_id, db)` extracted as a shared helper
  (creator travel tool + new in-fiction path); now rejects inactive destinations
  (C-a). `_location_neighbours(location_id, db)` added — reads `connects_to`
  relations for a single location, excludes inactive neighbours; distinct from
  `GET /api/locations/graph`, no shared code (decision D1). New in-fiction picker
  callback `POST /api/conversations/{conv_id}/travel` (neighbour-restricted, body
  `{"location_id": str}`; distinct from the creator `POST /api/travel`). `restrained`
  gating tuple extended to include `travel` (decision E1). Travel is a state
  transition, NOT a canon mutation — no new `mutation_type`, no `proposed_mutation`
  row is written. Deferrals: arrival narration / step C; conflict→neighbours gate;
  multi-hop; directed edges B2; edge distance/time; graph-endpoint code dedup.
  Frontend completion (BRIEF-16b, no schema bump): cockpit `index.html` handles
  `traveled` SSE (scene-view reset, mirroring the Voyager control) and
  `travel_candidates` SSE (picker → `POST /api/conversations/{id}/travel` →
  scene-view reset, mirroring the `join_candidates` picker).

- **v1.28** — No new tables or columns. Introduces the `connects_to` relation
  convention (location↔location map adjacency: `direction='mutual'`,
  `intensity=50` is a meaningless structural default that MUST NOT be read as a
  social signal — structurally isolated, no gameplay consumer reads it).
  `location.coordinates` is used for the first time, as `{x,y}` SVG node
  positions persisted via the existing entity PUT (read-merge-write,
  coordinates-only). New read-only creator endpoint `GET /api/locations/graph`
  (active-location nodes + their `connects_to` edges). `connects_to` added to
  `RELATION_TYPES` (suggestion list). Cockpit Lieux sub-tab gains a hand-rolled
  SVG adjacency editor: view, drag-to-position, click-to-connect,
  click-to-delete-edge, add-location. Frontend + one read route + one
  suggestion-list addition; no migration. Travel (consumption of the graph) is
  deferred to Step B.

- **v1.27** — No new tables or columns. Cockpit reorganized into a two-mode
  Play / Création shell (frontend only, `index.html`): Play gains Discussion /
  Historique / Mes savoirs sub-tabs; the review queue moves out of Play into
  Création; the Fiche relocates under Création → Personnage joueur; entity
  editors split into NPC / Personnage joueur / Lieux / Factions / Objets /
  Artefacts sub-tabs; Objets surfaces the existing `item` editor; Artefacts is
  a read-only scaffold pending backend support. No schema migration.

- **v1.26** — Explicit search (perception) + discoverable details (BRIEF-13).
  New table `discoverable_detail` (`id`, `world_id` REFERENCES `world(id)`,
  `location_id` REFERENCES `entity(id)`, `subject TEXT NOT NULL` — short tag
  e.g. `"lettre_innommee"`, `content TEXT NOT NULL` — what the player learns,
  `access_level TEXT NOT NULL DEFAULT 'hidden'` — `ambient | hidden` (ambient
  is DORMANT this brief: reserved for passive on-entry reveal, no code reads
  it yet), `discovery_threshold INTEGER NOT NULL DEFAULT 0 CHECK (BETWEEN 0
  AND 12)` — DORMANT this brief: minimum 2d6 total for reveal, reserved so
  "some info is better hidden than other" can be activated later without a
  migration; same philosophy as `knowledge.share_threshold`, `discovered
  BOOLEAN NOT NULL DEFAULT FALSE` — flips TRUE when the engine-proposed
  `new_knowledge` is APPLIED by the creator, not at propose time).
  Indexes: `idx_discoverable_location ON discoverable_detail(location_id)`,
  `idx_discoverable_world ON discoverable_detail(world_id)`.
  **NOTE: this table is NEVER read by any context assembler.** Undiscovered
  content lives only in a table no prompt ever touches; content reaches a model
  only via the explicit post-selection injection on a partial/success
  perception search (`_stream()`, `domain="perception"`, `opposed_npc_id=None`).
  Discovery flows through the existing `new_knowledge` / `_apply_mutation`
  pipeline — no new canon-write path. The `discovered` flip is a benign
  side-effect inside the already-sanctioned `_apply_mutation`, wrapped in its
  SAVEPOINT. `pt-mj-interpretation` bumped to v5: `physical` mode extended to
  include explicit search intent; distinguishing test added verbatim: *"chercher
  activement quelque chose de précis (un objet, un indice, un passage) =
  physical ; simplement observer l'ambiance sans rien chercher de précis =
  scene."* Migration: `python scripts/migrate_v1_26.py`.
  **Deferred (recorded for activation):** passive perception on location entry
  (`access_level='ambient'` — schema present, no code reads it); `discovery_threshold`
  activation (schema present, never compared against roll total); NPC opposition
  to a search (a named NPC blocking or hiding information); per-character
  discovery state (solo `discovered` bool — multiplayer per-player state deferred).

- **v1.25** — Contested-attempt penalty for constraint-gated turns (no schema
  change). Gagged-speech and escape-from-restraint attempts now resolve at
  `npc_tier = 1` (fixed difficulty) instead of 0. At `player_tier = 0` this
  shifts failure probability from 41 % to 58 %, making a gated attempt harder
  than a normal unopposed roll — the "contested resolution" design intent. Both
  gated cases share a single fixed tier as a pilot simplification: a gag
  (object) and a grip (person) are mechanically distinct resistances, but
  provenance (the captor's entity ID and tier) is not yet stored in
  `scene_state.constraints` (which remains `list[str]`). **Deferred
  refinement:** escape should eventually roll against the captor's
  `physical_tier`, read from `entity.metadata_`, once constraint provenance is
  captured in `scene_state` (e.g. `constraints: [{"type": "restrained",
  "source_id": "<entity_id>"}]`). The "highest-tier NPC in the gathering"
  heuristic is explicitly rejected as false certainty: the strongest NPC
  present is not necessarily the captor.

- **v1.24** — Scene constraints: scene_state, gating, condition ladder (BRIEF-12).
  New column `conversation.scene_state JSON NOT NULL DEFAULT '{}'`. Structure:
  `{constraints: ["gagged"|"restrained"|"blindfolded"], condition:
  "unharmed"|"bruised"|"injured"|"neutralized", frozen: false, history: []}`.
  **NOTE: `scene_state` is EPHEMERAL combat/constraint state, scoped to the
  conversation. It is cleared when the conversation closes. It is NOT canon: a
  durable consequence (lasting injury, capture, death) must go through
  `proposed_mutation`. Same philosophy as `gathering`: free play inside the
  scene, controlled consequences outside it.**
  Constraint effects enforced in code before model calls:
  `gagged` → dialogue mode rejected, re-routed to contested physical
  (composure domain, `npc_tier=0`); `restrained` → any physical/scene/
  npc_reaction mode becomes an escape attempt (physical domain); success
  removes the constraint. `blindfolded` → `assemble_mj_context` structurally
  excludes `location.description` and `co_presents[].description` (data
  exclusion, never instruction). Condition `neutralized` sets `frozen=True`.
  Frozen scene: `/say` yields a fixed French MJ message, zero model calls;
  creator panel can unfreeze. Condition ladder `unharmed→bruised→injured→
  neutralized` moved only by code on `violent=True` physical verdicts:
  failure degrades one step (partial never degrades condition — complication
  band, not damage band); `neutralized` auto-sets `frozen=True`.
  Reaching `injured` or `neutralized` auto-proposes a `status_change` with
  `proposed_by='engine'` (new value for `ProposedMutation.proposed_by`).
  `scene_state` writes archive the previous state snapshot to `history[]`
  before each change (history is sacred). Arbiter template `pt-mj-arbiter`
  bumped to v2: now returns four fields — `domain`, `opposed_npc_id`,
  `applies_constraint` (restrained|gagged|blindfolded|null), `violent`
  (bool). Condition injected into NPC and MJ context when not `unharmed`.
  Creator cockpit gains a scene_state panel: read + direct edit
  (constraints, condition, frozen); edits archive to `history[]`. Migration:
  `python scripts/migrate_v1_24.py`.

- **v1.23** — Arbiter phase + Python dice for physical resolution (BRIEF-11).
  No new tables or columns. Adds `ResponseMode.physical` to the `/say`
  interpretation modes (`pt-mj-interpretation` bumped to v4): a physical
  attempt whose outcome is uncertain — climbing, grabbing, dodging, forcing,
  sneaking, resisting. New template `pt-mj-arbiter` (`usage='mj_arbitration'`,
  `world_id=NULL`, upsert) — a non-streaming JSON classification call,
  `/no_think`, fired only for `physical` turns, that returns
  `{"domain": "physical|agility|perception|composure", "opposed_npc_id": "<name
  or null>"}`; the model classifies ONLY, never rolls, never decides outcomes,
  and falls back to `domain="physical"`, `opposed_npc_id=null` on any failure.
  New module `resolution.py`: pure-Python `resolve_physical(domain,
  player_tier, npc_tier=0) -> Verdict` —
  `roll = randint(1,6) + randint(1,6) + player_tier - npc_tier`, banded
  `<=6 failure`, `7-9 partial`, `>=10 success`. `player_tier` comes from the
  player's `skill.tier` for the classified domain (schema v1.22); `npc_tier`
  comes from `entity.metadata.physical_tier` of `opposed_npc_id` (key
  documented in v1.22, default 0 when absent — now actually read for the
  first time). The verdict is logged (audit) and sent to the player as an SSE
  event `data: {"verdict": {...}}` before narration, same pattern as
  `npc_raw`. **Player-roll rule**: the roll always belongs to the player —
  when an NPC initiates a physical action against the player, we do not roll
  the NPC's attempt, we roll the player's response (dodge, resist, endure)
  with the NPC tier as opposition. One mechanic, one code path, one audit
  point. For opposed physical turns, the targeted NPC is called exactly like
  `npc_reaction` (one-shot wordless reaction, `npc` row written canonically,
  so `analyze_window` keeps proposing `relation_change` as usual); unopposed
  physical turns behave like `scene` (no NPC call, no `npc` row). MJ narration
  for `physical` is constrained by the verdict band via a verbatim rubric
  ("Tu narres les conséquences ; tu ne rejuges JAMAIS le résultat", with a
  canon-boundary clause — at most neutralized/constrained, never killed,
  permanently injured, or durably captured by this narration). The resolution
  path writes zero canon — no new `relation`/`knowledge`/`entity` writes; the
  canon boundary above is enforced both at the prompt level (rubric) and
  structurally (no write path exists). Deferred, nothing implemented this
  step: NPC↔NPC physical acts arising from Tier-3 initiative continue to be
  narrated by tier comparison, no roll — accepted design, see
  "Deferred decisions" in `ARCHITECTURE_DECISIONS.md`.
- **v1.22** — Player skill sheet foundation (BRIEF-10). New table `skill`
  (`character_id` REFERENCES `entity(id)`, `domain` — physical | agility |
  perception | composure, `tier` INTEGER NOT NULL DEFAULT 0 CHECK BETWEEN -1
  AND 2, `change_history` JSON DEFAULT '[]', `created_at`/`updated_at`), plus
  `idx_skill_character`. Verbatim NOTE under the table: skill rows exist ONLY
  for player characters in this phase — an NPC's physical capability is a
  single tier in `entity.metadata` (key `physical_tier`, -1..2, default 0 when
  absent, read in a later step — not added to any NPC metadata yet); social
  abilities (persuasion, deception, charm) are NEVER skill domains — a
  standing design guard, not a deferral. Application layer: `seed_pilot.py`
  seeds a new test player character (id `char-pc-test-2`, name from the
  `SKILL_SHEET_PC_NAME` constant, placeholder `"PC_TEST_2"`) with four `skill`
  rows, all `tier = 0`. The cockpit gains a "Fiche" view: a creator-mode
  inline editor (tier `-1..2` per domain, direct write to the `skill` row —
  **no `proposed_mutation`**, same rule as all creator-mode editing — appends
  the previous `{"tier", "changed_at", "by": "creator"}` to `change_history`
  and bumps `updated_at` on every change) and a player-mode read-only
  rendering of the same view. No dice, no arbiter, no `ResponseMode.physical`,
  no `skill_change` mutation type, no automatic skill progression — skills
  evolve only by creator edit until a later step. See "Physical layer — skill
  sheet" in `ARCHITECTURE_DECISIONS.md`. Deferred: automatic skill progression
  (a future `skill_change` mutation type), numeric HP, opposed rolls, NPC
  skill rows, passive perception, scene description on location entry (MJ
  establishes the scene — backlog).
- **v1.21** — Window analysis replaces per-turn analysis and the two-tier
  final pass (BRIEF-09). Adds `conversation.last_analyzed_turn INTEGER NOT
  NULL DEFAULT 0` — the high-water mark for `analyze_window`
  (`turn_order <= last_analyzed_turn` already analyzed; 0 = never analyzed).
  `analyze_single_turn` and `analyze_conversation` (the old final pass, which
  filtered out `relation_change`) are removed; a single `analyze_window`
  function now owns all three mutation types (`relation_change`,
  `new_knowledge`/`knowledge_change`, `status_change`), tagged
  `proposed_by='local_ai_window'`. It reads only unanalyzed `player`/`npc`
  `conversation_message` rows (`turn_order > last_analyzed_turn`), is a no-op
  (no model call, no marker change, no commit) when there is nothing new, and
  on success persists every surviving proposal AND advances
  `last_analyzed_turn` atomically in one transaction; on JSON parse failure it
  logs a warning and returns without advancing the marker so the next trigger
  retries those turns. Write-time dedup against existing `proposed` rows
  (via `_mutation_match_key`, idempotent types only) avoids re-proposing a
  `new_knowledge`/`status_change` already flagged by `analyze_overhearing` for
  the same window — `relation_change` is never deduped (accumulating type).
  Fires automatically at three scene-boundary triggers — conversation close
  (`POST /api/conversations/{id}/end`, `POST /api/travel`), player location
  transition (`enter_scene`, for any conversation left open at the previous
  location), and gathering dissolution (`enter_location` and `migrate_npc` in
  `gathering.py`) — plus the manual cockpit **Analyze** button
  (`POST /api/conversations/{id}/analyze`), which now returns
  `{"status": "nothing_new"}` when there are no unanalyzed turns.
  `--force` semantics changed: deletes only `status='proposed'` rows for the
  conversation and resets `last_analyzed_turn` to 0, then re-runs over the
  full transcript — reviewed rows (`applied`/`approved`/`rejected`) are never
  deleted (history is sacred); re-analyzing the full transcript may re-propose
  relation deltas that were already applied, so force re-proposals must be
  reviewed manually. `_normalize_to_schema` is hardened for multi-NPC windows:
  the old `npc_entity_id`/`conv.npc_id` default for an unresolved
  `relation_change.entity_a_id` is removed — if either `entity_a_id` or
  `entity_b_id` cannot be resolved from the model's output, the item is
  skipped and logged rather than attributed to a window-level default.
  `pt-conversation-analysis` is bumped to `version=3`, adding an
  anti-inflation rubric: at most one `relation_change` per ordered entity
  pair per window (the net effect across the window, not a sum of per-turn
  deltas), and routine/cordial exchanges are not by themselves grounds for a
  `relation_change`. `proposed_mutation.proposed_by` gains `local_ai_window`;
  `local_ai` and `local_ai_immediate` are documented as legacy — no longer
  produced, historical rows preserved.

- **v1.20** — Possession-only check + NPC reaction to refused gestures
  (BRIEF-08, D2a.1). No new tables or columns. `pt-mj-interpretation`
  (bumped to `version=3`) drops `equip_action` from its JSON output and
  prompt instructions — extraction is `mode` + `used_object` only. The
  `{item_list}` variable (`context.format_item_list_for_interpretation`, now
  identical to `format_inventory_line`) drops the equip-state annotation:
  "Objets du joueur : Dague." The `/say` flow's possession check is now
  binary: `used_object` owned by the player → pass; not owned or
  `unknown_object` → refused; `item.equipped` is no longer read by the check,
  and the equip-toggle step (`_auto_apply_item_update`, the `item_update`
  producer) is removed entirely. A refused turn no longer skips the NPC
  phase: it runs as a normal dialogue turn with a one-shot `[GESTE RATÉ]`
  system instruction telling the responding NPC what it just witnessed; the
  NPC's reply is persisted as a normal `npc` row. The MJ's one-shot
  `[ACTION REFUSÉE]` instruction is updated to integrate that NPC reaction
  "comme pour un tour normal". Per-turn analysis (`analyze_single_turn`) runs
  on refused turns like any other turn (a threatening or ridiculous failed
  gesture may legitimately produce a `relation_change`). `pt-mj-narration`
  (bumped to `version=4`) replaces the D1 "RÈGLES SUR LES OBJETS" wording:
  drawing, stowing, or otherwise manipulating a possessed item is free
  narration — only possessing an item that's used matters. `{inventory_line}`
  drops the Équipé/Sur soi split too: "Objets du joueur : dague."
  **Dormant machinery, untouched**: `item.equipped` stays in the schema
  (cockpit-only — no gameplay path reads or writes it); `item_update` remains
  an implemented `_apply_mutation` branch with no active producer; the
  cockpit equipped toggle stays functional, reactivatable if the combat
  chantier needs an in-hand state. See "Auto-applied mutations" in
  `ARCHITECTURE_DECISIONS.md`.
- **v1.19** — Possession check + auto-applied equip toggle (BRIEF-07). No new
  tables or columns. `proposed_mutation.mutation_type` gains `item_update`
  (the equip toggle) and `proposed_mutation.proposed_by` gains
  `interpretation` (mutations produced by the `/say` interpretation phase;
  currently only `item_update`). Application layer: `pt-mj-interpretation`
  (bumped to `version=2`) now also extracts `used_object` (canonical item
  name the player physically uses this turn, `null`, or `"unknown_object"`)
  and `equip_action` (`"draw"` | `"stow"` | `null`), reading a new
  `{item_list}` template variable (`context.format_item_list_for_interpretation`
  — "Objets du joueur : Dague (équipé)."). The `/say` flow then judges
  possession in code against canon `item` rows: an equip toggle that changes
  state writes and immediately self-applies an `item_update`
  `proposed_mutation` (`proposed_by='interpretation'`, `status='applied'`,
  fully visible in the cockpit); a redundant toggle is a silent no-op (no
  row); an unowned/`unknown_object` action, or a `used_object` that remains
  unequipped after the toggle (unless the toggle was itself a `"stow"`), is
  refused — the MJ receives a one-shot `[ACTION REFUSÉE]` system instruction
  (not persisted) and the turn is forced to `scene` mode, skipping the NPC
  phase (no `npc` row written). The inventory line
  (`context.format_inventory_line`) is read after the toggle, so the same
  turn's narration reflects it. `_apply_mutation` gains the `item_update`
  branch (verifies `item.owner_id IS NOT NULL` per the schema CHECK, sets
  `item.equipped`, same SAVEPOINT pattern). `item_update` is excluded from
  `_find_applied_duplicate` — it is a state transition, redundancy is already
  prevented at proposal time, and a legitimate draw→stow→draw sequence must
  apply each time. On any interpretation failure, falls back to
  `ResponseMode.dialogue` with `used_object = null, equip_action = null` — no
  check, no toggle, turn proceeds normally. See "Auto-applied mutations" in
  `ARCHITECTURE_DECISIONS.md`.
- **v1.18** — Object permanence, static possession (BRIEF-06). New `item`
  entity type (added to the documented `entity.type` values) and a new
  extension table `item` (`owner_id`, `location_id`, `equipped`,
  `condition`, CHECK `NOT equipped OR owner_id IS NOT NULL`), with
  `idx_item_owner` and `idx_item_location`. The three-states NOTE (equipped /
  carried-stowed / lying-in-location, never deletion) is recorded under the
  table. Application layer: `seed_pilot.py` seeds one `Dague` item
  (`owner_id = char-player`, `equipped = TRUE`). The MJ narration context gains
  a per-turn, non-snapshotted inventory line (`{inventory_line}`, schema
  `context.format_inventory_line`) — "Équipé : … . Sur soi : … ." — read fresh
  from `item` at every turn, injected into `pt-mj-narration` (bumped to
  `version=3`), whose system prompt gains the verbatim "RÈGLES SUR LES OBJETS"
  arbitration rules (ambient props vs tracked items, in-fiction refusal). The
  cockpit's entity-author flow gains `item` as a creatable/editable type
  (owner/location pickers, equipped toggle, condition; CHECK enforced
  server-side), and the character entity sheet gains a read-only Items
  section. All in-game item mutations (transfer, creation, equip toggle) are
  deferred to D2 — see `ARCHITECTURE_DECISIONS.md`.
- **v1.17** — No new tables or columns. Application-layer: `knowledge_change`
  is now implemented in `_apply_mutation` (cockpit `app.py`) — the fourth
  implemented mutation type alongside `relation_change`, `new_knowledge`, and
  `status_change`.
  Finds the `knowledge` row by `entity_id` + `subject` (never creates — that
  is `new_knowledge`'s job); guards, in order: (a) row not found → "Needs
  attention" with note `knowledge row not found`; (b) monotone re-check at
  apply time — current `level` >= payload `to_level` → "Needs attention"
  with note `level already >= proposed`. On success, appends the row's
  previous state via `_append_knowledge_history(row, "apply_mutation")`
  (v1.16 helper), then updates `level`, `source`, and `updated_at`.
  `knowledge_change` is deliberately ABSENT from `_find_applied_duplicate`:
  unlike `new_knowledge`/`status_change` (idempotent facts), successive
  legitimate upgrades in one conversation (e.g. `rumor → partial`, then
  `partial → knows`) must both apply — the monotone check at apply time is
  the correct guard, not an identity-based duplicate check.
  — **Deterministic level ladder** (decision E): `unaware < rumor <
  suspicious < partial < knows < fully_understands`. Two new shared helpers
  in `writes.py`: `knowledge_level_rank` (ladder position, -1 if
  unrecognised) and `cap_knowledge_level` (clamp to at most `knows` by
  default).
  — **Detection at both per-turn sites**, payload shape `{entity_id,
  subject, from_level, to_level, source}` with `source` in
  `"overheard:{conversation_id}:{speaker_id}"` or
  `"affirmed:{conversation_id}:{speaker_id}"` form (the latter new
  alongside `overheard:` from v1.15):
  - `analyze_overhearing` (Tier 4): a receiver who already holds a row on
    the overheard subject now gets a `knowledge_change` proposal (instead of
    being skipped outright) when the computed level — one step below the
    speaker's, floored at `rumor` — is strictly higher than the receiver's
    existing level (monotone); proposal-dedup (k) extended to
    `knowledge_change`. Plain acquisitions (`new_knowledge`, no existing
    row) are unchanged.
  - `analyze_single_turn` (per-turn pass): a normalized `new_knowledge` item
    whose target entity already holds a row on the subject is converted to
    `knowledge_change` (direct affirmation) — two-party speaker resolution
    (receiver = player → speaker = the turn's responding NPC; receiver = NPC
    → speaker = the player), K2 guard (speaker holds no row → drop), secret
    guard (speaker's row `is_secret` → drop), target level = speaker's row
    level capped at `knows` via `cap_knowledge_level` (model-proposed level
    ignored; `fully_understands` never granted by hearsay), monotone (target
    <= receiver's existing level → drop). Plain acquisitions (receiver holds
    no row) are untouched — no K2 retrofit there, out of scope.
- **v1.16** — Added `knowledge.change_history` (JSON DEFAULT '[]'), an exact
  mirror of `relation.change_history`. CRUD debt fix (same class as the
  retroactive `relation` fix in v1.11): `writes.write_knowledge` now appends
  the row's previous state — `level`, `content`, `source`, `is_incorrect`,
  `updated_at`, plus `changed_by` (`"creator_crud"` | `"apply_mutation"`) and
  `changed_at` — to `change_history` via the new `_append_knowledge_history`
  helper before any in-place update. Existing rows start with `[]`; no
  backfill (past edits are unrecoverable). Row creation and deletion are
  unaffected. The helper is shared and ready for `knowledge_change` apply
  support, which arrives in the following step (not implemented here).
- **v1.15** — No new tables or columns. Comment-level changes only:
  documented `local_ai_overhearing` as a third AI source tag on
  `proposed_mutation.proposed_by` (Tier 4 overhearing pass — bystanders
  acquire knowledge from a turn, acquisition-only, never level upgrades) and
  `overhearing_classification` in the `prompt_template.usage` list. Deferred
  decision: **E3-general upgrade rule** (`knowledge_change` apply + upgrade
  detection) is the next step; speaker-level cap at `knows` for direct
  affirmation belongs to that step.
- **v1.14** — No new tables or columns. Application-layer **cockpit batch
  review** (`POST /api/mutations/batch-review`, cockpit `app.py`): the review
  queue gains per-row checkboxes (rendered only for `status = 'proposed'`
  rows) plus a "select all / none" toggle and "Approve selected" / "Reject
  selected" buttons. The endpoint processes the selected ids sequentially,
  re-checking each row's status (`!= 'proposed'` → skipped, never touched —
  history is sacred), and routes approve through the existing
  `_apply_mutation` (same SAVEPOINT, duplicate guard, and "Needs attention"
  fallback as unit approve) and reject through the same field updates as unit
  reject. Processed rows get the literal `batch-review` marker appended to
  `creator_notes`. Returns verdict counts (`applied` / `needs_attention` /
  `skipped`, or `rejected` / `skipped`). Deferred decision: payload editing in
  batch is deliberately excluded — editing means unit review.
- **v1.13** — No new tables or columns. Application-layer **creator travel
  control** (`POST /api/travel`, cockpit `app.py`): a clean location
  transition for the player — closes any open `conversation` (status →
  `closed`, `ended_at` set), closes the player's open `gathering_member`
  row(s) (`left_at` set; NPC members untouched), then updates
  `character.current_location_id`, all in one transaction. No-op if the
  destination equals the current location; rejected (400, no state change)
  if the destination is not a `location` entity of the player's world. Does
  not call `generate_gatherings` / `enter_location` — the existing
  scene-entry transition-detection flow remains the sole owner of gathering
  generation. Narrative travel (`travel` response mode, adjacency model) is
  out of scope, deferred to E2.
- **v1.12** — No new tables or columns. Three application-layer changes
  (BRIEF-03-assembler-prompts, scope D-b3):
  — **Sign rubric for `relation_change`**: `pt-conversation-analysis`
  (`usage='conversation_analysis'`, used by both `analyze_conversation` and
  `analyze_single_turn`) gains an explicit sign rubric — hostility, violence,
  threats, discovered deception, and humiliation are always NEGATIVE; physical
  contact is judged by intent (an embrace warms, a shove or brawl is
  NEGATIVE); helping, defending, gift-giving, and shared danger are POSITIVE
  — plus contrastive mini-examples. Bumped to `version=2`, delivered via
  `seed_pilot.py` upsert (the template moved from `get_or_create` to
  `upsert_prompt_template`).
  — **`relevance_hint` reserved parameter**: `assemble_npc_context` and the
  new `assemble_mj_context` both accept an optional `relevance_hint: str |
  None = None`, accepted and currently ignored. Deferred-decision note: a
  future relevance-selection stage may only NARROW the security-scoped
  context, never widen it — inert until context size measurably hurts.
  — **MJ context assembler** (`assemble_mj_context` in `context.py`): a new,
  deterministic, scoped context for the MJ narration layer — the player's
  perception boundary. Three static parts (location name/description +
  allow-listed `subculture` ambiance, excluding `magic_status`; the player
  character's own `knowledge` rows; up to 5 most recent `event` rows with
  `knowledge_status IN ('public','confirmed')`, location-matched first) plus
  one dynamic part (co-present NPCs' public name + description, read fresh
  from the gathering roster — `gathering_member` with `left_at IS NULL`).
  Structural exclusions (by query construction): no NPC `knowledge`, no
  `character.secrets`, no `entity.internal_name`, no `is_public = FALSE`
  entities, no `secret`/`rumor` events. The static parts are snapshotted
  under a new `"mj"` key in `conversation.injected_context` at conversation
  start (alongside the existing NPC snapshot, unchanged in shape) — the
  baseline a future bleed auditor compares MJ narration against. Wired into
  `pt-mj-narration` (bumped to `version=2`, new `{mj_context}` variable) and
  `_build_mj_user` (all three modes: `dialogue`, `npc_reaction`, `scene`); the
  MJ system prompt gains an anti-invention rule scoped to the provided
  context, mirroring `npc_dialogue`'s rule.
- **v1.11** — No new tables or columns. Retroactive documentation (per
  BRIEF-01-tooling-v2 audit) of the **Author CRUD** (`cockpit/crud.py`,
  shipped just before this entry): a second sanctioned canon-write path —
  direct, state-setting creator edits to `character`/`faction`/`location`
  (composite entity + extension row, soft delete) and in-context
  `relation`/`knowledge` editors (hard delete), with no `proposed_mutation`
  checkpoint. Shares `writes.write_relation`/`write_knowledge` with
  `_apply_mutation` so clamping/validation cannot diverge. **Fix included**:
  `write_relation(mode="set")` (CRUD relation edits) now appends the previous
  state to `change_history` before overwriting — history is sacred on both
  write paths — via a shared `_append_history_snapshot` helper extracted from
  `mode="delta"`; `_apply_mutation`'s behavior is unchanged. See
  `ARCHITECTURE_DECISIONS.md`, "Author CRUD — the second sanctioned
  canon-write path".
- **v1.10** — No new tables or columns. Doc-level change only: documented the
  `character.secrets` / `knowledge.is_secret` boundary convention (NOTE under
  the `character` table — `secrets` is creator meta-narrative, never read by
  any context assembler; concealment is modeled via `knowledge.is_secret`,
  excluded by the assembler) and the two-sanctioned-canon-write-paths rule
  (`_apply_mutation` for AI proposals after creator approval, and the creator
  CRUD for direct creator authority — no other path may write canon). Added
  project tooling: a permanent `## Invariants (verified at every review)`
  section in `CLAUDE.md`, plus `/close-step` and `/review-step` commands.
- **v1.9** — No new tables or columns. Application-layer change only: NPC
  initiative — bystander NPCs can act spontaneously without being addressed
  (Tier 3, C1–C3; full rationale in `ARCHITECTURE_DECISIONS.md`).
  — **C1**: a per-turn vote (`pt-mj-initiative`, `usage='mj_initiative'`)
  decides whether one bystander acts (cadence E1: at most one per turn),
  using each candidate's `relation` signal toward the player and `entity.status`.
  — **C2**: the chosen NPC's act (`pt-npc-initiative-act`,
  `usage='npc_initiative_act'`) is a `{"act_text", "move"}` JSON object;
  `move=true` triggers `migrate_npc` (Tier 1 primitive) before narration —
  not a canon mutation, same as forming/dissolving a gathering. Both new
  templates seeded with `world_id=NULL`, upsert.
  — **C3**: the candidate pool widens from the player's gathering to every
  open gathering at the location; a non-member winner has `move=true` forced
  structurally. New `prompt_template.usage` values: `mj_initiative`,
  `npc_initiative_act`.
- **v1.8** — Multi-NPC scenes, Tier 1 (migration only — generation, name
  resolution, and the multi-participant `/say` flow are later steps). Two new
  tables and one relaxed column:
  — `gathering`: an ephemeral social cluster attached to a `session`
    (`location_id`, MJ-generated `label`, `status` open|dissolved). Its only
    durable trace in canon is the `proposed_mutation` rows it produces —
    **forming or dissolving a gathering is not itself a canon mutation.**
  — `gathering_member`: the roster, doubling as a conversation's participant
    list. Earshot = `left_at IS NULL`; rows are never deleted, only closed off.
  — `conversation.npc_id` relaxed from `NOT NULL` to nullable: it now names an
    optional seed/focus NPC; participants are derived from the gathering
    roster instead. Added `conversation.gathering_id` (the cluster present).
  — Five new indexes: `idx_gathering_location`, `idx_gathering_session`,
    `idx_gathering_member_group`, `idx_gathering_member_entity`,
    `idx_conversation_gathering`.
  Application-layer invariants recorded for the steps that build on this
  migration (see `ARCHITECTURE_DECISIONS.md` for the full rationale):
  **A2** — the MJ returns names, not ids; the code resolves them against the
  entities present, and a name that doesn't resolve is dropped and logged, never
  guessed. **B1** — partitioning into gatherings happens once, in full, at
  entry: every present NPC lands in exactly one gathering (a lone NPC forms a
  solo gathering of one), preserving the invariant that a present NPC always
  belongs to exactly one open gathering — a location may hold several
  simultaneous open gatherings, one per cluster. **C1** — gatherings are
  generated once at entry; no spontaneous reshuffling mid-scene.
  — *Tier 1, step 2 (application layer, no schema change)*: `gathering.py`
  implements the A2/B1 contracts above as two deliberately separate functions —
  `generate_gatherings` (loads the present NPCs, asks the MJ to partition them
  via the new `pt-mj-gathering` template, resolves names to entity ids,
  completes the partition, writes `gathering`/`gathering_member` rows; never
  raises, falls back to an all-solo partition on any failure) and
  `enter_location` (the single-player caller: dissolves the location's open
  gatherings for the session, then regenerates — see the function's docstring
  for why dissolution must live in the caller, not the core). New template:
  `pt-mj-gathering` (`usage='mj_gathering'`, `world_id=NULL`, upsert). Seeded
  by `seed_pilot.py`, which also gained two NPCs (Bryn, Korin) so the pilot
  tavern has five present NPCs to exercise clustering.
  — *Tier 1, step 3 — closes the tier (application layer, no schema change)*:
  the `/say` flow gains a fourth interpretation mode, **`join`** — the player's
  intent to settle with an open gathering. While ungrouped, `join` takes
  priority over the other three modes ("parler n'a pas de cible tant qu'on n'a
  pas rejoint"); the model is given the player's `gathering_status` and a
  free-text `reference` to the named group, resolved against the open
  gatherings' rosters by the same A2 contract (exact match against present
  names/labels; ambiguous or unresolved → the cockpit lists the open
  gatherings and the player picks — reusing the new C2 target selector, see
  below). Joining inserts one `gathering_member` row (`left_at=NULL`) and
  anchors `conversation.gathering_id`; like forming one, **joining a gathering
  is not a canon mutation** — no `proposed_mutation` row is produced.
  The NPC phase generalises from a single fixed NPC to a **selected
  responder**: contract **A3 (hybrid speaker selection)** — an explicitly
  targeted NPC always answers; an address to "the group" triggers one MJ call
  (`pt-mj-speaker`, `usage='mj_speaker_selection'`, new template) that picks
  exactly one active member to respond (cadence **B1bis**: exactly one
  responder per turn, no PNJ↔PNJ exchange — that stays Tier 3). The cockpit
  gains a **C2** target selector ("groupe" / a named NPC) next to the `/say`
  field, populated from the joined gathering's active roster — distinct from
  the existing **C1** ("generated once at entry; no reshuffling"); the label
  collision is deliberate disambiguation, not a renumbering. Context assembly
  gains contract **D1 (mutual awareness)**: `assemble_npc_context` now accepts
  a `gathering_id` and injects an "AVEC QUI TU TE TROUVES EN CE MOMENT" section
  naming co-present members and their public description — simple co-presence,
  no relation-based modulation (that stays a later refinement). New template:
  `pt-mj-speaker`. The `pt-mj-interpretation` template and its `ResponseMode`
  enum gain `join`; `_interpret_mode` now returns `(mode, reference)`.
- **v1.7** — No new tables or columns. Application-layer change only:
  the `/say` flow gains a **mode-routing interpretation phase** (phase 0)
  that classifies the player's input into `dialogue` | `npc_reaction` | `scene`
  before calling the NPC. Consequences:
  — `scene` turns skip the NPC call entirely; no `npc` row is written;
    the MJ narrates the environment without any NPC involvement.
  — `npc_reaction` turns call the NPC with a one-shot wordless-reaction
    instruction; the NPC produces a gesture, not speech; the MJ renders it
    in third-person prose with no quoted dialogue.
  — `dialogue` turns are unchanged (the prior behavior).
  New template: `pt-mj-interpretation` (`usage='mj_interpretation'`,
  `world_id=NULL`, upsert). Seeded by `seed_pilot.py`.
  The `prompt_template` usage column comment is updated to include
  `mj_interpretation`. The `conversation_message` turn_order note is updated:
  N+1 is absent for scene turns.
- **v1.6** — No new tables or columns. Comment-level changes only:
  (1) `conversation_message.speaker` now documents three values: `player` |
  `npc` | `mj`. `mj` rows are the MJ narration (presentation layer); `player`
  and `npc` remain the canonical truth the analysis reads.
  (2) `proposed_mutation.proposed_by` now documents `local_ai_immediate` as a
  second AI source tag, used by the per-turn analysis that fires after each turn
  (owns all `relation_change` proposals).
  Application-layer changes: `relation_change` removed from the duplicate-apply
  guard (`_find_applied_duplicate`) because relation deltas accumulate — two
  independent events must both apply. The final-pass analysis now filters out
  `relation_change` (owned by per-turn flags). Both guards continue to protect
  the idempotent types (`new_knowledge`, `status_change`).
- **v1.5** — No new tables or columns. The creator review cockpit
  (`src/world_engine/cockpit/`) implements the full approve → apply pipeline,
  making the `proposed_mutation` lifecycle operational end-to-end. Two
  application-layer invariants are now enforced in code:
  (1) `--force` re-analysis never deletes reviewed rows (`applied`, `approved`,
  `rejected`) — only `proposed` rows are replaceable.
  (2) `_apply_mutation` runs a duplicate guard before any canon write: if an
  equivalent mutation was already applied for the same conversation (matched on
  `entity_id` + `subject` for `new_knowledge`; unordered entity pair +
  `relation_type` for `relation_change`), the new proposal is blocked and
  surfaced in the "Needs attention" review bucket rather than silently doubling
  the effect.
- **v1.4** — No new tables or columns. Added `conversation_analysis` to the documented `prompt_template.usage` values (the column is TEXT — the value was already valid, this is a doc-only update). The post-conversation analysis pipeline (`analyze_conversation.py` + `analyzer.py`) is now implemented; see `ARCHITECTURE_DECISIONS.md` for the circuit description.
- **v1.3** — Added `knowledge.share_threshold` (INTEGER DEFAULT 50, CHECK 1–100): the minimum NPC→interlocutor relation intensity required to share a non-secret knowledge row in conversation; ignored when `is_secret = TRUE`. Recorded the convention that an absent NPC→interlocutor relation is treated as neutral (50) by the assembler.
- **v1.2** — Added `conversation`, `conversation_message`, and `proposed_mutation` for live sessions and the unified mutation pipeline. Removed `pass_play.local_proposal`. Documented the role-toggle rule on `user`. Added `npc_dialogue` to prompt usages. Changed `relation.intensity` to a 1–100 scale (default 50 = neutral) with a clamp-on-apply rule. Added `updated_at` to `entity` and `knowledge`. Added an INDEXES section for frequent lookups. Schema translated to English.
- **v1.1** — Initial local-phase schema.

<!-- slug: atelier-reads -->
# BRIEF 0132-C — "The Atelier's reads and routes"

Lot: LOT-0132-sandbox-atelier.md (authoritative on conflict)
Depends on: BRIEF-0132-A (C-01, C-02). Runs after B by choice (not a
dependency): the effects it reads are the ones B applies.

## Anchors to confirm (Mini-RECON)

Halt if any has moved.

- `src/world_engine/db.py` -> `IS_SANDBOX` (C-01); `src/world_engine/sandbox.py`
  -> `SANDBOX_MARKER` (C-02).
- `src/world_engine/day_run_reads.py:18-26, 29-35, 69-77, 80-87` ->
  `STAGE_LABELS_FR`, `CODE_LABELS_FR`, `latest_failure`,
  `unpublished_day`, `pending_proposals` as R-09 below.
- `src/world_engine/writes/pipeline.py:63` -> `PASS_PLAY_STATUSES =
  ("submitted", "resolving", "resolved", "flagged", "abandoned")`.
- `src/world_engine/models/pipeline.py` -> `Batch.day_number` (l.44),
  `Batch.final_result` (l.52); `PassPlay` columns of R-13; the
  `ProposedMutation` columns of R-13.
- `src/world_engine/cockpit/routes/mutations.py:453-467` -> the 13
  appliers' keys.
- `src/world_engine/cockpit/crud/_shared.py:67-87` -> `_world_id`,
  `_player_character` (R-25).
- `src/world_engine/cockpit/app.py:64, 145` -> the `day_runs` route import
  and `include_router`.
- `src/world_engine/day_narration.py:65-68, 147` -> `BAND_MARKERS`, the
  `"\n\n".join(parts)`.

## Facts carried

### R-09 — the day and its publication (the part this brief reads)
Finding: `pending_proposals(db, pass_play_id)` (day_run_reads l.80) counts
the day's proposals in `("proposed", "approved")`.
`unpublished_day(db, character_id)` (l.69-77): the character's oldest day
with `published_at` NULL and status not `abandoned`. `latest_failure`
(l.29-35): the day's most recent `DayRunFailure` (`created_at`, then
`id`), or None. `STAGE_LABELS_FR` (l.18) `{"plan": "Plan", "resolve":
"Résolution"}`, `CODE_LABELS_FR` (l.19-26). `publish_day` publishes only
a `resolved` day, once.
Consequence: the Atelier reuses the three readers and both label maps.

### R-12 — the appliers' types
Finding: `_apply_mutation`'s appliers dict (l.453-467) holds 13 types:
`relation_change`, `new_knowledge`, `status_change`, `knowledge_change`,
`goal_change`, `npc_move`, `event_creation`, `resource_change`,
`agenda_step_change`, `agenda_creation`, `agenda_delegation`,
`skill_progress`, `quest_offer_creation`; `entity_creation` is realized in
Création.
Consequence: `EFFECT_LABELS_FR` names these 14.

### R-13 — `ProposedMutation`, `PassPlay`, `Batch`
Finding: `ProposedMutation`: `pass_play_id` (indexed), `mutation_type`,
`payload` (JSON), `status`, `rationale`, `creator_notes`, `proposed_at`;
no `created_at`. `PassPlay`: `batch_id`, `character_id`,
`declared_action`, `status`, `submitted_at`, `published_text`,
`published_at`. `Batch.day_number`, `Batch.final_result`.
Consequence: order proposals by `(proposed_at, id)`; states from `status`
and `published_at`.

### R-24 — passages
Finding: `assemble_beats` writes one text per step, each prefixed by its
band marker (`[RÉUSSITE]`, `[PARTIEL]`, `[ÉCHEC]`, `[BLOQUÉ]`,
`[RECHERCHE]`), joined by `"\n\n"`.
Consequence: a passage is a blank-line-separated block, its marker kept.

### R-25 — active world and PC
Finding: `_world_id(db)` -> 400 « No active world. ... » when none;
`_player_character(db, world_id)` -> `resolve_active_pc`, 400
`NO_PC_MESSAGE`, 409 `CHOOSE_PC_MESSAGE`.
Consequence: the Atelier routes use both (INV-70).

## Contracts

### C-01, C-02 (consumed; produced by A)
`db.IS_SANDBOX`, read at call time through `from ... import db as
_dbmod`. `SANDBOX_MARKER = "sandbox-auto"`.

### C-05 — `atelier_reads.py` (produced here)
Family: the two day shapes below share the keys `batch_id`, `day_number`,
`state`, `state_label`.
- `passages(text: Optional[str]) -> list[str]`: `re.split(r"\n\s*\n",
  text)`, each stripped, empties dropped; `[]` for None or blank.
- `DAY_STATES: dict[str, str]` = `{"en_cours": "En calcul…", "a_lire":
  "À lire", "publiee": "Publiée", "en_echec": "En échec", "abandonnee":
  "Abandonnée"}`.
- `day_state(pass_play) -> str`: `submitted`/`resolving` -> `en_cours`;
  `resolved` with `published_at` None -> `a_lire`; `resolved` with
  `published_at` set -> `publiee`; `flagged` -> `en_echec`; `abandoned`
  -> `abandonnee`; any other status raises `ValueError`.
- `EFFECT_LABELS_FR: dict[str, str]`: `relation_change` « Relation »,
  `new_knowledge` « Nouveau savoir », `status_change` « État »,
  `knowledge_change` « Savoir », `goal_change` « But », `npc_move`
  « Déplacement », `event_creation` « Événement », `resource_change`
  « Ressources », `agenda_step_change` « Étape d'un plan »,
  `agenda_creation` « Nouveau plan », `agenda_delegation` « Délégation »,
  `skill_progress` « Compétence », `quest_offer_creation` « Offre de
  quête », `entity_creation` « Nouvelle entité »; an unknown type reads
  as itself.
- `EFFECT_STATUS_FR: dict[str, str]` = `{"applied": "Appliqué",
  "approved": "À revoir", "proposed": "En attente de ta revue",
  "rejected": "Rejeté"}`.
- `day_summaries(db, character_id) -> list[dict]`: the character's days,
  newest first (`day_number` desc, then `submitted_at` desc), each
  `{batch_id, day_number, state, state_label}`.
- `day_detail(db, pass_play) -> dict`: `{batch_id, day_number, state,
  state_label, declared_action, passages, effects, pending,
  pending_creations, failure}`; `passages` from `published_text` when
  published, else `batch.final_result`, `[]` while `en_cours`;
  `effects`: the day's proposals ordered `(proposed_at, id)`, each
  `{label, status, status_label, rationale, note}`, `note` =
  `creator_notes` without its lines equal to `SANDBOX_MARKER`, None when
  nothing is left; `pending` = `pending_proposals(db, pass_play.id)`;
  `pending_creations` = the day's `entity_creation` rows in `("proposed",
  "approved")`; `failure` = None unless `en_echec`, then
  `{stage_label, code_label, reason}` from `latest_failure` (None if it has
  none).
Reads only; no model, no write, no payload read (INV-20).

### C-06 — routes `cockpit/routes/atelier.py` (produced here)
- `GET /api/environment` -> `{"sandbox": bool}` (`_dbmod.IS_SANDBOX`);
  answers in every environment.
- `GET /api/atelier` -> 403 `{"detail": ATELIER_SANDBOX_ONLY}` outside
  the sandbox, `ATELIER_SANDBOX_ONLY = "L'Atelier n'existe que dans le bac
  à sable."`; the 400/409 of R-25; else `{"character": {"id", "name"},
  "days": day_summaries(...), "current": day_detail(<unpublished_day>) or
  None}`.
- `GET /api/atelier/jour/{batch_id}` -> same 403 outside the sandbox; 404
  `{"detail": "Journée introuvable."}` unless the batch is a day of the
  active PC in the active world; else `day_detail(...)`.
- Actions are the existing routes: `POST /api/day/declare`
  `{declared_action}`; `POST /api/day-runs/{batch_id}/publier` `{"text":
  null}`; `/relancer`, `/abandonner`.

## Context

Briefs A and B made a sandbox where a day's consequences apply
themselves. The Atelier is the one page where Nia reads that day and moves
to the next (TICKET-0132, L1, M1, P1). This brief gives it its data; D
draws it. 0133 will name passages by the numbers `passages` gives.

## Scope IN

1. New `src/world_engine/atelier_reads.py`: C-05 exactly. Module
   docstring, first sentence: « What the Atelier reads: a player
   character's days, the current one's declaration, passages and effects,
   and what still waits for the creator (TICKET-0132, L1, M1, P1). »; it
   states « Reads only » and that `passages` is the one cut of a narrative
   into numbered passages. Imports `pending_proposals`, `unpublished_day`,
   `latest_failure`, `STAGE_LABELS_FR`, `CODE_LABELS_FR` from
   `.day_run_reads` and `SANDBOX_MARKER` from `.sandbox`. `day_detail`
   reads the batch with `db.get(Batch, pass_play.batch_id)`. `unpublished_day`
   is re-exported for the route (or imported by the route from
   `day_run_reads` directly -- the route's choice, report it).
2. New `src/world_engine/cockpit/routes/atelier.py`: C-06 exactly.
   Docstring first sentence: « The Atelier's routes: the environment, and
   the active player character's days in the sandbox (TICKET-0132, L1). »
   `router = APIRouter()`; `from ... import db as _dbmod`; a helper
   `_require_sandbox_route()` raising `HTTPException(403,
   ATELIER_SANDBOX_ONLY)` when `not _dbmod.IS_SANDBOX`, called first in
   both Atelier routes (before any read, so outside the sandbox no
   400/409 is ever answered); `_crud._world_id(db)` and
   `_crud._player_character(db, world_id)` (imported as
   `from .. import crud as _crud`, the way `routes/day_runs.py` does,
   R-09's module); the day lookup joins `Batch`, `GameSession`,
   `PassPlay` on `Batch.id == batch_id`, `GameSession.world_id ==
   world_id`, `PassPlay.character_id == <PC id>`.
3. `src/world_engine/cockpit/app.py`: `from .routes import atelier as
   _routes_atelier` with the other route imports (l.59-89, alphabetical
   place: first), `app.include_router(_routes_atelier.router)` right after
   `_routes_day_runs.router` (l.145).
4. New check `tooling/verify/checks/atelier.py`, docstring first
   sentence « G1 check for TICKET-0132 (BRIEF-0132-C, BRIEF-0132-D) -- the
   Atelier reads the active player character's days, and exists only in
   the sandbox. », fresh temp DB as `day_runs.py:_fresh_engine`:
   - AT1 -- pure: `passages` on the cases None -> `[]`; `""` -> `[]`;
     `"a\n\nb"` -> `["a", "b"]`; `"  a \n \n\n b\n"` -> `["a", "b"]`;
     `"a\nb"` -> `["a\nb"]`; `"[RÉUSSITE] x\n\n[ÉCHEC] y"` ->
     `["[RÉUSSITE] x", "[ÉCHEC] y"]`. `day_state` on the lot's case table
     (seven rows, the `other` row a status `"bogus"` -> `ValueError`).
     `EFFECT_LABELS_FR`'s keys equal the 13 appliers' keys of
     `routes/mutations.py` (read by AST from the `appliers` dict literal in
     `_apply_mutation`; zero keys read is a FAILURE) plus
     `entity_creation`.
   - AT2 -- reads, fixture world A active with PC Ana and an NPC; days of
     Ana: Jour 1 `resolved` published (`published_text` « P1\n\nP2 »,
     `final_result` « N »), Jour 2 `abandoned`, Jour 3 `resolved`
     unpublished (`final_result` « [RÉUSSITE] a\n\n[PARTIEL] b ») with
     proposals in this order: `relation_change` `applied`, notes
     « sandbox-auto »; `knowledge_change` `approved`, notes « [apply error]
     x\nsandbox-auto »; `entity_creation` `proposed`; `relation_change`
     `rejected`. `day_summaries(Ana)` -> three items, Jour 3 first, states
     `a_lire`, `abandonnee`, `publiee`, French labels. `day_detail(Jour 1)`
     -> passages `["P1", "P2"]`; `day_detail(Jour 3)` -> passages from
     `final_result` (two), four effects with labels « Relation »,
     « Savoir », « Nouvelle entité », « Relation », statuses « Appliqué »,
     « À revoir », « En attente de ta revue », « Rejeté », notes None,
     « [apply error] x », None, None; `pending` 2, `pending_creations` 1,
     `failure` None; exactly C-05's ten keys. A `submitted` day ->
     `en_cours`, passages `[]`. A `flagged` day with one failure row
     (`resolve`, `rejected`, « m ») -> `failure` `{"stage_label":
     "Résolution", "code_label": CODE_LABELS_FR["rejected"], "reason":
     "m"}`.
   - AT3 -- routes, `TestClient(app, base_url="http://127.0.0.1")`,
     `world_engine.db.IS_SANDBOX` swapped and restored in `finally`.
     Not sandbox: `GET /api/environment` -> `{"sandbox": false}`; `GET
     /api/atelier` and `GET /api/atelier/jour/<Jour 1>` -> 403 with
     `ATELIER_SANDBOX_ONLY`. Sandbox: `/api/environment` -> `{"sandbox":
     true}`; `/api/atelier` -> 200, keys exactly `character`, `days`,
     `current`; `character.name` « Ana »; `current.batch_id` Jour 3's
     (the oldest unpublished, not abandoned); `/api/atelier/jour/<Jour 1>`
     -> 200, C-05's keys; a batch of a world B -> 404 « Journée
     introuvable. »; after adding a second PC to A with no active PC
     chosen -> `/api/atelier` 409 with `CHOOSE_PC_MESSAGE`.
   - Fail-closed as `.claude/rules/verify-checks.md`.
5. Regenerate `tooling/standards/FILE_MAP.md`.

## Scope OUT

- Any write route: the Atelier acts through `POST /api/day/declare` and
  the `day-runs` routes, unchanged.
- Rewriting the narrative before publishing (C′2 stays in Journée's « À
  publier »); the desk, comments, passages as comment anchors: TICKET-0133.
- Reading a proposal's payload (INV-20): effects show `mutation_type`,
  `status`, `rationale`, `creator_notes` only.
- The frontend: brief D. `/atelier` as a shell route: brief D (it must
  change `router.js` in the same commit, legacy_mount rule 7).
- Snapshots and replays: TICKET-0134.

## Invariants to defend

- INV-70: the PC comes from `_player_character` (the one resolver).
- INV-20: no JSON column read into what the page shows.
- INV-01/INV-02: the Atelier is a creator surface; it shows the creator's
  own text (narrator, published) and proposal rationales, as Journée
  already does. No player route is added.
- INV-72 (B): nothing here applies anything.

## Decision rights

STOP: an anchor does not hold; `day_run_reads` labels or readers changed
shape; a check other than `atelier.py` goes red and needs changing.
ADAPT: building Jour 1..3 in the fixture is easier through
`writes.write_batch` / `write_pass_play` and setting status afterwards ->
do so, report. `day_number` ties within a world in the fixture -> order
ties by `submitted_at` desc as C-05 says, report.
REPORT-ONLY: a day with `published_at` set and a status other than
`resolved` found in Nia's data.

> Any finding not listed above that touches neither a CLAUDE.md invariant nor a
> `danger_class` of this ticket: resolve it by the most conservative option
> available, proceed, and report it. Any finding that touches an invariant or a
> `danger_class` is a STOP, whether or not it is listed.

## Done means

- [ ] `python tooling/verify/checks/atelier.py` -> PASS; named mutations,
      each then reverted: (AT1) split on `"\n"` instead of the blank-line
      pattern; (AT2) stop stripping `sandbox-auto` lines from notes; (AT3)
      call `_require_sandbox_route()` after `_player_character` instead of
      first.
- [ ] `single_canon_write.py`, `json_ui_boundary.py`, `file_map.py`,
      `pc_resolution.py` -> PASS.
- [ ] Live, sandbox cockpit: `http://127.0.0.1:8002/api/environment` ->
      `{"sandbox": true}`; `/api/atelier` shows Aestia's Millys, her days
      and the current one; prod's `http://127.0.0.1:8000/api/atelier` ->
      403 with the French message.
- [ ] `/review-step` then `/close-step` (no schema change).

## Docs to update

- `FILE_MAP.md` (Scope IN 5).
- `ARCHITECTURE_DECISIONS.md`: written in D.

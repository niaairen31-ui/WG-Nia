# LOT — TICKET-0132 "A sandbox copy of the database where a day's proposals apply themselves, and the Atelier page"

Lot RECON run in the chat session on `main` at `d3e26af` (PR #160,
TICKET-0128 merged; schema v2.34; TICKET-0130 and TICKET-0131 on disk).
Briefs are executed one per session; this header is authoritative on any
conflict with a brief's embedded copy.

## Objective and cut

A third environment, `WORLD_ENGINE_ENV=sandbox`, binds the engine to its
own SQLite file, `~/.world_engine/sandbox/world_engine_sandbox.db`. It
never combines with `WORLD_ENGINE_DATABASE_URL`, so nothing can point the
sandbox at another file. `db.IS_SANDBOX` is true there and nowhere else.
`scripts/sandbox_copy.py` (« Recopier depuis la prod ») replaces the
sandbox file with a copy of prod through SQLite's online backup API, after
an « OUI », and refuses while a cockpit answers on the sandbox port. The
cockpit started with `WORLD_ENGINE_ENV=sandbox` listens on 8002, beside
prod on 8000, and refuses to start while the copy does not exist.

In the sandbox only, once the worker has resolved a day, it approves every
`proposed` proposal of that day through `_approve_apply_and_commit` with
no `ReviewCall` -- the auto-apply shape INV-15's `skill_progress` already
uses -- except `entity_creation` (realized in Création) and
`quest_offer_creation` (INV-63's confirmation). A proposal that fails to
apply is left `approved` with its error, as the review button leaves it.
A new invariant, INV-72, names the exception to « Creator control is
structural ».

The Atelier is a fifth surface of the creator shell, `/atelier`, whose
header tab exists only in the sandbox, where the header also wears « BAC À
SABLE ». It reads the active PC's days: the list (Jour n and its state),
the current day (the PC's one unpublished day, E1 of TICKET-0128) or the
declaration box when there is none, the declaration, the narrative cut
into numbered passages, « Ce qui a changé dans le monde » folded, and what
still waits for the creator. « Satisfaite » publishes the narrator's text
through TICKET-0128's publish route; the declaration box of the next day
follows.

The lot stops there. Not in it: the comment thread and the desk (0133),
the journal (J1, 0133), the snapshots and « Rejouer » (H1, 0134), the
« règle manquante » report (D1, 0134), rewriting the narrative from the
Atelier, the quest pin at the declaration in the Atelier.

## Briefs in this lot

- A -- `sandbox-environment`: the `sandbox` branch of the resolver and
  `db.IS_SANDBOX`; `world_engine/sandbox.py` (ports, marker, refusals, the
  copy, the missing-copy message); `scripts/sandbox_copy.py`; the cockpit's
  port and refusal; `docs/launch-procedure.md`; CLAUDE.md's two
  `prod|test` passages; check `sandbox_env.py`.
- B -- `day-auto-apply`: `cockpit/day_sandbox.py` (`auto_apply_day`), the
  worker's call after a resolution; INV-72 in `.claude/rules/day-chain.md`;
  CLAUDE.md's « Creator control is structural » and INV-14; check
  `sandbox_apply.py`.
- C -- `atelier-reads`: `atelier_reads.py` (passages, states, the day
  detail, the effect labels), `cockpit/routes/atelier.py`
  (`/api/environment`, `/api/atelier`, `/api/atelier/jour/{batch_id}`),
  its registration; check `atelier.py` (AT1 to AT3).
- D -- `atelier-page`: the environment store, the header badge and tab,
  the `/atelier` shell route on both sides, the Atelier component and its
  store, the build; check `atelier.py` gains AT4; the decision record.

## Dependency graph

- A first: B and C consume C-01 and C-02.
- B and C each depend on A only; they may run in either order. The order
  B then C is a choice (the effects C reads are the ones B applies, which
  makes C's live test meaningful), not a dependency.
- D after C: it consumes C-06.
- The decision record (`ARCHITECTURE_DECISIONS.md`) is written once, in D,
  for the whole ticket (each earlier brief writes only its own docs).

## RECON

### R-01 — `writes/worlds.py` cascade lists
Opened: `src/world_engine/writes/worlds.py:39-95` (declares the lists);
counted by `ast` over the module.
Finding: `_SUBQUERY_SCOPED_DELETES` holds 19 entries and
`_DIRECT_WORLD_SCOPED_DELETES` 74; `_REFUSING_TABLES` 2. Payload JSON
(`proposed_mutation.payload`) carries ids.
Consequence: copying one world in place would remap ids across 93 deletes'
tables and inside JSON (E2 rejected). The sandbox is a whole-file copy.

### R-02 — `db.py` resolver
Opened: `src/world_engine/db.py:44-87`.
Finding: `_PROD_DB_PATH = Path.home() / ".world_engine" / "world_engine.db"`
(l.46), `_TEST_DB_PATH = ... / "test" / "world_engine_test.db"` (l.47).
`_resolve_database_url()` (l.50-72): an explicit, non-empty
`WORLD_ENGINE_DATABASE_URL` returns first (l.58-60); then
`env = os.getenv("WORLD_ENGINE_ENV")`, `== "prod"` and `== "test"`
branches return `f"sqlite:///{...}"`; the function ends with a top-level
`raise RuntimeError(...)` whose message holds « Refusing to start ».
`DATABASE_URL = _resolve_database_url()` (l.75); the carrier's parent
directory is created at import (l.82-85); `create_engine` (l.87) does not
connect. `load_dotenv()` runs at import when python-dotenv is installed
(l.36-41), without `override`.
Consequence: the `sandbox` branch, its path and `IS_SANDBOX` are added
here (C-01). The sandbox-with-URL refusal must sit BEFORE the explicit-URL
return.

### R-03 — `env_fail_closed.py`
Opened: `tooling/verify/checks/env_fail_closed.py:46-170` (implementation).
Finding: fails if any `os.getenv(...)` in `db.py` passes a default; takes
the FIRST statement of `_resolve_database_url`'s body that is an
`ast.Raise` (top level only) and requires « Refusing to start » in it;
finds `If` nodes whose test is `<name> == "prod"` / `== "test"` with a
`Return` in their body, requires both, the test path to contain "test",
and the two to differ. Other branches are not examined.
Consequence: a nested `raise` inside an `if` is not the top-level raise
and does not disturb the rule; the final raise keeps « Refusing to
start »; a `== "sandbox"` branch is ignored by this check (A adds its own).

### R-04 — `env_guard.py`
Opened: `tooling/verify/checks/env_guard.py:1-26` (law; implementation
walks module top-level order).
Finding: every `scripts/*.py` importing `world_engine.db` must, lexically
before that import at top level, set `os.environ["WORLD_ENGINE_ENV"]` or
`os.environ["WORLD_ENGINE_DATABASE_URL"]`, or carry a fail-closed guard.
Consequence: `scripts/sandbox_copy.py` sets
`os.environ["WORLD_ENGINE_ENV"] = "sandbox"` before its first
`world_engine` import.

### R-05 — ports: `scripts/cockpit.py`, `.claude/launch.json`, `home_page.py`
Opened: `scripts/cockpit.py:1-58`; `.claude/launch.json`;
`tooling/verify/checks/home_page.py:18-30, 195-230` (HP4, HP5).
Finding: `HOST = "127.0.0.1"` (l.34), `PORT = 8000` (l.35); `app` is
imported at module level (l.31); under `__main__`, `--ouvrir` is an
`add_argument` and `start_opener(f"http://{HOST}:{PORT}/", HOST, PORT)`
(l.51) sits under `if args.ouvrir:`; `uvicorn.run(app, host=HOST,
port=PORT, ...)` (l.52-58). `.claude/launch.json` runs a test cockpit on
port 8001. HP4 requires the `--ouvrir` argument and every `start_opener`
call under an `if` naming `ouvrir`; HP5 reads `launch.json` only.
Consequence: the sandbox port is 8002 (drafting decision 2); `PORT`
becomes `cockpit_port(IS_SANDBOX)`; the `start_opener` call keeps its
`if args.ouvrir:`.

### R-06 — `cockpit/origin_guard.py`
Opened: `src/world_engine/cockpit/origin_guard.py:1-80`.
Finding: a write is refused unless the `Host` hostname, and the `Origin`
when sent, are in `LOCAL_HOSTNAMES`; « The rule is hostname-only, never
port ».
Consequence: the sandbox cockpit on 8002 writes without any change here.

### R-07 — `scripts/backup.py`
Opened: `scripts/backup.py:40-110`.
Finding: the copy is `source = sqlite3.connect(src)`, `target =
sqlite3.connect(tmp)`, `source.backup(target)`, both closed in `finally`,
then `os.replace(tmp, dest)`; a read-only peek opens
`f"file:{src}?mode=ro"` with `uri=True`.
Consequence: C-02's copy uses the same `Connection.backup`, but writes
INTO a connection on the sandbox file itself, never a rename over it: a
renamed main file beside a stale `-wal` of the old one would be replayed
onto the new one. The backup API writes through SQLite's pager.

### R-08 — `cockpit/day_runner.py`
Opened: `src/world_engine/cockpit/day_runner.py:1-161`.
Finding: module imports `from ..db import engine` (l.20), no module-level
import naming `routes`; `run_day(batch_id)` (l.78-105): imports
`from .routes import day as _day` inside the function (l.81), opens
`with Session(engine) as db:`, returns None when the day is missing or not
`submitted`/`resolving` (l.88-89), runs `_day.plan_day` then, when the day
is `resolving`, `_day.resolve_day(batch_id, db)` (l.96-98), inside a
`try` whose `except Exception` rolls back and returns
`_record_failure(batch_id, stage, exc)` (l.99-102); `return None` (l.103);
`finally: _STATE["running"] = None`. One `threading.Thread(...,
name="day-runner", daemon=True)` (l.159).
Consequence: B calls the auto-apply after `resolve_day` returns, OUTSIDE
that `try`, in its own `try` that only logs: a failure there must never
write a day failure (it would turn a resolved day `flagged`, R-09).

### R-09 — the resolved day and its publication
Opened: `src/world_engine/cockpit/routes/day.py:760-807`
(`_finalize_resolution`), `src/world_engine/writes/day_runs.py:23-40,
62-75`, `src/world_engine/day_run_reads.py:1-110`,
`src/world_engine/cockpit/routes/day_runs.py:1-140`.
Finding: `_finalize_resolution` sets `pass_play.status = "resolved"` and
commits (l.789, l.805), the day's `ProposedMutation` rows included.
`write_day_run_failure` turns the day `flagged`. `pending_proposals(db,
pass_play_id)` (day_run_reads l.80) counts the day's proposals in
`("proposed", "approved")`; `POST /api/day-runs/{batch_id}/publier`
(day_runs l.99-114) refuses 409 `PENDING_REVIEW` while it is > 0, takes
`text` None as the narrator's `batch.final_result`, and acts only on a
batch of the active world (`_active_world_day`, « Journée introuvable. »).
`publish_day` refuses a day not `resolved` or already published.
`unpublished_day(db, character_id)` (l.69-77): the character's oldest day
with `published_at` NULL and status not `abandoned`. `latest_failure`
(l.29-35); `STAGE_LABELS_FR` (l.18), `CODE_LABELS_FR` (l.19-26).
Relaunch and abandon: `POST /api/day-runs/{batch_id}/relancer`,
`/abandonner` (day_runs l.49-68).
Consequence: an auto-apply failure leaves rows `approved`, which keeps
« Satisfaite » refused: that is P1 and C1 as they stand. The Atelier
reuses `publier`, `relancer`, `abandonner` and the three readers.

### R-10 — `_approve_apply_and_commit`
Opened: `src/world_engine/cockpit/routes/mutations.py:606-645`.
Finding: `_approve_apply_and_commit(mut, db, now, call=None)`: inside
`db.begin_nested()` runs `_apply_mutation`; success -> `status =
"applied"`, `applied_at = now`, `db.add(mut)`, `record_review` only when
`call` is not None, `db.commit()`; any exception -> `status = "approved"`,
`creator_notes` gains `[apply error] <message>`, commit; returns
`{"status": ...}`. Docstring: « None for an auto-applied `skill_progress`
(INV-15), which nobody reviewed ». `approve_mutation` sets
`mut.reviewed_at = now` before calling it (l.675-681).
`_append_note(existing, note)` (l.687) joins with a newline and strips.
Consequence: C-03 calls it with three arguments; it sets
`reviewed_at` and appends the marker itself, with no `db.add` of its own.

### R-11 — precedent and gate of the auto-apply shape
Opened: `src/world_engine/cockpit/skill_progress.py:85-110`;
`tooling/verify/checks/review_recording.py:117-182, 236-246`
(implementation).
Finding: `skill_progress` builds a `ProposedMutation`, then
`from .routes.mutations import _approve_apply_and_commit` (lazy, l.103)
and `_approve_apply_and_commit(mut, db, datetime.now(UTC))` (l.104).
RD3's implementation applies a `relation_change` that way and requires
`applied` and zero `mutation_review` rows. Its fixture builds world
« Suivi », characters Brakk (player) and Odo (npc), faction Garde, a
ledger line, and `_relation(ids, delta=5, with_b=True)` = `{"entity_a_id":
brakk, "intensity_delta": delta, "relation_type": "trust"}` plus
`"entity_b_id": odo` when `with_b`; without `entity_b_id` the apply fails
(RD3). RD5 counts `record_review(` in `routes/mutations.py` (eight).
Consequence: B's module uses the lazy import and the three-argument call;
`routes/mutations.py` is not edited (RD5 stays true). B's check builds its
proposals with the same two payloads.

### R-12 — what a day proposes
Opened: `src/world_engine/day_mutations.py:1-30, 140-275`;
`day_events.py:110-125`; `day_concordance.py:520-535`;
`quest_designer.py:380-390`; `cockpit/routes/mutations.py:419-475,
559-604`; grep of `mutation_type="` under `src/` (pasted in (c)).
Finding: rows with `pass_play_id` set: `agenda_step_change`,
`knowledge_change`, `new_knowledge` (day_mutations), `event_creation`
(day_events, `proposed_by` code), `entity_creation` (day_concordance's
germs), and `quest_offer_creation` when a quest request carries a day
(quest_designer l.385). `_apply_mutation`'s appliers dict (l.453-467)
holds 13 types; `entity_creation` is short-circuited by
`_approve_entity_creation_shortcircuit` (l.559) before
`_approve_apply_and_commit`. The step roll's skill point is granted by the
`agenda_step_change` applier itself (`grant_step_roll`,
`cockpit/mutations.py:830`).
Consequence: `entity_creation` is skipped (P1), `quest_offer_creation`
skipped (drafting decision 3); everything else goes through the helper.

### R-13 — `ProposedMutation` and `PassPlay`
Opened: `src/world_engine/models/pipeline.py:62-100, 139-191`.
Finding: `ProposedMutation`: `pass_play_id` (indexed), `mutation_type`,
`payload` (JSON), `status` (default `proposed`), `rationale`,
`creator_notes`, `proposed_by`, `proposed_at`, `reviewed_at`,
`applied_at`. No `created_at`. `PassPlay`: `batch_id`, `session_id`,
`character_id`, `declared_action`, `status`, `submitted_at`,
`published_text`, `published_at`. `PASS_PLAY_STATUSES` =
`("submitted", "resolving", "resolved", "flagged", "abandoned")`
(`writes/pipeline.py:63`). `Batch.day_number` (l.44), `Batch.final_result`
(l.52).
Consequence: order the day's proposals by `(proposed_at, id)`; the
Atelier's states derive from `status` and `published_at` (case table (b)).

### R-14 — `review_recording` and `mutation_review` CHECKs
Opened: `src/world_engine/models/pipeline.py:222-248`.
Finding: `mutation_review.via IN ('unit','batch')`.
Consequence: a `via='sandbox'` would need a migration: no review is
recorded instead (R-10, R-11). The marker in `creator_notes` tells an
auto-applied row from a reviewed one.

### R-15 — `canon_write_policy.txt` and `single_canon_write.py`
Opened: `tooling/verify/canon_write_policy.txt` `[CANON_TABLES]`;
`tooling/verify/checks/single_canon_write.py:186-189, 470-487`.
Finding: `proposed_mutation` is not a canon table. A write site is a
`.add()`/`.delete()` on, or an `.execute()`/`.exec()` with `INSERT INTO`,
`DELETE FROM` or `UPDATE` text on, a receiver named as a Session; a
`sqlite3` connection is not one.
Consequence: `day_sandbox.py` sets attributes only (no `db.add`);
`sandbox.py`'s `sqlite3` calls are outside the check's scope.

### R-16 — `day_chain_world.py` (INV-71)
Opened: `tooling/verify/checks/day_chain_world.py:1-40, 109`.
Finding: day modules are every `src/world_engine/day_*.py` and
`src/world_engine/cockpit/day_*.py` (glob, l.109), at least 16 files; none
may hold `World.is_active`, `_world_id(`, `active_world_id(`,
`_player_character` or `resolve_active_pc` (code tokens).
Consequence: `cockpit/day_sandbox.py` is a day module and holds none of
them; it receives the day's pass_play id.

### R-17 — `day_runs.py` check (DR2, DR7)
Opened: `tooling/verify/checks/day_runs.py:1-93, 206-290, 477-530`.
Finding: `_fresh_engine()` sets `WORLD_ENGINE_DATABASE_URL` to a temp file
and `WORLD_ENGINE_ENV` default `test` before importing; DR2 swaps
`routes.day.plan_day` / `resolve_day` for stubs and restores them in
`finally`; DR7 requires no module-level import naming `routes` in
`day_runner.py`, exactly one `threading.Thread(` and no `print(`.
Consequence: in every check `db.IS_SANDBOX` is False (the URL is set);
B's check swaps `world_engine.db.IS_SANDBOX` and
`cockpit.day_sandbox.auto_apply_day`, both read at call time.

### R-18 — `.claude/rules/day-chain.md` and the CLAUDE.md contract
Opened: `.claude/rules/day-chain.md`;
`tooling/verify/checks/claude_md_contract.py:77-80, 132-230`;
`tooling/verify/baselines/invariant_ids.retired`; `CLAUDE.md`.
Finding: day-chain.md's `paths:` lists six globs, among them
`src/world_engine/cockpit/day_*.py`; it holds INV-70 and INV-71. The
highest live id is INV-71; live plus retired ids must be exactly INV-01
to the highest. Budgets: CLAUDE.md 22 000 characters (now 20 935), a
rule file 4 000 (day-chain.md 1 090 bytes), 100-character lines; every
`paths:` glob must match a file; an invariant ends with `-- enforced by
<check>.py` (existing) or `[no check]`. CLAUDE.md l.37-39 « Creator
control is structural », l.43 and l.311 `WORLD_ENGINE_ENV=prod|test`,
l.198-202 INV-14 « never auto-applied ».
Consequence: INV-72 goes into day-chain.md in B, enforced by
`sandbox_apply.py`, created in the same commit; each brief adds to
`paths:` only files that exist at its commit.

### R-19 — shell surfaces: `router.js`, `app.py`, `App.svelte`, `Header.svelte`
Opened: `frontend/src/lib/router.js:1-50`;
`src/world_engine/cockpit/app.py:59-89, 141-169, 359-376`;
`frontend/src/App.svelte:1-60`; `frontend/src/Header.svelte:1-140`.
Finding: `SHELL_ROUTES` (router.js l.10) and `_SHELL_ROUTES` (app.py
l.359) are both `["/play", "/creation", "/creation/{sub_tab}",
"/observation", "/journee", "/lore"]`; `parse` maps `/lore` (l.22) and
falls back to `play`; `navigate(surface, subTab)` (l.35). App.svelte
imports each surface (Lore l.7), `applyRoute` calls `showSurface` unless
`surface !== 'observation' && surface !== 'journee' && surface !==
'lore'` is false (l.29), mounts `<Lore active={currentSurface ===
'lore'} />` (l.59). Header: `mode-tab` buttons (Lore l.82),
`<DayRunBanner />` (l.91), `<span class="local-badge">` (l.101), its style
(l.139). Routers are included in app.py l.141-169; route modules imported
l.59-89.
Consequence: D adds `/atelier` last in both lists, the `parse` branch,
`'atelier'` to the exclusion test, the mount, and the tab.

### R-20 — `legacy_mount.py` rule 7
Opened: `tooling/verify/checks/legacy_mount.py:1-48, 285-320`.
Finding: `_SHELL_ROUTES` (AST) must equal router.js `SHELL_ROUTES`
(regex) as ORDERED lists.
Consequence: both lists change in the same commit of D, same order.

### R-21 — Journée as the surface pattern
Opened: `frontend/src/journee/Journee.svelte:1-130`.
Finding: `let { active = false } = $props();`; `MAX_DECLARATION_CHARS =
4000` mirrored by hand from `writes/pipeline.py:53` (l.51); a `$effect`
(l.53) reads `void serverState.worldId; void serverState.playerId;` then
reloads; the root is `<div class="app-view" id="journee-view"
style:display={active ? '' : 'none'}>` (l.78); panels use
`class="queue-panel"` (l.90).
Consequence: the Atelier mounts the same way and reuses `app-view` and
`queue-panel`.

### R-22 — requests and errors in the creator shell
Opened: `frontend/src/creation/sheetRequest.svelte.js:32-37`;
`frontend/src/lib/errorMessage.js`;
`tooling/verify/checks/frontend_error_message.py:1-22` (law; FE2 and FE3
in its implementation).
Finding: `api(path, options)` fetches, throws `new
Error(errorMessage(data, ...))` on a non-OK answer, returns the JSON.
INV-69: no file outside `joueur/` and `lib/errorMessage.js` reads
`detail` into a message.
Consequence: every Atelier request goes through `api`; errors shown are
`e.message`.

### R-23 — the day worker's banner and the store pattern
Opened: `frontend/src/DayRunBanner.svelte:1-40`;
`frontend/src/journee/dayRuns.svelte.js:1-90`.
Finding: the banner polls `/api/day-runs/etat` every 5 s from `onMount`
with `setInterval` and clears it on destroy; `dayRuns.svelte.js` exports a
`$state` object and async functions calling `api`.
Consequence: the Atelier store follows this shape; its poll is an
`onMount` interval, never a `$effect` (INV-55).

### R-24 — the narrative's passages
Opened: `src/world_engine/day_narration.py:65-68, 124-147`.
Finding: `assemble_beats` writes one text per step, each prefixed by
`BAND_MARKERS[step.band]` (`[RÉUSSITE]`, `[PARTIEL]`, `[ÉCHEC]`,
`[BLOQUÉ]`, `[RECHERCHE]`), joined by `"\n\n"`.
Consequence: a passage is a blank-line-separated block (C-05), its marker
kept; 0133 will name passages by the same numbers.

### R-25 — the active world and PC in a creator route
Opened: `src/world_engine/cockpit/crud/_shared.py:67-87`;
`src/world_engine/active_pc.py:43-55`.
Finding: `_world_id(db)` -> 400 « No active world. ... » when none;
`_player_character(db, world_id)` -> `resolve_active_pc`, 400
`NO_PC_MESSAGE`, 409 `CHOOSE_PC_MESSAGE`.
Consequence: the Atelier routes use both (INV-70).

### R-26 — the review queue's place
Opened: `frontend/src/creation/tabs.js:400-410`.
Finding: Création's sub-tab key `queue` (l.405).
Consequence: « Ouvrir la file » is `navigate('creation', 'queue')`.

### R-27 — names not taken
Opened: `grep -rn "api/environment\|api/atelier\|/atelier\|sandbox"` over
`src`, `frontend/src`, `scripts`, `tooling/verify` (pasted in (c)).
Finding: one hit, a comment of `origin_guard.py` (« sandboxed or
opaque »).
Consequence: every new name of this lot is free.

### R-28 — `proposal_producers.py` PP3
Opened: `tooling/verify/checks/proposal_producers.py:1-24` (law) and
`:129-150` (`check_pp3`, implementation).
Finding: `auto_modules` is the set of files holding a `ProposedMutation(`
whose producer's kind is `auto`; for every module of the package, `path
== ROUTES or path in auto_modules` is skipped, else a call (by `Name` or
`Attribute`) to `_approve_apply_and_commit` or `_apply_mutation` fails
« PP3: <path> applies a proposal itself ». No other exemption exists.
Consequence: INV-72's applier must be named in PP3 as the one
non-producing module allowed to apply, and only while it starts with
`require_sandbox()`.

## Contract sheet

### C-01 — `db.py` additions
Produced by: BRIEF-0132-A   Consumed by: A, B, C, D (through C-06)
- `_SANDBOX_DB_PATH = Path.home() / ".world_engine" / "sandbox" /
  "world_engine_sandbox.db"` (module level, beside l.46-47).
- In `_resolve_database_url()`, first statements: `env =
  os.getenv("WORLD_ENGINE_ENV")`, `explicit_url =
  os.getenv("WORLD_ENGINE_DATABASE_URL")`; `if env == "sandbox" and
  explicit_url: raise RuntimeError(SANDBOX_WITH_URL)` where the message is
  exactly « WORLD_ENGINE_ENV=sandbox never combines with
  WORLD_ENGINE_DATABASE_URL. Refusing to start. »; then the existing
  explicit-URL return, `prod`, `test`, then `if env == "sandbox": return
  f"sqlite:///{_SANDBOX_DB_PATH}"`; the final top-level raise's message
  becomes « WORLD_ENGINE_ENV must be 'prod', 'test' or 'sandbox' (or set
  WORLD_ENGINE_DATABASE_URL explicitly). Refusing to start with no
  resolved database. »
- `IS_SANDBOX: bool = os.getenv("WORLD_ENGINE_ENV") == "sandbox"`, right
  after `DATABASE_URL = _resolve_database_url()`. True only when the
  resolver took the sandbox branch (the URL case raised before).
Error cases: the two raises above. Modules under `src/` read
`db.IS_SANDBOX` at call time through the module (`from .. import db as
_dbmod`), never `from ..db import IS_SANDBOX`, so a check can swap it; a
launcher under `scripts/` may import the name.

### C-02 — `world_engine/sandbox.py`
Produced by: BRIEF-0132-A   Consumed by: A (script, cockpit), B, C
- `PROD_PORT = 8000`, `SANDBOX_PORT = 8002`.
- `cockpit_port(is_sandbox: bool) -> int`: `SANDBOX_PORT` if
  `is_sandbox` else `PROD_PORT`.
- `SANDBOX_MARKER = "sandbox-auto"` (a line of `creator_notes`).
- `SANDBOX_ONLY_MESSAGE = "Réservé au bac à sable : lance le cockpit avec
  WORLD_ENGINE_ENV=sandbox."`
- `class SandboxOnly(RuntimeError)`.
- `require_sandbox() -> None`: raises `SandboxOnly(SANDBOX_ONLY_MESSAGE)`
  unless `_dbmod.IS_SANDBOX` (read at call time).
- `class SandboxCopyRefused(ValueError)`: its message is shown as is.
- `copy_prod_into_sandbox(prod_path: Path, sandbox_path: Path) -> dict`:
  refuses (raises `SandboxCopyRefused`) with « La base prod est introuvable
  ou vide : <path> » when `prod_path` is missing or 0 bytes, and with « La
  copie et la prod seraient le même fichier. » when both resolve to the
  same path; else creates `sandbox_path.parent`, opens `source =
  sqlite3.connect(str(prod_path))` and `target =
  sqlite3.connect(str(sandbox_path))`, `source.backup(target)`, reads
  `SELECT COUNT(*) FROM world` on `target`, closes both in `finally`;
  returns `{"worlds": <int>}`. Never renames or deletes a file.
- `missing_copy_message(sandbox_path: Path) -> Optional[str]`: None when
  the file exists and is non-empty, else « Le bac à sable n'existe pas
  encore : lance d'abord python scripts/sandbox_copy.py. »
Imports: `sqlite3`, `pathlib.Path`, `typing.Optional`, `from . import db
as _dbmod`. No model import, no Session.

### C-03 — `cockpit/day_sandbox.py`
Produced by: BRIEF-0132-B   Consumed by: B (`day_runner.py`), B's check
- `AUTO_SKIPPED_TYPES: tuple[str, ...] = ("entity_creation",
  "quest_offer_creation")`.
- `auto_apply_day(db: Session, pass_play_id: str) -> dict`: first
  statement `require_sandbox()` (C-02); selects the `ProposedMutation`
  rows with `pass_play_id == pass_play_id` and `status == "proposed"`,
  ordered by `(proposed_at, id)`; for each whose `mutation_type` is in
  `AUTO_SKIPPED_TYPES`: counted in `left`, untouched; else
  `now = datetime.now(UTC)`, `mut.reviewed_at = now`, `mut.creator_notes
  = _append_note(mut.creator_notes, SANDBOX_MARKER)`, then
  `_approve_apply_and_commit(mut, db, now)` (three arguments, lazy import
  from `.routes.mutations` inside the function); its `status` answer
  `applied` counts in `applied`, anything else in `needs_attention`.
  Returns `{"applied": int, "needs_attention": int, "left": int}`.
- Never calls `record_review`, never builds a `ReviewCall`, never calls
  `_apply_mutation` directly, never `db.add`.
Error cases: `SandboxOnly` before any read when not in the sandbox.

### C-04 — the worker's call
Produced by: BRIEF-0132-B   Consumed by: B's check
In `run_day`, after the `try`/`except` of the plan and resolve stages and
only when they returned no failure and the stage `resolve` ran
successfully: `if _dbmod.IS_SANDBOX:` then, in its own `try`, `from . import
day_sandbox as _sandbox` and `_sandbox.auto_apply_day(db, <the day's
pass_play id>)` with the same `Session`; `except Exception` logs
`_log.exception(...)` and nothing else (no failure row, no rollback of the
resolved day). `run_day`'s return values are unchanged.

### C-05 — `atelier_reads.py`
Produced by: BRIEF-0132-C   Consumed by: C (routes), D (through C-06)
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
- `EFFECT_LABELS_FR: dict[str, str]`: the 13 appliers' types plus
  `entity_creation` -- `relation_change` « Relation », `new_knowledge`
  « Nouveau savoir », `status_change` « État », `knowledge_change`
  « Savoir », `goal_change` « But », `npc_move` « Déplacement »,
  `event_creation` « Événement », `resource_change` « Ressources »,
  `agenda_step_change` « Étape d'un plan », `agenda_creation` « Nouveau
  plan », `agenda_delegation` « Délégation », `skill_progress`
  « Compétence », `quest_offer_creation` « Offre de quête »,
  `entity_creation` « Nouvelle entité »; an unknown type reads as itself.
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

### C-06 — routes `cockpit/routes/atelier.py`
Produced by: BRIEF-0132-C   Consumed by: D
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

### C-07 — the environment store
Produced by: BRIEF-0132-D   Consumed by: D (Header, Atelier)
`frontend/src/lib/environment.svelte.js`: `export const environmentState
= $state({ sandbox: false, loaded: false })`; `export async function
loadEnvironment()` calls `api('/api/environment')`, sets `sandbox` and
`loaded`; a failure leaves `sandbox` false and `loaded` true.

### C-08 — the Atelier store
Produced by: BRIEF-0132-D   Consumed by: D (Atelier.svelte)
`frontend/src/atelier/atelier.svelte.js`: `atelierState = $state({
character: null, days: [], current: null, viewed: null, draft: '',
busy: false, error: '' })`; `loadAtelier()` (GET `/api/atelier`, sets
`character`, `days`, `current`, clears `viewed` when it names the current
day); `viewDay(batchId)` (GET `/api/atelier/jour/{id}` into `viewed`; the
current day's id sets `viewed` null); `declare()` (POST declare with
`draft`, then `draft = ''` and `loadAtelier()`); `satisfied()` (POST
`publier` `{"text": null}` on `current.batch_id`, then `loadAtelier()`);
`relaunch()` / `abandon()` (the two routes on `current.batch_id`, then
`loadAtelier()`). Every call through `api`; `error` = `e.message`; `busy`
true during an action.

## Gate output

(a) Property trace -- property, finding, declaring file opened:
- the copy's 93 cascade deletes -> R-01, `writes/worlds.py`.
- resolver order, paths, final raise, `load_dotenv` -> R-02, `db.py`.
- env_fail_closed's rules -> R-03, `env_fail_closed.py` implementation.
- env_guard's rule (a) -> R-04, `env_guard.py`.
- `PORT`, `start_opener` under `--ouvrir`, launch.json on 8001, HP4/HP5
  -> R-05, `scripts/cockpit.py`, `.claude/launch.json`, `home_page.py`.
- hostname-only origin rule -> R-06, `origin_guard.py`.
- backup API usage -> R-07, `scripts/backup.py`.
- worker structure, lazy routes import, failure path -> R-08,
  `cockpit/day_runner.py`.
- resolved status and commit, publish refusal, `pending_proposals`,
  `unpublished_day`, `latest_failure`, labels -> R-09, `routes/day.py`,
  `writes/day_runs.py`, `day_run_reads.py`, `routes/day_runs.py`.
- the helper's behaviour with `call=None` -> R-10, `routes/mutations.py`.
- the skill_progress precedent, RD3's payloads, RD5 count -> R-11,
  `skill_progress.py`, `review_recording.py` implementation.
- the day's proposal types, the entity_creation short-circuit, the step
  roll in the applier -> R-12, the producers and `routes/mutations.py`,
  `cockpit/mutations.py`.
- `ProposedMutation` / `PassPlay` / `Batch` columns, statuses -> R-13,
  `models/pipeline.py`, `writes/pipeline.py`.
- `mutation_review.via` CHECK -> R-14, `models/pipeline.py`.
- canon tables, write-site detection -> R-15, the policy file and
  `single_canon_write.py` implementation.
- day-module glob and banned tokens -> R-16, `day_chain_world.py`.
- fixture URL, stub swap, DR7 -> R-17, `day_runs.py` check.
- rule file, budgets, ids, CLAUDE.md lines -> R-18, `day-chain.md`,
  `claude_md_contract.py`, the retired baseline, `CLAUDE.md`.
- shell lists, parse, exclusion test, mounts, tabs, router includes ->
  R-19, `router.js`, `app.py`, `App.svelte`, `Header.svelte`.
- ordered route-list equality -> R-20, `legacy_mount.py`.
- surface pattern, `MAX_DECLARATION_CHARS` -> R-21, `Journee.svelte`.
- `api` and INV-69 -> R-22, `sheetRequest.svelte.js`,
  `frontend_error_message.py`.
- poll and store shape -> R-23, `DayRunBanner.svelte`,
  `dayRuns.svelte.js`.
- passages' separator and markers -> R-24, `day_narration.py`.
- active world and PC refusals -> R-25, `crud/_shared.py`,
  `active_pc.py`.
- queue sub-tab key -> R-26, `creation/tabs.js`.

(b) Case tables:

`day_state` (C-05):

| status | published_at | state |
|---|---|---|
| submitted | None | en_cours |
| resolving | None | en_cours |
| resolved | None | a_lire |
| resolved | set | publiee |
| flagged | None | en_echec |
| abandoned | None | abandonnee |
| other | any | ValueError |

`published_at` is set only on a `resolved` day (`publish_day`, R-09), so
`submitted`/`resolving`/`flagged`/`abandoned` with it set do not occur.

`auto_apply_day` per row (C-03):

| row | outcome | count |
|---|---|---|
| another day's, or no day | not selected | -- |
| `status != proposed` | not selected | -- |
| `entity_creation` / `quest_offer_creation`, proposed | untouched | left |
| other type, apply succeeds | applied, marker, no review | applied |
| other type, apply fails | approved, `[apply error]`, marker, no review | needs_attention |
| not in the sandbox | `SandboxOnly`, nothing read | -- |

The worker's call (C-04):

| sandbox | plan | resolve | auto-apply called | failure row |
|---|---|---|---|---|
| no | ok | ok | no | no |
| yes | ok | ok | once, after resolve | no |
| yes | raises | -- | no | yes (plan) |
| yes | ok | raises | no | yes (resolve) |
| yes | ok | ok, auto-apply raises | once | no, day stays resolved |
| yes | day not runnable | -- | no | no |

The Atelier page (D):

| current | shows |
|---|---|
| None | the declaration box |
| en_cours | the declaration, « Journée en calcul… », polled every 5 s |
| en_echec | the declaration, the failure, « Relancer », « Abandonner » |
| a_lire, pending 0 | the declaration, the passages, the effects folded, « Satisfaite » enabled |
| a_lire, pending > 0 | the same, the waiting notice and « Ouvrir la file », « Satisfaite » disabled |
| a past day viewed | its declaration and passages, read only, « Revenir à la journée en cours » |

(c) Enumerations:

```
$ python3 -c "...ast over writes/worlds.py..."
_SUBQUERY_SCOPED_DELETES 19
_DIRECT_WORLD_SCOPED_DELETES 74
_REFUSING_TABLES 2

$ grep -rn 'mutation_type="' --include=*.py src | cut ... | sort | uniq -c
      1 agenda_step_change
      2 entity_creation
      1 event_creation
      2 knowledge_change
      3 new_knowledge
      1 skill_progress
      1 status_change
(quest_designer.py:389 writes mutation_type=QUEST_OFFER_CREATION, a name)

$ grep -rn "api/environment\|api/atelier\|/atelier\|sandbox" \
    --include=*.py --include=*.js --include=*.svelte src frontend/src scripts tooling/verify
src/world_engine/cockpit/origin_guard.py:47:    http(s) origin. `Origin: null` (sandboxed or opaque) is refused."""

$ grep -rn "_approve_apply_and_commit\|_batch_approve(" src --include=*.py | grep -v "def "
src/world_engine/cockpit/skill_progress.py:14:  ... (docstring)
src/world_engine/cockpit/skill_progress.py:103:  from .routes.mutations import _approve_apply_and_commit
src/world_engine/cockpit/skill_progress.py:104:  result = _approve_apply_and_commit(mut, db, datetime.now(UTC))
src/world_engine/cockpit/routes/mutations.py:681:    return _approve_apply_and_commit(mut, db, now, call)
src/world_engine/cockpit/routes/mutations.py:806:        return _batch_approve(body.mutation_ids, now, db)

$ grep -rhoE "INV-[0-9]+" CLAUDE.md .claude/rules | sort -t- -k2 -n | uniq | tail -1
INV-71

$ grep -rn "cockpit.py\|PORT\b\|8000" tooling/verify/checks/*.py
(home_page.py only: HP4 reads scripts/cockpit.py for --ouvrir and start_opener)
```

(d) Families: C-05's two day shapes were written before `day_summaries`
and `day_detail`, and re-read after `day_detail`: both carry `batch_id`,
`day_number`, `state`, `state_label`. Done.

(e) Gates -- the module that satisfies each:
- Proposed: `sandbox_env.py` <- `db.py`, `sandbox.py`,
  `scripts/sandbox_copy.py`, `scripts/cockpit.py` (A).
  `sandbox_apply.py` <- `cockpit/day_sandbox.py`, `cockpit/day_runner.py`,
  `.claude/rules/day-chain.md` (B). `atelier.py` <- `atelier_reads.py`,
  `cockpit/routes/atelier.py`, `app.py` (C); the frontend files and the
  build (D).
- Passed: `env_fail_closed.py` <- `db.py` keeps its shape (R-03).
  `env_guard.py` <- `sandbox_copy.py` sets the env first (R-04).
  `home_page.py` HP4/HP5 <- `cockpit.py` keeps `--ouvrir` and the guarded
  call; `launch.json` untouched (R-05). `review_recording.py` RD5 <-
  `routes/mutations.py` untouched (R-11). `day_runs.py` DR7 <-
  `day_runner.py`: the new imports are `from .. import db as _dbmod` (not
  `routes`) and a lazy `day_sandbox` import (R-17). `day_chain_world.py`
  DW1 <- `day_sandbox.py` holds no banned token (R-16).
  `single_canon_write.py` <- no new write site (R-15).
  `proposal_producers.py` PP3 <- `cockpit/day_sandbox.py`, named in PP3 as
  INV-72's applier (AMENDMENT-0132-01).
  `claude_md_contract.py` <- INV-72 enforced by a check created in the
  same commit, globs added with their files, budgets (R-18).
  `legacy_mount.py` rule 7 <- both route lists in one commit (R-20).
  `frontend_error_message.py` <- `api` only (R-22). `effect_self_write.py`
  <- no `$effect` writes and reads the same `$state` (R-23).
  `stylesheet_partition.py`, `static_asset_freshness.py` <- component-
  scoped styles with `atelier-` / `sandbox-` class names, the build
  committed (D). `file_map.py` <- every new module has a docstring and
  `FILE_MAP.md` is regenerated in its brief. `decisions_index.py` <- the
  record's header form (D).

## Amendments
- AMENDMENT-0132-01 -- INV-14's check (PP3) names cockpit/day_sandbox.py as
  INV-72's applier; INV-15 reworded. Briefs touched: B. Gates re-run:
  proposal_producers, sandbox_apply, skill_progression, claude_md_contract.

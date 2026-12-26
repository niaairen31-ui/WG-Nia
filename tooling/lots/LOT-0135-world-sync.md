# LOT — TICKET-0135 "Update the world"

Lot RECON run in the chat session on `main` at `315f8b8` (TICKET-0134 and
TICKET-0136 merged; schema v2.34). Briefs are executed one per session; this
header is authoritative on any conflict with a brief's embedded copy.

## Objective and cut

Nia plays and corrects a world in the sandbox. One click in prod, « Mettre à
jour le monde », and prod has it as it is there, the character she played and
his days included. Nothing is listed for her to review.

The lot stops there. Not in it: a world born in the sandbox, runtime entity
types, shared prompts, merging two versions of a world.

## How this lot is built

The three steps were written, run and proven in the chat session on a clone
of `main` at `315f8b8`. Each brief comes with a patch of the same name, less
what is generated (`FILE_MAP.md`, `DECISIONS_INDEX.md`, the frontend build).
The patches were applied in order on a clean clone; after each, the checks
named in its brief were green; the fifteen mutations tried on the finished
tree, those the briefs name among them, were red. After the last patch the
tree was the one built, and the whole corpus green (223 of 223, the two new ones included). The button
was then driven in Chrome with a prod cockpit and a sandbox cockpit really
running side by side on the pilot world: an update, a second click, a world
changed in prod, « Annuler », « Mettre à jour quand même », then the way back.
What was not run here: Windows, and a world Nia has played for days.

## Briefs in this lot

- A -- `world-sync-engine`: the update, its refusals, its route; INV-76.
- B -- `copy-and-undo`: « Recopier » warns; the way back.
- C -- `update-button`: the click, the decision record.

## Dependency graph

B and C need A. C needs B only for the patches, cut in the order A, B, C:
keep it.

## RECON

### R-01 — a world's tables
Opened: `src/world_engine/writes/worlds.py` (whole); `tooling/verify/checks/world_cascade.py` W1-W4.
Finding: `_DIRECT_WORLD_SCOPED_DELETES`, `_SUBQUERY_SCOPED_DELETES` and `_REFUSING_TABLES` name every world-reaching table of the metadata but the four staging ones; W1 turns red when a new one is not named. The cascade defers the foreign keys and leaves the commit to its caller. The check's fixture puts a row in every table.
Consequence: The tables an update carries are read from those tuples: a new table is carried the day the cascade names it. The same fixture proves the update.

### R-02 — what leaves a world
Opened: `SQLModel.metadata`, every foreign key enumerated (gate c).
Finding: One foreign key goes from a world table to a table that is not one: `pc_draft.user_id -> user`. None comes in. Every world table has `id` as its only primary key.
Consequence: A user prod does not know comes with the draft that names him; no other global row is carried.

### R-03 — the staging tables
Opened: `link_author.py` `purge_world_link_batches`; `npc_group_author.py` `purge_world_npc_batches`; `cockpit/routes/creator.py` `delete_world`.
Finding: The two agents' staging rows are deleted by their own modules, after the cascade, in its transaction.
Consequence: The update calls both, and does not carry the sandbox's.

### R-04 — the sandbox and its copy
Opened: `src/world_engine/sandbox.py`; `src/world_engine/db.py`; `scripts/sandbox_copy.py`.
Finding: The sandbox is a copy of the whole prod file: the ids are the same on both sides. `db._PROD_DB_PATH` and `db._SANDBOX_DB_PATH` are read at call time. The copy asks for « OUI » and says nothing of what it erases.
Consequence: Prod can read the sandbox's file from its own process, and rows are written with their ids. The copy must name what it would lose, now that days live there until the update.

### R-05 — a finished day
Opened: `writes/day_runs.py` `publish_day`, `abandon_day`; `day_run_reads.py` `unpublished_day`; `cockpit/routes/day_runs.py` `publish`.
Finding: « Satisfaite » sets `published_at`; a day is open while that is NULL and its status is not `abandoned`. Publishing refuses while a proposal of the day waits.
Consequence: The same predicate, on the sandbox's file, says which day stops an update. A published day has no unnamed person left.

### R-06 — the backups
Opened: `scripts/backup.py` (whole).
Finding: It keeps the 2 newest `world_engine_*.db` of `~/.world_engine/backups`, not looking into folders.
Consequence: The copies taken before an update go in a folder of their own, or they would push out Nia's.

### R-07 — what a visit writes
Opened: Every GET of `app.openapi()` (122), called on the fixture, all tables compared after each.
Finding: No GET changes a row.
Consequence: Opening prod never makes its world look changed. Choosing the active world or character does write the `world` row: `is_active`, `active_pc_id`, `updated_at` are not compared.

### R-08 — the canon-write gate
Opened: `checks/single_canon_write.py` (its `main` and policy parser); `canon_write_policy.txt`.
Finding: A raw write whose table is an expression is a failure unless its function is listed with `*`, as `delete_world_cascade` is.
Consequence: `replace_world` gets its own line, and lives beside the cascade.

### R-09 — the day worker
Opened: `cockpit/day_runner.py` `no_day_running`, `run_day`.
Finding: `no_day_running` holds the worker and raises `DayRunning` when a day runs; `run_day` on a day that is gone returns None.
Consequence: The update holds prod's worker.

### R-10 — the header and its dialogs
Opened: `frontend/src/Header.svelte`; `App.svelte`; `creation/Modal.svelte`, `worldCrud.svelte.js`, `sheetRequest.svelte.js`; `lib/environment.svelte.js`.
Finding: `environmentState` has `loaded` and `sandbox`; `api` throws the error's text alone; a deleted world does not refresh Play's frame. At 1600 px the header already wraps.
Consequence: The question is a 200 answer, not an error. After an update the page is reloaded. `.sub` is hidden under 1800 px, or the button would cut the title.

### R-11 — the documents under contract
Opened: `checks/claude_md_contract.py` (its constants); `.claude/rules/*.md`.
Finding: CLAUDE.md holds under 22 000 characters (21 177 before the lot); a rule file is listed there and each of its globs matches a file; the highest invariant is INV-75.
Consequence: INV-76, in a new `world-sync.md` whose `paths:` grow with the briefs.

## Contract sheet

### C-01 — what both sides hold, `world_sync.py`
Produced by: A   Consumed by: A, B
`world_tables() -> tuple[str, ...]`; `read_world(connection, world_id) -> list[TableRows(table, columns, rows)]`, the `world` row first; `digest(world) -> str`; `open_days(connection, world_id)`; `take_backup() -> Path`, `backups() -> list[Path]`, newest first; `remember(world_id, digest)`, `baselines() -> dict`; `remember_copy()`; `ahead_in_sandbox() -> list[str]`, world names. Connections are plain `sqlite3`.

### C-02 — the write, `writes.replace_world(world_id, rows, db)`
Produced by: A   Consumed by: A
`rows` is `[(table, columns, values)]`. Calls the cascade, then inserts. Commit-free. `WorldDeleteRefused` as the cascade.

### C-03 — the update, `cockpit/world_sync.update_world(db, world, *, even_if_moved=False)`
Produced by: A   Consumed by: A
Returns `Synced(changed, message)`; `SyncRefused` and `SyncAsks` carry a French message and leave prod as it was. Order: prod only, worker held, the sandbox read, digests compared, prod copied, rows replaced, commit, digest kept.

### C-04 — the route
Produced by: A   Consumed by: C
`POST /api/monde/mettre-a-jour` `{even_if_moved: bool = false}`, on the active world -> `{ok: true, changed, message}`; `{ok: false, ask: true, message}` when she must say yes; 409 with its reason when refused.

## Gate output

(a) Property trace -- by finding: a world's tables and the deferred keys R-01
`writes/worlds.py`; what leaves a world R-02, the metadata itself; staging
rows R-03, the two authoring modules; the files' paths R-04 `db.py`,
`sandbox.py`; an open day R-05 `writes/day_runs.py`, `day_run_reads.py`; the
pruned folder R-06 `scripts/backup.py`; what a visit writes R-07, measured;
the canon gate R-08, its implementation; the worker R-09 `day_runner.py`; the
page R-10, each source; the contract on documents R-11, its implementation.

(b) Case tables.

| The click, in prod | What happens |
|---|---|
| the sandbox's world differs, prod's did not move | prod copied, world replaced |
| both sides equal | « était déjà à jour », no copy |
| prod's world moved since both were equal | asked once; yes replaces it, no changes nothing |
| no digest kept (a sandbox copied before this ticket) | asked once |
| a sandbox day waiting or computing | refused |
| a sandbox day to read, or failed | refused |
| a sandbox day published or abandoned | passes |
| own entity types or prompts, on either side | refused |
| another schema version | refused |
| no sandbox, or the world is not in it | refused |
| a day running in prod, or the database busy | refused |
| the copy of prod fails | refused |
| a row of the sandbox does not stand in prod | rolled back whole, refused |
| the sandbox's cockpit, or a test one | refused |

| Row | In prod after the update |
|---|---|
| any row of the world, in any table the cascade names | the sandbox's |
| `world.is_active` | prod's |
| a `user` a carried draft names, unknown to prod | added |
| a `user` prod has | untouched |
| the agents' staging rows of that world | gone |
| another world, shared prompts, `desk` journal | untouched |

(c) Enumerations. Tables that reach no world: `condition_draft`,
`lore_usage_event`, `schema_meta`, `user`. Foreign keys from a world table to
one of them: `pc_draft.user_id -> user`, and no other. Foreign keys from one
of them to a world table: none. World tables whose primary key is not `id`:
none. GET routes that change a row, of 122: none. Triggers: none
(`grep -rniE "CREATE TRIGGER" src scripts` is empty). After the lot:
« PASS: corpus_gate — 223 check(s) discovered, 223 executed, 223 passed ».

(d) Done: C-01's readers re-read after `ahead_in_sandbox`, the last member.

(e) Gates satisfied, by running them: each brief's « Done means » names the
checks run on its commit. No file moves.

## Amendments

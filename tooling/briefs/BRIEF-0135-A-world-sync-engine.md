<!-- slug: world-sync-engine -->
# BRIEF 0135-A — "Prod takes a whole world from the sandbox"

Lot: LOT-0135-world-sync.md (authoritative on conflict)
Depends on: nothing in this lot
Patch: tooling/briefs/BRIEF-0135-A-world-sync-engine.patch

## Anchors to confirm (Mini-RECON)

Halt if any has moved.

- `src/world_engine/writes/worlds.py` -> `_DIRECT_WORLD_SCOPED_DELETES`, `_SUBQUERY_SCOPED_DELETES`, `_REFUSING_TABLES`, `delete_world_cascade(world_id, db)`.
- `src/world_engine/db.py` -> `_PROD_DB_PATH`, `_SANDBOX_DB_PATH`, `IS_SANDBOX`.
- `src/world_engine/cockpit/day_runner.py` -> `no_day_running()`, `DayRunning`.
- `link_author.purge_world_link_batches(world_id, db)`, `npc_group_author.purge_world_npc_batches(world_id, db)`.
- `.claude/rules/*.md` -> the highest invariant is INV-75.

## Facts carried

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

### R-11 — the documents under contract
Opened: `checks/claude_md_contract.py` (its constants); `.claude/rules/*.md`.
Finding: CLAUDE.md holds under 22 000 characters (21 177 before the lot); a rule file is listed there and each of its globs matches a file; the highest invariant is INV-75.
Consequence: INV-76, in a new `world-sync.md` whose `paths:` grow with the briefs.

## Contracts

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

## Context

Nia plays and corrects a world in the sandbox. One click must bring all of it to prod, with nothing to review. This brief is that click's engine and its route.

## Scope IN

1. Apply the patch, from the repository root, on a clean tree:
   `git apply --index --3way tooling/briefs/BRIEF-0135-A-world-sync-engine.patch`.
   It holds:
   - `src/world_engine/world_sync.py`, `src/world_engine/cockpit/world_sync.py`, `src/world_engine/cockpit/routes/world_sync.py` (new)
   - `src/world_engine/writes/worlds.py`, `writes/__init__.py`, `cockpit/app.py` (edited)
   - `tooling/verify/canon_write_policy.txt`, `checks/single_canon_write.py` (its docstring), `checks/corpus_gate.py` (one timeout), `checks/llm_parse_chokepoint.py` (one allowed site: `world_sync.json` is not a model's words)
   - `tooling/verify/checks/world_sync.py` (new, WS1-WS5)
   - `.claude/rules/world-sync.md` (new, INV-76), `CLAUDE.md`
2. Regenerate what the patch leaves out: `python tooling/glue/gen_file_map.py`.
3. Read the staged diff against this list; it must do this and no more:
   - The world in prod is deleted and written again from the sandbox, in one transaction, after a copy of prod.
   - It refuses, changing nothing: an open day in the sandbox, a world of its own types or prompts, another schema version, no sandbox, a day running in prod, a failed copy, a busy database, a cockpit that is not prod.
   - It asks once when prod's world moved since both sides were equal.
   - The world stays active in prod if it was. No other world, prompt or journal row changes.
4. Prove the checks by the mutations of « Done means », each reverted.

## Scope OUT

- The button (brief C), « Recopier » and the way back (brief B).
- Carrying shared prompts; a world born in the sandbox; runtime entity types.
- Merging two versions of a world: one replaces the other.
- Improving the patch: a defect is reported, not rewritten.

## Invariants to defend

- INV-76, new.
- INV-72, INV-74, INV-75: `require_sandbox()` guards keep their meaning; prod only reads the sandbox's file.
- INV-73: the desk's journal is not opened.

## Decision rights

STOP: an anchor does not hold; the patch does not apply, or applies with a
conflict; a check named below is red after it; the diff does something this
brief does not say.
ADAPT: « corrupt patch » on Windows -> convert the `.patch` file to LF, apply
again, report. A generated file differs from a previous one -> keep the fresh
one.
REPORT-ONLY: wording, style, anything a reader would do otherwise.

> Any finding not listed above that touches neither a CLAUDE.md invariant nor a
> `danger_class` of this ticket: resolve it by the most conservative option
> available, proceed, and report it. Any finding that touches an invariant or a
> `danger_class` is a STOP, whether or not it is listed.

Never run `scripts/world_sync_undo.py`, `scripts/sandbox_copy.py` or the new
route on Nia's files: the check has its own.

## Done means

- [ ] PASS, under `tooling/verify/checks/`: `world_sync.py`, `world_cascade.py`, `single_canon_write.py`, `llm_parse_chokepoint.py`, `sandbox_env.py`, `claude_md_contract.py`, `module_budget.py`, `function_length.py`, `import_cycle.py`, `file_map.py`.
- [ ] Named mutations, each then reverted:
      - `cockpit/world_sync.py`: drop `_require_prod()` from `update_world` -> WS2 red.
      - `cockpit/world_sync.py`: drop `_no_open_day(sandbox, world_id)` -> WS2 red.
      - `cockpit/world_sync.py`: `if held != known and not even_if_moved` becomes `if False` -> WS3 red.
      - `cockpit/world_sync.py`: `_as_active_as(rows[0], active)` becomes `rows[0]` -> WS1 red.
      - `world_sync.py`: `*_DIRECT_WORLD_SCOPED_DELETES` becomes `*_DIRECT_WORLD_SCOPED_DELETES[1:]` in `world_tables` -> WS1 red.
      - `world_sync.py`: `backups()[BACKUPS_KEPT:]` becomes `[]` -> WS4 red.
      - `canon_write_policy.txt`: drop the `replace_world` line -> `single_canon_write.py` red.
- [ ] `WORLD_ENGINE_ENV=test python tooling/verify/checks/corpus_gate.py` is
      green, but for `pipeline_state.py`: the ticket names `world_sync_ui.py`, which brief C creates.
- [ ] Live: none before brief C.
- [ ] `/review-step` then `/close-step`.

## Docs to update

`CLAUDE.md` and `.claude/rules/world-sync.md` (in the patch); `FILE_MAP.md`. No schema change.

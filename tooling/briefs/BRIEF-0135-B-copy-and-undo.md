<!-- slug: copy-and-undo -->
# BRIEF 0135-B — "« Recopier » says what it erases, and an update can be undone"

Lot: LOT-0135-world-sync.md (authoritative on conflict)
Depends on: BRIEF-0135-A
Patch: tooling/briefs/BRIEF-0135-B-copy-and-undo.patch

## Anchors to confirm (Mini-RECON)

Halt if any has moved.

- `src/world_engine/world_sync.py` -> `remember_copy()`, `ahead_in_sandbox()`, `backups()`.
- `scripts/sandbox_copy.py` -> `drop_all()` after `copy_prod_into_sandbox(`, one `input(`.

## Facts carried

### R-04 — the sandbox and its copy
Opened: `src/world_engine/sandbox.py`; `src/world_engine/db.py`; `scripts/sandbox_copy.py`.
Finding: The sandbox is a copy of the whole prod file: the ids are the same on both sides. `db._PROD_DB_PATH` and `db._SANDBOX_DB_PATH` are read at call time. The copy asks for « OUI » and says nothing of what it erases.
Consequence: Prod can read the sandbox's file from its own process, and rows are written with their ids. The copy must name what it would lose, now that days live there until the update.

### R-06 — the backups
Opened: `scripts/backup.py` (whole).
Finding: It keeps the 2 newest `world_engine_*.db` of `~/.world_engine/backups`, not looking into folders.
Consequence: The copies taken before an update go in a folder of their own, or they would push out Nia's.

## Contracts

### C-01 — what both sides hold, `world_sync.py`
Produced by: A   Consumed by: A, B
`world_tables() -> tuple[str, ...]`; `read_world(connection, world_id) -> list[TableRows(table, columns, rows)]`, the `world` row first; `digest(world) -> str`; `open_days(connection, world_id)`; `take_backup() -> Path`, `backups() -> list[Path]`, newest first; `remember(world_id, digest)`, `baselines() -> dict`; `remember_copy()`; `ahead_in_sandbox() -> list[str]`, world names. Connections are plain `sqlite3`.

## Context

A world now lives in the sandbox until it is taken to prod: a new copy can erase days of play. And a copy of prod nobody can put back protects nothing.

## Scope IN

1. Apply the patch, from the repository root, on a clean tree:
   `git apply --index --3way tooling/briefs/BRIEF-0135-B-copy-and-undo.patch`.
   It holds:
   - `scripts/world_sync_undo.py` (new)
   - `scripts/sandbox_copy.py`, `docs/launch-procedure.md`, `.claude/rules/world-sync.md` (edited)
   - `tooling/verify/checks/world_sync.py` (WS6, WS7)
2. Regenerate what the patch leaves out: `python tooling/glue/gen_file_map.py`.
3. Read the staged diff against this list; it must do this and no more:
   - « Recopier » names the worlds not yet taken to prod before it asks for « OUI », and never blocks on an unreadable sandbox.
   - After the copy it keeps each world's digest: the first update then asks nothing.
   - `world_sync_undo.py` puts back the newest copy taken before an update: prod environment only, cockpit stopped, « OUI » typed, its time shown.
4. Prove the checks by the mutations of « Done means », each reverted.

## Scope OUT

- Undoing from the page.
- Choosing an older copy than the last one.
- `scripts/backup.py`: unchanged.
- Improving the patch: a defect is reported, not rewritten.

## Invariants to defend

- INV-76: the undo writes prod from its own backups, never from the sandbox.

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

- [ ] PASS, under `tooling/verify/checks/`: `world_sync.py`, `sandbox_env.py`, `day_snapshot.py`, `claude_md_contract.py`, `file_map.py`.
- [ ] Named mutations, each then reverted:
      - `sandbox_copy.py`: drop `remember_copy()` -> WS6 red.
      - `sandbox_copy.py`: drop the call `_warn_ahead()` in `main` -> WS6 red.
      - `world_sync_undo.py`: `!= "OUI"` becomes `!= "NON"` -> WS7 red.
- [ ] `WORLD_ENGINE_ENV=test python tooling/verify/checks/corpus_gate.py` is
      green, but for `pipeline_state.py`: the ticket names `world_sync_ui.py`, which brief C creates.
- [ ] Live: none before brief C.
- [ ] `/review-step` then `/close-step`.

## Docs to update

`docs/launch-procedure.md` (in the patch).

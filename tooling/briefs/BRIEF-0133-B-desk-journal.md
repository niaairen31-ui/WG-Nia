<!-- slug: desk-journal -->
# BRIEF 0133-B — "The desk journal, a file of its own"

Lot: LOT-0133-atelier-desk.md (authoritative on conflict)
Depends on: BRIEF-0133-A (C-01)
Patch: tooling/briefs/BRIEF-0133-B-desk-journal.patch

## Anchors to confirm (Mini-RECON)

Halt if any has moved.

- `src/world_engine/db.py` -> `@event.listens_for(Engine, "connect")` and `@event.listens_for(engine, "begin")`; `_PROD_DB_PATH`, `_SANDBOX_DB_PATH`, `_TEST_DB_PATH`.
- `src/world_engine/cockpit/app.py` -> `def _start_day_runner_on_startup`.
- `.claude/rules/` -> no `desk.md`; highest live invariant INV-72.

## Facts carried

### R-01 — `db.py` listeners
Opened: `src/world_engine/db.py:103-160`.
Finding: `_enable_sqlite_foreign_keys` listens to `connect` on the `Engine` CLASS: foreign keys, WAL and `isolation_level = None` reach every engine. `_begin_sqlite_transaction` listens to `begin` on the world's `engine` ONLY.
Consequence: A second engine commits each statement alone unless it attaches its own `begin` listener (measured: without it a rollback keeps the row).

### R-02 — model metadata
Opened: `src/world_engine/models/__init__.py:20-66`; `schema_reconcile.py:31-35`; `db.py:163-170`.
Finding: The boot guard, `create_all` and `world_cascade.py` read `SQLModel.metadata`.
Consequence: Journal tables sit on their own `MetaData` and registry and are never imported by `models/__init__.py`.

### R-03 — `single_canon_write.py`
Opened: its implementation, `build_model_tables`, `check_file`.
Finding: Class-to-table attribution globs `models/*.py`, imported or not; a Session write it cannot attribute is a failure; tables outside `[CANON_TABLES]` are ignored.
Consequence: The journal models live in `models/journal.py`; no policy line is needed.

### R-04 — `json_ui_boundary.py` volet c
Opened: its implementation, `_scan_json_columns_one`.
Finding: The class regex is `class (\w+)\(SQLModel`; any JSON column of `models/*.py` must be allow-listed.
Consequence: The regex also accepts `JournalBase`; `DeskProposal.payload` is allow-listed with its reason.

### R-19 — the rule files
Opened: `claude_md_contract.py:60-240`.
Finding: Ids run on without a gap (highest INV-72); every `paths:` glob matches a file; an enforcing check exists; budgets 22 000 and 4 000 characters.
Consequence: INV-73 in B, INV-74 in D; `desk.md`'s paths grow with the files.

## Contracts

### C-04 — the journal, `journal_db.py`, `models/journal.py`, `writes/journal.py`
Produced by: B   Consumed by: C, D, G
`journal_path()`, `journal_exists()`, `ensure_journal()`, `open_journal()` (context manager), `get_journal` (FastAPI). Six tables (`desk-journal-schema.md`). Writers are commit-free; `sweep_interrupted(jdb)` at the sandbox's start.

## Context

J1: comments, decisions, proposals and cards outlive the sandbox's copies, so they live in a second SQLite file. A second engine does not inherit the first one's transactions (R-01): this brief attaches them.

## Scope IN

1. Apply the patch, from the repository root, on a clean tree:
   `git apply --index --3way tooling/briefs/BRIEF-0133-B-desk-journal.patch`.
   It holds:
   - `.claude/rules/desk.md` (new)
   - `CLAUDE.md` (edited)
   - `desk-journal-schema.md` (new)
   - `src/world_engine/cockpit/app.py` (edited)
   - `src/world_engine/journal_db.py` (new)
   - `src/world_engine/models/journal.py` (new)
   - `src/world_engine/writes/journal.py` (new)
   - `tooling/verify/checks/desk_journal.py` (new)
   - `tooling/verify/checks/json_ui_boundary.py` (edited)
2. Regenerate what the patch leaves out: `python tooling/glue/gen_file_map.py`.
3. Read the staged diff against this list; it must do this and no more:
   - `models/journal.py`: six tables on `JOURNAL_METADATA`.
   - `journal_db.py`: the path (prod and sandbox share one), the engine with its own `begin`, the version.
   - `writes/journal.py`: every writer, commit-free.
   - `app.py`: at the sandbox's start, the journal is made and what was half done is reopened.
   - `desk-journal-schema.md`; `.claude/rules/desk.md` with INV-73, listed in CLAUDE.md.
   - `json_ui_boundary.py`: the regex accepts `JournalBase`, `DeskProposal.payload` is allowed.
   - Check `desk_journal.py`.
4. Prove the check by the mutations of « Done means », each reverted.

## Scope OUT

- Any row of it: C and D.
- `scripts/backup.py`: the journal is not backed up.
- The main schema: untouched, v2.34.
- Improving the patch: a defect is reported, not rewritten.

## Invariants to defend

- INV-20: `payload` is what « Accepter » runs, never shown; every shown word is a column.
- INV-08: no canon table is written.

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

## Done means

- [ ] PASS, under `tooling/verify/checks/`: `desk_journal.py`, `json_ui_boundary.py`, `claude_md_contract.py`, `single_canon_write.py`, `import_cycle.py`,
      `file_map.py`.
- [ ] Named mutations, each then reverted:
      - `journal_db.py`: drop `event.listen(engine, "begin", _begin)` -> DJ3 red.
      - `models/journal.py`: `registry=registry()` -> DJ1 red.
      - `journal_db.py`: `_PROD_DB_PATH.parent if here` -> DJ2 red.
- [ ] `corpus_gate.py` is red only on the ticket's checks a later brief
      creates, if at all.
- [ ] Live: Starting the sandbox cockpit makes `journal.db` beside the sandbox's database.
- [ ] `/review-step` then `/close-step` (no schema change).

## Docs to update

`desk-journal-schema.md`, `.claude/rules/desk.md`, CLAUDE.md (in the patch); `FILE_MAP.md` regenerated. No schema changelog entry.

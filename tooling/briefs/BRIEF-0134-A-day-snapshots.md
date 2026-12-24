<!-- slug: day-snapshots -->
# BRIEF 0134-A — "The sandbox is copied before each stage of a day"

Lot: LOT-0134-replay-day.md (authoritative on conflict)
Depends on: TICKET-0136 merged; nothing in this lot
Patch: tooling/briefs/BRIEF-0134-A-day-snapshots.patch

## Anchors to confirm (Mini-RECON)

Halt if any has moved.

- `src/world_engine/cockpit/day_runner.py` -> `_day.plan_day(batch_id, db)` and `_day.resolve_day(batch_id, db)` in `run_day`; `_loop` calls `run_day(batch_id)`; `_START_LOCK`.
- `src/world_engine/sandbox.py` -> `require_sandbox`; `copy_prod_into_sandbox` writes through `source.backup(target)`.
- `scripts/sandbox_copy.py` -> the last line of `main` prints « Bac à sable recopié ».

## Facts carried

### R-01 — the day worker
Opened: `src/world_engine/cockpit/day_runner.py` (whole); `cockpit/day_declare.py`.
Finding: `declare` commits the batch and the `pass_play`, then `enqueue_day`. `run_day` runs `plan_day` (status `submitted`) then `resolve_day` (`resolving`), each committing itself; one worker thread, started by `start_day_runner`, runs days through `_loop`.
Consequence: The day's row and its `batch_id` exist before either stage: a copy taken before a stage keeps them, and the journal's `batch_ref` stays true after the way back. Holding `_loop`'s lock holds every day.

### R-06 — SQLite's backup, both ways
Opened: `src/world_engine/db.py:103-160`; `sandbox.py` `copy_prod_into_sandbox`; measured in the chat on a 39 MB file with the engine open.
Finding: About 0.04 s to copy, 0.05 s to put back; a table born after the copy is gone, WAL kept, `integrity_check` ok; an open reader is not disturbed; with an open write transaction `Connection.backup` retries forever, its `progress` callback being called with status 5 or 6.
Consequence: The restore passes a `progress` that raises past a deadline. The live file is never renamed over.

## Contracts

### C-01 — the snapshots, `day_snapshot.py`
Produced by: A   Consumed by: E
`take(batch_id, stage) -> Snapshot(batch_id, stage, taken_at, path)`, stage `plan` or `resolve`; `latest(batch_id, stage) -> Snapshot | None`; `other_days_moved(snapshot)`, `schema_moved(snapshot) -> bool`; `restore(snapshot)`, `RestoreFailed` when the base stays busy 10 s; `drop_all() -> int`. `take`, `restore`, `drop_all` raise `SandboxOnly` outside the sandbox. `taken_at` is naive UTC.

### C-02 — the worker held still, `day_runner.no_day_running()`
Produced by: A   Consumed by: E
Context manager; `DayRunning` (French message) when a day is running.

## Context

The base of the ticket: nothing is restored yet, the days of the sandbox only start leaving copies.

## Scope IN

1. Apply the patch, from the repository root, on a clean tree:
   `git apply --index --3way tooling/briefs/BRIEF-0134-A-day-snapshots.patch`.
   It holds:
   - `scripts/sandbox_copy.py` (edited)
   - `src/world_engine/cockpit/day_runner.py` (edited)
   - `src/world_engine/day_snapshot.py` (new)
   - `tooling/verify/checks/day_snapshot.py` (new)
2. Regenerate what the patch leaves out: `python tooling/glue/gen_file_map.py`.
3. Read the staged diff against this list; it must do this and no more:
   - `day_snapshot.py`: C-01. One file per day and stage under `snapshots/`, its time in its name; a new copy replaces the old one of its stage and drops the files of published, abandoned and unknown days.
   - `day_runner.py`: a copy before each stage, in the sandbox only, never a day failure; `_loop` runs a day under `_RUN_LOCK`; C-02.
   - `sandbox_copy.py`: forgets the snapshots after a new copy of prod.
   - Check `day_snapshot.py`.
4. Prove the checks by the mutations of « Done means », each reverted.

## Scope OUT

- Calling `restore`: brief E. INV-75 is written there, with its second check.
- Any copy in prod or in the test environment.
- Improving the patch: a defect is reported, not rewritten.

## Invariants to defend

- INV-72: the auto-apply's place in `run_day` does not move.
- INV-73: the journal's file is never read nor written here.
- INV-71: `day_snapshot.py` receives its day.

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

- [ ] PASS, under `tooling/verify/checks/`: `day_snapshot.py`, `sandbox_apply.py`, `sandbox_env.py`, `day_runs.py`, `day_chain_world.py`, `file_map.py`, `claude_md_contract.py`.
- [ ] Named mutations, each then reverted:
      - `day_snapshot.py`: drop `require_sandbox()` from `restore` -> DS1 red.
      - `day_snapshot.py`: `timeout=RESTORE_TIMEOUT_SECONDS` -> `timeout=8.0` -> DS3 red.
      - `day_snapshot.py`: drop `published_at` from `other_days_moved` -> DS5 red.
      - `day_runner.py`: drop `_snapshot` before the resolution -> DS6 red.
      - `day_runner.py`: `with _RUN_LOCK:` -> `if True:` in `_loop` -> DS6 red.
- [ ] `WORLD_ENGINE_ENV=test python tooling/verify/checks/corpus_gate.py` is
      red only on the ticket's checks a later brief creates, if at all.
- [ ] Live: None: nothing shows yet.
- [ ] `/review-step` then `/close-step`.

## Docs to update

`FILE_MAP.md` regenerated.

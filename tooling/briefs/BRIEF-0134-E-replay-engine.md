<!-- slug: replay-engine -->
# BRIEF 0134-E — "« Rejouer »: the way back, the corrections, the routes"

Lot: LOT-0134-replay-day.md (authoritative on conflict)
Depends on: BRIEF-0134-A, C and D
Patch: tooling/briefs/BRIEF-0134-E-replay-engine.patch

## Anchors to confirm (Mini-RECON)

Halt if any has moved.

- `src/world_engine/day_snapshot.py` -> C-01; `cockpit/day_runner.py` -> `no_day_running`.
- `src/world_engine/cockpit/desk_apply.py` -> `accept(db, jdb, proposal, world_id)`, `DeskRefused`.
- `src/world_engine/cockpit/routes/desk.py` -> `_sandbox_only`, `_open_day`, `_proposal`, `_comment`.
- `.claude/rules/` -> highest live invariant INV-74.

## Facts carried

### R-01 — the day worker
Opened: `src/world_engine/cockpit/day_runner.py` (whole); `cockpit/day_declare.py`.
Finding: `declare` commits the batch and the `pass_play`, then `enqueue_day`. `run_day` runs `plan_day` (status `submitted`) then `resolve_day` (`resolving`), each committing itself; one worker thread, started by `start_day_runner`, runs days through `_loop`.
Consequence: The day's row and its `batch_id` exist before either stage: a copy taken before a stage keeps them, and the journal's `batch_ref` stays true after the way back. Holding `_loop`'s lock holds every day.

### R-02 — what the plan commits
Opened: `cockpit/routes/day.py` `_extract_and_concord`, `plan_day`; `day_mutations.py` `_emit_entity_creation`.
Finding: The day's `entity_creation` rows, its plan, its `day_rewrite` trace and the feasibility verdict are committed at plan time; `_emit_entity_creation` always returns `[]` at resolution.
Consequence: The snapshot before the resolution holds the plan and the unnamed people with their ids: « créer » and « rattacher » replay as they are.

### R-06 — SQLite's backup, both ways
Opened: `src/world_engine/db.py:103-160`; `sandbox.py` `copy_prod_into_sandbox`; measured in the chat on a 39 MB file with the engine open.
Finding: About 0.04 s to copy, 0.05 s to put back; a table born after the copy is gone, WAL kept, `integrity_check` ok; an open reader is not disturbed; with an open write transaction `Connection.backup` retries forever, its `progress` callback being called with status 5 or 6.
Consequence: The restore passes a `progress` that raises past a deadline. The live file is never renamed over.

### R-08 — the desk's one door
Opened: `cockpit/desk_apply.py` `accept`, `_same_fact`, `_approved_germ`; `checks/desk_apply.py` DP1.
Finding: `accept` commits the journal first and last, catches every failure and leaves the proposal `proposed` with its reason; `_same_fact` compares the fact's text; DP1 names the importers of `desk_apply`.
Consequence: A replay calls `accept` again on new rows and reads their status. DP1 names one importer more.

### R-09 — a day's effects
Opened: `day_mutations.py` `_EMITTERS`; `day_events.py`; `cockpit/mutations.py:713`; `cockpit/routes/mutations.py` `reject_mutation`.
Finding: A resolved day proposes `agenda_step_change` (its `effects` always `[]`), `knowledge_change`, `new_knowledge`, `event_creation`; `_emit_relation_change` returns `[]`. No emitter calls a model. An applied event's payload may gain `applied_changes`. `reject_mutation` takes a `proposed` row and records a review.
Consequence: No day changes money or a relation today: F1 covers what exists. The same plan and dice give the same payload, `applied_changes` left out.

### R-12 — `atelier_reads.day_detail`
Opened: `atelier_reads.py`; `checks/atelier.py` AT2.
Finding: The outer keys are an exact set; an effect's keys are not.
Consequence: Each effect gains `id` and `removable`.

## Contracts

### C-01 — the snapshots, `day_snapshot.py`
Produced by: A   Consumed by: E
`take(batch_id, stage) -> Snapshot(batch_id, stage, taken_at, path)`, stage `plan` or `resolve`; `latest(batch_id, stage) -> Snapshot | None`; `other_days_moved(snapshot)`, `schema_moved(snapshot) -> bool`; `restore(snapshot)`, `RestoreFailed` when the base stays busy 10 s; `drop_all() -> int`. `take`, `restore`, `drop_all` raise `SandboxOnly` outside the sandbox. `taken_at` is naive UTC.

### C-02 — the worker held still, `day_runner.no_day_running()`
Produced by: A   Consumed by: E
Context manager; `DayRunning` (French message) when a day is running.

### C-03 — the versions, `writes/journal.py`
Produced by: B   Consumed by: C, D, E
`current_generation(jdb, batch_ref) -> int`, 1 without a run; `write_run(jdb, *, world_ref, batch_ref, mode, directives, narrative) -> DeskRun`, which closes the replaced version with `narrative`; `write_removal(...)`, `forget_removal(jdb, row)`; `write_proposal(..., replay_of=None)`. Comments, proposals and removals take the current generation themselves. `desk_reads.thread(jdb, batch_ref, generation=None)`. Commit-free.

### C-04 — what a replay obeys, `day_directives.py`
Produced by: C   Consumed by: E
`DayDirectives(dice, blocked)`; `kept_from(fact_sheet, blocked)`; `as_json`, `from_json` (None when nothing constrains). `blocked` is `(position, reason)`, position 0 first. `resolve_day(batch_id, db, directives=None)`.

### C-05 — the worker's reads, `cockpit/day_replay.py`
Produced by: C   Consumed by: E
`directives_of(batch_id) -> DayDirectives | None`; `withdraw_effects(db, pass_play_id, batch_id) -> int`; `WITHDRAWN_NOTE`; `effect_key(mutation_type, payload) -> str`. Sandbox only.

### C-06 — the ninth kind, `action_impossible`
Produced by: D   Consumed by: E, F
Payload `{position, reason}`; `before_text` the step's objective; accepting it returns None and changes nothing. A comment read so also writes one `regle_manquante` card. `comment_dict` gains `card_nature`.

### C-07 — the replay, `cockpit/desk_replay.py`
Produced by: E   Consumed by: E, 0135
`replay(db, jdb, pass_play, mode) -> int` (the version opened), `ReplayRefused` leaving both files as they were; `refusal(batch_id, mode) -> str | None`; `accepted_corrections(jdb, batch_id)`; `removals(jdb, batch_id)`.

### C-08 — the replay's routes
Produced by: E   Consumed by: F
`GET /api/desk/jour/{batch_id}/rejouer` -> `{generation, editable, waiting, carried, refusals: {garder, refaire}, kept: {corrections, removals}, lost: {passages, undecided}, withdrawn: [{mutation_id, label, detail, carried}], versions: [{generation, passages, comments}]}`; `POST` the same path `{mode}` -> `{ok, generation}`; `POST .../effets/{mutation_id}/retirer|remettre`. 403 outside the sandbox, 409 with its reason.

## Context

The heart of the ticket, and its one destructive step: the sandbox's database is put back as it was. It never runs without her click.

## Scope IN

1. Apply the patch, from the repository root, on a clean tree:
   `git apply --index --3way tooling/briefs/BRIEF-0134-E-replay-engine.patch`.
   It holds:
   - `.claude/rules/day-chain.md`, `.claude/rules/desk.md` (edited)
   - `src/world_engine/cockpit/desk_replay.py`, `src/world_engine/cockpit/routes/desk_replay.py` (new)
   - `src/world_engine/atelier_reads.py`, `desk_reads.py`, `cockpit/app.py`, `cockpit/routes/desk.py` (edited)
   - `tooling/verify/checks/desk_replay.py` (new); `desk_apply.py` (DP1)
2. Regenerate what the patch leaves out: `python tooling/glue/gen_file_map.py`.
3. Read the staged diff against this list; it must do this and no more:
   - `desk_replay.py`: C-07. Order: the reasons to refuse, the new version flushed, the restore, the journal committed, the corrections put back through `accept`, the dropped people dropped again, the day handed to the worker whatever happened after the restore.
   - A correction accepted before the snapshot is in it: written as accepted, not run again.
   - `routes/desk_replay.py`: C-08. A replaced version's comments and proposals answer 409.
   - INV-75 in `.claude/rules/day-chain.md`; INV-74 names the replay.
   - Check `desk_replay.py`.
4. Prove the checks by the mutations of « Done means », each reverted.

## Scope OUT

- Replaying a published day (D2, rejected).
- Editing the declaration before « Repartir ».
- Prod: no route answers there.
- Improving the patch: a defect is reported, not rewritten.

## Invariants to defend

- INV-75: `restore` has this one caller, under `no_day_running()`.
- INV-73: the journal's file is never restored.
- INV-74: every write in the world still goes through `accept`.
- History: what is undone is a sandbox's; the journal keeps every version.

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

- [ ] PASS, under `tooling/verify/checks/`: `desk_replay.py`, `day_snapshot.py`, `desk_apply.py`, `desk_journal.py`, `atelier.py`, `day_chain_world.py`, `claude_md_contract.py`, `single_canon_write.py`, `proposal_producers.py`, `file_map.py`.
- [ ] Named mutations, each then reverted:
      - `desk_replay.py`: `payload=old.payload` -> RP2 red.
      - `desk_replay.py`: `if False:` for the snapshot's time -> RP4 red.
      - `desk_replay.py`: `refusal` without `other_days_moved` -> RP6 red.
      - `desk_replay.py`: drop `no_day_running()` -> RP1 red.
      - `desk_replay.py`: drop `_drop_again` -> RP2 red.
      - `routes/desk.py`: drop `_current` from `_proposal` -> RP3 red.
- [ ] `WORLD_ENGINE_ENV=test python tooling/verify/checks/corpus_gate.py` is
      red only on the ticket's checks a later brief creates, if at all.
- [ ] Live: None: the page comes with F.
- [ ] `/review-step` then `/close-step`.

## Docs to update

`.claude/rules/*` (in the patch); `FILE_MAP.md` regenerated.

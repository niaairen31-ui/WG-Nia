<!-- slug: replayed-day -->
# BRIEF 0134-C — "A replayed day keeps its dice, blocks a step, rejects withdrawn effects"

Lot: LOT-0134-replay-day.md (authoritative on conflict)
Depends on: BRIEF-0134-B (C-03)
Patch: tooling/briefs/BRIEF-0134-C-replayed-day.patch

## Anchors to confirm (Mini-RECON)

Halt if any has moved.

- `src/world_engine/resolution.py` -> `def resolve_physical(domain: str, player_tier: int, npc_tier: int = 0) -> Verdict:`.
- `src/world_engine/day_resolve.py` -> `resolve_steps(agenda, character, db, *, veto_retained=None)`; `_append_blocked_step`; `BLOCKED_BAND`.
- `src/world_engine/cockpit/routes/day.py` -> `def resolve_day(batch_id: str, db: Session) -> dict:`.
- `src/world_engine/cockpit/day_runner.py` -> `_auto_apply(db, pass_play_id)`.

## Facts carried

### R-03 — the dice
Opened: `src/world_engine/resolution.py`; `day_resolve.py` `_roll_included_steps`, `fact_sheet_dict`; `checks/day_narration.py` R1.
Finding: `resolve_physical` holds the only `randint`; the day chain calls it at one site. Each step's `dice` is stored in the fact sheet of `pass_play.history`, read through `read_latest_resolution`.
Consequence: Kept dice are read before the way back and lent through a `dice` parameter; no day module names `randint`.

### R-04 — the blocked band
Opened: `day_resolve.py` `BLOCKED_BAND`, `_append_blocked_step`, `freeze_facts`; `day_narration.py` `_render_fact_sheet`; `day_mutations.py` `_step_action`, `_emit_new_knowledge`.
Finding: A blocked step is an outcome without a roll; the narrator reads `blocked_detail` after « Le personnage n'a pas pu l'entreprendre : »; `_step_action` gives None, and `_emit_new_knowledge` reads `requirement_verdicts` only.
Consequence: A forced block needs a note and empty verdicts: it is narrated and proposes nothing.

### R-09 — a day's effects
Opened: `day_mutations.py` `_EMITTERS`; `day_events.py`; `cockpit/mutations.py:713`; `cockpit/routes/mutations.py` `reject_mutation`.
Finding: A resolved day proposes `agenda_step_change` (its `effects` always `[]`), `knowledge_change`, `new_knowledge`, `event_creation`; `_emit_relation_change` returns `[]`. No emitter calls a model. An applied event's payload may gain `applied_changes`. `reject_mutation` takes a `proposed` row and records a review.
Consequence: No day changes money or a relation today: F1 covers what exists. The same plan and dice give the same payload, `applied_changes` left out.

### R-10 — `sandbox_apply.py` SA3, SA4 and `day_runs.py` DR2
Opened: their implementations.
Finding: SA4: one `auto_apply_day(` in `_auto_apply`, after `resolve_day(`, inside an `if` naming `IS_SANDBOX`; `day_sandbox.py` calls no `.add(` and names no `ReviewCall`. The stubs of SA3 and DR2 take `(batch_id, db)`.
Consequence: The withdrawal sits in its own module, called by `_auto_apply`; `directives` is passed only when there is one.

### R-14 — module size
Opened: `wc -l`; `checks/function_length.py`; `checks/module_budget.py`.
Finding: `routes/day.py` `resolve_day` is under its 80 lines by three; `routes/desk.py` 270 lines.
Consequence: Its two lines are edited in place; the replay has its own route file.

## Contracts

### C-03 — the versions, `writes/journal.py`
Produced by: B   Consumed by: C, D, E
`current_generation(jdb, batch_ref) -> int`, 1 without a run; `write_run(jdb, *, world_ref, batch_ref, mode, directives, narrative) -> DeskRun`, which closes the replaced version with `narrative`; `write_removal(...)`, `forget_removal(jdb, row)`; `write_proposal(..., replay_of=None)`. Comments, proposals and removals take the current generation themselves. `desk_reads.thread(jdb, batch_ref, generation=None)`. Commit-free.

### C-04 — what a replay obeys, `day_directives.py`
Produced by: C   Consumed by: E
`DayDirectives(dice, blocked)`; `kept_from(fact_sheet, blocked)`; `as_json`, `from_json` (None when nothing constrains). `blocked` is `(position, reason)`, position 0 first. `resolve_day(batch_id, db, directives=None)`.

### C-05 — the worker's reads, `cockpit/day_replay.py`
Produced by: C   Consumed by: E
`directives_of(batch_id) -> DayDirectives | None`; `withdraw_effects(db, pass_play_id, batch_id) -> int`; `WITHDRAWN_NOTE`; `effect_key(mutation_type, payload) -> str`. Sandbox only.

## Context

The chain learns to obey a replay. Nothing opens one yet: every day still runs as before.

## Scope IN

1. Apply the patch, from the repository root, on a clean tree:
   `git apply --index --3way tooling/briefs/BRIEF-0134-C-replayed-day.patch`.
   It holds:
   - `src/world_engine/cockpit/day_replay.py`, `src/world_engine/day_directives.py` (new)
   - `src/world_engine/cockpit/day_runner.py`, `cockpit/routes/day.py`, `day_resolve.py`, `resolution.py` (edited)
   - `tooling/verify/checks/day_directives.py` (new); `day_snapshot.py` (one line)
2. Regenerate what the patch leaves out: `python tooling/glue/gen_file_map.py`.
3. Read the staged diff against this list; it must do this and no more:
   - `resolve_physical` takes a kept roll; `StepOutcome` gains `blocked_note`; `resolve_steps` rolls nothing from the blocked step on and appends it blocked, unless an earlier step failed.
   - `day_replay.py`: C-05. The worker passes `directives` only when the day's version has some, and withdraws effects before the auto-apply.
   - Check `day_directives.py`: real days, a scripted narrator, loaded dice.
4. Prove the checks by the mutations of « Done means », each reverted.

## Scope OUT

- Prod days: no directive ever reaches them.
- Undoing an effect without replaying.
- Improving the patch: a defect is reported, not rewritten.

## Invariants to defend

- INV-72: the withdrawal runs in `_auto_apply`, before `auto_apply_day`, only in the sandbox.
- INV-14, INV-15: a rejection goes through `reject_mutation`, her own route.
- INV-71: no active world is read.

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

- [ ] PASS, under `tooling/verify/checks/`: `day_directives.py`, `day_narration.py`, `day_mutations.py`, `day_runs.py`, `sandbox_apply.py`, `day_chain_world.py`, `journee_inquiry.py`, `day_appearance.py`, `function_length.py`, `file_map.py`.
- [ ] Named mutations, each then reverted:
      - `day_resolve.py`: drop `dice=kept` -> DV2 red.
      - `day_directives.py`: drop the objective test of `dice_for` -> DV1 red.
      - `day_resolve.py`: drop `o.blocked_note or` -> DV3 red.
      - `day_replay.py`: drop `wanted.remove(key)` -> DV4 red.
      - `day_runner.py`: drop `withdraw_effects(...)` -> DV4 red.
      - `day_replay.py`: keep `applied_changes` in the key -> DV1 red.
- [ ] `WORLD_ENGINE_ENV=test python tooling/verify/checks/corpus_gate.py` is
      red only on the ticket's checks a later brief creates, if at all.
- [ ] Live: None: nothing opens a replay yet.
- [ ] `/review-step` then `/close-step`.

## Docs to update

`FILE_MAP.md` regenerated.

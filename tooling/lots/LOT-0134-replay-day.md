# LOT — TICKET-0134 "Replay a day"

Lot RECON run in the chat session on `main` at `98537d4` (TICKET-0133 merged;
schema v2.34) with TICKET-0136 applied. Briefs are executed one per session;
this header is authoritative on any conflict with a brief's embedded copy.

## Objective and cut

Under a day not yet « Satisfaite », Nia replays it: the sandbox goes back to
before the day, her accepted corrections are put back, and the worker runs it
again, on the same plan and dice or from the declaration. She can first
declare one of its actions impossible, or withdraw one of its effects. The
replaced version stays readable.

The lot stops there. Not in it: a published day (D2), an edited declaration,
enforcing a missing rule, prod (0135).

## How this lot is built

The six steps were written, run and proven in the chat session on a clone of
`main` at `98537d4` plus TICKET-0136, which must be merged first. Each brief
comes with a patch of the same name, less what is generated (`FILE_MAP.md`,
`DECISIONS_INDEX.md`, the frontend build). The patches were applied in order
on a clean clone; after each, the checks named in its brief were green and
its named mutations red; after the last, the tree was the one built, and the
whole corpus green (221 of 221, the three new ones included). The page was
driven in Chrome on a running sandbox cockpit, with a scripted model: a day
declared, an action declared impossible, an effect withdrawn, the day
replayed, then published. What no session without Ollama can prove is the
quality of a model's words: that is the live gate.

## Briefs in this lot

- A -- `day-snapshots`: the copies before each stage, the worker held still.
- B -- `journal-versions`: the journal at j2, its migration.
- C -- `replayed-day`: kept dice, a forced block, withdrawn effects.
- D -- `impossible-action`: the ninth kind, the missing rule's card.
- E -- `replay-engine`: the way back, the corrections, the routes; INV-75.
- F -- `replay-page`: the page, the decision record.

## Dependency graph

A and B are independent; C and D need B; E needs A, C and D; F needs E. The
patches are cut in the order A to F: keep it.

## RECON

### R-01 — the day worker
Opened: `src/world_engine/cockpit/day_runner.py` (whole); `cockpit/day_declare.py`.
Finding: `declare` commits the batch and the `pass_play`, then `enqueue_day`. `run_day` runs `plan_day` (status `submitted`) then `resolve_day` (`resolving`), each committing itself; one worker thread, started by `start_day_runner`, runs days through `_loop`.
Consequence: The day's row and its `batch_id` exist before either stage: a copy taken before a stage keeps them, and the journal's `batch_ref` stays true after the way back. Holding `_loop`'s lock holds every day.

### R-02 — what the plan commits
Opened: `cockpit/routes/day.py` `_extract_and_concord`, `plan_day`; `day_mutations.py` `_emit_entity_creation`.
Finding: The day's `entity_creation` rows, its plan, its `day_rewrite` trace and the feasibility verdict are committed at plan time; `_emit_entity_creation` always returns `[]` at resolution.
Consequence: The snapshot before the resolution holds the plan and the unnamed people with their ids: « créer » and « rattacher » replay as they are.

### R-03 — the dice
Opened: `src/world_engine/resolution.py`; `day_resolve.py` `_roll_included_steps`, `fact_sheet_dict`; `checks/day_narration.py` R1.
Finding: `resolve_physical` holds the only `randint`; the day chain calls it at one site. Each step's `dice` is stored in the fact sheet of `pass_play.history`, read through `read_latest_resolution`.
Consequence: Kept dice are read before the way back and lent through a `dice` parameter; no day module names `randint`.

### R-04 — the blocked band
Opened: `day_resolve.py` `BLOCKED_BAND`, `_append_blocked_step`, `freeze_facts`; `day_narration.py` `_render_fact_sheet`; `day_mutations.py` `_step_action`, `_emit_new_knowledge`.
Finding: A blocked step is an outcome without a roll; the narrator reads `blocked_detail` after « Le personnage n'a pas pu l'entreprendre : »; `_step_action` gives None, and `_emit_new_knowledge` reads `requirement_verdicts` only.
Consequence: A forced block needs a note and empty verdicts: it is narrated and proposes nothing.

### R-05 — passages and steps
Opened: `day_narration.py` `assemble_beats`, `BAND_MARKERS`; `atelier_reads.py` `passages`.
Finding: One text per step, each opened by its band marker; a passage is a blank-line block, so a step may run over several.
Consequence: The step of a passage is the count of markers up to it, less one. A narrative without a marker (veto at zero) has no step.

### R-06 — SQLite's backup, both ways
Opened: `src/world_engine/db.py:103-160`; `sandbox.py` `copy_prod_into_sandbox`; measured in the chat on a 39 MB file with the engine open.
Finding: About 0.04 s to copy, 0.05 s to put back; a table born after the copy is gone, WAL kept, `integrity_check` ok; an open reader is not disturbed; with an open write transaction `Connection.backup` retries forever, its `progress` callback being called with status 5 or 6.
Consequence: The restore passes a `progress` that raises past a deadline. The live file is never renamed over.

### R-07 — the journal's schema
Opened: `models/journal.py`; `journal_db.py`; `writes/journal.py`; `desk_reads.py`.
Finding: `ck_desk_proposal_kind` lists the eight kinds; `ensure_journal` makes the missing tables before it reads the version; `corrected_passages` takes the last accepted rewrite of each passage number of a `batch_ref`.
Consequence: The ninth kind needs a table rebuild: journal j2. Without a version number, an old rewrite would replace a new passage. The version is read before any table is made.

### R-08 — the desk's one door
Opened: `cockpit/desk_apply.py` `accept`, `_same_fact`, `_approved_germ`; `checks/desk_apply.py` DP1.
Finding: `accept` commits the journal first and last, catches every failure and leaves the proposal `proposed` with its reason; `_same_fact` compares the fact's text; DP1 names the importers of `desk_apply`.
Consequence: A replay calls `accept` again on new rows and reads their status. DP1 names one importer more.

### R-09 — a day's effects
Opened: `day_mutations.py` `_EMITTERS`; `day_events.py`; `cockpit/mutations.py:713`; `cockpit/routes/mutations.py` `reject_mutation`.
Finding: A resolved day proposes `agenda_step_change` (its `effects` always `[]`), `knowledge_change`, `new_knowledge`, `event_creation`; `_emit_relation_change` returns `[]`. No emitter calls a model. An applied event's payload may gain `applied_changes`. `reject_mutation` takes a `proposed` row and records a review.
Consequence: No day changes money or a relation today: F1 covers what exists. The same plan and dice give the same payload, `applied_changes` left out.

### R-10 — `sandbox_apply.py` SA3, SA4 and `day_runs.py` DR2
Opened: their implementations.
Finding: SA4: one `auto_apply_day(` in `_auto_apply`, after `resolve_day(`, inside an `if` naming `IS_SANDBOX`; `day_sandbox.py` calls no `.add(` and names no `ReviewCall`. The stubs of SA3 and DR2 take `(batch_id, db)`.
Consequence: The withdrawal sits in its own module, called by `_auto_apply`; `directives` is passed only when there is one.

### R-11 — prompts
Opened: `prompt_registry.py`; `scripts/seed_pilot.py` `DESK_PROMPT_HEADS`; `checks/world_premise.py` WP1.
Finding: One `PromptSpec` per seeded usage; every usage is in one of three literal tuples.
Consequence: `desk_rule` joins the `player` tuple (its reason reaches the narrative, so no creator premise): 19.

### R-12 — `atelier_reads.day_detail`
Opened: `atelier_reads.py`; `checks/atelier.py` AT2.
Finding: The outer keys are an exact set; an effect's keys are not.
Consequence: Each effect gains `id` and `removable`.

### R-13 — the pages
Opened: `frontend/src/atelier/*`; `checks/desk_ui.py`; `checks/atelier.py` AT4.
Finding: `desk.svelte.js` is the one store that calls `/api/desk/`; no `fetch(`, no `$effect` there.
Consequence: The replay's state and calls join it.

### R-14 — module size
Opened: `wc -l`; `checks/function_length.py`; `checks/module_budget.py`.
Finding: `routes/day.py` `resolve_day` is under its 80 lines by three; `routes/desk.py` 270 lines.
Consequence: Its two lines are edited in place; the replay has its own route file.

## Contract sheet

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

## Gate output

(a) Property trace -- by finding: when a day is committed R-01
`day_declare.py`, `day_runner.py`; what the plan commits R-02
`routes/day.py`; the one die R-03 `resolution.py`; the blocked band R-04
`day_resolve.py`; markers R-05 `day_narration.py`; the backup's behaviour
R-06, measured; the journal's CHECK and reads R-07 `models/journal.py`,
`desk_reads.py`; the door R-08 `desk_apply.py`; the effects R-09
`day_mutations.py`, `day_events.py`, `cockpit/mutations.py`; the checks on
the worker R-10, on prompts R-11, on the Atelier R-12 and R-13, each in its
implementation.

(b) Case tables.

| Accepted correction | « mêmes dés » | « Repartir de la déclaration » |
|---|---|---|
| a fact, a name, a relation | put back | put back |
| a new character | put back, a new id followed into the next ones | put back, without the day's person when the plan is new |
| a person tied to a fiche | put back | stays proposed, with its reason |
| an impossible action | the step is blocked | refused, « Le plan de la journée a été refait » |
| a rewritten passage | not carried | not carried |
| accepted before the snapshot was taken | in it already, not run again | the same |
| its fact moved or is gone | stays proposed, with its reason | the same |

| The day's state | « Rejouer » |
|---|---|
| to read, its copy there, nothing else moved | runs |
| to read, no copy (computed before this ticket, or the copy failed) | refused |
| to read, another day declared, computed, published or abandoned since | refused |
| to read, the schema moved | refused |
| to read, a day being computed | refused |
| to read, the database busy past 10 s | refused, nothing restored |
| published, failed, abandoned, being computed | 409 |

| The blocked step | The day |
|---|---|
| reached | every earlier step as it was, then the block, then nothing |
| after a step that failed or turned into a search | unchanged |
| beyond what the day walks | unchanged |

(c) Enumerations. Every import or call of `randint` under
`src/world_engine` (AST, after the lot): `resolution.py` alone. `_EMITTERS`, the whole
dict: `agenda_step_change`, `knowledge_change`, `relation_change` (always
`[]`), `entity_creation` (always `[]`), `new_knowledge`, `event_creation`.
Writes to a mutation's payload after its proposal: `cockpit/mutations.py:713`
and the creator's edit, `routes/mutations.py:550`. After the lot: « PASS:
corpus_gate — 221 check(s) discovered, 221 executed, 221 passed ».

(d) Done: C-03's writers and C-08's routes re-read after the last member.

(e) Gates satisfied, by running them: each brief's « Done means » names the
checks run on its commit. No file moves.

## Amendments

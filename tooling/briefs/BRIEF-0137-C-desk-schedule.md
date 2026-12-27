<!-- slug: desk-schedule -->
# BRIEF 0137-C — "The desk changes a schedule"

Lot: LOT-0137-npc-schedule.md (authoritative on conflict)
Depends on: A, B
Patch: tooling/briefs/BRIEF-0137-C-desk-schedule.patch

## Anchors to confirm (Mini-RECON)

Halt if any has moved.

- `models/journal.py` -> `JOURNAL_SCHEMA_VERSION = "j2"`, nine `PROPOSAL_KINDS`.
- `desk_kinds.py` -> nine `DESK_KINDS`; `fait_modifier` names « une habitude ».
- `cockpit/routes/desk.py` -> `AnswerBody` has `option_id` alone.
- `scripts/seed_pilot.py` -> `DESK_PROMPT_HEADS` holds six heads.

## Facts carried

### R-06 — goals and prompts
Opened: `checks/npc_goal_read.py` `ALLOWED_MODULES`; `writes/goals_agendas.py` `write_npc_goal`; `context.py` `_npc_context_standing`.
Finding: An occupation is an `npc_goal` of `kind='standing'`, `horizon='long'`, whose text never changes. A module naming `NpcGoal` must be listed. In Play the NPC is told his most recent standing goal, whatever the phase.
Consequence: One read module, `schedule_text.py`, turns the goal into words. With one occupation per moment, Play must take the phase's.

### R-07 — the desk's chain
Opened: `desk_kinds.py`, `desk_questions.py`, `desk_agent.py`, `desk_day.py`, `desk_writer.py` (whole); `checks/desk_agent.py`.
Finding: Nine kinds. Her answer is kept as a `desk_decision` and the run starts again from the first step; a proposal made before a question would be made twice. `passage` stops the chain after the rewrite. `renommer` excludes the fiche itself from `name_taken`, so a rename to the same name passes. `fait_modifier` describes « une habitude ».
Consequence: Every question of a kind comes before its proposal. A second correction beside a rewrite is worked out before the rewrite is proposed.

### R-08 — the desk's journal
Opened: `models/journal.py`, `writes/journal.py`, `journal_db.py`, `scripts/migrate_journal_j2.py`; `checks/desk_journal.py` DJ5, DJ8.
Finding: `PROPOSAL_KINDS` equals `DESK_KINDS`' keys, in order, and a CHECK holds them. A decision takes one option. The refusal of an old journal names one script. No foreign key points at `desk_proposal` but its own `replay_of`.
Consequence: j3: the kind, and `desk_option.chosen` for several ticked options. The refusal names the scripts from the version found.

### R-09 — « Accepter » and the replay
Opened: `cockpit/desk_apply.py`, `cockpit/desk_replay.py`, `cockpit/routes/desk.py`.
Finding: `APPLIERS`' keys are the closed list. The replay puts every accepted kind but `passage` back through `accept`, following ids in the payload. `resolve_day` freezes the facts again on a replay.
Consequence: An applier is enough for a schedule to survive a replay, and the replayed day already reads it.

### R-10 — desk prompts
Opened: `scripts/desk_prompts.py`, `scripts/seed_pilot.py` `DESK_PROMPT_HEADS`, `prompt_registry.py`, `checks/world_premise.py`; `scripts/apply_ticket_0121_select_prompt.py`.
Finding: A head's text is written once by the seed; a change goes through `write_prompt_version`, fragment by fragment. Every usage is in the registry and in the regime list of `world_premise.py`. `desk_passage` says « Garde tout le reste ».
Consequence: One new head, `desk_occupation`; one fragment of `desk_passage`; one script for both.

### R-12 — the sheet and the page
Opened: `frontend/src/creation/ScheduleEditor.svelte`, `schedulePanel.svelte.js`, `SchedulePanel.svelte`; `frontend/src/atelier/*`; `checks/desk_ui.py`.
Finding: The sheet loads one place per phase and saves the whole schedule: with several it would drop the others. The page shows three options, then all.
Consequence: The sheet loads and saves every place. « Sans lieu fixe » is among the first three options.

## Contracts

### C-01 — one moment, one or several places
Produced by: A   Consumed by: A, B, C
`write_npc_schedule(db, *, world_id, npc_id, rows, changed_by)`: several rows may share a phase, one per place. `ValueError` on the same place twice for a phase, on two occupations for one phase, on a zone.
`schedule_rows(db, npc_id, phase) -> list[NpcSchedule]`, by place id.
`Resolution.places: tuple[str, ...]`, empty only when unknown; `location_id` is None when there are several.
`GET /api/entities/{id}/schedule` -> four rows `{phase, places: [{location_id, location_name}], standing_goal_id, standing_goal_description}`.

### C-02 — a schedule in words, `schedule_text.py`
Produced by: B   Consumed by: B, C
`when_fr(phases) -> str`; `occupation_text(db, goal_id) -> str | None`, None once closed; `occupation_id(db, npc_id, words) -> str | None`; `slot_words(place_names, occupation) -> str`; `slots_text(db, npc_id, phases) -> str`, one line per moment.

### C-04 — several answers
Produced by: C   Consumed by: C
`desk_questions.MANY_STEPS`; `writes.journal.answer_many(jdb, decision, options)`; `desk_option.chosen`.
`POST /api/desk/commentaires/{id}/repondre` takes `{option_id}` or `{option_ids: [...]}`; 422 on none, on an option of another question, on several for a step that takes one.
A question reads `{id, text, multiple, options}`.

### C-05 — the payload of `horaire`
Produced by: C   Consumed by: C
`{entity_id, phases: [...], location_ids: [...], occupation: str | null}`; null keeps each moment's own. `before_text` is `slots_text` when proposed: another text on « Accepter » is a refusal.

## Context

Nia asked that the Chapin feed the pets in the morning and was offered a rename, then a fact. The closed list has no schedule.

## Scope IN

1. Apply the patch, from the repository root, on a clean tree:
   `git apply --index --3way tooling/briefs/BRIEF-0137-C-desk-schedule.patch`.
   It holds:
   - `desk_schedule.py`, `scripts/migrate_journal_j3.py`, `scripts/apply_ticket_0137_desk_prompts.py`, `frontend/src/atelier/DeskMany.svelte` (new)
   - `desk_kinds.py`, `desk_questions.py`, `desk_agent.py`, `desk_writer.py`, `desk_reads.py`, `journal_db.py`, `models/journal.py`, `writes/journal.py`, `prompt_registry.py`, `cockpit/desk_apply.py`, `cockpit/routes/desk.py`, `DeskComment.svelte`, `desk.svelte.js` (edited)
   - `scripts/desk_prompts.py`, `scripts/seed_pilot.py` (one head)
   - `desk-journal-schema.md`, `tooling/bench/desk_comments_fr.json` (four comments)
   - `checks/desk_agent.py` (DA7), `desk_apply.py` (DP6), `desk_journal.py` (DJ10), `desk_ui.py` (DU7), `desk_replay.py` (RP8), `desk_decisions.py`, `npc_goal_read.py`, `world_premise.py`
2. Regenerate what the patch leaves out: `python tooling/glue/gen_file_map.py`, then in `frontend/`: `npm ci`, `npm run build`.
3. Read the staged diff against this list; it must do this and no more:
   - A tenth kind, « Changer l'horaire »: whose, which moment, where, doing what.
   - A moment or a place the comment does not say is asked, whatever the model's confidence. The model may only take a place the comment names.
   - « Sans lieu fixe, ou un autre lieu » opens a list of the world's places to tick.
   - Accepted, the moments named are replaced and the others stay; the occupation is opened once; one commit.
   - A schedule changed since the proposal is refused.
4. Prove the checks by the mutations of « Done means », each reverted.

## Scope OUT

- A lasting correction beside a rewrite (brief D).
- Two moments in one comment.
- Creating a place from the desk.
- Improving the patch: a defect is reported, not rewritten.

## Invariants to defend

- INV-73: the journal's rows are written by `writes/journal.py` alone.
- INV-74: the world changes on her click only; reading a comment writes the journal alone.
- INV-20: no payload reaches the page.
- INV-19: the new usage is in the registry.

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

Never run a migration, `apply_ticket_0137_desk_prompts.py` or
`sandbox_copy.py` on Nia's files: the checks have their own.

## Done means

- [ ] PASS, under `tooling/verify/checks/`: `desk_agent.py`, `desk_apply.py`, `desk_journal.py`, `desk_ui.py`, `desk_decisions.py`, `desk_replay.py`, `desk_cards.py`, `prompt_registry.py`, `prompt_version.py`, `world_premise.py`, `npc_goal_read.py`, `single_canon_write.py`, `json_ui_boundary.py`, `frontend_build_fresh.py`, `function_length.py`, `file_map.py`.
- [ ] Named mutations, each then reverted:
      - `desk_agent.py`: drop `or got.choice == dq.UNSAID` -> DA7 red.
      - `desk_schedule.py`: `if entity.id not in zones` becomes `if True` -> DA7 red.
      - `desk_apply.py`: `if slots_text(...) != proposal.before_text` becomes `if False` -> DP6 red.
      - `desk_apply.py`: `goal_id = occupation_id(...)` becomes `goal_id = None` -> DP6 red.
      - `routes/desk.py`: drop the `len(options) > 1` clause -> DP6 red.
      - `migrate_journal_j3.py`: another column name than `chosen` -> `desk_journal.py` red.
      - `day_habits.py`: `if not said` becomes `if True` -> RP8 red.
- [ ] `WORLD_ENGINE_ENV=test python tooling/verify/checks/corpus_gate.py` is
      red only on `pipeline_state.py`, for the ticket's checks a later brief creates, if at all.
- [ ] Live: from this brief on, a cockpit refuses the old journal: Nia runs its migration (ticket, Live).
- [ ] `/review-step` then `/close-step`.

## Docs to update

`desk-journal-schema.md` (in the patch); `FILE_MAP.md` regenerated.

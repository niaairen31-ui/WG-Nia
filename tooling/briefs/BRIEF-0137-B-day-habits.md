<!-- slug: day-habits -->
# BRIEF 0137-B — "The day reads the schedules"

Lot: LOT-0137-npc-schedule.md (authoritative on conflict)
Depends on: A
Patch: tooling/briefs/BRIEF-0137-B-day-habits.patch

## Anchors to confirm (Mini-RECON)

Halt if any has moved.

- `day_concordance.py` -> two calls `who_is_at(..., is_present=True, world_id=ctx.world_id)`.
- `cockpit/routes/day.py` `resolve_day` -> one call `with_appearances(db, freeze_facts(...), character.id)`.
- `context.py` `_npc_context_standing` -> the most recent active standing goal.
- `.claude/rules/*.md` -> the highest invariant is INV-76.

## Facts carried

### R-03 — `where_is`
Opened: `src/world_engine/schedule_reads.py` (whole); `checks/npc_schedule.py` R3, R4, R7, R12.
Finding: `PRESENT_PRECEDENCE` is gathering, current_location, schedule, unknown; `FUTURE_PRECEDENCE` is schedule, last_known, unknown. `Resolution` carries one `location_id`. R7 requires five of its fields and forbids no other.
Consequence: `Resolution` gains `places`; its `location_id` is None when there are several.

### R-04 — the day and the schedule
Opened: `day_concordance.py` `_rung_presence`, `_cast_presence`; `cockpit/npc_group_commit.py`.
Finding: Both call `who_is_at(..., is_present=True)` over the four phases: any NPC with a stored place is found there at every moment, and his schedule is never read. A character created at the desk always gets a stored place when one is known.
Consequence: The day reads its moments as still to come.

### R-05 — what the narrator knows
Opened: `day_resolve.py` `FactSheet`, `freeze_facts`, `_named_refs`, `fact_sheet_dict`; `day_narration.py` `_render_fact_sheet`; `day_appearance.py`; `cockpit/routes/day.py` `resolve_day`.
Finding: The people named are those the declaration mentions, matched or cast. No schedule, no occupation. `appearances` is added after `freeze_facts` by `dataclasses.replace`, with the names it brings into `authorised_names`; `day_appearance.py` AP4 wants `freeze_facts(` inside the one `with_appearances(` call.
Consequence: Usual people are added the same way, between the two.

### R-06 — goals and prompts
Opened: `checks/npc_goal_read.py` `ALLOWED_MODULES`; `writes/goals_agendas.py` `write_npc_goal`; `context.py` `_npc_context_standing`.
Finding: An occupation is an `npc_goal` of `kind='standing'`, `horizon='long'`, whose text never changes. A module naming `NpcGoal` must be listed. In Play the NPC is told his most recent standing goal, whatever the phase.
Consequence: One read module, `schedule_text.py`, turns the goal into words. With one occupation per moment, Play must take the phase's.

### R-11 — the name detector
Opened: `day_narration_guard.py` `extract_names`, `_strip_stopword_edges`; `checks/day_name_extraction.py`.
Finding: The tokenizer keeps the hyphen, so « Celle-ci » is one word, absent from `_FUNCTION_WORD_STOPWORDS`. The day's judge uses the same function.
Consequence: The suffixes « -ci » and « -là » are dropped before the lookup. The judge gains too.

### R-13 — the documents under contract
Opened: `checks/claude_md_contract.py`, `checks/decisions_index.py`; `.claude/rules/*.md`.
Finding: The highest invariant is INV-76. A decision header names its briefs with a lowercase letter.
Consequence: INV-77, in `day-chain.md`.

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

### C-03 — who is usually there
Produced by: B   Consumed by: B, C
`with_habits(db, fact_sheet, character) -> FactSheet`; `FactSheet.habits: tuple[tuple[NamedRef, str], ...]`; in `fact_sheet_dict`, `habits: [{id, name, text}]`. The same object when nobody is.

## Context

A right schedule changes nothing in a story today: the narrator never reads one, and an NPC is looked for where he was last seen.

## Scope IN

1. Apply the patch, from the repository root, on a clean tree:
   `git apply --index --3way tooling/briefs/BRIEF-0137-B-day-habits.patch`.
   It holds:
   - `day_habits.py`, `schedule_text.py`, `tooling/verify/checks/day_habits.py` (new, DH1-DH7)
   - `schedule_reads.py` (`schedules_at`), `day_resolve.py`, `day_narration.py`, `day_appearance.py`, `day_concordance.py`, `day_narration_guard.py`, `desk_day.py`, `context.py`, `cockpit/routes/day.py` (edited)
   - `checks/npc_goal_read.py` (one read module, one fixture)
   - `.claude/rules/day-chain.md` (INV-77)
2. Regenerate what the patch leaves out: `python tooling/glue/gen_file_map.py`.
3. Read the staged diff against this list; it must do this and no more:
   - The narrator is told who is usually at the character's place and at the day's named places, when, and doing what; at most eight people.
   - Only public, living NPCs, and only a standing occupation.
   - In a day, the schedule comes before the last known place.
   - In Play, an NPC is told the occupation of the current phase.
   - « Celle-ci » and « Ceux-là » are no longer read as names.
4. Prove the checks by the mutations of « Done means », each reverted.

## Scope OUT

- The desk's correction (brief C).
- Any effect of the day drawn from a usual person: no encounter, no knowledge.
- The prompt text of `day_narration`: the new lines are in the fact sheet.
- Improving the patch: a defect is reported, not rewritten.

## Invariants to defend

- INV-77, new.
- INV-01, INV-02: no volition, no non-public entity reaches the player's narrative.
- INV-71: the day's own world, never the active one.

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

- [ ] PASS, under `tooling/verify/checks/`: `day_habits.py`, `day_appearance.py`, `day_concordance.py`, `day_concordance_golden.py`, `day_chain_world.py`, `day_narration.py`, `day_name_extraction.py`, `npc_goal_read.py`, `npc_schedule.py`, `desk_agent.py`, `desk_replay.py`, `claude_md_contract.py`, `undefined_names.py`, `function_length.py`, `file_map.py`.
- [ ] Named mutations, each then reverted:
      - `schedule_reads.py` `schedules_at`: drop `Entity.is_public == True` -> DH1 red.
      - `day_concordance.py` `_rung_presence`: `is_present=True` again -> DH5 red.
      - `schedule_text.py` `occupation_text`: drop `or goal.status != "active"` -> DH1 red.
      - `context.py` `_standing_goal`: `if g.id == named` becomes `if False` -> DH6 red.
      - `day_narration_guard.py`: `_DEICTIC_SUFFIXES = ()` -> DH7 red.
- [ ] `WORLD_ENGINE_ENV=test python tooling/verify/checks/corpus_gate.py` is
      red only on `pipeline_state.py`, for the ticket's checks a later brief creates, if at all.
- [ ] Live: none before brief D.
- [ ] `/review-step` then `/close-step`.

## Docs to update

`.claude/rules/day-chain.md` (in the patch); `FILE_MAP.md` regenerated.

# LOT — TICKET-0137 "An NPC's schedule, from the desk to the story"

Lot RECON run in the chat session on `main` at `bfdf568` (TICKET-0135 merged;
schema v2.34, journal j2). Briefs are executed one per session; this header is
authoritative on any conflict with a brief's embedded copy.

## Objective and cut

Nia writes « le matin, il donne de la moulée aux animaux de compagnie » under
a day. The desk proposes the schedule, asks where, she accepts, she replays,
and the Chapin is in the story.

The lot stops there. Not in it: several moments in one comment, creating a
place from the desk, a secret occupation, what the character learns from a
usual person the narrator brought in.

## How this lot is built

The four steps were written, run and proven in the chat session on a copy of
`main`. Each brief comes with a patch of the same name, less what is generated
(`FILE_MAP.md`, `DECISIONS_INDEX.md`, the frontend build). The patches were
applied in order on a clean clone; after each, the checks named in its brief
were green, but for those run once on the finished tree; the named mutations
were red. After the last patch the tree was the one built, and the whole
corpus green (226 of 226, the three new ones included). The sandbox's cockpit was then driven in
Chrome with scripted models: the comment, « Sans lieu fixe », three places
ticked, ✓, « Rejouer, mêmes dés », and the narrator was told of the Chapin.
What was not run here: a real model, Windows, and Nia's own files.

## Briefs in this lot

- A -- `schedule-places`: one moment, one or several places; schema v2.35.
- B -- `day-habits`: the narrator and the presence rung read the schedules; INV-77.
- C -- `desk-schedule`: the desk's tenth kind; journal j3.
- D -- `lasting-beside-rewrite`: a second correction beside a rewrite; two repairs; the decision record.

## Dependency graph

A -> B -> C -> D, strictly: each consumes the previous one's contracts, and the
patches are cut in that order.

## RECON

### R-01 — the schedule table
Opened: `src/world_engine/models/schedule.py` (whole); `scripts/migrate_v1_92_npc_schedule.py`.
Finding: `npc_schedule` has `id`, `world_id`, `npc_id`, `phase` (CHECK, four values), `location_id` NOT NULL, `standing_goal_id`. Its unique index is `idx_npc_schedule_npc_phase` (npc_id, phase); a second, `idx_npc_schedule_location_phase`, is not unique. No `change_history`.
Consequence: Several places for one moment need the unique index widened with `location_id`, and nothing else: no column, no new table, `location_id` stays NOT NULL.

### R-02 — who reads and writes a schedule
Opened: `grep -rnE "npc_schedule|NpcSchedule"` over `src`, `scripts`, `frontend`, `tooling/verify` (gate c), then each reader.
Finding: One writer, `writes.config.write_npc_schedule` (full replace per NPC, refuses a repeated phase, a zone, another NPC's goal). It is called by `cockpit/crud/goals.py` and `writes/zone_promotion.py`. The readers are `schedule_reads.py`, `day_concordance.py` `_rung_occupation`, `knowledge_resolve.py`, `cockpit/crud/goals.py`, `cockpit/crud/locations.py`. `knowledge_resolve.py` and `_rung_occupation` read rows, not one row per phase.
Consequence: The writer, `where_is`, the sheet and the promotion change. The two others already take several rows.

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

### R-11 — the name detector
Opened: `day_narration_guard.py` `extract_names`, `_strip_stopword_edges`; `checks/day_name_extraction.py`.
Finding: The tokenizer keeps the hyphen, so « Celle-ci » is one word, absent from `_FUNCTION_WORD_STOPWORDS`. The day's judge uses the same function.
Consequence: The suffixes « -ci » and « -là » are dropped before the lookup. The judge gains too.

### R-12 — the sheet and the page
Opened: `frontend/src/creation/ScheduleEditor.svelte`, `schedulePanel.svelte.js`, `SchedulePanel.svelte`; `frontend/src/atelier/*`; `checks/desk_ui.py`.
Finding: The sheet loads one place per phase and saves the whole schedule: with several it would drop the others. The page shows three options, then all.
Consequence: The sheet loads and saves every place. « Sans lieu fixe » is among the first three options.

### R-13 — the documents under contract
Opened: `checks/claude_md_contract.py`, `checks/decisions_index.py`; `.claude/rules/*.md`.
Finding: The highest invariant is INV-76. A decision header names its briefs with a lowercase letter.
Consequence: INV-77, in `day-chain.md`.

## Contract sheet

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

### C-04 — several answers
Produced by: C   Consumed by: C
`desk_questions.MANY_STEPS`; `writes.journal.answer_many(jdb, decision, options)`; `desk_option.chosen`.
`POST /api/desk/commentaires/{id}/repondre` takes `{option_id}` or `{option_ids: [...]}`; 422 on none, on an option of another question, on several for a step that takes one.
A question reads `{id, text, multiple, options}`.

### C-05 — the payload of `horaire`
Produced by: C   Consumed by: C
`{entity_id, phases: [...], location_ids: [...], occupation: str | null}`; null keeps each moment's own. `before_text` is `slots_text` when proposed: another text on « Accepter » is a refusal.

## Gate output

(a) Property trace -- by finding: the unique index R-01 `models/schedule.py`;
the writer's refusals R-02 `writes/config.py`; precedence R-03
`schedule_reads.py`; the day's calls R-04 `day_concordance.py`; the fact sheet
R-05 `day_resolve.py`; the goal's rules R-06 `writes/goals_agendas.py`, the
allowlist R-06 `checks/npc_goal_read.py`; the kinds R-07 `desk_kinds.py`; the
journal's CHECK R-08 `models/journal.py`; the appliers R-09 `desk_apply.py`;
prompt heads R-10 `seed_pilot.py`; the tokenizer R-11
`day_narration_guard.py`; the pages R-12, each source; the documents R-13, the
checks' implementation.

(b) Case tables.

| « Où ? » | What happens |
|---|---|
| the comment names one place, the model takes it | proposed with it |
| the comment names several, the model says « sans lieu fixe » | proposed with those |
| the comment names one, the model says « sans lieu fixe » | she ticks |
| the comment names one, the model hesitates or says it is not his | she is asked |
| the comment names none | she is asked, no model called |
| she picks a place | proposed with it |
| she picks « sans lieu fixe, ou un autre lieu » | she ticks one or several |
| the world has no place | the comment fails with its reason |

| « Quand ? » | What happens |
|---|---|
| matin, après-midi, soir, nuit | that moment |
| toute la journée | the four |
| not said, or a doubt | she is asked |

| « Quoi ? » | On « Accepter » |
|---|---|
| words no active occupation of his says | a standing goal is opened |
| words one says already, case and spaces aside | that one is used |
| none | each moment keeps its own |

| Where a day looks for an NPC, at each moment | Found at |
|---|---|
| a schedule with one place | it |
| a schedule with several | each of them |
| no schedule then, a stored place | the stored place |
| neither | nowhere |

| A comment read as a rewrite | Proposals |
|---|---|
| nothing lasting | the rewrite |
| something lasting | the correction, then the rewrite |
| something lasting that fails | the rewrite, and the reason |

(c) Enumerations. `grep -rlE "npc_schedule|NpcSchedule" src/world_engine`,
less the model and `__init__`: `cockpit/crud/goals.py`,
`cockpit/crud/locations.py`, `cockpit/routes/creator.py` (a docstring),
`day_concordance.py`, `knowledge_resolve.py`, `passages.py` (a docstring),
`schedule_reads.py`, `writes/config.py`, `writes/worlds.py` (the cascade),
`writes/zone_promotion.py`. Callers of `where_is` and `who_is_at` outside
`schedule_reads.py`: `context.py`, `day_concordance.py` (twice),
`cockpit/crud/locations.py`. Frontend readers of a schedule row's place:
`ScheduleEditor.svelte` alone. No file moves.

(d) Done: C-01 re-read after C-05, the last member that carries places.

(e) Gates satisfied, by running them: each brief's « Done means » names the
checks run on its commit.

## Amendments

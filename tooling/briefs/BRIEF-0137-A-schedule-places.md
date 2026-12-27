<!-- slug: schedule-places -->
# BRIEF 0137-A — "An NPC may have no fixed place at a moment of the day"

Lot: LOT-0137-npc-schedule.md (authoritative on conflict)
Depends on: nothing in this lot
Patch: tooling/briefs/BRIEF-0137-A-schedule-places.patch

## Anchors to confirm (Mini-RECON)

Halt if any has moved.

- `models/schedule.py` -> `idx_npc_schedule_npc_phase` is unique on (npc_id, phase).
- `writes/config.py` -> `write_npc_schedule` refuses a repeated phase.
- `schedule_reads.py` -> `Resolution` has five fields; `where_is`, `who_is_at`, `unresolved_npcs`.
- `schema_version.py` -> `v2.34`.

## Facts carried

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

### R-12 — the sheet and the page
Opened: `frontend/src/creation/ScheduleEditor.svelte`, `schedulePanel.svelte.js`, `SchedulePanel.svelte`; `frontend/src/atelier/*`; `checks/desk_ui.py`.
Finding: The sheet loads one place per phase and saves the whole schedule: with several it would drop the others. The page shows three options, then all.
Consequence: The sheet loads and saves every place. « Sans lieu fixe » is among the first three options.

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

## Context

The Chapin makes a round in the morning: no single place holds him. Nia wants « sans lieu fixe », with the places where he may be found.

## Scope IN

1. Apply the patch, from the repository root, on a clean tree:
   `git apply --index --3way tooling/briefs/BRIEF-0137-A-schedule-places.patch`.
   It holds:
   - `scripts/migrate_v2_35_schedule_places.py`, `tooling/verify/checks/schedule_places.py` (new, SP1-SP5)
   - `models/schedule.py`, `schedule_reads.py`, `context.py`, `writes/config.py`, `writes/zone_promotion.py`, `cockpit/crud/goals.py`, `cockpit/crud/locations.py`, `schema_version.py`, `scripts/preview_npc_schedule.py` (edited)
   - `ScheduleEditor.svelte`, `SchedulePanel.svelte` (edited)
   - `checks/npc_schedule.py` (R5: the new index), `checks/day_schema.py` (DS1: v2.34 or later)
   - `world-engine-schema.md`, `world-engine-schema-changelog.md`
2. Regenerate what the patch leaves out: `python tooling/glue/gen_file_map.py`, then in `frontend/`: `npm ci`, `npm run build`.
3. Read the staged diff against this list; it must do this and no more:
   - The unique index names the place too; no row changes.
   - One place for a moment is a fixed place, several are none; every reader finds the NPC at each of them.
   - The sheet shows, adds and saves every place.
   - A place that becomes a zone never leaves the same place twice.
4. Prove the checks by the mutations of « Done means », each reverted.

## Scope OUT

- The day and the desk (briefs B, C).
- A moment with an occupation and no place at all.
- Improving the patch: a defect is reported, not rewritten.

## Invariants to defend

- INV-21: a zone stays refused in a schedule.
- INV-60: the boot guard refuses v2.34 from here on.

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

- [ ] PASS, under `tooling/verify/checks/`: `schedule_places.py`, `npc_schedule.py`, `schema_version_agreement.py`, `day_schema.py`, `zone_promotion.py`, `zone_placement.py`, `fact_learning.py`, `encounter_registry.py`, `world_cascade.py`, `world_sync.py`, `single_canon_write.py`, `function_length.py`, `frontend_build_fresh.py`, `file_map.py`.
- [ ] Named mutations, each then reverted:
      - `writes/config.py`: `if occupations.setdefault(...) != standing_goal_id` becomes `if False` -> SP2 red.
      - `schedule_reads.py`: `location_id=places[0] if len(places) == 1 else None` becomes `location_id=places[0]` -> SP3 red.
      - `writes/zone_promotion.py`: `child_id if r.location_id == parent_id else r.location_id` becomes `r.location_id` -> SP5 red.
      - the migration: `if _OLD_INDEX in held` becomes `if False` -> SP1 red.
- [ ] `WORLD_ENGINE_ENV=test python tooling/verify/checks/corpus_gate.py` is
      red only on `pipeline_state.py`, for the ticket's checks a later brief creates, if at all.
- [ ] Live: from this brief on, a cockpit refuses the old database: Nia runs the migration (ticket, Live).
- [ ] `/review-step` then `/close-step`.

## Docs to update

`world-engine-schema.md` and its changelog (in the patch); `FILE_MAP.md` regenerated.

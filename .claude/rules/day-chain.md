---
paths:
  - "src/world_engine/active_pc.py"
  - "src/world_engine/writes/active_pc.py"
  - "src/world_engine/cockpit/routes/active_pc.py"
  - "src/world_engine/cockpit/routes/day.py"
  - "src/world_engine/day_*.py"
  - "src/world_engine/cockpit/day_*.py"
  - "src/world_engine/sandbox.py"
  - "src/world_engine/cockpit/desk_replay.py"
---

# The active player character and the day chain

A world may hold several player characters. The creator's cockpit acts
for one of them, the active PC; a player acts for his own. In the
sandbox, a resolved day's proposals apply themselves.

## Invariants

- **INV-70** A creator surface's player character comes from one
  resolver, `active_pc.resolve_active_pc`: the world's `active_pc_id`
  when it names an active player character of the world, else the
  world's only one. Several and none chosen is a refusal, never a pick.
  -- enforced by `pc_resolution.py`
- **INV-71** The day chain takes its world and its character from the
  day (`batch -> session -> world`, `pass_play.character_id`), never
  from the active world nor the active player character; the premise,
  the extraction, the feasibility and the presence rung receive that
  world. -- enforced by `day_chain_world.py`
- **INV-72** Only the sandbox applies a day's proposals unreviewed:
  `day_sandbox.auto_apply_day` starts with `require_sandbox()`
  (`db.IS_SANDBOX`: `WORLD_ENGINE_ENV=sandbox`, never with
  `WORLD_ENGINE_DATABASE_URL`) and applies that day's `proposed` rows
  through `_approve_apply_and_commit` with no review, never an
  `entity_creation` nor a `quest_offer_creation`; the day worker calls
  it only after a resolution, only when `db.IS_SANDBOX`, and its
  failure is never a day failure. -- enforced by `sandbox_apply.py`
- **INV-75** The sandbox can go back to before a day, and only there:
  `day_snapshot` copies the whole database before each stage of a day
  (never a day failure) and `restore` puts it back through SQLite's
  backup API, both starting with `require_sandbox()`. `desk_replay` is
  the one caller of `restore`: it holds the worker still
  (`day_runner.no_day_running`), refuses when another day or the schema
  moved since, and never touches the desk journal's file.
  -- enforced by `day_snapshot.py`, `desk_replay.py`
- **INV-77** The day's narrator hears of an NPC's life only through his
  schedule: `day_habits.with_habits` names the public, living NPCs usually
  where the day happens, with their `standing` occupation, never a
  volition; `schedule_text.py` alone turns that goal into words. In a day
  the schedule comes before the place an NPC was last seen at.
  -- enforced by `day_habits.py`

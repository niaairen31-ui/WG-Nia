---
paths:
  - "src/world_engine/desk_*.py"
  - "src/world_engine/decision_client.py"
  - "src/world_engine/journal_db.py"
  - "src/world_engine/models/journal.py"
  - "src/world_engine/writes/journal.py"
  - "src/world_engine/cockpit/desk_apply.py"
  - "src/world_engine/cockpit/routes/desk*.py"
  - "frontend/src/atelier/*"
  - "scripts/desk_prompts.py"
  - "scripts/bench_desk.py"
---

# The Atelier's desk

The creator comments a day in the sandbox; an agent reads the comment as a
chain of closed choices and proposes corrections; she accepts each one. A
new kind is one `DeskKind`, one step of `desk_agent`, one `APPLIERS` entry
and one value of `PROPOSAL_KINDS` (a journal schema change). A day replayed
opens a version (`desk_run`): the desk shows and answers the last one only.

## Invariants

- **INV-73** The desk journal is a file of its own beside the sandbox
  (`journal_db.journal_path`), on its own metadata: no table of it is in
  `SQLModel.metadata`, none is named by the world's schema, no foreign key
  leaves it, and « Recopier » never touches it. Its rows are written only
  by `writes/journal.py`. Prod reads and answers its cards, nothing else.
  -- enforced by `desk_journal.py`
- **INV-74** The desk changes the world only on the creator's click, and
  only in the sandbox: `desk_apply.accept` starts with `require_sandbox()`
  and is the one caller of `APPLIERS`, whose keys are the closed list;
  a replay (INV-75) goes through it again for what she had accepted;
  reading a comment writes the journal alone. A model picks by code among
  options the code drew; under `CONFIDENCE_FLOOR` the creator is asked.
  A request outside the list becomes a card, never a write.
  -- enforced by `desk_agent.py`, `desk_apply.py`

---
paths:
  - "src/world_engine/world_sync.py"
  - "src/world_engine/cockpit/world_sync.py"
  - "src/world_engine/cockpit/routes/world_sync.py"
  - "src/world_engine/writes/worlds.py"
  - "scripts/sandbox_copy.py"
  - "scripts/world_sync_undo.py"
  - "frontend/src/creation/*orldSync.svelte*"
---

# « Mettre à jour le monde »

The creator plays and corrects a world in the sandbox; one click in prod
takes the world as it is there, the character she played and his days
included. She reviews nothing: she read the days. A new world table is
carried as soon as `delete_world_cascade` names it.

## Invariants

- **INV-76** Prod takes a world from the sandbox whole or not at all, on
  the creator's click, and only from prod: `update_world` starts with
  `_require_prod()`, only reads the sandbox's file, copies prod before
  the first write, and replaces the world's rows in one transaction
  (`replace_world`, its one caller). It refuses while a sandbox day is
  not published nor abandoned, and asks once when prod's world changed
  since both sides were equal (`world_sync.json`). Other worlds, the
  prompts and the desk's journal are never touched. The sandbox never
  writes prod. -- enforced by `world_sync.py`

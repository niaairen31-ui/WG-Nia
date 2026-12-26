# Launch procedure

The engine refuses to start unless the database is explicitly resolved
(`src/world_engine/db.py`). Export `WORLD_ENGINE_ENV` before importing
`world_engine` anything, or set `WORLD_ENGINE_DATABASE_URL` for a one-off
override.

## Prod

```powershell
.venv\Scripts\Activate.ps1
$env:PYTHONPATH = "src"
$env:WORLD_ENGINE_ENV = "prod"
python scripts/cockpit.py
```

Resolves to `~/.world_engine/world_engine.db`.

## Frontend build

The frontend build output is committed under
`src/world_engine/cockpit/static/`, so a normal prod launch needs no Node
installed at all. Rebuild after any `frontend/` edit:

```powershell
cd frontend
npm ci
npm run build
```

The output under `src/world_engine/cockpit/static/` is committed; the
cockpit refuses to start if it is missing.

After launch, `http://127.0.0.1:8000/` serves the shell (built Svelte,
hosting the legacy cockpit in one governed iframe). `http://127.0.0.1:8000/legacy`
serves the legacy cockpit directly, as an escape hatch.

## Test

```powershell
.venv\Scripts\Activate.ps1
$env:PYTHONPATH = "src"
$env:WORLD_ENGINE_ENV = "test"
python scripts/seed_test.py
python scripts/test_context.py
```

Resolves to `~/.world_engine/test/world_engine_test.db` — a separate file
from prod, safe to reset or delete without touching prod data.

`seed_test.py` is idempotent (safe to re-run); `reset_test.py` deletes the
test DB file, rebuilds the schema, and reseeds in one step — the disposable
reset cycle:

```powershell
$env:WORLD_ENGINE_ENV = "test"
python scripts/reset_test.py
```

## Sandbox

The sandbox is a full copy of prod in a file of its own,
`~/.world_engine/sandbox/world_engine_sandbox.db`, served by a cockpit on
port 8002 (TICKET-0132). From TICKET-0132's brief B on, a day's proposals
apply themselves there without review. Run it in a terminal of its own:

```powershell
.venv\Scripts\Activate.ps1
$env:PYTHONPATH = "src"
$env:WORLD_ENGINE_ENV = "sandbox"
python scripts/sandbox_copy.py      # first time, and for a fresh copy
python scripts/cockpit.py --ouvrir  # http://127.0.0.1:8002
```

- The copy refuses while the sandbox cockpit runs: stop it first. It names
  the worlds that hold something prod was never given: it would erase it.
- « Mettre à jour le monde », in the header of the prod cockpit, replaces the
  active world in prod by the sandbox's (TICKET-0135). Both cockpits may run,
  and no new copy is needed after. Create a new world in prod, then copy.
- Prod is copied before each update, in
  `~/.world_engine/backups/avant-mise-a-jour/` (the last five). To go back:
  stop prod, `$env:WORLD_ENGINE_ENV = "prod"`,
  `python scripts/world_sync_undo.py`.
- A `WORLD_ENGINE_DATABASE_URL` set anywhere (a `.env` included) makes the
  sandbox refuse to start: the sandbox never points at another file.
- Prod keeps running on 8000 in its own terminal; the copy only reads it.
- The desk's prompts must be in the copied prod: once, with the sandbox and
  prod cockpits stopped, `$env:WORLD_ENGINE_ENV = "prod"` then
  `python scripts/apply_ticket_0133_desk_prompts.py`, and copy again.
- The desk's journal, `~/.world_engine/sandbox/journal.db`, is kept by a
  copy: comments, corrections and « Suivi » cards stay.
- `python scripts/bench_desk.py` compares the decision models installed in
  Ollama (TICKET-0133); the one that wins goes in Création, Prompts,
  « Guichet — une décision ».

<!-- slug: sandbox-environment -->
# BRIEF 0132-A — "The sandbox environment, its copy and its port"

Lot: LOT-0132-sandbox-atelier.md (authoritative on conflict)
Depends on: nothing in this lot

## Anchors to confirm (Mini-RECON)

Halt if any has moved.

- `src/world_engine/db.py:46-47` -> `_PROD_DB_PATH`, `_TEST_DB_PATH`.
- `src/world_engine/db.py:50-72` -> `_resolve_database_url()`: explicit URL
  returns first (l.58-60), then `env = os.getenv("WORLD_ENGINE_ENV")`, the
  `prod` and `test` branches, a final top-level `raise RuntimeError(...)`
  holding « Refusing to start ».
- `src/world_engine/db.py:75` -> `DATABASE_URL = _resolve_database_url()`.
- `scripts/cockpit.py:31, 34-35, 46-58` -> the `app` import, `HOST`,
  `PORT = 8000`, the prints, `start_opener(...)` under `if args.ouvrir:`,
  `uvicorn.run(app, host=HOST, port=PORT, ...)`.
- `.claude/launch.json` -> the `cockpit` configuration runs on port 8001.
- `scripts/backup.py:87-94` -> `source.backup(target)` between two
  `sqlite3.connect` connections, both closed in `finally`.
- `tooling/verify/checks/env_fail_closed.py` -> rules R-03 below.
- `grep -rn "sandbox" src scripts tooling/verify` -> only
  `cockpit/origin_guard.py:47` (« sandboxed or opaque »).
- CLAUDE.md l.43 and l.311 each hold `WORLD_ENGINE_ENV=prod|test`.

## Facts carried

### R-02 — `db.py` resolver
Finding: `_PROD_DB_PATH = Path.home() / ".world_engine" / "world_engine.db"`
(l.46), `_TEST_DB_PATH = ... / "test" / "world_engine_test.db"` (l.47).
`_resolve_database_url()` (l.50-72): an explicit, non-empty
`WORLD_ENGINE_DATABASE_URL` returns first (l.58-60); then
`env = os.getenv("WORLD_ENGINE_ENV")`, `== "prod"` and `== "test"`
branches return `f"sqlite:///{...}"`; the function ends with a top-level
`raise RuntimeError(...)` whose message holds « Refusing to start ».
`DATABASE_URL = _resolve_database_url()` (l.75); the carrier's parent
directory is created at import (l.82-85); `create_engine` (l.87) does not
connect. `load_dotenv()` runs at import when python-dotenv is installed
(l.36-41), without `override`.
Consequence: the `sandbox` branch, its path and `IS_SANDBOX` are added
here (C-01). The sandbox-with-URL refusal must sit BEFORE the explicit-URL
return.

### R-03 — `env_fail_closed.py`
Finding: fails if any `os.getenv(...)` in `db.py` passes a default; takes
the FIRST statement of `_resolve_database_url`'s body that is an
`ast.Raise` (top level only) and requires « Refusing to start » in it;
finds `If` nodes whose test is `<name> == "prod"` / `== "test"` with a
`Return` in their body, requires both, the test path to contain "test",
and the two to differ. Other branches are not examined.
Consequence: a nested `raise` inside an `if` is not the top-level raise
and does not disturb the rule; the final raise keeps « Refusing to
start »; a `== "sandbox"` branch is ignored by this check.

### R-04 — `env_guard.py`
Finding: every `scripts/*.py` importing `world_engine.db` must, lexically
before that import at top level, set `os.environ["WORLD_ENGINE_ENV"]` or
`os.environ["WORLD_ENGINE_DATABASE_URL"]`, or carry a fail-closed guard.
Consequence: `scripts/sandbox_copy.py` sets
`os.environ["WORLD_ENGINE_ENV"] = "sandbox"` before its first
`world_engine` import.

### R-05 — ports
Finding: `HOST = "127.0.0.1"` (l.34), `PORT = 8000` (l.35); `app` is
imported at module level (l.31); under `__main__`, `--ouvrir` is an
`add_argument` and `start_opener(f"http://{HOST}:{PORT}/", HOST, PORT)`
(l.51) sits under `if args.ouvrir:`; `uvicorn.run(app, host=HOST,
port=PORT, ...)` (l.52-58). `.claude/launch.json` runs a test cockpit on
port 8001. HP4 requires the `--ouvrir` argument and every `start_opener`
call under an `if` naming `ouvrir`; HP5 reads `launch.json` only.
Consequence: the sandbox port is 8002; `PORT` becomes
`cockpit_port(IS_SANDBOX)`; the `start_opener` call keeps its
`if args.ouvrir:`.

### R-06 — origin guard
Finding: a write is refused unless the `Host` hostname, and the `Origin`
when sent, are local; « The rule is hostname-only, never port ».
Consequence: nothing to change for port 8002.

### R-07 — `scripts/backup.py`
Finding: the copy is `source = sqlite3.connect(src)`, `target =
sqlite3.connect(tmp)`, `source.backup(target)`, both closed in `finally`,
then `os.replace(tmp, dest)`.
Consequence: C-02's copy uses the same `Connection.backup`, but writes
INTO a connection on the sandbox file itself, never a rename over it: a
renamed main file beside a stale `-wal` of the old one would be replayed
onto the new one.

### R-18 — CLAUDE.md contract (the part this brief touches)
Finding: CLAUDE.md budget 22 000 characters (now 20 935), 100-character
lines. CLAUDE.md l.43 and l.311 hold `WORLD_ENGINE_ENV=prod|test`.

## Contracts

### C-01 — `db.py` additions (produced here)
- `_SANDBOX_DB_PATH = Path.home() / ".world_engine" / "sandbox" /
  "world_engine_sandbox.db"` (module level, beside l.46-47).
- In `_resolve_database_url()`, first statements: `env =
  os.getenv("WORLD_ENGINE_ENV")`, `explicit_url =
  os.getenv("WORLD_ENGINE_DATABASE_URL")`; `if env == "sandbox" and
  explicit_url: raise RuntimeError(SANDBOX_WITH_URL)` where the message is
  exactly « WORLD_ENGINE_ENV=sandbox never combines with
  WORLD_ENGINE_DATABASE_URL. Refusing to start. »; then the existing
  explicit-URL return, `prod`, `test`, then `if env == "sandbox": return
  f"sqlite:///{_SANDBOX_DB_PATH}"`; the final top-level raise's message
  becomes « WORLD_ENGINE_ENV must be 'prod', 'test' or 'sandbox' (or set
  WORLD_ENGINE_DATABASE_URL explicitly). Refusing to start with no
  resolved database. »
- `IS_SANDBOX: bool = os.getenv("WORLD_ENGINE_ENV") == "sandbox"`, right
  after `DATABASE_URL = _resolve_database_url()`.
Modules under `src/` read `db.IS_SANDBOX` at call time through the
module (`from .. import db as _dbmod`), never `from ..db import
IS_SANDBOX`, so a check can swap it; a launcher under `scripts/` may
import the name.

### C-02 — `world_engine/sandbox.py` (produced here)
- `PROD_PORT = 8000`, `SANDBOX_PORT = 8002`.
- `cockpit_port(is_sandbox: bool) -> int`: `SANDBOX_PORT` if
  `is_sandbox` else `PROD_PORT`.
- `SANDBOX_MARKER = "sandbox-auto"`.
- `SANDBOX_ONLY_MESSAGE = "Réservé au bac à sable : lance le cockpit avec
  WORLD_ENGINE_ENV=sandbox."`
- `class SandboxOnly(RuntimeError)`.
- `require_sandbox() -> None`: raises `SandboxOnly(SANDBOX_ONLY_MESSAGE)`
  unless `_dbmod.IS_SANDBOX` (read at call time).
- `class SandboxCopyRefused(ValueError)`.
- `copy_prod_into_sandbox(prod_path: Path, sandbox_path: Path) -> dict`:
  refuses (raises `SandboxCopyRefused`) with « La base prod est introuvable
  ou vide : <path> » when `prod_path` is missing or 0 bytes, and with « La
  copie et la prod seraient le même fichier. » when both resolve to the
  same path; else creates `sandbox_path.parent`, opens `source =
  sqlite3.connect(str(prod_path))` and `target =
  sqlite3.connect(str(sandbox_path))`, `source.backup(target)`, reads
  `SELECT COUNT(*) FROM world` on `target`, closes both in `finally`;
  returns `{"worlds": <int>}`. Never renames or deletes a file.
- `missing_copy_message(sandbox_path: Path) -> Optional[str]`: None when
  the file exists and is non-empty, else « Le bac à sable n'existe pas
  encore : lance d'abord python scripts/sandbox_copy.py. »
Imports: `sqlite3`, `pathlib.Path`, `typing.Optional`, `from . import db
as _dbmod`. No model import, no Session.

## Context

Nia wants to run days in series without reviewing them, in a test world
that is a full copy of her prod database (TICKET-0132, E1, K1). This brief
gives the engine its third environment, the copy, and a cockpit that runs
beside prod. Nothing yet behaves differently inside the sandbox: brief B
adds the auto-apply, C and D the Atelier.

## Scope IN

1. `src/world_engine/db.py`: C-01 exactly. Update the module docstring's
   first paragraph to name `sandbox` (« ``prod``, ``test`` or ``sandbox``
   », the sandbox resolving to its own file under a ``sandbox/``
   directory and never combining with ``WORLD_ENGINE_DATABASE_URL``).
   Name the message constant `_SANDBOX_WITH_URL` at module level. No other
   change: the WAL posture, the listeners and `create_db_and_tables` stay
   byte-identical.
2. New `src/world_engine/sandbox.py`: C-02 exactly, with a module
   docstring whose first sentence is « The sandbox environment: its ports,
   its marker, its refusal, and the copy of prod into it (TICKET-0132, E1,
   K1). » and which states that the copy writes through SQLite's backup
   API into a connection on the sandbox file and never renames over it
   (R-07's reason, in one sentence).
3. New `scripts/sandbox_copy.py` (« Recopier depuis la prod »):
   - module docstring: what it does, in English, and the usage lines
     `python scripts/sandbox_copy.py` / `--oui`;
   - top of module, before any `world_engine` import: `sys.path` gets
     `src` (as `scripts/cockpit.py:21-23` does) and
     `os.environ["WORLD_ENGINE_ENV"] = "sandbox"`;
   - then `from world_engine.db import _PROD_DB_PATH, _SANDBOX_DB_PATH` and
     `from world_engine.sandbox import SANDBOX_PORT, SandboxCopyRefused,
     copy_prod_into_sandbox`;
   - `main()`: (a) `urllib.request.urlopen(f"http://127.0.0.1:{SANDBOX_PORT}/api/environment",
     timeout=1)`; any answer -> print « Le cockpit du bac à sable tourne
     encore sur le port 8002 : arrête-le avant de recopier. » and
     `sys.exit(1)`. An answer is a return OR `urllib.error.HTTPError` (any
     status, caught first, since it subclasses `URLError`);
     `urllib.error.URLError` and `OSError` otherwise mean no cockpit and
     pass; (b) print the two paths;
     (c) unless `--oui` was given, `input("Tape OUI pour remplacer le bac à
     sable par une copie de la prod : ")`; anything but `OUI` -> print
     « Rien n'a été copié. » and exit 0; (d)
     `copy_prod_into_sandbox(_PROD_DB_PATH, _SANDBOX_DB_PATH)`;
     `SandboxCopyRefused` -> print its message, exit 1; success -> print
     « Bac à sable recopié : <n> monde(s). »;
   - `if __name__ == "__main__": main()`. UTF-8 console reconfigure as in
     `scripts/cockpit.py:25-27`.
   - `/api/environment` does not exist until brief C: until then the ping
     meets a 404 from a running cockpit, which is still « an answer » --
     the refusal holds.
4. `scripts/cockpit.py`:
   - after the `app` import (l.31), add `from world_engine.db import
     IS_SANDBOX, _SANDBOX_DB_PATH` and `from world_engine.sandbox import
     cockpit_port, missing_copy_message`;
   - `PORT = cockpit_port(IS_SANDBOX)` replaces `PORT = 8000`;
   - in `__main__`, after `parse_args()` and before any print: when
     `IS_SANDBOX`, `message = missing_copy_message(_SANDBOX_DB_PATH)`; a
     message -> print it and `sys.exit(1)`;
   - when `IS_SANDBOX`, one more print line after the URL: `  Mode  : BAC
     À SABLE (copie de la prod, les journées s'appliquent sans revue)`;
   - the module docstring's usage gains the sandbox line (`$env:WORLD_ENGINE_ENV
     = "sandbox"` then `python scripts/cockpit.py` -> http://127.0.0.1:8002);
   - `start_opener(f"http://{HOST}:{PORT}/", HOST, PORT)` stays under
     `if args.ouvrir:` (HP4).
5. New check `tooling/verify/checks/sandbox_env.py`, docstring first
   sentence « G1 check for TICKET-0132 (BRIEF-0132-A) -- the sandbox
   environment resolves its own file, never combines with an explicit URL,
   and its copy replaces the sandbox file with prod's. », rules:
   - SE1 -- the resolver, in process: fresh temp DB as in
     `day_runs.py:_fresh_engine` (`WORLD_ENGINE_DATABASE_URL` to a temp
     file, `WORLD_ENGINE_ENV` `test`) before any import; `db.IS_SANDBOX` is
     False. Then, with `os.environ` patched and restored in `finally`,
     calling `db._resolve_database_url()`: env `sandbox` + URL set ->
     `RuntimeError` holding « never combines » and « Refusing to start »;
     env `sandbox`, URL removed -> a string ending with
     `sandbox/world_engine_sandbox.db` (path separators normalized to `/`),
     different from the `prod` and `test` answers; env `prod` / `test`, URL
     removed -> the `_PROD_DB_PATH` / `_TEST_DB_PATH` URLs; env `bogus`,
     URL removed -> `RuntimeError` holding « Refusing to start ».
   - SE2 -- AST of `db.py`: a module-level assignment to `IS_SANDBOX`
     whose value compares `os.getenv("WORLD_ENGINE_ENV")` `==` `"sandbox"`;
     inside `_resolve_database_url`, an `If` whose test names `"sandbox"`
     and holds a `Raise` comes BEFORE the `Return` of the explicit URL.
   - SE3 -- the copy, on temp files: a prod file with a `world` table of
     two rows and a sandbox file with a `world` table of one other row ->
     `{"worlds": 2}`, the sandbox reads the two prod rows only, the prod
     file's bytes are unchanged (compare a hash before and after); a
     missing prod -> `SandboxCopyRefused` holding « introuvable »; a 0-byte
     prod -> the same; the same path twice -> « même fichier »; the
     sandbox's parent directory missing -> created.
   - SE4 -- `missing_copy_message`: a missing file and a 0-byte file ->
     the message; a non-empty file -> None. `cockpit_port(True) == 8002`,
     `cockpit_port(False) == 8000`, and 8002 differs from every `port` of
     `.claude/launch.json`'s configurations (read as JSON; zero ports read
     is a FAILURE).
   - SE5 -- static, `scripts/sandbox_copy.py` (AST): an assignment
     `os.environ["WORLD_ENGINE_ENV"] = "sandbox"` at top level before the
     first `world_engine` import; a call to `copy_prod_into_sandbox`; a call
     to `urlopen` whose URL is built with `SANDBOX_PORT` and which sits
     before the `copy_prod_into_sandbox` call in `main`; the string `"OUI"`
     and `"--oui"`. `scripts/cockpit.py` (AST): `PORT` is assigned
     `cockpit_port(IS_SANDBOX)`; `missing_copy_message(` is called before
     `uvicorn.run(`.
   - Fail-closed, `FAILURES` / `fail()` / `PASS:` line as in
     `.claude/rules/verify-checks.md`; a rule that collects nothing fails.
6. `docs/launch-procedure.md`: a new section « ## Sandbox » after « ## Test
   »: what it is (a copy of prod, its own file
   `~/.world_engine/sandbox/world_engine_sandbox.db`, port 8002, the day's
   proposals apply themselves there from TICKET-0132's brief B on), the
   PowerShell lines in a terminal of its own:
   ```powershell
   .venv\Scripts\Activate.ps1
   $env:PYTHONPATH = "src"
   $env:WORLD_ENGINE_ENV = "sandbox"
   python scripts/sandbox_copy.py      # first time, and for a fresh copy
   python scripts/cockpit.py --ouvrir  # http://127.0.0.1:8002
   ```
   and three rules: the copy refuses while the sandbox cockpit runs; a
   `WORLD_ENGINE_DATABASE_URL` set anywhere (a `.env` included) makes the
   sandbox refuse to start; prod keeps running on 8000 in its own terminal.
7. CLAUDE.md: l.43 `WORLD_ENGINE_ENV=prod|test` -> `prod|test|sandbox`;
   l.311 the same. Lines stay under 100 characters.
8. Regenerate `tooling/standards/FILE_MAP.md` (`python
   tooling/glue/gen_file_map.py`).

## Scope OUT

- The auto-apply, INV-72 and the CLAUDE.md « Creator control » sentence:
  brief B.
- `/api/environment` and every Atelier route: brief C. The header badge
  and the tab: brief D.
- Snapshots of the sandbox before a day and any restore (H1): TICKET-0134.
  The journal file (J1): TICKET-0133. Do not create either file or
  directory.
- A sandbox port taken from an environment variable or a CLI flag: not
  asked; the port is a constant.
- Copying one world, or copying the sandbox back into prod: never.
- `.claude/launch.json`: untouched (HP5).
- `scripts/backup.py`: untouched.

## Invariants to defend

- INV-11 (commit before touching canon-writing paths): the copy is not a
  canon-writing path of the app; it runs from a script, on a file no
  running sandbox cockpit holds (the ping).
- History is sacred: the copy REPLACES the sandbox file's content -- that
  file is disposable by design (TICKET-0132, E1); it never opens prod for
  writing beyond what `Connection.backup` reads. SE3 proves prod's bytes
  unchanged.
- The env fail-closed law (`env_fail_closed.py`, `env_guard.py`): no
  `os.getenv` default, the final raise keeps « Refusing to start ».

## Decision rights

STOP: an anchor above does not hold; `env_fail_closed.py` or
`env_guard.py` goes red and the fix would need changing that check;
`home_page.py` goes red; making the sandbox resolve requires touching the
engine's listeners or WAL posture.
ADAPT: `scripts/cockpit.py`'s print lines differ in wording from R-05 ->
keep theirs, add the sandbox line after the URL line, report.
`docs/launch-procedure.md` has no « ## Test » heading -> put « ## Sandbox
» last, report. A check's temp prod file needs `PRAGMA journal_mode=WAL`
to exercise the backup on a WAL source -> add it, report.
REPORT-ONLY: other `prod|test` mentions in docs outside CLAUDE.md and
launch-procedure.md.

> Any finding not listed above that touches neither a CLAUDE.md invariant nor a
> `danger_class` of this ticket: resolve it by the most conservative option
> available, proceed, and report it. Any finding that touches an invariant or a
> `danger_class` is a STOP, whether or not it is listed.

## Done means

- [ ] `python tooling/verify/checks/sandbox_env.py` -> PASS; each of SE1
      to SE5 proven by a named mutation, then reverted: (SE1) move the
      sandbox refusal after the explicit-URL return; (SE2) change
      `"sandbox"` to `"sandbox "` in `IS_SANDBOX`; (SE3) swap the backup's direction
      (`target.backup(source)`): prod's bytes change; (SE4) set `SANDBOX_PORT = 8001`; (SE5)
      delete the `urlopen` call.
- [ ] `env_fail_closed.py`, `env_guard.py`, `home_page.py`,
      `claude_md_contract.py`, `file_map.py` -> PASS.
- [ ] Live, on Nia's machine, terminal with `WORLD_ENGINE_ENV=sandbox`:
      `python scripts/cockpit.py` before any copy prints « Le bac à sable
      n'existe pas encore … » and exits 1; `python scripts/sandbox_copy.py`
      asks « OUI », copies, prints the world count; `python
      scripts/cockpit.py --ouvrir` opens http://127.0.0.1:8002 on Nia's
      worlds; with it running, `sandbox_copy.py` refuses; prod still opens
      on 8000 in another terminal.
- [ ] `/review-step` then `/close-step` (no schema change).

## Docs to update

- `docs/launch-procedure.md` (Scope IN 6), CLAUDE.md (Scope IN 7),
  `FILE_MAP.md` (Scope IN 8).
- `ARCHITECTURE_DECISIONS.md`: not in this brief (D writes the ticket's
  record).
- Schema changelog: none (no schema change).

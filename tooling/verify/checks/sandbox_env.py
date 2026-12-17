"""G1 check for TICKET-0132 (BRIEF-0132-A) -- the sandbox environment resolves its own file, never combines with an explicit URL, and its copy replaces the sandbox file with prod's.

SE1 -- the resolver, in process, on a fresh temp DB (`WORLD_ENGINE_DATABASE_URL`
   to a temp file, `WORLD_ENGINE_ENV` `test`, before any import):
   `db.IS_SANDBOX` is False. Then, `os.environ` patched and restored in
   `finally`, `db._resolve_database_url()`: env `sandbox` + URL set ->
   `RuntimeError` holding « never combines » and « Refusing to start »; env
   `sandbox`, URL removed -> a string ending with
   `sandbox/world_engine_sandbox.db` (separators normalized to `/`),
   different from the `prod` and `test` answers; env `prod` / `test`, URL
   removed -> the `_PROD_DB_PATH` / `_TEST_DB_PATH` URLs; env `bogus`, URL
   removed -> `RuntimeError` holding « Refusing to start ».
SE2 -- AST of `db.py`: a module-level assignment to `IS_SANDBOX` whose value
   compares `os.getenv("WORLD_ENGINE_ENV")` `==` `"sandbox"`; inside
   `_resolve_database_url`, an `If` whose test names `"sandbox"` and holds a
   `Raise` comes BEFORE the `Return` of the explicit URL.
SE3 -- `sandbox.copy_prod_into_sandbox`, on temp files: a prod file with a
   `world` table of two rows and a sandbox file with a `world` table of one
   other row -> `{"worlds": 2}`, the sandbox reads the two prod rows only,
   the prod file's bytes unchanged (hash before and after); a missing prod
   and a 0-byte prod -> `SandboxCopyRefused` holding « introuvable »; the
   same path twice -> « même fichier »; the sandbox's parent directory
   missing -> created.
SE4 -- `missing_copy_message`: a missing file and a 0-byte file -> the
   message; a non-empty file -> None. `cockpit_port(True) == 8002`,
   `cockpit_port(False) == 8000`, and 8002 differs from every `port` of
   `.claude/launch.json`'s configurations (zero ports read is a FAILURE).
SE5 -- static. `scripts/sandbox_copy.py`: a top-level
   `os.environ["WORLD_ENGINE_ENV"] = "sandbox"` before the first
   `world_engine` import; a call to `copy_prod_into_sandbox`; in `main`, a
   call to `urlopen` whose URL is built with `SANDBOX_PORT`, before the
   `copy_prod_into_sandbox` call; the strings `"OUI"` and `"--oui"`.
   `scripts/cockpit.py`: `PORT` is assigned `cockpit_port(IS_SANDBOX)`;
   `missing_copy_message(` is called before `uvicorn.run(`.

Fail-closed: a missing file, a parse error or a rule that collected nothing
is a FAILURE. Never Nia's DB: every file is a temp file.
"""
from __future__ import annotations

import ast
import hashlib
import json
import os
import pathlib
import sqlite3
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[3]
SRC = ROOT / "src"
DB_PY = SRC / "world_engine" / "db.py"
COPY_PY = ROOT / "scripts" / "sandbox_copy.py"
COCKPIT_PY = ROOT / "scripts" / "cockpit.py"
LAUNCH_JSON = ROOT / ".claude" / "launch.json"

FAILURES: list[str] = []


def fail(msg: str) -> None:
    FAILURES.append(msg)


def _fresh_db_module():
    tmp_dir = tempfile.mkdtemp()
    os.environ["WORLD_ENGINE_DATABASE_URL"] = f"sqlite:///{pathlib.Path(tmp_dir) / 'check.db'}"
    os.environ["WORLD_ENGINE_ENV"] = "test"
    sys.path.insert(0, str(SRC))
    for name in list(sys.modules):
        if name == "world_engine" or name.startswith("world_engine."):
            del sys.modules[name]
    from world_engine import db

    return db


def _parse(path: pathlib.Path):
    if not path.is_file():
        fail(f"{path.relative_to(ROOT)} is missing")
        return None
    try:
        return ast.parse(path.read_text(encoding="utf-8"))
    except SyntaxError as exc:
        fail(f"{path.relative_to(ROOT)} does not parse: {exc}")
        return None


# --- SE1 -----------------------------------------------------------------------

def _resolve(db, env, url):
    saved = {k: os.environ.get(k) for k in ("WORLD_ENGINE_ENV", "WORLD_ENGINE_DATABASE_URL")}
    try:
        for key, value in (("WORLD_ENGINE_ENV", env), ("WORLD_ENGINE_DATABASE_URL", url)):
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        try:
            return db._resolve_database_url(), None
        except RuntimeError as exc:
            return None, str(exc)
    finally:
        for key, value in saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def check_se1(db) -> None:
    if db.IS_SANDBOX is not False:
        fail(f"SE1: db.IS_SANDBOX is {db.IS_SANDBOX!r} in a test fixture, expected False")

    url, err = _resolve(db, "sandbox", "sqlite:///elsewhere.db")
    if err is None or "never combines" not in err or "Refusing to start" not in err:
        fail(f"SE1: sandbox + explicit URL -> {url!r} / {err!r}, expected the refusal")

    sandbox_url, err = _resolve(db, "sandbox", None)
    prod_url, perr = _resolve(db, "prod", None)
    test_url, terr = _resolve(db, "test", None)
    if sandbox_url is None or not sandbox_url.replace("\\", "/").endswith(
        "sandbox/world_engine_sandbox.db"
    ):
        fail(f"SE1: sandbox resolves to {sandbox_url!r} / {err!r}")
    if prod_url != f"sqlite:///{db._PROD_DB_PATH}":
        fail(f"SE1: prod resolves to {prod_url!r} / {perr!r}")
    if test_url != f"sqlite:///{db._TEST_DB_PATH}":
        fail(f"SE1: test resolves to {test_url!r} / {terr!r}")
    if sandbox_url is not None and sandbox_url in (prod_url, test_url):
        fail("SE1: the sandbox URL equals the prod or test URL")

    url, err = _resolve(db, "bogus", None)
    if err is None or "Refusing to start" not in err:
        fail(f"SE1: env bogus -> {url!r} / {err!r}, expected « Refusing to start »")


# --- SE2 -----------------------------------------------------------------------

def _is_getenv_env(node) -> bool:
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "getenv"
        and isinstance(node.func.value, ast.Name)
        and node.func.value.id == "os"
        and len(node.args) == 1
        and isinstance(node.args[0], ast.Constant)
        and node.args[0].value == "WORLD_ENGINE_ENV"
    )


def check_se2() -> None:
    tree = _parse(DB_PY)
    if tree is None:
        return
    found_flag = False
    for stmt in tree.body:
        target, value = None, None
        if isinstance(stmt, ast.AnnAssign):
            target, value = stmt.target, stmt.value
        elif isinstance(stmt, ast.Assign) and len(stmt.targets) == 1:
            target, value = stmt.targets[0], stmt.value
        if not (isinstance(target, ast.Name) and target.id == "IS_SANDBOX"):
            continue
        if (
            isinstance(value, ast.Compare)
            and _is_getenv_env(value.left)
            and len(value.ops) == 1
            and isinstance(value.ops[0], ast.Eq)
            and isinstance(value.comparators[0], ast.Constant)
            and value.comparators[0].value == "sandbox"
        ):
            found_flag = True
    if not found_flag:
        fail('SE2: no module-level IS_SANDBOX = os.getenv("WORLD_ENGINE_ENV") == "sandbox"')

    resolver = next(
        (n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_resolve_database_url"),
        None,
    )
    if resolver is None:
        fail("SE2: _resolve_database_url not found in db.py")
        return
    refusal_line, explicit_line = None, None
    for stmt in resolver.body:
        if not isinstance(stmt, ast.If):
            continue
        names_sandbox = any(
            isinstance(n, ast.Constant) and n.value == "sandbox" for n in ast.walk(stmt.test)
        )
        if names_sandbox and any(isinstance(n, ast.Raise) for n in stmt.body) and refusal_line is None:
            refusal_line = stmt.lineno
        for n in stmt.body:
            if (
                isinstance(n, ast.Return)
                and isinstance(n.value, ast.Name)
                and n.value.id == "explicit_url"
                and explicit_line is None
            ):
                explicit_line = n.lineno
    if refusal_line is None:
        fail("SE2: no If naming \"sandbox\" holding a Raise in _resolve_database_url")
    if explicit_line is None:
        fail("SE2: no `return explicit_url` in _resolve_database_url")
    if refusal_line is not None and explicit_line is not None and refusal_line >= explicit_line:
        fail("SE2: the sandbox refusal comes after the explicit-URL return")


# --- SE3 -----------------------------------------------------------------------

def _hash(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _world_file(path: pathlib.Path, names: list[str]) -> None:
    con = sqlite3.connect(str(path))
    try:
        con.execute("CREATE TABLE world (id TEXT PRIMARY KEY, name TEXT)")
        con.executemany("INSERT INTO world VALUES (?, ?)", [(n, n) for n in names])
        con.commit()
    finally:
        con.close()


def check_se3(sandbox) -> None:
    tmp = pathlib.Path(tempfile.mkdtemp())
    prod = tmp / "prod.db"
    box = tmp / "box" / "sandbox.db"
    box.parent.mkdir()
    _world_file(prod, ["Verkhaal", "Suivi"])
    _world_file(box, ["Ancien"])
    before = _hash(prod)
    try:
        result = sandbox.copy_prod_into_sandbox(prod, box)
    except Exception as exc:  # noqa: BLE001 -- reported as a failure
        fail(f"SE3: the copy raised {exc!r}")
        result = None
    if result != {"worlds": 2}:
        fail(f"SE3: the copy returned {result!r}, expected {{'worlds': 2}}")
    con = sqlite3.connect(str(box))
    try:
        rows = sorted(r[0] for r in con.execute("SELECT id FROM world"))
    finally:
        con.close()
    if rows != ["Suivi", "Verkhaal"]:
        fail(f"SE3: the sandbox reads {rows!r}, expected prod's two rows only")
    if _hash(prod) != before:
        fail("SE3: prod's bytes changed during the copy")

    def refused(prod_path, box_path, needle, label):
        try:
            sandbox.copy_prod_into_sandbox(prod_path, box_path)
        except sandbox.SandboxCopyRefused as exc:
            if needle not in str(exc):
                fail(f"SE3: {label} refused with {exc!s}, expected « {needle} »")
            return
        except Exception as exc:  # noqa: BLE001
            fail(f"SE3: {label} raised {exc!r}, expected SandboxCopyRefused")
            return
        fail(f"SE3: {label} was not refused")

    refused(tmp / "absent.db", tmp / "x.db", "introuvable", "a missing prod")
    empty = tmp / "empty.db"
    empty.write_bytes(b"")
    refused(empty, tmp / "y.db", "introuvable", "a 0-byte prod")
    refused(prod, prod, "même fichier", "the same path twice")

    nested = tmp / "new" / "deeper" / "sandbox.db"
    try:
        sandbox.copy_prod_into_sandbox(prod, nested)
    except Exception as exc:  # noqa: BLE001
        fail(f"SE3: a missing sandbox parent raised {exc!r}")
    if not nested.is_file():
        fail("SE3: the sandbox's missing parent directory was not created")


# --- SE4 -----------------------------------------------------------------------

def check_se4(sandbox) -> None:
    tmp = pathlib.Path(tempfile.mkdtemp())
    empty = tmp / "empty.db"
    empty.write_bytes(b"")
    full = tmp / "full.db"
    full.write_bytes(b"x")
    if not sandbox.missing_copy_message(tmp / "absent.db"):
        fail("SE4: a missing sandbox file gives no message")
    if not sandbox.missing_copy_message(empty):
        fail("SE4: a 0-byte sandbox file gives no message")
    if sandbox.missing_copy_message(full) is not None:
        fail("SE4: a non-empty sandbox file still gives a message")
    if sandbox.cockpit_port(True) != 8002:
        fail(f"SE4: cockpit_port(True) is {sandbox.cockpit_port(True)}, expected 8002")
    if sandbox.cockpit_port(False) != 8000:
        fail(f"SE4: cockpit_port(False) is {sandbox.cockpit_port(False)}, expected 8000")

    if not LAUNCH_JSON.is_file():
        fail(".claude/launch.json is missing")
        return
    try:
        configs = json.loads(LAUNCH_JSON.read_text(encoding="utf-8")).get("configurations", [])
    except (ValueError, AttributeError) as exc:
        fail(f"SE4: .claude/launch.json does not read: {exc}")
        return
    ports = [c["port"] for c in configs if isinstance(c, dict) and "port" in c]
    if not ports:
        fail("SE4: no port read from .claude/launch.json")
    if sandbox.cockpit_port(True) in ports:
        fail(f"SE4: the sandbox port is one of launch.json's ports {ports}")


# --- SE5 -----------------------------------------------------------------------

def _call_name(node) -> str | None:
    if not isinstance(node, ast.Call):
        return None
    if isinstance(node.func, ast.Name):
        return node.func.id
    if isinstance(node.func, ast.Attribute):
        return node.func.attr
    return None


def _names_world_engine(stmt) -> bool:
    if isinstance(stmt, ast.ImportFrom):
        return (stmt.module or "").split(".")[0] == "world_engine"
    if isinstance(stmt, ast.Import):
        return any(a.name.split(".")[0] == "world_engine" for a in stmt.names)
    return False


def _sets_sandbox_env(stmt) -> bool:
    if not (isinstance(stmt, ast.Assign) and len(stmt.targets) == 1):
        return False
    t = stmt.targets[0]
    return (
        isinstance(t, ast.Subscript)
        and isinstance(t.value, ast.Attribute)
        and t.value.attr == "environ"
        and isinstance(t.slice, ast.Constant)
        and t.slice.value == "WORLD_ENGINE_ENV"
        and isinstance(stmt.value, ast.Constant)
        and stmt.value.value == "sandbox"
    )


def check_se5() -> None:
    tree = _parse(COPY_PY)
    if tree is not None:
        env_line, import_line = None, None
        for stmt in tree.body:
            if env_line is None and _sets_sandbox_env(stmt):
                env_line = stmt.lineno
            if import_line is None and _names_world_engine(stmt):
                import_line = stmt.lineno
        if import_line is None:
            fail("SE5: sandbox_copy.py imports nothing from world_engine")
        if env_line is None or (import_line is not None and env_line > import_line):
            fail('SE5: sandbox_copy.py does not set os.environ["WORLD_ENGINE_ENV"] = "sandbox" '
                 "before its first world_engine import")
        copy_calls = [n for n in ast.walk(tree) if _call_name(n) == "copy_prod_into_sandbox"]
        if not copy_calls:
            fail("SE5: sandbox_copy.py never calls copy_prod_into_sandbox")
        main = next(
            (n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "main"), None
        )
        if main is None:
            fail("SE5: sandbox_copy.py has no main()")
        else:
            main_copy = [n.lineno for n in ast.walk(main) if _call_name(n) == "copy_prod_into_sandbox"]
            pings = [
                n.lineno for n in ast.walk(main)
                if _call_name(n) == "urlopen" and n.args and any(
                    isinstance(x, ast.Name) and x.id == "SANDBOX_PORT" for x in ast.walk(n.args[0])
                )
            ]
            if not pings:
                fail("SE5: main() holds no urlopen built with SANDBOX_PORT")
            if not main_copy:
                fail("SE5: main() never calls copy_prod_into_sandbox")
            if pings and main_copy and min(pings) >= min(main_copy):
                fail("SE5: the sandbox-port ping comes after the copy in main()")
        consts = {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant)}
        for needed in ("OUI", "--oui"):
            if needed not in consts:
                fail(f'SE5: sandbox_copy.py holds no "{needed}"')

    tree = _parse(COCKPIT_PY)
    if tree is not None:
        port_ok = any(
            isinstance(s, ast.Assign)
            and any(isinstance(t, ast.Name) and t.id == "PORT" for t in s.targets)
            and _call_name(s.value) == "cockpit_port"
            and len(s.value.args) == 1
            and isinstance(s.value.args[0], ast.Name)
            and s.value.args[0].id == "IS_SANDBOX"
            for s in tree.body
        )
        if not port_ok:
            fail("SE5: cockpit.py does not assign PORT = cockpit_port(IS_SANDBOX)")
        missing = [n.lineno for n in ast.walk(tree) if _call_name(n) == "missing_copy_message"]
        runs = [
            n.lineno for n in ast.walk(tree)
            if _call_name(n) == "run"
            and isinstance(n.func, ast.Attribute)
            and isinstance(n.func.value, ast.Name)
            and n.func.value.id == "uvicorn"
        ]
        if not missing:
            fail("SE5: cockpit.py never calls missing_copy_message(")
        if not runs:
            fail("SE5: cockpit.py never calls uvicorn.run(")
        if missing and runs and min(missing) >= min(runs):
            fail("SE5: missing_copy_message( comes after uvicorn.run( in cockpit.py")


def main() -> None:
    try:
        db = _fresh_db_module()
        from world_engine import sandbox
    except Exception as exc:  # noqa: BLE001 -- an import failure is a FAILURE
        fail(f"import failed: {exc!r}")
        db = sandbox = None
    if db is not None:
        check_se1(db)
        check_se3(sandbox)
        check_se4(sandbox)
    check_se2()
    check_se5()

    if FAILURES:
        for msg in FAILURES:
            print(f"FAIL: {msg}")
        sys.exit(1)
    print("PASS: sandbox_env -- the sandbox resolves its own file, refuses an explicit URL, "
          "and its copy replaces the sandbox with prod's bytes untouched")
    sys.exit(0)


if __name__ == "__main__":
    main()

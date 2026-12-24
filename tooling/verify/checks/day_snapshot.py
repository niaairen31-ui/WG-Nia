"""G1 check for TICKET-0134 (BRIEF-0134-A) -- the sandbox's database is copied before each stage of a day and can be put back, in the sandbox only (INV-75).

DS1 -- the refusal. Outside the sandbox `take`, `restore` and `drop_all`
   raise `SandboxOnly` and write nothing; each starts with
   `require_sandbox()` (AST).
DS2 -- the copy and the way back, with the engine open: a row added, a row
   changed and a table created after `take` are undone by `restore`; the
   file stays in WAL and passes `integrity_check`; a session opened after
   it reads the old state; a `journal.db` beside it is byte for byte the
   same.
DS3 -- a busy database: with a write transaction left open, `restore`
   raises `RestoreFailed` within its timeout and the live row stays.
DS4 -- what is kept: a second `take` of a stage replaces the first;
   `latest` gives the newest; the files of a published, an abandoned and an
   unknown day go, those of an open day stay; `drop_all` empties.
DS5 -- `other_days_moved`: False at once and when the day itself moves; True
   when another is declared, published or changes status. `schema_moved`:
   True once `schema_meta` differs.
DS6 -- the worker. In the sandbox `run_day` takes `plan` before the plan
   stub and `resolve` before the resolve stub, each holding the state
   before its stage; a `resolving` day takes `resolve` alone; a `take` that
   raises fails no day; outside the sandbox none is taken.
   `no_day_running` raises `DayRunning` while the worker's lock is held,
   and `_loop` runs a day only under it (AST).
DS7 -- (AST) under `src/`, only `cockpit/desk_replay.py` may import
   `restore`; `sandbox_copy.py` calls `drop_all(`.

Fresh temp databases; the worker thread is never started; no Ollama.
"""
from __future__ import annotations

import ast
import os
import pathlib
import sqlite3
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parents[3]
PKG = ROOT / "src" / "world_engine"
TMP = pathlib.Path(tempfile.mkdtemp())
os.environ["WORLD_ENGINE_DATABASE_URL"] = f"sqlite:///{TMP / 'check.db'}"
os.environ["WORLD_ENGINE_ENV"] = "test"
sys.path.insert(0, str(ROOT / "src"))

FAILURES: list[str] = []


def fail(msg: str) -> None:
    FAILURES.append(msg)


def _body(func: ast.FunctionDef) -> list[ast.stmt]:
    return func.body[1:] if ast.get_docstring(func) else func.body


def _day(db, world_id: str, character_id: str, status: str = "submitted") -> tuple[str, str]:
    """A day through the sanctioned writers: (batch id, pass_play id)."""
    from world_engine.cockpit.routes.day import _get_or_open_session
    from world_engine.writes import write_batch, write_pass_play

    session = _get_or_open_session(world_id, db)
    batch = write_batch(db, session_id=session.id, changed_by="creator")
    db.add(batch)
    db.flush()
    row = write_pass_play(db, batch_id=batch.id, session_id=session.id, character_id=character_id, declared_action="d")
    row.status = status
    db.add(row)
    db.commit()
    return batch.id, row.id


def fixture(db) -> dict:
    from world_engine.models import Character, Entity, World

    world = World(name="Aestia", is_active=True)
    db.add(world)
    db.flush()
    ids = {"world": world.id}
    for key in ("ana", "bea"):
        entity = Entity(world_id=world.id, type="character", name=key)
        db.add(entity)
        db.flush()
        db.add(Character(id=entity.id, world_id=world.id, character_type="player"))
        ids[key] = entity.id
    db.commit()
    return ids


def rule_ds1(dbmod, snap) -> None:
    from world_engine.sandbox import SandboxOnly

    dbmod.IS_SANDBOX = False
    ghost = snap.Snapshot("b", "plan", None, TMP / "ghost.db")
    for name, call in (("take", lambda: snap.take("b", "plan")), ("restore", lambda: snap.restore(ghost)),
                       ("drop_all", snap.drop_all)):
        try:
            call()
            fail(f"DS1: {name} runs outside the sandbox")
        except SandboxOnly:
            pass
    if snap.snapshot_dir().exists():
        fail("DS1: a refused take made a directory")
    dbmod.IS_SANDBOX = True
    tree = ast.parse((PKG / "day_snapshot.py").read_text(encoding="utf-8"))
    functions = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
    for name in ("take", "restore", "drop_all"):
        if ast.unparse(_body(functions[name])[0]) != "require_sandbox()":
            fail(f"DS1: {name} does not start with require_sandbox()")


def rule_ds2(engine, snap, ids) -> None:
    from sqlalchemy import text
    from sqlmodel import Session, select

    from world_engine.models import Entity, World

    journal = TMP / "journal.db"
    journal.write_bytes(b"the desk's own")
    with Session(engine) as db:
        batch, _ = _day(db, ids["world"], ids["ana"])
        ids["open"] = batch
    made = snap.take(batch, "plan")
    with Session(engine) as db:
        db.get(World, ids["world"]).name = "Autre"
        db.add(Entity(world_id=ids["world"], type="item", name="Née après"))
        db.exec(text("CREATE TABLE born_after (id TEXT)"))
        db.commit()
    snap.restore(made)
    with Session(engine) as db:
        names = [e.name for e in db.exec(select(Entity)).all()]
        tables = db.exec(text("SELECT count(*) FROM sqlite_master WHERE name = 'born_after'")).one()[0]
        mode, sound = db.exec(text("PRAGMA journal_mode")).one()[0], db.exec(text("PRAGMA integrity_check")).one()[0]
        if db.get(World, ids["world"]).name != "Aestia" or "Née après" in names or tables or (mode, sound) != ("wal", "ok"):
            fail(f"DS2: after restore: {names}, {tables} table(s) born after, {mode}, {sound}")
    if journal.read_bytes() != b"the desk's own":
        fail("DS2: the journal's file changed")
    journal.unlink()


def rule_ds3(engine, snap, ids) -> None:
    from sqlmodel import Session

    from world_engine.models import World

    made = snap.latest(ids["open"], "plan")
    saved, snap.RESTORE_TIMEOUT_SECONDS = snap.RESTORE_TIMEOUT_SECONDS, 0.5
    try:
        with Session(engine) as db:
            db.get(World, ids["world"]).name = "En cours"
            db.flush()
            start = time.monotonic()
            try:
                snap.restore(made)
                fail("DS3: a busy database was restored")
            except snap.RestoreFailed:
                pass
            if time.monotonic() - start > 4:
                fail("DS3: a busy database is waited for past the timeout")
            db.commit()
        with Session(engine) as db:
            if db.get(World, ids["world"]).name != "En cours":
                fail("DS3: the failed restore changed the database")
            db.get(World, ids["world"]).name = "Aestia"
            db.commit()
    finally:
        snap.RESTORE_TIMEOUT_SECONDS = saved


def rule_ds4(engine, snap, ids) -> None:
    from datetime import UTC, datetime

    from sqlmodel import Session

    from world_engine.models import PassPlay

    first = snap.latest(ids["open"], "plan")
    second = snap.take(ids["open"], "plan")
    if first.path.exists() or snap.latest(ids["open"], "plan") != second or second.taken_at <= first.taken_at:
        fail("DS4: a second take did not replace the first")
    with Session(engine) as db:
        published, one = _day(db, ids["world"], ids["bea"], "resolved")
        given_up, two = _day(db, ids["world"], ids["bea"])
    for batch in (published, given_up, "unknown"):
        snap.take(batch, "resolve")
    with Session(engine) as db:
        db.get(PassPlay, one).published_at = datetime.now(UTC)
        db.get(PassPlay, two).status = "abandoned"
        db.commit()
    snap.take(ids["open"], "resolve")
    kept = sorted((s.batch_id, s.stage) for s in snap._all())
    if kept != [(ids["open"], "plan"), (ids["open"], "resolve")]:
        fail(f"DS4: kept {kept}")
    if snap.drop_all() != 2 or snap._all():
        fail("DS4: drop_all left something")


def rule_ds5(engine, snap, ids) -> None:
    from datetime import UTC, datetime

    from sqlalchemy import text
    from sqlmodel import Session

    from world_engine.models import PassPlay

    with Session(engine) as db:
        _, mine = _day(db, ids["world"], ids["ana"])
        batch = db.get(PassPlay, mine).batch_id
        _, other = _day(db, ids["world"], ids["bea"], "resolved")
    made = snap.take(batch, "plan")
    with Session(engine) as db:
        db.get(PassPlay, mine).status = "resolved"
        db.commit()
    if snap.other_days_moved(made):
        fail("DS5: the day's own move counts as another's")
    with Session(engine) as db:
        db.get(PassPlay, other).published_at = datetime.now(UTC)
        db.commit()
    if not snap.other_days_moved(made):
        fail("DS5: another day's publication is not seen")
    made = snap.take(batch, "plan")
    with Session(engine) as db:
        _day(db, ids["world"], ids["bea"])
    if not snap.other_days_moved(made):
        fail("DS5: another day's declaration is not seen")
    if snap.schema_moved(made):
        fail("DS5: the schema moved by itself")
    with Session(engine) as db:
        columns = [r[1] for r in db.exec(text("PRAGMA table_info(schema_meta)")).all()]
        from world_engine.models import SchemaMeta
        db.add(SchemaMeta(static_version="v9.99"))
        db.commit()
    if not columns or not snap.schema_moved(made):
        fail("DS5: a schema change is not seen")


def rule_ds6(engine, dbmod, snap, ids) -> None:
    from sqlmodel import Session, select

    from world_engine.cockpit import day_runner, day_sandbox
    from world_engine.cockpit.routes import day as day_route
    from world_engine.models import PassPlay

    seen: list[tuple[str, str]] = []

    def stub(name: str, status: str):
        def run(batch_id, db, *_a, **_k):
            made = snap.latest(batch_id, name)
            held = snap._rows(made.path, "SELECT status FROM pass_play WHERE batch_id = ?", batch_id) if made else []
            seen.append((name, held[0][0] if held else "aucun"))
            row = db.exec(select(PassPlay).where(PassPlay.batch_id == batch_id)).one()
            row.status = status
            db.add(row)
            db.commit()
        return run

    def run(status: str, sandbox: bool) -> tuple[list, str]:
        seen.clear()
        with Session(engine) as db:
            batch, _ = _day(db, ids["world"], ids["ana"], status)
        dbmod.IS_SANDBOX = sandbox
        failed = day_runner.run_day(batch)
        dbmod.IS_SANDBOX = True
        return list(seen), failed

    saved = day_route.plan_day, day_route.resolve_day, day_sandbox.auto_apply_day, snap.take
    day_route.plan_day, day_route.resolve_day = stub("plan", "resolving"), stub("resolve", "resolved")
    day_sandbox.auto_apply_day = lambda *_a: {}
    try:
        for status, sandbox, want in (
            ("submitted", True, [("plan", "submitted"), ("resolve", "resolving")]),
            ("resolving", True, [("resolve", "resolving")]),
            ("submitted", False, [("plan", "aucun"), ("resolve", "aucun")]),
        ):
            got = run(status, sandbox)
            if got != (want, None):
                fail(f"DS6: a {status} day, sandbox {sandbox} -> {got}")

        def broken(*_a):
            raise OSError("disque plein")

        snap.take = broken
        if run("submitted", True)[1] is not None or len(seen) != 2:
            fail("DS6: a failed snapshot fails the day")
    finally:
        day_route.plan_day, day_route.resolve_day, day_sandbox.auto_apply_day, snap.take = saved

    with day_runner.no_day_running():
        try:
            with day_runner.no_day_running():
                fail("DS6: the worker's lock is taken twice")
        except day_runner.DayRunning:
            pass
    with day_runner.no_day_running():
        pass
    tree = ast.parse((PKG / "cockpit" / "day_runner.py").read_text(encoding="utf-8"))
    loop = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_loop")
    held = [w for w in ast.walk(loop) if isinstance(w, ast.With) and ast.unparse(w.items[0]) == "_RUN_LOCK"
            and "run_day(batch_id)" in ast.unparse(w)]
    if len(held) != 1 or ast.unparse(loop).count("run_day(") != 1:
        fail("DS6: _loop runs a day outside the lock")


def rule_ds7() -> None:
    files, users = 0, set()
    for path in sorted(PKG.rglob("*.py")):
        files += 1
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom) and (node.module or "").endswith("day_snapshot") \
                    and any(a.name in ("restore", "*") for a in node.names):
                users.add(path.relative_to(PKG).as_posix())
            if isinstance(node, ast.Attribute) and node.attr == "restore" and "snap" in ast.unparse(node.value):
                users.add(path.relative_to(PKG).as_posix())
    if not files or users - {"cockpit/desk_replay.py"}:
        fail(f"DS7: restore is reached from {sorted(users)}")
    if "    drop_all()" not in (ROOT / "scripts" / "sandbox_copy.py").read_text(encoding="utf-8"):
        fail("DS7: « Recopier » keeps the old snapshots")


def main() -> None:
    try:
        from sqlmodel import Session, SQLModel

        import world_engine.models  # noqa: F401 -- registers every table
        from world_engine import day_snapshot as snap
        from world_engine import db as dbmod
        from world_engine.db import engine

        SQLModel.metadata.create_all(engine)
        with Session(engine) as db:
            ids = fixture(db)
        for rule, args in ((rule_ds1, (dbmod, snap)), (rule_ds2, (engine, snap, ids)), (rule_ds3, (engine, snap, ids)),
                           (rule_ds4, (engine, snap, ids)), (rule_ds5, (engine, snap, ids)),
                           (rule_ds6, (engine, dbmod, snap, ids)), (rule_ds7, ())):
            try:
                rule(*args)
            except Exception as exc:  # noqa: BLE001 -- a crash is a FAILURE
                fail(f"{rule.__name__} crashed: {exc!r}")
    except Exception as exc:  # noqa: BLE001
        fail(f"setup crashed: {exc!r}")
    if FAILURES:
        for msg in FAILURES:
            print(f"FAIL: {msg}")
        sys.exit(1)
    print("PASS: day_snapshot -- DS1-DS7: a copy before each stage, put back whole, in the sandbox only")


if __name__ == "__main__":
    main()

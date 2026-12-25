"""G1 check for TICKET-0135 (BRIEF-0135-A, BRIEF-0135-B) -- in one click prod takes a whole world as the sandbox holds it, or nothing changes (INV-76).

Two real files under a temp home, `db._PROD_DB_PATH` and `db._SANDBOX_DB_PATH`
pointed at them, `world_cascade.py`'s fixture (a row in every table of a
world) in both; the route is called through `TestClient(app)`.

WS1 -- whole. The tables carried are the cascade's, plus `world`. After an
   update every one of them holds in prod, for that world, the very rows of
   the sandbox (added, changed and deleted ones), and prod's digest is the
   sandbox's; the world stays active in prod whatever it is in the sandbox;
   a player born in the sandbox comes with his draft; the other world,
   `prompt_template`, the prod-only user and the sandbox's file are as they
   were; `foreign_key_check` is empty. A second click changes nothing and
   takes no backup.
WS2 -- refused, prod's rows, digests and backups unchanged: a sandbox day
   computing, to read, or failed (an abandoned one passes; WS1's are published); a
   world of its own types, on either side; a schema that differs; no
   sandbox; a world the sandbox lacks; a day running in prod; a sandbox row
   whose foreign key leads nowhere; a failed backup; a database held by
   another writer; a cockpit that is not prod.
WS3 -- asked. A prod world changed since both sides were equal answers
   `ask`, changing nothing; `even_if_moved` then replaces it. The active
   character chosen in prod is no change. Without a digest, it asks too.
WS4 -- the copy of prod is taken before the first write, holds prod as it
   was, sits in a folder `scripts/backup.py` does not prune, and five are
   kept.
WS5 -- one door (AST). `replace_world` is called by `cockpit/world_sync.py`
   alone; `update_world` starts with `_require_prod()` and is called by its
   route alone; no `commit(` comes before `take_backup(` in `_replace`.
WS6 -- « Recopier ». `remember_copy` makes every world equal, and
   `ahead_in_sandbox` then names only the one that moved; `sandbox_copy.py`
   warns before it asks and remembers after it copies.
WS7 -- the way back. `scripts/world_sync_undo.py`, run for real on a temp
   home: without « OUI » nothing moves; with it, prod is as before.
"""
from __future__ import annotations

import ast
import os
import pathlib
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from contextlib import closing

ROOT = pathlib.Path(__file__).resolve().parents[3]
PKG = ROOT / "src" / "world_engine"
HOME = pathlib.Path(tempfile.mkdtemp()) / ".world_engine"
PROD, SANDBOX = HOME / "world_engine.db", HOME / "sandbox" / "world_engine_sandbox.db"
SANDBOX.parent.mkdir(parents=True)
os.environ["WORLD_ENGINE_DATABASE_URL"] = f"sqlite:///{PROD}"
os.environ["WORLD_ENGINE_ENV"] = "test"
sys.path[:0] = [str(ROOT / "src"), str(pathlib.Path(__file__).resolve().parent)]

FAILURES: list[str] = []
ROUTE = "/api/monde/mettre-a-jour"


def fail(msg: str) -> None:
    FAILURES.append(msg)


def sql(path: pathlib.Path, *statements: str) -> None:
    with closing(sqlite3.connect(path)) as con, con:
        for statement in statements:
            con.execute(statement)


def world(path: pathlib.Path, world_id: str = "w") -> dict:
    from world_engine.world_sync import read_world

    with closing(sqlite3.connect(path)) as con:
        return {part.table: (part.columns, part.rows) for part in read_world(con, world_id)}


def hashed(path: pathlib.Path, world_id: str = "w") -> str:
    from world_engine.world_sync import digest, read_world

    with closing(sqlite3.connect(path)) as con:
        return digest(read_world(con, world_id))


def everything(path: pathlib.Path) -> str:
    with closing(sqlite3.connect(path)) as con:
        return "\n".join(con.iterdump())


def recopy() -> None:
    """Both sides equal, as « Recopier » leaves them."""
    from world_engine.sandbox import copy_prod_into_sandbox
    from world_engine.world_sync import remember_copy

    copy_prod_into_sandbox(PROD, SANDBOX)
    remember_copy()


def build():
    """Worlds `w` (active) and `other` in prod, days published; the client."""
    from fastapi.testclient import TestClient
    from sqlmodel import SQLModel

    import world_cascade as fixture
    import world_engine.db as dbmod
    import world_engine.models  # noqa: F401
    from world_engine.cockpit.app import app
    from world_engine.schema_version import EXPECTED_STATIC_SCHEMA_VERSION

    dbmod._PROD_DB_PATH, dbmod._SANDBOX_DB_PATH = PROD, SANDBOX
    SQLModel.metadata.create_all(dbmod.engine)
    for world_id in ("w", "other"):
        fixture._build_world(dbmod.engine, world_id)
    sql(PROD, "UPDATE world SET is_active = 1 WHERE id = 'w'",
        "UPDATE pass_play SET status = 'resolved', published_at = '2026-01-02 00:00:00'",
        f"INSERT INTO schema_meta (id, static_version) VALUES (1, '{EXPECTED_STATIC_SCHEMA_VERSION}')",
        "INSERT INTO prompt_template (id, name, usage) VALUES ('shared', 'p', 'fixture')",
        "INSERT INTO user (id, name, role) VALUES ('prod-only', 'P', 'player')")
    recopy()
    return TestClient(app, base_url="http://127.0.0.1")


def play() -> None:
    """What days in the sandbox leave: rows added, changed, removed."""
    sql(SANDBOX, "INSERT INTO entity (id, world_id, type, name) VALUES ('née', 'w', 'character', 'Née')",
        "INSERT INTO character (id, world_id, character_type) VALUES ('née', 'w', 'player')",
        "UPDATE fact SET content = 'c''est l''été' WHERE id = 'fa-w'",
        "DELETE FROM npc_price WHERE id = 'np-w'",
        "INSERT INTO user (id, name, role) VALUES ('u-née', 'Joueuse', 'player')",
        "INSERT INTO pc_draft (id, world_id, user_id, status) VALUES ('d-née', 'w', 'u-née', 'draft')",
        "UPDATE world SET is_active = 0, active_pc_id = 'née', description = 'vécu' WHERE id = 'w'",
        "UPDATE entity SET name = 'ailleurs' WHERE id = 'other-char'",
        "UPDATE prompt_template SET name = 'bac' WHERE id = 'shared'")


def click(client, **body) -> tuple[int, dict]:
    answer = client.post(ROUTE, json=body)
    return answer.status_code, answer.json()


def rule_ws1(client) -> None:
    import world_cascade as fixture
    from world_engine.world_sync import backups, world_tables
    from world_engine.writes import worlds

    named = set(worlds._DIRECT_WORLD_SCOPED_DELETES) | {c for c, _f, _p in worlds._SUBQUERY_SCOPED_DELETES}
    if set(world_tables()) != named | {"world"} or len(world_tables()) != len(named) + 1:
        fail("WS1: the tables carried are not the cascade's")
    empty = [t for t, (_c, rows) in world(PROD).items() if not rows]
    if empty or not {t for t, _r in fixture._FIXTURE} - set(world_tables()) <= set(fixture._STAGING_TABLES):
        fail(f"WS1 vacuous: no row in {empty}")
    play()
    other, sandbox = world(PROD, "other"), everything(SANDBOX)
    status, answer = click(client)
    if (status, answer) != (200, {"ok": True, "changed": True, "message": "« w » est à jour."}):
        fail(f"WS1: the update answered {status} {answer}")
    got, want = world(PROD), world(SANDBOX)
    for table in want:
        if table != "world" and got[table] != want[table]:
            fail(f"WS1: {table} differs after the update")
    if hashed(PROD) != hashed(SANDBOX):
        fail("WS1: the digests differ after the update")
    with closing(sqlite3.connect(PROD)) as con:
        row = con.execute("SELECT is_active, active_pc_id, description FROM world WHERE id = 'w'").fetchone()
        if row != (1, "née", "vécu"):
            fail(f"WS1: the world's row is {row}")
        users = {r[0] for r in con.execute("SELECT id FROM user")}
        if not {"u-née", "prod-only", "u-w", "u-other"} <= users:
            fail(f"WS1: the users are {sorted(users)}")
        if con.execute("SELECT name FROM prompt_template WHERE id = 'shared'").fetchone() != ("p",):
            fail("WS1: a shared prompt was carried")
        if con.execute("PRAGMA foreign_key_check").fetchall():
            fail("WS1: foreign keys are broken")
    if world(PROD, "other") != other:
        fail("WS1: another world changed")
    if everything(SANDBOX) != sandbox:
        fail("WS1: the sandbox's file changed")
    before, kept = everything(PROD), backups()
    if click(client) != (200, {"ok": True, "changed": False, "message": "« w » était déjà à jour."}):
        fail("WS1: a second click does not say the world was up to date")
    if everything(PROD) != before or backups() != kept:
        fail("WS1: a second click changed something")


def _refused(client, label: str, needle: str) -> None:
    from world_engine.world_sync import backups, baselines

    before = everything(PROD), baselines(), backups()
    status, answer = click(client)
    if status != 409 or needle not in str(answer.get("detail")):
        fail(f"WS2: {label} -> {status} {answer}")
    if (everything(PROD), baselines(), backups()) != before:
        fail(f"WS2: {label} changed something")


def rule_ws2(client) -> None:
    import world_engine.db as dbmod
    from world_engine import world_sync
    from world_engine.cockpit.day_runner import no_day_running

    changed = "UPDATE entity SET name = 'autre' WHERE id = 'w-char'"
    days = "UPDATE pass_play SET status = '{}', published_at = NULL WHERE id = 'pp-w'"
    own_type = ("INSERT INTO entity_type (id, world_id, name, slug, physical_table) "
                "VALUES ('et', 'w', 'Navire', 'navire', 'ext_navire')")
    cases = [("a day waiting", days.format("submitted"), "en calcul"),
             ("a day computing", days.format("resolving"), "en calcul"),
             ("a day to read", days.format("resolved"), "Satisfaite"),
             ("a failed day", days.format("flagged"), "a échoué"),
             ("a world of its own types", own_type, "Navire"),
             ("another schema", "UPDATE schema_meta SET static_version = 'v0'", "version v0"),
             ("a row that leads nowhere", "UPDATE relation SET entity_b_id = 'personne' WHERE id = 'rel-w'", "tel quel"),
             ("a world the sandbox lacks", "UPDATE world SET id = 'x' WHERE id = 'w'", "n'est pas dans")]
    for label, statement, needle in cases:
        recopy()
        sql(SANDBOX, changed, statement)
        if label == "a row that leads nowhere":  # the backup it took is rightly kept
            before = everything(PROD)
            status, answer = click(client)
            if status != 409 or needle not in answer["detail"] or everything(PROD) != before:
                fail(f"WS2: {label} -> {status} {answer}")
            continue
        _refused(client, label, needle)
    recopy()
    sql(SANDBOX, changed)
    sql(PROD, own_type)
    _refused(client, "a prod world of its own types", "Navire")
    sql(PROD, "DELETE FROM entity_type")
    with no_day_running():
        _refused(client, "a day running in prod", "en calcul")
    dbmod.IS_SANDBOX = True
    _refused(client, "the sandbox's cockpit", "depuis la prod")
    dbmod.IS_SANDBOX, dbmod._PROD_DB_PATH = False, HOME / "ailleurs.db"
    _refused(client, "a cockpit on another file", "depuis la prod")
    dbmod._PROD_DB_PATH = PROD
    real = world_sync.take_backup
    world_sync.take_backup = lambda: (_ for _ in ()).throw(OSError("disque plein"))
    _refused(client, "a failed backup", "disque plein")
    world_sync.take_backup = real
    before = hashed(PROD)
    with closing(sqlite3.connect(PROD, isolation_level=None)) as writer:
        writer.execute("BEGIN IMMEDIATE")
        status, answer = click(client)
        writer.execute("ROLLBACK")
    if status != 409 or "occupée" not in answer["detail"] or hashed(PROD) != before:
        fail(f"WS2: a busy database -> {status} {answer}")
    SANDBOX.rename(SANDBOX.with_suffix(".away"))
    _refused(client, "no sandbox", "n'existe pas encore")
    SANDBOX.with_suffix(".away").rename(SANDBOX)
    recopy()
    sql(SANDBOX, changed, days.format("abandoned"))
    if click(client)[1].get("changed") is not True:
        fail("WS2: an abandoned day does not pass")


def rule_ws3(client) -> None:
    from world_engine.world_sync import baseline_path

    recopy()
    sql(SANDBOX, "UPDATE entity SET name = 'bac' WHERE id = 'w-char'")
    sql(PROD, "UPDATE world SET active_pc_id = NULL, updated_at = '2030-01-01 00:00:00' WHERE id = 'w'")
    if click(client)[1].get("changed") is not True:
        fail("WS3: the character chosen in prod counts as a change")
    for label, prepare, needle in (
            ("a prod world changed", lambda: sql(PROD, "UPDATE entity SET name = 'main' WHERE id = 'w-loc'"), "a été modifié"),
            ("no digest", lambda: baseline_path().unlink(), "Je ne sais pas")):
        recopy()
        sql(SANDBOX, f"UPDATE entity SET name = '{label}' WHERE id = 'w-char'")
        prepare()
        before = everything(PROD)
        status, answer = click(client)
        if status != 200 or answer.get("ask") is not True or answer.get("ok") or needle not in answer["message"]:
            fail(f"WS3: {label} -> {status} {answer}")
        if everything(PROD) != before:
            fail(f"WS3: {label}: changed before she said yes")
        if click(client, even_if_moved=True)[1].get("changed") is not True or hashed(PROD) != hashed(SANDBOX):
            fail(f"WS3: {label}: her yes does not update")


def rule_ws4(client) -> None:
    from world_engine.world_sync import backup_dir, backups

    for turn in range(7):
        sql(SANDBOX, f"UPDATE entity SET name = 'tour {turn}' WHERE id = 'w-char'")
        before = everything(PROD)
        if click(client)[1].get("changed") is not True:
            fail(f"WS4: update {turn} did not pass")
        elif everything(backups()[0]) != before:
            fail("WS4: the copy is not prod as it was")
    if len(backups()) != 5 or list(backup_dir().glob("*.tmp")):
        fail(f"WS4: {len(backups())} copies kept")
    if backup_dir() != HOME / "backups" / "avant-mise-a-jour" or list((HOME / "backups").glob("world_engine_*.db")):
        fail("WS4: the copies sit where backup.py prunes")


def _calls(tree: ast.AST) -> list[str]:
    return [getattr(n.func, "id", getattr(n.func, "attr", "")) for n in ast.walk(tree) if isinstance(n, ast.Call)]


def rule_ws5() -> None:
    callers: dict[str, set[str]] = {"replace_world": set(), "update_world": set()}
    for path in PKG.rglob("*.py"):
        for name in _calls(ast.parse(path.read_text(encoding="utf-8"))):
            if name in callers:
                callers[name].add(path.relative_to(PKG).as_posix())
    if callers != {"replace_world": {"cockpit/world_sync.py"}, "update_world": {"cockpit/routes/world_sync.py"}}:
        fail(f"WS5: the callers are {callers}")
    tree = ast.parse((PKG / "cockpit" / "world_sync.py").read_text(encoding="utf-8"))
    functions = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
    if ast.unparse(functions["update_world"].body[1]) != "_require_prod()":
        fail("WS5: update_world does not start with _require_prod()")
    lines = {name: [n.lineno for n in ast.walk(functions["_replace"]) if isinstance(n, ast.Call)
                    and getattr(n.func, "id", getattr(n.func, "attr", "")) == name]
             for name in ("take_backup", "replace_world", "commit")}
    if [len(v) for v in lines.values()] != [1, 1, 1] or not lines["take_backup"] < lines["replace_world"] < lines["commit"]:
        fail(f"WS5: the order is {lines}")


def rule_ws6() -> None:
    from world_engine.world_sync import ahead_in_sandbox

    recopy()
    if ahead_in_sandbox():
        fail(f"WS6: just copied, {ahead_in_sandbox()} are ahead")
    sql(SANDBOX, "UPDATE entity SET name = 'avance' WHERE id = 'other-char'")
    if ahead_in_sandbox() != ["other"]:
        fail(f"WS6: {ahead_in_sandbox()} are ahead")
    script = (ROOT / "scripts" / "sandbox_copy.py").read_text(encoding="utf-8")
    main_ = script[script.index("def main("):]
    order = [main_.find(s) for s in ("_warn_ahead()", "input(", "copy_prod_into_sandbox(", "remember_copy()")]
    if -1 in order or order != sorted(order):
        fail(f"WS6: sandbox_copy.py warns, asks, copies, remembers at {order}")


def rule_ws7() -> None:
    script = ROOT / "scripts" / "world_sync_undo.py"
    home = pathlib.Path(tempfile.mkdtemp())
    copies = home / ".world_engine" / "backups" / "avant-mise-a-jour"
    copies.mkdir(parents=True)
    live = home / ".world_engine" / "world_engine.db"
    for name, value in (("prod.20260101T000000000000.db", "vieux"), ("prod.20260102T000000000000.db", "avant")):
        sql(copies / name, "CREATE TABLE t (v TEXT)", f"INSERT INTO t VALUES ('{value}')")
    sql(live, "CREATE TABLE t (v TEXT)", "INSERT INTO t VALUES ('après')")
    env = {**os.environ, "HOME": str(home), "USERPROFILE": str(home), "WORLD_ENGINE_ENV": "prod", "PYTHONIOENCODING": "utf-8"}
    env.pop("WORLD_ENGINE_DATABASE_URL")
    # The port of a cockpit really running on this machine must not decide the verdict.
    runner = ("import runpy, sys, urllib.request, urllib.error\n"
              "def none(*a, **k): raise urllib.error.URLError('x')\n"
              "urllib.request.urlopen = none\nsys.path[0] = ''\n"
              f"runpy.run_path({str(script)!r}, run_name='__main__')\n")

    def held() -> str:
        with closing(sqlite3.connect(live)) as con:
            return con.execute("SELECT v FROM t").fetchone()[0]

    for typed, want in (("non\n", "après"), ("OUI\n", "avant")):
        done = subprocess.run([sys.executable, "-c", runner], input=typed, env=env, capture_output=True, text=True,
                              encoding="utf-8", cwd=ROOT)
        if done.returncode or held() != want:
            fail(f"WS7: « {typed.strip()} » leaves {held()}: {done.stderr[-300:]}")
    if "_cockpit_answers()" not in script.read_text(encoding="utf-8"):
        fail("WS7: the script does not look for a running cockpit")
    shutil.rmtree(home, ignore_errors=True)


def main() -> int:
    client = build()
    for rule in (rule_ws1, rule_ws2, rule_ws3, rule_ws4):
        try:
            rule(client)
        except Exception as exc:  # noqa: BLE001 -- a crash is a FAILURE
            fail(f"{rule.__name__} crashed: {exc!r}")
    for rule in (rule_ws5, rule_ws6, rule_ws7):
        try:
            rule()
        except Exception as exc:  # noqa: BLE001
            fail(f"{rule.__name__} crashed: {exc!r}")
    if FAILURES:
        for msg in FAILURES:
            print(f"FAIL: {msg}")
        return 1
    print("PASS: world_sync -- WS1-WS7: prod takes the sandbox's whole world or nothing, after a copy of itself, from one door")
    return 0


if __name__ == "__main__":
    sys.exit(main())

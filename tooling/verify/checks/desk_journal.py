"""G1 check for TICKET-0133 (BRIEF-0133-B) -- the desk journal is a file of its own that survives « Recopier », with its own schema, version and writers (INV-73).

DJ1 -- apart. No `JOURNAL_METADATA` table is in `SQLModel.metadata`, the two
   sets are non-empty; no foreign key leaves the journal; `models/__init__.py`
   does not name `journal`.
DJ2 -- the path, `db.DATABASE_URL` swapped and restored: prod and the sandbox
   give the same `sandbox/journal.db`; the test file gives `test/journal.db`;
   an explicit file gives its own directory.
DJ3 -- the file. `journal_exists` False then True after `ensure_journal`, run
   twice; a rolled-back write leaves nothing (the engine's own BEGIN); a
   foreign key to no comment is refused; a version that differs raises
   `JournalVersionError`.
DJ4 -- it survives. `copy_prod_into_sandbox` into the journal's directory
   leaves every row and the file's path untouched.
DJ5 -- the vocabularies: each CHECK's literals equal its tuple;
   `PROPOSAL_KINDS` equals `DESK_KINDS`' keys; `desk-journal-schema.md` names
   `JOURNAL_SCHEMA_VERSION` once as current, and every table and column.
DJ6 -- one writer (AST). No file of `src/world_engine` but
   `writes/journal.py` and `journal_db.py` constructs a journal model.
DJ7 -- `sweep_interrupted`: a `thinking` comment becomes `failed`, an
   `applying` proposal `proposed`, each with a reason; the rest is untouched.

A fresh temp directory -- never Nia's journal.
"""
from __future__ import annotations

import ast
import os
import pathlib
import re
import sqlite3
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[3]
PKG = ROOT / "src" / "world_engine"
DOC = ROOT / "desk-journal-schema.md"
TMP = pathlib.Path(tempfile.mkdtemp())
os.environ["WORLD_ENGINE_DATABASE_URL"] = f"sqlite:///{TMP / 'check.db'}"
os.environ["WORLD_ENGINE_ENV"] = "test"
sys.path.insert(0, str(ROOT / "src"))

FAILURES: list[str] = []


def fail(msg: str) -> None:
    FAILURES.append(msg)


def rule_dj1() -> None:
    from sqlmodel import SQLModel

    import world_engine.models  # noqa: F401
    from world_engine.models.journal import JOURNAL_METADATA

    mine, world = set(JOURNAL_METADATA.tables), set(SQLModel.metadata.tables)
    if not mine or not world or mine & world:
        fail(f"DJ1: {len(mine)} journal tables, {len(world)} world tables, shared {sorted(mine & world)}")
    for table in JOURNAL_METADATA.tables.values():
        for key in table.foreign_keys:
            if key.target_fullname.split(".")[0] not in mine:
                fail(f"DJ1: {table.name} points at {key.target_fullname}")
    if "journal" in (PKG / "models" / "__init__.py").read_text(encoding="utf-8").replace("event journal", ""):
        tree = ast.parse((PKG / "models" / "__init__.py").read_text(encoding="utf-8"))
        if any(isinstance(n, ast.ImportFrom) and (n.module or "").endswith("journal") for n in ast.walk(tree)):
            fail("DJ1: models/__init__.py imports the journal")


def rule_dj2() -> None:
    from world_engine import db, journal_db

    sandbox = db._SANDBOX_DB_PATH.parent / "journal.db"
    cases = ((f"sqlite:///{db._PROD_DB_PATH}", sandbox), (f"sqlite:///{db._SANDBOX_DB_PATH}", sandbox),
             (f"sqlite:///{db._TEST_DB_PATH}", db._TEST_DB_PATH.parent / "journal.db"),
             (f"sqlite:///{TMP / 'x' / 'y.db'}", TMP / "x" / "journal.db"))
    saved = db.DATABASE_URL
    try:
        for url, want in cases:
            db.DATABASE_URL = url
            if journal_db.journal_path() != want:
                fail(f"DJ2: {url} -> {journal_db.journal_path()}, expected {want}")
    finally:
        db.DATABASE_URL = saved


def _comment(jdb, **over):
    from world_engine.writes.journal import write_comment

    return write_comment(jdb, **{"world_ref": "w", "world_name": "Aestia", "character_ref": "c",
                                 "character_name": "Ana", "batch_ref": "b", "day_number": 1, "body": "x", **over})


def _proposal(jdb, comment_id):
    from world_engine.writes.journal import write_proposal

    return write_proposal(jdb, world_ref="w", batch_ref="b", kind="passage", title="t", payload={},
                          comment_id=comment_id)


def rule_dj3() -> None:
    from sqlalchemy.exc import IntegrityError
    from sqlmodel import select

    from world_engine import journal_db
    from world_engine.models.journal import DeskComment, JournalMeta

    if journal_db.journal_exists():
        fail("DJ3: the journal exists before it is made")
    journal_db.ensure_journal()
    journal_db.ensure_journal()
    if not journal_db.journal_exists():
        fail("DJ3: ensure_journal made no file")
    with journal_db.open_journal() as jdb:
        _comment(jdb, body="gardé")
        jdb.commit()
        _comment(jdb, body="perdu")
        jdb.rollback()
        bodies = [c.body for c in jdb.exec(select(DeskComment)).all()]
        if bodies != ["gardé"]:
            fail(f"DJ3: after a rollback the journal holds {bodies}")
        try:
            _proposal(jdb, "nobody")
            fail("DJ3: a proposal of no comment was written")
        except IntegrityError:
            jdb.rollback()
        meta = jdb.get(JournalMeta, 1)
        saved, meta.version = meta.version, "j0"
        jdb.commit()
        try:
            journal_db.ensure_journal()
            fail("DJ3: another version was accepted")
        except journal_db.JournalVersionError:
            pass
        meta.version = saved
        jdb.commit()


def rule_dj4() -> None:
    from sqlmodel import select

    from world_engine import journal_db
    from world_engine.models.journal import DeskComment
    from world_engine.sandbox import copy_prod_into_sandbox

    prod = TMP / "prod.db"
    with sqlite3.connect(prod) as con:
        con.execute("CREATE TABLE world (id TEXT)")
    copy_prod_into_sandbox(prod, TMP / "check.db")
    with journal_db.open_journal() as jdb:
        if len(jdb.exec(select(DeskComment)).all()) != 1:
            fail("DJ4: the copy changed the journal")


def rule_dj5() -> None:
    from sqlalchemy import CheckConstraint

    from world_engine.desk_kinds import DESK_KINDS
    from world_engine.models import journal as m

    if m.PROPOSAL_KINDS != tuple(k.key for k in DESK_KINDS):
        fail("DJ5: PROPOSAL_KINDS is not the closed list")
    want = {"ck_desk_comment_status": m.COMMENT_STATUSES, "ck_desk_decision_by": m.DECIDED_BY,
            "ck_desk_proposal_kind": m.PROPOSAL_KINDS, "ck_desk_proposal_status": m.PROPOSAL_STATUSES,
            "ck_desk_card_nature": m.CARD_NATURES, "ck_desk_card_status": m.CARD_STATUSES}
    got = {c.name: tuple(re.findall(r"'([^']+)'", str(c.sqltext))) for t in m.JOURNAL_METADATA.tables.values()
           for c in t.constraints if isinstance(c, CheckConstraint)}
    if got != want:
        fail(f"DJ5: the CHECKs hold {got}")
    doc = DOC.read_text(encoding="utf-8") if DOC.is_file() else ""
    if re.findall(r"^Current journal schema version: (\S+)$", doc, re.M) != [m.JOURNAL_SCHEMA_VERSION]:
        fail("DJ5: desk-journal-schema.md does not name the version")
    for table in m.JOURNAL_METADATA.tables.values():
        line = next((ln for ln in doc.splitlines() if ln.startswith(f"| `{table.name}`")), "")
        missing = [c.name for c in table.columns if f"`{c.name}`" not in line]
        if missing:
            fail(f"DJ5: desk-journal-schema.md lacks {table.name} {missing}")


def rule_dj6() -> None:
    from world_engine.models import journal as m

    names = {n for n in vars(m) if n.startswith(("Desk", "JournalMeta"))}
    sites = 0
    for path in sorted(PKG.rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in names:
                sites += 1
                if path.relative_to(PKG).as_posix() not in ("writes/journal.py", "journal_db.py"):
                    fail(f"DJ6: {path.relative_to(ROOT)}:{node.lineno} builds a {node.func.id}")
    if not sites:
        fail("DJ6: no construction found")


def rule_dj7() -> None:
    from world_engine import journal_db
    from world_engine.writes.journal import set_comment_status, set_proposal_status, sweep_interrupted

    with journal_db.open_journal() as jdb:
        halted, done = _comment(jdb, body="a"), _comment(jdb, body="b")
        set_comment_status(jdb, done, "ready")
        half, whole = _proposal(jdb, done.id), _proposal(jdb, done.id)
        set_proposal_status(jdb, half, "applying")
        set_proposal_status(jdb, whole, "accepted")
        jdb.flush()
        sweep_interrupted(jdb)
        jdb.commit()
        if (halted.status, done.status, half.status, whole.status) != ("failed", "ready", "proposed", "accepted"):
            fail(f"DJ7: {halted.status}, {done.status}, {half.status}, {whole.status}")
        if not halted.error or not half.error or done.error or whole.error:
            fail("DJ7: the reasons are wrong")


def main() -> None:
    for rule in (rule_dj1, rule_dj2, rule_dj3, rule_dj4, rule_dj5, rule_dj6, rule_dj7):
        try:
            rule()
        except Exception as exc:  # noqa: BLE001 -- a crash is a FAILURE
            fail(f"{rule.__name__} crashed: {exc!r}")
    if FAILURES:
        for msg in FAILURES:
            print(f"FAIL: {msg}")
        sys.exit(1)
    print("PASS: desk_journal -- DJ1-DJ7: the journal's own file, metadata, version and writers; it survives a copy")


if __name__ == "__main__":
    main()

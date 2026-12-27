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
DJ8 -- (TICKET-0134) j1 to j2. A j1 file, with a comment, its proposal and an
   accepted card, is refused by `ensure_journal` with the script's name and
   gains no table; `migrate` keeps every row, keeps the old file as
   `journal.j1.db`, and leaves the very tables, columns, CHECKs and indexes a
   new journal has once DJ10 has run; the new kind is then accepted; a
   second run does nothing; a run that fails leaves j1 whole.
DJ10 -- (TICKET-0137) j2 to j3, run on the file DJ8 brings to j2: a run that
   fails leaves j2 whole, the old file is kept as `journal.j2.db`, a second
   run does nothing, and DJ8's comparison with a new journal then holds.
DJ9 -- (TICKET-0134) versions. `write_run` numbers from the first replay,
   closes the replaced narrative, and refuses an unknown mode; comments,
   proposals and removals written after it carry the new number, and
   `desk_reads` shows the current version's alone.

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
            "ck_desk_run_mode": m.RUN_MODES, "ck_desk_card_nature": m.CARD_NATURES, "ck_desk_card_status": m.CARD_STATUSES}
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


J1_PROPOSAL = """CREATE TABLE desk_proposal (id VARCHAR NOT NULL PRIMARY KEY, comment_id VARCHAR,
 world_ref VARCHAR NOT NULL, batch_ref VARCHAR NOT NULL, kind VARCHAR NOT NULL, title VARCHAR NOT NULL,
 before_text VARCHAR, after_text VARCHAR, note VARCHAR, passage_number INTEGER, payload JSON NOT NULL,
 status VARCHAR DEFAULT 'proposed' NOT NULL, error VARCHAR, result_ref VARCHAR,
 created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL, decided_at DATETIME,
 CONSTRAINT ck_desk_proposal_kind CHECK (kind IN ('passage','fait_modifier','fait_ajouter','fait_retirer','renommer',
 'relation','personnage_creer','personnage_rattacher')),
 CONSTRAINT ck_desk_proposal_status CHECK (status IN ('proposed','applying','accepted','refused')),
 FOREIGN KEY(comment_id) REFERENCES desk_comment (id))"""


def _j1_file(path: pathlib.Path) -> None:
    """A journal as TICKET-0133 left it, with one row of each kind that matters."""
    from sqlalchemy.dialects import sqlite
    from sqlalchemy.schema import CreateIndex, CreateTable

    from world_engine.models.journal import JOURNAL_METADATA

    con = sqlite3.connect(path)
    for name in ("journal_meta", "desk_comment", "desk_decision", "desk_option", "desk_card"):
        table = JOURNAL_METADATA.tables[name]
        ddl = str(CreateTable(table).compile(dialect=sqlite.dialect()))
        con.execute("\n".join(ln for ln in ddl.splitlines() if not ln.strip().startswith(("generation ", "chosen "))))
        for index in table.indexes:
            con.execute(str(CreateIndex(index).compile(dialect=sqlite.dialect())))
    con.execute(J1_PROPOSAL)
    con.execute("CREATE INDEX idx_desk_proposal_batch ON desk_proposal (batch_ref, created_at)")
    con.execute("INSERT INTO journal_meta (id, version) VALUES (1, 'j1')")
    con.execute("INSERT INTO desk_comment (id, world_ref, world_name, character_ref, character_name, batch_ref, "
                "day_number, body) VALUES ('c', 'w', 'Aestia', 'p', 'Ana', 'b', 1, 'rouge')")
    con.execute("INSERT INTO desk_proposal (id, comment_id, world_ref, batch_ref, kind, title, payload) "
                "VALUES ('p', 'c', 'w', 'b', 'renommer', 't', '{\"name\": \"é\"}')")
    con.commit()
    con.close()


def _shape(path: pathlib.Path) -> dict:
    con = sqlite3.connect(path)
    tables = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name")]
    shape = {}
    for name in tables:
        sql = con.execute("SELECT sql FROM sqlite_master WHERE name = ?", (name,)).fetchone()[0]
        shape[name] = (sorted(r[1:4] for r in con.execute(f"PRAGMA table_info({name})")),
                       sorted(re.sub(r"\s", "", c) for c in re.findall(r"CHECK \((.*?\))\)", sql, re.S)),
                       sorted((r[1], r[2]) for r in con.execute(f"PRAGMA index_list({name})")),
                       sorted(r[2:5] for r in con.execute(f"PRAGMA foreign_key_list({name})")))
    con.close()
    return shape


def rule_dj8() -> None:
    from world_engine import db, journal_db

    sys.path.insert(0, str(ROOT / "scripts"))
    import migrate_journal_j2 as script

    fresh = _shape(journal_db.journal_path())
    home = TMP / "old"
    home.mkdir()
    path = home / "journal.db"
    _j1_file(path)
    saved, db.DATABASE_URL = db.DATABASE_URL, f"sqlite:///{home / 'check.db'}"
    try:
        before = _shape(path)
        try:
            journal_db.ensure_journal()
            fail("DJ8: a j1 journal was accepted")
        except journal_db.JournalVersionError as exc:
            if "migrate_journal_j2.py" not in str(exc) or _shape(path) != before:
                fail(f"DJ8: the refusal says {exc}, or changed the file")
        create = script._create
        script._create = lambda con, name: (_ for _ in ()).throw(RuntimeError("panne")) if name == "desk_run" else create(con, name)
        try:
            script.migrate(path)
            fail("DJ8: a failed migration went through")
        except RuntimeError:
            pass
        finally:
            script._create = create
        if _shape(path) != before:
            fail("DJ8: a failed migration left the file changed")
        if script.migrate(path) != "j1" or script.migrate(path) != "j2":
            fail("DJ8: migrate does not say what it found")
        _rule_dj10(path, fresh)
        if _shape(path) != fresh:
            got = _shape(path)
            fail(f"DJ8: migrated and new differ on {[t for t in fresh if fresh[t] != got.get(t)] or sorted(got)}")
        if not (home / "journal.j1.db").is_file():
            fail("DJ8: the old journal is not kept")
        journal_db.ensure_journal()
        with journal_db.open_journal() as jdb:
            from world_engine.models.journal import DeskProposal

            row = jdb.get(DeskProposal, "p")
            if row is None or (row.generation, row.payload, row.comment_id) != (1, {"name": "é"}, "c"):
                fail("DJ8: the proposal did not survive")
            row.kind = "horaire"
            jdb.commit()
    finally:
        db.DATABASE_URL = saved


def _rule_dj10(path: pathlib.Path, fresh: dict) -> None:
    """`path` is at j2, as `migrate_journal_j2.py` leaves it, but for the kinds
    its CHECK named then."""
    import migrate_journal_j3 as script

    con = sqlite3.connect(path)
    con.execute("PRAGMA writable_schema=ON")
    con.execute("UPDATE sqlite_master SET sql = replace(sql, ?, '') WHERE name = 'desk_proposal'", ("'horaire',",))
    con.commit()
    con.close()
    before = _shape(path)
    if before == fresh or "horaire" in str(before):
        fail("DJ10: the j2 file is already at j3")
    create = script._create
    script._create = lambda con, name: (_ for _ in ()).throw(RuntimeError("panne"))
    try:
        script.migrate(path)
        fail("DJ10: a failed migration went through")
    except RuntimeError:
        pass
    finally:
        script._create = create
    if _shape(path) != before:
        fail("DJ10: a failed migration left the file changed")
    if script.migrate(path) != "j2" or script.migrate(path) != "j3":
        fail("DJ10: migrate does not say what it found")
    if not (path.parent / "journal.j2.db").is_file():
        fail("DJ10: the old journal is not kept")


def rule_dj9() -> None:
    from world_engine import journal_db
    from world_engine.desk_reads import corrected_passages, thread, undecided
    from world_engine.writes.journal import current_generation, set_proposal_status, write_proposal, write_removal, write_run

    def rewrite(jdb, comment, text):
        row = write_proposal(jdb, world_ref="w", batch_ref="v", kind="passage", title="t", payload={}, comment_id=comment.id,
                             after_text=text, passage_number=1)
        set_proposal_status(jdb, row, "accepted")
        jdb.flush()
        return row

    with journal_db.open_journal() as jdb:
        first = _comment(jdb, batch_ref="v", body="un")
        rewrite(jdb, first, "UN")
        if current_generation(jdb, "v") != 1 or corrected_passages(jdb, "v", ["a"])[0]["text"] != "UN":
            fail("DJ9: a day never replayed is not version 1")
        run = write_run(jdb, world_ref="w", batch_ref="v", mode="garder", directives={}, narrative="ancien")
        second = _comment(jdb, batch_ref="v", body="deux")
        late = _proposal(jdb, second.id)
        late.batch_ref = "v"
        removal = write_removal(jdb, batch_ref="v", mutation_ref="m", mutation_type="t", label="l", detail=None, payload={})
        waiting = write_proposal(jdb, world_ref="w", batch_ref="v", kind="renommer", title="t", payload={})
        if (run.generation, first.generation, second.generation, waiting.generation, removal.generation) != (2, 1, 2, 2, 2):
            fail("DJ9: the version numbers are wrong")
        if corrected_passages(jdb, "v", ["a"])[0]["original"] is not None:
            fail("DJ9: a rewrite of the replaced narrative shows on the new one")
        if [c["body"] for c in thread(jdb, "v")] != ["deux"] or [c["body"] for c in thread(jdb, "v", 1)] != ["un"]:
            fail("DJ9: the thread mixes versions")
        if undecided(jdb, "v") != 1:
            fail(f"DJ9: {undecided(jdb, 'v')} undecided")
        write_run(jdb, world_ref="w", batch_ref="v", mode="refaire", directives={}, narrative="deuxième")
        from sqlmodel import select

        from world_engine.models.journal import DeskRun

        got = [(r.generation, r.mode, r.narrative) for r in jdb.exec(
            select(DeskRun).where(DeskRun.batch_ref == "v").order_by(DeskRun.generation)).all()]
        if got != [(1, "initiale", "ancien"), (2, "garder", "deuxième"), (3, "refaire", None)]:
            fail(f"DJ9: the runs are {got}")
        try:
            write_run(jdb, world_ref="w", batch_ref="v", mode="autre", directives={}, narrative="x")
            fail("DJ9: an unknown mode was written")
        except ValueError:
            pass
        jdb.rollback()


def main() -> None:
    for rule in (rule_dj1, rule_dj2, rule_dj3, rule_dj4, rule_dj5, rule_dj6, rule_dj7, rule_dj8, rule_dj9):
        try:
            rule()
        except Exception as exc:  # noqa: BLE001 -- a crash is a FAILURE
            fail(f"{rule.__name__} crashed: {exc!r}")
    if FAILURES:
        for msg in FAILURES:
            print(f"FAIL: {msg}")
        sys.exit(1)
    print("PASS: desk_journal -- DJ1-DJ10: the journal's own file, metadata, version, migration, writers and day versions; it survives a copy")


if __name__ == "__main__":
    main()

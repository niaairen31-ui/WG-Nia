"""G1 check for TICKET-0137 (BRIEF-0137-A) -- at a moment of the day an NPC has one fixed place, or several where he may be found, and every reader of the schedule says so.

SP1 -- the migration, on a v2.34 file made by the script's own reverse: a
   v2.33 file is refused and keeps its index; the old index goes, the new
   one comes, the rows stay, `schema_meta` reads v2.35; a second run changes
   nothing.
SP2 -- the writer. Several places in one phase are kept; the same place
   twice, two occupations for one phase, and a zone are refused with the
   rows as they were.
SP3 -- the reads. One place: `location_id` and `places` name it. Several:
   `location_id` is None, `places` holds them all, `who_is_at` finds him at
   each and nowhere else, and he is not « unresolved ».
SP4 -- the sheet. PUT then GET gives four phases, the places by name; the
   location's panel marks `no_fixed_place`; `ScheduleEditor.svelte` saves
   every place it loaded (`flatMap` over `places`).
SP5 -- a place that becomes a zone: a phase naming both the parent and the
   child keeps the child once.

Fresh temp databases; no Ollama.
"""
from __future__ import annotations

import os
import pathlib
import sqlite3
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[3]
TMP = pathlib.Path(tempfile.mkdtemp())
DB = TMP / "check.db"
os.environ["WORLD_ENGINE_DATABASE_URL"] = f"sqlite:///{DB}"
os.environ["WORLD_ENGINE_ENV"] = "test"
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]
MIGRATION = ROOT / "scripts" / "migrate_v2_35_schedule_places.py"
EDITOR = ROOT / "frontend" / "src" / "creation" / "ScheduleEditor.svelte"
OLD, NEW = "idx_npc_schedule_npc_phase", "idx_npc_schedule_npc_phase_place"

FAILURES: list[str] = []


def fail(msg: str) -> None:
    FAILURES.append(msg)


def fixture(db) -> dict:
    from world_engine.cockpit import crud
    from world_engine.models import SchemaMeta, World

    world = World(name="Aestia", is_active=True)
    db.add(world)
    db.add(SchemaMeta(id=1, static_version="v2.35"))
    db.commit()
    ids = {"world": world.id}

    def make(key, kind, name, **extension):
        ids[key] = crud._create_entity_core(
            crud.EntityWriteBody(entity={"type": kind, "name": name}, extension=extension), db).id
        db.commit()

    for key, name in (("room", "Chambre"), ("yard", "Cour"), ("hall", "Réfectoire")):
        make(key, "location", name)
    make("zone", "location", "Aile")
    make("inside", "location", "Couloir", parent_location_id=ids["zone"])
    make("chapin", "character", "Chapin", character_type="npc")
    for key, text in (("feed", "Donne la moulée"), ("sweep", "Balaie")):
        ids[key] = crud.create_goal(ids["chapin"], crud.GoalWriteBody(description=text, horizon="long", kind="standing"), db)["id"]
    return ids


def write(db, ids, *rows) -> None:
    from world_engine.writes import write_npc_schedule

    write_npc_schedule(db, world_id=ids["world"], npc_id=ids["chapin"], changed_by="x", rows=[
        {"phase": phase, "location_id": ids[place], "standing_goal_id": ids.get(goal)} for phase, place, goal in rows])
    db.commit()


def rows_of(db) -> list:
    from sqlalchemy import text

    return sorted(tuple(r) for r in db.execute(text("SELECT phase, location_id, standing_goal_id FROM npc_schedule")))


def rule_sp2(db, ids) -> None:
    write(db, ids, ("matin", "room", "feed"), ("matin", "yard", "feed"), ("soir", "hall", None))
    held = rows_of(db)
    if len(held) != 3:
        fail(f"SP2: {held} kept of three rows")
    for label, bad in (("the same place twice", [("matin", "room", None), ("matin", "room", None)]),
                       ("two occupations", [("matin", "room", "feed"), ("matin", "yard", "sweep")]),
                       ("a zone", [("matin", "room", None), ("matin", "zone", None)])):
        try:
            write(db, ids, *bad)
            fail(f"SP2: {label} was written")
        except ValueError:
            db.rollback()
    if rows_of(db) != held:
        fail("SP2: a refusal changed the rows")


def rule_sp3(db, ids) -> None:
    from world_engine.schedule_reads import unresolved_npcs, where_is, who_is_at

    several = where_is(ids["chapin"], "matin", db, is_present=False)
    if several.location_id is not None or set(several.places) != {ids["room"], ids["yard"]} or \
            (several.source, several.standing_goal_id) != ("schedule", ids["feed"]):
        fail(f"SP3: several places resolve to {several}")
    one = where_is(ids["chapin"], "soir", db, is_present=False)
    if (one.location_id, one.places) != (ids["hall"], (ids["hall"],)):
        fail(f"SP3: one place resolves to {one}")
    found = {p for p in ("room", "yard", "hall") if ids["chapin"] in who_is_at(ids[p], "matin", db, is_present=False)}
    if found != {"room", "yard"}:
        fail(f"SP3: in the morning he is found at {sorted(found)}")
    if unresolved_npcs("matin", db, is_present=False) or unresolved_npcs("nuit", db, is_present=False) != [ids["chapin"]]:
        fail("SP3: « unresolved » is wrong")


def rule_sp4(ids) -> None:
    from fastapi.testclient import TestClient

    from world_engine.cockpit.app import app

    client = TestClient(app, base_url="http://127.0.0.1")
    path = f"/api/entities/{ids['chapin']}/schedule"
    body = {"rows": [{"phase": "nuit", "location_id": ids[p], "standing_goal_id": ids["sweep"]} for p in ("yard", "room")]}
    put = client.put(path, json=body)
    got = client.get(path).json()
    want = [["matin", [], None], ["apres-midi", [], None], ["soir", [], None], ["nuit", ["Chambre", "Cour"], "Balaie"]]
    if put.status_code != 200 or [[r["phase"], [p["location_name"] for p in r["places"]], r["standing_goal_description"]]
                                  for r in got] != want:
        fail(f"SP4: PUT {put.status_code} {put.text[:200]}, the sheet reads {got}")
    panel = client.get(f"/api/locations/{ids['yard']}/schedule").json()["phases"][3]["npcs"]
    if [(n["name"], n["no_fixed_place"]) for n in panel] != [("Chapin", True)]:
        fail(f"SP4: the place's panel reads {panel}")
    source = EDITOR.read_text(encoding="utf-8") if EDITOR.is_file() else ""
    if "flatMap((phase) => [...new Set(draft[phase].places)]" not in source or "row.places.map(" not in source:
        fail("SP4: ScheduleEditor.svelte does not load and save every place")


def rule_sp5(db, ids) -> None:
    from world_engine.writes.zone_promotion import _retarget_schedules

    write(db, ids, ("matin", "room", "feed"), ("matin", "yard", "feed"), ("soir", "room", None))
    _retarget_schedules(db, ids["world"], {"schedules": [{"npc_id": ids["chapin"]}]}, ids["room"], ids["yard"], "x")
    db.commit()
    if rows_of(db) != sorted([("matin", ids["yard"], ids["feed"]), ("soir", ids["yard"], None)]):
        fail(f"SP5: after the promotion the rows are {rows_of(db)}")


def _run() -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(MIGRATION)], capture_output=True, text=True, encoding="utf-8",
                          env={**os.environ, "PYTHONIOENCODING": "utf-8"})


def _state() -> tuple:
    con = sqlite3.connect(DB)
    out = ({r[1]: r[2] for r in con.execute("PRAGMA index_list(npc_schedule)") if r[1] in (OLD, NEW)},
           con.execute("SELECT * FROM npc_schedule ORDER BY id").fetchall(),
           con.execute("SELECT static_version FROM schema_meta").fetchone()[0])
    con.close()
    return out


def rule_sp1(engine) -> None:
    engine.dispose()
    con = sqlite3.connect(DB)
    con.execute(f"DROP INDEX {NEW}")
    con.execute(f"CREATE UNIQUE INDEX {OLD} ON npc_schedule (npc_id, phase)")
    con.execute("UPDATE schema_meta SET static_version = 'v2.33'")
    con.commit()
    con.close()
    _, rows, _ = before = _state()
    if not rows:
        fail("SP1: no schedule row to migrate")
    if _run().returncode == 0 or _state() != before:
        fail("SP1: a v2.33 file was not refused")
    con = sqlite3.connect(DB)
    con.execute("UPDATE schema_meta SET static_version = 'v2.34'")
    con.commit()
    con.close()
    for turn in ("first", "second"):
        done = _run()
        if done.returncode != 0 or _state() != ({NEW: 1}, rows, "v2.35"):
            fail(f"SP1: the {turn} run exits {done.returncode}, leaves {_state()[0]}, {_state()[2]}: {done.stderr[-300:]}")


def main() -> None:
    try:
        from sqlmodel import Session, SQLModel

        import world_engine.models  # noqa: F401
        from world_engine.db import engine

        SQLModel.metadata.create_all(engine)
        with Session(engine) as db:
            ids = fixture(db)
            rule_sp2(db, ids)
            rule_sp3(db, ids)
        rule_sp4(ids)
        with Session(engine) as db:
            rule_sp5(db, ids)
        rule_sp1(engine)
    except Exception as exc:  # noqa: BLE001 -- a crash is a FAILURE
        fail(f"crashed: {exc!r}")
    if FAILURES:
        for msg in FAILURES:
            print(f"FAIL: {msg}")
        sys.exit(1)
    print("PASS: schedule_places -- SP1-SP5: one fixed place or several, migrated, written, read, shown and promoted")


if __name__ == "__main__":
    main()

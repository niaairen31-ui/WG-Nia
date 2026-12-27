"""G1 check for TICKET-0137 (BRIEF-0137-B) -- a day reads the schedules: the narrator is told who is usually where it happens, and an NPC is looked for where his schedule puts him (C1).

DH1 -- `with_habits`: at the character's place and at a named one, each NPC
   once, his moments merged when place and occupation are the same, the
   occupation in words; an NPC without a fixed place shows at the day's
   place only; a non-public, a dead and a closed-occupation case give no
   line, no line and a line without occupation; no volition ever shows. With
   nobody the sheet comes back the same object. `MAX_HABIT_PEOPLE` holds.
DH2 -- the judge: a usual person's name and his place are authorised, and the
   same prose is rejected on the sheet without habits.
DH3 -- the narrator's message holds one line per person, and no « Présences
   habituelles » without any; `fact_sheet_dict` carries the ids; the outfit
   of a usual person reaches the narrator once, though he is also named.
DH4 -- wired (AST): `resolve_day` nests `with_habits(freeze_facts(...))` in
   `with_appearances`, once.
DH5 -- the presence rung: an NPC last seen elsewhere is found at the place
   his schedule names, and no longer there where he was last seen when his
   whole day is scheduled.
DH6 -- in Play, the occupation told to an NPC is the one his schedule names
   for the current phase, not the most recent.
DH7 -- `extract_names`: « Celle-ci », « Celui-là », « Lui » are no names;
   « Jean-Luc » and « Celle-ci Chapin »'s « Chapin » still are.

Fresh temp database; no Ollama.
"""
from __future__ import annotations

import ast
import os
import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[3]
DAY = ROOT / "src" / "world_engine" / "cockpit" / "routes" / "day.py"
os.environ["WORLD_ENGINE_DATABASE_URL"] = f"sqlite:///{pathlib.Path(tempfile.mkdtemp()) / 'check.db'}"
os.environ["WORLD_ENGINE_ENV"] = "test"
sys.path.insert(0, str(ROOT / "src"))

FAILURES: list[str] = []


def fail(msg: str) -> None:
    FAILURES.append(msg)


def fixture(db) -> dict:
    from world_engine.cockpit import crud
    from world_engine.models import World

    world = World(name="Alpha", is_active=True)
    db.add(world)
    db.commit()
    ids = {"world": world.id}

    def make(key, kind, name, public=True, **extension):
        ids[key] = crud._create_entity_core(crud.EntityWriteBody(
            entity={"type": kind, "name": name, "is_public": public}, extension=extension), db).id
        db.commit()

    for key, name in (("room", "Chambre"), ("yard", "Cour"), ("hall", "Tour")):
        make(key, "location", name)
    make("loren", "character", "Loren", character_type="player", current_location_id=ids["room"])
    npc = {"character_type": "npc", "current_location_id": ids["hall"]}
    make("chapin", "character", "Chapin", **npc)
    make("bel", "character", "Bel", **npc)
    make("spy", "character", "Ombre", public=False, **npc)
    make("dead", "character", "Feu", **npc)
    make("idle", "character", "Zoé", **npc)
    return ids


def goal(db, ids, who: str, words: str, kind="standing") -> str:
    from world_engine.cockpit import crud

    return crud.create_goal(ids[who], crud.GoalWriteBody(description=words, horizon="long", kind=kind), db)["id"]


def schedule(db, ids, who: str, *rows) -> None:
    from world_engine.writes import write_npc_schedule

    write_npc_schedule(db, world_id=ids["world"], npc_id=ids[who], changed_by="x", rows=[
        {"phase": p, "location_id": ids[place], "standing_goal_id": g} for p, place, g in rows])
    db.commit()


def _sheet(ids, *locations, npcs=()):
    from world_engine.day_resolve import FactSheet, NamedRef, StepFact

    return FactSheet(ids["world"], 1, "Loren", (StepFact("o", "success", None, None, None),),
                     tuple(NamedRef(ids[k], n) for k, n in npcs), tuple(NamedRef(ids[k], n) for k, n in locations), (),
                     authorised_names=frozenset({"Loren"}))


def rules_sheet(db, ids) -> None:
    from world_engine.day_appearance import with_appearances
    from world_engine.day_habits import MAX_HABIT_PEOPLE, with_habits
    from world_engine.day_narration import _render_fact_sheet
    from world_engine.day_narration_guard import judge_narration
    from world_engine.day_resolve import fact_sheet_dict
    from world_engine.models import Character, NpcGoal
    from world_engine.writes import add_entity_fact, write_npc_goal_status

    loren = db.get(Character, ids["loren"])
    bare = _sheet(ids)
    if with_habits(db, bare, loren) is not bare:
        fail("DH1: an empty world changes the sheet")
    feed = goal(db, ids, "chapin", "Donne la moulée de Valdrak")
    closed = goal(db, ids, "idle", "Ne fait plus cela")
    goal(db, ids, "chapin", "Veut empoisonner Loren", kind="volition")
    schedule(db, ids, "chapin", ("matin", "room", feed), ("matin", "hall", feed), ("soir", "room", feed), ("nuit", "yard", None))
    schedule(db, ids, "bel", ("nuit", "yard", None))
    schedule(db, ids, "idle", ("matin", "room", closed))
    write_npc_goal_status(db, goal=db.get(NpcGoal, closed), new_status="abandoned", changed_by="x")
    schedule(db, ids, "spy", ("matin", "room", None))
    schedule(db, ids, "dead", ("matin", "room", None))
    db.get(Character, ids["dead"]).vital_status = "dead"
    db.commit()

    full = with_habits(db, _sheet(ids, ("yard", "Cour")), loren)
    got = [(ref.name, text) for ref, text in full.habits]
    want = [("Chapin", "le matin et le soir, « Chambre » : Donne la moulée de Valdrak ; la nuit, « Cour »"),
            ("Zoé", "le matin, « Chambre »"), ("Bel", "la nuit, « Cour »")]
    if got != want:
        fail(f"DH1: the habits are {got}")
    prose = "[RÉUSSITE] Chapin entre dans la Chambre avec la moulée de Valdrak."
    if judge_narration(prose, bare).passed or not judge_narration(prose, full).passed:
        fail("DH2: a usual person is judged wrongly")
    told, untold = _render_fact_sheet(full), _render_fact_sheet(bare)
    if any(f"- {name} — {text}" not in told for name, text in want) or "Présences habituelles" in untold \
            or "empoisonner" in told or "Ombre" in told:
        fail(f"DH3: the narrator reads {told!r}")
    if [h["id"] for h in fact_sheet_dict(full)["habits"]] != [ids["chapin"], ids["idle"], ids["bel"]]:
        fail("DH3: fact_sheet_dict does not carry the habits")
    add_entity_fact(db, entity_id=ids["chapin"], facet="description", content="x", created_by="creator_crud")
    from world_engine.models import FactDefault

    worn = add_entity_fact(db, entity_id=ids["chapin"], facet="tenue", content="Un tablier.", created_by="creator_crud")
    db.add(FactDefault(world_id=ids["world"], fact_id=worn.id, scope_type="world", level="knows", created_by="x"))
    db.commit()
    seen = with_appearances(db, with_habits(db, _sheet(ids, npcs=[("chapin", "Chapin")]), loren), ids["loren"])
    if seen.appearances != (("Chapin", "Un tablier."),):
        fail(f"DH3: the outfits told are {seen.appearances}")

    from world_engine import day_habits

    day_habits.MAX_HABIT_PEOPLE = 1
    few = with_habits(db, _sheet(ids, ("yard", "Cour")), loren)
    day_habits.MAX_HABIT_PEOPLE = MAX_HABIT_PEOPLE
    if [(ref.name, text) for ref, text in few.habits] != want[:1]:
        fail(f"DH1: the cap leaves {few.habits}")


def rule_dh4() -> None:
    tree = ast.parse(DAY.read_text(encoding="utf-8"))
    func = next((n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "resolve_day"), None)
    calls = [ast.unparse(n) for n in ast.walk(func or tree) if isinstance(n, ast.Call)
             and ast.unparse(n.func) == "with_appearances"]
    if len(calls) != 1 or "with_habits(db, freeze_facts(" not in calls[0]:
        fail(f"DH4: resolve_day calls {calls}")


def rule_dh5(db, ids) -> None:
    from world_engine.day_concordance import _ConcordContext, _rung_presence
    from world_engine.day_extract import Mention

    schedule(db, ids, "bel", *((p, "yard", None) for p in ("matin", "apres-midi", "soir", "nuit")))
    fields = {f: None for f in Mention.__dataclass_fields__}
    mention = Mention(**{**fields, "category": "person", "kind": "inferred", "surface_form": "elle"})
    found = {}
    for place in ("yard", "hall"):
        ctx = _ConcordContext(world_id=ids["world"], place_candidate_ids=(ids[place],),
                              reachable_location_ids=frozenset(), surfaces=())
        found[place] = ids["bel"] in (_rung_presence(mention, ctx, db) or [])
    if found != {"yard": True, "hall": False}:
        fail(f"DH5: Bel is found at {found}")


def rule_dh6(db, ids) -> None:
    from world_engine.context import _npc_context_standing
    from world_engine.models import World
    from world_engine.writes import write_character_location

    bread = goal(db, ids, "bel", "Pétrit le pain")
    goal(db, ids, "bel", "Garde la porte")
    schedule(db, ids, "bel", ("matin", "yard", bread))
    write_character_location(db, entity_id=ids["bel"], to_location_id=ids["yard"])
    db.get(World, ids["world"]).current_phase = "matin"
    db.commit()
    told = _npc_context_standing(ids["bel"], ids["yard"], db)
    if "Pétrit le pain" not in told or "Garde" in told:
        fail(f"DH6: in the morning Bel is told {told!r}")


def rule_dh7() -> None:
    from world_engine.day_narration_guard import extract_names

    cases = (("Il mange. Celle-ci est bonne. Celui-là rit. Lui aussi.", set()), ("Jean-Luc arrive.", {"Jean-Luc"}),
             ("Celle-ci Chapin la pose.", {"Chapin"}))
    for prose, want in cases:
        if extract_names(prose) != want:
            fail(f"DH7: « {prose} » names {sorted(extract_names(prose))}")


def main() -> None:
    try:
        from sqlmodel import Session, SQLModel

        import world_engine.models  # noqa: F401
        from world_engine.db import engine

        SQLModel.metadata.create_all(engine)
        with Session(engine) as db:
            ids = fixture(db)
            rules_sheet(db, ids)
            rule_dh5(db, ids)
            rule_dh6(db, ids)
        rule_dh4()
        rule_dh7()
    except Exception as exc:  # noqa: BLE001 -- a crash is a FAILURE
        fail(f"crashed: {exc!r}")
    if FAILURES:
        for msg in FAILURES:
            print(f"FAIL: {msg}")
        sys.exit(1)
    print("PASS: day_habits -- DH1-DH7: the narrator knows who is usually there, and the schedule comes first")


if __name__ == "__main__":
    main()

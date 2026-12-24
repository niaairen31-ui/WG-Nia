"""G1 check for TICKET-0133 (BRIEF-0133-E) -- the narrator is told what the day's character sees of himself and of the people he may name, and nothing he does not know (I1).

AP1 -- `with_appearances`: Ana's own `tenue`; for Odo, whom she is with, his
   `physique` and `tenue` in that order; for Bel, whom she never met, no
   line; a creator-only fact never shows; a text over
   `MAX_APPEARANCE_CHARS` is cut. With nothing known the sheet comes back
   the same object.
AP2 -- the judge: a name written in a known outfit is authorised, and the
   same prose is rejected on the sheet without appearances.
AP3 -- the narrator's message holds one line per appearance, and no
   « Apparence connue » without any; `fact_sheet_dict` carries them.
AP4 -- wired (AST): `resolve_day` passes `freeze_facts(...)` through
   `with_appearances`, once.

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


def _entity(db, kind: str, name: str, **extension) -> str:
    from world_engine.cockpit import crud

    made = crud._create_entity_core(crud.EntityWriteBody(entity={"type": kind, "name": name}, extension=extension), db)
    db.commit()
    return made.id


def rules(db) -> None:
    from world_engine.day_appearance import MAX_APPEARANCE_CHARS, with_appearances
    from world_engine.day_narration import _render_fact_sheet
    from world_engine.day_narration_guard import judge_narration
    from world_engine.day_resolve import FactSheet, NamedRef, StepFact, fact_sheet_dict
    from world_engine.models import World
    from world_engine.writes import add_entity_fact, write_entity_facets

    world = World(name="Alpha", is_active=True)
    db.add(world)
    db.commit()
    here, away = _entity(db, "location", "Cour"), _entity(db, "location", "Tour")
    ana = _entity(db, "character", "Ana", character_type="player", current_location_id=here)
    odo = _entity(db, "character", "Odo", character_type="npc", current_location_id=here)
    bel = _entity(db, "character", "Bel", character_type="npc", current_location_id=away)
    sheet = FactSheet(world.id, 1, "Ana", (StepFact("o", "success", None, None, None),),
                      (NamedRef(odo, "Odo"), NamedRef(bel, "Bel")), (), (),
                      authorised_names=frozenset({"Ana", "Odo", "Bel"}))
    if with_appearances(db, sheet, ana) is not sheet:
        fail("AP1: an empty world changes the sheet")
    for who, facet, text in ((ana, "tenue", "Une robe simple."), (odo, "tenue", "Une cape aux armes de Valdrak."),
                             (odo, "physique", "Grand."), (bel, "tenue", "Un masque.")):
        add_entity_fact(db, entity_id=who, facet=facet, content=text, created_by="creator_crud")
    write_entity_facets(db, entity_id=odo, facets={"creator_meta": "Il est un espion."}, created_by="creator_crud")
    db.commit()
    full = with_appearances(db, sheet, ana)
    want = (("Ana", "Une robe simple."), ("Odo", "Grand. Une cape aux armes de Valdrak."))
    if full.appearances != want:
        fail(f"AP1: the appearances are {full.appearances}")

    prose = "[RÉUSSITE] Odo ajuste la cape que portent ceux de Valdrak."
    if judge_narration(prose, sheet).passed or not judge_narration(prose, full).passed:
        fail("AP2: the name of a known outfit is judged wrongly")

    with_, without = _render_fact_sheet(full), _render_fact_sheet(sheet)
    if any(f"- {name} : {text}" not in with_ for name, text in want) or "Apparence connue" in without \
            or "espion" in with_ or "masque" in with_:
        fail(f"AP3: the narrator reads {with_!r}")
    if fact_sheet_dict(full)["appearances"] != [{"name": n, "text": t} for n, t in want]:
        fail("AP3: fact_sheet_dict does not carry the appearances")

    add_entity_fact(db, entity_id=ana, facet="physique", content="a " * MAX_APPEARANCE_CHARS, created_by="creator_crud")
    db.commit()
    if len(with_appearances(db, sheet, ana).appearances[0][1]) > MAX_APPEARANCE_CHARS:
        fail("AP1: a long text is not cut")


def rule_ap4() -> None:
    tree = ast.parse(DAY.read_text(encoding="utf-8"))
    func = next((n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "resolve_day"), None)
    calls = [n for n in ast.walk(func) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
             and n.func.id == "with_appearances"] if func is not None else []
    if len(calls) != 1 or "freeze_facts(" not in ast.unparse(calls[0]):
        fail(f"AP4: resolve_day calls with_appearances {len(calls)} time(s)")


def main() -> None:
    try:
        from sqlmodel import Session, SQLModel

        import world_engine.models  # noqa: F401
        from world_engine.db import engine

        SQLModel.metadata.create_all(engine)
        with Session(engine) as db:
            rules(db)
        rule_ap4()
    except Exception as exc:  # noqa: BLE001 -- a crash is a FAILURE
        fail(f"crashed: {exc!r}")
    if FAILURES:
        for msg in FAILURES:
            print(f"FAIL: {msg}")
        sys.exit(1)
    print("PASS: day_appearance -- AP1-AP4: the narrator reads the outfit and looks the character knows, no more")


if __name__ == "__main__":
    main()

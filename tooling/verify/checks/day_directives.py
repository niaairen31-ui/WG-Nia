"""G1 check for TICKET-0134 (BRIEF-0134-C) -- a replayed day keeps its dice, blocks the step the creator declared impossible, and rejects the effects she withdrew; any other day is untouched.

DV1 -- pure: `as_json` / `from_json` give the directives back; an empty run
   gives None; `dice_for` refuses a position out of the list and another
   objective; `effect_key` recognises an applied event as its proposal.
DV2 -- the dice, on a planned day of three rolled steps resolved for real
   (the narrator is a stub): with directives kept from its fact sheet and
   `randint` made to raise, the same dice, totals and bands come back; a
   step whose objective is not the kept one rolls; without directives every
   step rolls.
DV3 -- the block: position 1 blocked gives two outcomes, the first as it
   was, the second `blocked`, without a roll, its note the fact sheet's
   `blocked_detail` and in what the narrator reads, and no proposal; a
   position the day no longer reaches changes nothing, nor one after a
   failure. The blocked step is never rolled.
DV4 -- the worker, `run_day` on real days. In the sandbox, a second version
   in the journal: the resolution obeys its directives, the withdrawn effect
   is `rejected` with `WITHDRAWN_NOTE`, once for one withdrawal, the others
   applied. A day never replayed, and any day outside the sandbox, is given
   no `directives`. Both functions of `day_replay.py` start with
   `require_sandbox()`.

Fresh temp databases; no Ollama; `desk_replay.py` imports this fixture.
"""
from __future__ import annotations

import ast
import json
import os
import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[3]
PKG = ROOT / "src" / "world_engine"
FAILURES: list[str] = []
STEPS = ("Traverser le marché", "Soulever le rocher", "Rentrer chez lui")
HEARD: list[str] = []   # what the narrator was given


def fail(msg: str) -> None:
    FAILURES.append(msg)


def narrator(messages, **_kw) -> str:
    """The day's narrator: one plain text per step of the fact sheet."""
    text = messages[1]["content"]
    HEARD.append(text)
    count = sum(line.startswith("- Étape ") for line in text.splitlines())
    return json.dumps({"etapes": [f"Brakk avance encore, version {len(HEARD)}." for _ in range(count)]})


def fresh_engine():
    os.environ["WORLD_ENGINE_DATABASE_URL"] = f"sqlite:///{pathlib.Path(tempfile.mkdtemp()) / 'check.db'}"
    os.environ["WORLD_ENGINE_ENV"] = "test"
    sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]
    from sqlmodel import SQLModel

    import world_engine.models  # noqa: F401 -- registers every table
    from world_engine import day_narration
    from world_engine.db import engine

    SQLModel.metadata.create_all(engine)
    day_narration.ollama_client.chat = narrator
    return engine


def fixture(db) -> dict:
    """World « Aestia », Brakk the player at the Marché, Odo there too, and
    the narrator's prompt."""
    from world_engine.cockpit import crud
    from world_engine.models import PromptTemplate, World
    from world_engine.writes import write_prompt_version
    from world_engine.writes.prompts import write_prompt_variables

    world = World(name="Aestia", is_active=True)
    db.add(world)
    db.commit()

    def made(kind: str, name: str, **extension) -> str:
        entity = crud._create_entity_core(
            crud.EntityWriteBody(entity={"type": kind, "name": name}, extension=extension), db)
        db.commit()
        return entity.id

    ids = {"world": world.id, "place": made("location", "Marché")}
    ids["pc"] = made("character", "Brakk", character_type="player", current_location_id=ids["place"])
    ids["odo"] = made("character", "Odo", character_type="npc", current_location_id=ids["place"])
    head = PromptTemplate(id="pt-day-narration", name="n", usage="day_narration")
    db.add(head)
    db.flush()
    write_prompt_variables(db, template_id=head.id, variables=["declaration", "fact_sheet"])
    write_prompt_version(db, template_id=head.id, system_prompt="s", user_template="{declaration}\n{fact_sheet}", note="f")
    db.commit()
    return ids


def declare(db, ids: dict) -> str:
    """A submitted day of Brakk; its batch id."""
    from world_engine.cockpit.routes.day import _get_or_open_session
    from world_engine.writes import write_batch, write_pass_play

    session = _get_or_open_session(ids["world"], db)
    batch = write_batch(db, session_id=session.id, changed_by="creator")
    db.add(batch)
    db.flush()
    db.add(write_pass_play(db, batch_id=batch.id, session_id=session.id, character_id=ids["pc"],
                           declared_action="Je traverse le marché et je soulève le rocher."))
    db.commit()
    return batch.id


def plan(batch_id: str, db) -> dict:
    """`plan_day` without its models: three rolled steps, one unnamed person."""
    from sqlmodel import select

    from world_engine import day_plans
    from world_engine.cockpit.day_plan_finalize import _finalize_plan
    from world_engine.cockpit.routes.day import _write_declaration_rewrite
    from world_engine.day_concordance import ConcordanceResult
    from world_engine.day_plan import PlanStep
    from world_engine.models import Character, PassPlay, ProposedMutation

    play = db.exec(select(PassPlay).where(PassPlay.batch_id == batch_id)).one()
    character = db.get(Character, play.character_id)
    _write_declaration_rewrite(character.world_id, play, ConcordanceResult((), (), (), (), ()), db)
    db.add(ProposedMutation(
        world_id=character.world_id, source_type="pass_play", pass_play_id=play.id, mutation_type="entity_creation",
        payload={"entity_type": "character", "name": "un vendeur", "concept": "c", "source_sentence": "s"},
        status="proposed", proposed_by="local_ai"))
    day_plans.park_active_plan(character, db)
    return _finalize_plan(character.world_id, character, play,
                          [PlanStep(objective=o, cost=1, domain="physical") for o in STEPS], db)


def play_of(db, batch_id: str):
    from sqlmodel import select

    from world_engine.models import PassPlay

    return db.exec(select(PassPlay).where(PassPlay.batch_id == batch_id)).one()


def sheet_of(db, batch_id: str) -> dict:
    from world_engine.writes.pipeline import read_latest_resolution

    return (read_latest_resolution(play_of(db, batch_id)) or {}).get("fact_sheet") or {}


def loaded(*dice: int):
    """`randint` giving these, in order; one more call fails."""
    left = list(dice)

    def roll(_low, _high):
        if not left:
            raise AssertionError("a die was rolled")
        return left.pop(0)

    return roll


def _resolve(db, batch_id: str, directives=None):
    from world_engine.day_resolve import resolve_steps
    from world_engine.models import Agenda, Character

    play = play_of(db, batch_id)
    return resolve_steps(db.get(Agenda, play.agenda_id), db.get(Character, play.character_id), db, directives=directives)


def rule_dv1() -> None:
    from world_engine.day_directives import DayDirectives, as_json, from_json, kept_from

    made = kept_from({"steps": [{"objective": "a", "dice": [3, 4]}, {"objective": "b", "dice": None}]}, (1, "non"))
    if made != DayDirectives((("a", (3, 4)), ("b", None)), (1, "non")) or from_json(json.loads(json.dumps(as_json(made)))) != made:
        fail(f"DV1: {made} does not survive its JSON")
    if from_json({}) is not None or from_json(as_json(DayDirectives())) is not None:
        fail("DV1: an empty run constrains the day")
    if (made.dice_for(0, "a"), made.dice_for(0, "z"), made.dice_for(1, "b"), made.dice_for(9, "a")) != ((3, 4), None, None, None):
        fail("DV1: dice_for lends a roll to another step")
    from world_engine.cockpit.day_replay import effect_key

    if effect_key("event_creation", {"b": 1, "a": 2, "applied_changes": [3]}) != effect_key("event_creation", {"a": 2, "b": 1}) \
            or effect_key("event_creation", {"a": 1}) == effect_key("event_creation", {"a": 2}):
        fail("DV1: an applied effect is not recognised as its proposal")


def rule_dv2(db, ids) -> None:
    from world_engine import resolution
    from world_engine.cockpit.routes.day import resolve_day
    from world_engine.day_directives import DayDirectives, kept_from

    saved = resolution.randint
    batch = ids["one"] = declare(db, ids)
    try:
        plan(batch, db)
        resolution.randint = loaded(5, 5, 4, 4, 6, 6)
        resolve_day(batch, db)
        sheet = ids["sheet"] = sheet_of(db, batch)
        rolls = [(s["objective"], s["dice"], s["band"]) for s in sheet["steps"]]
        if rolls != [(STEPS[0], [5, 5], "success"), (STEPS[1], [4, 4], "partial"), (STEPS[2], [6, 6], "success")]:
            fail(f"DV2: the fixture day rolled {rolls}")
        resolution.randint = loaded()
        again = _resolve(db, batch, kept_from(sheet, None))
        if [(o.objective, list(o.verdict.dice), o.band) for o in again] != rolls:
            fail(f"DV2: the kept dice gave {[(o.objective, o.verdict, o.band) for o in again]}")
        resolution.randint = loaded(1, 1)
        other = DayDirectives((("autre", (6, 6)), *kept_from(sheet, None).dice[1:]))
        if [o.band for o in _resolve(db, batch, other)] != ["failure"]:
            fail("DV2: another step's dice were used")
        resolution.randint = loaded(6, 6, 6, 6, 6, 6)
        if [o.verdict.dice for o in _resolve(db, batch)] != [(6, 6)] * 3:
            fail("DV2: a day without directives does not roll")
    finally:
        resolution.randint = saved


def rule_dv3(db, ids) -> None:
    from world_engine import resolution
    from world_engine.day_concordance import ConcordanceResult
    from world_engine.day_directives import DayDirectives, kept_from
    from world_engine.day_mutations import emit_mutations
    from world_engine.day_narration import _render_fact_sheet
    from world_engine.day_resolve import freeze_facts
    from world_engine.models import Batch, Character

    saved, resolution.randint = resolution.randint, loaded()
    try:
        outcomes = _resolve(db, ids["one"], kept_from(ids["sheet"], (1, "ce rocher pèse trop lourd pour son rang")))
        if [(o.objective, o.band, o.verdict is None) for o in outcomes] != [
                (STEPS[0], "success", False), (STEPS[1], "blocked", True)]:
            fail(f"DV3: blocked at 1 -> {[(o.objective, o.band) for o in outcomes]}")
        play, character = play_of(db, ids["one"]), db.get(Character, ids["pc"])
        sheet = freeze_facts(outcomes, ConcordanceResult((), (), (), (), ()), db.get(Batch, ids["one"]), character, db)
        if sheet.steps[1].blocked_detail != "ce rocher pèse trop lourd pour son rang" or \
                "ce rocher pèse trop lourd pour son rang" not in _render_fact_sheet(sheet):
            fail(f"DV3: the narrator is told {sheet.steps[1].blocked_detail!r}")
        steps = {m.payload.get("step_id") for m in emit_mutations(outcomes, play, character, db)}
        if steps != {outcomes[0].agenda_step_id}:
            fail("DV3: the blocked step proposes something")
        if [o.band for o in _resolve(db, ids["one"], kept_from(ids["sheet"], (7, "x")))] != ["success", "partial", "success"]:
            fail("DV3: a step the day does not reach changed it")
        db.rollback()
        resolution.randint = loaded(1, 1)
        if [o.band for o in _resolve(db, ids["one"], DayDirectives(blocked=(1, "x")))] != ["failure"]:
            fail("DV3: a day that failed before the step still blocks it")
    finally:
        resolution.randint = saved


def rule_dv4(engine, ids) -> None:
    from sqlmodel import Session, select

    import world_engine.db as dbmod
    from world_engine import resolution
    from world_engine.cockpit import day_replay, day_runner
    from world_engine.cockpit.routes import day as day_route
    from world_engine.day_directives import as_json, kept_from
    from world_engine.journal_db import ensure_journal, open_journal
    from world_engine.models import ProposedMutation
    from world_engine.writes.journal import write_removal, write_run

    given: list[dict] = []
    real_plan, real_resolve, saved = day_route.plan_day, day_route.resolve_day, resolution.randint

    def resolve(batch_id, db, **kwargs):
        given.append(kwargs)
        return real_resolve(batch_id, db, **kwargs)

    def effects(batch: str) -> list:
        with Session(engine) as db:
            return list(db.exec(select(ProposedMutation).where(
                ProposedMutation.pass_play_id == play_of(db, batch).id, ProposedMutation.mutation_type == "agenda_step_change")
                .order_by(ProposedMutation.proposed_at, ProposedMutation.id)).all())

    day_route.plan_day, day_route.resolve_day = plan, resolve
    try:
        for sandbox in (False, True):
            dbmod.IS_SANDBOX = sandbox
            resolution.randint = loaded(5, 5, 6, 6, 5, 5)
            with Session(engine) as db:
                batch = declare(db, ids)
            if day_runner.run_day(batch) is not None or given.pop() != {}:
                fail(f"DV4: a first run, sandbox {sandbox}, failed or was given directives")
        first = effects(batch)
        if [m.status for m in first] != ["applied"] * 3:
            fail(f"DV4: the first run left {[m.status for m in first]}")
            return

        # The same day again, as a replay leaves it: planned, not resolved.
        ensure_journal()
        with Session(engine) as db:
            sheet = sheet_of(db, batch)
            again = declare(db, ids)
            plan(again, db)
        with Session(engine) as db:
            step_ids = [s.id for s in _ordered_steps(db, again)]
        withdrawn = {**first[2].payload, "step_id": step_ids[2]}
        with open_journal() as jdb:
            write_run(jdb, world_ref=ids["world"], batch_ref=again, mode="garder",
                      directives=as_json(kept_from(sheet, None)), narrative="x")
            write_removal(jdb, batch_ref=again, mutation_ref="m", mutation_type="agenda_step_change", label="l", detail=None,
                          payload=withdrawn)
            jdb.commit()
        resolution.randint = loaded()
        if day_runner.run_day(again) is not None:
            fail("DV4: the replayed day failed")
        if not given or given.pop().get("directives") != kept_from(sheet, None):
            fail("DV4: the resolution was not given the version's directives")
        got = [(m.status, (m.creator_notes or "").splitlines()) for m in effects(again)]
        if [s for s, _n in got] != ["applied", "applied", "rejected"] or got[2][1] != [day_replay.WITHDRAWN_NOTE]:
            fail(f"DV4: the withdrawn effect -> {got}")

        # Two effects alike, one withdrawn: one is rejected.
        with Session(engine) as db:
            twin = declare(db, ids)
            day = play_of(db, twin).id
            for _ in range(2):
                db.add(ProposedMutation(world_id=ids["world"], source_type="pass_play", pass_play_id=day, status="proposed",
                                        mutation_type="knowledge_change", payload={"k": 1}, proposed_by="local_ai"))
            db.commit()
            with open_journal() as jdb:
                write_removal(jdb, batch_ref=twin, mutation_ref="m", mutation_type="knowledge_change", label="l", detail=None,
                              payload={"k": 1})
                jdb.commit()
            if day_replay.withdraw_effects(db, day, twin) != 1:
                fail("DV4: one withdrawal rejects two effects alike")
    finally:
        day_route.plan_day, day_route.resolve_day, resolution.randint = real_plan, real_resolve, saved
        dbmod.IS_SANDBOX = False
    tree = ast.parse((PKG / "cockpit" / "day_replay.py").read_text(encoding="utf-8"))
    for name in ("directives_of", "withdraw_effects"):
        func = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name)
        if ast.unparse(func.body[1]) != "require_sandbox()":
            fail(f"DV4: {name} does not start with require_sandbox()")


def _ordered_steps(db, batch_id: str) -> list:
    from sqlmodel import select

    from world_engine.models import AgendaStep

    return list(db.exec(select(AgendaStep).where(AgendaStep.agenda_id == play_of(db, batch_id).agenda_id)
                        .order_by(AgendaStep.step_order)).all())


def main() -> None:
    try:
        engine = fresh_engine()
        from sqlmodel import Session

        with Session(engine) as db:
            ids = fixture(db)
            for rule, args in ((rule_dv1, ()), (rule_dv2, (db, ids)), (rule_dv3, (db, ids))):
                try:
                    rule(*args)
                except Exception as exc:  # noqa: BLE001 -- a crash is a FAILURE
                    fail(f"{rule.__name__} crashed: {exc!r}")
        try:
            rule_dv4(engine, ids)
        except Exception as exc:  # noqa: BLE001
            fail(f"rule_dv4 crashed: {exc!r}")
    except Exception as exc:  # noqa: BLE001
        fail(f"setup crashed: {exc!r}")
    if FAILURES:
        for msg in FAILURES:
            print(f"FAIL: {msg}")
        sys.exit(1)
    print("PASS: day_directives -- DV1-DV4: the kept dice, the blocked step, the withdrawn effects, and nothing for any other day")


if __name__ == "__main__":
    main()

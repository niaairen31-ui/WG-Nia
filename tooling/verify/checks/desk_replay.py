"""G1 check for TICKET-0134 (BRIEF-0134-E) -- « Rejouer la journée » goes back to before the day, puts the accepted corrections back, and opens the day's next version (INV-75).

On `day_directives.py`'s fixture: real days, planned by a stub, resolved for
real by `run_day`, with a scripted narrator and loaded dice.

RP1 -- the door. Outside the sandbox the four routes answer 403; `replay`
   starts with `require_sandbox()`; only `routes/desk_replay.py` imports it;
   it restores inside `no_day_running()` (AST).
RP2 -- « garder ». After a day with accepted corrections (a new character, a
   fact on him, a rename, an impossible action), a rewritten passage, a
   withdrawn effect, and a person dropped: the replay gives the same dice
   without a roll, the second step blocked with the reason, the withdrawn
   effect rejected, the world holding each correction once, the dropped
   person dropped, the day's first effects gone. A fact proposed on the new
   character follows him to his new id.
RP3 -- the versions: the new one shows no old comment, no old rewrite and
   the carried corrections; the replaced one keeps its text and its thread;
   answering an old proposal is a 409; the journal keeps every row.
RP4 -- again, twice. A second « garder » does not apply twice what its
   snapshot holds; « refaire » then plans anew, carries the corrections once
   each, refuses the impossible action as `PLAN_GONE`, forgets the
   withdrawn effect, and rolls.
RP5 -- what no longer passes: a correction whose fact is born after the
   snapshot stays `proposed` with its reason, and the day runs all the
   same; a person of the day tied to a fiche is tied again on the same
   plan, and not on a new one.
RP6 -- refusals leave both files as they were: no snapshot, another day
   declared since, the schema moved, a day being computed, a published day,
   a busy database.
RP7 -- `GET .../rejouer` says what waits, what is kept and what is lost, and
   never a payload nor a directive; « Remettre » undoes « Retirer »; an
   effect not applied cannot be withdrawn.

RP8 -- (TICKET-0137) a schedule accepted on a day is told to its narrator once
   replayed, on the same plan and on a new one, and is held once.

Fresh temp databases; the worker thread is never started; no Ollama.
"""
from __future__ import annotations

import ast
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import day_directives as dv  # noqa: E402 -- the fixture and the loaded dice

PKG = dv.PKG
FAILURES: list[str] = []
WHY = "ce rocher pèse trop lourd"


def fail(msg: str) -> None:
    FAILURES.append(msg)


class Game:
    """The client, and the worker run by hand."""

    def __init__(self, engine, client, ids) -> None:
        self.engine, self.client, self.ids = engine, client, ids

    def session(self):
        from sqlmodel import Session

        return Session(self.engine)

    def work(self, *dice: int) -> None:
        """Run every queued day with these dice, and no other."""
        from world_engine import resolution
        from world_engine.cockpit import day_runner

        resolution.randint = dv.loaded(*dice)
        while day_runner.queued_count():
            batch = day_runner._QUEUE.get()
            failed = day_runner.run_day(batch)
            if failed:
                with self.session() as db:
                    from world_engine.day_run_reads import latest_failure

                    fail(f"a day failed: {failed}, {latest_failure(db, dv.play_of(db, batch).id).reason}")

    def day(self, *dice: int) -> str:
        from world_engine.cockpit.day_runner import enqueue_day

        with self.session() as db:
            batch = dv.declare(db, self.ids)
        enqueue_day(batch)
        self.work(*dice)
        return batch

    def post(self, path: str, body=None):
        return self.client.post("/api/desk/" + path, json=body or {})

    def state(self, batch: str) -> dict:
        return self.client.get(f"/api/desk/jour/{batch}/rejouer").json()

    def desk(self, batch: str) -> dict:
        return self.client.get(f"/api/desk/jour/{batch}").json()

    def propose(self, batch: str, kind: str, payload: dict, **texts) -> str:
        from world_engine.journal_db import open_journal
        from world_engine.writes.journal import write_proposal

        with open_journal() as jdb:
            row = write_proposal(jdb, world_ref=self.ids["world"], batch_ref=batch, kind=kind, title=kind, payload=payload,
                                 **texts)
            jdb.commit()
            return row.id

    def accept(self, batch: str, kind: str, payload: dict, **texts) -> str:
        """Propose, accept, and give the proposal's `result_ref`."""
        from world_engine.journal_db import open_journal
        from world_engine.models.journal import DeskProposal

        made = self.propose(batch, kind, payload, **texts)
        answer = self.post(f"propositions/{made}/accepter")
        if answer.status_code != 200:
            fail(f"{kind} was not accepted: {answer.text[:200]}")
        with open_journal() as jdb:
            return jdb.get(DeskProposal, made).result_ref

    def comment(self, batch: str, text: str) -> None:
        from world_engine.journal_db import open_journal
        from world_engine.writes.journal import set_comment_status, write_comment

        with open_journal() as jdb:
            row = write_comment(jdb, world_ref=self.ids["world"], world_name="Aestia", character_ref=self.ids["pc"],
                                character_name="Brakk", batch_ref=batch, day_number=1, body=text)
            set_comment_status(jdb, row, "ready")
            jdb.commit()

    def effects(self, batch: str) -> list:
        from sqlmodel import select

        from world_engine.models import ProposedMutation

        with self.session() as db:
            return list(db.exec(select(ProposedMutation).where(
                ProposedMutation.pass_play_id == dv.play_of(db, batch).id).order_by(
                ProposedMutation.proposed_at, ProposedMutation.id)).all())

    def steps(self, batch: str) -> list:
        with self.session() as db:
            return [(s["objective"], s["dice"], s["band"]) for s in dv.sheet_of(db, batch).get("steps", [])]

    def named(self, name: str) -> list[str]:
        from sqlmodel import select

        from world_engine.models import Entity

        with self.session() as db:
            return [e.id for e in db.exec(select(Entity).where(Entity.name == name, Entity.status == "active")).all()]

    def facts(self, entity_id: str, facet: str) -> list[str]:
        from world_engine.facet_reads import facts_of

        with self.session() as db:
            return [r.content for r in facts_of(db, entity_id=entity_id, facets=(facet,))]


def _draft(name: str) -> dict:
    return {"public": {"name": name, "physical_tier": 1, "faction_id": None, "goals": {"long": "Voir la mer", "shorts": []}},
            "secret": {"knowledge": [], "shared_with": []},
            "facets": {"description": "Un vendeur.", "physique": "Grand.", "histoire": [], "aversion": [], "creator_meta": ""},
            "world": {"states": [], "links": [], "same_as": None, "to_create": []}}


def rule_rp1(game) -> None:
    import world_engine.db as dbmod
    from world_engine.cockpit.routes.desk_replay import router
    from world_engine.sandbox import SANDBOX_ONLY_MESSAGE

    dbmod.IS_SANDBOX = False
    for route in router.routes:
        path = route.path.format(batch_id="x", mutation_id="x")
        answer = game.client.request(sorted(route.methods)[0], path, json={"mode": "garder"})
        if answer.status_code != 403 or answer.json()["detail"] != SANDBOX_ONLY_MESSAGE:
            fail(f"RP1: {path} outside the sandbox -> {answer.status_code}")
    if len(router.routes) != 4:
        fail(f"RP1: {len(router.routes)} route(s)")
    dbmod.IS_SANDBOX = True
    tree = ast.parse((PKG / "cockpit" / "desk_replay.py").read_text(encoding="utf-8"))
    functions = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
    if ast.unparse(functions["replay"].body[1]) != "require_sandbox()":
        fail("RP1: replay does not start with require_sandbox()")
    held = [w for w in ast.walk(functions["replay"]) if isinstance(w, ast.With)
            and ast.unparse(w.items[0]) == "no_day_running()" and "_replay(" in ast.unparse(w)]
    callers = {f for f, n in functions.items() for c in ast.walk(n)
               if isinstance(c, ast.Call) and ast.unparse(c.func) in ("_replay", "restore")}
    if len(held) != 1 or callers != {"replay", "_replay"}:
        fail(f"RP1: the restore is not held under the worker's lock ({sorted(callers)})")
    users = {p.relative_to(PKG).as_posix() for p in PKG.rglob("*.py") for n in ast.walk(ast.parse(p.read_text(encoding="utf-8")))
             if isinstance(n, ast.ImportFrom) and (n.module or "").endswith("desk_replay") and any(a.name == "replay" for a in n.names)}
    if users != {"cockpit/routes/desk_replay.py"}:
        fail(f"RP1: replay is imported by {sorted(users)}")


def _corrected_day(game) -> str:
    """One day, read, corrected in every way a replay carries."""
    batch = game.ids["batch"] = game.day(5, 5, 4, 4, 6, 6)
    germs = [m for m in game.effects(batch) if m.mutation_type == "entity_creation"]
    game.comment(batch, "un vieux commentaire")
    jorel = game.accept(batch, "personnage_creer", {"draft": _draft("Jorel"), "mutation_id": None, "location_id": game.ids["place"]})
    game.accept(batch, "fait_ajouter", {"entity_id": jorel, "facet": "tenue", "content": "Un tablier rouge."})
    game.accept(batch, "renommer", {"entity_id": game.ids["odo"], "name": "Odon"})
    game.accept(batch, "action_impossible", {"position": 1, "reason": WHY}, passage_number=2, note="attend")
    game.accept(batch, "passage", {"number": 1, "text": "x"}, before_text="x", after_text="[RÉUSSITE] Réécrit.", passage_number=1)
    if game.post(f"jour/{batch}/personnes/{germs[0].id}/ecarter").status_code != 200:
        fail("RP2: the person was not dropped")
    first = next(m for m in game.effects(batch) if m.mutation_type == "agenda_step_change")
    if game.post(f"jour/{batch}/effets/{first.id}/retirer").status_code != 200:
        fail("RP2: the effect was not withdrawn")
    return batch


def rule_rp2(game) -> None:
    from world_engine.cockpit.day_replay import WITHDRAWN_NOTE

    batch = _corrected_day(game)
    before = {m.id for m in game.effects(batch) if m.mutation_type != "entity_creation"}
    old = game.named("Jorel")
    answer = game.post(f"jour/{batch}/rejouer", {"mode": "garder"})
    if answer.status_code != 200 or answer.json() != {"ok": True, "generation": 2}:
        fail(f"RP2: « Rejouer » -> {answer.status_code} {answer.text[:300]}")
        return
    game.work()
    if game.steps(batch) != [(dv.STEPS[0], [5, 5], "success"), (dv.STEPS[1], None, "blocked")]:
        fail(f"RP2: the steps are {game.steps(batch)}")
    if WHY not in dv.HEARD[-1]:
        fail("RP2: the narrator was not told why")
    after = [m for m in game.effects(batch) if m.mutation_type != "entity_creation"]
    if before & {m.id for m in after} or [(m.mutation_type, m.status, m.creator_notes) for m in after] != [
            ("agenda_step_change", "rejected", WITHDRAWN_NOTE)]:
        fail(f"RP2: the effects are {[(m.mutation_type, m.status, m.creator_notes) for m in after]}")
    new = game.named("Jorel")
    if len(new) != 1 or new == old or game.facts(new[0], "tenue") != ["Un tablier rouge."]:
        fail(f"RP2: Jorel is {new} (was {old}), dressed {[game.facts(i, 'tenue') for i in new]}")
    if game.named("Odon") != [game.ids["odo"]] or game.named("Odo"):
        fail("RP2: the rename was not put back")
    if [m.status for m in game.effects(batch) if m.mutation_type == "entity_creation"] != ["rejected"]:
        fail("RP2: the dropped person is back")


def rule_rp3(game) -> None:
    from sqlmodel import select

    from world_engine.cockpit.routes.desk import OLD_VERSION
    from world_engine.journal_db import open_journal
    from world_engine.models.journal import DeskProposal

    batch = game.ids["batch"]
    desk, state = game.desk(batch), game.state(batch)
    if desk["comments"] or any(p["original"] for p in desk["passages"]) or desk["corrected_text"] is not None:
        fail(f"RP3: the new version shows the old one's: {desk['comments']}, {desk['passages']}")
    if [(p["kind"], p["status"]) for p in state["carried"]] != [
            (k, "accepted") for k in ("personnage_creer", "fait_ajouter", "renommer", "action_impossible")]:
        fail(f"RP3: carried {[(p['kind'], p['status'], p['error']) for p in state['carried']]}")
    if any(p["note"] for p in state["carried"]):
        fail("RP3: a carried block still says it waits for a replay")
    version = (state["versions"] or [{}])[0]
    if [v["generation"] for v in state["versions"]] != [1] or version["passages"][0] != "[RÉUSSITE] Réécrit." \
            or len(version["passages"]) != 3 or [c["body"] for c in version["comments"]] != ["un vieux commentaire"]:
        fail(f"RP3: the replaced version reads {state['versions']}")
    if state["waiting"] or state["generation"] != 2:
        fail(f"RP3: {state['waiting']} change(s) still wait")
    with open_journal() as jdb:
        rows = jdb.exec(select(DeskProposal).where(DeskProposal.batch_ref == batch)).all()
        if len(rows) != 9:
            fail(f"RP3: the journal holds {len(rows)} proposals")
        late = DeskProposal(world_ref="w", batch_ref=batch, generation=1, kind="renommer", title="t", payload={})
        jdb.add(late)
        jdb.commit()
        answer = game.post(f"propositions/{late.id}/accepter")
        if answer.status_code != 409 or answer.json()["detail"] != OLD_VERSION:
            fail(f"RP3: an old proposal -> {answer.status_code} {answer.text[:100]}")


def rule_rp4(game) -> None:
    from world_engine.cockpit.desk_replay import PLAN_GONE

    batch = game.ids["batch"]
    held = game.named("Jorel")
    game.post(f"jour/{batch}/rejouer", {"mode": "garder"})
    game.work()
    if game.named("Jorel") != held or game.facts(held[0], "tenue") != ["Un tablier rouge."] or len(game.steps(batch)) != 2:
        fail(f"RP4: replayed again, Jorel is {game.named('Jorel')}, dressed {game.facts(held[0], 'tenue')}, "
             f"steps {game.steps(batch)}")
    answer = game.post(f"jour/{batch}/rejouer", {"mode": "refaire"})
    if answer.status_code != 200 or answer.json()["generation"] != 4:
        fail(f"RP4: « refaire » -> {answer.status_code} {answer.text[:200]}")
    game.work(6, 6, 6, 6, 6, 6)
    if [d for _o, d, _b in game.steps(batch)] != [[6, 6]] * 3:
        fail(f"RP4: « refaire » gives {game.steps(batch)}")
    jorel, state = game.named("Jorel"), game.state(batch)
    if len(jorel) != 1 or jorel == held or game.facts(jorel[0], "tenue") != ["Un tablier rouge."] or \
            game.named("Odon") != [game.ids["odo"]]:
        fail(f"RP4: after « refaire », Jorel is {jorel}, dressed {[game.facts(i, 'tenue') for i in jorel]}")
    got = [(p["status"], p["error"]) for p in state["carried"] if p["kind"] == "action_impossible"]
    if got != [("refused", PLAN_GONE)] or state["withdrawn"]:
        fail(f"RP4: the impossible action is {got}, withdrawn {state['withdrawn']}")
    if [m.status for m in game.effects(batch) if m.mutation_type == "agenda_step_change"] != ["applied"] * 3:
        fail("RP4: an effect of the new plan was withdrawn")


def rule_rp5(game) -> None:
    from world_engine.writes import add_entity_fact

    batch = game.day(5, 5, 5, 5, 5, 5)
    with game.session() as db:
        fact = add_entity_fact(db, entity_id=game.ids["odo"], facet="tenue", content="Une cape.", created_by="creator_crud").id
        db.commit()
    game.accept(batch, "fait_modifier", {"fact_id": fact, "content": "Une cape verte."}, before_text="Une cape.")
    game.accept(batch, "renommer", {"entity_id": game.ids["odo"], "name": "Odilon"})
    germ = next(m for m in game.effects(batch) if m.mutation_type == "entity_creation")
    game.accept(batch, "personnage_rattacher", {"mutation_id": germ.id, "entity_id": game.ids["odo"]})
    game.post(f"jour/{batch}/rejouer", {"mode": "garder"})
    game.work()
    got = [(p["status"], bool(p["error"])) for p in game.state(batch)["carried"]]
    if got != [("proposed", True), ("accepted", False), ("accepted", False)] or not game.named("Odilon") or len(game.steps(batch)) != 3:
        fail(f"RP5: {got}, {game.steps(batch)}")
    if game.desk(batch)["undecided"] != 1:
        fail("RP5: what did not pass is not said to wait")
    if [m.status for m in game.effects(batch) if m.mutation_type == "entity_creation"] != ["applied"]:
        fail("RP5: the day's person is no longer tied to his fiche")
    game.post(f"jour/{batch}/rejouer", {"mode": "refaire"})
    game.work(5, 5, 5, 5, 5, 5)
    got = [(p["kind"], p["status"], bool(p["error"])) for p in game.state(batch)["carried"]]
    if got != [("renommer", "accepted", False), ("personnage_rattacher", "proposed", True)]:
        fail(f"RP5: on a new plan, {got}")


def _both(game) -> tuple:
    from sqlmodel import SQLModel

    from world_engine.journal_db import journal_path
    from world_engine.models.journal import JOURNAL_METADATA

    import sqlite3

    with game.engine.connect() as con:
        world = {n: sorted(map(repr, con.execute(t.select()).all())) for n, t in SQLModel.metadata.tables.items()}
    con = sqlite3.connect(journal_path())
    journal = {n: sorted(con.execute(f"SELECT * FROM {n}").fetchall(), key=repr) for n in JOURNAL_METADATA.tables}
    con.close()
    return world, journal


def rule_rp6(game) -> None:
    from datetime import UTC, datetime

    from world_engine import day_snapshot as snap
    from world_engine.cockpit import day_runner, desk_replay
    from world_engine.models import SchemaMeta

    batch = game.day(5, 5, 5, 5, 5, 5)
    game.accept(batch, "renommer", {"entity_id": game.ids["odo"], "name": "Odule"})

    def refused(label: str, message: str) -> None:
        before = _both(game)
        answer = game.post(f"jour/{batch}/rejouer", {"mode": "garder"})
        if answer.status_code != 409 or answer.json()["detail"] != message or _both(game) != before:
            fail(f"RP6: {label} -> {answer.status_code} {answer.text[:200]}, unchanged {_both(game) == before}")
        if day_runner.queued_count():
            fail(f"RP6: {label} queued a day")

    with day_runner.no_day_running():
        refused("a day being computed", "Une journée est en calcul : attends qu'elle finisse.")
    saved, snap.RESTORE_TIMEOUT_SECONDS = snap.RESTORE_TIMEOUT_SECONDS, 0.3
    with game.session() as db:
        db.connection().exec_driver_sql("UPDATE world SET name = name")
        refused("a busy database", "La base est restée occupée : rien n'a été restauré. Réessaie.")
        db.rollback()
    snap.RESTORE_TIMEOUT_SECONDS = saved
    with game.session() as db:
        row = SchemaMeta(static_version="v9.99")
        db.add(row)
        db.commit()
        refused("the schema moved", desk_replay.SCHEMA_MOVED)
        db.delete(row)
        db.commit()
    with game.session() as db:
        other = dv.declare(db, game.ids)
        refused("another day", desk_replay.OTHER_DAY)
        db.delete(dv.play_of(db, other))
        db.commit()
    path = snap.latest(batch, "resolve").path
    kept = path.read_bytes()
    path.unlink()
    refused("no snapshot", desk_replay.NO_SNAPSHOT)
    path.write_bytes(kept)
    if game.state(batch)["refusals"] != {"garder": None, "refaire": None}:
        fail(f"RP6: put right, the day is still refused: {game.state(batch)['refusals']}")
    with game.session() as db:
        dv.play_of(db, batch).published_at = datetime.now(UTC)
        db.commit()
    refused("a published day", "Cette journée n'est plus à corriger.")


def rule_rp7(game) -> None:
    batch = game.day(5, 5, 5, 5, 5, 5)
    effect = next(m for m in game.effects(batch) if m.mutation_type == "agenda_step_change")
    germ = next(m for m in game.effects(batch) if m.mutation_type == "entity_creation")
    if game.post(f"jour/{batch}/effets/{germ.id}/retirer").status_code != 409:
        fail("RP7: a person of the day can be withdrawn as an effect")
    for _ in range(2):
        game.post(f"jour/{batch}/effets/{effect.id}/retirer")
    game.accept(batch, "action_impossible", {"position": 0, "reason": "SECRETMOT"}, passage_number=1)
    game.accept(batch, "passage", {"number": 1, "text": "x"}, after_text="[RÉUSSITE] y", passage_number=1)
    game.propose(batch, "renommer", {"entity_id": game.ids["odo"], "name": "Z"})
    state = game.state(batch)
    if (state["waiting"], state["kept"], state["lost"]) != (
            2, {"corrections": ["action_impossible"], "removals": [f"Étape d'un plan — {effect.rationale}"]}, {"passages": 1, "undecided": 1}):
        fail(f"RP7: {state['waiting']} wait, kept {state['kept']}, lost {state['lost']}")
    if [w["mutation_id"] for w in state["withdrawn"]] != [effect.id]:
        fail(f"RP7: withdrawn {state['withdrawn']}")
    if any(word in str(state) for word in ("payload", "directives", "SECRETMOT")):
        fail("RP7: the page is given a payload or a directive")
    if game.post(f"jour/{batch}/effets/{effect.id}/remettre").status_code != 200 or game.state(batch)["withdrawn"] or \
            game.post(f"jour/{batch}/effets/{effect.id}/remettre").status_code != 404:
        fail("RP7: « Remettre » does not undo « Retirer »")


def rule_rp8(game) -> None:
    from sqlmodel import select

    from world_engine.models import NpcSchedule

    batch = game.day(5, 5, 5, 5, 5, 5)
    name = next(n for n in ("Odule", "Odilon", "Odon", "Odo") if game.named(n) == [game.ids["odo"]])
    if "Présences habituelles" in dv.HEARD[-1]:
        fail("RP8: the day already knows a schedule")
    game.accept(batch, "horaire", {"entity_id": game.ids["odo"], "phases": ["matin"], "location_ids": [game.ids["place"]],
                                   "occupation": "Donne la moulée"}, before_text="Matin : rien de prévu")
    line = f"- {name} — le matin, « Marché » : Donne la moulée"
    for mode, dice in (("garder", ()), ("refaire", (5, 5, 5, 5, 5, 5))):
        game.post(f"jour/{batch}/rejouer", {"mode": mode})
        game.work(*dice)
        with game.session() as db:
            held = [(r.phase, r.location_id) for r in db.exec(select(NpcSchedule)).all()]
        if line not in dv.HEARD[-1] or held != [("matin", game.ids["place"])]:
            fail(f"RP8: « {mode} » holds {held}, tells {dv.HEARD[-1]!r}, carried {game.state(batch)['carried']}")


def main() -> None:
    try:
        engine = dv.fresh_engine()
        from fastapi.testclient import TestClient
        from sqlmodel import Session

        import world_engine.db as dbmod
        from world_engine.cockpit.app import app
        from world_engine.cockpit.routes import day as day_route
        from world_engine.journal_db import ensure_journal

        with Session(engine) as db:
            ids = dv.fixture(db)
        ensure_journal()
        day_route.plan_day = dv.plan
        dbmod.IS_SANDBOX = True
        game = Game(engine, TestClient(app, base_url="http://127.0.0.1"), ids)
        for rule in (rule_rp1, rule_rp2, rule_rp3, rule_rp4, rule_rp5, rule_rp6, rule_rp7, rule_rp8):
            try:
                rule(game)
            except Exception as exc:  # noqa: BLE001 -- a crash is a FAILURE
                import traceback
                fail(f"{rule.__name__} crashed: {exc!r} {traceback.format_exc().splitlines()[-3:]}")
    except Exception as exc:  # noqa: BLE001
        fail(f"setup crashed: {exc!r}")
    if FAILURES:
        for msg in FAILURES:
            print(f"FAIL: {msg}")
        sys.exit(1)
    print("PASS: desk_replay -- RP1-RP8: the way back, the corrections put back once, the versions, and refusals that change nothing")


if __name__ == "__main__":
    main()

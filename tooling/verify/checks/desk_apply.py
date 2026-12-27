"""G1 check for TICKET-0133 (BRIEF-0133-D) -- a proposal reaches the world only by the creator's click, in the sandbox only, through the creator's own paths (INV-74).

Through `TestClient(app)`, on `desk_agent.py`'s fixture and scripted model.

DP1 -- the door. `APPLIERS`' keys equal the closed list; `accept`'s first
   statement after its docstring is `require_sandbox()`; it is the only
   function naming `APPLIERS`, and only `routes/desk.py` and the replay
   (`cockpit/desk_replay.py`) import it (AST). Outside the sandbox every route of `routes/desk.py` answers 403.
DP2 -- every kind applied, read back from the world: a passage changes the
   day's corrected text and no table; an impossible action changes no table
   (the replay reads it); a fact changed keeps its id, with
   « correction » in its history; a fact added with its facet's scope, one
   added to the world with a `world` default; a fact removed; a rename that
   keeps `internal_name`, `is_public` and the place; a relation created,
   then changed keeping its notes; a character created with its germ
   applied; a germ tied to an existing fiche.
DP6 -- (TICKET-0137) the schedule, before DP2's renames: an unsaid place is
   answered through the route, « sans lieu fixe » then takes several ticked
   options and refuses none, a foreign one and a mix; the moment named is
   replaced, the others stay; the same occupation is opened once; a place
   alone keeps the occupation; a schedule changed since is refused, the world
   as it was.
DP3 -- refusals leave the proposal `proposed` with a reason and the world as
   it was: a fact changed since, a name taken since, a germ already
   treated. A second answer is a 409.
DP4 -- « Tout accepter » applies each open proposal of the comment; a refused
   one does not stop the next. « Relancer » closes what was left open.
DP5 -- the day. `GET /api/desk/jour` gives the corrected passages with their
   originals, the open germs, `undecided`; « Pas de fiche » rejects a germ;
   the corrected text publishes, and the day then refuses a comment (409).

Fresh temp databases; no Ollama.
"""
from __future__ import annotations

import ast
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import desk_agent as da  # noqa: E402 -- the fixture and the scripted model

PKG = da.PKG
APPLY = PKG / "cockpit" / "desk_apply.py"
ROUTES = PKG / "cockpit" / "routes" / "desk.py"
FAILURES: list[str] = []


def fail(msg: str) -> None:
    FAILURES.append(msg)


class Desk:
    def __init__(self, client, ids) -> None:
        self.client, self.ids = client, ids

    def post(self, path: str, body=None):
        return self.client.post("/api/desk/" + path, json=body or {})

    def comment(self, text: str, answers: list, number=1) -> dict:
        da.script(*answers)
        answer = self.post("commentaires", {"batch_id": self.ids["batch"], "text": text, "passage_number": number})
        if answer.status_code != 200 or da.SCRIPT:
            fail(f"« {text} » -> {answer.status_code} {answer.text[:200]}, script left {da.SCRIPT}")
        da.SCRIPT.clear()
        return answer.json()

    def accept(self, comment: dict, index: int = 0):
        return self.post(f"propositions/{comment['proposals'][index]['id']}/accepter")

    def apply(self, text: str, answers: list, number=1) -> dict:
        made = self.comment(text, answers, number)
        answer = self.accept(made)
        if answer.status_code != 200 or answer.json()["status"] != "accepted":
            fail(f"« {text} » was not accepted: {answer.status_code} {answer.text[:200]}")
        return made

    def day(self) -> dict:
        return self.client.get(f"/api/desk/jour/{self.ids['batch']}").json()


def rule_dp1(client, ids) -> None:
    import world_engine.db as dbmod
    from world_engine.cockpit.desk_apply import APPLIERS
    from world_engine.cockpit.routes.desk import router
    from world_engine.desk_kinds import DESK_KINDS
    from world_engine.sandbox import SANDBOX_ONLY_MESSAGE

    if set(APPLIERS) != {k.key for k in DESK_KINDS}:
        fail(f"DP1: APPLIERS holds {sorted(APPLIERS)}")
    tree = ast.parse(APPLY.read_text(encoding="utf-8"))
    functions = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
    body = functions["accept"].body
    if ast.unparse(body[1]) != "require_sandbox()":
        fail(f"DP1: accept starts with {ast.unparse(body[1])!r}")
    users = [n for n, f in functions.items() if any(isinstance(x, ast.Name) and x.id == "APPLIERS" for x in ast.walk(f))]
    if users != ["accept"]:
        fail(f"DP1: {users} read APPLIERS")
    callers = {p.relative_to(PKG).as_posix() for p in PKG.rglob("*.py")
               for n in ast.walk(ast.parse(p.read_text(encoding="utf-8")))
               if isinstance(n, ast.ImportFrom) and (n.module or "").endswith("desk_apply")}
    if callers != {ROUTES.relative_to(PKG).as_posix(), "cockpit/desk_replay.py"}:
        fail(f"DP1: desk_apply is imported by {sorted(callers)}")
    dbmod.IS_SANDBOX = False
    routes = [r for r in router.routes]
    for route in routes:
        path = route.path.format(**dict.fromkeys(("batch_id", "comment_id", "proposal_id", "mutation_id"), "x"))
        answer = client.request(sorted(route.methods)[0], path, json={})
        if answer.status_code != 403 or answer.json()["detail"] != SANDBOX_ONLY_MESSAGE:
            fail(f"DP1: {path} outside the sandbox -> {answer.status_code}")
    if len(routes) < 11:
        fail(f"DP1: {len(routes)} route(s) read")
    dbmod.IS_SANDBOX = True


def _rows(engine, model, *where) -> list:
    from sqlmodel import Session, select

    with Session(engine) as db:
        return list(db.exec(select(model).where(*where)).all())


def _texts(engine, entity_id: str, facet: str) -> list[str]:
    from sqlmodel import Session

    from world_engine.facet_reads import facts_of

    with Session(engine) as db:
        return [r.content for r in facts_of(db, entity_id=entity_id, facets=(facet,))]


def rule_dp2(engine, desk, ids) -> None:
    from sqlmodel import Session

    from world_engine.models import Character, Entity, Fact, FactDefault, ProposedMutation, Relation

    before = da._snapshot(engine)
    desk.apply("mieux", ["passage", "aucun", {"texte": "Ailin attend, trempée."}])
    if da._snapshot(engine) != before or desk.day()["corrected_text"] != f"[RÉUSSITE] Ailin attend, trempée.\n\n{da.P2}":
        fail(f"DP2: a passage gives {desk.day()['corrected_text']!r}")
    desk.apply("impossible", ["action_impossible", dict(da.RULE)], 2)
    if da._snapshot(engine) != before:
        fail("DP2: accepting an impossible action changed the world")

    desk.apply("rouge", ["fait_modifier", "Ailin", "cape", {"texte": "Une cape rouge."}, "non"])
    fact = _rows(engine, Fact, Fact.id == ids["cape"])[0]
    if _texts(engine, ids["ailin"], "tenue") != ["Une cape rouge."] or (fact.change_history or [{}])[-1].get("kind") != "correction":
        fail(f"DP2: the outfit reads {_texts(engine, ids['ailin'], 'tenue')}, history {fact.change_history}")

    desk.apply("petite", ["fait_ajouter", "Ailin", "Physique.", {"texte": "Petite."}, "non"])
    added = _rows(engine, Fact, Fact.facet == "physique")
    if len(added) != 1 or [d.scope_type for d in _rows(engine, FactDefault, FactDefault.fact_id == added[0].id)] != ["rencontre"]:
        fail("DP2: the added fact or its scope is wrong")
    desk.apply("cher", ["fait_ajouter", "Le monde", {"texte": "Tout coûte cher."}], None)
    known = _rows(engine, Fact, Fact.facet == "information")
    if len(known) != 1 or [d.scope_type for d in _rows(engine, FactDefault, FactDefault.fact_id == known[0].id)] != ["world"]:
        fail("DP2: the world's fact or its scope is wrong")
    desk.apply("feu", ["fait_retirer", "Ailin", "feu", "non"])
    if _rows(engine, Fact, Fact.id == ids["feu"]):
        fail("DP2: the removed fact is still there")

    with Session(engine) as db:
        ailin = db.get(Entity, ids["ailin"])
        ailin.internal_name, ailin.is_public = "A-1", False
        db.add(ailin)
        db.commit()
    desk.apply("Aylin", ["renommer", "Ailin", {"nom": "Aylin"}, "non"])
    ailin, body = _rows(engine, Entity, Entity.id == ids["ailin"])[0], _rows(engine, Character, Character.id == ids["ailin"])[0]
    if (ailin.name, ailin.internal_name, ailin.is_public, ailin.status, body.current_location_id) != \
            ("Aylin", "A-1", False, "active", ids["place"]):
        fail(f"DP2: the rename left {ailin.name}, {ailin.internal_name}, {ailin.is_public}, {ailin.status}")

    desk.apply("peur", ["relation", "Aylin", "Millys", "fear", "forte", "non"])
    with Session(engine) as db:
        row = db.exec(__import__("sqlmodel").select(Relation)).one()
        row.notes = "note"
        db.add(row)
        db.commit()
    desk.apply("alliée", ["relation", "Aylin", "Millys", "ally", "faible", "non"])
    got = [(r.entity_a_id, r.type, r.intensity, r.notes) for r in _rows(engine, Relation)]
    if got != [(ids["ailin"], "ally", 25, "note")]:
        fail(f"DP2: the relation is {got}")

    desk.apply("une fiche", ["personnage_creer", "un garde"], 2)
    made = _rows(engine, Entity, Entity.name == "Jorel")
    germ = _rows(engine, ProposedMutation, ProposedMutation.id == ids["un garde"])[0]
    if len(made) != 1 or germ.status != "applied" or germ.payload.get("created_entity_id") != made[0].id:
        fail(f"DP2: the character gives {len(made)} fiche(s), germ {germ.status}")
    desk.apply("c'est Aylin", ["personnage_rattacher", "un porteur", "Aylin", "non"], 2)
    germ = _rows(engine, ProposedMutation, ProposedMutation.id == ids["un porteur"])[0]
    if germ.status != "applied" or germ.target_id != ids["ailin"]:
        fail(f"DP2: the tied germ is {germ.status}")


def rule_dp6(engine, desk, ids) -> None:
    from sqlmodel import Session

    from world_engine.models import NpcGoal, NpcSchedule
    from world_engine.writes import write_npc_schedule

    def slots() -> list:
        names = {ids["place"]: "Atelier", ids["yard"]: "Cour", ids["cell"]: "Cellule"}
        words = {g.id: g.description for g in _rows(engine, NpcGoal)}
        return sorted((r.phase, names[r.location_id], words.get(r.standing_goal_id))
                      for r in _rows(engine, NpcSchedule, NpcSchedule.npc_id == ids["ailin"]))

    desk.apply("le matin, elle balaie la Cour", ["horaire", "Ailin", "matin", "Cour", {"occupation": "Balaie."}], None)
    asked = desk.comment("elle balaie", ["horaire", "Ailin", "soir"], None)
    if not asked["question"] or asked["question"]["multiple"]:
        fail(f"DP6: an unsaid place gives {asked['question']}")
        return
    free = asked["question"]["options"][-1]["id"]
    path = f"commentaires/{asked['id']}/repondre"
    both = desk.post(path, {"option_ids": [o["id"] for o in asked["question"]["options"]]})
    if len(asked["question"]["options"]) < 2 or both.status_code != 422:
        fail(f"DP6: several answers to a question of one -> {both.status_code}")
    many = desk.post(path, {"option_id": free}).json()["question"]
    ticks = {o["label"]: o["id"] for o in many["options"]}
    refused = [desk.post(path, body).status_code for body in ({}, {"option_ids": [free]}, {"option_ids": [ticks["Cour"], free]})]
    if not many["multiple"] or refused != [422, 422, 422]:
        fail(f"DP6: the places are asked with {many['multiple']}, bad answers give {refused}")
    da.script({"occupation": "Balaie"})
    made = desk.post(path, {"option_ids": [ticks["Cour"], ticks["Cellule (Aile)"]]}).json()
    if desk.accept(made).json().get("status") != "accepted":
        fail("DP6: the schedule without a fixed place was not accepted")
    want = [("matin", "Cour", "Balaie"), ("soir", "Cellule", "Balaie"), ("soir", "Cour", "Balaie")]
    if slots() != want or len(_rows(engine, NpcGoal, NpcGoal.npc_id == ids["ailin"])) != 1:
        fail(f"DP6: the schedule holds {slots()}, {len(_rows(engine, NpcGoal))} occupation(s)")
    desk.apply("le matin, elle est à l'Atelier", ["horaire", "Ailin", "matin", "Atelier", {"occupation": ""}], None)
    if slots() != [("matin", "Atelier", "Balaie"), *want[1:]]:
        fail(f"DP6: a place alone gives {slots()}")

    late = desk.comment("le matin, elle dort dans la Cour", ["horaire", "Ailin", "matin", "Cour", {"occupation": "Dort"}], None)
    with Session(engine) as db:
        write_npc_schedule(db, world_id=ids["world"], npc_id=ids["ailin"], rows=[], changed_by="x")
        db.commit()
    before, answer = da._snapshot(engine), desk.accept(late)
    if answer.status_code != 409 or da._snapshot(engine) != before:
        fail(f"DP6: a schedule changed since -> {answer.status_code}")
    desk.post(f"propositions/{late['proposals'][0]['id']}/refuser")


def rule_dp3(engine, desk, ids) -> None:
    from sqlmodel import Session

    from world_engine.writes import edit_entity_fact

    late = desk.comment("verte", ["fait_modifier", "Aylin", "cape", {"texte": "Une cape verte."}, "non"])
    with Session(engine) as db:
        edit_entity_fact(db, fact_id=ids["cape"], content="Une cape noire.", changed_by="x", kind="correction")
        db.commit()
    named = desk.comment("Bram", ["renommer", "Aylin", {"nom": "Bram"}, "non"])
    with Session(engine) as db:
        da.entity(db, "character", "Bram", character_type="npc")
    before = da._snapshot(engine)
    for label, made in (("a fact changed since", late), ("a name taken since", named)):
        answer = desk.accept(made)
        shown = next(c for c in desk.day()["comments"] if c["id"] == made["id"])["proposals"][0]
        if answer.status_code != 409 or shown["status"] != "proposed" or not shown["error"]:
            fail(f"DP3: {label} -> {answer.status_code}, {shown['status']}, {shown['error']!r}")
    if da._snapshot(engine) != before:
        fail("DP3: a refusal changed the world")
    if desk.post(f"propositions/{named['proposals'][0]['id']}/refuser").status_code != 200 or desk.accept(named).status_code != 409:
        fail("DP3: a refused proposal can still be accepted")
    if desk.post(f"jour/{ids['batch']}/personnes/{ids['un garde']}/ecarter").status_code != 409:
        fail("DP3: a treated germ can still be dropped")


def rule_dp4(engine, desk, ids) -> None:
    from sqlmodel import Session

    from world_engine.writes import edit_entity_fact

    both = desk.comment("grise", ["fait_modifier", "Aylin", "cape", {"texte": "Une cape grise."}, "oui", {"texte": "En gris."}])
    with Session(engine) as db:
        edit_entity_fact(db, fact_id=ids["cape"], content="Une cape d'or.", changed_by="x", kind="correction")
        db.commit()
    answer = desk.post(f"commentaires/{both['id']}/tout-accepter").json()
    if [p["status"] for p in answer["proposals"]] != ["proposed", "accepted"]:
        fail(f"DP4: « Tout accepter » -> {[p['status'] for p in answer['proposals']]}")
    half = desk.comment("rose", ["fait_modifier", "Aylin", "cape", {"texte": "Rose."}, "oui", {"texte": ""}])
    da.script("passage", "aucun", {"texte": "Autre."})
    again = desk.post(f"commentaires/{half['id']}/relancer").json()
    if again["status"] != "ready" or [p["status"] for p in again["proposals"]] != ["refused", "proposed"]:
        fail(f"DP4: « Relancer » -> {again['status']}, {[p['status'] for p in again['proposals']]}")


def rule_dp5(engine, desk, ids) -> None:
    from sqlmodel import Session

    from world_engine.models import PassPlay, ProposedMutation

    with Session(engine) as db:
        germ = ProposedMutation(world_id=ids["world"], source_type="pass_play", pass_play_id=ids["day"], status="proposed",
                                mutation_type="entity_creation", payload={"entity_type": "character", "name": "un mage"},
                                proposed_by="local_ai")
        db.add(germ)
        db.commit()
        germ_id = germ.id
    day = desk.day()
    if [g["name"] for g in day["germs"]] != ["un mage"] or day["undecided"] != 3 or day["passages"][0]["original"] != da.P1 \
            or day["passages"][1]["original"] is not None:
        fail(f"DP5: the day shows germs {day['germs']}, undecided {day['undecided']}")
    if "payload" in str(day):
        fail("DP5: the page is given a payload")
    if desk.post(f"jour/{ids['batch']}/personnes/{germ_id}/ecarter").status_code != 200:
        fail("DP5: « Pas de fiche » was refused")
    answer = desk.client.post(f"/api/day-runs/{ids['batch']}/publier", json={"text": day["corrected_text"]})
    with Session(engine) as db:
        if answer.status_code != 200 or db.get(PassPlay, ids["day"]).published_text != day["corrected_text"]:
            fail(f"DP5: publishing the corrected text -> {answer.status_code} {answer.text[:200]}")
    if desk.post("commentaires", {"batch_id": ids["batch"], "text": "x"}).status_code != 409 or desk.day()["editable"]:
        fail("DP5: a published day still takes a comment")


def main() -> None:
    try:
        engine = da.fresh_engine()
        from fastapi.testclient import TestClient
        from sqlmodel import Session

        import world_engine.cockpit.routes.creator as creator
        import world_engine.db as dbmod
        from world_engine.cockpit.app import app

        creator._generate_draft_with_l1 = lambda _type, brief, _db, _ids=(): da.draft_character(brief)
        with Session(engine) as db:
            ids = da.fixture(db)
        client = TestClient(app, base_url="http://127.0.0.1")
        dbmod.IS_SANDBOX = True
        desk = Desk(client, ids)
        for rule, args in ((rule_dp1, (client, ids)), (rule_dp6, (engine, desk, ids)), (rule_dp2, (engine, desk, ids)),
                           (rule_dp3, (engine, desk, ids)), (rule_dp4, (engine, desk, ids)), (rule_dp5, (engine, desk, ids))):
            try:
                rule(*args)
            except Exception as exc:  # noqa: BLE001 -- a crash is a FAILURE
                fail(f"{rule.__name__} crashed: {exc!r}")
    except Exception as exc:  # noqa: BLE001
        fail(f"fixture crashed: {exc!r}")
    if FAILURES:
        for msg in FAILURES:
            print(f"FAIL: {msg}")
        sys.exit(1)
    print("PASS: desk_apply -- DP1-DP6: one door, the sandbox only; ten kinds applied and read back; refusals write nothing")


if __name__ == "__main__":
    main()

"""G1 check for TICKET-0133 (BRIEF-0133-C) -- the desk reads a comment as closed choices, asks the creator on a doubt, proposes and never applies (INV-74).

The model is a script: each expected answer is an option's code, or a word
of its label; `?` before it means « hésite ». A script not used to its last
answer, or one that runs out, fails.

DA1 -- the chain, kind by kind, on one day of world « Aestia »: each of the
   ten kinds gives exactly its proposals (kind, before, after), with the
   passage's rewrite after « oui » and none after « non »; a `bloc` facet
   already written turns an addition into a change; a person of the day is
   taken as the new character's germ.
DA2 -- the doubt (O1). A hesitant `sorte` stops the run: status `question`,
   no proposal, the options ranked, the first two being the model's. The
   creator's answer is kept, not asked again, and the run goes to its end. A
   hesitant `recit` never asks: it proposes.
DA3 -- outside the list: one `nouvelle_sorte` card with the model's three
   texts, no proposal. An impossible action (TICKET-0134) gives one
   `regle_manquante` card beside its proposal, whose payload names the step
   its passage tells -- a passage without a marker belongs to the step
   opened before it -- and the reason, cleaned of its last period.
DA4 -- failures end on the comment: no fiche, a name absent from the
   comment, a name already taken, an unreadable answer, Ollama down, an
   action already blocked, a narrative without steps -- status
   `failed` with a reason; the proposal made before a failed rewrite stays.
DA5 -- the passage: one block, the band marker put back by code, a name the
   narrative did not hold is noted.
DA7 -- (TICKET-0137) the schedule. A moment or a place the comment does not
   say is asked whatever the confidence; places are offered from the comment,
   the passage and the day, never a zone, « sans lieu fixe » third at most;
   that answer asks which places, all of the world's, and the ones ticked are
   proposed. Two places the comment names are taken without asking (DA1).
DA8 -- (TICKET-0137) a comment read as a rewrite is asked whether it also
   says something lasting, among the kinds that change a fiche; that
   correction is proposed first and told to the rewrite; when it fails the
   rewrite is still proposed, and the reason shown (DA4). A rename to the
   name the fiche already has is refused (DA4).
DA6 -- nothing but the journal. Over every case above, each table of the
   world's database keeps its row count and its rows' content; (AST) no
   `desk_*.py` module of the package writes, flushes or commits on `db`.

Fresh temp databases; no Ollama. `desk_apply.py` imports this
fixture, `desk_cards.py` its paths.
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
SCRIPT: list = []
P1 = "[RÉUSSITE] Ailin attend, sa cape bleue sur l'épaule."
P2 = "[ÉCHEC] Un garde ricane."
RULE = {"raison": "il n'a pas le rang.", "compris": "A", "regle": "Vérifier le rang"}


def fail(msg: str) -> None:
    FAILURES.append(msg)


# --- the scripted model ----------------------------------------------------------

def _chat(messages, model=None, format=None, options=None, **_kw):
    if not SCRIPT:
        raise AssertionError("the model was asked once too often: " + messages[1]["content"][-300:])
    want = SCRIPT.pop(0)
    if isinstance(want, Exception):
        raise want
    if not isinstance(format, dict):
        if not isinstance(want, dict):
            raise AssertionError(f"a text was asked where the script answers {want!r}")
        return json.dumps(want)
    keys = format["properties"]["choix"]["enum"]
    sure = "hesite" if want.startswith("?") else "sur"
    want = want.lstrip("?")
    if want not in keys:
        lines = [ln[2:] for ln in messages[1]["content"].splitlines() if ln.startswith("- ")]
        want = next((ln.split(" : ", 1)[0] for ln in lines if want in ln), None)
    if want not in keys:
        raise AssertionError(f"no option for the script's answer among {keys}")
    return json.dumps({"choix": want, "second": next(k for k in keys if k != want), "certitude": sure})


def script(*answers) -> None:
    SCRIPT[:] = answers


# --- the fixture -----------------------------------------------------------------

def fresh_engine():
    os.environ["WORLD_ENGINE_DATABASE_URL"] = f"sqlite:///{pathlib.Path(tempfile.mkdtemp()) / 'check.db'}"
    os.environ["WORLD_ENGINE_ENV"] = "test"
    sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]
    from sqlmodel import SQLModel

    import world_engine.models  # noqa: F401 -- registers every table
    from world_engine import desk_writer, journal_db, ollama_client
    from world_engine.db import engine

    SQLModel.metadata.create_all(engine)
    journal_db.ensure_journal()
    ollama_client.chat = _chat
    desk_writer.chat = _chat
    return engine


def entity(db, kind: str, name: str, **extension) -> str:
    from world_engine.cockpit import crud

    made = crud._create_entity_core(crud.EntityWriteBody(entity={"type": kind, "name": name}, extension=extension), db)
    db.commit()
    return made.id


def add_fact(db, entity_id: str, facet: str, content: str) -> str:
    from world_engine.writes import add_entity_fact

    fact = add_entity_fact(db, entity_id=entity_id, facet=facet, content=content, created_by="creator_crud")
    db.commit()
    return fact.id


def fixture(db) -> dict:
    """World « Aestia »: Millys (player) and Ailin in the Atelier, a faction,
    and one resolved day of two passages with two people without a fiche."""
    import seed_pilot
    from world_engine.cockpit.routes.day import _get_or_open_session
    from world_engine.models import Batch, ProposedMutation, World
    from world_engine.writes import write_batch, write_pass_play
    from world_engine.writes.pipeline import write_pass_play_resolution

    for entry in seed_pilot.DESK_PROMPT_HEADS:
        seed_pilot.upsert_prompt_template(db, **entry)
    world = World(name="Aestia", is_active=True)
    db.add(world)
    db.commit()
    ids = {"world": world.id, "place": entity(db, "location", "Atelier")}
    ids["yard"], ids["wing"] = entity(db, "location", "Cour"), entity(db, "location", "Aile")
    ids["cell"] = entity(db, "location", "Cellule", parent_location_id=ids["wing"])
    ids["pc"] = entity(db, "character", "Millys", character_type="player", current_location_id=ids["place"])
    ids["ailin"] = entity(db, "character", "Ailin", character_type="npc", current_location_id=ids["place"])
    ids["secte"] = entity(db, "faction", "Secte du Phoenix")
    ids["cape"] = add_fact(db, ids["ailin"], "tenue", "Une cape bleue.")
    ids["feu"] = add_fact(db, ids["ailin"], "aversion", "Elle a peur du feu.")
    session = _get_or_open_session(world.id, db)
    batch = write_batch(db, session_id=session.id, changed_by="creator")
    db.add(batch)
    db.flush()
    day = write_pass_play(db, batch_id=batch.id, session_id=session.id, character_id=ids["pc"], declared_action="d")
    write_pass_play_resolution(
        db, pass_play=day, fact_sheet={
            "npcs": [{"id": ids["ailin"], "name": "Ailin"}], "locations": [],
            "steps": [{"objective": "Voir Ailin", "band": "success"}, {"objective": "Passer le garde", "band": "failure"}]},
        prose="x", judge_verdict={})
    day.status = "resolved"
    db.add(day)
    row = db.get(Batch, batch.id)
    row.final_result = f"{P1}\n\n{P2}"
    db.add(row)
    for name in ("un garde", "un porteur"):
        germ = ProposedMutation(
            world_id=world.id, source_type="pass_play", pass_play_id=day.id, mutation_type="entity_creation",
            payload={"entity_type": "character", "name": name, "concept": "c", "source_sentence": "s",
                     "candidate_location_id": ids["place"]}, status="proposed", proposed_by="local_ai")
        db.add(germ)
        db.flush()
        ids[name] = germ.id
    db.commit()
    ids["batch"], ids["day"] = batch.id, day.id
    return ids


def draft_character(_brief: str) -> dict:
    return {"ok": True, "notes": [], "draft": {
        "public": {"name": "Jorel", "physical_tier": 1, "faction_id": None, "goals": {"long": "Voir la mer", "shorts": []}},
        "secret": {"knowledge": [], "shared_with": []},
        "facets": {"description": "Un garde.", "physique": "Grand.", "histoire": [], "aversion": [], "creator_meta": ""},
        "world": {"states": [], "links": [], "same_as": None, "to_create": []}}}


def comment(db, jdb, ids: dict, text: str, number=1):
    """Write a comment and run it; the script must be used up."""
    from world_engine.desk_agent import run_comment
    from world_engine.desk_day import desk_day
    from world_engine.models import PassPlay
    from world_engine.writes.journal import write_comment

    day = desk_day(db, jdb, db.get(PassPlay, ids["day"]))
    row = write_comment(jdb, world_ref=day.world_id, world_name=day.world_name, character_ref=day.character_id,
                        character_name=day.character_name, batch_ref=day.batch_id, day_number=day.day_number, body=text,
                        passage_number=number, passage_text=day.passage(number))
    jdb.commit()
    run_comment(db, jdb, row, day, draft_character)
    if SCRIPT:
        fail(f"« {text} »: the model was not asked for {SCRIPT}")
        SCRIPT.clear()
    return row


def proposals(jdb, row) -> list:
    from sqlmodel import select

    from world_engine.models.journal import DeskProposal

    return list(jdb.exec(select(DeskProposal).where(DeskProposal.comment_id == row.id)
                         .order_by(DeskProposal.created_at, DeskProposal.id)).all())


def _snapshot(engine) -> dict:
    from sqlmodel import SQLModel

    with engine.connect() as con:
        return {name: sorted(map(repr, con.execute(table.select()).all()))
                for name, table in SQLModel.metadata.tables.items()}


# --- the rules -------------------------------------------------------------------

def rule_da1(db, jdb, ids) -> None:
    rewritten = {"texte": "Ailin attend, autrement."}
    after = "[RÉUSSITE] Ailin attend, autrement."
    cases = (
        ("plus de détails", 1, ["passage", "aucun", rewritten], [("passage", P1, after)]),
        ("le garde est trop gentil", None, ["passage", "garde", "aucun", {"texte": "Un garde crache."}],
         [("passage", P2, "[ÉCHEC] Un garde crache.")]),
        ("Sa cape est rouge", 1, ["fait_modifier", "Ailin", "cape", {"texte": "Une cape rouge."}, "oui", rewritten],
         [("fait_modifier", "Une cape bleue.", "Une cape rouge."), ("passage", P1, after)]),
        ("elle porte aussi des gants", 1, ["fait_ajouter", "Ailin", "Tenue.", {"texte": "Une cape bleue, des gants."}, "non"],
         [("fait_modifier", "Une cape bleue.", "Une cape bleue, des gants.")]),
        ("elle est petite", 1, ["fait_ajouter", "Ailin", "Physique.", {"texte": "Petite."}, "non"],
         [("fait_ajouter", None, "Petite.")]),
        ("tout coûte cher", None, ["fait_ajouter", "Le monde", {"texte": "Tout coûte cher."}],
         [("fait_ajouter", None, "Tout coûte cher.")]),
        ("elle n'a pas peur du feu", 1, ["fait_retirer", "Ailin", "feu", "non"],
         [("fait_retirer", "Elle a peur du feu.", None)]),
        ("le matin, elle balaie la Cour", 1, ["horaire", "Ailin", "matin", "Cour", {"occupation": "Balaie."}, "non"],
         [("horaire", "Matin : rien de prévu", "Matin : Cour — Balaie")]),
        ("le soir, elle passe de la Cour à l'Atelier", None,
         ["horaire", "Ailin", "soir", "libre", {"occupation": ""}],
         [("horaire", "Soir : rien de prévu", "Soir : sans lieu fixe (Atelier, Cour)")]),
        ("appelle-la Aylin", 1, ["renommer", "Ailin", {"nom": "Aylin"}, "non"], [("renommer", "Ailin", "Aylin")]),
        ("elle craint Millys", 1, ["relation", "Ailin", "Millys", "fear", "forte", "non"],
         [("relation", None, "Peur, forte")]),
        ("ce garde mérite une fiche", 2, ["personnage_creer", "un garde"],
         [("personnage_creer", None, "Un garde.\nGrand.\nBut : Voir la mer")]),
        ("le garde c'est Ailin", 2, ["personnage_rattacher", "un garde", "Ailin", "non"],
         [("personnage_rattacher", "un garde", "Ailin")]),
        ("personne ne passe ce garde", 2, ["action_impossible", dict(RULE)],
         [("action_impossible", "Passer le garde", "Impossible : il n'a pas le rang.")]),
    )
    from world_engine.desk_kinds import DESK_KINDS

    seen = set()
    for text, number, answers, want in cases:
        script(*answers)
        row = comment(db, jdb, ids, text, number)
        got = [(p.kind, p.before_text, p.after_text) for p in proposals(jdb, row)]
        seen |= {p.kind for p in proposals(jdb, row)}
        if row.status != "ready" or got != want:
            fail(f"DA1: « {text} » -> {row.status} ({row.error}) {got}")
        if answers[0] == "personnage_creer":
            payload = proposals(jdb, row)[0].payload
            if (payload["mutation_id"], payload["location_id"]) != (ids["un garde"], ids["place"]):
                fail("DA1: the new character does not take the day's person")
    if seen != {k.key for k in DESK_KINDS}:
        fail(f"DA1: only {sorted(seen)} were proposed")


def rule_da2(db, jdb, ids) -> None:
    from sqlmodel import select

    from world_engine.desk_agent import run_comment
    from world_engine.desk_day import desk_day
    from world_engine.models import PassPlay
    from world_engine.models.journal import DeskDecision, DeskOption
    from world_engine.writes.journal import answer_decision

    script("?relation")
    row = comment(db, jdb, ids, "appelle-la Aylin")
    asked = jdb.exec(select(DeskDecision).where(DeskDecision.comment_id == row.id)).all()
    if row.status != "question" or len(asked) != 1 or asked[0].key is not None or proposals(jdb, row):
        fail(f"DA2: a doubt gives {row.status}, {len(asked)} decision(s)")
        return
    options = jdb.exec(select(DeskOption).where(DeskOption.decision_id == asked[0].id).order_by(DeskOption.rank)).all()
    if len(options) != 11 or [o.key for o in options[:2]] != ["relation", "passage"]:
        fail(f"DA2: the options are {[o.key for o in options]}")
    answer_decision(jdb, asked[0], next(o for o in options if o.key == "renommer"))
    jdb.commit()
    script("Ailin", {"nom": "Aylin"}, "?non", {"texte": "Aylin attend."})
    run_comment(db, jdb, row, desk_day(db, jdb, db.get(PassPlay, ids["day"])), draft_character)
    got = [p.kind for p in proposals(jdb, row)]
    if SCRIPT or row.status != "ready" or got != ["renommer", "passage"]:
        fail(f"DA2: after her answer, {row.status} {got}, script left {SCRIPT}")
    SCRIPT.clear()


def _asked(jdb, row):
    from sqlmodel import select

    from world_engine.models.journal import DeskDecision, DeskOption

    asked = [d for d in jdb.exec(select(DeskDecision).where(DeskDecision.comment_id == row.id)).all() if d.key is None]
    if row.status != "question" or len(asked) != 1:
        raise AssertionError(f"« {row.body} » asks {[d.step for d in asked]}, status {row.status} ({row.error})")
    return asked[0], list(jdb.exec(select(DeskOption).where(DeskOption.decision_id == asked[0].id)
                                   .order_by(DeskOption.rank)).all())


def rule_da7(db, jdb, ids) -> None:
    from world_engine.desk_agent import run_comment
    from world_engine.desk_day import desk_day
    from world_engine.models import PassPlay
    from world_engine.writes.journal import answer_decision, answer_many

    def again(row, *answers):
        jdb.commit()
        script(*answers)
        run_comment(db, jdb, row, desk_day(db, jdb, db.get(PassPlay, ids["day"])), draft_character)
        if SCRIPT:
            fail(f"DA7: script left {SCRIPT}")
            SCRIPT.clear()

    script("horaire", "Ailin", "non_dit")
    row = comment(db, jdb, ids, "elle nourrit les bêtes", None)
    asked, options = _asked(jdb, row)
    if asked.step != "moment" or [o.key for o in options] != ["matin", "apres-midi", "soir", "nuit", "journee"]:
        fail(f"DA7: an unsaid moment asks {asked.step} among {[o.key for o in options]}")
    answer_decision(jdb, asked, options[0])
    again(row)
    asked, options = _asked(jdb, row)
    if asked.step != "lieu" or [o.key for o in options] != ["l1", "libre"] or options[0].label != "Atelier":
        fail(f"DA7: an unsaid place asks {asked.step} among {[o.label for o in options]}")
    answer_decision(jdb, asked, options[-1])
    again(row)
    asked, options = _asked(jdb, row)
    if asked.step != "lieux" or [o.label for o in options] != ["Atelier", "Cellule (Aile)", "Cour"]:
        fail(f"DA7: without a fixed place she ticks among {[o.label for o in options]}")
    answer_many(jdb, asked, [options[2], options[1]])
    again(row, {"occupation": "Nourrit les bêtes."})
    made = proposals(jdb, row)
    if [(p.after_text, p.payload["location_ids"]) for p in made] != \
            [("Matin : sans lieu fixe (Cellule, Cour) — Nourrit les bêtes", [ids["cell"], ids["yard"]])]:
        fail(f"DA7: she ticked two places, proposed {[(p.after_text, p.payload) for p in made]}, {row.error}")

    script("horaire", "Ailin", "journee", "non_dit")
    row = comment(db, jdb, ids, "elle ne quitte jamais son poste, pas même pour la Cour", None)
    asked, options = _asked(jdb, row)
    if [o.label for o in options[:2]] != ["Cour", "Atelier"] or options[2].key != "libre":
        fail(f"DA7: a place named but not hers offers {[o.label for o in options]}")
    answer_decision(jdb, asked, options[1])
    again(row, {"occupation": ""})
    if [p.payload["phases"] for p in proposals(jdb, row)] != [["matin", "apres-midi", "soir", "nuit"]]:
        fail("DA7: the whole day is not four moments")


def rule_da3(db, jdb, ids) -> None:
    from sqlmodel import select

    from world_engine.models.journal import DeskCard

    script("hors_liste", {"compris": "A", "pourquoi": "B", "sorte": "C"})
    row = comment(db, jdb, ids, "c'est impossible à son niveau")
    cards = jdb.exec(select(DeskCard).where(DeskCard.comment_id == row.id)).all()
    got = [(c.nature, c.request, c.understood, c.reason, c.imagined_kind, c.status) for c in cards]
    if got != [("nouvelle_sorte", row.body, "A", "B", "C", "ouverte")] or proposals(jdb, row) or row.status != "ready":
        fail(f"DA3: outside the list -> {row.status}, {got}")

    script("action_impossible", "garde", dict(RULE))
    row = comment(db, jdb, ids, "le garde ne devrait pas la voir", None)
    cards = jdb.exec(select(DeskCard).where(DeskCard.comment_id == row.id)).all()
    got = [(c.nature, c.understood, c.reason, c.imagined_kind) for c in cards]
    made = proposals(jdb, row)
    if got != [("regle_manquante", "A", "il n'a pas le rang", "Vérifier le rang")] or \
            [p.payload for p in made] != [{"position": 1, "reason": "il n'a pas le rang"}]:
        fail(f"DA3: an impossible action -> {row.status} ({row.error}), {got}, {[p.payload for p in made]}")

    from dataclasses import replace

    from world_engine.desk_day import desk_day
    from world_engine.models import PassPlay

    day = replace(desk_day(db, jdb, db.get(PassPlay, ids["day"])),
                  passages=("Au matin.", "[RÉUSSITE] Un.", "suite", "[BLOQUÉ] Deux."), steps=("a", "b"))
    if [day.step_of(n) for n in (1, 2, 3, 4)] != [None, 0, 0, 1] or [day.is_blocked(p) for p in (0, 1)] != [False, True]:
        fail(f"DA3: passages lead to steps {[day.step_of(n) for n in (1, 2, 3, 4)]}")


def row_of_same_name(db, jdb, ids):
    script("renommer", "Ailin", {"nom": "Ailin"})
    return comment(db, jdb, ids, "Ailin nourrit les bêtes").error


def rule_da8(db, jdb, ids) -> None:
    from world_engine import desk_questions as dq

    keys = [o.key for o in dq.also_question(True).options]
    if keys[0] != dq.NONE_KEY or set(dq.TEXT_KINDS) & set(keys) or "horaire" not in keys:
        fail(f"DA8: beside a rewrite, the desk may read {keys}")
    seen = []
    from world_engine import desk_writer

    write = desk_writer.write_passage
    desk_writer.write_passage = lambda *a, **k: seen.append(k["correction"]) or write(*a, **k)
    try:
        script("passage", "horaire", "Ailin", "matin", "Cour", {"occupation": "Donne la moulée"}, {"texte": "Elle nourrit."})
        row = comment(db, jdb, ids, "le matin, c'est elle qui donne la moulée dans la Cour")
    finally:
        desk_writer.write_passage = write
    got = [(p.kind, p.after_text) for p in proposals(jdb, row)]
    if got != [("horaire", "Matin : Cour — Donne la moulée"), ("passage", "[RÉUSSITE] Elle nourrit.")] or row.status != "ready":
        fail(f"DA8: a passage and a habit give {got}, {row.status} ({row.error})")
    if seen != ["Horaire de Ailin. Matin : Cour — Donne la moulée"]:
        fail(f"DA8: the rewrite is told {seen}")


def rule_da4(db, jdb, ids) -> None:
    from world_engine.ollama_client import OllamaError

    cases = (
        ("qui ?", ["fait_modifier", "aucun"], 0),
        ("appelle-la autrement", ["renommer", "Ailin", {"nom": "Zed"}], 0),
        ("appelle-la Millys", ["renommer", "Ailin", {"nom": "Millys"}], 0),
        ("Ailin nourrit les bêtes", ["renommer", "Ailin", {"nom": "Ailin"}], 0),
        ("plus sombre, et appelle-la Millys", ["passage", "renommer", "Ailin", {"nom": "Millys"}, {"texte": "Sombre."}], 1),
        ("sa cape est rouge", ["fait_modifier", "Ailin", "cape", {"texte": "Une cape rouge."}, "oui", {"texte": " "}], 1),
        ("ollama", [OllamaError("éteint")], 0),
    )
    for text, answers, kept in cases:
        script(*answers)
        row = comment(db, jdb, ids, text)
        if row.status != "failed" or not (row.error or "").strip() or len(proposals(jdb, row)) != kept:
            fail(f"DA4: « {text} » -> {row.status}, {row.error!r}, {len(proposals(jdb, row))} proposal(s)")

    from world_engine import desk_agent as agent
    from world_engine.models import Batch

    if row_of_same_name(db, jdb, ids) != agent.SAME_NAME.format(name="Ailin"):
        fail("DA4: a rename to the same name does not say so")
    saved = db.get(Batch, ids["batch"]).final_result
    for text, want in (("[BLOQUÉ] Ailin attend.", agent.ALREADY_BLOCKED), ("La journée n'a pas pu commencer.", agent.NO_STEP)):
        db.get(Batch, ids["batch"]).final_result = text
        db.commit()
        script("action_impossible")
        row = comment(db, jdb, ids, "impossible")
        if (row.status, row.error) != ("failed", want):
            fail(f"DA4: impossible on « {text} » -> {row.status}, {row.error!r}")
    db.get(Batch, ids["batch"]).final_result = saved
    db.commit()


def rule_da5(db, jdb, ids) -> None:
    script("passage", "aucun", {"texte": "[ÉCHEC] Elle attend.\n\nSorel la regarde."})
    made = proposals(jdb, comment(db, jdb, ids, "ajoute quelqu'un"))[0]
    if made.after_text != "[RÉUSSITE] ÉCHEC Elle attend.\nSorel la regarde." or "Sorel" not in (made.note or ""):
        fail(f"DA5: the rewrite is {made.after_text!r}, noted {made.note!r}")


def rule_da6(before: dict, after: dict) -> None:
    if not before or before != after:
        fail(f"DA6: reading comments changed {sorted(k for k in before if before[k] != after.get(k))}")
    files = sorted(PKG.glob("desk_*.py"))
    if len(files) < 6:
        fail(f"DA6: {len(files)} desk module(s) read")
    for path in files:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
                    and node.func.attr in ("add", "delete", "commit", "flush"):
                if ast.unparse(node.func.value) in ("db", "self.db"):
                    fail(f"DA6: {path.name}:{node.lineno} writes on db")


def main() -> None:
    try:
        engine = fresh_engine()
        from sqlmodel import Session

        from world_engine.journal_db import open_journal

        with Session(engine) as db, open_journal() as jdb:
            ids = fixture(db)
            before = _snapshot(engine)
            for rule in (rule_da1, rule_da2, rule_da3, rule_da4, rule_da5, rule_da7, rule_da8):
                try:
                    rule(db, jdb, ids)
                except Exception as exc:  # noqa: BLE001 -- a crash is a FAILURE
                    fail(f"{rule.__name__} crashed: {exc!r}")
                    SCRIPT.clear()
            rule_da6(before, _snapshot(engine))
    except Exception as exc:  # noqa: BLE001
        fail(f"fixture crashed: {exc!r}")
    if FAILURES:
        for msg in FAILURES:
            print(f"FAIL: {msg}")
        sys.exit(1)
    print("PASS: desk_agent -- DA1-DA8: ten kinds proposed, a doubt asked, the rest sent to Suivi, the world untouched")


if __name__ == "__main__":
    main()

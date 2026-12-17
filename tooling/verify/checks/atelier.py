"""G1 check for TICKET-0132 (BRIEF-0132-C, BRIEF-0132-D) -- the Atelier reads the active player character's days, and exists only in the sandbox.

AT1 -- pure: `atelier_reads.passages` -- None -> `[]`; `""` -> `[]`;
   `"a\\n\\nb"` -> `["a", "b"]`; `"  a \\n \\n\\n b\\n"` -> `["a", "b"]`;
   `"a\\nb"` -> `["a\\nb"]`; `"[RÉUSSITE] x\\n\\n[ÉCHEC] y"` -> both blocks,
   markers kept. `day_state` on the lot's case table (submitted, resolving,
   resolved unpublished, resolved published, flagged, abandoned, and a
   `"bogus"` status -> `ValueError`). `EFFECT_LABELS_FR`'s keys equal the
   keys of the `appliers` dict literal in `routes/mutations.py`'s
   `_apply_mutation` (AST; zero keys read is a FAILURE) plus
   `entity_creation`.
AT2 -- reads: world A active, PC Ana and an NPC; Ana's Jour 1 `resolved`
   and published (« P1\\n\\nP2 », narrator « N »), Jour 2 `abandoned`, Jour 3
   `resolved` unpublished (narrator « [RÉUSSITE] a\\n\\n[PARTIEL] b ») with
   proposals `relation_change` applied (« sandbox-auto »),
   `knowledge_change` approved (« [apply error] x\\nsandbox-auto »),
   `entity_creation` proposed, `relation_change` rejected.
   `day_summaries(Ana)` -> Jour 3, 2, 1 as `a_lire`, `abandonnee`,
   `publiee` with their French labels; `day_detail(Jour 1)` passages
   `["P1", "P2"]`; `day_detail(Jour 3)` -> two passages from the narrator,
   four effects (labels « Relation », « Savoir », « Nouvelle entité »,
   « Relation »; statuses « Appliqué », « À revoir », « En attente de ta
   revue », « Rejeté »; notes None, « [apply error] x », None, None),
   `pending` 2, `pending_creations` 1, `failure` None, exactly C-05's ten
   keys. A `submitted` day -> `en_cours`, passages `[]`. A `flagged` day
   with one failure (resolve, rejected, « m ») -> `failure` {« Résolution »,
   `CODE_LABELS_FR["rejected"]`, « m »}.
AT3 -- routes, `TestClient(app, base_url="http://127.0.0.1")`,
   `world_engine.db.IS_SANDBOX` swapped and restored in `finally`. Not
   sandbox: `/api/environment` -> `{"sandbox": false}`; `/api/atelier` and
   `/api/atelier/jour/<Jour 1>` -> 403 `ATELIER_SANDBOX_ONLY`. Sandbox:
   `/api/environment` -> `{"sandbox": true}`; `/api/atelier` -> 200, keys
   exactly `character`, `days`, `current`, `character.name` « Ana »,
   `current.batch_id` Jour 3's; `/api/atelier/jour/<Jour 1>` -> 200 with
   C-05's keys; a batch of a world B -> 404 « Journée introuvable. »; a
   second PC added to A, none chosen -> `/api/atelier` 409
   `CHOOSE_PC_MESSAGE`, and outside the sandbox still 403 (the refusal
   comes before any read).
AT4 -- static (BRIEF-0132-D): `router.js` `SHELL_ROUTES` and `app.py`
   `_SHELL_ROUTES` both end with `"/atelier"`; `Header.svelte` holds « BAC À
   SABLE » and the `Atelier` `mode-tab`, each inside an
   `{#if environmentState.sandbox}` block; `App.svelte` mounts
   `<Atelier active=`; `atelier/Atelier.svelte` holds « Satisfaite », « Ce
   qui a changé dans le monde », « Journée en calcul… », « Ouvrir la
   file », a `<details class="atelier-effects"` without ` open`, and a
   `disabled={` naming `pending`; no `fetch(` under `frontend/src/atelier/`
   nor in `lib/environment.svelte.js`; no `$effect` in
   `atelier/atelier.svelte.js`; a built asset under `cockpit/static/assets/`
   carries « BAC À SABLE » and « Satisfaite ».

A rule not reached is a FAILURE. Fresh temp-file SQLite database
(`WORLD_ENGINE_DATABASE_URL` set before any world_engine import) -- never
Nia's DB.
"""
from __future__ import annotations

import ast
import os
import re
import pathlib
import sys
import tempfile
from datetime import UTC, datetime, timedelta

ROOT = pathlib.Path(__file__).resolve().parents[3]
SRC = ROOT / "src"
PACKAGE = SRC / "world_engine"
MUTATION_ROUTES = PACKAGE / "cockpit" / "routes" / "mutations.py"
APP_PY = PACKAGE / "cockpit" / "app.py"
ASSETS = PACKAGE / "cockpit" / "static" / "assets"
FRONTEND = ROOT / "frontend" / "src"
ROUTER_JS = FRONTEND / "lib" / "router.js"
HEADER = FRONTEND / "Header.svelte"
APP_SVELTE = FRONTEND / "App.svelte"
ATELIER_DIR = FRONTEND / "atelier"
ATELIER_SVELTE = ATELIER_DIR / "Atelier.svelte"
ATELIER_STORE = ATELIER_DIR / "atelier.svelte.js"
ENVIRONMENT_STORE = FRONTEND / "lib" / "environment.svelte.js"

DETAIL_KEYS = {"batch_id", "day_number", "state", "state_label", "declared_action", "passages",
               "effects", "pending", "pending_creations", "failure"}

FAILURES: list[str] = []


def fail(msg: str) -> None:
    FAILURES.append(msg)


def _fresh_engine():
    tmp_dir = tempfile.mkdtemp()
    os.environ["WORLD_ENGINE_DATABASE_URL"] = f"sqlite:///{pathlib.Path(tmp_dir) / 'check.db'}"
    os.environ["WORLD_ENGINE_ENV"] = "test"
    sys.path.insert(0, str(SRC))
    for name in list(sys.modules):
        if name == "world_engine" or name.startswith("world_engine."):
            del sys.modules[name]
    from sqlmodel import SQLModel

    import world_engine.models  # noqa: F401 -- registers every table
    from world_engine.db import engine

    SQLModel.metadata.create_all(engine)
    return engine


# --- AT1 -----------------------------------------------------------------------

def _applier_keys() -> list[str]:
    if not MUTATION_ROUTES.is_file():
        fail("AT1: cockpit/routes/mutations.py is missing")
        return []
    tree = ast.parse(MUTATION_ROUTES.read_text(encoding="utf-8"))
    func = next((n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "_apply_mutation"), None)
    if func is None:
        fail("AT1: _apply_mutation not found")
        return []
    for node in ast.walk(func):
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "appliers" for t in node.targets) \
                and isinstance(node.value, ast.Dict):
            return [k.value for k in node.value.keys if isinstance(k, ast.Constant)]
    fail("AT1: no `appliers` dict literal in _apply_mutation")
    return []


def rule_at1() -> int:
    from types import SimpleNamespace

    from world_engine.atelier_reads import EFFECT_LABELS_FR, day_state, passages

    cases = (
        (None, []),
        ("", []),
        ("a\n\nb", ["a", "b"]),
        ("  a \n \n\n b\n", ["a", "b"]),
        ("a\nb", ["a\nb"]),
        ("[RÉUSSITE] x\n\n[ÉCHEC] y", ["[RÉUSSITE] x", "[ÉCHEC] y"]),
    )
    for text, want in cases:
        got = passages(text)
        if got != want:
            fail(f"AT1: passages({text!r}) -> {got!r}, expected {want!r}")

    now = datetime.now(UTC)
    table = (
        ("submitted", None, "en_cours"),
        ("resolving", None, "en_cours"),
        ("resolved", None, "a_lire"),
        ("resolved", now, "publiee"),
        ("flagged", None, "en_echec"),
        ("abandoned", None, "abandonnee"),
    )
    for status, published_at, want in table:
        got = day_state(SimpleNamespace(status=status, published_at=published_at))
        if got != want:
            fail(f"AT1: day_state({status}, published={published_at is not None}) -> {got!r}, expected {want!r}")
    try:
        day_state(SimpleNamespace(status="bogus", published_at=None))
        fail("AT1: day_state('bogus') did not raise")
    except ValueError:
        pass

    keys = _applier_keys()
    if not keys:
        fail("AT1: zero appliers' keys read")
    elif set(EFFECT_LABELS_FR) != set(keys) | {"entity_creation"}:
        fail(f"AT1: EFFECT_LABELS_FR keys {sorted(EFFECT_LABELS_FR)} != appliers {sorted(keys)} + entity_creation")
    return 1


# --- fixture -------------------------------------------------------------------

def _character(db, world_id: str, name: str, kind: str) -> str:
    from world_engine.models import Character, Entity

    entity = Entity(world_id=world_id, type="character", name=name)
    db.add(entity)
    db.flush()
    db.add(Character(id=entity.id, world_id=world_id, character_type=kind))
    db.commit()
    return entity.id


_CLOCK = {"t": datetime.now(UTC) - timedelta(days=1)}


def _tick() -> datetime:
    _CLOCK["t"] += timedelta(minutes=1)
    return _CLOCK["t"]


def _day(db, world_id: str, character_id: str, status: str, *, final_result=None,
         published_text=None) -> tuple[str, object]:
    """A day through the sanctioned writers, its status set afterwards."""
    from world_engine.cockpit.routes.day import _get_or_open_session
    from world_engine.models import Batch
    from world_engine.writes import write_batch, write_pass_play

    sess = _get_or_open_session(world_id, db)
    batch = write_batch(db, session_id=sess.id, changed_by="creator")
    db.add(batch)
    db.flush()
    pass_play = write_pass_play(db, batch_id=batch.id, session_id=sess.id, character_id=character_id,
                                declared_action=f"Déclaration {batch.day_number}.")
    pass_play.status = status
    pass_play.submitted_at = _tick()
    if published_text is not None:
        pass_play.published_text = published_text
        pass_play.published_at = _tick()
    db.add(pass_play)
    row = db.get(Batch, batch.id)
    row.final_result = final_result
    db.add(row)
    db.commit()
    return batch.id, pass_play


def _proposal(db, world_id: str, pass_play_id: str, kind: str, status: str, notes=None) -> None:
    from world_engine.models import ProposedMutation

    db.add(ProposedMutation(world_id=world_id, source_type="pass_play", pass_play_id=pass_play_id,
                            mutation_type=kind, payload={}, status=status, creator_notes=notes,
                            rationale=f"r-{kind}", proposed_by="local_ai_window", proposed_at=_tick()))
    db.commit()


def _fixture(db) -> dict:
    from world_engine.models import World

    a = World(name="Alpha", is_active=True)
    b = World(name="Beta", is_active=False)
    db.add(a)
    db.add(b)
    db.commit()
    ids = {"a": a.id, "b": b.id}
    ids["ana"] = _character(db, a.id, "Ana", "player")
    ids["npc"] = _character(db, a.id, "Odo", "npc")
    ids["bea"] = _character(db, b.id, "Bea", "player")
    ids["jour1"], ids["pp1"] = _day(db, a.id, ids["ana"], "resolved", final_result="N", published_text="P1\n\nP2")
    ids["jour2"], ids["pp2"] = _day(db, a.id, ids["ana"], "abandoned")
    ids["jour3"], ids["pp3"] = _day(db, a.id, ids["ana"], "resolved",
                                    final_result="[RÉUSSITE] a\n\n[PARTIEL] b")
    pp3 = ids["pp3"].id
    _proposal(db, a.id, pp3, "relation_change", "applied", "sandbox-auto")
    _proposal(db, a.id, pp3, "knowledge_change", "approved", "[apply error] x\nsandbox-auto")
    _proposal(db, a.id, pp3, "entity_creation", "proposed")
    _proposal(db, a.id, pp3, "relation_change", "rejected")
    ids["beta_day"], _ = _day(db, b.id, ids["bea"], "resolved", final_result="B")
    return ids


# --- AT2 -----------------------------------------------------------------------

def rule_at2(db, ids: dict) -> int:
    from world_engine.atelier_reads import day_detail, day_summaries
    from world_engine.day_run_reads import CODE_LABELS_FR
    from world_engine.writes.day_runs import write_day_run_failure

    summaries = day_summaries(db, ids["ana"])
    got = [(s["batch_id"], s["state"], s["state_label"]) for s in summaries]
    want = [(ids["jour3"], "a_lire", "À lire"), (ids["jour2"], "abandonnee", "Abandonnée"),
            (ids["jour1"], "publiee", "Publiée")]
    if got != want:
        fail(f"AT2: day_summaries -> {got!r}")
    if any(set(s) != {"batch_id", "day_number", "state", "state_label"} for s in summaries):
        fail(f"AT2: a summary's keys are {[sorted(s) for s in summaries]}")

    one = day_detail(db, ids["pp1"])
    if one["passages"] != ["P1", "P2"]:
        fail(f"AT2: Jour 1's passages are {one['passages']!r}")

    three = day_detail(db, ids["pp3"])
    if set(three) != DETAIL_KEYS:
        fail(f"AT2: day_detail's keys are {sorted(three)}")
    if three["passages"] != ["[RÉUSSITE] a", "[PARTIEL] b"]:
        fail(f"AT2: Jour 3's passages are {three['passages']!r}")
    effects = [(e["label"], e["status_label"], e["note"]) for e in three["effects"]]
    want_effects = [("Relation", "Appliqué", None), ("Savoir", "À revoir", "[apply error] x"),
                    ("Nouvelle entité", "En attente de ta revue", None), ("Relation", "Rejeté", None)]
    if effects != want_effects:
        fail(f"AT2: Jour 3's effects are {effects!r}")
    if (three["pending"], three["pending_creations"], three["failure"]) != (2, 1, None):
        fail(f"AT2: Jour 3 pending {three['pending']}, creations {three['pending_creations']}, "
             f"failure {three['failure']!r}")

    _, running = _day(db, ids["a"], ids["ana"], "submitted", final_result="pas encore")
    detail = day_detail(db, running)
    if (detail["state"], detail["passages"]) != ("en_cours", []):
        fail(f"AT2: a submitted day reads {detail['state']!r} with passages {detail['passages']!r}")
    running.status = "abandoned"
    db.add(running)
    db.commit()

    _, flagged = _day(db, ids["a"], ids["ana"], "resolving")
    write_day_run_failure(db, pass_play=flagged, world_id=ids["a"], stage="resolve", code="rejected", reason="m")
    db.commit()
    detail = day_detail(db, flagged)
    want_failure = {"stage_label": "Résolution", "code_label": CODE_LABELS_FR["rejected"], "reason": "m"}
    if detail["state"] != "en_echec" or detail["failure"] != want_failure:
        fail(f"AT2: a flagged day reads {detail['state']!r} with failure {detail['failure']!r}")
    flagged.status = "abandoned"
    db.add(flagged)
    db.commit()
    return 1


# --- AT3 -----------------------------------------------------------------------

def rule_at3(engine, ids: dict) -> int:
    from fastapi.testclient import TestClient
    from sqlmodel import Session

    import world_engine.db as dbmod
    from world_engine.active_pc import CHOOSE_PC_MESSAGE
    from world_engine.cockpit.app import app
    from world_engine.cockpit.routes.atelier import ATELIER_SANDBOX_ONLY

    client = TestClient(app, base_url="http://127.0.0.1")
    saved = dbmod.IS_SANDBOX
    reached = 0
    try:
        dbmod.IS_SANDBOX = False
        reached += 1
        r = client.get("/api/environment")
        if r.status_code != 200 or r.json() != {"sandbox": False}:
            fail(f"AT3: /api/environment outside the sandbox -> {r.status_code} {r.text}")
        for path in ("/api/atelier", f"/api/atelier/jour/{ids['jour1']}"):
            r = client.get(path)
            if r.status_code != 403 or r.json().get("detail") != ATELIER_SANDBOX_ONLY:
                fail(f"AT3: {path} outside the sandbox -> {r.status_code} {r.text}")

        dbmod.IS_SANDBOX = True
        reached += 1
        r = client.get("/api/environment")
        if r.status_code != 200 or r.json() != {"sandbox": True}:
            fail(f"AT3: /api/environment in the sandbox -> {r.status_code} {r.text}")
        r = client.get("/api/atelier")
        body = r.json() if r.status_code == 200 else {}
        if r.status_code != 200 or set(body) != {"character", "days", "current"}:
            fail(f"AT3: /api/atelier -> {r.status_code} {r.text[:200]}")
        else:
            if body["character"].get("name") != "Ana":
                fail(f"AT3: the character is {body['character']!r}")
            if (body["current"] or {}).get("batch_id") != ids["jour3"]:
                fail(f"AT3: the current day is {(body['current'] or {}).get('batch_id')!r}, expected Jour 3")
        r = client.get(f"/api/atelier/jour/{ids['jour1']}")
        if r.status_code != 200 or set(r.json()) != DETAIL_KEYS:
            fail(f"AT3: /api/atelier/jour/<Jour 1> -> {r.status_code} {r.text[:200]}")
        r = client.get(f"/api/atelier/jour/{ids['beta_day']}")
        if r.status_code != 404 or r.json().get("detail") != "Journée introuvable.":
            fail(f"AT3: a day of world B -> {r.status_code} {r.text}")

        reached += 1
        with Session(engine) as db:
            _character(db, ids["a"], "Cid", "player")
        r = client.get("/api/atelier")
        if r.status_code != 409 or r.json().get("detail") != CHOOSE_PC_MESSAGE:
            fail(f"AT3: two PCs, none chosen -> {r.status_code} {r.text}")
        dbmod.IS_SANDBOX = False
        r = client.get("/api/atelier")
        if r.status_code != 403 or r.json().get("detail") != ATELIER_SANDBOX_ONLY:
            fail(f"AT3: two PCs, outside the sandbox -> {r.status_code} {r.text} (the refusal must come first)")
    finally:
        dbmod.IS_SANDBOX = saved
    return reached


# --- AT4 -----------------------------------------------------------------------

def _read(path: pathlib.Path) -> str:
    if not path.is_file():
        fail(f"AT4: {path.relative_to(ROOT)} is missing")
        return ""
    return path.read_text(encoding="utf-8")


_BLOCK = re.compile(r"\{#if\s+([^}]*)\}|\{:else[^}]*\}|\{/if\}")


def _inside_sandbox_if(text: str, needle: str) -> bool:
    """True when `needle` sits inside an open `{#if environmentState.sandbox}`."""
    at = text.find(needle)
    if at < 0:
        return False
    stack: list[str] = []
    for m in _BLOCK.finditer(text, 0, at):
        token = m.group(0)
        if token.startswith("{#if"):
            stack.append(m.group(1).strip())
        elif token.startswith("{:else"):
            if stack:
                stack[-1] = "else:" + stack[-1]
        elif stack:
            stack.pop()
    return "environmentState.sandbox" in stack


def rule_at4() -> int:
    reached = 0
    router = _read(ROUTER_JS)
    m = re.search(r"export const SHELL_ROUTES\s*=\s*\[([^\]]*)\]", router)
    routes = re.findall(r'"([^"]*)"', m.group(1)) if m else []
    if not routes or routes[-1] != "/atelier":
        fail(f"AT4: router.js SHELL_ROUTES is {routes!r}, expected it to end with /atelier")
    app_routes: list = []
    if APP_PY.is_file():
        for node in ast.parse(APP_PY.read_text(encoding="utf-8")).body:
            if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "_SHELL_ROUTES"
                                                     for t in node.targets):
                app_routes = list(ast.literal_eval(node.value))
    if not app_routes or app_routes[-1] != "/atelier":
        fail(f"AT4: app.py _SHELL_ROUTES is {app_routes!r}, expected it to end with /atelier")
    reached += 1

    header = _read(HEADER)
    for needle, label in (("BAC À SABLE", "« BAC À SABLE »"),
                          ("switchSurface('atelier')}>Atelier</button>", "the Atelier mode-tab")):
        if needle not in header:
            fail(f"AT4: Header.svelte holds no {label}")
        elif not _inside_sandbox_if(header, needle):
            fail(f"AT4: Header.svelte's {label} sits outside an {{#if environmentState.sandbox}} block")
    if "<Atelier active=" not in _read(APP_SVELTE):
        fail("AT4: App.svelte does not mount <Atelier active=")
    reached += 1

    page = _read(ATELIER_SVELTE)
    for needle in ("Satisfaite", "Ce qui a changé dans le monde", "Journée en calcul…", "Ouvrir la file"):
        if needle not in page:
            fail(f"AT4: Atelier.svelte holds no « {needle} »")
    tag = re.search(r'<details class="atelier-effects"[^>]*>', page)
    if tag is None:
        fail('AT4: Atelier.svelte holds no <details class="atelier-effects"')
    elif re.search(r"\sopen\b", tag.group(0)[len('<details class="atelier-effects"'):]):
        fail("AT4: the effects' <details> opens by default")
    if not re.search(r"disabled=\{[^}]*pending", page):
        fail("AT4: no disabled={ naming pending in Atelier.svelte")
    reached += 1

    sources = sorted(ATELIER_DIR.rglob("*")) if ATELIER_DIR.is_dir() else []
    sources = [p for p in sources if p.suffix in (".svelte", ".js")] + [ENVIRONMENT_STORE]
    if len(sources) < 3:
        fail(f"AT4: {len(sources)} Atelier source file(s) read")
    for path in sources:
        if "fetch(" in _read(path):
            fail(f"AT4: {path.relative_to(ROOT)} calls fetch( (every request goes through api)")
    if "$effect" in _read(ATELIER_STORE):
        fail("AT4: atelier/atelier.svelte.js holds a $effect")
    assets = sorted(ASSETS.glob("*.js")) if ASSETS.is_dir() else []
    if not assets:
        fail("AT4: no built asset under cockpit/static/assets/")
    elif not any("BAC À SABLE" in (t := a.read_text(encoding="utf-8", errors="replace")) and "Satisfaite" in t
                 for a in assets):
        fail("AT4: no built asset carries « BAC À SABLE » and « Satisfaite » (rebuild)")
    reached += 1
    return reached


def main() -> None:
    try:
        engine = _fresh_engine()
    except Exception as exc:  # noqa: BLE001 -- an import failure is a FAILURE
        fail(f"fixture engine failed: {exc!r}")
        engine = None
    if engine is not None:
        from sqlmodel import Session

        for rule, want, fn in (("AT1", 1, lambda: rule_at1()),):
            try:
                if fn() != want:
                    fail(f"{rule}: not reached")
            except Exception as exc:  # noqa: BLE001
                fail(f"{rule} crashed: {exc!r}")
        try:
            with Session(engine) as db:
                ids = _fixture(db)
                if rule_at2(db, ids) != 1:
                    fail("AT2: not reached")
            if rule_at3(engine, ids) != 3:
                fail("AT3: not every case reached")
        except Exception as exc:  # noqa: BLE001
            fail(f"AT2/AT3 crashed: {exc!r}")

    try:
        if rule_at4() != 4:
            fail("AT4: not every static rule was reached")
    except Exception as exc:  # noqa: BLE001
        fail(f"AT4 crashed: {exc!r}")

    if FAILURES:
        for msg in FAILURES:
            print(f"FAIL: {msg}")
        sys.exit(1)
    print("PASS: atelier -- AT1-AT4: passages, states and effect labels; the active PC's days read; "
          "the Atelier routes answer only in the sandbox; the page and its sandbox chrome are built")
    sys.exit(0)


if __name__ == "__main__":
    main()

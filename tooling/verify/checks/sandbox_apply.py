"""G1 check for TICKET-0132 (BRIEF-0132-B) -- only the sandbox applies a day's proposals unreviewed (INV-72).

INV-72's enforcing check.

SA1 -- refusal: with `world_engine.db.IS_SANDBOX` False,
   `day_sandbox.auto_apply_day(db, <day>)` raises `SandboxOnly`; every
   proposal of the fixture keeps its status and `creator_notes`.
SA2 -- apply: world « Suivi », Brakk (player) and Odo (npc) built as
   `review_recording.py:_fixture` builds its characters; a game session, a
   batch and a `pass_play` of Brakk, `resolved`; the day's proposals in this
   `proposed_at` order: `ok` (`relation_change` with `entity_b_id`),
   `broken` (the same without it), `germ` (`entity_creation`), `offer`
   (`quest_offer_creation`), `done` (`relation_change`, `rejected`); plus
   `other` (a `proposed` `relation_change` of a second day) and `talk` (a
   `proposed` `relation_change` from a conversation, no day). With
   `IS_SANDBOX` True: `{"applied": 1, "needs_attention": 1, "left": 2}`;
   `ok` `applied`, `applied_at` and `reviewed_at` set, a `creator_notes`
   line equal to `sandbox-auto`; `broken` `approved`, notes holding
   `[apply error]` and a `sandbox-auto` line; `germ`, `offer` `proposed`,
   notes None; `done`, `other`, `talk` unchanged; zero `mutation_review`
   rows; a `relation` row between Brakk and Odo exists. A second call ->
   `{"applied": 0, "needs_attention": 0, "left": 2}`.
SA3 -- the worker: `run_day` with `routes.day.plan_day` / `resolve_day`
   swapped for stubs (as `day_runs.py` DR2) and `day_sandbox.auto_apply_day`
   swapped for a recorder. Not sandbox, both ok -> the recorder never
   called, no failure row; sandbox, both ok -> called once with the day's
   `pass_play` id, no failure row, `run_day` None; sandbox, the plan stub
   raises 409 -> not called, one failure row (plan); sandbox, the resolve
   stub raises 422 -> not called, one row (resolve); sandbox, the recorder
   raises `RuntimeError` -> `run_day` None, no failure row, the day
   `resolved`; sandbox, a `resolved` day handed to `run_day` -> not called.
SA4 -- static, code tokens (strings and comments dropped):
   `cockpit/day_runner.py` holds exactly one `auto_apply_day(`, inside
   `_auto_apply`; `_auto_apply(` is called once, inside an `If` whose test
   names `IS_SANDBOX`, at a line after `resolve_day(`, and not inside the
   `Try` that holds `resolve_day(`. Under `src/`, `auto_apply_day` is named
   only in `day_sandbox.py` and `day_runner.py`. In `day_sandbox.py`:
   `AUTO_SKIPPED_TYPES == ("entity_creation", "quest_offer_creation")`; the
   first statement of `auto_apply_day` after its docstring is the call
   `require_sandbox()`; exactly one `_approve_apply_and_commit(` call, with
   three positional arguments and no keyword; no `record_review`,
   `ReviewCall`, `_apply_mutation(` nor `.add(`.

The worker thread is never started; every swapped name is restored in
`finally`. A rule not reached is a FAILURE. Fresh temp-file SQLite database
(`WORLD_ENGINE_DATABASE_URL` set before any world_engine import) -- never
Nia's DB.
"""
from __future__ import annotations

import ast
import io
import os
import pathlib
import sys
import tempfile
import tokenize
from datetime import UTC, datetime, timedelta

ROOT = pathlib.Path(__file__).resolve().parents[3]
SRC = ROOT / "src"
PACKAGE = SRC / "world_engine"
RUNNER_PY = PACKAGE / "cockpit" / "day_runner.py"
SANDBOX_PY = PACKAGE / "cockpit" / "day_sandbox.py"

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


# --- fixture -------------------------------------------------------------------

def _fixture(db, name: str = "Suivi", active: bool = True) -> dict:
    from world_engine.models import Character, Entity, World

    world = World(name=name, is_active=active)
    db.add(world)
    db.flush()
    ids = {"world": world.id}
    for key in ("brakk", "odo"):
        row = Entity(world_id=world.id, type="character", name=key.capitalize())
        db.add(row)
        db.flush()
        ids[key] = row.id
        db.add(Character(id=row.id, world_id=world.id, character_type="player" if key == "brakk" else "npc"))
    db.commit()
    return ids


def _day(db, world_id: str, character_id: str, status: str = "resolved") -> tuple[str, str]:
    """A day through the sanctioned writers; (batch id, pass_play id)."""
    from world_engine.cockpit.routes.day import _get_or_open_session
    from world_engine.writes import write_batch, write_pass_play

    sess = _get_or_open_session(world_id, db)
    batch = write_batch(db, session_id=sess.id, changed_by="creator")
    db.add(batch)
    db.flush()
    pass_play = write_pass_play(db, batch_id=batch.id, session_id=sess.id, character_id=character_id,
                                declared_action="Je flâne.")
    pass_play.status = status
    db.add(pass_play)
    db.commit()
    return batch.id, pass_play.id


def _relation(ids: dict, with_b: bool = True) -> dict:
    payload = {"entity_a_id": ids["brakk"], "intensity_delta": 5, "relation_type": "trust"}
    if with_b:
        payload["entity_b_id"] = ids["odo"]
    return payload


def _proposal(db, ids: dict, mutation_type: str, payload: dict, *, pass_play_id=None,
              status: str = "proposed", at: datetime) -> str:
    from world_engine.models import ProposedMutation

    row = ProposedMutation(
        world_id=ids["world"], source_type="pass_play" if pass_play_id else "conversation",
        pass_play_id=pass_play_id, mutation_type=mutation_type, payload=payload, status=status,
        proposed_by="local_ai_window", proposed_at=at,
    )
    db.add(row)
    db.commit()
    return row.id


def _state(db, mut_id: str) -> tuple:
    from world_engine.models import ProposedMutation

    db.expire_all()
    row = db.get(ProposedMutation, mut_id)
    return row.status, row.creator_notes, row.reviewed_at, row.applied_at


# --- SA1, SA2 ------------------------------------------------------------------

def rule_sa1_sa2(engine) -> int:
    from sqlmodel import Session, func, select

    import world_engine.db as dbmod
    from world_engine.cockpit import day_sandbox
    from world_engine.models import MutationReview, Relation
    from world_engine.sandbox import SandboxOnly

    reached = 0
    saved = dbmod.IS_SANDBOX
    try:
        with Session(engine) as db:
            ids = _fixture(db)
            _, day = _day(db, ids["world"], ids["brakk"])
            _, second = _day(db, ids["world"], ids["brakk"])
            base = datetime.now(UTC) - timedelta(hours=1)
            muts = {}
            for i, (key, kind, payload, status) in enumerate((
                ("ok", "relation_change", _relation(ids), "proposed"),
                ("broken", "relation_change", _relation(ids, with_b=False), "proposed"),
                ("germ", "entity_creation", {"name": "Inconnu"}, "proposed"),
                ("offer", "quest_offer_creation", {}, "proposed"),
                ("done", "relation_change", _relation(ids), "rejected"),
            )):
                muts[key] = _proposal(db, ids, kind, payload, pass_play_id=day, status=status,
                                      at=base + timedelta(seconds=i))
            muts["other"] = _proposal(db, ids, "relation_change", _relation(ids), pass_play_id=second,
                                      at=base + timedelta(seconds=10))
            muts["talk"] = _proposal(db, ids, "relation_change", _relation(ids), at=base + timedelta(seconds=11))
            before = {k: _state(db, k_id) for k, k_id in muts.items()}

            # SA1
            reached += 1
            dbmod.IS_SANDBOX = False
            try:
                day_sandbox.auto_apply_day(db, day)
                fail("SA1: auto_apply_day ran outside the sandbox")
            except SandboxOnly:
                pass
            db.rollback()
            after = {k: _state(db, k_id) for k, k_id in muts.items()}
            if after != before:
                fail(f"SA1: a refused call changed rows: {before} -> {after}")

            # SA2
            reached += 1
            dbmod.IS_SANDBOX = True
            got = day_sandbox.auto_apply_day(db, day)
            if got != {"applied": 1, "needs_attention": 1, "left": 2}:
                fail(f"SA2: the first call answered {got!r}")
            status, notes, reviewed, applied = _state(db, muts["ok"])
            if status != "applied" or reviewed is None or applied is None \
                    or "sandbox-auto" not in (notes or "").splitlines():
                fail(f"SA2: ok is {(status, notes, reviewed, applied)!r}")
            status, notes, _, _ = _state(db, muts["broken"])
            lines = (notes or "").splitlines()
            if status != "approved" or not any("[apply error]" in ln for ln in lines) \
                    or "sandbox-auto" not in lines:
                fail(f"SA2: broken is {(status, notes)!r}")
            for key in ("germ", "offer"):
                status, notes, _, _ = _state(db, muts[key])
                if status != "proposed" or notes is not None:
                    fail(f"SA2: {key} is {(status, notes)!r}, expected proposed with no note")
            for key in ("done", "other", "talk"):
                if _state(db, muts[key]) != before[key]:
                    fail(f"SA2: {key} changed: {before[key]} -> {_state(db, muts[key])}")
            reviews = db.exec(select(func.count()).select_from(MutationReview)).one()
            if reviews != 0:
                fail(f"SA2: {reviews} mutation_review row(s) recorded")
            pair = {ids["brakk"], ids["odo"]}
            rels = [r for r in db.exec(select(Relation)).all() if {r.entity_a_id, r.entity_b_id} == pair]
            if not rels:
                fail("SA2: no relation between Brakk and Odo after the apply")
            again = day_sandbox.auto_apply_day(db, day)
            if again != {"applied": 0, "needs_attention": 0, "left": 2}:
                fail(f"SA2: the second call answered {again!r}")
    finally:
        dbmod.IS_SANDBOX = saved
    return reached


# --- SA3 -----------------------------------------------------------------------

def rule_sa3(engine) -> int:
    from fastapi import HTTPException
    from sqlmodel import Session, select

    import world_engine.db as dbmod
    from world_engine.cockpit import day_runner, day_sandbox
    from world_engine.cockpit.routes import day as day_route
    from world_engine.models import DayRunFailure, PassPlay

    behaviour: dict = {}
    recorded: list[str] = []

    def _set(batch_id, session, status):
        row = session.exec(select(PassPlay).where(PassPlay.batch_id == batch_id)).first()
        row.status = status
        session.add(row)
        session.commit()

    def plan_stub(batch_id, session):
        if behaviour.get("plan") is not None:
            raise behaviour["plan"]
        _set(batch_id, session, "resolving")
        return {}

    def resolve_stub(batch_id, session):
        if behaviour.get("resolve") is not None:
            raise behaviour["resolve"]
        _set(batch_id, session, "resolved")
        return {}

    def recorder(session, pass_play_id):
        recorded.append(pass_play_id)
        if behaviour.get("auto") is not None:
            raise behaviour["auto"]
        return {"applied": 0, "needs_attention": 0, "left": 0}

    def failures(db, pp_id):
        db.rollback()
        return [(r.stage, r.code) for r in
                db.exec(select(DayRunFailure).where(DayRunFailure.pass_play_id == pp_id)).all()]

    def status_of(db, pp_id):
        db.rollback()
        return db.get(PassPlay, pp_id).status

    originals = (day_route.plan_day, day_route.resolve_day, day_sandbox.auto_apply_day, dbmod.IS_SANDBOX)
    day_route.plan_day, day_route.resolve_day = plan_stub, resolve_stub
    day_sandbox.auto_apply_day = recorder
    reached = 0
    try:
        with Session(engine) as db:
            ids = _fixture(db, "Atelier", active=False)
            world, pc = ids["world"], ids["brakk"]

            def case(label, *, sandbox, plan=None, resolve=None, auto=None, status="submitted"):
                recorded.clear()
                behaviour.update(plan=plan, resolve=resolve, auto=auto)
                dbmod.IS_SANDBOX = sandbox
                batch, pp = _day(db, world, pc, status=status)
                return day_runner.run_day(batch), pp

            reached += 1
            got, pp = case("plain", sandbox=False)
            if recorded or failures(db, pp) or got is not None:
                fail(f"SA3 (not sandbox): got {got!r}, recorder {recorded!r}, failures {failures(db, pp)!r}")

            reached += 1
            got, pp = case("sandbox", sandbox=True)
            if recorded != [pp] or failures(db, pp) or got is not None:
                fail(f"SA3 (sandbox ok): got {got!r}, recorder {recorded!r}, failures {failures(db, pp)!r}")

            reached += 1
            got, pp = case("plan", sandbox=True, plan=HTTPException(409, "ambigu"))
            if recorded or failures(db, pp) != [("plan", "blocked")]:
                fail(f"SA3 (plan raises): recorder {recorded!r}, failures {failures(db, pp)!r}")

            reached += 1
            got, pp = case("resolve", sandbox=True, resolve=HTTPException(422, "non"), status="resolving")
            if recorded or failures(db, pp) != [("resolve", "rejected")]:
                fail(f"SA3 (resolve raises): recorder {recorded!r}, failures {failures(db, pp)!r}")

            reached += 1
            got, pp = case("auto", sandbox=True, auto=RuntimeError("boom"))
            if got is not None or recorded != [pp] or failures(db, pp) or status_of(db, pp) != "resolved":
                fail(f"SA3 (auto-apply raises): got {got!r}, recorder {recorded!r}, "
                     f"failures {failures(db, pp)!r}, status {status_of(db, pp)!r}")

            reached += 1
            got, pp = case("resolved", sandbox=True, status="resolved")
            if recorded or got is not None:
                fail(f"SA3 (resolved day): got {got!r}, recorder {recorded!r}")
    finally:
        day_route.plan_day, day_route.resolve_day, day_sandbox.auto_apply_day, dbmod.IS_SANDBOX = originals
    return reached


# --- SA4 -----------------------------------------------------------------------

def _code_tokens(path: pathlib.Path) -> list[tuple[str, int]]:
    """(token text, line) of every code token: strings and comments dropped."""
    out = []
    for tok in tokenize.generate_tokens(io.StringIO(path.read_text(encoding="utf-8")).readline):
        if tok.type in (tokenize.NAME, tokenize.OP):
            out.append((tok.string, tok.start[0]))
    return out


def _calls_named(tokens, name: str) -> list[int]:
    return [line for (t, line), (nxt, _) in zip(tokens, tokens[1:]) if t == name and nxt == "("]


def _call_name(node) -> str | None:
    if not isinstance(node, ast.Call):
        return None
    if isinstance(node.func, ast.Name):
        return node.func.id
    if isinstance(node.func, ast.Attribute):
        return node.func.attr
    return None


def _parse(path: pathlib.Path):
    if not path.is_file():
        fail(f"SA4: {path.relative_to(ROOT)} is missing")
        return None
    try:
        return ast.parse(path.read_text(encoding="utf-8"))
    except SyntaxError as exc:
        fail(f"SA4: {path.relative_to(ROOT)} does not parse: {exc}")
        return None


def _parents(tree) -> dict:
    out = {}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            out[child] = node
    return out


def rule_sa4() -> int:
    reached = 0
    tree = _parse(RUNNER_PY)
    if tree is not None:
        reached += 1
        tokens = _code_tokens(RUNNER_PY)
        if len(_calls_named(tokens, "auto_apply_day")) != 1:
            fail(f"SA4: day_runner.py holds {len(_calls_named(tokens, 'auto_apply_day'))} auto_apply_day( calls")
        parents = _parents(tree)

        def ancestors(node):
            while node in parents:
                node = parents[node]
                yield node

        for call in (n for n in ast.walk(tree) if _call_name(n) == "auto_apply_day"):
            if not any(isinstance(a, ast.FunctionDef) and a.name == "_auto_apply" for a in ancestors(call)):
                fail("SA4: auto_apply_day( sits outside _auto_apply")
        auto_calls = [n for n in ast.walk(tree) if _call_name(n) == "_auto_apply"]
        resolve_calls = [n for n in ast.walk(tree) if _call_name(n) == "resolve_day"]
        if len(auto_calls) != 1:
            fail(f"SA4: _auto_apply( is called {len(auto_calls)} times, expected once")
        if not resolve_calls:
            fail("SA4: day_runner.py never calls resolve_day(")
        if len(auto_calls) == 1 and resolve_calls:
            call = auto_calls[0]
            ifs = [a for a in ancestors(call) if isinstance(a, ast.If)]
            if not any(any(isinstance(n, ast.Attribute) and n.attr == "IS_SANDBOX"
                           or isinstance(n, ast.Name) and n.id == "IS_SANDBOX" for n in ast.walk(i.test))
                       for i in ifs):
                fail("SA4: _auto_apply( is not inside an If naming IS_SANDBOX")
            if call.lineno <= max(r.lineno for r in resolve_calls):
                fail("SA4: _auto_apply( comes before resolve_day(")
            resolve_tries = {next((a for a in ancestors(r) if isinstance(a, ast.Try)), None)
                             for r in resolve_calls} - {None}
            if not resolve_tries:
                fail("SA4: resolve_day( sits in no Try")
            if any(a in resolve_tries for a in ancestors(call)):
                fail("SA4: _auto_apply( sits inside the Try that holds resolve_day(")

    reached += 1
    namers = []
    for path in PACKAGE.rglob("*.py"):
        if any(t == "auto_apply_day" for t, _ in _code_tokens(path)):
            namers.append(path.relative_to(PACKAGE).as_posix())
    if sorted(namers) != ["cockpit/day_runner.py", "cockpit/day_sandbox.py"]:
        fail(f"SA4: auto_apply_day is named in {sorted(namers)}")

    tree = _parse(SANDBOX_PY)
    if tree is not None:
        reached += 1
        skipped = None
        for stmt in tree.body:
            target = stmt.target if isinstance(stmt, ast.AnnAssign) else (
                stmt.targets[0] if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 else None)
            if isinstance(target, ast.Name) and target.id == "AUTO_SKIPPED_TYPES":
                try:
                    skipped = ast.literal_eval(stmt.value)
                except ValueError:
                    skipped = "<not a literal>"
        if skipped != ("entity_creation", "quest_offer_creation"):
            fail(f"SA4: AUTO_SKIPPED_TYPES is {skipped!r}")
        func = next((n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "auto_apply_day"), None)
        if func is None:
            fail("SA4: day_sandbox.py has no auto_apply_day")
        else:
            body = func.body
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
                    and isinstance(body[0].value.value, str):
                body = body[1:]
            first = body[0] if body else None
            if not (isinstance(first, ast.Expr) and _call_name(first.value) == "require_sandbox"
                    and not first.value.args and not first.value.keywords):
                fail("SA4: the first statement of auto_apply_day is not require_sandbox()")
        helpers = [n for n in ast.walk(tree) if _call_name(n) == "_approve_apply_and_commit"]
        if len(helpers) != 1:
            fail(f"SA4: day_sandbox.py calls _approve_apply_and_commit( {len(helpers)} times")
        elif len(helpers[0].args) != 3 or helpers[0].keywords:
            fail("SA4: _approve_apply_and_commit( is not called with three positional arguments only")
        tokens = _code_tokens(SANDBOX_PY)
        names = {t for t, _ in tokens}
        for banned in ("record_review", "ReviewCall"):
            if banned in names:
                fail(f"SA4: day_sandbox.py names {banned}")
        if _calls_named(tokens, "_apply_mutation"):
            fail("SA4: day_sandbox.py calls _apply_mutation(")
        if [1 for (a, _), (b, _), (c, _) in zip(tokens, tokens[1:], tokens[2:])
                if a == "." and b == "add" and c == "("]:
            fail("SA4: day_sandbox.py calls .add(")
    return reached


def main() -> None:
    try:
        engine = _fresh_engine()
    except Exception as exc:  # noqa: BLE001 -- an import failure is a FAILURE
        fail(f"fixture engine failed: {exc!r}")
        engine = None
    if engine is not None:
        for rule, want, fn in (("SA1/SA2", 2, rule_sa1_sa2), ("SA3", 6, rule_sa3)):
            try:
                got = fn(engine)
            except Exception as exc:  # noqa: BLE001
                fail(f"{rule} crashed: {exc!r}")
                continue
            if got != want:
                fail(f"{rule}: {got} of {want} cases reached")
    if rule_sa4() != 3:
        fail("SA4: not every static rule was reached")

    if FAILURES:
        for msg in FAILURES:
            print(f"FAIL: {msg}")
        sys.exit(1)
    print("PASS: sandbox_apply -- only the sandbox applies a day's proposals, after its resolution, "
          "unreviewed, never a creation nor a quest offer (INV-72)")
    sys.exit(0)


if __name__ == "__main__":
    main()

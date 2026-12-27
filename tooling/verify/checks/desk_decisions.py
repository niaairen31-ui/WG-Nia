"""G1 check for TICKET-0133 (BRIEF-0133-A) -- the desk's closed list, its questions and its decision client hold together, and the bench asks the same questions with nothing but Ollama.

DD1 -- the list. `DESK_KINDS` keys are unique and non-empty, each with a
   label, a description and an example; `OUT_OF_LIST` is none of them; only
   `personnage_rattacher` needs a germ, and `offered_kinds(False)` drops it.
DD2 -- the questions. Every builder gives 2 to 26 options with unique keys;
   `coded` over 40 candidates keeps 25 plus `NONE_KEY`, drops a repeated
   value, shows no `value`, and `resolve` gives the candidate back.
DD3 -- the client, both engines stubbed. `engine_for` on six names; a
   systemone answer gives its confidence and the options ranked by
   probability; a chat answer « sur » is 1.0, « hesite » 0.0; an answer
   outside the options raises `DecisionError` on both engines.
DD4 -- the bench. `tooling/bench/desk_comments_fr.json` loads through
   `bench_desk.load_cases` with at least 25 cases, every kind and
   `OUT_OF_LIST` labelled at least twice; the bench, `desk_prompts` and what
   they import need no third-party module (a subprocess with `-S`).

No DB, no model, no network. A rule that collects nothing fails.
"""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys
from collections import Counter

ROOT = pathlib.Path(__file__).resolve().parents[3]
CASES = ROOT / "tooling" / "bench" / "desk_comments_fr.json"
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

FAILURES: list[str] = []


def fail(msg: str) -> None:
    FAILURES.append(msg)


def rule_dd1() -> None:
    from world_engine.desk_kinds import DESK_KINDS, OUT_OF_LIST, offered_kinds

    keys = [k.key for k in DESK_KINDS]
    if not keys or len(set(keys)) != len(keys) or OUT_OF_LIST in keys:
        fail(f"DD1: the kinds are {keys}")
    for kind in DESK_KINDS:
        if not all(s.strip() for s in (kind.key, kind.label, kind.description, kind.example)):
            fail(f"DD1: {kind.key!r} has an empty text")
    dropped = set(keys) - {k.key for k in offered_kinds(False)}
    if dropped != {"personnage_rattacher"} or len(offered_kinds(True)) != len(keys):
        fail(f"DD1: without a germ, {sorted(dropped)} are dropped")


def rule_dd2() -> None:
    from world_engine import desk_questions as dq

    people = [dq.Candidate(f"uuid-{n % 39}", f"Nom {n}") for n in range(40)]
    coded = dq.entity_question(people)
    keys = [o.key for o in coded.question.options]
    if len(keys) != 26 or keys[-1] != dq.NONE_KEY or len(set(keys)) != 26:
        fail(f"DD2: 40 candidates give {len(keys)} options ending with {keys[-1]!r}")
    if any("uuid-" in o.key + o.description for o in coded.question.options):
        fail("DD2: an option shows a candidate's value")
    if coded.resolve("e2") != people[1] or coded.resolve(dq.NONE_KEY) is not None:
        fail("DD2: resolve does not give the candidate back")
    two = [dq.Candidate("a", "A"), dq.Candidate("a", "B")]
    if len(dq.fact_question(two).question.options) != 2:
        fail("DD2: a repeated value is offered twice")
    for name, question in (("kind", dq.kind_question(True)), ("narrative", dq.narrative_question()),
                           ("relation", dq.relation_question()), ("intensity", dq.intensity_question()),
                           ("passage", dq.passage_question(["x"]).question), ("moment", dq.moment_question()), ("also", dq.also_question(True)),
                           ("place", dq.place_question(people).question)):
        if not 2 <= len(question.options) <= 26 or any(not o.description.strip() for o in question.options):
            fail(f"DD2: the {name} question has {len(question.options)} options")


def rule_dd3() -> None:
    from world_engine import decision_client as dc

    for model, want in (("nimble:9b", "systemone"), ("library/clef-flash", "systemone"), ("tev1:4b", "systemone"),
                        ("qwen3:14b", "chat"), ("huihui_ai/qwen3-abliterated:8b-v2", "chat"), ("clefable", "chat")):
        if dc.engine_for(model) != want:
            fail(f"DD3: engine_for({model!r}) -> {dc.engine_for(model)!r}")
    question = dc.Question("Q ?", tuple(dc.Option(k, k.upper()) for k in "abc"))

    def ask(model, **stub):
        return dc.decide(question, {"x": "y"}, model=model, system_prompt="S", user_template="{state}{question}{options}",
                         **stub)

    got = ask("nimble:9b", post=lambda **_k: {"decision": {
        "choice": "b", "confidence": 0.7, "probabilities": {"a": 0.1, "b": 0.6, "c": 0.3}}})
    if (got.choice, got.confidence, got.ranked, got.engine) != ("b", 0.7, ("b", "c", "a"), "systemone"):
        fail(f"DD3: systemone -> {got}")
    for word, confidence in (("sur", 1.0), ("hesite", 0.0)):
        got = ask("qwen3:14b", chat=lambda *_a, w=word, **_k: json.dumps({"choix": "c", "second": "a", "certitude": w}))
        if (got.choice, got.confidence, got.ranked) != ("c", confidence, ("c", "a", "b")):
            fail(f"DD3: chat « {word} » -> {got}")
    for model, stub in (("nimble", {"post": lambda **_k: {"decision": {"choice": "z"}}}),
                        ("qwen3:14b", {"chat": lambda *_a, **_k: '{"choix": "z"}'})):
        try:
            ask(model, **stub)
            fail(f"DD3: {model} accepted an answer outside the options")
        except dc.DecisionError:
            pass


def rule_dd4() -> None:
    import bench_desk
    from world_engine.desk_kinds import KIND_BY_KEY, OUT_OF_LIST

    data = bench_desk.load_cases(CASES)
    count = Counter(case["sorte"] for case in data["cas"])
    if len(data["cas"]) < 25:
        fail(f"DD4: {len(data['cas'])} case(s)")
    for key in (*KIND_BY_KEY, OUT_OF_LIST):
        if count[key] < 2:
            fail(f"DD4: {key} is labelled {count[key]} time(s)")
    asked = sum(len(bench_desk.questions_for(case, data)) for case in data["cas"])
    if asked <= len(data["cas"]):
        fail(f"DD4: {asked} question(s) over {len(data['cas'])} cases")
    code = f"import sys; sys.path[:0]=[{str(ROOT / 'scripts')!r}]; import bench_desk"
    run = subprocess.run([sys.executable, "-S", "-c", code], capture_output=True, text=True, timeout=10)
    if run.returncode:
        fail(f"DD4: the bench needs more than the standard library: {run.stderr.strip().splitlines()[-1:]}")


def main() -> None:
    for rule in (rule_dd1, rule_dd2, rule_dd3, rule_dd4):
        try:
            rule()
        except Exception as exc:  # noqa: BLE001 -- a crash is a FAILURE
            fail(f"{rule.__name__} crashed: {exc!r}")
        except SystemExit as exc:
            fail(f"{rule.__name__} exited: {exc}")
    if FAILURES:
        for msg in FAILURES:
            print(f"FAIL: {msg}")
        sys.exit(1)
    print("PASS: desk_decisions -- DD1-DD4: the closed list, its questions, both decision engines, and the bench")


if __name__ == "__main__":
    main()

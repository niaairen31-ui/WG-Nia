"""Bench the desk's decision models on labelled French comments: accuracy per step, time, and the confidence floor worth setting (TICKET-0133).

Runs alone: no database, no WORLD_ENGINE_ENV, only Ollama. It asks the very
questions the desk asks (`desk_questions`) through the very client it uses
(`decision_client`). Each step is measured with the right previous answers,
so an error on the kind never spoils the target's score.

Usage
-----
    python scripts/bench_desk.py
    python scripts/bench_desk.py --modeles nimble:9b,clef-flash,qwen3:14b
    python scripts/bench_desk.py --limite 5        # a quick try

Writes every answer to ~/.world_engine/bench/desk-<date>.json and prints one
table per model.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

# UTF-8 console on Windows.
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import desk_prompts as prompts  # noqa: E402
from world_engine import desk_questions as dq  # noqa: E402
from world_engine.decision_client import DecisionError, decide  # noqa: E402
from world_engine.desk_kinds import KIND_BY_KEY, OUT_OF_LIST  # noqa: E402
from world_engine.llm_parse import LlmParseError  # noqa: E402
from world_engine.ollama_client import OllamaError, ping  # noqa: E402

CASES = ROOT / "tooling" / "bench" / "desk_comments_fr.json"
OUT_DIR = Path.home() / ".world_engine" / "bench"
DEFAULT_MODELS = "nimble:9b,clef-flash,tev1:4b,qwen3:14b"
FLOORS = (0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9)
STEPS = (("sorte", "Sorte"), ("recit", "Récit aussi ?"), ("cible", "Fiche visée"), ("fait", "Fait visé"))


def load_cases(path: Path) -> dict:
    """The bench file, every label checked against the closed list."""
    data = json.loads(path.read_text(encoding="utf-8"))
    for case in data["cas"]:
        where = f"{path.name} {case['id']}"
        if case["sorte"] != OUT_OF_LIST and case["sorte"] not in KIND_BY_KEY:
            raise SystemExit(f"{where} : sorte inconnue {case['sorte']!r}")
        if case["passage"] not in data["passages"]:
            raise SystemExit(f"{where} : passage inconnu {case['passage']!r}")
        if case["recit"] not in (None, dq.YES, dq.NO):
            raise SystemExit(f"{where} : « recit » vaut oui, non ou null")
        if case["cible"] is not None and case["cible"] not in data["entites"]:
            raise SystemExit(f"{where} : cible inconnue {case['cible']!r}")
        if case["fait"] is not None and case["fait"] not in data["faits"].get(case["cible"], []):
            raise SystemExit(f"{where} : fait inconnu {case['fait']!r}")
    return data


def questions_for(case: dict, data: dict) -> list[tuple[str, dq.Question, dict, str]]:
    """(step, question, state, right key) for each step the case labels."""
    passage = data["passages"][case["passage"]]
    out = [("sorte", dq.kind_question(True), dq.state(case["commentaire"], passage), case["sorte"])]
    if case["sorte"] == OUT_OF_LIST:
        return out
    label = KIND_BY_KEY[case["sorte"]].label
    if case["cible"] is not None:
        coded = dq.entity_question([dq.Candidate(n, n) for n in data["entites"]])
        right = next(k for k, c in coded.values.items() if c.value == case["cible"])
        out.append(("cible", coded.question, dq.state(case["commentaire"], passage, understood={"correction": label}), right))
    understood = {"correction": label, **({"fiche": case["cible"]} if case["cible"] else {})}
    if case["fait"] is not None:
        coded = dq.fact_question([dq.Candidate(f, f) for f in data["faits"][case["cible"]]])
        right = next(k for k, c in coded.values.items() if c.value == case["fait"])
        out.append(("fait", coded.question, dq.state(case["commentaire"], passage, understood=understood), right))
    if case["recit"] is not None:
        out.append(("recit", dq.narrative_question(), dq.state(case["commentaire"], passage, understood=understood),
                    case["recit"]))
    return out


def run_model(model: str, data: dict, limit: int | None) -> list[dict]:
    rows = []
    for case in data["cas"][:limit]:
        for step, question, state, right in questions_for(case, data):
            start = time.perf_counter()
            row = {"model": model, "case": case["id"], "step": step, "right": right}
            try:
                got = decide(question, state, model=model, system_prompt=prompts.DESK_DECISION_SYSTEM_PROMPT,
                             user_template=prompts.DESK_DECISION_USER_TEMPLATE)
                row.update(choice=got.choice, confidence=got.confidence, second=got.ranked[1], engine=got.engine,
                           ok=got.choice == right, error=None)
            except (DecisionError, LlmParseError) as exc:
                row.update(choice=None, confidence=0.0, second=None, engine=None, ok=False, error=str(exc))
            row["ms"] = round((time.perf_counter() - start) * 1000)
            rows.append(row)
            print("." if row["ok"] else "x", end="", flush=True)
    print()
    return rows


def floors(rows: list[dict]) -> list[tuple[float, int, int]]:
    """(floor, share asked to Nia in %, errors left among the rest)."""
    out = []
    for floor in FLOORS:
        kept = [r for r in rows if r["confidence"] >= floor]
        asked = round(100 * (len(rows) - len(kept)) / len(rows))
        out.append((floor, asked, sum(1 for r in kept if not r["ok"])))
    return out


def report(model: str, rows: list[dict]) -> None:
    print(f"\n=== {model} ({rows[0]['engine'] or 'aucune réponse lisible'})")
    for step, label in STEPS:
        mine = [r for r in rows if r["step"] == step]
        if mine:
            good = sum(r["ok"] for r in mine)
            print(f"  {label:<15} {good:>3} / {len(mine):<3} ({round(100 * good / len(mine))} %)")
    asked = [r for r in rows if r["step"] != "recit"]
    top2 = sum(1 for r in asked if r["right"] in (r["choice"], r["second"]))
    print(f"  Bonne réponse parmi les deux premières : {round(100 * top2 / len(asked))} %")
    print(f"  Temps médian    {round(statistics.median(r['ms'] for r in rows))} ms par décision")
    print("  Seuil   te demande   erreurs restantes")
    for floor, share, errors in floors(asked):
        print(f"   {floor:.1f}      {share:>3} %        {errors}")
    for r in rows:
        if not r["ok"]:
            print(f"    x {r['case']} {r['step']}: {r['choice']} au lieu de {r['right']} "
                  f"(confiance {r['confidence']:.2f}){' -- ' + r['error'] if r['error'] else ''}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Banc d'essai des modèles de décision du guichet.")
    parser.add_argument("--modeles", default=DEFAULT_MODELS, help="noms Ollama séparés par des virgules")
    parser.add_argument("--fichier", type=Path, default=CASES)
    parser.add_argument("--limite", type=int, default=None, help="seulement les N premiers commentaires")
    args = parser.parse_args()
    data = load_cases(args.fichier)
    try:
        installed = set(ping())
    except OllamaError as exc:
        print(exc)
        return 1
    everything: list[dict] = []
    for model in [m.strip() for m in args.modeles.split(",") if m.strip()]:
        if model not in installed and f"{model}:latest" not in installed:
            print(f"\n{model} n'est pas installé : ollama pull {model}")
            continue
        print(f"\n{model} ", end="", flush=True)
        try:
            rows = run_model(model, data, args.limite)
        except OllamaError as exc:
            print(f"\n{model} : {exc}")
            continue
        everything += rows
        report(model, rows)
    if not everything:
        return 1
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / f"desk-{datetime.now():%Y%m%d-%H%M%S}.json"
    out.write_text(json.dumps(everything, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nToutes les réponses : {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

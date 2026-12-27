"""G1 check for TICKET-0137 (BRIEF-0137-D) -- the desk's new prompt texts reach a database that already has the desk, and keep what the creator changed.

PD1 -- on a database at TICKET-0134's texts, one edited in the Prompts tab:
   `apply_ticket_0137_desk_prompts.py` creates `pt-desk-occupation` and gives
   `pt-desk-passage` one new version, whose rule is the seed's and whose edit
   is kept; the old version is untouched; every other head has one version.
PD2 -- a second run writes nothing.
PD3 -- a text where the rule stands in neither form is said, and left alone.
PD4 -- a fresh seed holds the new rule, and not the old one.

Fresh temp database; no Ollama.
"""
from __future__ import annotations

import os
import pathlib
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts" / "apply_ticket_0137_desk_prompts.py"
os.environ["WORLD_ENGINE_DATABASE_URL"] = f"sqlite:///{pathlib.Path(tempfile.mkdtemp()) / 'check.db'}"
os.environ["WORLD_ENGINE_ENV"] = "test"
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]
EDIT = "- Écris au passé."

FAILURES: list[str] = []


def fail(msg: str) -> None:
    FAILURES.append(msg)


def _run() -> str:
    done = subprocess.run([sys.executable, str(SCRIPT)], capture_output=True, text=True, encoding="utf-8",
                          env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    if done.returncode:
        fail(f"the script exits {done.returncode}: {done.stderr[-300:]}")
    return done.stdout


def _versions(engine) -> dict[str, list[str]]:
    from sqlmodel import Session, select

    from world_engine.models import PromptVersion

    out: dict[str, list[str]] = {}
    with Session(engine) as db:
        for row in db.exec(select(PromptVersion).order_by(PromptVersion.prompt_template_id, PromptVersion.version_number)).all():
            out.setdefault(row.prompt_template_id, []).append(row.system_prompt)
    return out


def main() -> None:
    try:
        from sqlmodel import Session, SQLModel

        import desk_prompts
        import seed_pilot
        import world_engine.models  # noqa: F401
        from world_engine.db import engine
        from world_engine.writes import write_prompt_version

        old, new = desk_prompts.DESK_PASSAGE_FRAGMENT_0137
        seeded = desk_prompts.DESK_PASSAGE_SYSTEM_PROMPT
        if new not in seeded or old in seeded:
            fail("PD4: the seed's text does not hold the new rule alone")
        before_text = seeded.replace(new, old) + "\n" + EDIT
        SQLModel.metadata.create_all(engine)
        with Session(engine) as db:
            for entry in seed_pilot.DESK_PROMPT_HEADS:
                if entry["id"] == "pt-desk-occupation":
                    continue
                text = before_text if entry["id"] == "pt-desk-passage" else entry["system_prompt"]
                seed_pilot.upsert_prompt_template(db, **{**entry, "system_prompt": text})
            db.commit()
        before = _versions(engine)
        held_text = before["pt-desk-passage"][0]
        if old not in held_text or not held_text.endswith(EDIT):
            fail("PD1: the fixture does not hold TICKET-0134's text")
        _run()
        after = _versions(engine)
        want = {**before, "pt-desk-occupation": [desk_prompts.DESK_OCCUPATION_SYSTEM_PROMPT],
                "pt-desk-passage": [held_text, held_text.replace(old, new)]}
        if len(before) < 6 or after != want:
            fail(f"PD1: the versions differ on {sorted(k for k in want if after.get(k) != want[k])}")
        _run()
        if _versions(engine) != after:
            fail("PD2: a second run wrote something")
        with Session(engine) as db:
            write_prompt_version(db, template_id="pt-desk-passage", system_prompt="Autre.", user_template="{passage}", note="x")
            db.commit()
        held = _versions(engine)
        if "edit by hand" not in _run() or _versions(engine) != held:
            fail("PD3: a text without the rule was changed, or nothing was said")
    except Exception as exc:  # noqa: BLE001 -- a crash is a FAILURE
        fail(f"crashed: {exc!r}")
    if FAILURES:
        for msg in FAILURES:
            print(f"FAIL: {msg}")
        sys.exit(1)
    print("PASS: desk_prompt_delivery -- PD1-PD4: the new texts delivered once, the creator's edits kept")


if __name__ == "__main__":
    main()

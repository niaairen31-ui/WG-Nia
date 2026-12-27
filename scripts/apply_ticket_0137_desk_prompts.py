"""One-shot, idempotent delivery of the desk's `desk_occupation` prompt head
and of the new `desk_passage` rule onto the live DB (TICKET-0137,
BRIEF-0137-C, BRIEF-0137-D).

Same CREATE-HEAD pattern as apply_ticket_0134_desk_rule_prompt.py: it goes
over every desk head, so a database that lacks an older one gets it too. It
embeds NO prompt text and NO head fields -- both come from
seed_pilot.DESK_PROMPT_HEADS (single source) -- and relies on
upsert_prompt_template's idempotence (S2): an existing head's text is never
touched.

The rule is one fragment of `pt-desk-passage`'s CURRENT text
(desk_prompts.DESK_PASSAGE_FRAGMENT_0137), so an edit made in the Prompts tab
is kept: new text present -> unchanged; old text present -> replaced in a new
`prompt_version`, the old one untouched; neither -> said, to edit by hand.

Touches nothing else: no canon row, no other template. Safe to re-run.

    python scripts/apply_ticket_0137_desk_prompts.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

_env = os.environ.get("WORLD_ENGINE_ENV")
if _env not in ("prod", "test", "sandbox"):
    print(
        "apply_ticket_0137_desk_prompts.py refuses to run unless "
        f"WORLD_ENGINE_ENV is 'prod', 'test' or 'sandbox' (got: {_env or 'unset'})."
    )
    sys.exit(1)

SRC = Path(__file__).resolve().parent.parent / "src"
sys.path.insert(0, str(SRC))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from sqlmodel import Session  # noqa: E402

import desk_prompts  # noqa: E402
import seed_pilot  # noqa: E402
from world_engine.db import engine  # noqa: E402
from world_engine.models import PromptTemplate  # noqa: E402
from world_engine.prompt_store import current_prompt  # noqa: E402
from world_engine.writes import write_prompt_version  # noqa: E402

PASSAGE_HEAD = "pt-desk-passage"
NOTE = "TICKET-0137 BRIEF-0137-D -- a rewrite drops what the comment replaces"


def deliver_heads(session: Session) -> None:
    seen = {name: len(getattr(seed_pilot, name)) for name in ("_created", "_updated", "_existing")}
    for entry in seed_pilot.DESK_PROMPT_HEADS:
        seed_pilot.upsert_prompt_template(session, **entry)
    session.commit()
    for name, start in seen.items():
        for table, id_ in getattr(seed_pilot, name)[start:]:
            print(f"{name[1:]:<8} {table}/{id_}")


def deliver_passage_rule(session: Session) -> None:
    current = current_prompt(session, session.get(PromptTemplate, PASSAGE_HEAD))
    old, new = desk_prompts.DESK_PASSAGE_FRAGMENT_0137
    if new in current.system_prompt:
        print(f"{PASSAGE_HEAD}: unchanged (v{current.version_number})")
        return
    if old not in current.system_prompt:
        print(f"{PASSAGE_HEAD}: fragment not found, edit by hand -- {old}")
        return
    version = write_prompt_version(session, template_id=PASSAGE_HEAD, user_template=current.user_template, note=NOTE,
                                   system_prompt=current.system_prompt.replace(old, new))
    session.commit()
    print(f"{PASSAGE_HEAD}: v{current.version_number} -> v{version.version_number}")


def main() -> None:
    sys.stdout.reconfigure(errors="replace")
    with Session(engine) as session:
        deliver_heads(session)
        deliver_passage_rule(session)


if __name__ == "__main__":
    main()

"""One-shot, idempotent delivery of the desk's `desk_rule` prompt head onto
the live DB (TICKET-0134, BRIEF-0134-D).

Same CREATE-HEAD pattern as apply_ticket_0133_desk_prompts.py: it goes over
every desk head, so a database that never had the 0133 ones gets them too.
It embeds NO prompt text and NO head fields -- both come from
seed_pilot.DESK_PROMPT_HEADS (single source) -- and relies on
upsert_prompt_template's idempotence (S2): a first run reports the head
`created`, a second run `existing`, and an existing head's text is never
touched.

Touches nothing else: no canon row, no other template.

Safe to re-run.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

_env = os.environ.get("WORLD_ENGINE_ENV")
if _env not in ("prod", "test", "sandbox"):
    print(
        "apply_ticket_0134_desk_rule_prompt.py refuses to run unless "
        f"WORLD_ENGINE_ENV is 'prod', 'test' or 'sandbox' (got: {_env or 'unset'})."
    )
    sys.exit(1)

SRC = Path(__file__).resolve().parent.parent / "src"
sys.path.insert(0, str(SRC))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from sqlmodel import Session  # noqa: E402

import seed_pilot  # noqa: E402
from world_engine.db import engine  # noqa: E402


def main() -> None:
    with Session(engine) as session:
        before_created = len(seed_pilot._created)
        before_updated = len(seed_pilot._updated)
        before_existing = len(seed_pilot._existing)

        for entry in seed_pilot.DESK_PROMPT_HEADS:
            seed_pilot.upsert_prompt_template(session, **entry)
        session.commit()

        for table, id_ in seed_pilot._created[before_created:]:
            print(f"created  {table}/{id_}")
        for table, id_ in seed_pilot._updated[before_updated:]:
            print(f"updated  {table}/{id_}")
        for table, id_ in seed_pilot._existing[before_existing:]:
            print(f"existing {table}/{id_}")


if __name__ == "__main__":
    main()

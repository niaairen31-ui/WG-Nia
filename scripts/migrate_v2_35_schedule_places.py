"""Migration v2.35 — an NPC may have no fixed place at a moment of the day (TICKET-0137, BRIEF-0137-A).

Index only, no row is written: the unique index `idx_npc_schedule_npc_phase`
(npc_id, phase) gives way to `idx_npc_schedule_npc_phase_place` (npc_id,
phase, location_id), so a phase may hold several places.

Refuses to run on a database whose `schema_meta.static_version` is older
than v2.34. Idempotent: each statement runs only while still needed. One raw
transaction. Post-checks, before `schema_meta` moves: the new index is there
and unique, the old one is gone, the row count is unchanged.

Run from the project root, both cockpits stopped, once per environment:

    python scripts/migrate_v2_35_schedule_places.py
"""

from __future__ import annotations

import os
import sys
from datetime import UTC, datetime
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "src"
sys.path.insert(0, str(SRC))

_env = os.environ.get("WORLD_ENGINE_ENV")
if not _env and not os.environ.get("WORLD_ENGINE_DATABASE_URL"):
    print(
        "migrate_v2_35_schedule_places.py refuses to run without WORLD_ENGINE_ENV "
        "or WORLD_ENGINE_DATABASE_URL set (fail-closed, TICKET-0049) — got: "
        f"{_env or 'unset'}.",
        file=sys.stderr,
    )
    sys.exit(1)

from sqlalchemy import text  # noqa: E402
from sqlmodel import Session  # noqa: E402

from world_engine import models  # noqa: E402
from world_engine.db import engine  # noqa: E402

_PREVIOUS_VERSION = "v2.34"
_THIS_VERSION = "v2.35"
_OLD_INDEX = "idx_npc_schedule_npc_phase"
_NEW_INDEX = "idx_npc_schedule_npc_phase_place"


def _version_key(version: str) -> tuple[int, int]:
    major, minor = version.lstrip("v").split(".")
    return int(major), int(minor)


def _refuse() -> None:
    with engine.connect() as conn:
        row = conn.execute(text("SELECT static_version FROM schema_meta WHERE id = 1")).first()
    if row is None or _version_key(row[0]) < _version_key(_PREVIOUS_VERSION):
        found = row[0] if row is not None else "no schema_meta row"
        raise SystemExit(
            f"Migration v2.35 refused: the database is at {found!r}; run the migrations "
            f"up to {_PREVIOUS_VERSION} first."
        )


def _indexes() -> dict[str, bool]:
    """Index name -> unique, on `npc_schedule`."""
    with engine.connect() as conn:
        return {row[1]: bool(row[2]) for row in conn.execute(text("PRAGMA index_list(npc_schedule)"))}


def _count() -> int:
    with engine.connect() as conn:
        return conn.execute(text("SELECT COUNT(*) FROM npc_schedule")).scalar_one()


def _apply() -> list[str]:
    held, done = _indexes(), []
    with engine.begin() as conn:
        if _OLD_INDEX in held:
            conn.execute(text(f"DROP INDEX {_OLD_INDEX}"))
            done.append(f"{_OLD_INDEX} dropped")
        if _NEW_INDEX not in held:
            conn.execute(text(f"CREATE UNIQUE INDEX {_NEW_INDEX} ON npc_schedule (npc_id, phase, location_id)"))
            done.append(f"{_NEW_INDEX} created")
    return done


def _post_checks(before: int) -> None:
    held, problems = _indexes(), []
    if held.get(_NEW_INDEX) is not True:
        problems.append(f"{_NEW_INDEX} is missing or not unique")
    if _OLD_INDEX in held:
        problems.append(f"{_OLD_INDEX} is still there")
    if _count() != before:
        problems.append(f"npc_schedule row count {before} -> {_count()}")
    if problems:
        raise SystemExit("Migration v2.35 aborted, post-check failed: " + "; ".join(problems) + ".")
    print(f"Post-check: {_NEW_INDEX} in place; {before} schedule row(s) kept.")


def _converge_schema_meta() -> None:
    with Session(engine) as session:
        row = session.get(models.SchemaMeta, 1)
        if _version_key(row.static_version) < _version_key(_THIS_VERSION):
            previous = row.static_version
            row.static_version = _THIS_VERSION
            row.updated_at = datetime.now(UTC)
            session.add(row)
            print(f"Row: updated schema_meta.id=1: {previous!r} -> {_THIS_VERSION!r}")
        else:
            print(f"Row: schema_meta.id=1 already at {row.static_version!r} — nothing to do")
        session.commit()


def main() -> None:
    print("Migration v2.35 — an NPC may have no fixed place at a moment of the day")
    _refuse()
    before = _count()
    applied = _apply()
    print("Applied: " + ", ".join(applied) + "." if applied else "Nothing to do.")
    _post_checks(before)
    _converge_schema_meta()
    print("\nMigration v2.35 applied.")


if __name__ == "__main__":
    main()

"""Migrate the desk journal from j2 to j3 (TICKET-0137, BRIEF-0137-C).

The journal is one file, `~/.world_engine/sandbox/journal.db`, whichever of
prod or sandbox is named; stop both cockpits first. Adds `chosen` to
`desk_option`; rebuilds `desk_proposal` with the kind `horaire` (SQLite
cannot change a CHECK in place). A copy, `journal.j2.db`, is kept beside it.
One transaction: a failure leaves the file at j2. A second run says so and
does nothing; no journal yet is nothing to do.

Usage
-----
    $env:WORLD_ENGINE_ENV = "sandbox"
    python scripts/migrate_journal_j3.py
"""

from __future__ import annotations

import os
import sqlite3
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "src"
sys.path.insert(0, str(SRC))

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

if os.environ.get("WORLD_ENGINE_ENV") not in ("prod", "sandbox", "test"):
    print("migrate_journal_j3.py : WORLD_ENGINE_ENV doit valoir 'prod', 'sandbox' ou 'test'.")
    sys.exit(1)

from sqlalchemy.dialects import sqlite as _sqlite  # noqa: E402
from sqlalchemy.schema import CreateIndex, CreateTable  # noqa: E402

from world_engine.journal_db import journal_exists, journal_path  # noqa: E402
from world_engine.models.journal import JOURNAL_METADATA  # noqa: E402

FROM, TO = "j2", "j3"


def _ddl(element) -> str:
    return str(element.compile(dialect=_sqlite.dialect()))


def _create(connection: sqlite3.Connection, name: str) -> None:
    table = JOURNAL_METADATA.tables[name]
    connection.execute(_ddl(CreateTable(table)))
    for index in table.indexes:
        connection.execute(_ddl(CreateIndex(index)))


def migrate(path: Path) -> str:
    """The version found: `j2` (migrated now) or `j3` (nothing done)."""
    connection = sqlite3.connect(str(path), timeout=2.0, isolation_level=None)
    try:
        version = connection.execute("SELECT version FROM journal_meta WHERE id = 1").fetchone()[0]
        if version == TO:
            return version
        if version != FROM:
            raise SystemExit(f"Le journal est en version {version} : ce script part de {FROM}.")
        kept = sqlite3.connect(str(path.with_name("journal.j2.db")))
        connection.backup(kept)
        kept.close()

        connection.execute("PRAGMA foreign_keys=OFF")
        connection.execute("BEGIN IMMEDIATE")
        try:
            connection.execute("ALTER TABLE desk_option ADD COLUMN chosen BOOLEAN DEFAULT 0 NOT NULL")
            before = connection.execute("SELECT count(*) FROM desk_proposal").fetchone()[0]
            columns = ", ".join(r[1] for r in connection.execute("PRAGMA table_info(desk_proposal)"))
            connection.execute("DROP INDEX idx_desk_proposal_batch")
            connection.execute("ALTER TABLE desk_proposal RENAME TO desk_proposal_j2")
            _create(connection, "desk_proposal")
            connection.execute(f"INSERT INTO desk_proposal ({columns}) SELECT {columns} FROM desk_proposal_j2")
            after = connection.execute("SELECT count(*) FROM desk_proposal").fetchone()[0]
            if after != before:
                raise RuntimeError(f"desk_proposal : {before} ligne(s) avant, {after} après")
            connection.execute("DROP TABLE desk_proposal_j2")
            broken = connection.execute("PRAGMA foreign_key_check").fetchall()
            if broken:
                raise RuntimeError(f"clés étrangères rompues : {broken}")
            connection.execute("UPDATE journal_meta SET version = ? WHERE id = 1", (TO,))
            connection.execute("COMMIT")
        except BaseException:
            connection.execute("ROLLBACK")
            raise
        return version
    finally:
        connection.close()


def main() -> None:
    if not journal_exists():
        print("Pas encore de journal : rien à migrer.")
        return
    found = migrate(journal_path())
    if found == TO:
        print("Le journal est déjà en version j3 : rien à faire.")
    else:
        print("Journal migré de j2 à j3. L'ancien est gardé dans journal.j2.db.")


if __name__ == "__main__":
    main()

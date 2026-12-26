"""What « Mettre à jour le monde » reads and keeps: a world's rows from either file, their digest, the digest prod had when both sides were last equal, and the copy of prod taken before each update (TICKET-0135; INV-76).

The tables of a world are the ones `delete_world_cascade` names, so a table
its check (`world_cascade.py`) makes it name is carried too. The agents'
staging tables are not: they are never read back. `user` rows are global;
only those a world's drafts point at are read.

`world_sync.json`, beside the sandbox's database, holds one digest per
world. It is written when both sides are equal: after « Recopier » and after
an update. A prod world whose digest is neither that one nor the sandbox's
was changed in prod meanwhile. Browsing choices of the cockpit (the active
world, the active character) are left out of the digest.

Reads go through plain `sqlite3` connections: the values travel as stored.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Optional

from sqlalchemy.engine import make_url

from . import db as _dbmod
from .writes.worlds import _DIRECT_WORLD_SCOPED_DELETES, _REFUSING_TABLES, _SUBQUERY_SCOPED_DELETES

BASELINE_FILENAME = "world_sync.json"
BACKUP_FOLDER = "avant-mise-a-jour"
BACKUPS_KEPT = 5
_NOT_COMPARED = ("is_active", "active_pc_id", "updated_at")  # of the `world` row


@dataclass(frozen=True)
class TableRows:
    table: str
    columns: tuple[str, ...]
    rows: list[tuple]


def _where(table: str) -> str:
    """The clause naming a world's rows of `table`; one `?`, the world id."""
    if table == "world":
        return "id = ?"
    if table == "user":
        return "id IN (SELECT user_id FROM pc_draft WHERE world_id = ?)"
    for child, column, parent in _SUBQUERY_SCOPED_DELETES:
        if child == table:
            return f'"{column}" IN (SELECT id FROM "{parent}" WHERE world_id = ?)'
    return "world_id = ?"


def world_tables() -> tuple[str, ...]:
    """Every table an update carries, `world` first."""
    return ("world", *_DIRECT_WORLD_SCOPED_DELETES, *(child for child, _c, _p in _SUBQUERY_SCOPED_DELETES))


def read_rows(connection: sqlite3.Connection, table: str, world_id: str) -> TableRows:
    columns = tuple(sorted(row[1] for row in connection.execute(f'PRAGMA table_info("{table}")')))
    if not columns:
        raise sqlite3.OperationalError(f"no such table: {table}")
    named = ", ".join(f'"{c}"' for c in columns)
    rows = connection.execute(f'SELECT {named} FROM "{table}" WHERE {_where(table)} ORDER BY id', (world_id,)).fetchall()
    return TableRows(table, columns, [tuple(row) for row in rows])


def read_world(connection: sqlite3.Connection, world_id: str) -> list[TableRows]:
    return [read_rows(connection, table, world_id) for table in world_tables()]


def digest(world: list[TableRows]) -> str:
    """One hash of every row, whatever the order the columns were made in."""
    total = hashlib.sha256()
    for part in world:
        kept = [i for i, c in enumerate(part.columns) if part.table != "world" or c not in _NOT_COMPARED]
        total.update(repr((part.table, [part.columns[i] for i in kept])).encode())
        for row in part.rows:
            total.update(repr([row[i] for i in kept]).encode())
    return total.hexdigest()


def refusing_labels(connection: sqlite3.Connection, world_id: str) -> list[str]:
    """The runtime types and own prompts of a world: it cannot be replaced
    while it holds one, as it cannot be deleted (TICKET-0096)."""
    return [row[0] for table, label, _children, _message in _REFUSING_TABLES for row in connection.execute(
        f'SELECT "{label}" FROM "{table}" WHERE world_id = ? ORDER BY 1', (world_id,))]


def open_days(connection: sqlite3.Connection, world_id: str) -> list[tuple]:
    """`(day number, character, status)` of the world's days neither
    published nor abandoned."""
    return connection.execute(
        "SELECT b.day_number, e.name, p.status FROM pass_play p JOIN batch b ON b.id = p.batch_id "
        "JOIN session s ON s.id = b.session_id LEFT JOIN entity e ON e.id = p.character_id "
        "WHERE s.world_id = ? AND p.published_at IS NULL AND p.status != 'abandoned' "
        "ORDER BY p.submitted_at, p.id", (world_id,)).fetchall()


def schema_version(connection: sqlite3.Connection) -> Optional[str]:
    row = connection.execute("SELECT static_version FROM schema_meta").fetchone()
    return row[0] if row else None


# --- the digest both sides last had -------------------------------------------

def baseline_path() -> Path:
    return _dbmod._SANDBOX_DB_PATH.parent / BASELINE_FILENAME


def baselines() -> dict[str, str]:
    """World id -> digest; empty when there is no file or it is unreadable
    (every world then reads as never compared: the creator is asked)."""
    try:
        kept = json.loads(baseline_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return kept if isinstance(kept, dict) else {}


def _write_baselines(kept: dict[str, str]) -> None:
    path = baseline_path()
    partial = path.with_suffix(".tmp")
    partial.write_text(json.dumps(kept, indent=1, sort_keys=True), encoding="utf-8")
    os.replace(partial, path)


def remember(world_id: str, value: str) -> None:
    _write_baselines({**baselines(), world_id: value})


def _digests(path: Path) -> dict[str, tuple[str, str]]:
    """World id -> (name, digest), of a whole file."""
    with closing(sqlite3.connect(str(path))) as connection:
        worlds = connection.execute("SELECT id, name FROM world ORDER BY name").fetchall()
        return {world_id: (name, digest(read_world(connection, world_id))) for world_id, name in worlds}


def remember_copy() -> None:
    """After « Recopier »: every world is equal on both sides."""
    _write_baselines({world_id: value for world_id, (_n, value) in _digests(_dbmod._SANDBOX_DB_PATH).items()})


def ahead_in_sandbox() -> list[str]:
    """The names of the sandbox's worlds that hold something prod was never
    given: « Recopier » would erase it."""
    path = _dbmod._SANDBOX_DB_PATH
    if not path.is_file() or path.stat().st_size == 0:
        return []
    kept = baselines()
    return [name for world_id, (name, value) in _digests(path).items() if kept.get(world_id) != value]


# --- the copy taken before ------------------------------------------------------

def backup_dir() -> Path:
    return Path(make_url(_dbmod.DATABASE_URL).database).parent / "backups" / BACKUP_FOLDER


def backups() -> list[Path]:
    """The copies taken before an update, the newest first."""
    return sorted(backup_dir().glob("prod.*.db"), reverse=True)


def take_backup() -> Path:
    """Copy the whole live database, then keep the last `BACKUPS_KEPT`. In a
    folder of its own: `scripts/backup.py` prunes the one above."""
    folder = backup_dir()
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"prod.{datetime.now(UTC).strftime('%Y%m%dT%H%M%S%f')}.db"
    partial = path.with_suffix(".tmp")
    partial.unlink(missing_ok=True)
    with closing(sqlite3.connect(make_url(_dbmod.DATABASE_URL).database)) as source, \
            closing(sqlite3.connect(str(partial))) as target:
        source.backup(target)
    os.replace(partial, path)
    for old in backups()[BACKUPS_KEPT:]:
        old.unlink(missing_ok=True)
    return path

"""A copy of the sandbox's whole database before each stage of a day, and the way back to it (TICKET-0134, H1; INV-75).

One file per day and stage, `snapshots/<batch>.<stage>.<UTC time>.db`,
beside the sandbox's database: `plan` before the day is planned, `resolve`
before it is resolved. A new one replaces the old one of its stage, so a
« Relancer » starts from what the creator fixed meanwhile; the time in the
name says which corrections it already holds. Taking one drops the files of
the days that are over.

Copies go through SQLite's online backup API in both directions: the live
file is never renamed over (`sandbox.py` says why). Never touches the desk
journal, a file of its own (INV-73). A day module: it receives its day.
"""

from __future__ import annotations

import os
import sqlite3
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Optional

from sqlalchemy.engine import make_url

from . import db as _dbmod
from .sandbox import require_sandbox

STAGES: tuple[str, ...] = ("plan", "resolve")
RESTORE_TIMEOUT_SECONDS = 10.0
_TIME_FORMAT = "%Y%m%dT%H%M%S%f"
_BUSY = (5, 6)  # SQLITE_BUSY, SQLITE_LOCKED


class RestoreFailed(RuntimeError):
    """The database stayed busy; nothing was restored."""


@dataclass(frozen=True)
class Snapshot:
    batch_id: str
    stage: str
    taken_at: datetime  # naive UTC, as the journal's times read back
    path: Path


def _live_path() -> Path:
    return Path(make_url(_dbmod.DATABASE_URL).database)


def snapshot_dir() -> Path:
    return _live_path().parent / "snapshots"


def _all() -> list[Snapshot]:
    found = []
    for path in snapshot_dir().glob("*.db"):
        parts = path.name.split(".")
        if len(parts) != 4 or parts[1] not in STAGES:
            continue
        try:
            taken_at = datetime.strptime(parts[2], _TIME_FORMAT)
        except ValueError:
            continue
        found.append(Snapshot(parts[0], parts[1], taken_at, path))
    return sorted(found, key=lambda s: s.taken_at)


def latest(batch_id: str, stage: str) -> Optional[Snapshot]:
    """The day's snapshot of that stage, or None."""
    return next((s for s in reversed(_all()) if (s.batch_id, s.stage) == (batch_id, stage)), None)


def _copy(source_path: Path, target_path: Path, *, timeout: Optional[float] = None) -> None:
    """`Connection.backup` retries a busy target forever: past `timeout`
    seconds the progress callback raises, and the copy is rolled back."""
    deadline = None if timeout is None else time.monotonic() + timeout

    def give_up(status: int, _remaining: int, _total: int) -> None:
        if deadline is not None and status in _BUSY and time.monotonic() > deadline:
            raise RestoreFailed("La base est restée occupée : rien n'a été restauré. Réessaie.")

    source = sqlite3.connect(str(source_path))
    target = sqlite3.connect(str(target_path), timeout=1.0)
    try:
        source.backup(target, progress=give_up)
    finally:
        source.close()
        target.close()


def take(batch_id: str, stage: str) -> Snapshot:
    """Copy the live database for the day's stage, then drop its older copy
    of that stage and every file of a day that is over."""
    require_sandbox()
    if stage not in STAGES:
        raise ValueError(f"day_snapshot: unknown stage {stage!r}")
    snapshot_dir().mkdir(parents=True, exist_ok=True)
    now = datetime.now(UTC).replace(tzinfo=None)
    path = snapshot_dir() / f"{batch_id}.{stage}.{now.strftime(_TIME_FORMAT)}.db"
    partial = path.with_suffix(".tmp")
    partial.unlink(missing_ok=True)
    _copy(_live_path(), partial)
    os.replace(partial, path)
    made = Snapshot(batch_id, stage, now, path)
    open_days = {row[0] for row in _rows(
        path, "SELECT batch_id FROM pass_play WHERE published_at IS NULL AND status != 'abandoned'")}
    for old in _all():
        if old.path != path and (old.batch_id not in open_days or (old.batch_id, old.stage) == (batch_id, stage)):
            old.path.unlink(missing_ok=True)
    return made


def _rows(path: Path, statement: str, *values: str) -> list[tuple]:
    connection = sqlite3.connect(str(path))
    try:
        return connection.execute(statement, values).fetchall()
    finally:
        connection.close()


def other_days_moved(snapshot: Snapshot) -> bool:
    """Another day was declared, computed, published or abandoned since."""
    statement = "SELECT id, status, published_at FROM pass_play WHERE batch_id != ? ORDER BY id"
    return _rows(snapshot.path, statement, snapshot.batch_id) != _rows(_live_path(), statement, snapshot.batch_id)


def schema_moved(snapshot: Snapshot) -> bool:
    statement = "SELECT static_version FROM schema_meta ORDER BY 1"
    return _rows(snapshot.path, statement) != _rows(_live_path(), statement)


def restore(snapshot: Snapshot) -> None:
    """Put the live database back as it was. The caller holds the day
    worker still and has closed its own session."""
    require_sandbox()
    _copy(snapshot.path, _live_path(), timeout=RESTORE_TIMEOUT_SECONDS)


def drop_all() -> int:
    """Forget every snapshot (« Recopier depuis la prod »); how many."""
    require_sandbox()
    found = _all()
    for snapshot in found:
        snapshot.path.unlink(missing_ok=True)
    return len(found)

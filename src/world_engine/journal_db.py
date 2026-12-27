"""The desk journal's engine: one SQLite file beside the sandbox, opened by the sandbox and by prod, never the world's database (TICKET-0133, J1, R2).

`~/.world_engine/sandbox/journal.db` for both environments: the sandbox
creates and fills it, prod reads its « Suivi » cards and answers them. Any
other database (the test file, an explicit URL) has its journal beside it,
so a check never reaches Nia's. `sandbox.copy_prod_into_sandbox` writes
another file: the journal survives « Recopier ».

The `connect` listener of `db.py` is attached to every engine (foreign
keys, WAL, busy timeout); its `begin` listener is not, so this engine
attaches its own: without it each statement would commit alone.
"""

from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from sqlalchemy import event, inspect
from sqlalchemy.engine import Engine, make_url
from sqlmodel import Session, create_engine

from . import db as _dbmod
from .models.journal import JOURNAL_METADATA, JOURNAL_SCHEMA_VERSION, JournalMeta

JOURNAL_FILENAME = "journal.db"

_ENGINES: dict[Path, Engine] = {}


class JournalVersionError(RuntimeError):
    """The journal on disk is not at `JOURNAL_SCHEMA_VERSION`."""


# What brings a journal of each older version to the current one, in order.
MIGRATIONS: dict[str, tuple[str, ...]] = {
    "j1": ("migrate_journal_j2.py", "migrate_journal_j3.py"),
    "j2": ("migrate_journal_j3.py",),
}


def journal_path() -> Path:
    """The journal of the current database (see the module docstring)."""
    database = make_url(_dbmod.DATABASE_URL).database
    if not database or database == ":memory:":
        raise RuntimeError("the desk journal needs a file database")
    here = Path(database)
    parent = _dbmod._SANDBOX_DB_PATH.parent if here == _dbmod._PROD_DB_PATH else here.parent
    return parent / JOURNAL_FILENAME


def journal_exists() -> bool:
    path = journal_path()
    return path.is_file() and path.stat().st_size > 0


def _begin(conn) -> None:
    conn.exec_driver_sql("BEGIN")


def _engine() -> Engine:
    path = journal_path()
    if path not in _ENGINES:
        engine = create_engine(f"sqlite:///{path}", connect_args={"check_same_thread": False})
        event.listen(engine, "begin", _begin)
        _ENGINES[path] = engine
    return _ENGINES[path]


def _check_version(meta: JournalMeta | None) -> None:
    if meta is not None and meta.version != JOURNAL_SCHEMA_VERSION:
        steps = " puis ".join(f"python scripts/{name}" for name in MIGRATIONS.get(meta.version, ()))
        raise JournalVersionError(
            f"Le journal du guichet est en version {meta.version}, le code attend {JOURNAL_SCHEMA_VERSION}."
            + (f" Arrête les deux cockpits, puis lance : {steps}" if steps else ""))


def ensure_journal() -> None:
    """Create the file and its tables if absent, then check its version. A
    file at another version is refused before any table is made in it."""
    journal_path().parent.mkdir(parents=True, exist_ok=True)
    if inspect(_engine()).has_table(JournalMeta.__tablename__):
        with Session(_engine()) as jdb:
            _check_version(jdb.get(JournalMeta, 1))
    JOURNAL_METADATA.create_all(_engine())
    with Session(_engine()) as jdb:
        meta = jdb.get(JournalMeta, 1)
        if meta is None:
            meta = JournalMeta(id=1, version=JOURNAL_SCHEMA_VERSION)
            jdb.add(meta)
            jdb.commit()
        _check_version(meta)


@contextmanager
def open_journal() -> Iterator[Session]:
    """A session on the journal; the caller commits."""
    with Session(_engine()) as jdb:
        yield jdb


def get_journal() -> Iterator[Session]:
    """FastAPI dependency: the journal, created on first use."""
    ensure_journal()
    with open_journal() as jdb:
        yield jdb

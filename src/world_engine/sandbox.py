"""The sandbox environment: its ports, its marker, its refusal, and the copy of prod into it (TICKET-0132, E1, K1).

`WORLD_ENGINE_ENV=sandbox` binds the engine to its own SQLite file (`db.py`,
`_SANDBOX_DB_PATH`); its cockpit listens on `SANDBOX_PORT`, beside prod on
`PROD_PORT`. `db.IS_SANDBOX` is read at call time through the module, never
imported by name, so a check can swap it.

The copy writes through SQLite's online backup API into a connection opened
on the sandbox file itself and never renames a file over it: a renamed main
file beside a stale `-wal` of the old one would have that WAL replayed onto
the new copy. Prod is only read by `Connection.backup`.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Optional

from . import db as _dbmod

PROD_PORT = 8000
SANDBOX_PORT = 8002

SANDBOX_MARKER = "sandbox-auto"

SANDBOX_ONLY_MESSAGE = (
    "Réservé au bac à sable : lance le cockpit avec WORLD_ENGINE_ENV=sandbox."
)

_MISSING_COPY_MESSAGE = (
    "Le bac à sable n'existe pas encore : lance d'abord python scripts/sandbox_copy.py."
)


def cockpit_port(is_sandbox: bool) -> int:
    """The cockpit's port: the sandbox's beside prod's, never the same."""
    return SANDBOX_PORT if is_sandbox else PROD_PORT


class SandboxOnly(RuntimeError):
    """A sandbox-only action was asked outside the sandbox."""


def require_sandbox() -> None:
    """Raise `SandboxOnly` unless the engine runs in the sandbox (read now)."""
    if not _dbmod.IS_SANDBOX:
        raise SandboxOnly(SANDBOX_ONLY_MESSAGE)


class SandboxCopyRefused(ValueError):
    """The copy was refused; its message is shown as is."""


def copy_prod_into_sandbox(prod_path: Path, sandbox_path: Path) -> dict:
    """Replace the sandbox file's content with a copy of prod.

    Refuses a missing or empty prod and a sandbox that is prod itself.
    Writes through `Connection.backup` into the sandbox file; never renames
    or deletes a file. Returns `{"worlds": <count of world rows copied>}`.
    """
    prod_path = Path(prod_path)
    sandbox_path = Path(sandbox_path)
    if not prod_path.is_file() or prod_path.stat().st_size == 0:
        raise SandboxCopyRefused(f"La base prod est introuvable ou vide : {prod_path}")
    if prod_path.resolve() == sandbox_path.resolve():
        raise SandboxCopyRefused("La copie et la prod seraient le même fichier.")

    sandbox_path.parent.mkdir(parents=True, exist_ok=True)
    source = sqlite3.connect(str(prod_path))
    target = sqlite3.connect(str(sandbox_path))
    try:
        source.backup(target)
        worlds = target.execute("SELECT COUNT(*) FROM world").fetchone()[0]
    finally:
        source.close()
        target.close()
    return {"worlds": int(worlds)}


def missing_copy_message(sandbox_path: Path) -> Optional[str]:
    """None when the sandbox copy exists and is non-empty, else the message."""
    path = Path(sandbox_path)
    if path.is_file() and path.stat().st_size > 0:
        return None
    return _MISSING_COPY_MESSAGE

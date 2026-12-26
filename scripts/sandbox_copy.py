"""Replace the sandbox database with a fresh copy of prod (« Recopier depuis la prod »).

Copies `~/.world_engine/world_engine.db` into
`~/.world_engine/sandbox/world_engine_sandbox.db` through SQLite's online
backup API (TICKET-0132). Refuses while a cockpit answers on the sandbox
port, and asks for « OUI » before replacing anything. Prod is only read. The days'
snapshots (TICKET-0134) go with the days they belong to. Names first the
worlds that hold something « Mettre à jour le monde » has not given to prod:
the copy erases it (TICKET-0135).

Usage
-----
    python scripts/sandbox_copy.py
    python scripts/sandbox_copy.py --oui   # no confirmation prompt
"""

from __future__ import annotations

import argparse
import os
import sqlite3
import sys
import urllib.error
import urllib.request
from pathlib import Path

# Make the src layout importable without an editable install.
SRC = Path(__file__).resolve().parent.parent / "src"
sys.path.insert(0, str(SRC))

# The sandbox environment, before any world_engine import (env_guard).
os.environ["WORLD_ENGINE_ENV"] = "sandbox"

# UTF-8 console on Windows.
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from world_engine.db import _PROD_DB_PATH, _SANDBOX_DB_PATH  # noqa: E402
from world_engine.day_snapshot import drop_all  # noqa: E402
from world_engine.sandbox import (  # noqa: E402
    SANDBOX_PORT,
    SandboxCopyRefused,
    copy_prod_into_sandbox,
)
from world_engine.world_sync import ahead_in_sandbox, remember_copy  # noqa: E402


def _warn_ahead() -> None:
    try:
        names = ahead_in_sandbox()
    except sqlite3.Error as exc:  # an older or damaged sandbox: say so, never block the copy
        print(f"  Attention   : je n'ai pas pu lire le bac à sable actuel ({exc}).")
        return
    if names:
        print(f"  Attention   : pas encore repris en prod : {', '.join(names)}.")
        print("                Recopier l'efface. Pour le garder : « Mettre à jour le monde » dans la prod d'abord.")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Replace the sandbox database with a copy of prod."
    )
    parser.add_argument(
        "--oui",
        action="store_true",
        help="recopie sans demander de confirmation",
    )
    args = parser.parse_args()

    # Any answer on the sandbox port -- a 404 included -- means a sandbox
    # cockpit holds the file: refuse. No answer at all means none runs.
    try:
        with urllib.request.urlopen(
            f"http://127.0.0.1:{SANDBOX_PORT}/api/environment", timeout=1
        ):
            answered = True
    except urllib.error.HTTPError:
        answered = True
    except (urllib.error.URLError, OSError):
        answered = False
    if answered:
        print(
            "Le cockpit du bac à sable tourne encore sur le port 8002 : "
            "arrête-le avant de recopier."
        )
        sys.exit(1)

    print(f"  Prod        : {_PROD_DB_PATH}")
    print(f"  Bac à sable : {_SANDBOX_DB_PATH}")
    _warn_ahead()

    if not args.oui:
        answer = input("Tape OUI pour remplacer le bac à sable par une copie de la prod : ")
        if answer != "OUI":
            print("Rien n'a été copié.")
            sys.exit(0)

    try:
        result = copy_prod_into_sandbox(_PROD_DB_PATH, _SANDBOX_DB_PATH)
    except SandboxCopyRefused as exc:
        print(str(exc))
        sys.exit(1)
    drop_all()  # the days they belong to are gone
    remember_copy()
    print(f"Bac à sable recopié : {result['worlds']} monde(s).")


if __name__ == "__main__":
    main()

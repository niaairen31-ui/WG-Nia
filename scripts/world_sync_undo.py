"""Put prod back as it was before the last « Mettre à jour le monde » (TICKET-0135).

Copies the newest file of `~/.world_engine/backups/avant-mise-a-jour/` into
the prod database through SQLite's online backup API, never by renaming a
file over it (`sandbox.py` says why). The whole database goes back, every
world included: what was done in prod since that update is lost. Refuses
while the prod cockpit answers, and asks for « OUI ». The sandbox is not
touched; the next update will ask once before replacing the world again.

Usage
-----
    $env:WORLD_ENGINE_ENV = "prod"
    python scripts/world_sync_undo.py
"""

from __future__ import annotations

import os
import sqlite3
import sys
import urllib.error
import urllib.request
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "src"
sys.path.insert(0, str(SRC))

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

if os.environ.get("WORLD_ENGINE_ENV") != "prod" or os.environ.get("WORLD_ENGINE_DATABASE_URL"):
    print('world_sync_undo.py : lance-le avec WORLD_ENGINE_ENV = "prod", sans WORLD_ENGINE_DATABASE_URL.')
    sys.exit(1)

from world_engine.db import _PROD_DB_PATH  # noqa: E402
from world_engine.sandbox import PROD_PORT  # noqa: E402
from world_engine.world_sync import backups  # noqa: E402


def _cockpit_answers() -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{PROD_PORT}/api/environment", timeout=1):
            return True
    except urllib.error.HTTPError:
        return True
    except (urllib.error.URLError, OSError):
        return False


def main() -> None:
    found = backups()
    if not found:
        print("Aucune sauvegarde d'avant une mise à jour : rien à remettre.")
        return
    if _cockpit_answers():
        print(f"Le cockpit de la prod tourne encore sur le port {PROD_PORT} : arrête-le d'abord.")
        sys.exit(1)
    taken = datetime.strptime(found[0].name.split(".")[1], "%Y%m%dT%H%M%S%f").replace(tzinfo=UTC).astimezone()
    print(f"  Prod       : {_PROD_DB_PATH}")
    print(f"  Sauvegarde : {found[0].name}, prise le {taken:%Y-%m-%d à %H:%M}")
    print("  Tout ce qui a été fait en prod depuis, dans tous les mondes, sera perdu.")
    if input("Tape OUI pour remettre la prod comme avant : ") != "OUI":
        print("Rien n'a été changé.")
        return
    with closing(sqlite3.connect(str(found[0]))) as source, closing(sqlite3.connect(str(_PROD_DB_PATH))) as target:
        source.backup(target)
    print("La prod est comme avant la mise à jour.")


if __name__ == "__main__":
    main()

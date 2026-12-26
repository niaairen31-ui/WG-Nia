"""« Mettre à jour le monde »: in one click, prod takes a world as the sandbox holds it -- its people, its places, its facts, the character she played and his days (TICKET-0135; INV-76).

Prod pulls; the sandbox never writes prod, and its file is only read. The
whole world is replaced or nothing is: prod is copied first, then the rows
are deleted and written in one transaction. Other worlds, the prompts and
the desk's journal are not touched. Nothing is listed for review: she read
the days, and corrected them, in the sandbox.

It stops on a day not yet « Satisfaite », and asks once when the world was
changed in prod since both sides were equal.
"""

from __future__ import annotations

import logging
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlmodel import Session

from .. import db as _dbmod
from .. import world_sync as _sync
from ..link_author import purge_world_link_batches
from ..models import World
from ..npc_group_author import purge_world_npc_batches
from ..writes import replace_world
from .day_runner import DayRunning, no_day_running

_log = logging.getLogger(__name__)

PROD_ONLY = "« Mettre à jour le monde » se lance depuis la prod."
NO_SANDBOX = "Le bac à sable n'existe pas encore : il n'y a rien à reprendre."
NOT_IN_SANDBOX = "« {name} » n'est pas dans le bac à sable : il a été créé en prod après la dernière copie."
SCHEMA_DIFFERS = "Le bac à sable est en version {sandbox} et la prod en version {prod} : lance la même migration des deux côtés."
HAS_OWN_TYPES = ("« {name} » a des types d'entité ou des prompts à lui ({labels}) : il ne peut pas encore être "
                 "mis à jour d'un clic.")
DAY_COMPUTING = "Dans le bac à sable, le jour {day} de {who} est en calcul : attends qu'il finisse."
DAY_TO_READ = "Dans le bac à sable, le jour {day} de {who} n'est pas encore « Satisfaite » : termine-le d'abord."
DAY_FAILED = "Dans le bac à sable, le jour {day} de {who} a échoué : relance-le ou abandonne-le d'abord."
PROD_MOVED = "« {name} » a été modifié en prod depuis la dernière copie. La mise à jour effacerait ces changements."
NEVER_COMPARED = ("Je ne sais pas si « {name} » a été modifié en prod depuis la dernière copie. "
                  "La mise à jour effacerait ces changements.")
NO_BACKUP = "La sauvegarde de la prod a échoué : rien n'a été changé. ({reason})"
BUSY = "La base est occupée : rien n'a été changé. Réessaie dans un instant."
BROKEN = "Le monde du bac à sable ne peut pas être repris tel quel : rien n'a été changé. ({reason})"
UPDATED = "« {name} » est à jour."
ALREADY = "« {name} » était déjà à jour."


class SyncRefused(ValueError):
    """Nothing was changed; the message is shown."""


class SyncAsks(Exception):
    """Nothing was changed; the creator must say yes first."""


@dataclass(frozen=True)
class Synced:
    changed: bool
    message: str


def _require_prod() -> None:
    if _dbmod.IS_SANDBOX or Path(make_url(_dbmod.DATABASE_URL).database or "") != _dbmod._PROD_DB_PATH:
        raise SyncRefused(PROD_ONLY)


def _no_open_day(sandbox: sqlite3.Connection, world_id: str) -> None:
    for day, who, status in _sync.open_days(sandbox, world_id):
        message = {"resolved": DAY_TO_READ, "flagged": DAY_FAILED}.get(status, DAY_COMPUTING)
        raise SyncRefused(message.format(day=day, who=who))


def _sandbox_world(prod: sqlite3.Connection, world_id: str, name: str) -> tuple[list, _sync.TableRows]:
    """The world's rows and its drafts' users, read at one instant."""
    path = _dbmod._SANDBOX_DB_PATH
    if not path.is_file() or path.stat().st_size == 0:
        raise SyncRefused(NO_SANDBOX)
    with closing(sqlite3.connect(str(path), isolation_level=None)) as sandbox:
        sandbox.execute("PRAGMA query_only = ON")
        sandbox.execute("BEGIN")
        versions = _sync.schema_version(sandbox), _sync.schema_version(prod)
        if versions[0] != versions[1]:
            raise SyncRefused(SCHEMA_DIFFERS.format(sandbox=versions[0], prod=versions[1]))
        labels = {*_sync.refusing_labels(sandbox, world_id), *_sync.refusing_labels(prod, world_id)}
        if labels:
            raise SyncRefused(HAS_OWN_TYPES.format(name=name, labels=", ".join(sorted(labels))))
        rows = _sync.read_world(sandbox, world_id)
        if not rows[0].rows:
            raise SyncRefused(NOT_IN_SANDBOX.format(name=name))
        _no_open_day(sandbox, world_id)
        return rows, _sync.read_rows(sandbox, "user", world_id)


def _as_active_as(world_row: _sync.TableRows, is_active: bool) -> _sync.TableRows:
    """The sandbox's `world` row, active in prod only if it was."""
    at = world_row.columns.index("is_active")
    return _sync.TableRows("world", world_row.columns, [
        (*row[:at], int(is_active), *row[at + 1:]) for row in world_row.rows])


def _unknown_users(prod: sqlite3.Connection, users: _sync.TableRows) -> _sync.TableRows:
    known = {row[0] for row in prod.execute('SELECT id FROM "user"')}
    at = users.columns.index("id")
    return _sync.TableRows("user", users.columns, [row for row in users.rows if row[at] not in known])


def _remember(world_id: str, value: str) -> None:
    """The update stands without it: the next one would only ask."""
    try:
        _sync.remember(world_id, value)
    except OSError:
        _log.exception("world_sync: the digest of %s was not kept", world_id)


def _replace(db: Session, world: World, *, even_if_moved: bool) -> Synced:
    world_id, name, active = world.id, world.name, world.is_active
    prod: sqlite3.Connection = db.connection().connection.driver_connection
    rows, users = _sandbox_world(prod, world_id, name)
    wanted, held = _sync.digest(rows), _sync.digest(_sync.read_world(prod, world_id))
    if held == wanted:
        _remember(world_id, wanted)
        return Synced(False, ALREADY.format(name=name))
    known = _sync.baselines().get(world_id)
    if held != known and not even_if_moved:
        raise SyncAsks((PROD_MOVED if known else NEVER_COMPARED).format(name=name))
    try:
        _sync.take_backup()
    except (OSError, sqlite3.Error) as exc:
        raise SyncRefused(NO_BACKUP.format(reason=exc)) from exc
    parts = [_unknown_users(prod, users), _as_active_as(rows[0], active), *rows[1:]]
    replace_world(world_id, [(part.table, part.columns, part.rows) for part in parts], db)
    purge_world_link_batches(world_id, db)
    purge_world_npc_batches(world_id, db)
    db.commit()
    _remember(world_id, wanted)
    return Synced(True, UPDATED.format(name=name))


def update_world(db: Session, world: World, *, even_if_moved: bool = False) -> Synced:
    """Replace `world` in prod by the sandbox's. `SyncRefused` and `SyncAsks`
    leave prod as it was."""
    _require_prod()
    try:
        with no_day_running():
            return _replace(db, world, even_if_moved=even_if_moved)
    except DayRunning as exc:
        raise SyncRefused(str(exc)) from exc
    except OperationalError as exc:
        _log.warning("world_sync: %s", exc)
        raise SyncRefused(BUSY) from exc
    except IntegrityError as exc:
        _log.exception("world_sync: the sandbox's rows do not stand in prod")
        raise SyncRefused(BROKEN.format(reason=exc.orig)) from exc
    finally:
        db.rollback()

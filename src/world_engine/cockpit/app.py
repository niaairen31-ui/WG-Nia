"""Cockpit — local review web UI for World Engine.

App factory, static/vendor serving (including the built-frontend static
mount and the enumerated shell route table, TICKET-0056), router mounting,
and the NPC link and NPC group agents' startup retention purges
(`purge_closed_link_batches`, TICKET-0036; `purge_closed_npc_batches`,
TICKET-0037), both thin wrappers
over the shared `_purge_closed_batches` helper. Every route
handler lives in a domain module, split out of this file at TICKET-0027,
BRIEF-0027-d (R5):
- `cockpit/crud/` — author CRUD (entities, relations, knowledge, goals,
  agendas, events, factions, skills, locations, ledger, prompts read path).
- `cockpit/routes/creator.py` — creator-mode generation + composite routes
  (entities, worlds, characters, skill-definitions, agendas, events,
  bootstrap, npcs, creations).
- `cockpit/routes/regions.py` — region generation + commit (split out of
  creator.py to fit the module-budget cap).
- `cockpit/routes/prompts.py` — prompt dry-run preview routes.
- `cockpit/routes/mutations.py` — the mutation review queue.
- `cockpit/routes/play.py` — conversations, travel, world-tick; the private
  helpers those routes call live in `cockpit/play.py`, `cockpit/play_physical.py`
  and `cockpit/play_stream.py`.
- `cockpit/routes/scene.py` — scene lifecycle (view/enter/join/leave),
  extracted from `routes/play.py` at TICKET-0032 (C2, module-budget cap).
- the day worker's start (`day_runner`, TICKET-0128).

Every route keeps its original path, method, and body verbatim (pure move,
no logic change) — see BRIEF-0027-d for the full census.

Security
--------
- uvicorn is bound to 127.0.0.1 only (enforced in scripts/cockpit.py).
- No authentication needed for this solo local tool; every write method
  passes `origin_guard` first (TICKET-0098, BRIEF-0098-A, I1): a non-local
  Host or Origin is refused with a 403 before any route runs.
- No CORS opened to any origin.
- No external calls except the local Ollama endpoint via the existing client.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Type

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import delete, inspect
from sqlmodel import Session, SQLModel, select

from .. import db as _dbmod
from .. import schema_reconcile
from ..db import engine
from ..journal_db import ensure_journal, open_journal
from ..models import LinkBatch, LinkBatchRow, NpcBatch, NpcBatchRow, SchemaMeta
from ..schema_version import EXPECTED_STATIC_SCHEMA_VERSION
from ..writes.journal import sweep_interrupted
from . import crud as _crud
from .day_runner import interrupt_stale_days, start_day_runner
from .origin_guard import origin_guard
from .routes import active_pc as _routes_active_pc
from .routes import atelier as _routes_atelier
from .routes import attributes as _routes_attributes
from .routes import conditions as _routes_conditions
from .routes import creator as _routes_creator
from .routes import day as _routes_day
from .routes import day_runs as _routes_day_runs
from .routes import debts as _routes_debts
from .routes import desk as _routes_desk
from .routes import desk_cards as _routes_desk_cards
from .routes import desk_replay as _routes_desk_replay
from .routes import event_types as _routes_event_types
from .routes import dashboard as _routes_dashboard
from .routes import link_agent as _routes_link_agent
from .routes import lore as _routes_lore
from .routes import lore_mentions as _routes_lore_mentions
from .routes import lore_write as _routes_lore_write
from .routes import lore_choices as _routes_lore_choices
from .routes import lore_perspective as _routes_lore_perspective
from .routes import mutations as _routes_mutations
from .routes import npc_agent as _routes_npc_agent
from .routes import observation as _routes_observation
from .routes import play as _routes_play
from .routes import player as _routes_player
from .routes import player_day as _routes_player_day
from .routes import player_creation as _routes_player_creation
from .routes import pc_drafts as _routes_pc_drafts
from .routes import pc_review as _routes_pc_review
from .routes import prompts as _routes_prompts
from .routes import quest_requests as _routes_quest_requests
from .routes import quests as _routes_quests
from .routes import regions as _routes_regions
from .routes import room_batch as _routes_room_batch
from .routes import scene as _routes_scene
from .routes import spatial as _routes_spatial
from .routes import world_sync as _routes_world_sync

_INDEX_HTML = Path(__file__).parent / "legacy.html"
_log = logging.getLogger(__name__)

# Built frontend assets (TICKET-0055, C1). The deferral recorded above --
# "no StaticFiles mount until a second vendored asset" -- is resolved here
# on different grounds: a build output is a whole asset FAMILY with
# content-hashed names, which a per-file whitelist cannot express without
# ceasing to be a whitelist. The vendor whitelist below is unchanged and
# keeps its own single entry.
_STATIC_DIR = Path(__file__).parent / "static"

# TICKET-0066 (BRIEF-0066-a). The freshness partition, declared once and
# read structurally by tooling/verify/checks/static_asset_freshness.py.
# Everything Vite emits under this prefix carries a content hash in its
# filename, so it can be cached forever; everything else -- shared.css,
# creation.css, anything dropped into frontend/public/ later -- keeps a
# STABLE name and therefore has no cache-busting mechanism of its own.
# The default posture is revalidate, and immutability is the opt-in
# exception, so a new unhashed asset is covered without anyone thinking
# about it. This is not a convention: the check reads this constant by
# AST and fails closed if the partition stops being exhaustive.
_IMMUTABLE_ASSET_PREFIX = "assets"
_IMMUTABLE_CACHE_CONTROL = "public, max-age=31536000, immutable"
_REVALIDATE_CACHE_CONTROL = "no-cache"


class _FreshnessAwareStaticFiles(StaticFiles):
    """Serves /static with an explicit freshness directive on every response.

    Bare StaticFiles sends etag + last-modified and NO Cache-Control, which
    lets a browser apply HEURISTIC freshness and reuse a cached copy without
    issuing a request at all. That is invisible in the Network panel and it
    is how a post-TICKET-0059 bundle came to render against pre-TICKET-0063
    stylesheets. `no-cache` means "revalidate", not "do not store": with the
    etag already emitted, the steady-state cost is a 304 on two small files.
    """

    async def get_response(self, path: str, scope):
        response = await super().get_response(path, scope)
        head = path.replace("\\", "/").lstrip("/").split("/", 1)[0]
        response.headers["cache-control"] = (
            _IMMUTABLE_CACHE_CONTROL
            if head == _IMMUTABLE_ASSET_PREFIX
            else _REVALIDATE_CACHE_CONTROL
        )
        return response


app = FastAPI(title="World Engine Cockpit", docs_url=None, redoc_url=None)
app.middleware("http")(origin_guard)
app.include_router(_crud.router)
app.include_router(_routes_creator.router)
app.include_router(_routes_day.router)
app.include_router(_routes_active_pc.router)
app.include_router(_routes_day_runs.router)
app.include_router(_routes_atelier.router)
app.include_router(_routes_desk.router)
app.include_router(_routes_desk_cards.router)
app.include_router(_routes_desk_replay.router)
app.include_router(_routes_regions.router)
app.include_router(_routes_prompts.router)
app.include_router(_routes_mutations.router)
app.include_router(_routes_play.router)
app.include_router(_routes_scene.router)
app.include_router(_routes_spatial.router)
app.include_router(_routes_link_agent.router)
app.include_router(_routes_npc_agent.router)
app.include_router(_routes_room_batch.router)
app.include_router(_routes_observation.router)
app.include_router(_routes_lore.router)
app.include_router(_routes_lore_mentions.router)
app.include_router(_routes_lore_choices.router)
app.include_router(_routes_lore_write.router)
app.include_router(_routes_lore_perspective.router)
app.include_router(_routes_player.router)
app.include_router(_routes_player_day.router)
app.include_router(_routes_player_creation.router)
app.include_router(_routes_pc_drafts.router)
app.include_router(_routes_pc_review.router)
app.include_router(_routes_quests.router)
app.include_router(_routes_quest_requests.router)
app.include_router(_routes_conditions.router)
app.include_router(_routes_debts.router)
app.include_router(_routes_attributes.router)
app.include_router(_routes_event_types.router)
app.include_router(_routes_dashboard.router)
app.include_router(_routes_world_sync.router)

app.mount("/static", _FreshnessAwareStaticFiles(directory=_STATIC_DIR), name="static")


def _purge_closed_batches(
    db: Session, batch_model: Type[SQLModel], row_model: Type[SQLModel], row_fk_attr: str
) -> None:
    """Shared retention purge (R1) for a staging batch/row table pair: keep
    the 2 most recently closed batch rows (status committed/abandoned),
    delete older ones and their row-table children. Legal by construction
    for the ephemeral stratum — see the NOTE on the batch model in
    `models/ephemeral.py` — the append-only journal for the batch's agent
    is never touched here.

    NOTE (BRIEF-0037-e): children are deleted before the batch via two
    explicit Core DELETEs in statement order, NOT via per-object
    `db.delete(...)`. These models declare only a column-level
    `foreign_key=` (no ORM `relationship()`), so the unit-of-work gives
    no child-before-parent delete ordering; under `PRAGMA
    foreign_keys=ON` an autoflush would emit the parent DELETE first and
    SQLite would reject it. Statement-ordered Core deletes make the
    order explicit and independent of flush timing.
    """
    ids = db.exec(
        select(batch_model.id)
        .where(batch_model.status.in_(("committed", "abandoned")))
        .order_by(batch_model.closed_at.desc())
        .offset(2)
    ).all()
    if not ids:
        return
    row_fk_column = getattr(row_model, row_fk_attr)
    db.exec(delete(row_model).where(row_fk_column.in_(ids)))
    db.exec(delete(batch_model).where(batch_model.id.in_(ids)))
    db.commit()


def purge_closed_link_batches(db: Session) -> None:
    """Retention purge for the NPC link agent's staging tables (TICKET-0036,
    BRIEF-0036-a, R1): keep the 2 most recently closed `link_batch` rows
    (status committed/abandoned), delete older ones and their
    `link_batch_row` rows. Legal by construction for this ephemeral
    stratum — see the NOTE on `link_batch` in `models/ephemeral.py` — the
    append-only journal under `~/.world_engine/link_agent_journal/` is
    never touched here."""
    _purge_closed_batches(db, LinkBatch, LinkBatchRow, "batch_id")


def purge_closed_npc_batches(db: Session) -> None:
    """Retention purge for the NPC group agent's staging tables (TICKET-0037,
    BRIEF-0037-a, R1): keep the 2 most recently closed `npc_batch` rows
    (status committed/abandoned), delete older ones and their
    `npc_batch_row` rows. Legal by construction for this ephemeral
    stratum — see the NOTE on `npc_batch` in `models/ephemeral.py` — the
    append-only journal under `~/.world_engine/npc_agent_journal/` is
    never touched here."""
    _purge_closed_batches(db, NpcBatch, NpcBatchRow, "batch_id")


def _check_schema_version(db: Session) -> None:
    """Fail-closed boot guard (C2 two-plane governance, plane 1 —
    TICKET-0044, BRIEF-0044-a): refuse to start unless the DB's
    `schema_meta` singleton matches `EXPECTED_STATIC_SCHEMA_VERSION`. Checks
    the STATIC plane only — no table-enumeration/reconciliation here
    (that's BRIEF-0044-d)."""
    if SchemaMeta.__tablename__ not in inspect(engine).get_table_names():
        raise RuntimeError(
            "schema_meta is not initialized — run scripts/init_db.py then the migrations."
        )
    row = db.get(SchemaMeta, 1)
    if row is None:
        raise RuntimeError(
            "schema_meta is not initialized — run scripts/init_db.py then the migrations."
        )
    if row.static_version != EXPECTED_STATIC_SCHEMA_VERSION:
        raise RuntimeError(
            f"schema_meta says DB is at {row.static_version!r}, code expects "
            f"{EXPECTED_STATIC_SCHEMA_VERSION!r} — run pending migrations "
            "(scripts/migrate_*.py) before starting."
        )


def _check_schema_reconciliation(db: Session) -> None:
    """Fail-closed boot guard (C2 two-plane governance, plane 2 —
    TICKET-0044, BRIEF-0044-d): refuse to start if any physical table is
    neither a static model table nor a registered
    `entity_type.physical_table` (`_orphan_ext_*` quarantine tables are
    pattern-accounted, never flagged)."""
    unaccounted = schema_reconcile.unaccounted_tables(engine, db)
    if unaccounted:
        raise RuntimeError(
            "unaccounted physical tables (not static, not in entity_type): "
            f"{unaccounted} — a runtime table with no registry row indicates "
            "corruption or a failed constructor write; refuse to serve."
        )


@app.on_event("startup")
def _check_schema_version_on_startup() -> None:
    with Session(engine) as db:
        _check_schema_version(db)
        _check_schema_reconciliation(db)


@app.on_event("startup")
def _purge_closed_batches_on_startup() -> None:
    with Session(engine) as db:
        purge_closed_link_batches(db)
        purge_closed_npc_batches(db)


@app.on_event("startup")
def _check_frontend_build_on_startup() -> None:
    """Fail-closed boot guard (TICKET-0055, E1): the frontend build output
    is committed, not built at launch, so its absence is corruption of the
    working tree -- refuse to serve rather than mount an empty directory
    and render a blank page."""
    if not _STATIC_DIR.is_dir() or not any(_STATIC_DIR.glob("**/*.js")):
        raise RuntimeError(
            f"no built frontend assets under {_STATIC_DIR} -- run "
            "`npm run build` in frontend/ (the output is committed; an "
            "empty tree means a bad checkout, not a missing build step)."
        )


@app.on_event("startup")
def _sweep_desk_on_startup() -> None:
    """TICKET-0133 (J1): in the sandbox, the journal exists and what a
    stopped server left half done is answerable again."""
    if not _dbmod.IS_SANDBOX:
        return
    ensure_journal()
    with open_journal() as jdb:
        sweep_interrupted(jdb)
        jdb.commit()


@app.on_event("startup")
def _start_day_runner_on_startup() -> None:
    """TICKET-0128 (R1, K1): days a stopped server left running become
    « interrompue » failures, then the one day worker starts."""
    interrupt_stale_days()
    start_day_runner()


# ── Routes ────────────────────────────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
def serve_home() -> HTMLResponse:
    """The home page (TICKET-0130, A2-a): two links, the creator's shell
    at /play and the player's at /jouer. No script. Not a `_SHELL_ROUTES`
    surface."""
    return HTMLResponse(
        (_STATIC_DIR / "accueil.html").read_text(encoding="utf-8"),
        headers={"cache-control": _REVALIDATE_CACHE_CONTROL},
    )


@app.get("/jouer", response_class=HTMLResponse)
def serve_player_shell() -> HTMLResponse:
    """The player shell (TICKET-0125, P1): its own page and bundle, never
    the creator shell. Not a `_SHELL_ROUTES` surface."""
    return HTMLResponse(
        (_STATIC_DIR / "jouer.html").read_text(encoding="utf-8"),
        headers={"cache-control": _REVALIDATE_CACHE_CONTROL},
    )


@app.get("/legacy", response_class=HTMLResponse)
def serve_legacy() -> HTMLResponse:
    """The legacy single-file cockpit, served verbatim (TICKET-0056, B1).

    The shell hosts this document in ONE same-origin iframe; it also stays
    directly reachable as an escape hatch. `legacy.html` is byte-untouched
    by TICKET-0056 -- nine structural checks and `relation_graph.py`'s
    Lieux-graph byte-equality assertion against `main` depend on it.
    """
    return HTMLResponse(
        _INDEX_HTML.read_text(encoding="utf-8"),
        headers={"cache-control": _REVALIDATE_CACHE_CONTROL},
    )


# TICKET-0056 (D3b). The shell's SURFACE vocabulary, enumerated. Never a
# catch-all: the 151 API route literals do not carry "/api" in their text
# (crud/_router.py declares prefix="/api" at mount time), so a
# catch-all's exclusion list would be a convention, and a future router
# included without that prefix would vanish into the shell silently. With
# enumeration, GET /creaton is a real 404 and GET /api/entitie stays a
# real 404.
#
# The server enumerates SURFACES only and never learns the sub-tab
# vocabulary: {sub_tab} is opaque here and resolved client-side against
# CREATION_TABS, so a runtime entity type (TICKET-0046) becomes
# deep-linkable with no change to this file.
#
# This literal is mirrored by SHELL_ROUTES in frontend/src/lib/router.js;
# tooling/verify/checks/legacy_mount.py asserts the two agree.
_SHELL_ROUTES = ("/play", "/creation", "/creation/{sub_tab}", "/observation", "/journee", "/lore", "/atelier")


def _serve_shell() -> HTMLResponse:
    # TICKET-0066 (BRIEF-0066-a). The shell document has a stable name and
    # no cache-busting. A stale copy is worse than a stale render: it names
    # a hashed bundle that `emptyOutDir: true` already deleted, so the
    # failure mode is a 404 on the bundle and a BLANK PAGE.
    return HTMLResponse(
        (_STATIC_DIR / "index.html").read_text(encoding="utf-8"),
        headers={"cache-control": _REVALIDATE_CACHE_CONTROL},
    )


for _shell_path in _SHELL_ROUTES:
    app.add_api_route(
        _shell_path, _serve_shell, methods=["GET"], response_class=HTMLResponse
    )

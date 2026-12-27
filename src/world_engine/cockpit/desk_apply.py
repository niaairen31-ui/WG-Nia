"""« Accepter » at the desk: one proposal the creator accepted, written through the creator's own paths, in the sandbox only (TICKET-0133, E1′; INV-74).

`accept` is the one door. It starts with `require_sandbox()`, marks the
proposal `applying` and commits the journal before any canon write, so a
server stopped halfway leaves a trace (`writes.journal.sweep_interrupted`)
rather than a proposal that looks untouched. Each kind goes through the
route function or the writer the creator's sheets already use; none is
written here. A passage writes nothing in the world: the thread reads it.
A refusal puts the proposal back to `proposed` with its reason.
"""

from __future__ import annotations

import logging
from types import SimpleNamespace
from typing import Callable, Optional

from fastapi import HTTPException
from sqlmodel import Session

from ..desk_agent import NAME_TAKEN, name_taken
from ..lore_write_apply import apply_proposal
from ..models import SCHEDULE_PHASES, Entity, Fact, ProposedMutation, Relation
from ..models.journal import DeskProposal
from ..prose_render import fact_text
from ..sandbox import require_sandbox
from ..schedule_reads import schedule_rows
from ..schedule_text import occupation_id, slots_text
from ..writes import _find_perceived_relation, write_npc_goal, write_npc_schedule
from ..writes.journal import set_proposal_status
from ..zone_rules import ZoneRefusal, require_visitable
from . import crud as _crud

_log = logging.getLogger(__name__)

ALREADY_ANSWERED = "Cette proposition a déjà reçu une réponse."
FACT_MOVED = "Ce fait a changé depuis la proposition. Commente de nouveau."
SCHEDULE_MOVED = "Cet horaire a changé depuis la proposition. Commente de nouveau."
GONE = "La fiche visée n'existe plus."


class DeskRefused(ValueError):
    """The proposal cannot be applied; the message is shown."""


def _entity(db: Session, world_id: str, entity_id: Optional[str]) -> Entity:
    entity = db.get(Entity, entity_id or "")
    if entity is None or entity.world_id != world_id or entity.status != "active":
        raise DeskRefused(GONE)
    return entity


def _same_fact(db: Session, world_id: str, proposal: DeskProposal) -> Fact:
    fact = db.get(Fact, proposal.payload["fact_id"])
    if fact is None or fact.world_id != world_id or fact_text(db, fact) != proposal.before_text:
        raise DeskRefused(FACT_MOVED)
    return fact


def _passage(db: Session, world_id: str, proposal: DeskProposal) -> Optional[str]:
    return None


def _fact_change(db: Session, world_id: str, proposal: DeskProposal) -> str:
    """A correction, never a change in the world: the old text was wrong,
    so nobody keeps it (TICKET-0105, H1)."""
    fact = _same_fact(db, world_id, proposal)
    body = _crud.facets.FactContentBody(content=proposal.payload["content"], kind="correction")
    _crud.update_entity_fact_content(fact.id, body, db)
    return fact.id


def _fact_add(db: Session, world_id: str, proposal: DeskProposal) -> str:
    payload = proposal.payload
    if payload["entity_id"] is not None:
        entity = _entity(db, world_id, payload["entity_id"])
        body = _crud.facets.EntityFactCreateBody(facet=payload["facet"], content=payload["content"])
        return _crud.create_entity_fact(entity.id, body, db)["fact_id"]
    result = apply_proposal(db, world_id, {
        "statement": payload["content"], "entities": [], "facts": [{
            "ref": "f1", "action": "create", "facet": payload["facet"], "content": payload["content"],
            "participants": [], "defaults": [{"scope_type": "world"}], "knowers": []}],
    }, _no_entity)
    db.commit()
    return result.entry_id


def _no_entity(_name: str, _entity_type: str) -> Entity:
    raise DeskRefused("Un fait du monde ne crée pas de fiche.")


def _fact_remove(db: Session, world_id: str, proposal: DeskProposal) -> str:
    fact = _same_fact(db, world_id, proposal)
    fact_id = fact.id
    _crud.delete_entity_fact(fact_id, db)
    return fact_id


def _schedule(db: Session, world_id: str, proposal: DeskProposal) -> str:
    """The moments named are replaced, the others stay. The occupation is the
    NPC's standing goal of these words, opened when he has none (A1,
    TICKET-0137); without words each moment keeps its own. One commit."""
    payload = proposal.payload
    npc, phases = _entity(db, world_id, payload["entity_id"]), payload["phases"]
    if slots_text(db, npc.id, phases) != proposal.before_text:
        raise DeskRefused(SCHEDULE_MOVED)
    held = {phase: schedule_rows(db, npc.id, phase) for phase in SCHEDULE_PHASES}
    goals = {phase: rows[0].standing_goal_id if rows else None for phase, rows in held.items()}
    if payload["occupation"]:
        goal_id = occupation_id(db, npc.id, payload["occupation"])
        if goal_id is None:
            goal = write_npc_goal(db, world_id=world_id, npc_id=npc.id, description=payload["occupation"],
                                  horizon="long", kind="standing", changed_by="creator")
            db.flush()
            goal_id = goal.id
        goals.update(dict.fromkeys(phases, goal_id))
    places = {phase: payload["location_ids"] if phase in phases else [r.location_id for r in rows]
              for phase, rows in held.items()}
    write_npc_schedule(db, world_id=world_id, npc_id=npc.id, changed_by="creator", rows=[
        {"phase": phase, "location_id": place, "standing_goal_id": goals[phase]}
        for phase in SCHEDULE_PHASES for place in places[phase]])
    db.commit()
    return npc.id


def _rename(db: Session, world_id: str, proposal: DeskProposal) -> str:
    entity, name = _entity(db, world_id, proposal.payload["entity_id"]), proposal.payload["name"]
    if name_taken(db, world_id, name, entity.id):
        raise DeskRefused(NAME_TAKEN.format(name=name))
    # `body.entity` is whole-replace: every base field is sent back as stored.
    base = {"type": entity.type, "name": name, "internal_name": entity.internal_name, "is_public": entity.is_public,
            "status": entity.status}
    _crud.update_entity(entity.id, _crud.EntityWriteBody(entity=base, extension={}), db)
    return entity.id


def _relation(db: Session, world_id: str, proposal: DeskProposal) -> str:
    payload = proposal.payload
    who = _entity(db, world_id, payload["entity_a_id"])
    toward = _entity(db, world_id, payload["entity_b_id"])
    held: Optional[Relation] = _find_perceived_relation(db, who.id, toward.id)
    body = _crud.RelationWriteBody(other_entity_id=toward.id, type=payload["type"], intensity=payload["intensity"],
                                   notes=held.notes if held is not None else None)
    if held is not None:
        return _crud.update_relation(held.id, body, db)["id"]
    return _crud.create_relation(who.id, body, db)["id"]


def _approved_germ(db: Session, world_id: str, mutation_id: str) -> ProposedMutation:
    """The day's germ, approved by this very click when it was not yet."""
    from .routes.mutations import approve_mutation

    mutation = db.get(ProposedMutation, mutation_id)
    if mutation is None or mutation.world_id != world_id or mutation.status not in ("proposed", "approved"):
        raise DeskRefused("Cette personne de la journée a déjà été traitée.")
    if mutation.status == "proposed":
        approve_mutation(mutation_id, db=db)
        db.refresh(mutation)
    return mutation


def _place(db: Session, entity_id: Optional[str]) -> Optional[str]:
    """`entity_id` when a character can stand there, else None."""
    if not entity_id:
        return None
    try:
        require_visitable(db, entity_id, what="Lieu du personnage")
    except ZoneRefusal:
        return None
    return entity_id


def _character_new(db: Session, world_id: str, proposal: DeskProposal) -> str:
    """The drafted fiche with its goals, knowledge, states and links. The
    entities the draft would also create are left out (the creator asks)."""
    from .crud.entity_extras import write_create_extras
    from .npc_group_commit import _commit_npc_row

    payload, draft = proposal.payload, proposal.payload["draft"]
    if name_taken(db, world_id, draft["public"]["name"]):
        raise DeskRefused(NAME_TAKEN.format(name=draft["public"]["name"]))
    if payload["mutation_id"]:
        _approved_germ(db, world_id, payload["mutation_id"])
    row = SimpleNamespace(id=proposal.id, payload={
        "draft": draft, "location_id": _place(db, payload["location_id"]), "goals": draft["public"].get("goals")})
    made = _commit_npc_row(row, SimpleNamespace(world_id=world_id), db)
    world = draft.get("world") or {}
    write_create_extras(db, db.get(Entity, made["entity_id"]), SimpleNamespace(
        states=[{"key": s["key"], "value": s["value"]} for s in world.get("states") or []],
        relations=[{"other_entity_id": link["entity_id"], "type": link["type"], "notes": link.get("note") or None}
                   for link in world.get("links") or []],
        germs=[]))
    db.commit()
    if payload["mutation_id"]:
        linked = _crud._link_entity_creation(payload["mutation_id"], made["entity_id"], db)
        if not linked["ok"]:
            _log.warning("desk: the germ %s was not linked: %s", payload["mutation_id"], linked["error"])
    return made["entity_id"]


def _character_attach(db: Session, world_id: str, proposal: DeskProposal) -> str:
    from .routes.creator import GermAttachBody, attach_germ

    entity = _entity(db, world_id, proposal.payload["entity_id"])
    mutation = _approved_germ(db, world_id, proposal.payload["mutation_id"])
    attach_germ(mutation.id, GermAttachBody(entity_id=entity.id), db)
    return entity.id


def _impossible(db: Session, world_id: str, proposal: DeskProposal) -> Optional[str]:
    """Nothing in the world: the replay blocks the step (TICKET-0134, B1)."""
    return None


APPLIERS: dict[str, Callable[[Session, str, DeskProposal], Optional[str]]] = {
    "passage": _passage,
    "fait_modifier": _fact_change,
    "fait_ajouter": _fact_add,
    "fait_retirer": _fact_remove,
    "horaire": _schedule,
    "renommer": _rename,
    "relation": _relation,
    "personnage_creer": _character_new,
    "personnage_rattacher": _character_attach,
    "action_impossible": _impossible,
}


def accept(db: Session, jdb: Session, proposal: DeskProposal, world_id: str) -> None:
    """Apply one proposal and close it; `DeskRefused` leaves it `proposed`
    with its reason. Commits both files, the journal first and last."""
    require_sandbox()
    if proposal.status != "proposed" or proposal.world_ref != world_id:
        raise DeskRefused(ALREADY_ANSWERED)
    set_proposal_status(jdb, proposal, "applying")
    jdb.commit()
    try:
        result_ref = APPLIERS[proposal.kind](db, world_id, proposal)
    except Exception as exc:  # noqa: BLE001 -- every failure is shown on the proposal
        db.rollback()
        detail = exc.detail if isinstance(exc, HTTPException) else exc
        if not isinstance(exc, (HTTPException, ValueError)):
            _log.exception("desk: applying %s failed", proposal.id)
        set_proposal_status(jdb, proposal, "proposed", error=str(detail))
        jdb.commit()
        raise DeskRefused(str(detail)) from exc
    set_proposal_status(jdb, proposal, "accepted", result_ref=result_ref)
    jdb.commit()


def refuse(jdb: Session, proposal: DeskProposal) -> None:
    if proposal.status != "proposed":
        raise DeskRefused(ALREADY_ANSWERED)
    set_proposal_status(jdb, proposal, "refused")
    jdb.commit()

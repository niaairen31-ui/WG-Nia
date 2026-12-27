"""Step resolution and the frozen fact sheet (TICKET-0075, BRIEF-0075-d —
decisions B4-as-amended and T1; dice are Python, never a model — as
corrected by BRIEF-0075-d-amendment-1, decision V1).

Scope IN item 1 (step resolution): `resolve_steps` re-evaluates the
character's active `Agenda` (the "plan" — every REMAINING `agenda_step`
row plus its prerequisite, a `condition` tree since TICKET-0111) EVERY call, through the SAME
`evaluate_requirements`/`budget_cut` pair `day_plan.py` uses at emission
time. This is deliberate: a REPLAY (Scope IN item 5) re-derives
requirement verdicts against current world state and may re-roll a step
that already resolved once.

**The remaining-work invariant** (BRIEF-0075-f, decision BB1):
`_load_evaluated_steps` walks only steps whose `status` is NOT `completed`
or `failed` — a step that has already reached a TERMINAL status is never
re-included in a later `budget_cut` walk, on this call or any future one.
This is safe for REPLAY: under V1 (below), this module writes no canon —
an `AgendaStep.status` only ever reaches `completed`/`failed` when Nia
APPROVES the corresponding `agenda_step_change` mutation
(`_mutation_apply_agenda_step_change`, `cockpit/mutations.py`), an action
structurally decoupled from `/resolve` itself. A REPLAY (calling `/resolve`
again before that approval) therefore never encounters a step that moved
out from under it — every step it re-rolls is still exactly as `pending`/
`active` as it was on the first call. Multi-day CONTINUATION (BRIEF-0075-f)
is the case this invariant actually protects: once a PRIOR day's step is
approved (now `completed`), a LATER day's walk must never re-include it —
without this filter, `budget_cut`'s greedy walk (always starting at the
lowest `step_order` in `ordered_steps`) would re-roll the same completed
step forever, and the day could never progress past it. (The resulting
mutation would still be REJECTED at approval time by the applier's stale
guard — `step.status != "active"` — so canon safety never depended on this
invariant; only the day's own narration and dice did.)

V1 (BRIEF-0075-d-amendment-1): this module writes NO canon. The original
brief had `persist_step_outcomes` transition `AgendaStep.status` directly —
that was wrong, because it made every `agenda_step_change` proposal
BRIEF-0075-e emits a dead one (the step is no longer `active` by the time
the proposal reaches the queue). The boundary is EMPTY FOOTPRINT vs. WORLD
FOOTPRINT: creating a plan (`write_day_plan`, BRIEF-0075-b) has no world
footprint and stays a direct write; completing a step carries `effects` and
advances the agenda, so it goes through the queue, always. `AgendaStep.
status`, `outcome` and `change_history` move only when Nia approves an
`agenda_step_change` (`day_mutations.py`, BRIEF-0075-e).

The dice roll is `resolve_physical` (M1, `resolution.py`); this module
contains no `randint` call of its own (R1). The truncation logic itself
(`_truncate_on_failure`) is pure — no `db`, `select(`, `chat(`, `datetime`
or `randint` in its body (R2) — everything it needs (the band, already
decided by `resolve_physical`) is precomputed by its impure caller.

There is no "opposed NPC" concept on an `agenda_step` or its condition
(unlike the live Play physical branch, `play_physical.py`) — a day-plan step
names no opposing character. D2 (NPC opposition tier) therefore resolves to
a constant: `npc_tier` is always 0 for a day step. This is not an
ambiguity between two derivations (the brief's STOP condition, S3); it is
the single derivation found (`play_physical.py`'s `character.physical_tier`
read, gated on an `opposed_npc_id` this schema never carries) reducing to
its `npc_tier is None -> 0` fallback because the gate is never true here.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Optional

from sqlmodel import Session, select

from .condition_forms import Verdict as RequirementVerdict
from .condition_text import known_to, leaf_text
from .conditions import VerdictNode, known_event_facts, leaves
from .day_concordance import ConcordanceResult
from .day_directives import DayDirectives
from .day_plan import (
    DAY_BUDGET_SLOTS,
    BudgetResult,
    EvaluatedStep,
    budget_cut,
    evaluate_agenda_step,
)
from .models import (
    Agenda,
    AgendaStep,
    Batch,
    Character,
    Entity,
    Skill,
)
from .quest_requests import inquiry_step_ids
from .resolution import Verdict, resolve_physical
from .skill_ranks import rank_modifier

_log = logging.getLogger(__name__)


@dataclass(frozen=True)
class StepOutcome:
    agenda_step_id: str
    step_order: int
    objective: str
    domain: Optional[str]
    # None is the explicit "no roll" marker (the step's domain was NULL).
    verdict: Optional[Verdict]
    # "success" | "partial" | "failure" are resolve_physical's own three
    # (M1, rolled); "blocked" (BRIEF-0078-b, BLOCKED_BAND) is the fourth,
    # assigned by this module ONLY — never rolled, never produced by
    # resolution.py.
    band: str
    requirement_verdicts: tuple[RequirementVerdict, ...]
    canon_ids: tuple[str, ...]
    # TICKET-0134 (B1): why the creator declared this step impossible; set
    # only on a step her replay blocks.
    blocked_note: Optional[str] = None


@dataclass(frozen=True)
class NamedRef:
    entity_id: str
    name: str


@dataclass(frozen=True)
class StepFact:
    objective: str
    band: str
    dice: Optional[tuple[int, int]]
    modifier: Optional[int]
    total: Optional[int]
    # French, code-built (requirement_detail_fr) — set only for a `blocked`
    # step; None for every other band. Defaulted so every pre-existing
    # construction stays valid (BRIEF-0078-b Scope IN item 2).
    blocked_detail: Optional[str] = None


@dataclass(frozen=True)
class FactSheet:
    world_id: str
    day_number: int
    character_name: str
    steps: tuple[StepFact, ...]
    npcs: tuple[NamedRef, ...]
    locations: tuple[NamedRef, ...]
    # Role hints for persons AND places the concordance pass (BRIEF-0075-c)
    # never resolved to a canon id — the narration renders these as
    # functions, never as invented names (they are explicitly NOT in
    # authorised_names). Places widened in live-testing: an unresolved
    # place with no role hint at all (e.g. "le marché") was never told to
    # stay generic, so the model capitalized it into what read as an
    # invented proper noun — the judge was right to reject that; the fix
    # is telling the model, not loosening the judge.
    role_hints: tuple[str, ...]
    # Computed deltas the outcomes imply, NOT yet emitted as mutations
    # (Scope OUT — BRIEF-0075-e owns emission). Empty in this brief: no
    # delta-computation rule is specified here, and inventing one would be
    # a house-rule this brief was not asked to make. The fields exist so
    # -e populates them against a stable fact-sheet contract, not so it
    # invents the contract too.
    resource_deltas: tuple = field(default_factory=tuple)
    knowledge_deltas: tuple = field(default_factory=tuple)
    skill_deltas: tuple = field(default_factory=tuple)
    authorised_names: frozenset[str] = field(default_factory=frozenset)
    # TICKET-0133 (I1): what the day's character sees of himself and of each
    # named person -- (name, text) -- added by `day_appearance`.
    appearances: tuple[tuple[str, str], ...] = ()
    # TICKET-0137 (C1): who is usually where the day happens -- (person,
    # when, where and doing what) -- added by `day_habits`.
    habits: tuple[tuple[NamedRef, str], ...] = ()


@dataclass
class _RolledStep:
    agenda_step: AgendaStep
    evaluated: EvaluatedStep
    verdict: Optional[Verdict]
    band: str
    canon_ids: tuple[str, ...]


def _step_player_tier(character: Character, domain: str, db: Session) -> int:
    """The dice modifier of the step's base-domain skill row, through
    `skill_ranks.rank_modifier` (TICKET-0106, L1); 0 without a row.
    `play_physical.py`'s base-domain derivation (D1), verbatim: a day
    step's `domain` is always a base domain (`day_plan._validate_step`
    rejects anything else) — the custom-skill branch that precedent also
    has never applies here, so it is not reproduced."""
    skill_row = db.exec(
        select(Skill).where(
            Skill.character_id == character.id,
            Skill.domain == domain,
            Skill.skill_definition_id.is_(None),
        )
    ).first()
    return rank_modifier(skill_row.rank) if skill_row else 0


_TERMINAL_AGENDA_STEP_STATUSES = ("completed", "failed")

# BRIEF-0078-b Scope IN item 1: the fourth StepOutcome.band, assigned by
# this module only (resolve_physical keeps its own three — resolution.py
# is not touched).
BLOCKED_BAND: str = "blocked"

# TICKET-0121 (BRIEF-0121-D, T1): the fifth band. An included step that a
# quest request opened (trigger `route` or `dropped`) is a search: no roll,
# no emitter, the walk stops after it, its step is closed directly by the
# route (`day_plan_finalize.close_inquiry_steps`).
INQUIRY_BAND: str = "inquiry"


def _load_evaluated_steps(
    agenda: Agenda, character: Character, db: Session,
) -> tuple[list[AgendaStep], list[EvaluatedStep]]:
    """The agenda's REMAINING work only (BB1, module docstring): steps
    already at a terminal status are excluded from the walk, on this call
    and every future one — see the module docstring for why this is safe
    under REPLAY and necessary for multi-day continuation."""
    ordered_steps = db.exec(
        select(AgendaStep)
        .where(AgendaStep.agenda_id == agenda.id, AgendaStep.status.not_in(_TERMINAL_AGENDA_STEP_STATUSES))
        .order_by(AgendaStep.step_order)
    ).all()
    evaluated_steps: list[EvaluatedStep] = []
    for agenda_step in ordered_steps:
        evaluated_steps.append(evaluate_agenda_step(agenda_step, character, db))
    return ordered_steps, evaluated_steps


def _roll_included_steps(
    ordered_steps: list[AgendaStep], included: tuple[EvaluatedStep, ...], character: Character, db: Session,
    inquiry_ids: frozenset[str] = frozenset(), directives: Optional[DayDirectives] = None,
) -> list[_RolledStep]:
    """Impure: reads the player's tier and calls `resolve_physical` (the
    ONLY randint call in the day chain, R1) for every domain-bearing
    included step. `included` is always a prefix of `ordered_steps`
    (`budget_cut` only ever appends then breaks), so positional zip is
    safe. `directives` give a replayed step the roll it already had."""
    rolled: list[_RolledStep] = []
    for position, (agenda_step, evaluated) in enumerate(zip(ordered_steps, included)):
        canon_ids = tuple(sorted({
            r.target_entity_id for r in leaves(evaluated.step.prerequisite) if r.target_entity_id
        }))
        if agenda_step.id in inquiry_ids:
            verdict = None
            band = INQUIRY_BAND
        elif evaluated.step.domain is None:
            verdict = None
            band = "success"
        else:
            player_tier = _step_player_tier(character, evaluated.step.domain, db)
            kept = directives.dice_for(position, evaluated.step.objective) if directives else None
            verdict = resolve_physical(evaluated.step.domain, player_tier, npc_tier=0, dice=kept)
            band = verdict.band
        rolled.append(_RolledStep(
            agenda_step=agenda_step, evaluated=evaluated, verdict=verdict, band=band, canon_ids=canon_ids,
        ))
    return rolled


def _truncate_on_failure(rolled: list[_RolledStep]) -> list[StepOutcome]:
    """Pure (R2): every input is already computed by the caller. A
    `failure` band stops the walk at that step — it and every later step
    stay unattempted (Scope IN item 1); so does an `inquiry` band (T1,
    TICKET-0121: the search is the day's last step by construction)."""
    outcomes: list[StepOutcome] = []
    for item in rolled:
        outcomes.append(StepOutcome(
            agenda_step_id=item.agenda_step.id,
            step_order=item.agenda_step.step_order,
            objective=item.evaluated.step.objective,
            domain=item.evaluated.step.domain,
            verdict=item.verdict,
            band=item.band,
            requirement_verdicts=item.evaluated.blocking,
            canon_ids=item.canon_ids,
        ))
        if item.band in ("failure", INQUIRY_BAND):
            break
    return outcomes


# BRIEF-0078-b Scope IN item 3: player-facing French for a blocked step's
# requirement, keyed on `Verdict.type` (BRIEF-0078-a). No English machine
# text from `Verdict.reason` may reach a player — this dict is the ONLY
# source of a blocked step's rendered reason.
_BLOCKED_DETAIL_FR: dict[str, str] = {
    "knowledge": "il lui manque encore ce qu'il faut savoir sur « {required} »",
    "resource": "il ne dispose pas des moyens nécessaires",
    "relation_gte": "ses appuis ne sont pas encore assez solides pour cela",
    "location_reachable": "l'endroit n'est pas accessible depuis là où il se trouve",
    # TICKET-0108 (BRIEF-0108-A): three of its four creator-only forms (the
    # fourth, `quest_completed`, became `quest_state`, TICKET-0111).
    "has_met": "il n'a encore jamais rencontré {required}",
    "faction_member": "il n'appartient pas à {required}",
    "skill_rank_gte": "sa maîtrise de « {required} » ne suffit pas encore",
    # TICKET-0110 (BRIEF-0110-A): the two debt forms.
    "has_debt_to": "il ne doit rien à {required}",
    "no_debt_to": "il a encore une dette envers {required}",
    # TICKET-0111 (BRIEF-0111-C, S1): `quest_state` replaces `quest_completed`;
    # the label names the quest and the state it must be in.
    "quest_state": "la quête « {required} » n'en est pas là",
    "item_held": "il n'a pas assez de « {required} »",
    # TICKET-0113 (BRIEF-0113-B, WG1): `attribute` replaces `vital_status`;
    # its label names the subject, the attribute and the wanted state.
    "attribute": "« {required} » n'est pas encore le cas",
    # TICKET-0114 (BRIEF-0114-E, G1): its label names the type and the count.
    "event": "il n'a pas encore vécu assez de « {required} »",
    # TICKET-0121 (BRIEF-0121-A, E3a).
    "is_character": "cette quête est réservée à {required}",
}


def requirement_detail_fr(verdict: RequirementVerdict) -> str:
    """Pure: `verdict.type` -> player-facing French. Fail-closed on an
    unknown type — the same posture `evaluate_requirements` already takes
    (`day_plan.py`'s `_EVALUATORS.get(...) is None` branch)."""
    template = _BLOCKED_DETAIL_FR.get(verdict.type)
    if template is None:
        raise ValueError(f"day_resolve: unknown requirement type {verdict.type!r}")
    return template.format(required=getattr(verdict, "required_label", None) or verdict.required)


# A1 (AMENDMENT-0111-01): what the player and the narration read for a fact
# his character does not know, in place of `_BLOCKED_DETAIL_FR["knowledge"]`.
HIDDEN_KNOWLEDGE_DETAIL_FR = "il lui manque encore un fait à découvrir"
# WH1 (TICKET-0113): what the player and the narration read for a leaf on a
# hidden attribute, in place of `_BLOCKED_DETAIL_FR["attribute"]`.
HIDDEN_STATE_DETAIL_FR = "quelque chose de caché l'en empêche encore"


def player_detail_fr(verdict: RequirementVerdict, viewer_id: str, db: Session) -> str:
    """`requirement_detail_fr` as the character `viewer_id` may read it
    (A1): a `knowledge` leaf names its fact only when he knows it; a leaf on
    a hidden attribute never names it (WH1, TICKET-0113)."""
    if verdict.type == "knowledge" and not known_to(db, viewer_id, verdict.required):
        return HIDDEN_KNOWLEDGE_DETAIL_FR
    if verdict.hidden:
        return HIDDEN_STATE_DETAIL_FR
    return requirement_detail_fr(verdict)


def blocked_details_fr(verdict: Optional[VerdictNode], db: Session, viewer_id: str) -> list[str]:
    """What a judged condition still lacks, in player-facing French, as the
    character `viewer_id` may read it (TICKET-0111, AMENDMENT-0111-01): the
    verdict is first `seen_by` him (V2); then an unmet leaf's
    `player_detail_fr` (A1), an unknown leaf's text and reason, and -- under
    a `not` -- a leaf that holds when it must not. [] when the condition is
    met or absent."""
    if verdict is None or verdict.met:
        return []
    details: list[str] = []
    _blocked(verdict.seen_by(viewer_id, known_event_facts(db, verdict, viewer_id)), db, viewer_id, False, details)
    return details


def _blocked(node: VerdictNode, db: Session, viewer_id: str, negated: bool, details: list[str]) -> None:
    if node.op == "not":
        _blocked(node.children[0], db, viewer_id, not negated, details)
        return
    if node.op != "leaf":
        for child in node.children:
            _blocked(child, db, viewer_id, negated, details)
        return
    if node.state == "unknown":
        text = leaf_text(db, node.spec, viewer_id)
        reason = node.reason or "une condition ne peut pas être vérifiée"
        details.append(f"{text[0].lower()}{text[1:]} ({reason})")
    elif node.state == "unmet" and not negated:
        details.append(player_detail_fr(node.verdict, viewer_id, db))
    elif node.state == "met" and negated:
        text = leaf_text(db, node.spec, viewer_id)
        details.append(f"il ne faut pas que : {text[0].lower()}{text[1:]}")


def _append_blocked_step(
    ordered_steps: list[AgendaStep],
    evaluated_steps: list[EvaluatedStep],
    budget_result: BudgetResult,
    rolled: list[_RolledStep],
    outcomes: list[StepOutcome],
) -> None:
    """Pure (no `db`, `select(`, `chat(`, `datetime`, `randint` — everything
    it needs is precomputed by `resolve_steps`). Appends AT MOST ONE
    `StepOutcome` to `outcomes`, in place, and only when all three
    conjuncts hold (Scope IN item 4):

    1. the budget cut actually excluded a step for being UNMET (a
       budget-only cut is not a block);
    2. the feasibility veto did not truncate further than that excluded
       step — when it did, the veto owns the day's reason;
    3. `_truncate_on_failure` did not already stop the walk on an earlier
       FAILURE — that failure is what stopped the day, not this step's gate.
    """
    first_excluded = budget_result.first_excluded_index
    if first_excluded is None or evaluated_steps[first_excluded].met:
        return
    if len(rolled) != first_excluded:
        return
    if len(outcomes) != len(rolled):
        return
    agenda_step = ordered_steps[first_excluded]
    evaluated = evaluated_steps[first_excluded]
    canon_ids = tuple(sorted({
        r.target_entity_id for r in leaves(evaluated.step.prerequisite) if r.target_entity_id
    }))
    outcomes.append(StepOutcome(
        agenda_step_id=agenda_step.id,
        step_order=agenda_step.step_order,
        objective=evaluated.step.objective,
        domain=evaluated.step.domain,
        verdict=None,
        band=BLOCKED_BAND,
        requirement_verdicts=evaluated.blocking,
        canon_ids=canon_ids,
    ))


def _append_forced_block(
    ordered_steps: list[AgendaStep], evaluated_steps: list[EvaluatedStep], outcomes: list[StepOutcome],
    blocked: tuple[int, str],
) -> None:
    """Pure (TICKET-0134, B1): the step the creator declared impossible is
    blocked with her reason, in place, when the day still reaches it -- no
    earlier step failed nor turned into a search. It was never rolled."""
    position, note = blocked
    if len(outcomes) != position or (outcomes and outcomes[-1].band in ("failure", INQUIRY_BAND)):
        return
    evaluated = evaluated_steps[position]
    outcomes.append(StepOutcome(
        agenda_step_id=ordered_steps[position].id,
        step_order=ordered_steps[position].step_order,
        objective=evaluated.step.objective,
        domain=evaluated.step.domain,
        verdict=None,
        band=BLOCKED_BAND,
        requirement_verdicts=(),
        canon_ids=tuple(sorted({r.target_entity_id for r in leaves(evaluated.step.prerequisite) if r.target_entity_id})),
        blocked_note=note,
    ))


def resolve_steps(
    agenda: Agenda, character: Character, db: Session, *, veto_retained: Optional[int] = None,
    directives: Optional[DayDirectives] = None,
) -> list[StepOutcome]:
    """Resolve the budgeted portion of `agenda`'s plan (Scope IN item 1).
    `agenda` is the character's currently active `Agenda` — the "plan" of
    the brief's signature. A step whose own requirements are unmet no
    longer empties the result (BRIEF-0078-b): it becomes a single trailing
    `blocked` outcome (`_append_blocked_step`), an OUTCOME rather than an
    absence. The result is still an EMPTY list in one legitimate case: the
    feasibility veto retained zero steps (`veto_retained == 0`) while
    Python itself retained at least one — the veto owns that day's reason,
    and no blocked beat is invented for it (the caller keeps its own
    code-rendered prose for that case, unchanged from before this brief).

    `veto_retained` (BRIEF-0075-g, decision Y1) is the feasibility veto's
    OWN retained count, decided once at `/plan` time and read back by the
    caller from `pass_play.history` (`writes.read_latest_feasibility`) —
    never re-decided here. It is a FURTHER truncation applied on top of
    `budget_cut`'s own output, never a change to what `budget_cut` computes
    or to any requirement verdict (S4 stands: `budget_cut`'s result is
    still exactly what every prerequisite/budget judgment produces; the
    veto only ever narrows the PREFIX of it that actually gets rolled,
    identically to how it narrowed the plan at `/plan` time). `None` (no
    feasibility entry recorded — a plan predating this brief) leaves
    `budget_cut`'s output untouched, byte for byte. `directives` is what a
    replayed day obeys (TICKET-0134): the dice it keeps, the step the
    creator declared impossible."""
    ordered_steps, evaluated_steps = _load_evaluated_steps(agenda, character, db)
    budget_result = budget_cut(evaluated_steps, DAY_BUDGET_SLOTS)
    included = budget_result.included
    if veto_retained is not None:
        included = included[: max(0, veto_retained)]
    blocked = directives.blocked if directives is not None else None
    if blocked is not None and blocked[0] >= len(included):
        blocked = None  # the day no longer reaches that step
    if blocked is not None:
        included = included[: blocked[0]]
    rolled = _roll_included_steps(
        ordered_steps, included, character, db, inquiry_step_ids(db, agenda.id), directives,
    )
    outcomes = _truncate_on_failure(rolled)
    if blocked is not None:
        _append_forced_block(ordered_steps, evaluated_steps, outcomes, blocked)
    else:
        _append_blocked_step(ordered_steps, evaluated_steps, budget_result, rolled, outcomes)
    return outcomes


def outcome_line(outcome: StepOutcome) -> str:
    """A short FACTUAL line (not prose — narration is `day_narration.py`).
    V1 (BRIEF-0075-d-amendment-1): no longer consumed by a direct write in
    this module — `day_mutations.emit_mutations` reads it for the
    `agenda_step_change` payload's `outcome` key, which
    `_mutation_apply_agenda_step_change` (cockpit/mutations.py) writes onto
    the `AgendaStep` row only once Nia approves."""
    if outcome.verdict is None:
        return f"{outcome.band}: no roll required"
    v = outcome.verdict
    return f"{outcome.band}: {v.domain} {v.dice[0]}+{v.dice[1]}{v.modifier:+d}={v.total}"


def _named_refs(
    concordance: ConcordanceResult, db: Session,
) -> tuple[tuple[NamedRef, ...], tuple[NamedRef, ...]]:
    """Named persons and places for the fact sheet: every `matched` AND
    every `cast` mention whose entity exists (TICKET-0093, J3a). A cast
    NPC is a real entity the concordance chose; leaving it out made the
    judge reject its name as unauthorised."""
    npcs: list[NamedRef] = []
    locations: list[NamedRef] = []
    for item in (*concordance.matched, *concordance.cast):
        entity = db.get(Entity, item.entity_id)
        if entity is None:
            continue
        ref = NamedRef(entity_id=item.entity_id, name=entity.name)
        if entity.type == "character" and ref not in npcs:
            npcs.append(ref)
        elif entity.type == "location" and ref not in locations:
            locations.append(ref)
    return tuple(npcs), tuple(locations)


def freeze_facts(
    outcomes: list[StepOutcome], concordance: ConcordanceResult, batch: Batch, character: Character, db: Session,
) -> FactSheet:
    """Build the frozen fact sheet (Scope IN item 2). `concordance` is the
    trace `/plan` stored in `day_rewrite`, read back by the caller through
    `day_rewrite.load_latest` (`_read_day_rewrite_concordance`,
    BRIEF-0081-b) — never a fresh `concord()` run. Persons and places come
    from `_named_refs`: matched and cast mentions alike (TICKET-0093, J3a)."""
    npcs, locations = _named_refs(concordance, db)

    role_hints = tuple(sorted({
        um.mention.role_hint or um.mention.surface_form
        for um in concordance.unmatched
        if um.mention.category in ("person", "place")
    }))

    character_entity = db.get(Entity, character.id)
    character_name = character_entity.name if character_entity is not None else character.id

    steps = tuple(
        StepFact(
            objective=o.objective,
            band=o.band,
            dice=o.verdict.dice if o.verdict is not None else None,
            modifier=o.verdict.modifier if o.verdict is not None else None,
            total=o.verdict.total if o.verdict is not None else None,
            blocked_detail=o.blocked_note or (
                " ; ".join(player_detail_fr(v, character.id, db) for v in o.requirement_verdicts if not v.met)
                if o.band == BLOCKED_BAND else None
            ),
        )
        for o in outcomes
    )

    authorised_names = frozenset({r.name for r in npcs} | {r.name for r in locations} | {character_name})

    return FactSheet(
        world_id=character.world_id,
        day_number=batch.day_number,
        character_name=character_name,
        steps=steps,
        npcs=tuple(npcs),
        locations=tuple(locations),
        role_hints=role_hints,
        authorised_names=authorised_names,
    )


def fact_sheet_dict(fact_sheet: FactSheet) -> dict:
    """JSON-serializable projection (for the `pass_play.history` append —
    `writes.pipeline.write_pass_play_resolution`)."""
    return {
        "world_id": fact_sheet.world_id,
        "day_number": fact_sheet.day_number,
        "character_name": fact_sheet.character_name,
        "steps": [
            {
                "objective": s.objective, "band": s.band,
                "dice": list(s.dice) if s.dice is not None else None,
                "modifier": s.modifier, "total": s.total,
                "blocked_detail": s.blocked_detail,
            }
            for s in fact_sheet.steps
        ],
        "npcs": [{"id": r.entity_id, "name": r.name} for r in fact_sheet.npcs],
        "locations": [{"id": r.entity_id, "name": r.name} for r in fact_sheet.locations],
        "role_hints": list(fact_sheet.role_hints),
        "authorised_names": sorted(fact_sheet.authorised_names),
        "appearances": [{"name": name, "text": text} for name, text in fact_sheet.appearances],
        "habits": [{"id": ref.entity_id, "name": ref.name, "text": text} for ref, text in fact_sheet.habits],
    }

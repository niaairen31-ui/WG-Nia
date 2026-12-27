"""The desk's agent: it reads one comment as a chain of closed choices, then has the corrections written, as proposals only (TICKET-0133, C1, E1′, O1).

`run_comment` writes the journal alone -- never the world's database. Each
choice is kept as a `desk_decision`; under `CONFIDENCE_FLOOR` the step is
put to the creator (`status='question'`) and the run stops. Her answer is
one more decision, and the run starts again from the first step, reading
the kept ones instead of asking them twice. The chain:

    sorte -> hors_liste: a « Suivi » card, and nothing else
          -> action_impossible: the commented passage, or which one; its step
             is proposed blocked, for « Rejouer », and a card asks the rule
          -> passage: the commented passage, or which one; then `suite`,
             whether the comment also holds something lasting, which goes
             through its own kind's steps before the rewrite
          -> fait_*: fiche, then fait (and facette when there is none to pick)
          -> horaire: fiche, moment, lieu (and lieux, ticked by the creator)
          -> renommer: fiche
          -> relation: qui, envers, sentiment, force
          -> personnage_creer: personne, when the day has unnamed people
          -> personnage_rattacher: personne, fiche
    then, when a passage is commented and the kind changes the world:
    recit -- « le passage devient-il faux ? » -- and a rewrite proposed on
    « oui », or on a doubt (the creator refuses it in one click).

The character draft comes from `draft_character`, injected by the cockpit
(`lore_write_apply`'s `create_entity` precedent).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional

from sqlmodel import Session, select

from . import desk_questions as dq
from . import desk_schedule as ds
from . import desk_writer, prompt_load
from .decision_client import Question, decide
from .desk_day import DeskDay, entity_candidates, facet_candidates, fact_candidates, germ_place
from .desk_kinds import CONFIDENCE_FLOOR, INTENSITY_LABELS_FR, KIND_BY_KEY, OUT_OF_LIST, OUT_OF_LIST_LABEL
from .facets import FACETS
from .llm_parse import LlmParseError
from .models import Entity, Fact
from .models.journal import DeskComment, DeskDecision, DeskOption, DeskProposal
from .prose_render import fact_text
from .schedule_text import slots_text, when_fr
from .writes import journal as _journal

DECISION_USAGE = "desk_decision"
WORLD_VALUE = "monde"
FEELING_TYPES = ("character", "faction")
NO_FICHE = ("Je ne sais pas de quelle fiche tu parles. Écris son nom exact dans un nouveau commentaire.")
NO_FACT = "Aucun fait de « {name} » ne correspond : il n'y a rien à retirer."
NO_PERSON = "Je ne sais pas de quelle personne de la journée tu parles."
NO_STEP = "Cette journée n'a pas d'étape à bloquer. Commente le passage qui raconte l'action, ou repars de la déclaration."
ALREADY_BLOCKED = "Cette action est déjà bloquée dans la journée. Pour changer le texte, demande de réécrire le passage."
NO_PLACE = "Ce monde n'a encore aucun lieu où placer quelqu'un."
SAME_NAME = "La fiche s'appelle déjà « {name} » : ce n'est pas un nouveau nom. Dis autrement ce que tu veux changer."
SAME_SCHEDULE = "L'horaire de « {name} » dit déjà cela."
NAME_TAKEN = "Une fiche active s'appelle déjà « {name} »."

DraftCharacter = Callable[[str], dict]


class DeskStop(Exception):
    """The comment cannot become a proposal; the message is shown."""


class _Asked(Exception):
    """The creator must answer a step first."""


@dataclass(frozen=True)
class _Picked:
    key: str
    value: str
    label: str


class _Run:
    def __init__(self, db: Session, jdb: Session, comment: DeskComment, day: DeskDay,
                 draft_character: DraftCharacter) -> None:
        self.db, self.jdb, self.comment, self.day = db, jdb, comment, day
        self.draft_character = draft_character
        self.spec = prompt_load.load(db, DECISION_USAGE)
        self.kept = {d.step: d for d in jdb.exec(
            select(DeskDecision).where(DeskDecision.comment_id == comment.id)).all()}
        self.understood: dict[str, str] = {}
        self.passage = comment.passage_text
        self.narrative = "\n\n".join(day.passages)

    # --- one step -------------------------------------------------------------

    def step(self, name: str, question: Question, values: Optional[dict[str, dq.Candidate]] = None,
             *, ask: bool = True, offer: Optional[list[_Picked]] = None) -> _Picked:
        """The step's answer: kept, decided by the model, or asked. The model
        answering `UNSAID` is asked too; `offer` is what she is shown then,
        in place of the model's own options."""
        row = self.kept.get(name)
        if row is not None:
            if row.key is None:
                raise _Asked()
            picked = _Picked(row.key, row.value or row.key, row.label or "")
        else:
            picked = self._decide(name, question, values or {}, ask, offer)
        self.understood[name] = picked.label
        return picked

    def _decide(self, name: str, question: Question, values: dict[str, dq.Candidate], ask: bool,
                offer: Optional[list[_Picked]]) -> _Picked:
        state = dq.state(self.comment.body, self.passage, day=self.narrative, understood=self.understood)
        got = decide(question, state, model=self.spec.model, system_prompt=self.spec.system_prompt,
                     user_template=self.spec.user_template)
        described = {o.key: o.description for o in question.options}

        def picked(key: str) -> _Picked:
            candidate = values.get(key)
            if candidate is not None:
                return _Picked(key, candidate.value, described[key])
            if key == OUT_OF_LIST:
                return _Picked(key, key, OUT_OF_LIST_LABEL)
            kind = KIND_BY_KEY.get(key)
            return _Picked(key, key, kind.label if kind is not None else described[key])

        asked = ask and (got.confidence < CONFIDENCE_FLOOR or got.choice == dq.UNSAID)
        choice = picked(got.choice)
        row = _journal.write_decision(
            self.jdb, comment_id=self.comment.id, step=name, question=dq.ASKED_FR.get(name, question.instructions),
            key=None if asked else choice.key, value=None if asked else choice.value,
            label=None if asked else choice.label, confidence=got.confidence,
            decided_by=None if asked else "modele", model=self.spec.model)
        if asked:
            shown = offer if offer is not None else [picked(k) for k in got.ranked if k != dq.UNSAID]
            _journal.write_options(self.jdb, row, [(p.key, p.value, p.label) for p in shown])
            raise _Asked()
        self.kept[name] = row
        return choice

    def put(self, name: str, offer: list[_Picked]) -> None:
        """A step no model may answer: it is hers, and the run stops."""
        row = _journal.write_decision(self.jdb, comment_id=self.comment.id, step=name, question=dq.ASKED_FR[name],
                                      key=None, value=None, label=None, confidence=None, decided_by=None, model=None)
        _journal.write_options(self.jdb, row, [(p.key, p.value, p.label) for p in offer])
        raise _Asked()

    def ticked(self, name: str) -> list[str]:
        """The values she ticked for a step of `MANY_STEPS`, once answered."""
        row = self.kept[name]
        if row.key is None:
            raise _Asked()
        self.understood[name] = row.label or ""
        return list(self.jdb.exec(select(DeskOption.value).where(
            DeskOption.decision_id == row.id, DeskOption.chosen == True).order_by(DeskOption.rank)).all())  # noqa: E712

    def entity(self, name: str, *, types: Optional[tuple[str, ...]] = None, exclude: tuple[str, ...] = (),
               asking: Optional[str] = None, world: bool = False) -> _Picked:
        kwargs = {"types": types} if types else {}
        candidates = entity_candidates(self.db, self.day, self.comment.body, self.passage, exclude=exclude, **kwargs)
        if world:
            candidates.append(dq.Candidate(WORLD_VALUE, "Le monde en général, aucune fiche précise"))
        if not candidates:
            raise DeskStop(NO_FICHE)
        coded = dq.entity_question(candidates, **({"asking": asking} if asking else {}))
        picked = self.step(name, coded.question, coded.values)
        if picked.key == dq.NONE_KEY:
            raise DeskStop(NO_FICHE)
        return picked

    def name_of(self, entity_id: str) -> str:
        return self.db.get(Entity, entity_id).name

    def propose(self, kind: str, title: str, payload: dict, **texts) -> DeskProposal:
        return _journal.write_proposal(
            self.jdb, world_ref=self.day.world_id, batch_ref=self.day.batch_id, kind=kind, title=title,
            payload=payload, comment_id=self.comment.id, **texts)

    # --- the kinds ------------------------------------------------------------

    def _passage_number(self) -> int:
        """The commented passage, or the one the whole-day comment is about."""
        if self.comment.passage_number is not None:
            return self.comment.passage_number
        coded = dq.passage_question(list(self.day.passages))
        picked = self.step("passage", coded.question, coded.values)
        if picked.key == dq.NONE_KEY:
            raise DeskStop("Je ne sais pas de quel passage tu parles. Commente le passage lui-même.")
        return int(picked.value)

    def passage_kind(self) -> None:
        """D1 (TICKET-0137): a comment on the text may also say something
        lasting. That correction is worked out first, so that a question
        comes before any proposal; when it fails, the rewrite is proposed all
        the same and the reason shown."""
        number = self._passage_number()
        also = self.step("suite", dq.also_question(bool(self.day.germs))).key
        correction, stopped = "", None
        if also != dq.NONE_KEY:
            try:
                correction = self.lasting(also)
            except (DeskStop, LlmParseError) as exc:
                stopped = exc
        self.rewrite(number, correction)
        if stopped is not None:
            raise stopped

    def lasting(self, kind: str) -> str:
        """The correction of the world's fiches, in words for the rewrite."""
        return {
            "fait_modifier": self.fact_change, "fait_ajouter": self.fact_add, "fait_retirer": self.fact_remove,
            "horaire": self.schedule, "renommer": self.rename, "relation": self.relation,
            "personnage_creer": self.character_new, "personnage_rattacher": self.character_attach,
        }[kind]()

    def impossible(self) -> str:
        """B1 (TICKET-0134): the step is proposed blocked, with her reason;
        « Rejouer » makes it so. The missing rule goes to « Suivi »."""
        number = self._passage_number()
        position = self.day.step_of(number)
        if position is None:
            raise DeskStop(NO_STEP)
        if self.day.is_blocked(position):
            raise DeskStop(ALREADY_BLOCKED)
        action, passage = self.day.steps[position], self.day.passage(number)
        rule = desk_writer.write_rule(self.db, self.day.world_id, comment=self.comment.body, action=action, passage=passage)
        self.propose("action_impossible", f"Étape {position + 1} : impossible",
                     {"position": position, "reason": rule["raison"]}, before_text=action,
                     after_text=f"Impossible : {rule['raison']}.", passage_number=number,
                     note="Prend effet quand tu rejoues la journée.")
        _journal.write_card(self.jdb, comment=self.comment, nature="regle_manquante", understood=rule["compris"],
                            reason=rule["raison"], imagined_kind=rule["regle"])
        return ""

    def rewrite(self, number: int, correction: str) -> None:
        before = self.day.passage(number)
        if before is None:
            raise DeskStop("Ce passage n'existe plus.")
        after = desk_writer.write_passage(self.db, self.day.world_id, passage=before, comment=self.comment.body,
                                          correction=correction)
        fresh = desk_writer.new_names(after, before, self.comment.body, correction, self.narrative)
        self.propose("passage", f"Passage {number} réécrit", {"number": number, "text": after}, before_text=before,
                     after_text=after, passage_number=number,
                     note="Nom qui n'était pas dans le récit : " + ", ".join(fresh) if fresh else None)

    def _fact(self, entity_id: str) -> Optional[str]:
        """The fact the comment is about, or None."""
        candidates = fact_candidates(self.db, entity_id)
        if len(candidates) > dq.MAX_CANDIDATES:
            facet = self._facet({self.db.get(Fact, c.value).facet for c in candidates})
            candidates = fact_candidates(self.db, entity_id, facet)
        if not candidates:
            return None
        coded = dq.fact_question(candidates)
        picked = self.step("fait", coded.question, coded.values)
        return None if picked.key == dq.NONE_KEY else picked.value

    def _facet(self, present: Optional[set[str]] = None) -> str:
        coded = dq.facet_question(facet_candidates(present))
        picked = self.step("facette", coded.question, coded.values)
        if picked.key == dq.NONE_KEY:
            raise DeskStop("Je ne sais pas ranger cette information sur la fiche.")
        return picked.value

    def fact_change(self) -> str:
        entity_id = self.entity("fiche").value
        fact_id = self._fact(entity_id)
        return self._rewrite_fact(entity_id, fact_id) if fact_id else self._add_fact(entity_id)

    def fact_add(self) -> str:
        picked = self.entity("fiche", world=True)
        if picked.value != WORLD_VALUE:
            return self._add_fact(picked.value)
        after = self._write_fact(self.day.world_name, "Information connue de tous", None)
        self.propose("fait_ajouter", f"Fait connu de tous dans {self.day.world_name}",
                     {"entity_id": None, "facet": "information", "content": after}, after_text=after)
        return after

    def _write_fact(self, entity: str, facet: str, before: Optional[str]) -> str:
        return desk_writer.write_fact(self.db, self.day.world_id, entity=entity, facet=facet, before=before,
                                      comment=self.comment.body, passage=self.passage or self.narrative)

    def _rewrite_fact(self, entity_id: str, fact_id: str) -> str:
        fact, name = self.db.get(Fact, fact_id), self.name_of(entity_id)
        label, before = FACETS[fact.facet].label, fact_text(self.db, fact)
        after = self._write_fact(name, label, before)
        self.propose("fait_modifier", f"{name} — {label}", {"fact_id": fact_id, "content": after},
                     before_text=before, after_text=after)
        return f"{name}, {label} : {after}"

    def _add_fact(self, entity_id: str) -> str:
        facet = self._facet()
        spec, name = FACETS[facet], self.name_of(entity_id)
        if spec.granularity == "bloc":
            held = fact_candidates(self.db, entity_id, facet)
            if held:
                return self._rewrite_fact(entity_id, held[0].value)
        after = self._write_fact(name, spec.label, None)
        self.propose("fait_ajouter", f"{name} — {spec.label}",
                     {"entity_id": entity_id, "facet": facet, "content": after}, after_text=after)
        return f"{name}, {spec.label} : {after}"

    def fact_remove(self) -> str:
        entity_id = self.entity("fiche").value
        name, fact_id = self.name_of(entity_id), self._fact(entity_id)
        if fact_id is None:
            raise DeskStop(NO_FACT.format(name=name))
        fact = self.db.get(Fact, fact_id)
        before = fact_text(self.db, fact)
        self.propose("fait_retirer", f"{name} — {FACETS[fact.facet].label}", {"fact_id": fact_id}, before_text=before)
        return f"{name} : « {before} » n'est plus vrai"

    def rename(self) -> str:
        entity_id = self.entity("fiche").value
        before = self.name_of(entity_id)
        after = desk_writer.write_name(self.db, self.day.world_id, entity=before, comment=self.comment.body)
        if after == before:
            raise DeskStop(SAME_NAME.format(name=before))
        if name_taken(self.db, self.day.world_id, after, entity_id):
            raise DeskStop(NAME_TAKEN.format(name=after))
        self.propose("renommer", f"{before} devient {after}", {"entity_id": entity_id, "name": after},
                     before_text=before, after_text=after)
        return f"{before} s'appelle {after}"

    def schedule(self) -> str:
        """A1 (TICKET-0137): the moment, the place or places, the occupation."""
        npc_id = self.entity("fiche", types=("character",), exclude=ds.player_ids(self.db, self.day.world_id),
                             asking="De quel personnage change-t-on l'horaire ?").value
        phases = ds.phases_of(self.step("moment", dq.moment_question()).key)
        place_ids = self._places()
        name, before = self.name_of(npc_id), slots_text(self.db, npc_id, phases)
        occupation = desk_writer.write_occupation(
            self.db, self.day.world_id, entity=name, when=when_fr(phases), before=before, comment=self.comment.body,
            passage=self.passage or self.narrative)
        after = ds.proposed_text(self.db, npc_id, phases, place_ids, occupation)
        if after == before:
            raise DeskStop(SAME_SCHEDULE.format(name=name))
        self.propose("horaire", f"{name} — Horaire, {when_fr(phases)}",
                     {"entity_id": npc_id, "phases": list(phases), "location_ids": place_ids, "occupation": occupation},
                     before_text=before, after_text=after)
        return f"Horaire de {name}. {after}"

    def _places(self) -> list[str]:
        """B2: a place the comment names, else hers to say -- one place, or
        several when the person has no fixed place then."""
        places = ds.world_places(self.db, self.day.world_id)
        if not places:
            raise DeskStop(NO_PLACE)
        named = ds.named_places(self.db, self.day, places, self.comment.body)
        likely = [_Picked(f"l{n}", c.value, c.label) for n, c in enumerate(
            ds.likely_places(self.db, self.day, places, self.comment.body, self.passage), start=1)]
        free = _Picked(dq.NO_FIXED_PLACE, dq.NO_FIXED_PLACE, dq.NO_FIXED_PLACE_FR)
        offer = [*likely[:2], free, *likely[2:]]  # the page shows three, then all
        if not named and "lieu" not in self.kept:
            self.put("lieu", offer)
        coded = dq.place_question(named or places[:1])  # only read when `lieu` is not kept
        picked = self.step("lieu", coded.question, coded.values, offer=offer)
        if picked.key != dq.NO_FIXED_PLACE:
            return [picked.value]
        if self.kept["lieu"].decided_by == "modele" and len(named) > 1:
            return [c.value for c in named]
        if "lieux" not in self.kept:
            first = {p.value for p in likely}
            self.put("lieux", likely + [_Picked(f"m{n}", c.value, c.label) for n, c in enumerate(places, start=1)
                                        if c.value not in first])
        return self.ticked("lieux")

    def relation(self) -> str:
        who = self.entity("qui", types=FEELING_TYPES, asking="Qui ressent quelque chose ?").value
        toward = self.entity("envers", types=FEELING_TYPES, exclude=(who,), asking="Envers qui ?").value
        feeling = self.step("sentiment", dq.relation_question())
        force = self.step("force", dq.intensity_question())
        value, label = INTENSITY_LABELS_FR[force.key]
        after = f"{feeling.label}, {label.lower()}"
        self.propose("relation", f"{self.name_of(who)} envers {self.name_of(toward)}",
                     {"entity_a_id": who, "entity_b_id": toward, "type": feeling.key, "intensity": value},
                     after_text=after)
        return f"{self.name_of(who)} envers {self.name_of(toward)} : {after}"

    def character_new(self) -> str:
        """A fiche for one of the day's unnamed people when the comment is
        about one -- his germ is then closed with it -- or for someone new."""
        mutation_id = self._person() if self.day.germs else None
        brief = f"Nouveau personnage : {self.comment.body}\nDans le récit : « {self.passage or self.narrative} »"
        propose_character(
            self.jdb, self.day, self.draft_character(brief), comment_id=self.comment.id, mutation_id=mutation_id,
            location_id=germ_place(self.db, mutation_id) or self.day.location_id)
        return ""

    def _person(self) -> Optional[str]:
        coded = dq.germ_question([dq.Candidate(mid, name) for mid, name in self.day.germs])
        picked = self.step("personne", coded.question, coded.values)
        return None if picked.key == dq.NONE_KEY else picked.value

    def character_attach(self) -> str:
        mutation_id = self._person()
        if mutation_id is None:
            raise DeskStop(NO_PERSON)
        target = self.entity("fiche", types=("character",), exclude=(self.day.character_id,),
                             asking="Quelle fiche existante est cette personne ?").value
        name, germ = self.name_of(target), dict(self.day.germs)[mutation_id]
        self.propose("personnage_rattacher", f"« {germ} » est {name}",
                     {"mutation_id": mutation_id, "entity_id": target}, before_text=germ, after_text=name)
        return f"« {germ} » est {name}"

    # --- the chain ------------------------------------------------------------

    def run(self) -> None:
        kind = self.step("sorte", dq.kind_question(bool(self.day.germs))).key
        if kind == OUT_OF_LIST:
            card = desk_writer.write_card_text(self.db, self.day.world_id, comment=self.comment.body,
                                               passage=self.passage or self.narrative)
            _journal.write_card(self.jdb, comment=self.comment, nature="nouvelle_sorte", understood=card["compris"],
                                reason=card["pourquoi"], imagined_kind=card["sorte"])
            return
        if kind == "passage":
            self.passage_kind()
            return
        correction = self.impossible() if kind == "action_impossible" else self.lasting(kind)
        if not correction or self.comment.passage_number is None:
            return
        self.understood["correction"] = correction
        stale = self.step("recit", dq.narrative_question(), ask=False).key == dq.YES
        if stale or (self.kept["recit"].confidence or 0.0) < CONFIDENCE_FLOOR:
            self.rewrite(self.comment.passage_number, correction)


def name_taken(db: Session, world_id: str, name: str, entity_id: Optional[str] = None) -> bool:
    """An active entity of the world, other than `entity_id`, has this name."""
    folded = name.strip().casefold()
    return any(e.id != entity_id and e.name.strip().casefold() == folded for e in db.exec(
        select(Entity).where(Entity.world_id == world_id, Entity.status == "active")).all())


def character_summary(draft: dict) -> str:
    """The drafted fiche in a few lines, for the proposal."""
    facets, goals = draft.get("facets") or {}, (draft["public"].get("goals") or {})
    lines = [facets.get("description"), facets.get("physique"), " ".join(facets.get("histoire") or []),
             f"But : {goals['long']}" if goals.get("long") else None]
    return "\n".join(line.strip() for line in lines if isinstance(line, str) and line.strip()) or "(fiche sans texte)"


def propose_character(jdb: Session, day: DeskDay, answer: dict, *, comment_id: Optional[str] = None,
                      mutation_id: Optional[str] = None, location_id: Optional[str] = None) -> DeskProposal:
    """The proposal of a drafted character (`{"ok", "draft", "error"}`),
    from a comment or from one of the day's germs."""
    if not answer.get("ok"):
        raise DeskStop(f"La fiche n'a pas pu être écrite : {answer.get('error')}")
    draft = answer["draft"]
    name = (draft["public"].get("name") or "").strip()
    if not name:
        raise DeskStop("La fiche n'a pas pu être écrite : elle n'a pas de nom.")
    return _journal.write_proposal(
        jdb, world_ref=day.world_id, batch_ref=day.batch_id, kind="personnage_creer", title=f"Nouvelle fiche : {name}",
        payload={"draft": draft, "mutation_id": mutation_id, "location_id": location_id}, comment_id=comment_id,
        after_text=character_summary(draft))


def run_comment(db: Session, jdb: Session, comment: DeskComment, day: DeskDay, draft_character: DraftCharacter) -> None:
    """Read the comment as far as it goes and set its status; commits the
    journal. A proposal already made is kept when a later step fails."""
    from .decision_client import DecisionError
    from .ollama_client import OllamaError

    try:
        _Run(db, jdb, comment, day, draft_character).run()
        _journal.set_comment_status(jdb, comment, "ready")
    except _Asked:
        _journal.set_comment_status(jdb, comment, "question")
    except DeskStop as exc:
        _journal.set_comment_status(jdb, comment, "failed", str(exc))
    except OllamaError as exc:
        _journal.set_comment_status(jdb, comment, "failed", f"Le modèle local n'a pas répondu : {exc}")
    except (DecisionError, LlmParseError) as exc:
        _journal.set_comment_status(jdb, comment, "failed", f"Réponse illisible du modèle ({exc}). Relance.")
    jdb.commit()

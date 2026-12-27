"""The desk journal's tables (TICKET-0133, J1; TICKET-0134): comments, the decisions they took, the proposals they gave, the « Suivi » cards, a day's versions and the effects she withdrew -- in a file of their own beside the sandbox, never in the world's database.

Their metadata is `JOURNAL_METADATA`, not `SQLModel.metadata`: no boot
guard, cascade or `create_all` of the world's database sees them, and
`models/__init__.py` does not re-export them. No foreign key leaves the
file: a world, a day, an entity is named by a plain `*_ref` id, beside the
words that keep the row readable once that id is gone. Declared in
`desk-journal-schema.md`.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from sqlalchemy import JSON, CheckConstraint, Column, Index, MetaData, text
from sqlalchemy.orm import registry
from sqlmodel import Field, SQLModel

from .canon import _created_ts, _uuid

JOURNAL_SCHEMA_VERSION = "j3"
JOURNAL_METADATA = MetaData()

COMMENT_STATUSES: tuple[str, ...] = ("thinking", "question", "ready", "failed")
DECIDED_BY: tuple[str, ...] = ("modele", "nia")
PROPOSAL_KINDS: tuple[str, ...] = (
    "passage", "fait_modifier", "fait_ajouter", "fait_retirer", "horaire", "renommer", "relation",
    "personnage_creer", "personnage_rattacher", "action_impossible",
)
RUN_MODES: tuple[str, ...] = ("initiale", "garder", "refaire")
PROPOSAL_STATUSES: tuple[str, ...] = ("proposed", "applying", "accepted", "refused")
CARD_NATURES: tuple[str, ...] = ("nouvelle_sorte", "regle_manquante")
CARD_STATUSES: tuple[str, ...] = ("ouverte", "acceptee", "refusee")


class JournalBase(SQLModel, registry=registry(metadata=JOURNAL_METADATA)):
    """The journal's own declarative base."""

    metadata = JOURNAL_METADATA


class JournalMeta(JournalBase, table=True):
    """One row: the journal's schema version."""

    __tablename__ = "journal_meta"

    id: int = Field(default=1, primary_key=True)
    version: str
    created_at: datetime = _created_ts()


class DeskComment(JournalBase, table=True):
    """One comment of the creator on a passage, or on the whole day."""

    __tablename__ = "desk_comment"
    __table_args__ = (
        CheckConstraint("status IN ('thinking','question','ready','failed')", name="ck_desk_comment_status"),
        Index("idx_desk_comment_batch", "batch_ref", "created_at"),
    )

    id: str = Field(default_factory=_uuid, primary_key=True)
    world_ref: str
    world_name: str
    character_ref: str
    character_name: str
    batch_ref: str
    generation: int = Field(default=1, sa_column_kwargs={"server_default": text("1")})  # the version commented
    day_number: int
    passage_number: Optional[int] = None   # NULL: the whole day
    passage_text: Optional[str] = None     # as she read it, corrections included
    body: str
    status: str = Field(default="thinking", sa_column_kwargs={"server_default": text("'thinking'")})
    error: Optional[str] = None
    created_at: datetime = _created_ts()


class DeskDecision(JournalBase, table=True):
    """One step the desk decided for a comment; `key` NULL while the creator is asked."""

    __tablename__ = "desk_decision"
    __table_args__ = (
        CheckConstraint("decided_by IS NULL OR decided_by IN ('modele','nia')", name="ck_desk_decision_by"),
        Index("idx_desk_decision_step", "comment_id", "step", unique=True),
    )

    id: str = Field(default_factory=_uuid, primary_key=True)
    comment_id: str = Field(foreign_key="desk_comment.id", nullable=False)
    step: str
    question: str
    key: Optional[str] = None
    value: Optional[str] = None
    label: Optional[str] = None
    confidence: Optional[float] = None
    decided_by: Optional[str] = None
    model: Optional[str] = None
    created_at: datetime = _created_ts()


class DeskOption(JournalBase, table=True):
    """One answer offered to the creator, the likeliest first."""

    __tablename__ = "desk_option"
    __table_args__ = (Index("idx_desk_option_rank", "decision_id", "rank", unique=True),)

    id: str = Field(default_factory=_uuid, primary_key=True)
    decision_id: str = Field(foreign_key="desk_decision.id", nullable=False)
    rank: int
    key: str
    value: str
    label: str
    # TICKET-0137: ticked by the creator, for a step that takes several.
    chosen: bool = Field(default=False, sa_column_kwargs={"server_default": text("0")})


class DeskProposal(JournalBase, table=True):
    """One correction the desk proposes; applied only on « Accepter »."""

    __tablename__ = "desk_proposal"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('passage','fait_modifier','fait_ajouter','fait_retirer','horaire','renommer','relation',"
            "'personnage_creer','personnage_rattacher','action_impossible')", name="ck_desk_proposal_kind"),
        CheckConstraint("status IN ('proposed','applying','accepted','refused')", name="ck_desk_proposal_status"),
        Index("idx_desk_proposal_batch", "batch_ref", "created_at"),
    )

    id: str = Field(default_factory=_uuid, primary_key=True)
    comment_id: Optional[str] = Field(default=None, foreign_key="desk_comment.id")  # NULL: from a day's germ
    world_ref: str
    batch_ref: str
    generation: int = Field(default=1, sa_column_kwargs={"server_default": text("1")})
    replay_of: Optional[str] = Field(default=None, foreign_key="desk_proposal.id")  # the one this replay carried over
    kind: str
    title: str
    before_text: Optional[str] = None
    after_text: Optional[str] = None
    note: Optional[str] = None
    passage_number: Optional[int] = None
    payload: Any = Field(sa_column=Column(JSON, nullable=False))  # what « Accepter » runs; never displayed
    status: str = Field(default="proposed", sa_column_kwargs={"server_default": text("'proposed'")})
    error: Optional[str] = None
    result_ref: Optional[str] = None
    created_at: datetime = _created_ts()
    decided_at: Optional[datetime] = None


class DeskCard(JournalBase, table=True):
    """One request outside the closed list, kept for « Suivi »."""

    __tablename__ = "desk_card"
    __table_args__ = (
        CheckConstraint("nature IN ('nouvelle_sorte','regle_manquante')", name="ck_desk_card_nature"),
        CheckConstraint("status IN ('ouverte','acceptee','refusee')", name="ck_desk_card_status"),
        Index("idx_desk_card_status", "status", "created_at"),
    )

    id: str = Field(default_factory=_uuid, primary_key=True)
    comment_id: Optional[str] = Field(default=None, foreign_key="desk_comment.id")
    nature: str
    world_name: str
    character_name: str
    day_number: int
    passage_text: Optional[str] = None
    request: str
    understood: str
    reason: str
    imagined_kind: str
    status: str = Field(default="ouverte", sa_column_kwargs={"server_default": text("'ouverte'")})
    ticket_text: Optional[str] = None
    created_at: datetime = _created_ts()
    decided_at: Optional[datetime] = None


class DeskRun(JournalBase, table=True):
    """One version of a day (TICKET-0134). A day never replayed has none and
    reads as generation 1; the first replay writes that one, then its own."""

    __tablename__ = "desk_run"
    __table_args__ = (
        CheckConstraint("mode IN ('initiale','garder','refaire')", name="ck_desk_run_mode"),
        Index("idx_desk_run_generation", "batch_ref", "generation", unique=True),
    )

    id: str = Field(default_factory=_uuid, primary_key=True)
    world_ref: str
    batch_ref: str
    generation: int
    mode: str
    narrative: Optional[str] = None  # as she read it, corrections included; NULL while it is the current one
    directives: Any = Field(sa_column=Column(JSON, nullable=False))  # what the resolution obeys; never displayed
    created_at: datetime = _created_ts()


class DeskRemoval(JournalBase, table=True):
    """One effect of the day the creator withdrew: the replay rejects it."""

    __tablename__ = "desk_removal"
    __table_args__ = (Index("idx_desk_removal_batch", "batch_ref", "generation"),)

    id: str = Field(default_factory=_uuid, primary_key=True)
    batch_ref: str
    generation: int
    replay_of: Optional[str] = Field(default=None, foreign_key="desk_removal.id")
    mutation_ref: str
    mutation_type: str
    label: str
    detail: Optional[str] = None
    payload: Any = Field(sa_column=Column(JSON, nullable=False))  # what recognises it again; never displayed
    created_at: datetime = _created_ts()

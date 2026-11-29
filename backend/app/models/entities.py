"""The 7 Nuclear PostgreSQL Tables of `left_fluent_db` (SQLAlchemy 2.0 Async ORM)."""

from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, JSONBCompat, utc_now


class User(Base):
    """Table 1: `users` — Account identity, native language, and daily goal."""

    __tablename__ = "users"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    native_lang: Mapped[str] = mapped_column(
        String(10), default="es", server_default="es", nullable=False
    )
    daily_goal_minutes: Mapped[int] = mapped_column(
        Integer, default=10, server_default="10", nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now(), nullable=False
    )

    skill_vector: Mapped["SkillVector"] = relationship(
        "SkillVector",
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan",
    )
    srs_items: Mapped[list["SRSItem"]] = relationship(
        "SRSItem", back_populates="user", cascade="all, delete-orphan"
    )
    errors: Mapped[list["ErrorLedger"]] = relationship(
        "ErrorLedger", back_populates="user", cascade="all, delete-orphan"
    )
    writing_submissions: Mapped[list["WritingSubmission"]] = relationship(
        "WritingSubmission", back_populates="user", cascade="all, delete-orphan"
    )
    session_logs: Mapped[list["SessionLog"]] = relationship(
        "SessionLog", back_populates="user", cascade="all, delete-orphan"
    )


class SkillVector(Base):
    """Table 2: `skill_vectors` — 0..1000 5-axis psychometric profile + CEFR level."""

    __tablename__ = "skill_vectors"
    __table_args__ = (
        CheckConstraint("listening >= 0 AND listening <= 1000", name="listening_range"),
        CheckConstraint("speaking >= 0 AND speaking <= 1000", name="speaking_range"),
        CheckConstraint("writing >= 0 AND writing <= 1000", name="writing_range"),
        CheckConstraint("grammar >= 0 AND grammar <= 1000", name="grammar_range"),
        CheckConstraint(
            "lexical_range >= 0 AND lexical_range <= 1000", name="lexical_range_bounds"
        ),
        CheckConstraint(
            "cefr_level IN ('A1','A2','B1','B2','C1','C2')", name="valid_cefr_level"
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    listening: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    speaking: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    writing: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    grammar: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    lexical_range: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    cefr_level: Mapped[str] = mapped_column(
        String(2), default="A1", server_default="A1", nullable=False
    )
    weekly_history: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONBCompat, default=list, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        server_default=func.now(),
        nullable=False,
    )

    user: Mapped["User"] = relationship("User", back_populates="skill_vector")


class CurriculumNode(Base):
    """Table 3: `curriculum_nodes` — Pre-generated strict JSON nodes (0 ms runtime load)."""

    __tablename__ = "curriculum_nodes"
    __table_args__ = (
        CheckConstraint(
            "cefr_level IN ('A1','A2','B1','B2','C1','C2')",
            name="curriculum_cefr_valid",
        ),
        CheckConstraint(
            "skill_focus IN ('listening','speaking','writing','grammar','lexical_range')",
            name="curriculum_skill_valid",
        ),
        Index(
            "ix_curriculum_nodes_cefr_skill_order",
            "cefr_level",
            "skill_focus",
            "order_index",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    node_slug: Mapped[str] = mapped_column(String(120), unique=True, index=True, nullable=False)
    cefr_level: Mapped[str] = mapped_column(String(2), index=True, nullable=False)
    skill_focus: Mapped[str] = mapped_column(String(24), index=True, nullable=False)
    order_index: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    node_payload: Mapped[dict[str, Any]] = mapped_column(JSONBCompat, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now(), nullable=False
    )


class SRSItem(Base):
    """Table 4: `srs_items` — Pure FSRS parameters + Triple Mastery State Matrix."""

    __tablename__ = "srs_items"
    __table_args__ = (
        UniqueConstraint("user_id", "item_key", name="uq_srs_items_user_item_key"),
        CheckConstraint(
            "state IN ('new','learning','review','relearning')",
            name="srs_valid_state",
        ),
        Index("ix_srs_items_user_next_review", "user_id", "next_review"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    curriculum_node_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("curriculum_nodes.id", ondelete="SET NULL"),
        nullable=True,
    )
    item_key: Mapped[str] = mapped_column(String(160), nullable=False)
    item_data: Mapped[dict[str, Any]] = mapped_column(JSONBCompat, nullable=False)

    # FSRS Mathematical State
    stability: Mapped[float] = mapped_column(Float, default=0.0, server_default="0", nullable=False)
    difficulty: Mapped[float] = mapped_column(
        Float, default=0.0, server_default="0", nullable=False
    )
    elapsed_days: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    scheduled_days: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    reps: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    lapses: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    state: Mapped[str] = mapped_column(
        String(16), default="new", server_default="new", nullable=False
    )
    last_review: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    next_review: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now(), nullable=False
    )

    # Triple Mastery Matrix (Passive -> Written -> Live Spoken)
    passive_recognized: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false", nullable=False
    )
    passive_recognized_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    written_verified: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false", nullable=False
    )
    written_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    spoken_verified: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false", nullable=False
    )
    spoken_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    user: Mapped["User"] = relationship("User", back_populates="srs_items")


class ErrorLedger(Base):
    """Table 5: `error_ledger` — Persistent ledger of real spoken and written errors."""

    __tablename__ = "error_ledger"
    __table_args__ = (
        CheckConstraint("modality IN ('speaking','writing')", name="error_valid_modality"),
        CheckConstraint("occurrences >= 1", name="error_positive_occurrences"),
        Index("ix_error_ledger_user_resolved_occ", "user_id", "resolved", "occurrences"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    modality: Mapped[str] = mapped_column(String(16), nullable=False)
    raw_input: Mapped[str] = mapped_column(Text, nullable=False)
    corrected_form: Mapped[str] = mapped_column(Text, nullable=False)
    grammar_rule_tag: Mapped[str] = mapped_column(String(100), index=True, nullable=False)
    explanation_es: Mapped[str] = mapped_column(Text, nullable=False)
    occurrences: Mapped[int] = mapped_column(Integer, default=1, server_default="1", nullable=False)
    resolved: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false", nullable=False
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now(), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now(), nullable=False
    )

    user: Mapped["User"] = relationship("User", back_populates="errors")


class WritingSubmission(Base):
    """Table 6: `writing_submissions` — 3-layer feedback (`direct_fix`, `native_rewrite`, `c1_upgrade`) + rubric."""

    __tablename__ = "writing_submissions"
    __table_args__ = (
        CheckConstraint("cohesion >= 0 AND cohesion <= 100", name="cohesion_bounds"),
        CheckConstraint(
            "lexical_richness >= 0 AND lexical_richness <= 100",
            name="lexical_richness_bounds",
        ),
        CheckConstraint(
            "grammatical_accuracy >= 0 AND grammatical_accuracy <= 100",
            name="grammatical_accuracy_bounds",
        ),
        CheckConstraint("naturalness >= 0 AND naturalness <= 100", name="naturalness_bounds"),
        Index("ix_writing_submissions_user_created", "user_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    curriculum_node_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("curriculum_nodes.id", ondelete="SET NULL"),
        nullable=True,
    )
    prompt_text: Mapped[str] = mapped_column(Text, nullable=False)
    original_text: Mapped[str] = mapped_column(Text, nullable=False)
    evaluation_json: Mapped[dict[str, Any]] = mapped_column(JSONBCompat, nullable=False)
    cohesion: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    lexical_richness: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    grammatical_accuracy: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    naturalness: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now(), nullable=False
    )

    user: Mapped["User"] = relationship("User", back_populates="writing_submissions")


class SessionLog(Base):
    """Table 7: `session_logs` — Elastic session history & Gemini Ultra Bridge audit."""

    __tablename__ = "session_logs"
    __table_args__ = (
        CheckConstraint(
            "session_type IN ("
            "'diagnostic_cat','express_5m','standard_10m',"
            "'immersion_20m_plus','early_exit_1m','gemini_ultra_import'"
            ")",
            name="valid_session_type",
        ),
        Index("ix_session_logs_user_started", "user_id", "started_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    session_type: Mapped[str] = mapped_column(String(32), nullable=False)
    duration_seconds: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    summary_payload: Mapped[dict[str, Any]] = mapped_column(
        JSONBCompat, default=dict, nullable=False
    )
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now(), nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped["User"] = relationship("User", back_populates="session_logs")

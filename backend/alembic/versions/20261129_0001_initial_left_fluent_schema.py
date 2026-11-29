"""Initial LEFT Fluent v1.0 schema — 7 nuclear tables.

Revision ID: 20261129_0001
Revises: None
Create Date: 2026-11-29 04:28:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "20261129_0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSONBCompat = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    # 1. users
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("display_name", sa.String(length=120), nullable=False),
        sa.Column("native_lang", sa.String(length=10), server_default="es", nullable=False),
        sa.Column("daily_goal_minutes", sa.Integer(), server_default="10", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
    )
    op.create_index(op.f("ix_users_email"), "users", ["email"], unique=True)

    # 2. skill_vectors
    op.create_table(
        "skill_vectors",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("listening", sa.Integer(), server_default="0", nullable=False),
        sa.Column("speaking", sa.Integer(), server_default="0", nullable=False),
        sa.Column("writing", sa.Integer(), server_default="0", nullable=False),
        sa.Column("grammar", sa.Integer(), server_default="0", nullable=False),
        sa.Column("lexical_range", sa.Integer(), server_default="0", nullable=False),
        sa.Column("cefr_level", sa.String(length=2), server_default="A1", nullable=False),
        sa.Column("weekly_history", JSONBCompat, nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "listening >= 0 AND listening <= 1000",
            name=op.f("ck_skill_vectors_listening_range"),
        ),
        sa.CheckConstraint(
            "speaking >= 0 AND speaking <= 1000",
            name=op.f("ck_skill_vectors_speaking_range"),
        ),
        sa.CheckConstraint(
            "writing >= 0 AND writing <= 1000",
            name=op.f("ck_skill_vectors_writing_range"),
        ),
        sa.CheckConstraint(
            "grammar >= 0 AND grammar <= 1000",
            name=op.f("ck_skill_vectors_grammar_range"),
        ),
        sa.CheckConstraint(
            "lexical_range >= 0 AND lexical_range <= 1000",
            name=op.f("ck_skill_vectors_lexical_range_bounds"),
        ),
        sa.CheckConstraint(
            "cefr_level IN ('A1','A2','B1','B2','C1','C2')",
            name=op.f("ck_skill_vectors_valid_cefr_level"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_skill_vectors_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_skill_vectors")),
        sa.UniqueConstraint("user_id", name=op.f("uq_skill_vectors_user_id")),
    )

    # 3. curriculum_nodes
    op.create_table(
        "curriculum_nodes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("node_slug", sa.String(length=120), nullable=False),
        sa.Column("cefr_level", sa.String(length=2), nullable=False),
        sa.Column("skill_focus", sa.String(length=24), nullable=False),
        sa.Column("order_index", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("node_payload", JSONBCompat, nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "cefr_level IN ('A1','A2','B1','B2','C1','C2')",
            name=op.f("ck_curriculum_nodes_curriculum_cefr_valid"),
        ),
        sa.CheckConstraint(
            "skill_focus IN ('listening','speaking','writing','grammar','lexical_range')",
            name=op.f("ck_curriculum_nodes_curriculum_skill_valid"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_curriculum_nodes")),
    )
    op.create_index(
        op.f("ix_curriculum_nodes_node_slug"),
        "curriculum_nodes",
        ["node_slug"],
        unique=True,
    )
    op.create_index(
        op.f("ix_curriculum_nodes_cefr_level"),
        "curriculum_nodes",
        ["cefr_level"],
        unique=False,
    )
    op.create_index(
        op.f("ix_curriculum_nodes_skill_focus"),
        "curriculum_nodes",
        ["skill_focus"],
        unique=False,
    )
    op.create_index(
        "ix_curriculum_nodes_cefr_skill_order",
        "curriculum_nodes",
        ["cefr_level", "skill_focus", "order_index"],
        unique=False,
    )

    # 4. srs_items
    op.create_table(
        "srs_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("curriculum_node_id", sa.Uuid(), nullable=True),
        sa.Column("item_key", sa.String(length=160), nullable=False),
        sa.Column("item_data", JSONBCompat, nullable=False),
        sa.Column("stability", sa.Float(), server_default="0", nullable=False),
        sa.Column("difficulty", sa.Float(), server_default="0", nullable=False),
        sa.Column("elapsed_days", sa.Integer(), server_default="0", nullable=False),
        sa.Column("scheduled_days", sa.Integer(), server_default="0", nullable=False),
        sa.Column("reps", sa.Integer(), server_default="0", nullable=False),
        sa.Column("lapses", sa.Integer(), server_default="0", nullable=False),
        sa.Column("state", sa.String(length=16), server_default="new", nullable=False),
        sa.Column("last_review", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "next_review",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("passive_recognized", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("passive_recognized_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("written_verified", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("written_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("spoken_verified", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("spoken_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "state IN ('new','learning','review','relearning')",
            name=op.f("ck_srs_items_srs_valid_state"),
        ),
        sa.ForeignKeyConstraint(
            ["curriculum_node_id"],
            ["curriculum_nodes.id"],
            name=op.f("fk_srs_items_curriculum_node_id_curriculum_nodes"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_srs_items_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_srs_items")),
        sa.UniqueConstraint("user_id", "item_key", name="uq_srs_items_user_item_key"),
    )
    op.create_index(
        "ix_srs_items_user_next_review",
        "srs_items",
        ["user_id", "next_review"],
        unique=False,
    )

    # 5. error_ledger
    op.create_table(
        "error_ledger",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("modality", sa.String(length=16), nullable=False),
        sa.Column("raw_input", sa.Text(), nullable=False),
        sa.Column("corrected_form", sa.Text(), nullable=False),
        sa.Column("grammar_rule_tag", sa.String(length=100), nullable=False),
        sa.Column("explanation_es", sa.Text(), nullable=False),
        sa.Column("occurrences", sa.Integer(), server_default="1", nullable=False),
        sa.Column("resolved", sa.Boolean(), server_default="false", nullable=False),
        sa.Column(
            "last_seen_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "modality IN ('speaking','writing')",
            name=op.f("ck_error_ledger_error_valid_modality"),
        ),
        sa.CheckConstraint(
            "occurrences >= 1",
            name=op.f("ck_error_ledger_error_positive_occurrences"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_error_ledger_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_error_ledger")),
    )
    op.create_index(
        op.f("ix_error_ledger_grammar_rule_tag"),
        "error_ledger",
        ["grammar_rule_tag"],
        unique=False,
    )
    op.create_index(
        "ix_error_ledger_user_resolved_occ",
        "error_ledger",
        ["user_id", "resolved", "occurrences"],
        unique=False,
    )

    # 6. writing_submissions
    op.create_table(
        "writing_submissions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("curriculum_node_id", sa.Uuid(), nullable=True),
        sa.Column("prompt_text", sa.Text(), nullable=False),
        sa.Column("original_text", sa.Text(), nullable=False),
        sa.Column("evaluation_json", JSONBCompat, nullable=False),
        sa.Column("cohesion", sa.SmallInteger(), nullable=False),
        sa.Column("lexical_richness", sa.SmallInteger(), nullable=False),
        sa.Column("grammatical_accuracy", sa.SmallInteger(), nullable=False),
        sa.Column("naturalness", sa.SmallInteger(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "cohesion >= 0 AND cohesion <= 100",
            name=op.f("ck_writing_submissions_cohesion_bounds"),
        ),
        sa.CheckConstraint(
            "lexical_richness >= 0 AND lexical_richness <= 100",
            name=op.f("ck_writing_submissions_lexical_richness_bounds"),
        ),
        sa.CheckConstraint(
            "grammatical_accuracy >= 0 AND grammatical_accuracy <= 100",
            name=op.f("ck_writing_submissions_grammatical_accuracy_bounds"),
        ),
        sa.CheckConstraint(
            "naturalness >= 0 AND naturalness <= 100",
            name=op.f("ck_writing_submissions_naturalness_bounds"),
        ),
        sa.ForeignKeyConstraint(
            ["curriculum_node_id"],
            ["curriculum_nodes.id"],
            name=op.f("fk_writing_submissions_curriculum_node_id_curriculum_nodes"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_writing_submissions_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_writing_submissions")),
    )
    op.create_index(
        "ix_writing_submissions_user_created",
        "writing_submissions",
        ["user_id", "created_at"],
        unique=False,
    )

    # 7. session_logs
    op.create_table(
        "session_logs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("session_type", sa.String(length=32), nullable=False),
        sa.Column("duration_seconds", sa.Integer(), server_default="0", nullable=False),
        sa.Column("summary_payload", JSONBCompat, nullable=False),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "session_type IN ("
            "'diagnostic_cat','express_5m','standard_10m',"
            "'immersion_20m_plus','early_exit_1m','gemini_ultra_import'"
            ")",
            name=op.f("ck_session_logs_valid_session_type"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_session_logs_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_session_logs")),
    )
    op.create_index(
        "ix_session_logs_user_started",
        "session_logs",
        ["user_id", "started_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_session_logs_user_started", table_name="session_logs")
    op.drop_table("session_logs")

    op.drop_index("ix_writing_submissions_user_created", table_name="writing_submissions")
    op.drop_table("writing_submissions")

    op.drop_index("ix_error_ledger_user_resolved_occ", table_name="error_ledger")
    op.drop_index(op.f("ix_error_ledger_grammar_rule_tag"), table_name="error_ledger")
    op.drop_table("error_ledger")

    op.drop_index("ix_srs_items_user_next_review", table_name="srs_items")
    op.drop_table("srs_items")

    op.drop_index("ix_curriculum_nodes_cefr_skill_order", table_name="curriculum_nodes")
    op.drop_index(op.f("ix_curriculum_nodes_skill_focus"), table_name="curriculum_nodes")
    op.drop_index(op.f("ix_curriculum_nodes_cefr_level"), table_name="curriculum_nodes")
    op.drop_index(op.f("ix_curriculum_nodes_node_slug"), table_name="curriculum_nodes")
    op.drop_table("curriculum_nodes")

    op.drop_table("skill_vectors")

    op.drop_index(op.f("ix_users_email"), table_name="users")
    op.drop_table("users")

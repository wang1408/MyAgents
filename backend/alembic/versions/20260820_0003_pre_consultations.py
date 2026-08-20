"""create pre-consultation workflow tables

Revision ID: 20260820_0003
Revises: 20260820_0002
"""
from alembic import op
import sqlalchemy as sa


revision = "20260820_0003"
down_revision = "20260820_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "consultations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=17), nullable=False),
        sa.Column("risk_level", sa.String(length=16), nullable=True),
        sa.Column("selected_hospital_id", sa.Integer(), nullable=True),
        sa.Column("recommended_department_id", sa.Integer(), nullable=True),
        sa.Column("current_summary", sa.JSON(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_consultations_user_id", "consultations", ["user_id"])
    op.create_index("ix_consultations_status", "consultations", ["status"])
    op.create_table(
        "consultation_messages",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("consultation_id", sa.Integer(), nullable=False),
        sa.Column("role", sa.String(length=9), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("structured_data", sa.JSON(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["consultation_id"], ["consultations.id"], ondelete="CASCADE"
        ),
    )
    op.create_index(
        "ix_consultation_messages_consultation_id",
        "consultation_messages",
        ["consultation_id"],
    )
    op.create_table(
        "consultation_structured_states",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("consultation_id", sa.Integer(), nullable=False),
        sa.Column("data", sa.JSON(), nullable=False),
        sa.Column("missing_fields", sa.JSON(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["consultation_id"], ["consultations.id"], ondelete="CASCADE"
        ),
        sa.UniqueConstraint("consultation_id"),
    )
    op.create_index(
        "ix_consultation_structured_states_consultation_id",
        "consultation_structured_states",
        ["consultation_id"],
    )
    op.create_table(
        "risk_assessments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("consultation_id", sa.Integer(), nullable=False),
        sa.Column("source_message_id", sa.Integer(), nullable=False),
        sa.Column("risk_level", sa.String(length=16), nullable=True),
        sa.Column("matched_rules", sa.JSON(), nullable=False),
        sa.Column("rule_version", sa.String(length=20), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["consultation_id"], ["consultations.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["source_message_id"],
            ["consultation_messages.id"],
            ondelete="CASCADE",
        ),
    )
    op.create_index(
        "ix_risk_assessments_consultation_id",
        "risk_assessments",
        ["consultation_id"],
    )
    op.create_index(
        "ix_risk_assessments_source_message_id",
        "risk_assessments",
        ["source_message_id"],
    )
    op.create_table(
        "consultation_summary_revisions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("consultation_id", sa.Integer(), nullable=False),
        sa.Column("revision_number", sa.Integer(), nullable=False),
        sa.Column("summary", sa.JSON(), nullable=False),
        sa.Column("confirmed", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["consultation_id"], ["consultations.id"], ondelete="CASCADE"
        ),
        sa.UniqueConstraint(
            "consultation_id",
            "revision_number",
            name="uq_consultation_summary_revision",
        ),
    )
    op.create_index(
        "ix_consultation_summary_revisions_consultation_id",
        "consultation_summary_revisions",
        ["consultation_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_consultation_summary_revisions_consultation_id",
        table_name="consultation_summary_revisions",
    )
    op.drop_table("consultation_summary_revisions")
    op.drop_index(
        "ix_risk_assessments_source_message_id", table_name="risk_assessments"
    )
    op.drop_index(
        "ix_risk_assessments_consultation_id", table_name="risk_assessments"
    )
    op.drop_table("risk_assessments")
    op.drop_index(
        "ix_consultation_structured_states_consultation_id",
        table_name="consultation_structured_states",
    )
    op.drop_table("consultation_structured_states")
    op.drop_index(
        "ix_consultation_messages_consultation_id",
        table_name="consultation_messages",
    )
    op.drop_table("consultation_messages")
    op.drop_index("ix_consultations_status", table_name="consultations")
    op.drop_index("ix_consultations_user_id", table_name="consultations")
    op.drop_table("consultations")

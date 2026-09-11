"""Add durable agent runtime trace and reviewed knowledge metadata.

Revision ID: 20260907_0010
Revises: 20260825_0009
"""

from alembic import op
import sqlalchemy as sa


revision = "20260907_0010"
down_revision = "20260825_0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("knowledge_documents") as batch:
        batch.add_column(sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("reviewed_by_id", sa.Integer(), nullable=True))
        batch.create_foreign_key("fk_knowledge_documents_reviewed_by", "users", ["reviewed_by_id"], ["id"], ondelete="SET NULL")
        batch.create_index("ix_knowledge_documents_reviewed_by_id", ["reviewed_by_id"])
    with op.batch_alter_table("knowledge_chunks") as batch:
        batch.add_column(sa.Column("parent_section", sa.String(length=500), nullable=True))
        batch.add_column(sa.Column("embedding_text", sa.Text(), nullable=True))

    op.create_table(
        "agent_runs",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("hospital_id", sa.Integer(), sa.ForeignKey("hospitals.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("task_type", sa.String(length=40), nullable=False, index=True),
        sa.Column("subject_type", sa.String(length=40), nullable=False, index=True),
        sa.Column("subject_id", sa.String(length=80), nullable=False, index=True),
        sa.Column("input_hash", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, index=True),
        sa.Column("decision_status", sa.String(length=40)),
        sa.Column("review_verdict", sa.String(length=32), nullable=False),
        sa.Column("handoff_reason", sa.Text()),
        sa.Column("result_data", sa.JSON()),
        sa.Column("error_code", sa.String(length=80)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), onupdate=sa.func.now()),
    )
    op.create_table(
        "agent_run_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("run_id", sa.String(length=36), sa.ForeignKey("agent_runs.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.String(length=80), nullable=False, index=True),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("run_id", "sequence", name="uq_agent_run_event_sequence"),
    )
    op.create_table(
        "agent_review_tasks",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("run_id", sa.String(length=36), sa.ForeignKey("agent_runs.id", ondelete="CASCADE"), nullable=False, unique=True, index=True),
        sa.Column("hospital_id", sa.Integer(), sa.ForeignKey("hospitals.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("status", sa.String(length=32), nullable=False, index=True),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("resolved_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("resolution_note", sa.Text()),
        sa.Column("resolved_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("agent_review_tasks")
    op.drop_table("agent_run_events")
    op.drop_table("agent_runs")
    with op.batch_alter_table("knowledge_chunks") as batch:
        batch.drop_column("embedding_text")
        batch.drop_column("parent_section")
    with op.batch_alter_table("knowledge_documents") as batch:
        batch.drop_index("ix_knowledge_documents_reviewed_by_id")
        batch.drop_constraint("fk_knowledge_documents_reviewed_by", type_="foreignkey")
        batch.drop_column("reviewed_by_id")
        batch.drop_column("verified_at")

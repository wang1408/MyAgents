"""create hospital knowledge, recommendations and tool audits

Revision ID: 20260820_0004
Revises: 20260820_0003
"""
from alembic import op
import sqlalchemy as sa


revision = "20260820_0004"
down_revision = "20260820_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("consultations") as batch_op:
        batch_op.alter_column(
            "status",
            existing_type=sa.String(length=17),
            type_=sa.String(length=24),
            existing_nullable=False,
        )
        batch_op.create_foreign_key(
            "fk_consultations_selected_hospital_id",
            "hospitals",
            ["selected_hospital_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_foreign_key(
            "fk_consultations_recommended_department_id",
            "hospital_departments",
            ["recommended_department_id"],
            ["id"],
            ondelete="SET NULL",
        )
    op.create_table(
        "knowledge_documents",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("hospital_id", sa.Integer(), nullable=False),
        sa.Column("department_id", sa.Integer(), nullable=True),
        sa.Column("document_type", sa.String(length=40), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("version", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=8), nullable=False),
        sa.Column("effective_date", sa.Date(), nullable=False),
        sa.Column("expires_at", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["hospital_id"], ["hospitals.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["department_id"], ["hospital_departments.id"], ondelete="SET NULL"),
        sa.UniqueConstraint("hospital_id", "title", "version", name="uq_knowledge_document_version"),
    )
    op.create_index("ix_knowledge_documents_hospital_id", "knowledge_documents", ["hospital_id"])
    op.create_index("ix_knowledge_documents_document_type", "knowledge_documents", ["document_type"])
    op.create_index("ix_knowledge_documents_status", "knowledge_documents", ["status"])
    op.create_table(
        "knowledge_chunks",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("hospital_id", sa.Integer(), nullable=False),
        sa.Column("document_id", sa.Integer(), nullable=False),
        sa.Column("department_id", sa.Integer(), nullable=True),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("section", sa.String(length=200), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("vector_id", sa.String(length=100), nullable=False),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(["hospital_id"], ["hospitals.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["document_id"], ["knowledge_documents.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["department_id"], ["hospital_departments.id"], ondelete="SET NULL"),
        sa.UniqueConstraint("document_id", "content_hash", name="uq_document_chunk_hash"),
        sa.UniqueConstraint("vector_id"),
    )
    op.create_index("ix_knowledge_chunks_hospital_id", "knowledge_chunks", ["hospital_id"])
    op.create_index("ix_knowledge_chunks_document_id", "knowledge_chunks", ["document_id"])
    op.create_index("ix_knowledge_chunks_content_hash", "knowledge_chunks", ["content_hash"])
    op.create_table(
        "department_recommendations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("consultation_id", sa.Integer(), nullable=False),
        sa.Column("hospital_id", sa.Integer(), nullable=False),
        sa.Column("department_id", sa.Integer(), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("citations", sa.JSON(), nullable=False),
        sa.Column("is_current", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["consultation_id"], ["consultations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["hospital_id"], ["hospitals.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["department_id"], ["hospital_departments.id"], ondelete="SET NULL"),
    )
    op.create_index("ix_department_recommendations_consultation_id", "department_recommendations", ["consultation_id"])
    op.create_index("ix_department_recommendations_hospital_id", "department_recommendations", ["hospital_id"])
    op.create_index("ix_department_recommendations_is_current", "department_recommendations", ["is_current"])
    op.create_table(
        "tool_call_audits",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("consultation_id", sa.Integer(), nullable=True),
        sa.Column("hospital_id", sa.Integer(), nullable=False),
        sa.Column("tool_name", sa.String(length=80), nullable=False),
        sa.Column("request_data", sa.JSON(), nullable=False),
        sa.Column("response_data", sa.JSON(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("error_code", sa.String(length=80), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["consultation_id"], ["consultations.id"], ondelete="SET NULL"),
    )
    op.create_index("ix_tool_call_audits_user_id", "tool_call_audits", ["user_id"])
    op.create_index("ix_tool_call_audits_hospital_id", "tool_call_audits", ["hospital_id"])
    op.create_index("ix_tool_call_audits_tool_name", "tool_call_audits", ["tool_name"])


def downgrade() -> None:
    op.drop_index("ix_tool_call_audits_tool_name", table_name="tool_call_audits")
    op.drop_index("ix_tool_call_audits_hospital_id", table_name="tool_call_audits")
    op.drop_index("ix_tool_call_audits_user_id", table_name="tool_call_audits")
    op.drop_table("tool_call_audits")
    op.drop_index("ix_department_recommendations_is_current", table_name="department_recommendations")
    op.drop_index("ix_department_recommendations_hospital_id", table_name="department_recommendations")
    op.drop_index("ix_department_recommendations_consultation_id", table_name="department_recommendations")
    op.drop_table("department_recommendations")
    op.drop_index("ix_knowledge_chunks_content_hash", table_name="knowledge_chunks")
    op.drop_index("ix_knowledge_chunks_document_id", table_name="knowledge_chunks")
    op.drop_index("ix_knowledge_chunks_hospital_id", table_name="knowledge_chunks")
    op.drop_table("knowledge_chunks")
    op.drop_index("ix_knowledge_documents_status", table_name="knowledge_documents")
    op.drop_index("ix_knowledge_documents_document_type", table_name="knowledge_documents")
    op.drop_index("ix_knowledge_documents_hospital_id", table_name="knowledge_documents")
    op.drop_table("knowledge_documents")
    with op.batch_alter_table("consultations") as batch_op:
        batch_op.drop_constraint(
            "fk_consultations_recommended_department_id", type_="foreignkey"
        )
        batch_op.drop_constraint(
            "fk_consultations_selected_hospital_id", type_="foreignkey"
        )
        batch_op.alter_column(
            "status",
            existing_type=sa.String(length=24),
            type_=sa.String(length=17),
            existing_nullable=False,
        )

"""Use ephemeral consultations and add hospital knowledge ownership.

Revision ID: 20260825_0009
Revises: 20260824_0008
"""
from alembic import op
import sqlalchemy as sa

revision = "20260825_0009"
down_revision = "20260824_0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Administrator scope lives directly on users; no role/resource bridge table.
    with op.batch_alter_table("users") as batch:
        batch.add_column(sa.Column("hospital_id", sa.Integer(), nullable=True))
        batch.create_foreign_key("fk_users_hospital_id", "hospitals", ["hospital_id"], ["id"], ondelete="SET NULL")
        batch.create_index("ix_users_hospital_id", ["hospital_id"])
    with op.batch_alter_table("knowledge_documents") as batch:
        batch.add_column(sa.Column("source_filename", sa.String(length=255), nullable=True))
        batch.add_column(sa.Column("uploaded_by_id", sa.Integer(), nullable=True))
        batch.create_foreign_key("fk_knowledge_documents_uploaded_by", "users", ["uploaded_by_id"], ["id"], ondelete="SET NULL")
        batch.create_index("ix_knowledge_documents_uploaded_by_id", ["uploaded_by_id"])
    # The audit trail may retain an opaque short-lived session id, but no SQL
    # foreign key may keep the transient conversation table alive. Constraint
    # names vary by MySQL installation, so inspect rather than assuming one.
    bind = op.get_bind()
    if bind.dialect.name != "sqlite":
        for foreign_key in sa.inspect(bind).get_foreign_keys("tool_call_audits"):
            if foreign_key.get("referred_table") == "consultations":
                op.drop_constraint(
                    foreign_key["name"], "tool_call_audits", type_="foreignkey"
                )
    # Sensitive, transient workflow tables are intentionally removed. Redis owns
    # their lifecycle through a TTL; documents and RAG chunks remain durable.
    for name in ("risk_assessments", "consultation_summary_revisions", "consultation_structured_states", "consultation_messages", "department_recommendations", "consultations"):
        op.drop_table(name)


def downgrade() -> None:
    raise NotImplementedError("Dropping transient clinical conversation tables is intentionally irreversible")

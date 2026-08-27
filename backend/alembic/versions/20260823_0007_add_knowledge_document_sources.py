"""add source fields to knowledge documents

Revision ID: 20260823_0007
Revises: 20260821_0006
"""

from alembic import op
import sqlalchemy as sa


revision = "20260823_0007"
down_revision = "20260821_0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add provenance fields before importing external hospital knowledge.

    Some early development databases received these fields through metadata
    creation before Alembic recorded this revision, so column checks keep the
    upgrade safe for both database histories.
    """
    existing_columns = {
        column["name"] for column in sa.inspect(op.get_bind()).get_columns("knowledge_documents")
    }
    with op.batch_alter_table("knowledge_documents") as batch_op:
        if "source_url" not in existing_columns:
            batch_op.add_column(sa.Column("source_url", sa.String(length=2048), nullable=True))
        if "source_published_at" not in existing_columns:
            batch_op.add_column(sa.Column("source_published_at", sa.DateTime(timezone=True), nullable=True))

    # Existing demo documents have no external source; label them explicitly.
    op.execute(
        "UPDATE knowledge_documents SET source_url = 'seed://demo' "
        "WHERE source_url IS NULL"
    )
    if "source_url" not in existing_columns:
        with op.batch_alter_table("knowledge_documents") as batch_op:
            batch_op.alter_column("source_url", nullable=False)


def downgrade() -> None:
    """Remove document provenance fields when rolling back this migration."""
    with op.batch_alter_table("knowledge_documents") as batch_op:
        batch_op.drop_column("source_published_at")
        batch_op.drop_column("source_url")

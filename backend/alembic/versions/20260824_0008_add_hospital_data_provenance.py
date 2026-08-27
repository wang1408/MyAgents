"""add data provenance fields to hospitals

Revision ID: 20260824_0008
Revises: 20260823_0007
"""

from alembic import op
import sqlalchemy as sa


revision = "20260824_0008"
down_revision = "20260823_0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Default existing seed rows to demo until an official import overwrites them."""
    with op.batch_alter_table("hospitals") as batch_op:
        batch_op.add_column(sa.Column("data_source", sa.String(length=32), nullable=False, server_default="demo"))
        batch_op.add_column(sa.Column("verification_date", sa.Date(), nullable=True))
        batch_op.create_index("ix_hospitals_data_source", ["data_source"])


def downgrade() -> None:
    """Remove hospital provenance fields on rollback."""
    with op.batch_alter_table("hospitals") as batch_op:
        batch_op.drop_index("ix_hospitals_data_source")
        batch_op.drop_column("verification_date")
        batch_op.drop_column("data_source")

"""Default hospital records to verified official provenance.

Revision ID: 20260907_0011
Revises: 20260907_0010
"""

from alembic import op
import sqlalchemy as sa


revision = "20260907_0011"
down_revision = "20260907_0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("hospitals", "data_source", server_default="official_verified", existing_type=sa.String(length=32))


def downgrade() -> None:
    op.alter_column("hospitals", "data_source", server_default="demo", existing_type=sa.String(length=32))

"""expand report source text capacity

Revision ID: 20260821_0006
Revises: 20260820_0005
"""
from alembic import op
import sqlalchemy as sa


revision = "20260821_0006"
down_revision = "20260820_0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("report_extraction_revisions") as batch_op:
        batch_op.alter_column(
            "raw_text",
            existing_type=sa.Text(),
            type_=sa.Text(length=16_777_215),
            existing_nullable=False,
        )


def downgrade() -> None:
    with op.batch_alter_table("report_extraction_revisions") as batch_op:
        batch_op.alter_column(
            "raw_text",
            existing_type=sa.Text(length=16_777_215),
            type_=sa.Text(),
            existing_nullable=False,
        )

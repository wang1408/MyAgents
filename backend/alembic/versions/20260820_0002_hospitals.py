"""create hospitals, clinical domains, departments and service scopes

Revision ID: 20260820_0002
Revises: 20260820_0001
"""
from alembic import op
import sqlalchemy as sa


revision = "20260820_0002"
down_revision = "20260820_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "standard_clinical_domains",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("parent_id", sa.Integer(), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["parent_id"], ["standard_clinical_domains.id"]
        ),
        sa.UniqueConstraint("code"),
    )
    op.create_index(
        "ix_standard_clinical_domains_code",
        "standard_clinical_domains",
        ["code"],
    )
    op.create_table(
        "hospitals",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("level", sa.String(length=32), nullable=False),
        sa.Column("hospital_type", sa.String(length=8), nullable=False),
        sa.Column("address", sa.String(length=255), nullable=False),
        sa.Column("latitude", sa.Float(), nullable=False),
        sa.Column("longitude", sa.Float(), nullable=False),
        sa.Column("phone", sa.String(length=32), nullable=True),
        sa.Column("introduction", sa.Text(), nullable=False),
        sa.Column("emergency_available", sa.Boolean(), nullable=False),
        sa.Column("status", sa.String(length=8), nullable=False),
        sa.UniqueConstraint("code"),
        sa.UniqueConstraint("name"),
    )
    op.create_index("ix_hospitals_code", "hospitals", ["code"])
    op.create_index("ix_hospitals_status", "hospitals", ["status"])
    op.create_table(
        "hospital_departments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("hospital_id", sa.Integer(), nullable=False),
        sa.Column("standard_domain_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("alias", sa.String(length=150), nullable=True),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("location", sa.String(length=255), nullable=True),
        sa.Column("phone", sa.String(length=32), nullable=True),
        sa.Column("opening_hours", sa.String(length=255), nullable=True),
        sa.Column("age_min", sa.Integer(), nullable=True),
        sa.Column("age_max", sa.Integer(), nullable=True),
        sa.Column("gender_restriction", sa.String(length=16), nullable=True),
        sa.Column("requires_referral", sa.Boolean(), nullable=False),
        sa.Column("is_emergency", sa.Boolean(), nullable=False),
        sa.Column("status", sa.String(length=8), nullable=False),
        sa.ForeignKeyConstraint(
            ["hospital_id"], ["hospitals.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["standard_domain_id"], ["standard_clinical_domains.id"]
        ),
        sa.UniqueConstraint(
            "hospital_id", "name", name="uq_hospital_department_name"
        ),
    )
    op.create_index(
        "ix_hospital_departments_hospital_id",
        "hospital_departments",
        ["hospital_id"],
    )
    op.create_index(
        "ix_hospital_departments_standard_domain_id",
        "hospital_departments",
        ["standard_domain_id"],
    )
    op.create_index(
        "ix_hospital_departments_status",
        "hospital_departments",
        ["status"],
    )
    op.create_table(
        "department_service_scopes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("hospital_department_id", sa.Integer(), nullable=False),
        sa.Column("scope_type", sa.String(length=32), nullable=False),
        sa.Column("scope_name", sa.String(length=150), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("priority", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=8), nullable=False),
        sa.ForeignKeyConstraint(
            ["hospital_department_id"],
            ["hospital_departments.id"],
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint(
            "hospital_department_id",
            "scope_type",
            "scope_name",
            name="uq_department_service_scope",
        ),
    )
    op.create_index(
        "ix_department_service_scopes_hospital_department_id",
        "department_service_scopes",
        ["hospital_department_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_department_service_scopes_hospital_department_id",
        table_name="department_service_scopes",
    )
    op.drop_table("department_service_scopes")
    op.drop_index("ix_hospital_departments_status", table_name="hospital_departments")
    op.drop_index(
        "ix_hospital_departments_standard_domain_id",
        table_name="hospital_departments",
    )
    op.drop_index(
        "ix_hospital_departments_hospital_id", table_name="hospital_departments"
    )
    op.drop_table("hospital_departments")
    op.drop_index("ix_hospitals_status", table_name="hospitals")
    op.drop_index("ix_hospitals_code", table_name="hospitals")
    op.drop_table("hospitals")
    op.drop_index(
        "ix_standard_clinical_domains_code",
        table_name="standard_clinical_domains",
    )
    op.drop_table("standard_clinical_domains")

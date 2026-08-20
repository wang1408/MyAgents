"""create report interpretation workflow

Revision ID: 20260820_0005
Revises: 20260820_0004
"""
from alembic import op
import sqlalchemy as sa

revision = "20260820_0005"
down_revision = "20260820_0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "report_interpretations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("report_type", sa.String(40), nullable=False),
        sa.Column("file_name", sa.String(255), nullable=False),
        sa.Column("storage_key", sa.String(120), nullable=False, unique=True),
        sa.Column("media_type", sa.String(80), nullable=False),
        sa.Column("current_revision_id", sa.Integer(), nullable=True),
        sa.Column("extraction_confidence", sa.Float(), nullable=False),
        sa.Column("requires_manual_confirmation", sa.Boolean(), nullable=False),
        sa.Column("selected_hospital_id", sa.Integer(), nullable=True),
        sa.Column("followup_department_id", sa.Integer(), nullable=True),
        sa.Column("interpretation", sa.Text(), nullable=True),
        sa.Column("critical_findings", sa.JSON(), nullable=False),
        sa.Column("abnormal_findings", sa.JSON(), nullable=False),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["selected_hospital_id"], ["hospitals.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["followup_department_id"], ["hospital_departments.id"], ondelete="SET NULL"),
    )
    op.create_index("ix_report_interpretations_user_id", "report_interpretations", ["user_id"])
    op.create_index("ix_report_interpretations_status", "report_interpretations", ["status"])
    op.create_table(
        "report_extraction_revisions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("report_id", sa.Integer(), nullable=False),
        sa.Column("revision_number", sa.Integer(), nullable=False),
        sa.Column("raw_text", sa.Text(), nullable=False),
        sa.Column("extraction_confidence", sa.Float(), nullable=False),
        sa.Column("confirmed", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["report_id"], ["report_interpretations.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("report_id", "revision_number", name="uq_report_revision"),
    )
    op.create_index("ix_report_extraction_revisions_report_id", "report_extraction_revisions", ["report_id"])
    op.create_table(
        "report_indicators",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("revision_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("value", sa.String(80), nullable=False),
        sa.Column("numeric_value", sa.Float(), nullable=True),
        sa.Column("unit", sa.String(40), nullable=True),
        sa.Column("reference_low", sa.Float(), nullable=True),
        sa.Column("reference_high", sa.Float(), nullable=True),
        sa.Column("reference_text", sa.String(120), nullable=True),
        sa.Column("abnormal_flag", sa.String(8), nullable=False),
        sa.Column("extraction_confidence", sa.Float(), nullable=False),
        sa.Column("source_text", sa.Text(), nullable=False),
        sa.Column("user_corrected_source", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(["revision_id"], ["report_extraction_revisions.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_report_indicators_revision_id", "report_indicators", ["revision_id"])
    op.create_table(
        "report_department_recommendations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("report_id", sa.Integer(), nullable=False),
        sa.Column("hospital_id", sa.Integer(), nullable=False),
        sa.Column("department_id", sa.Integer(), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("citations", sa.JSON(), nullable=False),
        sa.Column("is_current", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["report_id"], ["report_interpretations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["hospital_id"], ["hospitals.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["department_id"], ["hospital_departments.id"], ondelete="SET NULL"),
    )
    op.create_index("ix_report_department_recommendations_report_id", "report_department_recommendations", ["report_id"])
    op.create_index("ix_report_department_recommendations_hospital_id", "report_department_recommendations", ["hospital_id"])
    op.create_index("ix_report_department_recommendations_is_current", "report_department_recommendations", ["is_current"])
    op.create_table(
        "report_agent_runs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("report_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("provider", sa.String(40), nullable=False),
        sa.Column("prompt_version", sa.String(24), nullable=False),
        sa.Column("input_hash", sa.String(64), nullable=False),
        sa.Column("output_data", sa.JSON(), nullable=True),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("error_code", sa.String(80), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["report_id"], ["report_interpretations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_report_agent_runs_report_id", "report_agent_runs", ["report_id"])
    op.create_index("ix_report_agent_runs_user_id", "report_agent_runs", ["user_id"])
    op.create_table(
        "critical_value_rules",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("indicator_name", sa.String(120), nullable=False),
        sa.Column("comparator", sa.String(4), nullable=False),
        sa.Column("threshold", sa.Float(), nullable=False),
        sa.Column("unit", sa.String(40), nullable=False),
        sa.Column("population", sa.String(40), nullable=True),
        sa.Column("version", sa.String(24), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
    )
    op.create_index("ix_critical_value_rules_indicator_name", "critical_value_rules", ["indicator_name"])
    op.create_index("ix_critical_value_rules_status", "critical_value_rules", ["status"])


def downgrade() -> None:
    op.drop_index("ix_critical_value_rules_status", table_name="critical_value_rules")
    op.drop_index("ix_critical_value_rules_indicator_name", table_name="critical_value_rules")
    op.drop_table("critical_value_rules")
    op.drop_index("ix_report_agent_runs_user_id", table_name="report_agent_runs")
    op.drop_index("ix_report_agent_runs_report_id", table_name="report_agent_runs")
    op.drop_table("report_agent_runs")
    op.drop_index("ix_report_department_recommendations_is_current", table_name="report_department_recommendations")
    op.drop_index("ix_report_department_recommendations_hospital_id", table_name="report_department_recommendations")
    op.drop_index("ix_report_department_recommendations_report_id", table_name="report_department_recommendations")
    op.drop_table("report_department_recommendations")
    op.drop_index("ix_report_indicators_revision_id", table_name="report_indicators")
    op.drop_table("report_indicators")
    op.drop_index("ix_report_extraction_revisions_report_id", table_name="report_extraction_revisions")
    op.drop_table("report_extraction_revisions")
    op.drop_index("ix_report_interpretations_status", table_name="report_interpretations")
    op.drop_index("ix_report_interpretations_user_id", table_name="report_interpretations")
    op.drop_table("report_interpretations")

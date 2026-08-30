from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import Boolean, DateTime, Enum, Float, ForeignKey, Integer, JSON, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.business.models.base import Base


class ReportStatus(StrEnum):
    EXTRACTION_REVIEW = "extraction_review"
    EXTRACTION_CONFIRMED = "extraction_confirmed"
    INTERPRETED = "interpreted"
    HOSPITAL_SELECTED = "hospital_selected"
    DEPARTMENT_RECOMMENDED = "department_recommended"


class AbnormalFlag(StrEnum):
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    UNKNOWN = "unknown"


class ReportInterpretation(Base):
    __tablename__ = "report_interpretations"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    status: Mapped[ReportStatus] = mapped_column(Enum(ReportStatus, native_enum=False, values_callable=lambda e: [x.value for x in e]), index=True)
    report_type: Mapped[str] = mapped_column(String(40))
    file_name: Mapped[str] = mapped_column(String(255))
    storage_key: Mapped[str] = mapped_column(String(120), unique=True)
    media_type: Mapped[str] = mapped_column(String(80))
    current_revision_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    extraction_confidence: Mapped[float] = mapped_column(Float)
    requires_manual_confirmation: Mapped[bool] = mapped_column(Boolean, default=True)
    selected_hospital_id: Mapped[int | None] = mapped_column(ForeignKey("hospitals.id", ondelete="SET NULL"), nullable=True)
    followup_department_id: Mapped[int | None] = mapped_column(ForeignKey("hospital_departments.id", ondelete="SET NULL"), nullable=True)
    interpretation: Mapped[str | None] = mapped_column(Text, nullable=True)
    critical_findings: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    abnormal_findings: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    evidence: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    revisions: Mapped[list["ReportExtractionRevision"]] = relationship(back_populates="report", cascade="all, delete-orphan", order_by="ReportExtractionRevision.revision_number")


class ReportExtractionRevision(Base):
    __tablename__ = "report_extraction_revisions"
    __table_args__ = (UniqueConstraint("report_id", "revision_number", name="uq_report_revision"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    report_id: Mapped[int] = mapped_column(ForeignKey("report_interpretations.id", ondelete="CASCADE"), index=True)
    revision_number: Mapped[int] = mapped_column(Integer)
    # MySQL TEXT is limited to 64 KiB, which is too small for many text-layer
    # PDFs (especially Chinese documents).  This compiles to MEDIUMTEXT on
    # MySQL while remaining a regular TEXT affinity on SQLite test databases.
    raw_text: Mapped[str] = mapped_column(Text(length=16_777_215))
    extraction_confidence: Mapped[float] = mapped_column(Float)
    confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    report: Mapped[ReportInterpretation] = relationship(back_populates="revisions")
    indicators: Mapped[list["ReportIndicator"]] = relationship(back_populates="revision", cascade="all, delete-orphan", order_by="ReportIndicator.id")


class ReportIndicator(Base):
    __tablename__ = "report_indicators"

    id: Mapped[int] = mapped_column(primary_key=True)
    revision_id: Mapped[int] = mapped_column(ForeignKey("report_extraction_revisions.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    value: Mapped[str] = mapped_column(String(80))
    numeric_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    unit: Mapped[str | None] = mapped_column(String(40), nullable=True)
    reference_low: Mapped[float | None] = mapped_column(Float, nullable=True)
    reference_high: Mapped[float | None] = mapped_column(Float, nullable=True)
    reference_text: Mapped[str | None] = mapped_column(String(120), nullable=True)
    abnormal_flag: Mapped[AbnormalFlag] = mapped_column(Enum(AbnormalFlag, native_enum=False, values_callable=lambda e: [x.value for x in e]))
    extraction_confidence: Mapped[float] = mapped_column(Float)
    source_text: Mapped[str] = mapped_column(Text)
    user_corrected_source: Mapped[bool] = mapped_column(Boolean, default=False)
    revision: Mapped[ReportExtractionRevision] = relationship(back_populates="indicators")


class ReportDepartmentRecommendation(Base):
    __tablename__ = "report_department_recommendations"

    id: Mapped[int] = mapped_column(primary_key=True)
    report_id: Mapped[int] = mapped_column(ForeignKey("report_interpretations.id", ondelete="CASCADE"), index=True)
    hospital_id: Mapped[int] = mapped_column(ForeignKey("hospitals.id", ondelete="CASCADE"), index=True)
    department_id: Mapped[int | None] = mapped_column(ForeignKey("hospital_departments.id", ondelete="SET NULL"), nullable=True)
    confidence: Mapped[float] = mapped_column(Float)
    reason: Mapped[str] = mapped_column(Text)
    citations: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    is_current: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ReportAgentRun(Base):
    __tablename__ = "report_agent_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    report_id: Mapped[int] = mapped_column(ForeignKey("report_interpretations.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    provider: Mapped[str] = mapped_column(String(40))
    prompt_version: Mapped[str] = mapped_column(String(24))
    input_hash: Mapped[str] = mapped_column(String(64))
    output_data: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    status: Mapped[str] = mapped_column(String(20))
    error_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CriticalValueRule(Base):
    __tablename__ = "critical_value_rules"

    id: Mapped[int] = mapped_column(primary_key=True)
    indicator_name: Mapped[str] = mapped_column(String(120), index=True)
    comparator: Mapped[str] = mapped_column(String(4))
    threshold: Mapped[float] = mapped_column(Float)
    unit: Mapped[str] = mapped_column(String(40))
    population: Mapped[str | None] = mapped_column(String(40), nullable=True)
    version: Mapped[str] = mapped_column(String(24))
    status: Mapped[str] = mapped_column(String(16), default="active", index=True)

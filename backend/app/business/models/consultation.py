from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.business.models.base import Base


class ConsultationStatus(StrEnum):
    COLLECTING = "collecting"
    EMERGENCY = "emergency"
    SUMMARY_REVIEW = "summary_review"
    SUMMARY_CONFIRMED = "summary_confirmed"
    HOSPITAL_SELECTED = "hospital_selected"
    DEPARTMENT_RECOMMENDED = "department_recommended"


class MessageRole(StrEnum):
    USER = "user"
    ASSISTANT = "assistant"


def enum_values(enum: type[StrEnum]) -> list[str]:
    return [item.value for item in enum]


class Consultation(Base):
    __tablename__ = "consultations"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[ConsultationStatus] = mapped_column(
        Enum(
            ConsultationStatus,
            native_enum=False,
            values_callable=enum_values,
        ),
        default=ConsultationStatus.COLLECTING,
        index=True,
    )
    risk_level: Mapped[str | None] = mapped_column(String(16), nullable=True)
    selected_hospital_id: Mapped[int | None] = mapped_column(
        ForeignKey("hospitals.id", ondelete="SET NULL"), nullable=True
    )
    recommended_department_id: Mapped[int | None] = mapped_column(
        ForeignKey("hospital_departments.id", ondelete="SET NULL"), nullable=True
    )
    current_summary: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )
    messages: Mapped[list["ConsultationMessage"]] = relationship(
        back_populates="consultation",
        cascade="all, delete-orphan",
        order_by="ConsultationMessage.id",
    )
    structured_state: Mapped["ConsultationStructuredState"] = relationship(
        back_populates="consultation",
        cascade="all, delete-orphan",
        uselist=False,
    )
    risk_assessments: Mapped[list["RiskAssessment"]] = relationship(
        back_populates="consultation",
        cascade="all, delete-orphan",
        order_by="RiskAssessment.id",
    )
    summary_revisions: Mapped[list["SummaryRevision"]] = relationship(
        back_populates="consultation",
        cascade="all, delete-orphan",
        order_by="SummaryRevision.revision_number",
    )


class ConsultationMessage(Base):
    __tablename__ = "consultation_messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    consultation_id: Mapped[int] = mapped_column(
        ForeignKey("consultations.id", ondelete="CASCADE"), index=True
    )
    role: Mapped[MessageRole] = mapped_column(
        Enum(MessageRole, native_enum=False, values_callable=enum_values)
    )
    content: Mapped[str] = mapped_column(Text)
    structured_data: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    consultation: Mapped[Consultation] = relationship(back_populates="messages")


class ConsultationStructuredState(Base):
    __tablename__ = "consultation_structured_states"

    id: Mapped[int] = mapped_column(primary_key=True)
    consultation_id: Mapped[int] = mapped_column(
        ForeignKey("consultations.id", ondelete="CASCADE"),
        unique=True,
        index=True,
    )
    data: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    missing_fields: Mapped[list[str]] = mapped_column(JSON, default=list)
    version: Mapped[int] = mapped_column(Integer, default=1)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )
    consultation: Mapped[Consultation] = relationship(
        back_populates="structured_state"
    )


class RiskAssessment(Base):
    __tablename__ = "risk_assessments"

    id: Mapped[int] = mapped_column(primary_key=True)
    consultation_id: Mapped[int] = mapped_column(
        ForeignKey("consultations.id", ondelete="CASCADE"), index=True
    )
    source_message_id: Mapped[int] = mapped_column(
        ForeignKey("consultation_messages.id", ondelete="CASCADE"), index=True
    )
    risk_level: Mapped[str | None] = mapped_column(String(16), nullable=True)
    matched_rules: Mapped[list[dict[str, str]]] = mapped_column(JSON, default=list)
    rule_version: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    consultation: Mapped[Consultation] = relationship(
        back_populates="risk_assessments"
    )


class SummaryRevision(Base):
    __tablename__ = "consultation_summary_revisions"
    __table_args__ = (
        UniqueConstraint(
            "consultation_id",
            "revision_number",
            name="uq_consultation_summary_revision",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    consultation_id: Mapped[int] = mapped_column(
        ForeignKey("consultations.id", ondelete="CASCADE"), index=True
    )
    revision_number: Mapped[int] = mapped_column(Integer)
    summary: Mapped[dict[str, Any]] = mapped_column(JSON)
    confirmed: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    consultation: Mapped[Consultation] = relationship(
        back_populates="summary_revisions"
    )

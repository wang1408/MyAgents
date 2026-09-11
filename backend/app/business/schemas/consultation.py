from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


ConsultationStatusValue = Literal[
    "collecting",
    "emergency",
    "summary_review",
    "summary_confirmed",
    "hospital_selected",
    "department_recommended",
]


class ConsultationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ConsultationCreated(BaseModel):
    id: int
    status: ConsultationStatusValue
    risk_level: str | None
    selected_hospital_id: int | None
    recommended_department_id: int | None
    created_at: datetime
    updated_at: datetime


class ConsultationMessageCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content: str = Field(min_length=1, max_length=2000)

    @field_validator("content")
    @classmethod
    def reject_blank_content(cls, content: str) -> str:
        normalized = content.strip()
        if not normalized:
            raise ValueError("消息内容不能为空")
        return normalized


class RedFlagItem(BaseModel):
    code: str
    name: str
    rule_version: str


class ConsultationTurnResponse(BaseModel):
    consultation_id: int
    status: ConsultationStatusValue
    agent_reply: str
    risk_level: str | None
    matched_red_flags: list[RedFlagItem]
    missing_fields: list[str]
    follow_up_questions: list[str] = Field(default_factory=list)
    summary: dict[str, Any] | None


class ConsultationMessageView(BaseModel):
    id: int
    role: Literal["user", "assistant"]
    content: str
    structured_data: dict[str, Any] | None
    created_at: datetime


class RiskAssessmentView(BaseModel):
    id: int
    risk_level: str | None
    matched_rules: list[RedFlagItem]
    rule_version: str
    created_at: datetime


class SummaryRevisionView(BaseModel):
    revision_number: int
    summary: dict[str, Any]
    confirmed: bool
    created_at: datetime


class ConsultationDetail(BaseModel):
    id: int
    status: ConsultationStatusValue
    risk_level: str | None
    selected_hospital_id: int | None
    recommended_department_id: int | None
    structured_state: dict[str, Any]
    missing_fields: list[str]
    summary: dict[str, Any] | None
    messages: list[ConsultationMessageView]
    risk_assessments: list[RiskAssessmentView]
    summary_revisions: list[SummaryRevisionView]
    created_at: datetime
    updated_at: datetime


class ConsultationSummaryUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: dict[str, Any] = Field(min_length=1)
    confirmed: bool

    @field_validator("summary")
    @classmethod
    def reject_out_of_scope_fields(cls, summary: dict[str, Any]) -> dict[str, Any]:
        allowed = {
            "chief_complaint",
            "onset",
            "duration",
            "severity",
            "trend",
            "associated_symptoms",
            "medical_history",
            "allergies",
            "current_medications",
            "patient_context",
        }
        unknown = set(summary) - allowed
        if unknown:
            raise ValueError(f"摘要包含不支持的字段: {sorted(unknown)}")
        return summary

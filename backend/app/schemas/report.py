from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

ReportStatusValue = Literal["extraction_review", "extraction_confirmed", "interpreted", "hospital_selected", "department_recommended"]


class ReportCreated(BaseModel):
    id: int
    status: ReportStatusValue
    report_type: str
    file_name: str
    extraction_confidence: float
    requires_manual_confirmation: bool
    created_at: datetime


class IndicatorView(BaseModel):
    id: int
    name: str
    value: str
    numeric_value: float | None
    unit: str | None
    reference_low: float | None
    reference_high: float | None
    reference_text: str | None
    abnormal_flag: Literal["low", "normal", "high", "unknown"]
    extraction_confidence: float
    source_text: str


class ReportExtractionResponse(BaseModel):
    report_id: int
    status: ReportStatusValue
    report_type: str
    raw_text: str
    extraction_confidence: float
    indicators: list[IndicatorView]
    requires_manual_confirmation: bool


class IndicatorCorrection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=120)
    value: str = Field(min_length=1, max_length=80)
    unit: str | None = Field(default=None, max_length=40)
    reference_low: float | None = None
    reference_high: float | None = None
    reference_text: str | None = Field(default=None, max_length=120)
    source_text: str = Field(min_length=1, max_length=1000)
    user_corrected_source: bool = False

    @model_validator(mode="after")
    def range_order(self):
        if self.reference_low is not None and self.reference_high is not None and self.reference_low > self.reference_high:
            raise ValueError("参考范围下限不能大于上限")
        return self


class ReportExtractionUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    raw_text: str = Field(min_length=1, max_length=100000)
    indicators: list[IndicatorCorrection] = Field(max_length=500)
    confirmed: bool

    @field_validator("raw_text")
    @classmethod
    def nonblank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("报告文本不能为空")
        return value


class ReportEvidence(BaseModel):
    indicator_id: int
    source_text: str


class AbnormalFinding(BaseModel):
    indicator_id: int
    name: str
    value: str
    unit: str | None
    abnormal_flag: Literal["low", "high"]
    source_text: str


class CriticalFinding(BaseModel):
    indicator_id: int
    name: str
    value: str
    unit: str | None
    reason: str
    source_text: str
    rule_version: str


class DepartmentBrief(BaseModel):
    id: int
    name: str
    location: str | None
    opening_hours: str | None


class ReportResultResponse(BaseModel):
    report_id: int
    status: ReportStatusValue
    report_type: str
    critical_findings: list[CriticalFinding]
    abnormal_findings: list[AbnormalFinding]
    interpretation: str
    evidence: list[ReportEvidence]
    selected_hospital_id: int | None
    followup_department: DepartmentBrief | None
    disclaimer: str


class ReportHospitalSelectionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    hospital_id: int = Field(gt=0)


class ReportHospitalSelectionResponse(BaseModel):
    report_id: int
    status: ReportStatusValue
    selected_hospital_id: int
    followup_department_id: None


class HospitalBrief(BaseModel):
    id: int
    name: str


class Citation(BaseModel):
    document_id: int
    document: str
    section: str
    chunk_id: int


class FollowupDepartmentResponse(BaseModel):
    report_id: int
    hospital: HospitalBrief
    followup_department: DepartmentBrief | None
    confidence: float
    reason: str
    alternatives: list[DepartmentBrief]
    citations: list[Citation]
    disclaimer: str

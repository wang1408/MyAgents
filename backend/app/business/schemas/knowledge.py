from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Citation(BaseModel):
    document_id: int
    document: str
    section: str
    chunk_id: int


class KnowledgeDocumentView(BaseModel):
    id: int
    hospital_id: int
    department_id: int | None
    document_type: str
    title: str
    version: str
    status: str
    source_filename: str | None
    file_name: str | None
    content_type: str
    uploaded_by_id: int | None
    source_url: str
    source_published_at: datetime | None
    verified_at: datetime | None
    expires_at: date | None
    reviewed_by_id: int | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class HospitalSelectionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    hospital_id: int = Field(gt=0)


class HospitalSelectionResponse(BaseModel):
    consultation_id: int
    status: str
    selected_hospital_id: int
    recommended_department_id: None


class HospitalBrief(BaseModel):
    id: int
    name: str


class DepartmentBrief(BaseModel):
    id: int
    name: str
    location: str | None
    opening_hours: str | None


class DepartmentRecommendationResponse(BaseModel):
    consultation_id: int
    hospital: HospitalBrief
    department: DepartmentBrief | None
    confidence: float
    reason: str
    alternatives: list[DepartmentBrief]
    citations: list[Citation]
    disclaimer: str


class KnowledgeQueryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1, max_length=500)

    @field_validator("question")
    @classmethod
    def strip_question(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("问题不能为空")
        return value


class KnowledgeQueryResponse(BaseModel):
    hospital_id: int
    answer: str
    grounded: bool
    citations: list[Citation]


class ToolContext(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: int = Field(gt=0)
    hospital_id: int = Field(gt=0)
    consultation_id: int | None = Field(default=None, gt=0)


class ListDepartmentsToolInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SearchKnowledgeToolInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=1, max_length=500)

    @field_validator("query")
    @classmethod
    def strip_query(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("查询内容不能为空")
        return value


class MatchDepartmentToolInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ToolExecutionResult(BaseModel):
    tool_name: str
    hospital_id: int
    data: dict[str, Any]

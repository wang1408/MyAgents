from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class AgentRunCitation(BaseModel):
    chunk_id: int
    document_id: int
    document: str
    section: str
    source_url: str
    verified_at: datetime | None = None


class AgentRunView(BaseModel):
    id: str
    status: str
    task_type: str
    decision_status: str | None
    review_verdict: str
    handoff_reason: str | None
    department_id: int | None = None
    citations: list[AgentRunCitation] = Field(default_factory=list)
    result: dict[str, Any] = Field(default_factory=dict)
    error_code: str | None
    created_at: datetime
    updated_at: datetime


class AgentRunEventView(BaseModel):
    sequence: int
    event_type: str
    payload: dict[str, Any]
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ReviewResolutionRequest(BaseModel):
    decision: Literal["approve", "reject"]
    note: str | None = Field(default=None, max_length=500)


class AgentReviewTaskView(BaseModel):
    id: int
    run_id: str
    hospital_id: int
    status: str
    reason: str
    resolution_note: str | None
    created_at: datetime
    resolved_at: datetime | None

    model_config = ConfigDict(from_attributes=True)

"""Pure decision contracts.  This module intentionally has no framework or DB imports."""

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class DecisionState(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    AWAITING_HUMAN = "awaiting_human"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ReviewVerdict(StrEnum):
    APPROVED = "approved"
    REJECTED = "rejected"
    PENDING = "pending"


class DecisionErrorCode(StrEnum):
    NO_EVIDENCE = "no_evidence"
    REVIEW_REJECTED = "review_rejected"
    RETRIEVAL_UNAVAILABLE = "retrieval_unavailable"
    INVALID_TASK = "invalid_task"
    RUNTIME_ERROR = "runtime_error"


@dataclass(frozen=True)
class DecisionTask:
    task_type: str
    subject_type: str
    subject_id: str
    user_id: int
    hospital_id: int
    query: str
    input_hash: str
    allowed_department_ids: frozenset[int]
    key_terms: frozenset[str]
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class RetrievalResult:
    evidence: tuple[Any, ...]
    source: str
    query_terms: tuple[str, ...]
    unavailable: bool = False


@dataclass(frozen=True)
class ReviewResult:
    verdict: ReviewVerdict
    department_id: int | None
    reason: str | None = None


@dataclass(frozen=True)
class DecisionResult:
    state: DecisionState
    verdict: ReviewVerdict
    department_id: int | None
    citations: tuple[Any, ...] = field(default_factory=tuple)
    handoff_reason: str | None = None
    error_code: DecisionErrorCode | None = None

"""Error contracts for the framework-free agent core."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Mapping

from ._immutability import freeze


class RunErrorCode(StrEnum):
    """Stable error categories understood by a runtime or API adapter."""

    INVALID_TASK = "invalid_task"
    INVALID_DECISION = "invalid_decision"
    INVALID_OBSERVATION = "invalid_observation"
    EVIDENCE_SCOPE_VIOLATION = "evidence_scope_violation"
    NO_PROGRESS = "no_progress"
    BUDGET_EXHAUSTED = "budget_exhausted"
    MODEL_ERROR = "model_error"
    TOOL_ERROR = "tool_error"
    RETRIEVAL_ERROR = "retrieval_error"
    MEMORY_ERROR = "memory_error"
    FACT_CHECK_FAILED = "fact_check_failed"
    TIMEOUT = "timeout"
    CANCELLED = "cancelled"
    INTERNAL_ERROR = "internal_error"


@dataclass(frozen=True, slots=True)
class RunError:
    """A serializable error value carried by an AgentResult."""

    code: RunErrorCode
    message: str
    retryable: bool = False
    details: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "code", RunErrorCode(self.code))
        if not self.message.strip():
            raise ValueError("error message must not be empty")
        object.__setattr__(self, "details", freeze(self.details))

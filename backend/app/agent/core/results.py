"""Terminal and verification result values for the core."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Mapping

from ._immutability import freeze, same_scope
from .decisions import Decision
from .errors import RunError, RunErrorCode
from .evidence import EvidenceSet
from .state import AgentState, Usage


class ResultStatus(StrEnum):
    COMPLETED = "completed"
    PARTIAL = "partial"
    AWAITING_HUMAN = "awaiting_human"
    FAILED = "failed"
    CANCELLED = "cancelled"

    completed = COMPLETED
    partial = PARTIAL
    awaiting_human = AWAITING_HUMAN
    failed = FAILED
    cancelled = CANCELLED


@dataclass(frozen=True, slots=True)
class FactCheckResult:
    """Structured output of an independent fact checker."""

    passed: bool
    violations: tuple[str, ...] = ()
    checked_evidence_ids: tuple[str, ...] = ()
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "violations", tuple(str(item) for item in self.violations))
        object.__setattr__(
            self,
            "checked_evidence_ids",
            tuple(str(item) for item in self.checked_evidence_ids),
        )
        object.__setattr__(self, "metadata", freeze(self.metadata))


@dataclass(frozen=True, slots=True)
class AgentResult:
    """The result returned after a run reaches a terminal boundary."""

    task_id: str
    status: ResultStatus | str
    state: AgentState
    answer: Any = None
    decision: Decision | None = None
    evidence: EvidenceSet | None = None
    error: RunError | None = None
    usage: Usage | None = None
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.task_id, str) or not self.task_id.strip():
            raise ValueError("task_id must not be empty")
        if not isinstance(self.state, AgentState):
            raise TypeError("state must be an AgentState")
        if self.task_id != self.state.task_id:
            raise ValueError("result task_id must match state.task_id")
        object.__setattr__(self, "status", ResultStatus(self.status))
        if self.decision is not None and not isinstance(self.decision, Decision):
            raise TypeError("decision must be a Decision or None")
        if self.evidence is not None:
            if not isinstance(self.evidence, EvidenceSet):
                raise TypeError("evidence must be an EvidenceSet or None")
            if (
                self.state.hospital_id is not None
                and self.evidence.hospital_id is not None
                and not same_scope(self.state.hospital_id, self.evidence.hospital_id)
            ):
                raise ValueError(
                    "result evidence hospital does not match the task hospital"
                )
        if self.error is not None and not isinstance(self.error, RunError):
            raise TypeError("error must be a RunError or None")
        object.__setattr__(self, "answer", freeze(self.answer))
        if self.usage is None:
            object.__setattr__(self, "usage", self.state.usage)
        elif not isinstance(self.usage, Usage):
            raise TypeError("usage must be a Usage or None")
        object.__setattr__(self, "metadata", freeze(self.metadata))

    @property
    def ok(self) -> bool:
        return self.status in {ResultStatus.COMPLETED, ResultStatus.PARTIAL}

    @property
    def error_code(self) -> RunErrorCode | None:
        return self.error.code if self.error is not None else None

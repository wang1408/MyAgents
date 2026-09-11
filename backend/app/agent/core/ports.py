"""Framework-neutral provider ports for the agent core."""

from __future__ import annotations

from typing import Any, Mapping, Protocol, runtime_checkable

from .decisions import Decision, ToolIntent
from .evidence import EvidenceSet
from .observations import Observation
from .results import FactCheckResult
from .state import AgentState
from .task import Task


@runtime_checkable
class ModelPort(Protocol):
    """Port through which a model proposes the next legal decision."""

    def decide(
        self,
        state: AgentState,
        *,
        context: Mapping[str, Any] | None = None,
    ) -> Decision:
        ...


@runtime_checkable
class ToolPort(Protocol):
    """Port for executing one runtime-approved tool intent."""

    def execute(self, intent: ToolIntent, *, state: AgentState) -> Observation:
        ...


@runtime_checkable
class RetrieverPort(Protocol):
    """Port for retrieving evidence inside an optional hospital scope."""

    def retrieve(
        self,
        query: str,
        *,
        hospital_id: str | int | None = None,
        limit: int = 10,
    ) -> EvidenceSet:
        ...


@runtime_checkable
class MemoryPort(Protocol):
    """Port for reading and writing memory through a runtime policy."""

    def read(self, task: Task, state: AgentState) -> Mapping[str, Any]:
        ...

    def write(self, task: Task, state: AgentState) -> None:
        ...


@runtime_checkable
class FactCheckerPort(Protocol):
    """Port for checking a draft against the current evidence set."""

    def check(self, draft: Any, evidence: EvidenceSet) -> FactCheckResult:
        ...

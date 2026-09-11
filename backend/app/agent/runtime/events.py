"""Append-only product events emitted by every agent run."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, Mapping, Protocol


class AgentEventType(StrEnum):
    RUN_STARTED = "run_started"
    CONTEXT_LOADED = "context_loaded"
    DECISION_MADE = "decision_made"
    TOOL_STARTED = "tool_started"
    TOOL_SUCCEEDED = "tool_succeeded"
    TOOL_FAILED = "tool_failed"
    OBSERVATION_APPLIED = "observation_applied"
    HUMAN_INPUT_REQUIRED = "human_input_required"
    RUN_COMPLETED = "run_completed"
    RUN_PARTIAL = "run_partial"
    RUN_FAILED = "run_failed"
    RUN_CANCELLED = "run_cancelled"


@dataclass(frozen=True, slots=True)
class AgentEvent:
    run_id: str
    sequence: int
    type: AgentEventType
    task_id: str
    occurred_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    payload: Mapping[str, Any] = field(default_factory=dict)


class EventSink(Protocol):
    async def append(self, event: AgentEvent) -> None: ...


class InMemoryEventSink:
    """Deterministic sink for tests and local development."""

    def __init__(self) -> None:
        self.events: list[AgentEvent] = []

    async def append(self, event: AgentEvent) -> None:
        expected = len([item for item in self.events if item.run_id == event.run_id]) + 1
        if event.sequence != expected:
            raise ValueError(
                f"event sequence must be contiguous for run {event.run_id}: "
                f"expected {expected}, got {event.sequence}"
            )
        self.events.append(event)

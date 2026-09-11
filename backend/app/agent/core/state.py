"""Immutable state snapshots for one agent task."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from ._immutability import freeze, same_scope
from .evidence import EvidenceSet
from .observations import FactUpdate, Message
from .task import RunBudget, Task


class StateStatus(StrEnum):
    ACTIVE = "active"
    AWAITING_HUMAN = "awaiting_human"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"

    active = ACTIVE
    awaiting_human = AWAITING_HUMAN
    completed = COMPLETED
    failed = FAILED
    cancelled = CANCELLED


@dataclass(frozen=True, slots=True)
class Usage:
    """Provider usage accumulated by observations.

    These counters are facts recorded by the core. Runtime decides whether
    another provider call is allowed by comparing them with RunBudget.
    """

    iterations: int = 0
    model_calls: int = 0
    tool_calls: int = 0
    retries: int = 0

    def __post_init__(self) -> None:
        for name in ("iterations", "model_calls", "tool_calls", "retries"):
            value = getattr(self, name)
            if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                raise ValueError(f"{name} must be a non-negative integer")


@dataclass(frozen=True, slots=True)
class AgentState:
    """The complete value-like state visible to one core run."""

    task: Task
    facts: Mapping[str, Any] = field(default_factory=dict)
    fact_provenance: Mapping[str, FactUpdate] = field(default_factory=dict)
    messages: tuple[Message, ...] = ()
    evidence: EvidenceSet | None = None
    iterations: int = 0
    model_calls: int = 0
    tool_calls: int = 0
    retries: int = 0
    no_progress_streak: int = 0
    no_progress_limit: int = 2
    last_progress_fingerprint: str | None = None
    last_observation_id: str | None = None
    status: StateStatus | str = StateStatus.ACTIVE

    def __post_init__(self) -> None:
        if not isinstance(self.task, Task):
            raise TypeError("task must be a Task")
        if not isinstance(self.facts, Mapping):
            raise TypeError("facts must be a mapping")
        object.__setattr__(self, "facts", freeze(self.facts))
        if not isinstance(self.fact_provenance, Mapping):
            raise TypeError("fact_provenance must be a mapping")
        for key, update in self.fact_provenance.items():
            if not isinstance(update, FactUpdate):
                raise TypeError("fact_provenance values must be FactUpdate values")
            if key not in self.facts:
                raise ValueError("fact_provenance cannot contain an absent fact")
        object.__setattr__(self, "fact_provenance", freeze(self.fact_provenance))

        if isinstance(self.messages, Message):
            messages: Sequence[Message] = (self.messages,)
        else:
            messages = tuple(self.messages)
        for message in messages:
            if not isinstance(message, Message):
                raise TypeError("messages must contain Message values")
        object.__setattr__(self, "messages", tuple(messages))

        if self.evidence is not None and not isinstance(self.evidence, EvidenceSet):
            raise TypeError("evidence must be an EvidenceSet or None")
        if self.evidence is not None:
            if (
                self.task.hospital_id is not None
                and self.evidence.hospital_id is not None
                and not same_scope(self.task.hospital_id, self.evidence.hospital_id)
            ):
                raise ValueError(
                    "state evidence hospital does not match the task hospital"
                )
            if (
                self.evidence.hospital_id is None
                and not self.evidence.items
                and self.task.hospital_id is not None
            ):
                object.__setattr__(
                    self,
                    "evidence",
                    EvidenceSet.empty(self.task.hospital_id),
                )

        for name in (
            "iterations",
            "model_calls",
            "tool_calls",
            "retries",
            "no_progress_streak",
        ):
            value = getattr(self, name)
            if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                raise ValueError(f"{name} must be a non-negative integer")
        if (
            not isinstance(self.no_progress_limit, int)
            or isinstance(self.no_progress_limit, bool)
            or self.no_progress_limit < 1
        ):
            raise ValueError("no_progress_limit must be a positive integer")
        object.__setattr__(self, "status", StateStatus(self.status))

    @property
    def task_id(self) -> str:
        return self.task.task_id

    @property
    def hospital_id(self) -> str | int | None:
        return self.task.hospital_id

    @property
    def budget(self) -> RunBudget:
        return self.task.budget

    @property
    def usage(self) -> Usage:
        return Usage(
            iterations=self.iterations,
            model_calls=self.model_calls,
            tool_calls=self.tool_calls,
            retries=self.retries,
        )

    @property
    def no_progress_reached(self) -> bool:
        return self.no_progress_streak >= self.no_progress_limit

    @property
    def is_terminal(self) -> bool:
        return self.status in {
            StateStatus.AWAITING_HUMAN,
            StateStatus.COMPLETED,
            StateStatus.FAILED,
            StateStatus.CANCELLED,
        }


def initial_state(task: Task, *, no_progress_limit: int = 2) -> AgentState:
    """Create an isolated initial snapshot for a task."""

    return AgentState(task=task, no_progress_limit=no_progress_limit)

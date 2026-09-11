"""Observations accepted by the deterministic state reducer."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from ._immutability import freeze
from .evidence import EvidenceItem, EvidenceSet


class FactOperation(StrEnum):
    SET = "set"
    REMOVE = "remove"

    set = SET
    remove = REMOVE


@dataclass(frozen=True, slots=True)
class FactUpdate:
    """One source-backed fact change carried by an observation."""

    key: str
    value: Any = None
    source: str = "observation"
    confidence: float | None = None
    operation: FactOperation | str = FactOperation.SET
    source_turn_id: str | None = None
    source_span: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.key, str) or not self.key.strip():
            raise ValueError("fact key must not be empty")
        object.__setattr__(self, "operation", FactOperation(self.operation))
        if self.confidence is not None and not 0 <= self.confidence <= 1:
            raise ValueError("fact confidence must be between zero and one")
        object.__setattr__(self, "value", freeze(self.value))


class EvidenceUpdateMode(StrEnum):
    REPLACE = "replace"
    MERGE = "merge"

    replace = REPLACE
    merge = MERGE


@dataclass(frozen=True, slots=True)
class Message:
    """A value-like conversation message."""

    role: str
    content: str
    message_id: str = ""
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.role, str) or not self.role.strip():
            raise ValueError("message role must not be empty")
        if not isinstance(self.content, str):
            raise TypeError("message content must be a string")
        object.__setattr__(self, "metadata", freeze(self.metadata))


def _fact_updates(value: Any) -> tuple[FactUpdate, ...]:
    if value is None:
        return ()
    if isinstance(value, Mapping):
        return tuple(FactUpdate(key=str(key), value=item) for key, item in value.items())
    if isinstance(value, FactUpdate):
        return (value,)
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise TypeError("facts must be a mapping or a sequence of FactUpdate values")
    updates: list[FactUpdate] = []
    for item in value:
        if isinstance(item, FactUpdate):
            updates.append(item)
        elif isinstance(item, Mapping):
            updates.append(FactUpdate(**item))
        else:
            raise TypeError("facts must contain FactUpdate values")
    return tuple(updates)


def _messages(value: Any) -> tuple[Message, ...]:
    if value is None:
        return ()
    if isinstance(value, Message):
        return (value,)
    if isinstance(value, str):
        return (Message(role="user", content=value),)
    if isinstance(value, Mapping):
        return (Message(**value),)
    if isinstance(value, bytes) or not isinstance(value, Sequence):
        raise TypeError("messages must be a Message or a sequence of Message values")
    result: list[Message] = []
    for item in value:
        if isinstance(item, Message):
            result.append(item)
        elif isinstance(item, str):
            result.append(Message(role="user", content=item))
        elif isinstance(item, Mapping):
            result.append(Message(**item))
        else:
            raise TypeError("messages must contain Message values")
    return tuple(result)


def _evidence(value: Any) -> EvidenceSet | None:
    if value is None or isinstance(value, EvidenceSet):
        return value
    if isinstance(value, EvidenceItem):
        return EvidenceSet(items=(value,))
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
        return EvidenceSet(items=tuple(value))
    raise TypeError("evidence must be an EvidenceSet or a sequence of EvidenceItem values")


@dataclass(frozen=True, slots=True)
class Observation:
    """The only input accepted by the deterministic state reducer.

    An observation may contain facts, evidence, messages, and usage deltas.
    It never contains an AgentState or a replacement state object.
    """

    observation_id: str = ""
    task_id: str | None = None
    kind: str = "generic"
    source: str = "unknown"
    facts: Any = ()
    evidence: EvidenceSet | None = None
    messages: Any = ()
    iteration_delta: int = 1
    model_calls: int = 0
    tool_calls: int = 0
    retries: int = 0
    evidence_mode: EvidenceUpdateMode | str = EvidenceUpdateMode.REPLACE
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.observation_id, str):
            raise TypeError("observation_id must be a string")
        if self.task_id is not None and (
            not isinstance(self.task_id, str) or not self.task_id.strip()
        ):
            raise ValueError("task_id must be empty or a non-empty string")
        if not isinstance(self.kind, str) or not self.kind.strip():
            raise ValueError("observation kind must not be empty")
        if not isinstance(self.source, str) or not self.source.strip():
            raise ValueError("observation source must not be empty")
        for name in ("iteration_delta", "model_calls", "tool_calls", "retries"):
            value = getattr(self, name)
            if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                raise ValueError(f"{name} must be a non-negative integer")
        object.__setattr__(self, "facts", _fact_updates(self.facts))
        object.__setattr__(self, "messages", _messages(self.messages))
        object.__setattr__(self, "evidence", _evidence(self.evidence))
        object.__setattr__(self, "evidence_mode", EvidenceUpdateMode(self.evidence_mode))
        object.__setattr__(self, "metadata", freeze(self.metadata))

    @property
    def iterations(self) -> int:
        return self.iteration_delta

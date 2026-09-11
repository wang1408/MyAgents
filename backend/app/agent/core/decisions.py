"""Legal decisions emitted by a model or another policy component."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Mapping

from ._immutability import freeze
from .errors import RunErrorCode
from .task import Task


class DecisionAction(StrEnum):
    """The complete set of actions a core run may request."""

    ASK_USER = "ask_user"
    CALL_TOOL = "call_tool"
    DRAFT_ANSWER = "draft_answer"
    REQUEST_HUMAN = "request_human"
    COMPLETE = "complete"

    # Lowercase aliases make the wire vocabulary convenient in Python too.
    ask_user = ASK_USER
    call_tool = CALL_TOOL
    draft_answer = DRAFT_ANSWER
    request_human = REQUEST_HUMAN
    complete = COMPLETE


DecisionKind = DecisionAction
DecisionType = DecisionAction


@dataclass(frozen=True, slots=True)
class Decision:
    """A model decision that carries no direct state mutation."""

    action: DecisionAction | str
    message: str | None = None
    tool_intent: ToolIntent | None = None
    answer: Any = None
    reason: str | None = None
    error_code: RunErrorCode | str | None = None
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        try:
            action = DecisionAction(self.action)
        except ValueError as exc:
            raise ValueError(f"unknown decision action: {self.action!r}") from exc
        object.__setattr__(self, "action", action)
        if self.error_code is not None:
            object.__setattr__(self, "error_code", RunErrorCode(self.error_code))
        object.__setattr__(self, "metadata", freeze(self.metadata))
        if self.answer is not None:
            object.__setattr__(self, "answer", freeze(self.answer))
        self.validate()

    def validate(self) -> None:
        """Reject incomplete or contradictory actions at the boundary."""

        if self.action is DecisionAction.ASK_USER:
            if not self.message or not self.message.strip():
                raise ValueError("ask_user requires a non-empty message")
            if self.tool_intent is not None or self.answer is not None:
                raise ValueError("ask_user cannot carry a tool intent or answer")
        elif self.action is DecisionAction.CALL_TOOL:
            if self.tool_intent is None:
                raise ValueError("call_tool requires a tool_intent")
            if self.answer is not None:
                raise ValueError("call_tool cannot carry an answer")
        elif self.action is DecisionAction.DRAFT_ANSWER:
            if self.answer is None:
                raise ValueError("draft_answer requires an answer")
            if self.tool_intent is not None:
                raise ValueError("draft_answer cannot carry a tool intent")
        elif self.action is DecisionAction.REQUEST_HUMAN:
            if not self.reason or not self.reason.strip():
                raise ValueError("request_human requires a reason")
            if self.tool_intent is not None or self.answer is not None:
                raise ValueError("request_human cannot carry a tool intent or answer")
        elif self.action is DecisionAction.COMPLETE:
            if self.tool_intent is not None:
                raise ValueError("complete cannot carry a tool intent")

    @classmethod
    def ask_user(cls, message: str, *, metadata: Mapping[str, Any] | None = None) -> Decision:
        return cls(
            action=DecisionAction.ASK_USER,
            message=message,
            metadata=metadata or {},
        )

    @classmethod
    def call_tool(cls, intent: ToolIntent) -> Decision:
        return cls(action=DecisionAction.CALL_TOOL, tool_intent=intent)

    @classmethod
    def draft_answer(
        cls,
        answer: Any,
        *,
        metadata: Mapping[str, Any] | None = None,
    ) -> Decision:
        return cls(
            action=DecisionAction.DRAFT_ANSWER,
            answer=answer,
            metadata=metadata or {},
        )

    @classmethod
    def request_human(
        cls,
        reason: str,
        *,
        metadata: Mapping[str, Any] | None = None,
    ) -> Decision:
        return cls(
            action=DecisionAction.REQUEST_HUMAN,
            reason=reason,
            metadata=metadata or {},
        )

    @classmethod
    def complete(
        cls,
        answer: Any = None,
        *,
        metadata: Mapping[str, Any] | None = None,
    ) -> Decision:
        return cls(
            action=DecisionAction.COMPLETE,
            answer=answer,
            metadata=metadata or {},
        )

    @property
    def kind(self) -> DecisionAction:
        return self.action

    @property
    def type(self) -> DecisionAction:
        return self.action

    @property
    def tool(self) -> ToolIntent | None:
        return self.tool_intent

    @property
    def draft(self) -> Any:
        return self.answer


@dataclass(frozen=True, slots=True)
class ToolIntent:
    """A validated request for a named, runtime-whitelisted tool."""

    name: str
    arguments: Mapping[str, Any] = field(default_factory=dict)
    call_id: str = ""
    idempotency_key: str | None = None
    timeout_seconds: float | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("tool name must not be empty")
        if not isinstance(self.arguments, Mapping):
            raise TypeError("tool arguments must be a mapping")
        object.__setattr__(self, "arguments", freeze(self.arguments))
        if self.timeout_seconds is not None and self.timeout_seconds <= 0:
            raise ValueError("tool timeout_seconds must be greater than zero")

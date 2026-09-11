"""Task and budget values used to start a core run."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping

from ._immutability import freeze


@dataclass(frozen=True, slots=True)
class RunBudget:
    """Limits declared by the domain and enforced by the runtime.

    The core stores and exposes these values but never decides whether a
    provider call may proceed. That decision belongs to Runtime.
    """

    max_iterations: int = 8
    max_model_calls: int = 4
    max_tool_calls: int = 8
    max_retries: int = 1
    timeout_seconds: float = 60.0

    def __post_init__(self) -> None:
        for name in (
            "max_iterations",
            "max_model_calls",
            "max_tool_calls",
            "max_retries",
        ):
            value = getattr(self, name)
            if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                raise ValueError(f"{name} must be a non-negative integer")
        if self.timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be greater than zero")


@dataclass(frozen=True, slots=True)
class Task:
    """Immutable input and scope for one agent run."""

    task_id: str
    task_type: str = "generic"
    input_text: str = ""
    session_id: str = ""
    user_id: str | int | None = None
    hospital_id: str | int | None = None
    budget: RunBudget = field(default_factory=RunBudget)
    allowed_tool_names: frozenset[str] = field(default_factory=frozenset)
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.task_id, str) or not self.task_id.strip():
            raise ValueError("task_id must not be empty")
        if not isinstance(self.task_type, str) or not self.task_type.strip():
            raise ValueError("task_type must not be empty")
        if not isinstance(self.input_text, str):
            raise TypeError("input_text must be a string")
        if not isinstance(self.budget, RunBudget):
            raise TypeError("budget must be a RunBudget")
        object.__setattr__(
            self,
            "allowed_tool_names",
            frozenset(str(name) for name in self.allowed_tool_names),
        )
        object.__setattr__(self, "metadata", freeze(self.metadata))

    @property
    def id(self) -> str:
        """Convenience alias for integrations that call the identifier id."""

        return self.task_id

    @property
    def max_iterations(self) -> int:
        return self.budget.max_iterations

    @property
    def max_model_calls(self) -> int:
        return self.budget.max_model_calls

    @property
    def max_tool_calls(self) -> int:
        return self.budget.max_tool_calls

    @property
    def max_retries(self) -> int:
        return self.budget.max_retries

    @property
    def timeout_seconds(self) -> float:
        return self.budget.timeout_seconds

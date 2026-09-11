"""Runtime-owned tool allowlist and execution adapter."""

from __future__ import annotations

import inspect
from collections.abc import Mapping
from typing import Any

from app.agent.core import AgentState, Observation, ToolIntent


class ToolNotAllowed(PermissionError):
    pass


class ToolRegistry:
    def __init__(self, tools: Mapping[str, Any] | None = None) -> None:
        self._tools = dict(tools or {})

    @property
    def names(self) -> frozenset[str]:
        return frozenset(self._tools)

    async def execute(self, intent: ToolIntent, *, state: AgentState) -> Observation:
        if intent.name not in state.task.allowed_tool_names:
            raise ToolNotAllowed(f"tool is not allowed for this task: {intent.name}")
        tool = self._tools.get(intent.name)
        if tool is None:
            raise ToolNotAllowed(f"tool is not registered: {intent.name}")

        execute = getattr(tool, "execute", tool)
        result = execute(intent, state=state)
        if inspect.isawaitable(result):
            result = await result
        if not isinstance(result, Observation):
            raise TypeError("tool must return an Observation")
        return result

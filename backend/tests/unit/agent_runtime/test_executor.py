from __future__ import annotations

import pytest

from app.agent.core import Decision, Message, Observation, RunBudget, Task, ToolIntent
from app.agent.runtime import AgentRuntime, InMemoryEventSink, RuntimePorts, ToolRegistry


pytestmark = pytest.mark.anyio


class SequenceModel:
    def __init__(self, decisions):
        self.decisions = list(decisions)

    async def decide(self, state, *, context=None):
        return self.decisions.pop(0)


class EvidenceTool:
    async def execute(self, intent, *, state):
        return Observation(
            kind="tool_result",
            source=intent.name,
            messages=(Message(role="tool", content="已取得院内科室资料"),),
        )


class NoProgressTool:
    async def execute(self, intent, *, state):
        return Observation(kind="empty_tool_result", source=intent.name)


def task(**overrides):
    values = {
        "task_id": "task-1",
        "allowed_tool_names": frozenset({"retrieve"}),
        "budget": RunBudget(max_iterations=4, max_model_calls=3, max_tool_calls=1),
    }
    values.update(overrides)
    return Task(**values)


async def test_minimal_loop_executes_allowed_tool_then_completes():
    model = SequenceModel(
        [
            Decision.call_tool(ToolIntent(name="retrieve", call_id="call-1")),
            Decision.complete("完成"),
        ]
    )
    events = InMemoryEventSink()
    runtime = AgentRuntime(
        RuntimePorts(model=model, tools=ToolRegistry({"retrieve": EvidenceTool()})),
        events=events,
    )

    result = await runtime.run(task(), run_id="run-1")

    assert result.ok
    assert result.answer == "完成"
    assert result.usage.model_calls == 2
    assert result.usage.tool_calls == 1
    assert [event.sequence for event in events.events] == list(range(1, len(events.events) + 1))
    assert {event.type.value for event in events.events} >= {
        "run_started",
        "tool_started",
        "tool_succeeded",
        "observation_applied",
        "run_completed",
    }


async def test_loop_stops_when_model_repeats_non_progressing_tool_output():
    model = SequenceModel(
        [
            Decision.call_tool(ToolIntent(name="retrieve")),
            Decision.call_tool(ToolIntent(name="retrieve")),
        ]
    )
    runtime = AgentRuntime(
        RuntimePorts(model=model, tools=ToolRegistry({"retrieve": NoProgressTool()}))
    )

    result = await runtime.run(
        task(budget=RunBudget(max_iterations=5, max_model_calls=4, max_tool_calls=2))
    )

    assert result.status.value == "failed"
    assert result.error_code.value == "no_progress"


async def test_tool_outside_task_allowlist_fails_closed():
    runtime = AgentRuntime(
        RuntimePorts(
            model=SequenceModel([Decision.call_tool(ToolIntent(name="retrieve"))]),
            tools=ToolRegistry({"retrieve": EvidenceTool()}),
        )
    )

    result = await runtime.run(task(allowed_tool_names=frozenset()))

    assert result.status.value == "failed"
    assert result.error_code.value == "tool_error"

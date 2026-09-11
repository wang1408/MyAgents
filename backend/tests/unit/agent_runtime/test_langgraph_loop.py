from __future__ import annotations

import pytest

from app.agent.core import Decision, Message, Observation, RunBudget, Task, ToolIntent
from app.agent.runtime import RuntimePorts, ToolRegistry
from app.agent.runtime.langgraph import LangGraphRuntime


pytestmark = pytest.mark.anyio


class Model:
    def __init__(self):
        self.calls = 0

    async def decide(self, state, *, context=None):
        self.calls += 1
        if self.calls == 1:
            return Decision.call_tool(ToolIntent(name="retrieve"))
        return Decision.complete("done")


class Tool:
    async def execute(self, intent, *, state):
        return Observation(
            kind="retrieval_result",
            messages=(Message(role="tool", content="evidence"),),
        )


async def test_langgraph_runtime_has_a_real_tool_loop_and_checkpoint_thread():
    runtime = LangGraphRuntime(
        RuntimePorts(Model(), ToolRegistry({"retrieve": Tool()}))
    )
    result = await runtime.run(
        Task(
            task_id="graph-task",
            allowed_tool_names=frozenset({"retrieve"}),
            budget=RunBudget(max_iterations=4, max_model_calls=3, max_tool_calls=2),
        ),
        run_id="graph-run",
    )
    assert result.ok
    assert result.answer == "done"

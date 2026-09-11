"""A real LangGraph execution adapter with a conditional decision loop."""

from __future__ import annotations

import inspect
from dataclasses import dataclass, replace
from time import monotonic
from typing import Any, Mapping, TypedDict
from uuid import uuid4

from app.agent.core import (
    AgentResult,
    AgentState,
    Decision,
    DecisionAction,
    Message,
    Observation,
    RunError,
    RunErrorCode,
    ResultStatus,
    StateStatus,
    Task,
    apply_observation,
    initial_state,
)

from ..cancellation import CancellationToken
from ..events import AgentEvent, AgentEventType, EventSink, InMemoryEventSink
from ..executor import AgentRuntime, RuntimePorts


class LangGraphRunState(TypedDict, total=False):
    core_state: AgentState
    context: Mapping[str, Any]
    decision: Decision | None
    result: AgentResult | None
    run_id: str
    sequence: int


@dataclass
class LangGraphRuntime:
    """Run the same Core contracts through a checkpointable StateGraph."""

    ports: RuntimePorts
    events: EventSink | None = None
    checkpointer: Any | None = None

    def __post_init__(self) -> None:
        self.events = self.events or InMemoryEventSink()
        if self.checkpointer is None:
            from langgraph.checkpoint.memory import MemorySaver

            self.checkpointer = MemorySaver()
        self._executor = AgentRuntime(self.ports, events=self.events)
        self._sequences: dict[str, int] = {}
        self._graph = self._build_graph()

    def _build_graph(self):
        from langgraph.graph import END, START, StateGraph

        builder = StateGraph(LangGraphRunState)
        builder.add_node("decide", self._decide_node)
        builder.add_node("dispatch", self._dispatch_node)
        builder.add_edge(START, "decide")
        builder.add_edge("decide", "dispatch")
        builder.add_conditional_edges(
            "dispatch",
            self._route_after_dispatch,
            {"continue": "decide", "end": END},
        )
        return builder.compile(checkpointer=self.checkpointer)

    async def run(
        self,
        task: Task,
        *,
        context: Mapping[str, Any] | None = None,
        state: AgentState | None = None,
        cancellation: CancellationToken | None = None,
        run_id: str | None = None,
    ) -> AgentResult:
        identifier = run_id or str(uuid4())
        self._sequences[identifier] = 0
        initial: LangGraphRunState = {
            "core_state": state or initial_state(task),
            "context": context or {},
            "decision": None,
            "result": None,
            "run_id": identifier,
            "sequence": 0,
            "started_at": monotonic(),
        }
        result = await self._graph.ainvoke(
            initial,
            config={"configurable": {"thread_id": identifier}},
        )
        final = result.get("result")
        if not isinstance(final, AgentResult):
            raise RuntimeError("LangGraph terminated without an AgentResult")
        return final

    async def _decide_node(self, state: LangGraphRunState) -> dict[str, Any]:
        current = state["core_state"]
        cancellation = CancellationToken()
        preflight = self._executor._preflight(
            current, cancellation, state.get("started_at", monotonic())
        )
        if preflight is not None:
            await self._emit(state, AgentEventType.RUN_FAILED, {"error_code": preflight.error_code.value if preflight.error_code else None})
            return {"result": preflight}
        try:
            decide = getattr(self.ports.model, "decide")
            value = decide(current, context=state.get("context") or {})
            if inspect.isawaitable(value):
                value = await value
            if not isinstance(value, Decision):
                raise TypeError("model must return a Decision")
        except Exception as exc:
            result = AgentRuntime._failed(
                current,
                RunErrorCode.MODEL_ERROR,
                "model decision failed",
                details={"exception_type": type(exc).__name__},
            )
            await self._emit(state, AgentEventType.RUN_FAILED, {"error_code": result.error_code.value})
            return {"result": result}
        await self._emit(state, AgentEventType.DECISION_MADE, {"action": value.action.value})
        return {"decision": value}

    async def _dispatch_node(self, state: LangGraphRunState) -> dict[str, Any]:
        result = state.get("result")
        if result is not None:
            return {}
        current = state["core_state"]
        decision = state["decision"]
        if decision is None:
            return {}
        if decision.action is DecisionAction.CALL_TOOL:
            assert decision.tool is not None
            try:
                raw = await self.ports.tools.execute(decision.tool, state=current)
                observation = replace(
                    raw,
                    task_id=current.task_id,
                    iteration_delta=max(1, raw.iteration_delta),
                    model_calls=raw.model_calls + 1,
                    tool_calls=raw.tool_calls + 1,
                )
                updated = apply_observation(current, observation)
                await self._emit(state, AgentEventType.OBSERVATION_APPLIED, {"kind": observation.kind})
                if updated.no_progress_reached:
                    result = AgentRuntime._failed(updated, RunErrorCode.NO_PROGRESS, "tool produced no semantic progress")
                    return {"core_state": updated, "result": result}
                return {"core_state": updated, "decision": None}
            except Exception as exc:
                result = AgentRuntime._failed(
                    current,
                    RunErrorCode.TOOL_ERROR,
                    "tool execution failed",
                    details={"exception_type": type(exc).__name__},
                )
                return {"result": result}

        observation = AgentRuntime._decision_observation(current, decision)
        updated = apply_observation(current, observation)
        await self._emit(state, AgentEventType.OBSERVATION_APPLIED, {"kind": observation.kind})
        result = self._executor._finish_decision(updated, decision)
        if result is not None:
            event_type = AgentEventType.HUMAN_INPUT_REQUIRED if result.status is ResultStatus.AWAITING_HUMAN else AgentEventType.RUN_COMPLETED
            await self._emit(state, event_type, {"status": result.status.value})
            return {"core_state": updated, "result": result}
        return {"core_state": updated, "decision": None}

    @staticmethod
    def _route_after_dispatch(state: LangGraphRunState) -> str:
        return "end" if state.get("result") is not None else "continue"

    async def _emit(self, state: LangGraphRunState, event_type: AgentEventType, payload: Mapping[str, Any]) -> None:
        if self.events is None:
            return
        sequence = self._sequences.get(state["run_id"], 0) + 1
        self._sequences[state["run_id"]] = sequence
        await self.events.append(
            AgentEvent(
                run_id=state["run_id"],
                sequence=sequence,
                type=event_type,
                task_id=state["core_state"].task_id,
                payload=payload,
            )
        )

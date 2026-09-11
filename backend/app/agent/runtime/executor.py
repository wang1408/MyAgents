"""Small, observable and bounded Agent Loop.

This executor is deliberately independent from LangGraph so the loop semantics
can be unit tested with fakes.  The LangGraph adapter uses the same decisions,
observations, budget rules and result contracts.
"""

from __future__ import annotations

import asyncio
import inspect
from dataclasses import dataclass, replace
from time import monotonic
from typing import Any, Mapping
from uuid import uuid4

from app.agent.core import (
    AgentResult,
    AgentState,
    Decision,
    DecisionAction,
    FactCheckerPort,
    Message,
    Observation,
    ResultStatus,
    RunError,
    RunErrorCode,
    StateStatus,
    Task,
    apply_observation,
    initial_state,
)

from .cancellation import CancellationToken
from .events import AgentEvent, AgentEventType, EventSink, InMemoryEventSink
from .tools import ToolNotAllowed, ToolRegistry


@dataclass(slots=True)
class RuntimePorts:
    model: Any
    tools: ToolRegistry
    fact_checker: FactCheckerPort | None = None


class AgentRuntime:
    """Execute the five legal decisions until a stable terminal result."""

    def __init__(
        self,
        ports: RuntimePorts,
        *,
        events: EventSink | None = None,
    ) -> None:
        self.ports = ports
        self.events = events or InMemoryEventSink()

    async def run(
        self,
        task: Task,
        *,
        context: Mapping[str, Any] | None = None,
        state: AgentState | None = None,
        cancellation: CancellationToken | None = None,
        run_id: str | None = None,
    ) -> AgentResult:
        current = state or initial_state(task)
        if current.task_id != task.task_id:
            raise ValueError("resumed state belongs to another task")
        token = cancellation or CancellationToken()
        identifier = run_id or str(uuid4())
        sequence = 0
        started = monotonic()

        async def emit(event_type: AgentEventType, payload: Mapping[str, Any] | None = None) -> None:
            nonlocal sequence
            sequence += 1
            await self.events.append(
                AgentEvent(
                    run_id=identifier,
                    sequence=sequence,
                    type=event_type,
                    task_id=task.task_id,
                    payload=payload or {},
                )
            )

        await emit(AgentEventType.RUN_STARTED, {"task_type": task.task_type})
        if context:
            await emit(AgentEventType.CONTEXT_LOADED, {"keys": sorted(context)})

        while True:
            terminal = self._preflight(current, token, started)
            if terminal is not None:
                event_type = {
                    ResultStatus.CANCELLED: AgentEventType.RUN_CANCELLED,
                    ResultStatus.FAILED: AgentEventType.RUN_FAILED,
                }[terminal.status]
                await emit(event_type, self._result_payload(terminal))
                return terminal

            try:
                decision = await self._decide(current, context)
            except Exception as exc:
                result = self._failed(
                    current,
                    RunErrorCode.MODEL_ERROR,
                    "model decision failed",
                    details={"exception_type": type(exc).__name__},
                )
                await emit(AgentEventType.RUN_FAILED, self._result_payload(result))
                return result

            await emit(
                AgentEventType.DECISION_MADE,
                {"action": decision.action.value, "tool": decision.tool.name if decision.tool else None},
            )

            if decision.action is DecisionAction.CALL_TOOL:
                current, result = await self._execute_tool(current, decision, emit)
                if result is not None:
                    return result
                continue

            observation = self._decision_observation(current, decision)
            current = apply_observation(current, observation)
            await emit(
                AgentEventType.OBSERVATION_APPLIED,
                {"kind": observation.kind, "no_progress_streak": current.no_progress_streak},
            )

            result = self._finish_decision(current, decision)
            if result is not None:
                event_type = {
                    ResultStatus.COMPLETED: AgentEventType.RUN_COMPLETED,
                    ResultStatus.PARTIAL: AgentEventType.RUN_PARTIAL,
                    ResultStatus.AWAITING_HUMAN: AgentEventType.HUMAN_INPUT_REQUIRED,
                    ResultStatus.FAILED: AgentEventType.RUN_FAILED,
                    ResultStatus.CANCELLED: AgentEventType.RUN_CANCELLED,
                }[result.status]
                await emit(event_type, self._result_payload(result))
                return result

            if current.no_progress_reached:
                result = self._failed(current, RunErrorCode.NO_PROGRESS, "agent made no semantic progress")
                await emit(AgentEventType.RUN_FAILED, self._result_payload(result))
                return result

    async def _decide(
        self, state: AgentState, context: Mapping[str, Any] | None
    ) -> Decision:
        decide = getattr(self.ports.model, "decide")
        result = decide(state, context=context)
        if inspect.isawaitable(result):
            result = await result
        if not isinstance(result, Decision):
            raise TypeError("model must return a Decision")
        return result

    async def _execute_tool(self, state: AgentState, decision: Decision, emit):
        assert decision.tool is not None
        if state.tool_calls >= state.budget.max_tool_calls:
            result = self._failed(state, RunErrorCode.BUDGET_EXHAUSTED, "tool-call budget exhausted")
            await emit(AgentEventType.RUN_FAILED, self._result_payload(result))
            return state, result
        await emit(AgentEventType.TOOL_STARTED, {"name": decision.tool.name, "call_id": decision.tool.call_id})
        try:
            raw = await self.ports.tools.execute(decision.tool, state=state)
        except Exception as exc:
            result = self._failed(
                state,
                RunErrorCode.TOOL_ERROR,
                "tool execution failed",
                details={"tool": decision.tool.name, "exception_type": type(exc).__name__},
            )
            await emit(AgentEventType.TOOL_FAILED, self._result_payload(result))
            await emit(AgentEventType.RUN_FAILED, self._result_payload(result))
            return state, result

        observation = replace(
            raw,
            task_id=state.task_id,
            iteration_delta=max(1, raw.iteration_delta),
            model_calls=raw.model_calls + 1,
            tool_calls=raw.tool_calls + 1,
        )
        updated = apply_observation(state, observation)
        await emit(AgentEventType.TOOL_SUCCEEDED, {"name": decision.tool.name, "call_id": decision.tool.call_id})
        await emit(
            AgentEventType.OBSERVATION_APPLIED,
            {"kind": observation.kind, "no_progress_streak": updated.no_progress_streak},
        )
        if updated.no_progress_reached:
            result = self._failed(updated, RunErrorCode.NO_PROGRESS, "tool produced no semantic progress")
            await emit(AgentEventType.RUN_FAILED, self._result_payload(result))
            return updated, result
        return updated, None

    @staticmethod
    def _decision_observation(state: AgentState, decision: Decision) -> Observation:
        messages: tuple[Message, ...] = ()
        if decision.action is DecisionAction.ASK_USER and decision.message:
            messages = (Message(role="assistant", content=decision.message),)
        elif decision.action in {DecisionAction.DRAFT_ANSWER, DecisionAction.COMPLETE}:
            if isinstance(decision.answer, str) and decision.answer:
                messages = (Message(role="assistant", content=decision.answer),)
        return Observation(
            task_id=state.task_id,
            kind=f"decision:{decision.action.value}",
            source="model",
            messages=messages,
            iteration_delta=1,
            model_calls=1,
            metadata={"decision": decision.action.value},
        )

    def _finish_decision(self, state: AgentState, decision: Decision) -> AgentResult | None:
        if decision.action is DecisionAction.ASK_USER:
            state = replace(state, status=StateStatus.AWAITING_HUMAN)
            return AgentResult(task_id=state.task_id, status=ResultStatus.AWAITING_HUMAN, state=state, decision=decision)
        if decision.action is DecisionAction.REQUEST_HUMAN:
            state = replace(state, status=StateStatus.AWAITING_HUMAN)
            return AgentResult(task_id=state.task_id, status=ResultStatus.AWAITING_HUMAN, state=state, decision=decision)
        if decision.action is DecisionAction.DRAFT_ANSWER:
            if self.ports.fact_checker is not None and state.evidence is not None:
                check = self.ports.fact_checker.check(decision.answer, state.evidence)
                if not check.passed:
                    state = replace(state, status=StateStatus.AWAITING_HUMAN)
                    return AgentResult(
                        task_id=state.task_id,
                        status=ResultStatus.PARTIAL,
                        state=state,
                        answer=decision.answer,
                        decision=decision,
                        evidence=state.evidence,
                        error=RunError(
                            RunErrorCode.FACT_CHECK_FAILED,
                            "draft did not pass evidence verification",
                            details={"violations": check.violations},
                        ),
                    )
            state = replace(state, status=StateStatus.COMPLETED)
            return AgentResult(
                task_id=state.task_id,
                status=ResultStatus.COMPLETED,
                state=state,
                answer=decision.answer,
                decision=decision,
                evidence=state.evidence,
            )
        if decision.action is DecisionAction.COMPLETE:
            state = replace(state, status=StateStatus.COMPLETED)
            return AgentResult(
                task_id=state.task_id,
                status=ResultStatus.COMPLETED,
                state=state,
                answer=decision.answer,
                decision=decision,
                evidence=state.evidence,
            )
        return None

    @staticmethod
    def _preflight(state: AgentState, token: CancellationToken, started: float) -> AgentResult | None:
        if token.cancelled:
            cancelled = replace(state, status=StateStatus.CANCELLED)
            return AgentResult(
                task_id=state.task_id,
                status=ResultStatus.CANCELLED,
                state=cancelled,
                error=RunError(RunErrorCode.CANCELLED, "run was cancelled"),
            )
        if monotonic() - started >= state.budget.timeout_seconds:
            return AgentRuntime._failed(state, RunErrorCode.TIMEOUT, "run timed out")
        if state.iterations >= state.budget.max_iterations:
            return AgentRuntime._failed(state, RunErrorCode.BUDGET_EXHAUSTED, "iteration budget exhausted")
        if state.model_calls >= state.budget.max_model_calls:
            return AgentRuntime._failed(state, RunErrorCode.BUDGET_EXHAUSTED, "model-call budget exhausted")
        return None

    @staticmethod
    def _failed(
        state: AgentState,
        code: RunErrorCode,
        message: str,
        *,
        details: Mapping[str, Any] | None = None,
    ) -> AgentResult:
        failed = replace(state, status=StateStatus.FAILED)
        return AgentResult(
            task_id=failed.task_id,
            status=ResultStatus.FAILED,
            state=failed,
            error=RunError(code, message, details=details or {}),
        )

    @staticmethod
    def _result_payload(result: AgentResult) -> Mapping[str, Any]:
        return {
            "status": result.status.value,
            "error_code": result.error_code.value if result.error_code else None,
            "usage": {
                "iterations": result.usage.iterations,
                "model_calls": result.usage.model_calls,
                "tool_calls": result.usage.tool_calls,
                "retries": result.usage.retries,
            },
        }

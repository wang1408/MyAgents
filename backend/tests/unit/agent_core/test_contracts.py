from __future__ import annotations

from typing import Any

import pytest

from app.agent.core import (
    AgentCore,
    AgentResult,
    AgentState,
    Decision,
    DecisionAction,
    EvidenceItem,
    EvidenceSet,
    FactCheckerPort,
    FactCheckResult,
    MemoryPort,
    ModelPort,
    Observation,
    RetrieverPort,
    ResultStatus,
    RunBudget,
    RunErrorCode,
    Task,
    ToolIntent,
    ToolPort,
    apply_observation,
    initial_state,
)


def make_task(*, hospital_id: int | None = 7) -> Task:
    return Task(
        task_id="task-1",
        task_type="preconsultation",
        input_text="持续咳嗽",
        session_id="session-1",
        user_id=11,
        hospital_id=hospital_id,
        budget=RunBudget(
            max_iterations=5,
            max_model_calls=2,
            max_tool_calls=3,
            max_retries=1,
            timeout_seconds=10,
        ),
    )


def test_all_decision_actions_are_explicit_and_legal() -> None:
    intent = ToolIntent(name="knowledge_search", arguments={"query": "咳嗽"})
    decisions = (
        Decision.ask_user("还持续多久？"),
        Decision.call_tool(intent),
        Decision.draft_answer({"department": "呼吸科"}),
        Decision.request_human("证据不足，需要人工核实"),
        Decision.complete({"department": "呼吸科"}),
    )

    assert {decision.action for decision in decisions} == set(DecisionAction)
    assert decisions[1].tool_intent == intent
    assert not hasattr(decisions[0], "facts")
    assert not hasattr(decisions[0], "state")

    with pytest.raises(ValueError, match="tool_intent"):
        Decision(action=DecisionAction.CALL_TOOL)
    with pytest.raises(ValueError, match="message"):
        Decision(action=DecisionAction.ASK_USER)
    with pytest.raises(ValueError, match="answer"):
        Decision(action=DecisionAction.DRAFT_ANSWER)
    with pytest.raises(ValueError, match="reason"):
        Decision(action=DecisionAction.REQUEST_HUMAN)
    with pytest.raises(ValueError, match="unknown"):
        Decision(action="mutate_state")


def test_core_values_include_runtime_budget_fields_and_result_contract() -> None:
    task = make_task()
    state = initial_state(task)
    result = AgentResult(
        task_id=task.task_id,
        status=ResultStatus.COMPLETED,
        state=state,
        answer={"ok": True},
    )

    assert task.max_iterations == 5
    assert task.max_model_calls == 2
    assert task.max_tool_calls == 3
    assert result.ok
    assert result.usage == state.usage
    assert RunErrorCode.NO_PROGRESS.value == "no_progress"


def test_provider_ports_are_runtime_checkable_without_framework_imports() -> None:
    class FakeModel:
        def decide(self, state: AgentState, *, context: dict[str, Any] | None = None) -> Decision:
            return Decision.complete()

    class FakeTool:
        def execute(self, intent: ToolIntent, *, state: AgentState) -> Observation:
            return Observation(task_id=state.task_id, source="tool")

    class FakeRetriever:
        def retrieve(
            self,
            query: str,
            *,
            hospital_id: int | None = None,
            limit: int = 10,
        ) -> EvidenceSet:
            return EvidenceSet.empty(hospital_id)

    class FakeMemory:
        def read(self, task: Task, state: AgentState) -> dict[str, Any]:
            return {}

        def write(self, task: Task, state: AgentState) -> None:
            return None

    class FakeFactChecker:
        def check(self, draft: Any, evidence: EvidenceSet) -> FactCheckResult:
            return FactCheckResult(passed=True)

    assert isinstance(FakeModel(), ModelPort)
    assert isinstance(FakeTool(), ToolPort)
    assert isinstance(FakeRetriever(), RetrieverPort)
    assert isinstance(FakeMemory(), MemoryPort)
    assert isinstance(FakeFactChecker(), FactCheckerPort)


def test_agent_core_only_proposes_decisions_and_reduces_observations() -> None:
    class FakeModel:
        def decide(self, state: AgentState, *, context: dict[str, Any] | None = None) -> Decision:
            return Decision.ask_user("请补充症状持续时间")

    state = initial_state(make_task())
    core = AgentCore(FakeModel())

    decision = core.decide(state, context={"source": "unit-test"})
    updated = core.observe(
        state,
        Observation(task_id=state.task_id, facts={"duration_days": 2}),
    )

    assert decision.action is DecisionAction.ASK_USER
    assert state.facts == {}
    assert updated.facts == {"duration_days": 2}


def test_result_and_evidence_keep_the_task_hospital_scope() -> None:
    task = make_task(hospital_id=7)
    state = initial_state(task)
    foreign = EvidenceItem(
        evidence_id="foreign-1",
        hospital_id=8,
        content="另一家医院的内容",
    )

    with pytest.raises(ValueError, match="different hospitals"):
        EvidenceSet(hospital_id=7, items=(foreign,))

    with pytest.raises(ValueError, match="result evidence"):
        AgentResult(
            task_id=task.task_id,
            status=ResultStatus.COMPLETED,
            state=state,
            evidence=EvidenceSet(hospital_id=8),
        )

    assert state.evidence is None
    assert state.hospital_id == 7

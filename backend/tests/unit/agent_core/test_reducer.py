from __future__ import annotations

import pytest

from app.agent.core import (
    AgentState,
    EvidenceItem,
    EvidenceSet,
    FactOperation,
    FactUpdate,
    Message,
    Observation,
    ObservationTaskMismatch,
    RunBudget,
    Task,
    apply_observation,
    initial_state,
    is_no_progress,
    no_progress_reached,
    semantic_fingerprint,
    would_make_progress,
)
from app.agent.core.reducer import EvidenceScopeViolation


def make_task(*, task_id: str = "task-1", hospital_id: int | None = 7) -> Task:
    return Task(
        task_id=task_id,
        input_text="用户输入",
        hospital_id=hospital_id,
        budget=RunBudget(max_iterations=4, max_model_calls=2, max_tool_calls=2),
    )


def test_observation_is_the_only_state_transition_and_does_not_mutate_input() -> None:
    task = make_task()
    state = initial_state(task)
    evidence = EvidenceSet(
        hospital_id=7,
        query="持续咳嗽",
        items=(
            EvidenceItem(
                evidence_id="e-1",
                hospital_id=7,
                content="呼吸科接诊咳嗽相关症状。",
                score=0.91,
            ),
        ),
    )
    observation = Observation(
        observation_id="obs-1",
        task_id=task.task_id,
        kind="retrieval_result",
        source="retriever",
        facts=(
            FactUpdate(
                key="symptom",
                value=["咳嗽"],
                source="user_turn:1",
                source_turn_id="turn-1",
                source_span="我咳嗽",
            ),
        ),
        evidence=evidence,
        messages=(Message(role="user", content="我咳嗽"),),
        iteration_delta=2,
        model_calls=1,
        tool_calls=1,
    )

    updated = apply_observation(state, observation)

    assert state.facts == {}
    assert state.messages == ()
    assert state.evidence is None
    assert state.iterations == 0
    assert updated.facts == {"symptom": ("咳嗽",)}
    assert updated.fact_provenance["symptom"].source_turn_id == "turn-1"
    assert updated.messages == (Message(role="user", content="我咳嗽"),)
    assert updated.evidence == evidence
    assert updated.iterations == 2
    assert updated.model_calls == 1
    assert updated.tool_calls == 1
    assert updated.no_progress_streak == 0

    with pytest.raises(TypeError, match="immutable"):
        updated.facts["new"] = "value"
    with pytest.raises(TypeError):
        updated.facts["symptom"][0] = "changed"
    with pytest.raises(AttributeError):
        updated.iterations = 99


def test_state_isolation_between_runs_and_task_identity_validation() -> None:
    first = initial_state(make_task(task_id="first"))
    second = initial_state(make_task(task_id="second"))

    updated = apply_observation(
        first,
        Observation(task_id="first", facts={"symptom": "咳嗽"}),
    )

    assert first.facts == {}
    assert second.facts == {}
    assert updated.facts == {"symptom": "咳嗽"}
    assert first.task_id != second.task_id

    with pytest.raises(ObservationTaskMismatch):
        apply_observation(
            first,
            Observation(task_id="second", facts={"symptom": "发热"}),
        )


def test_remove_fact_is_deterministic_and_only_observation_can_apply_it() -> None:
    state = apply_observation(
        initial_state(make_task()),
        Observation(task_id="task-1", facts={"symptom": "咳嗽", "days": 3}),
    )
    removed = apply_observation(
        state,
        Observation(
            task_id="task-1",
            facts=(
                FactUpdate(
                    key="symptom",
                    operation=FactOperation.REMOVE,
                    source="user_correction",
                ),
            ),
            iteration_delta=0,
        ),
    )

    assert state.facts == {"symptom": "咳嗽", "days": 3}
    assert removed.facts == {"days": 3}
    assert "symptom" not in removed.fact_provenance
    assert removed.iterations == state.iterations


def test_evidence_cannot_cross_hospitals_when_reduced() -> None:
    state = initial_state(make_task(hospital_id=7))
    foreign = EvidenceSet(
        hospital_id=8,
        items=(
            EvidenceItem(
                evidence_id="e-foreign",
                hospital_id=8,
                content="不属于当前医院的证据",
            ),
        ),
    )

    with pytest.raises(EvidenceScopeViolation, match="task hospital"):
        apply_observation(
            state,
            Observation(task_id=state.task_id, evidence=foreign),
        )


def test_no_progress_is_based_on_semantic_change_and_has_a_streak() -> None:
    state = initial_state(make_task(), no_progress_limit=2)
    empty = Observation(task_id=state.task_id, source="model", iteration_delta=1)

    assert not would_make_progress(state, empty)
    assert is_no_progress(state, empty)
    first = apply_observation(state, empty)
    assert first.no_progress_streak == 1
    assert not no_progress_reached(first)

    second = apply_observation(first, empty)
    assert second.no_progress_streak == 2
    assert no_progress_reached(second)
    assert is_no_progress(second)

    progress = Observation(
        task_id=state.task_id,
        source="user",
        facts={"symptom": "咳嗽"},
        messages=(Message(role="user", content="我在咳嗽"),),
    )
    assert would_make_progress(second, progress)
    after_progress = apply_observation(second, progress)
    assert after_progress.no_progress_streak == 0
    assert not after_progress.no_progress_reached
    assert semantic_fingerprint(after_progress) != semantic_fingerprint(second)

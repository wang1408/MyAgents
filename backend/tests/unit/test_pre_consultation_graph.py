from __future__ import annotations

import pytest

from app.agent.pre_consultation.graph import PreConsultationGraph
from app.agent.pre_consultation.provider import CollectionOutput


pytestmark = pytest.mark.anyio


class FakeProvider:
    def __init__(self, output: CollectionOutput):
        self.output = output
        self.calls = 0

    async def acollect(self, *, messages, structured_state):
        self.calls += 1
        return self.output


class ContextAwareProvider(FakeProvider):
    def __init__(self, output: CollectionOutput):
        super().__init__(output)
        self.context = None

    async def acollect(self, *, messages, structured_state, context):
        self.context = context
        return self.output


def messages(content: str):
    return [{"role": "user", "content": content}]


async def test_graph_runs_context_safety_validation_reconciliation_and_question_gate():
    provider = FakeProvider(
        CollectionOutput(
            extracted_state={"chief_complaint": "咳嗽", "duration": "3天"},
            missing_fields=["onset"],
            follow_up_questions=["什么时候开始？"],
        )
    )
    result = await PreConsultationGraph(provider).ainvoke(
        messages=messages("我咳嗽三天"),
        structured_state={},
        turn_id="turn-1",
    )

    assert provider.calls == 1
    assert result.output.extracted_state["chief_complaint"] == "咳嗽"
    assert result.output.extracted_state["duration"] == "3天"
    assert result.output.missing_fields[0] == "onset"
    assert result.output.follow_up_questions == ["什么时候开始？"]
    assert result.context is not None
    assert result.context["skill"]["name"] == "preconsult-collect"
    assert result.typed_proposals


async def test_graph_emergency_branch_does_not_call_model():
    provider = FakeProvider(
        CollectionOutput(
            extracted_state={},
            missing_fields=["chief_complaint"],
            follow_up_questions=["请描述不适"],
        )
    )
    result = await PreConsultationGraph(provider).ainvoke(
        messages=messages("我现在胸痛并且呼吸困难"),
        structured_state={},
        turn_id="turn-2",
    )

    assert provider.calls == 0
    assert result.risk_matches
    assert "立即就医" in (result.output.assistant_reply or "")


async def test_graph_injects_bounded_context_into_context_aware_provider():
    provider = ContextAwareProvider(
        CollectionOutput(
            extracted_state={"chief_complaint": "胃部不适"},
            missing_fields=["onset"],
            follow_up_questions=["什么时候开始？"],
        )
    )
    result = await PreConsultationGraph(provider).ainvoke(
        messages=messages("胃部不适"), structured_state={}, turn_id="turn-context"
    )

    assert result.context is not None
    assert provider.context is not None
    assert provider.context["current_input"] == "胃部不适"
    assert provider.context["skill"]["id"] == "preconsult.collect.v1"


async def test_graph_uses_deterministic_fallback_when_provider_is_unavailable():
    class BrokenProvider:
        async def acollect(self, *, messages, structured_state):
            raise RuntimeError("unavailable")

    def fallback(state, current):
        return CollectionOutput(
            extracted_state={**state, "chief_complaint": current},
            missing_fields=["onset"],
            follow_up_questions=["何时开始？"],
        )

    result = await PreConsultationGraph(BrokenProvider(), fallback=fallback).ainvoke(
        messages=messages("胃部不适"), structured_state={}, turn_id="turn-3"
    )

    assert result.degraded is True
    assert result.output.extracted_state["chief_complaint"] == "胃部不适"

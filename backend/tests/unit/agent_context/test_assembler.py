from app.agent.context import ContextAssembler


def test_context_keeps_current_input_facts_skill_and_evidence() -> None:
    context = ContextAssembler().assemble(
        system_policy="Only collect supported fields.",
        task={"type": "preconsultation"},
        current_input="咳嗽三天",
        confirmed_facts=[{"fact_id": "f1", "field": "duration", "value": "三天"}],
        skill={"id": "preconsult.collect.v1", "version": "1.0.0"},
        evidence=[{"evidence_id": "e1", "content": "呼吸科接诊持续咳嗽"}],
    )

    assert context.current_input == "咳嗽三天"
    assert context.confirmed_facts[0]["fact_id"] == "f1"
    assert context.skill["id"] == "preconsult.collect.v1"
    assert context.evidence[0]["evidence_id"] == "e1"
    assert {(source.kind, source.source_id) for source in context.provenance} >= {
        ("current_input", "current"),
        ("fact", "f1"),
        ("evidence", "e1"),
    }


def test_context_trims_old_history_without_dropping_current_input() -> None:
    context = ContextAssembler(max_history_messages=2).assemble(
        system_policy="policy",
        task={"type": "preconsultation"},
        current_input="当前输入",
        recent_messages=[
            {"role": "user", "content": "old"},
            {"role": "assistant", "content": "middle"},
            {"role": "user", "content": "new"},
        ],
        skill={"id": "preconsult.collect.v1"},
    )

    assert [item["content"] for item in context.recent_messages] == ["middle", "new"]
    assert context.current_input == "当前输入"


def test_context_limits_evidence_before_model_adapter() -> None:
    context = ContextAssembler(max_evidence_items=2).assemble(
        system_policy="policy",
        task={"type": "routing"},
        current_input="route",
        skill={"id": "department.route.v1"},
        evidence=[{"evidence_id": f"e{index}"} for index in range(4)],
    )

    assert [item["evidence_id"] for item in context.evidence] == ["e0", "e1"]

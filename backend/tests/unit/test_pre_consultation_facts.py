from __future__ import annotations

import pytest

from app.agent.pre_consultation.facts import (
    DurationValue,
    FactKey,
    FactLedger,
    FactProvenance,
    FactProposal,
    FactStatus,
    SeverityValue,
    Trend,
    proposals_from_mapping,
)


def test_mapping_is_normalized_to_typed_values_with_provenance():
    proposals = proposals_from_mapping(
        {
            "chief_complaint": "咳嗽",
            "duration": "持续3天",
            "severity": "4分",
            "trend": "无明显变化",
            "associated_symptoms": "无",
        },
        source="model",
        turn_id="turn-1",
    )
    ledger = FactLedger().reconcile(proposals)

    assert isinstance(ledger.facts[FactKey.DURATION].value, DurationValue)
    assert ledger.facts[FactKey.DURATION].value.amount == 3
    assert isinstance(ledger.facts[FactKey.SEVERITY].value, SeverityValue)
    assert ledger.facts[FactKey.TREND].value is Trend.STABLE
    assert ledger.facts[FactKey.ASSOCIATED_SYMPTOMS].value == ()
    assert ledger.facts[FactKey.CHIEF_COMPLAINT].provenance.turn_id == "turn-1"


def test_confirmed_fact_cannot_be_overwritten_by_later_model_proposal():
    first = FactLedger().reconcile(
        proposals_from_mapping({"chief_complaint": "咳嗽"}, source="model", turn_id="1")
    )
    confirmed = first.confirm({"chief_complaint": "胸闷"}, turn_id="2")
    final = confirmed.reconcile(
        proposals_from_mapping({"chief_complaint": "头痛"}, source="model", turn_id="3")
    )

    assert final.facts[FactKey.CHIEF_COMPLAINT].value == "胸闷"
    assert final.facts[FactKey.CHIEF_COMPLAINT].status is FactStatus.CONFIRMED


def test_invalid_duration_is_not_silently_stored_as_a_string():
    proposals = proposals_from_mapping(
        {"duration": "有一阵子"}, source="model", turn_id="1"
    )
    assert proposals == ()


def test_fact_proposal_rejects_wrong_typed_value():
    with pytest.raises(ValueError, match="does not match"):
        FactProposal(
            key=FactKey.DURATION,
            value="3天",
            provenance=FactProvenance(source="model", turn_id="1"),
        )

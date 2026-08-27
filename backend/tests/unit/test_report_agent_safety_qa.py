"""Independent safety tests for the isolated report interpretation Agent."""

from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from app.agents.report_interpretation.agent import ReportAgent
from app.agents.report_interpretation.providers import ReportAgentOutput


@pytest.mark.parametrize(
    "unsafe",
    [
        "根据报告可以确诊为肺炎。",
        "建议服用阿司匹林。",
        "请服用布洛芬。",
        "阿司匹林每次100mg，每日两次。",
        "建议使用布洛芬缓解症状。",
        "请立即停药。",
        "处方如下。",
    ],
)
def test_report_provider_output_rejects_diagnosis_drug_dose_and_stop_advice(
    unsafe,
) -> None:
    with pytest.raises(ValidationError):
        ReportAgentOutput(interpretation=unsafe)


def test_report_agent_tool_surface_is_independent_from_preconsultation() -> None:
    assert ReportAgent.TOOL_WHITELIST == {
        "interpret_confirmed_report",
        "match_followup_department",
    }
    assert ReportAgent.TOOL_WHITELIST.isdisjoint(
        {
            "collect_symptoms",
            "confirm_consultation_summary",
            "check_red_flags",
            "match_hospital_department",
        }
    )


class AuditRepository:
    def __init__(self):
        self.runs = []

    def add_agent_run(self, **values):
        self.runs.append(values)


class UnsafeRuntimeProvider:
    name = "unsafe-test-provider"

    def interpret(self, evidence):
        del evidence
        return SimpleNamespace(interpretation="患者就是肺癌，应使用布洛芬。")


def test_report_agent_revalidates_runtime_provider_output_and_falls_back() -> None:
    repository = AuditRepository()
    agent = ReportAgent(UnsafeRuntimeProvider(), repository)
    fallback = "指标高于报告参考范围，请咨询医生。"
    result = agent.explain(
        report_id=1,
        user_id=2,
        evidence=[{"source_text": "指标 11 U/L 参考范围 1-10"}],
        fallback=fallback,
    )
    assert result == fallback
    assert repository.runs[0]["status"] == "degraded"
    assert repository.runs[0]["error_code"] == "REPORT_AGENT_FALLBACK"


class UngroundedNumberProvider:
    name = "number-test-provider"

    def interpret(self, evidence):
        del evidence
        return SimpleNamespace(interpretation="该指标为999，建议请医生核对。")


def test_report_agent_rejects_numeric_fact_not_present_in_confirmed_evidence() -> None:
    repository = AuditRepository()
    fallback = "安全模板"
    result = ReportAgent(UngroundedNumberProvider(), repository).explain(
        1,
        2,
        [{"source_text": "指标 11 U/L 参考范围 1-10"}],
        fallback,
    )
    assert result == fallback
    assert repository.runs[0]["status"] == "degraded"

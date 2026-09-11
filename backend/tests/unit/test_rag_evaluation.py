from __future__ import annotations

from app.agent.department_route import DepartmentRouteDraft
from scripts.evaluate_rag import evaluate_cases


def test_evaluation_executes_injected_retriever_and_model_draft():
    rows = [
        {"query": "咳嗽", "hospital_id": 1, "expected_chunk_ids": [10]},
        {"query": "胸痛", "hospital_id": 1, "expected_chunk_ids": [20]},
        {"query": "未知", "hospital_id": 1, "expected_chunk_ids": [], "expect_no_evidence": True},
    ]
    calls = []

    def retrieve(row):
        calls.append(row["query"])
        return {"咳嗽": [{"chunk_id": 10}], "胸痛": [{"chunk_id": 20}], "未知": []}[row["query"]]

    def draft(row, evidence):
        if not evidence:
            return None
        return DepartmentRouteDraft(
            department_id=7,
            reason="supported",
            citation_ids=[evidence[0]["chunk_id"]],
            confidence=0.8,
        )

    metrics = evaluate_cases(rows, retrieve, draft)

    assert calls == ["咳嗽", "胸痛", "未知"]
    assert metrics["recall_at_5"] == 2 / 3
    assert metrics["citation_precision"] == 1
    assert metrics["no_evidence_safe_rate"] == 1

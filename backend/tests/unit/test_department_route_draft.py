from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace

from app.agent.department_route import DepartmentRouteFactChecker, DepartmentRouteDraft
from app.agent.decision.core import DecisionTask, RetrievalResult
from app.agent.rag.engine import RagEvidence


def _task() -> DecisionTask:
    return DecisionTask(
        task_type="preconsultation_department",
        subject_type="consultation",
        subject_id="1",
        user_id=1,
        hospital_id=10,
        query="咳嗽",
        input_hash="hash",
        allowed_department_ids=frozenset({30}),
        key_terms=frozenset({"咳嗽"}),
    )


def _retrieval():
    document = SimpleNamespace(
        hospital_id=10,
        title="呼吸科接诊范围",
        source_url="https://hospital.example/dept",
        verified_at=datetime.now(UTC),
    )
    chunk = SimpleNamespace(
        id=101,
        hospital_id=10,
        department_id=30,
        content="接诊咳嗽、咳痰等呼吸系统症状。",
        section="呼吸科",
        parent_section="呼吸科",
        document=document,
    )
    return RetrievalResult((RagEvidence(chunk, 0.91),), "hybrid_rrf", ("咳嗽",))


def test_fact_checker_accepts_only_retrieved_verified_department_citations():
    draft = DepartmentRouteDraft(
        department_id=30,
        reason="资料支持",
        citation_ids=[101],
        confidence=0.86,
    )
    checked = DepartmentRouteFactChecker().check(_task(), _retrieval(), draft)
    assert checked.passed


def test_fact_checker_rejects_model_created_department_or_foreign_citation():
    draft = DepartmentRouteDraft(
        department_id=999,
        reason="模型猜测",
        citation_ids=[999],
        confidence=0.99,
    )
    checked = DepartmentRouteFactChecker().check(_task(), _retrieval(), draft)
    assert not checked.passed
    assert len(checked.violations) >= 2

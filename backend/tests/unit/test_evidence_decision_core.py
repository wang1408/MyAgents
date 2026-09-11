from types import SimpleNamespace

from app.agent.decision.core import DecisionTask, RetrievalResult, ReviewVerdict
from app.agent.decision.reviewer import EvidenceSafetyReviewer
from app.agent.rag.engine import RagEvidence
from app.agent.rag.ingestion import split_knowledge_text


def _task() -> DecisionTask:
    return DecisionTask(
        task_type="preconsultation_department", subject_type="consultation", subject_id="1",
        user_id=1, hospital_id=10, query="持续咳嗽", input_hash="a" * 64,
        allowed_department_ids=frozenset({30}), key_terms=frozenset({"咳嗽"}),
    )


def test_reviewer_requires_current_hospital_verified_department_evidence() -> None:
    document = SimpleNamespace(hospital_id=10, source_url="https://hospital.example/dept", verified_at=object())
    chunk = SimpleNamespace(id=1, hospital_id=10, department_id=30, document=document)
    result = EvidenceSafetyReviewer().review(_task(), RetrievalResult((RagEvidence(chunk, .9),), "hybrid_rrf", ("咳嗽",)))
    assert result.verdict == ReviewVerdict.APPROVED
    assert result.department_id == 30


def test_reviewer_vetoes_unverified_or_foreign_evidence() -> None:
    document = SimpleNamespace(hospital_id=11, source_url="https://hospital.example/dept", verified_at=None)
    chunk = SimpleNamespace(id=1, hospital_id=11, department_id=30, document=document)
    result = EvidenceSafetyReviewer().review(_task(), RetrievalResult((RagEvidence(chunk, .9),), "hybrid_rrf", ("咳嗽",)))
    assert result.verdict == ReviewVerdict.REJECTED
    assert result.department_id is None


def test_structured_chunker_keeps_heading_context_and_atomic_list_items() -> None:
    text = "## 呼吸科\n- 接诊持续咳嗽。\n- 位置：三层。\n\n### 预约\n请先在线预约。"
    chunks = split_knowledge_text(text)
    assert chunks
    assert all("呼吸科" in item.embedding_text for item in chunks)
    assert all(item.parent_section.startswith("呼吸科") for item in chunks)

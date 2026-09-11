from __future__ import annotations

from types import SimpleNamespace

from app.agent.decision.core import DecisionTask
from app.agent.rag.engine import HospitalRagEngine, RagEvidence
from app.agent.rag.hybrid import HybridHospitalRetriever


def _task() -> DecisionTask:
    return DecisionTask(
        task_type="preconsultation_department",
        subject_type="consultation",
        subject_id="1",
        user_id=1,
        hospital_id=1,
        query="咳嗽",
        input_hash="hash",
        allowed_department_ids=frozenset({10}),
        key_terms=frozenset({"咳嗽"}),
    )


def test_lexical_fallback_keeps_retrieval_available_without_embeddings():
    chunks = [
        SimpleNamespace(
            id=1,
            hospital_id=1,
            department_id=10,
            content="呼吸科接诊咳嗽",
            embedding_text="呼吸科 咳嗽",
            section="呼吸科",
            parent_section="呼吸科",
        ),
        SimpleNamespace(
            id=2,
            hospital_id=1,
            department_id=10,
            content="心内科接诊胸痛",
            embedding_text="心内科 胸痛",
            section="心内科",
            parent_section="心内科",
        ),
    ]
    knowledge = SimpleNamespace(eligible_chunks=lambda hospital_id, document_types: chunks)
    result = HybridHospitalRetriever(HospitalRagEngine(None, None), knowledge).retrieve_task(_task())

    assert result.source == "lexical_fallback"
    assert result.unavailable is False
    assert result.evidence[0].chunk.id == 1


def test_rrf_returns_an_evidence_pack_up_to_ten_parent_sections():
    items = [
        RagEvidence(
            SimpleNamespace(id=index, parent_section=f"section-{index}", section=f"section-{index}"),
            score=1 / index,
        )
        for index in range(1, 13)
    ]

    fused = HybridHospitalRetriever._fuse(items, [])

    assert len(fused) == 10

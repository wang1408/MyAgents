from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace

from app.agent.decision.core import DecisionTask, RetrievalResult, ReviewVerdict
from app.agent.decision.runtime import EvidenceDecisionRuntime
from app.agent.department_route import DepartmentRouteDraft
from app.agent.rag.engine import RagEvidence


class Runs:
    def __init__(self):
        self.events = []

    def create(self, **values):
        values.update(
            review_verdict=values.get("review_verdict"),
            decision_status=None,
            result_data=None,
            handoff_reason=None,
            error_code=None,
        )
        return SimpleNamespace(**values)

    def append(self, run_id, event_type, payload):
        self.events.append((event_type, payload))

    def handoff(self, run, reason):
        run.status = "awaiting_human"
        run.handoff_reason = reason

    def commit(self):
        return None


def task():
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


def retrieval():
    document = SimpleNamespace(
        hospital_id=10,
        title="呼吸科",
        source_url="https://hospital.example/dept",
        verified_at=datetime.now(UTC),
    )
    chunk = SimpleNamespace(
        id=101,
        hospital_id=10,
        department_id=30,
        document_id=501,
        content="接诊咳嗽",
        section="呼吸科",
        parent_section="呼吸科",
        document=document,
        score=0.9,
    )
    return RetrievalResult((RagEvidence(chunk, 0.9),), "hybrid_rrf", ("咳嗽",))


class Retriever:
    def retrieve_task(self, task):
        return retrieval()


class DraftModel:
    def __init__(self):
        self.evidence = None

    def draft(self, task, *, evidence, candidate_department_ids):
        self.evidence = evidence
        return DepartmentRouteDraft(
            department_id=30,
            reason="资料支持",
            citation_ids=[101],
            confidence=0.9,
        )


def test_retrieval_is_fed_to_draft_and_then_fact_checked():
    runs = Runs()
    model = DraftModel()
    run, result = EvidenceDecisionRuntime(runs, Retriever(), draft_model=model).run(task())

    assert result.verdict is ReviewVerdict.APPROVED
    assert result.department_id == 30
    assert model.evidence and model.evidence[0].chunk.id == 101
    event_names = [name for name, _ in runs.events]
    assert event_names.index("draft_requested") < event_names.index("fact_check_completed")
    assert run.result_data["citations"][0]["chunk_id"] == 101


class InvalidDraft:
    def draft(self, task, *, evidence, candidate_department_ids):
        return DepartmentRouteDraft(
            department_id=30,
            reason="错误引用",
            citation_ids=[999],
            confidence=0.99,
        )


def test_invalid_model_citation_is_handed_off():
    runs = Runs()
    _, result = EvidenceDecisionRuntime(runs, Retriever(), draft_model=InvalidDraft()).run(task())
    assert result.verdict is ReviewVerdict.REJECTED
    assert result.department_id is None
    assert any(name == "human_input_requested" for name, _ in runs.events)

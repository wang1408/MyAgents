"""Synchronous runtime with durable product events for one decision vertical slice."""

from time import perf_counter
from uuid import uuid4

from app.agent.decision.core import DecisionErrorCode, DecisionResult, DecisionState, DecisionTask, ReviewVerdict
from app.agent.decision.reviewer import EvidenceSafetyReviewer
from app.agent.department_route import (
    DepartmentRouteFactChecker,
    DepartmentRouteDraftPort,
    DeterministicDepartmentDraft,
    evidence_for_prompt,
)
from app.business.models.agent_run import AgentRunStatus, ReviewDecision
from app.business.repositories.agent_run import AgentRunRepository


class EvidenceDecisionRuntime:
    def __init__(
        self,
        runs: AgentRunRepository,
        retriever,
        reviewer: EvidenceSafetyReviewer | None = None,
        draft_model: DepartmentRouteDraftPort | None = None,
        fact_checker: DepartmentRouteFactChecker | None = None,
    ) -> None:
        self.runs = runs
        self.retriever = retriever
        self.reviewer = reviewer or EvidenceSafetyReviewer()
        self.draft_model = draft_model or DeterministicDepartmentDraft()
        self.fact_checker = fact_checker or DepartmentRouteFactChecker()

    def run(self, task: DecisionTask) -> tuple[object, DecisionResult]:
        run = self.runs.create(
            id=str(uuid4()), user_id=task.user_id, hospital_id=task.hospital_id,
            task_type=task.task_type, subject_type=task.subject_type, subject_id=task.subject_id,
            input_hash=task.input_hash, status=AgentRunStatus.QUEUED,
            review_verdict=ReviewDecision.PENDING,
        )
        self.runs.append(run.id, "run_started", {"task_type": task.task_type, "subject_id": task.subject_id})
        started = perf_counter()
        try:
            run.status = AgentRunStatus.RUNNING
            self.runs.append(run.id, "retrieval_requested", {"query_terms": sorted(task.key_terms)[:20]})
            retrieval = self.retriever.retrieve_task(task)
            self.runs.append(run.id, "retrieval_completed", {
                "source": retrieval.source, "candidate_chunk_ids": [item.chunk.id for item in retrieval.evidence],
                "unavailable": retrieval.unavailable,
            })
            verdict = self.reviewer.review(task, retrieval)
            self.runs.append(run.id, "review_completed", {"verdict": verdict.verdict.value, "reason": verdict.reason})
            citations = tuple(item for item in retrieval.evidence if item.chunk.department_id == verdict.department_id)[:3]
            if verdict.verdict == ReviewVerdict.APPROVED:
                # Retrieval is an explicit model input. The model can explain
                # only an already eligible department and must cite retrieved
                # chunks; it cannot invent either resource IDs or evidence.
                self.runs.append(run.id, "draft_requested", {
                    "candidate_department_ids": sorted(task.allowed_department_ids),
                    "evidence_count": len(retrieval.evidence),
                    "evidence": list(evidence_for_prompt(retrieval)),
                })
                try:
                    draft = self.draft_model.draft(
                        task,
                        evidence=tuple(retrieval.evidence),
                        candidate_department_ids=task.allowed_department_ids,
                    )
                except Exception as exc:
                    # A provider outage may degrade explanation to a
                    # deterministic evidence-only draft. This is still
                    # grounded and visible in the run event stream.
                    self.runs.append(run.id, "draft_degraded", {"exception_type": type(exc).__name__})
                    draft = DeterministicDepartmentDraft().draft(
                        task,
                        evidence=tuple(retrieval.evidence),
                        candidate_department_ids=task.allowed_department_ids,
                    )
                self.runs.append(run.id, "draft_completed", {
                    "department_id": draft.department_id,
                    "citation_ids": draft.citation_ids,
                    "confidence": draft.confidence,
                })
                checked = self.fact_checker.check(task, retrieval, draft)
                self.runs.append(run.id, "fact_check_completed", {
                    "passed": checked.passed,
                    "violations": list(checked.violations),
                })
                if not checked.passed:
                    reason = "科室建议未通过证据核验，已转人工确认。"
                    self.runs.handoff(run, reason)
                    run.review_verdict = ReviewDecision.REJECTED
                    run.error_code = DecisionErrorCode.REVIEW_REJECTED.value
                    self.runs.append(run.id, "human_input_requested", {"reason": reason})
                    self.runs.commit()
                    return run, DecisionResult(
                        DecisionState.AWAITING_HUMAN,
                        ReviewVerdict.REJECTED,
                        None,
                        handoff_reason=reason,
                        error_code=DecisionErrorCode.REVIEW_REJECTED,
                    )
                selected = tuple(item for item in retrieval.evidence if item.chunk.id in draft.citation_ids)
                run.status = AgentRunStatus.COMPLETED
                run.review_verdict = ReviewDecision.APPROVED
                run.decision_status = "evidence_approved"
                run.result_data = {
                    "department_id": draft.department_id,
                    "hospital": self._hospital_payload(task),
                    "department": self._department_payload(task, draft.department_id),
                    "reason": draft.reason,
                    "confidence": draft.confidence,
                    "citations": [self._citation_payload(item) for item in selected],
                    "disclaimer": "该结果用于辅助选择挂号科室，不构成疾病诊断。",
                }
                result = DecisionResult(DecisionState.COMPLETED, verdict.verdict, draft.department_id, selected)
                self.runs.append(run.id, "run_completed", {"decision_status": run.decision_status, "duration_ms": int((perf_counter() - started) * 1000)})
            else:
                reason = verdict.reason or "证据审校未通过，已转人工确认。"
                self.runs.handoff(run, reason)
                run.review_verdict = ReviewDecision.REJECTED
                run.result_data = {
                    "hospital": self._hospital_payload(task),
                    "department": None,
                    "reason": reason,
                    "confidence": 0,
                    "citations": [],
                    "disclaimer": "该结果用于辅助选择挂号科室，不构成疾病诊断。",
                }
                result = DecisionResult(DecisionState.AWAITING_HUMAN, verdict.verdict, None, handoff_reason=reason,
                    error_code=DecisionErrorCode.RETRIEVAL_UNAVAILABLE if retrieval.unavailable else DecisionErrorCode.NO_EVIDENCE)
                self.runs.append(run.id, "human_input_requested", {"reason": reason})
            self.runs.commit()
            return run, result
        except Exception:
            run.status = AgentRunStatus.FAILED
            run.error_code = DecisionErrorCode.RUNTIME_ERROR.value
            self.runs.append(run.id, "run_failed", {"error_code": run.error_code})
            self.runs.commit()
            raise

    @staticmethod
    def _citation_payload(item) -> dict:
        chunk = item.chunk
        document = chunk.document
        return {
            "chunk_id": chunk.id, "document_id": chunk.document_id, "document": document.title,
            "section": getattr(chunk, "parent_section", None) or chunk.section,
            "source_url": document.source_url, "verified_at": document.verified_at.isoformat() if document.verified_at else None,
        }

    @staticmethod
    def _hospital_payload(task) -> dict:
        return dict(getattr(task, "metadata", {}).get("hospital", {"id": task.hospital_id, "name": "当前医院"}))

    @staticmethod
    def _department_payload(task, department_id: int | None) -> dict | None:
        if department_id is None:
            return None
        return getattr(task, "metadata", {}).get("departments", {}).get(str(department_id))

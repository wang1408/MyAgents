"""Product mapping from confirmed inputs to the shared evidence-decision runtime."""

from hashlib import sha256
import json

from app.agent.decision.core import DecisionTask
from app.agent.decision.runtime import EvidenceDecisionRuntime
from app.agent.rag.hybrid import HybridHospitalRetriever, tokenize
from app.business.repositories.agent_run import AgentRunRepository
from app.business.services.knowledge_service import HospitalKnowledgeService
from app.core.errors import api_error


class DepartmentDecisionService:
    def __init__(self, *, sessions, hospitals, knowledge, reports, rag, db, draft_model=None) -> None:
        self.sessions = sessions
        self.hospitals = hospitals
        self.knowledge = knowledge
        self.reports = reports
        self.rag = rag
        self.runs = AgentRunRepository(db)
        self.draft_model = draft_model

    def start_for_consultation(self, consultation_id: int, user_id: int):
        state = self.sessions.get(self.sessions.consultation_key(user_id, consultation_id))
        if state is None:
            raise api_error(404, "CONSULTATION_NOT_FOUND", "预问诊会话不存在或已过期")
        if state["status"] not in {"hospital_selected", "department_recommended"} or not state.get("selected_hospital_id"):
            raise api_error(409, "CONSULTATION_STATE_CONFLICT", "请先确认摘要并选择医院")
        summary = state.get("summary") or {}
        task = self._task(
            task_type="preconsultation_department", subject_type="consultation", subject_id=str(consultation_id),
            user_id=user_id, hospital_id=state["selected_hospital_id"], payload=summary,
            qualified=self._qualified(state["selected_hospital_id"], summary),
            hospital_name=self._hospital_name(state["selected_hospital_id"]),
        )
        return EvidenceDecisionRuntime(
            self.runs,
            HybridHospitalRetriever(self.rag, self.knowledge),
            draft_model=self.draft_model,
        ).run(task)

    def start_for_report(self, report_id: int, user_id: int):
        report = self.reports.get_owned(report_id, user_id)
        if report is None:
            raise api_error(404, "REPORT_NOT_FOUND", "报告解读不存在")
        if report.selected_hospital_id is None:
            raise api_error(409, "REPORT_STATE_CONFLICT", "请先选择医院")
        revision = self.reports.current_revision(report)
        payload = {
            "report_type": report.report_type,
            "abnormal_findings": [
                {"name": item.name, "value": item.value, "unit": item.unit}
                for item in revision.indicators
                if getattr(item.abnormal_flag, "value", item.abnormal_flag) in {"low", "high"}
            ],
        }
        task = self._task(
            task_type="report_followup_department", subject_type="report", subject_id=str(report_id), user_id=user_id,
            hospital_id=report.selected_hospital_id, payload=payload,
            qualified=self._qualified(report.selected_hospital_id, {}),
            hospital_name=self._hospital_name(report.selected_hospital_id),
        )
        return EvidenceDecisionRuntime(
            self.runs,
            HybridHospitalRetriever(self.rag, self.knowledge),
            draft_model=self.draft_model,
        ).run(task)

    def _qualified(self, hospital_id: int, summary: dict) -> list:
        return [
            department for department in self.hospitals.list_active_departments(hospital_id)
            if HospitalKnowledgeService._is_qualified(department, summary)
        ]

    def _hospital_name(self, hospital_id: int) -> str:
        hospital = self.hospitals.get_active(hospital_id)
        return hospital.name if hospital is not None else "当前医院"

    @staticmethod
    def _task(*, task_type: str, subject_type: str, subject_id: str, user_id: int, hospital_id: int, payload: dict, qualified: list, hospital_name: str = "当前医院") -> DecisionTask:
        query = DepartmentDecisionService._query(payload)
        return DecisionTask(
            task_type=task_type, subject_type=subject_type, subject_id=subject_id, user_id=user_id, hospital_id=hospital_id,
            query=query, input_hash=sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode()).hexdigest(),
            allowed_department_ids=frozenset(item.id for item in qualified), key_terms=frozenset(tokenize(query)),
            metadata={
                "hospital": {"id": hospital_id, "name": hospital_name},
                "departments": {
                    str(item.id): {
                        "id": item.id, "name": item.name, "location": item.location,
                        "opening_hours": item.opening_hours,
                    }
                    for item in qualified
                },
            },
        )

    @staticmethod
    def _query(payload: dict) -> str:
        if "abnormal_findings" in payload:
            return " ".join(" ".join(str(value) for value in item.values() if value) for item in payload["abnormal_findings"]) or "复诊科室"
        values: list[str] = []
        for key in ("chief_complaint", "associated_symptoms", "medical_history"):
            value = payload.get(key)
            if isinstance(value, str):
                values.append(value)
            elif isinstance(value, list):
                values.extend(str(item) for item in value)
        return " ".join(values) or "就诊科室"

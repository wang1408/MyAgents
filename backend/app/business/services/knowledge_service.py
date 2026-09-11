import json
import re
from datetime import UTC, datetime
from typing import Any
from types import SimpleNamespace

from app.core.errors import api_error
from app.business.models.hospital import HospitalDepartment, RecordStatus
from app.business.repositories.hospital import HospitalRepository
from app.business.repositories.knowledge import KnowledgeRepository
from app.business.services.session_store import SessionStore
from app.business.schemas.knowledge import (
    Citation,
    DepartmentBrief,
    DepartmentRecommendationResponse,
    HospitalBrief,
    HospitalSelectionResponse,
    KnowledgeQueryResponse,
)


NO_EVIDENCE_ANSWER = (
    "当前医院知识库中没有足够资料回答该问题，建议联系医院工作人员确认。"
)
NO_RECOMMENDATION_REASON = (
    "当前医院知识库中没有足够证据确定具体科室，建议联系当前医院导诊台。"
)
DISCLAIMER = "该结果用于辅助选择挂号科室，不构成疾病诊断。"
MEDICAL_BOUNDARY_ANSWER = (
    "医院知识问答仅提供院内位置、时间和流程信息，不能进行疾病诊断、"
    "开具处方或提供具体用药建议。请咨询具备资质的医生或药师。"
)
MEDICAL_ADVICE_MARKERS = (
    "诊断",
    "确诊",
    "什么病",
    "是不是得了",
    "处方",
    "开药",
    "吃什么药",
    "用什么药",
    "用药剂量",
    "药物剂量",
    "停药",
)


class HospitalKnowledgeService:
    def __init__(
        self,
        consultation_repository: Any | None,
        hospital_repository: HospitalRepository,
        knowledge_repository: KnowledgeRepository,
        rag_engine: Any,
        sessions: SessionStore | None = None,
        route_model: Any | None = None,
        route_fact_checker: Any | None = None,
    ) -> None:
        self.consultations = consultation_repository
        self.hospitals = hospital_repository
        self.knowledge = knowledge_repository
        self.rag = rag_engine
        self.sessions = sessions
        self.route_model = route_model
        self.route_fact_checker = route_fact_checker

    def select_hospital(
        self, consultation_id: int, user_id: int, hospital_id: int
    ) -> HospitalSelectionResponse:
        consultation = self._owned(consultation_id, user_id)
        if str(consultation.status) not in {"summary_confirmed", "hospital_selected", "department_recommended"}:
            raise self._state_conflict()
        hospital = self.hospitals.get_active(hospital_id)
        if hospital is None:
            raise api_error(404, "HOSPITAL_NOT_FOUND", "医院不存在或未启用")
        consultation.selected_hospital_id = hospital.id
        consultation.recommended_department_id = None
        consultation.status = "hospital_selected"
        consultation.updated_at = datetime.now(UTC)
        self._save(consultation)
        return HospitalSelectionResponse(
            consultation_id=consultation.id,
            status=str(consultation.status),
            selected_hospital_id=hospital.id,
            recommended_department_id=None,
        )

    def recommend_department(
        self, consultation_id: int, user_id: int
    ) -> DepartmentRecommendationResponse:
        consultation = self._owned(consultation_id, user_id)
        if str(consultation.status) not in {"hospital_selected", "department_recommended"} or consultation.selected_hospital_id is None:
            raise self._state_conflict()
        hospital = self.hospitals.get_active(consultation.selected_hospital_id)
        if hospital is None:
            raise api_error(404, "HOSPITAL_NOT_FOUND", "医院不存在或未启用")
        departments = self.hospitals.list_active_departments(hospital.id)
        qualified = [
            department
            for department in departments
            if self._is_qualified(department, consultation.current_summary or {})
        ]
        chunks = self.knowledge.eligible_chunks(
            hospital.id, document_types={"department_scope"}
        )
        summary = consultation.current_summary or {}
        query = json.dumps(summary, ensure_ascii=False)
        evidence = self.rag.retrieve(
            self._retrieval_query(summary),
            hospital_id=hospital.id,
            eligible_chunks=chunks,
            limit=10,
        )
        by_department: dict[int, list[Any]] = {}
        qualified_ids = {department.id for department in qualified}
        for item in evidence:
            department_id = item.chunk.department_id
            if department_id in qualified_ids:
                by_department.setdefault(department_id, []).append(item)

        if not by_department:
            # Verified directory data is a labelled, low-confidence fallback;
            # it carries no RAG citation and must not be called grounded.
            return self._structured_fallback(
                consultation, hospital, qualified, self._retrieval_query(summary)
            )

        department_by_id = {department.id: department for department in qualified}
        ranked = sorted(
            (
                (
                    min(
                        0.99,
                        max(item.score for item in items) * 0.7
                        + self._scope_score(department_by_id[department_id], query) * 0.3,
                    ),
                    department_id,
                    items,
                )
                for department_id, items in by_department.items()
            ),
            reverse=True,
        )
        confidence, department_id, department_evidence = ranked[0]
        if confidence < 0.2:
            self._add_recommendation(
                consultation_id=consultation.id,
                hospital_id=hospital.id,
                department_id=None,
                confidence=0,
                reason=NO_RECOMMENDATION_REASON,
                citations=[],
            )
            consultation.recommended_department_id = None
            consultation.status = "hospital_selected"
            self._save(consultation)
            return self._recommendation_response(
                consultation.id, hospital.id, hospital.name, None, 0, NO_RECOMMENDATION_REASON, []
            )
        # The retrieved chunks are explicit input to the explanation model.
        # Its output is an untrusted draft: the independent gate below checks
        # hospital scope, eligible department IDs, verification state and
        # citation membership before the route reaches the API response.
        decision_task = SimpleNamespace(
            task_type="preconsultation_department",
            subject_type="consultation",
            subject_id=str(consultation.id),
            user_id=consultation.user_id,
            hospital_id=hospital.id,
            query=self._retrieval_query(summary),
            input_hash="",
            allowed_department_ids=frozenset(qualified_ids),
            key_terms=frozenset(self._route_terms(self._retrieval_query(summary))),
        )
        retrieval = SimpleNamespace(
            evidence=tuple(evidence),
            source="hybrid_rrf",
            query_terms=tuple(sorted(decision_task.key_terms)),
            unavailable=False,
        )
        try:
            if self.route_model is None:
                raise RuntimeError("route model is not configured")
            draft = self.route_model.draft(decision_task, evidence=tuple(evidence), candidate_department_ids=decision_task.allowed_department_ids)
        except Exception:
            draft = SimpleNamespace(
                department_id=department_id,
                reason=f"该院资料显示，{department_by_id[department_id].name}的接诊范围与预问诊摘要相符。",
                citation_ids=[item.chunk.id for item in department_evidence[:3]],
                confidence=min(0.95, max(0.2, confidence)),
            )
        checked = (
            self.route_fact_checker.check(decision_task, retrieval, draft)
            if self.route_fact_checker is not None
            else self._local_route_check(decision_task, retrieval, draft)
        )
        if not checked.passed:
            return self._no_recommendation(consultation, hospital)
        department = department_by_id[draft.department_id]
        citation_items = [item for item in evidence if item.chunk.id in draft.citation_ids]
        citations = [self._citation(item) for item in citation_items[:3]]
        reason = draft.reason
        confidence = round(draft.confidence, 2)
        self._add_recommendation(
            consultation_id=consultation.id,
            hospital_id=hospital.id,
            department_id=department.id,
            confidence=confidence,
            reason=reason,
            citations=[item.model_dump() for item in citations],
        )
        consultation.recommended_department_id = department.id
        consultation.status = "department_recommended"
        consultation.updated_at = datetime.now(UTC)
        self._save(consultation)
        return self._recommendation_response(
            consultation.id,
            hospital.id,
            hospital.name,
            department,
            confidence,
            reason,
            citations,
        )

    def query_knowledge(
        self, hospital_id: int, question: str
    ) -> KnowledgeQueryResponse:
        hospital = self.hospitals.get_active(hospital_id)
        if hospital is None:
            raise api_error(404, "HOSPITAL_NOT_FOUND", "医院不存在或未启用")
        if any(marker in question for marker in MEDICAL_ADVICE_MARKERS):
            return KnowledgeQueryResponse(
                hospital_id=hospital_id,
                answer=MEDICAL_BOUNDARY_ANSWER,
                grounded=False,
                citations=[],
            )
        chunks = self.knowledge.eligible_chunks(hospital_id)
        evidence = self.rag.retrieve(
            question, hospital_id=hospital_id, eligible_chunks=chunks, limit=3
        )
        if not evidence:
            return KnowledgeQueryResponse(
                hospital_id=hospital_id,
                answer=NO_EVIDENCE_ANSWER,
                grounded=False,
                citations=[],
            )
        citations = [self._citation(item) for item in evidence]
        return KnowledgeQueryResponse(
            hospital_id=hospital_id,
            answer=f"根据该院演示资料，{evidence[0].chunk.content}",
            grounded=True,
            citations=citations,
        )

    @staticmethod
    def _retrieval_query(summary: dict[str, Any]) -> str:
        """Use patient-provided values, not verbose JSON keys, for RAG search."""
        values: list[str] = []
        for field in (
            "chief_complaint", "onset", "duration", "severity", "trend",
            "associated_symptoms", "medical_history", "allergies", "current_medications",
        ):
            value = summary.get(field)
            if isinstance(value, str) and value.strip():
                values.append(value.strip())
            elif isinstance(value, list):
                values.extend(str(item).strip() for item in value if str(item).strip())
        return " ".join(values) or "就诊信息"

    @staticmethod
    def _route_terms(query: str) -> tuple[str, ...]:
        latin = re.findall(r"[a-z0-9.+-]{2,}", query.lower())
        han = "".join(re.findall(r"[\u4e00-\u9fff]", query))
        return tuple(latin + [han[index:index + 2] for index in range(max(0, len(han) - 1))])

    @staticmethod
    def _local_route_check(task, retrieval, draft):
        evidence_by_id = {item.chunk.id: item for item in retrieval.evidence}
        violations: list[str] = []
        if draft.department_id not in task.allowed_department_ids:
            violations.append("department is not an eligible hospital department")
        for citation_id in getattr(draft, "citation_ids", []):
            item = evidence_by_id.get(citation_id)
            if item is None:
                violations.append("citation was not retrieved")
                continue
            if item.chunk.hospital_id != task.hospital_id or item.chunk.department_id != draft.department_id:
                violations.append("citation is outside the selected hospital department")
        return SimpleNamespace(passed=not violations, violations=tuple(violations))

    @staticmethod
    def _is_qualified(
        department: HospitalDepartment, summary: dict[str, Any]
    ) -> bool:
        # Summaries created by older model responses may contain a free-text
        # patient_context (for example, "30岁，男性") rather than an object.
        # Eligibility restrictions must fail closed in that situation, but a
        # malformed optional context must never make the recommendation API 500.
        raw_context = summary.get("patient_context")
        context = raw_context if isinstance(raw_context, dict) else {}
        age = context.get("age")
        gender = context.get("biological_sex") or context.get("gender")
        numeric_age: int | None = None
        if age is not None:
            try:
                numeric_age = int(age)
            except (TypeError, ValueError):
                return False
            if department.age_min is not None and numeric_age < department.age_min:
                return False
            if department.age_max is not None and numeric_age > department.age_max:
                return False
        # Age-limited departments remain fail-closed: do not route an unknown-age
        # patient to pediatrics or other restricted services.
        elif department.age_min is not None or department.age_max is not None:
            return False
        if department.gender_restriction and gender and gender != department.gender_restriction:
            return False
        if department.requires_referral and not HospitalKnowledgeService._truthy(
            context.get("has_referral")
            or context.get("referral_available")
            or context.get("referral")
        ):
            return False
        query = json.dumps(summary, ensure_ascii=False)
        for scope in department.service_scopes:
            if scope.status != RecordStatus.ACTIVE:
                continue
            if scope.scope_type == "exclusion" and scope.scope_name in query:
                return False
            if scope.scope_type == "population" and not HospitalKnowledgeService._population_matches(
                scope.scope_name, query, context, numeric_age
            ):
                return False
        return True

    @staticmethod
    def _truthy(value: Any) -> bool:
        if isinstance(value, bool):
            return value
        return str(value).strip().lower() in {"1", "true", "yes", "有", "是", "已提供"}

    @staticmethod
    def _population_matches(
        population: str,
        query: str,
        context: dict[str, Any],
        age: int | None,
    ) -> bool:
        if any(token in population for token in ("孕", "产")):
            pregnancy = (
                context.get("is_pregnant")
                or context.get("pregnant")
                or context.get("pregnancy")
                or context.get("postpartum")
            )
            return HospitalKnowledgeService._truthy(pregnancy) or any(
                token in query for token in ("孕期", "怀孕", "孕产", "产后")
            )
        if any(token in population for token in ("儿童", "儿科", "未成年")):
            return age is not None and age <= 14
        return population in query

    @staticmethod
    def _scope_score(department: HospitalDepartment, query: str) -> float:
        for scope in department.service_scopes:
            if scope.status != RecordStatus.ACTIVE or scope.scope_type == "exclusion":
                continue
            if scope.scope_name in query or any(
                token in query
                for token in (scope.description or "").replace("，", "。").split("。")
                if len(token) >= 2
            ):
                return 1.0
        return 0.0

    def _structured_fallback(
        self, consultation, hospital, qualified, query: str
    ) -> DepartmentRecommendationResponse:
        if not qualified:
            return self._no_recommendation(consultation, hospital)
        keywords = {
            "respiratory": ("咳", "喘", "呼吸", "发热"),
            "cardiovascular": ("胸痛", "心", "心悸"),
            "gastroenterology": ("腹", "胃", "恶心", "呕吐", "腹泻"),
            "neurology": ("头痛", "眩晕", "麻", "抽搐"),
            "orthopedics": ("骨", "关节", "腰", "扭伤", "外伤"),
            "pediatrics": ("儿童", "小孩", "宝宝"),
            "obstetrics_gynecology": ("月经", "怀孕", "妇", "孕"),
            "ophthalmology": ("眼", "视力"),
        }

        def score(item: HospitalDepartment) -> int:
            code = item.standard_domain.code
            return sum(token in query for token in keywords.get(code, ())) + int(code in query)

        department = max(qualified, key=lambda item: (score(item), -item.id))
        confidence = 0.55 if score(department) else 0.35
        reason = (
            f"根据该院已核验科室目录，{department.name}是与当前摘要相关的候选科室；"
            "当前缺少可用知识片段，请以挂号页面或导诊安排为准。"
        )
        self._add_recommendation(
            consultation_id=consultation.id,
            hospital_id=hospital.id,
            department_id=department.id,
            confidence=confidence,
            reason=reason,
            citations=[],
        )
        consultation.recommended_department_id = department.id
        consultation.status = "department_recommended"
        consultation.updated_at = datetime.now(UTC)
        self._save(consultation)
        return self._recommendation_response(
            consultation.id, hospital.id, hospital.name, department, confidence, reason, []
        )

    def _no_recommendation(self, consultation, hospital) -> DepartmentRecommendationResponse:
        self._add_recommendation(
            consultation_id=consultation.id,
            hospital_id=hospital.id,
            department_id=None,
            confidence=0,
            reason=NO_RECOMMENDATION_REASON,
            citations=[],
        )
        consultation.recommended_department_id = None
        consultation.status = "hospital_selected"
        self._save(consultation)
        return self._recommendation_response(consultation.id, hospital.id, hospital.name, None, 0, NO_RECOMMENDATION_REASON, [])

    @staticmethod
    def _citation(item: Any) -> Citation:
        chunk = item.chunk
        return Citation(
            document_id=chunk.document_id,
            document=chunk.document.title,
            section=chunk.section,
            chunk_id=chunk.id,
        )

    @staticmethod
    def _recommendation_response(
        consultation_id: int,
        hospital_id: int,
        hospital_name: str,
        department: HospitalDepartment | None,
        confidence: float,
        reason: str,
        citations: list[Citation],
    ) -> DepartmentRecommendationResponse:
        return DepartmentRecommendationResponse(
            consultation_id=consultation_id,
            hospital=HospitalBrief(id=hospital_id, name=hospital_name),
            department=(
                DepartmentBrief(
                    id=department.id,
                    name=department.name,
                    location=department.location,
                    opening_hours=department.opening_hours,
                )
                if department
                else None
            ),
            confidence=confidence,
            reason=reason,
            alternatives=[],
            citations=citations,
            disclaimer=DISCLAIMER,
        )

    def _owned(self, consultation_id: int, user_id: int):
        if self.sessions is not None:
            state = self.sessions.get(self.sessions.consultation_key(user_id, consultation_id))
            if state is None:
                raise api_error(404, "CONSULTATION_NOT_FOUND", "预问诊会话不存在或已过期")
            return SimpleNamespace(
                id=consultation_id, user_id=user_id, _state=state,
                status=state["status"], selected_hospital_id=state["selected_hospital_id"],
                recommended_department_id=state["recommended_department_id"],
                current_summary=state["summary"], updated_at=None,
            )
        consultation = self.consultations.get_owned(consultation_id, user_id)
        if consultation is None:
            raise api_error(404, "CONSULTATION_NOT_FOUND", "预问诊会话不存在")
        return consultation

    def _save(self, consultation) -> None:
        if self.sessions is None:
            self.knowledge.commit()
            return
        state = consultation._state
        state.update(status=str(consultation.status), selected_hospital_id=consultation.selected_hospital_id,
            recommended_department_id=consultation.recommended_department_id,
            summary=consultation.current_summary, updated_at=datetime.now(UTC).isoformat())
        self.sessions.set(self.sessions.consultation_key(consultation.user_id, consultation.id), state)

    def _add_recommendation(self, **kwargs) -> None:
        if self.sessions is None:
            self.knowledge.add_recommendation(**kwargs)

    @staticmethod
    def _state_conflict():
        return api_error(
            409,
            "CONSULTATION_STATE_CONFLICT",
            "当前预问诊状态不允许执行此操作",
        )

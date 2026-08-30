"""Natural pre-consultation dialogue with Redis-backed short-term memory."""

from __future__ import annotations

import logging
import re
from datetime import UTC, datetime
from secrets import randbits
from typing import Any

from pydantic import ValidationError

from app.agent.pre_consultation.graph import PreConsultationAgent
from app.agent.pre_consultation.provider import (
    CollectionOutput,
    PreConsultationProvider,
    PreConsultationProviderError,
)
from app.agent.pre_consultation import RedFlagEngine
from app.core.errors import api_error
from app.business.schemas.consultation import (
    ConsultationCreated,
    ConsultationDetail,
    ConsultationMessageView,
    ConsultationSummaryUpdate,
    ConsultationTurnResponse,
    RedFlagItem,
    RiskAssessmentView,
    SummaryRevisionView,
)
from app.business.services.session_store import SessionStore, SessionStoreUnavailable


MAX_CLIENT_SAFE_ID_BITS = 52
# 这些信息可以通过几轮自然对话合并获取；任一项缺失都不能提前生成摘要。
SUMMARY_REQUIRED_FIELDS = (
    "chief_complaint", "onset", "duration", "severity", "trend",
    "associated_symptoms", "medical_history", "allergies", "current_medications",
)
EMERGENCY_REPLY = "你描述的情况可能需要立即就医，请尽快联系急救或前往就近急诊。"
logger = logging.getLogger(__name__)


class ConsultationService:
    """Coordinates one natural conversation and its extracted working summary."""

    def __init__(
        self,
        sessions: SessionStore,
        provider: PreConsultationProvider,
        red_flag_engine: RedFlagEngine | None = None,
    ) -> None:
        self.sessions = sessions
        self.provider = provider
        self.red_flags = red_flag_engine or RedFlagEngine()

    def create(self, user_id: int) -> ConsultationCreated:
        consultation_id = randbits(MAX_CLIENT_SAFE_ID_BITS)
        now = self._now()
        state = {
            "id": consultation_id,
            "user_id": user_id,
            "status": "collecting",
            "risk_level": None,
            "selected_hospital_id": None,
            "recommended_department_id": None,
            "structured_state": {},
            "missing_fields": list(SUMMARY_REQUIRED_FIELDS),
            "summary": None,
            "messages": [],
            "risk_assessments": [],
            "summary_revisions": [],
            "created_at": now,
            "updated_at": now,
        }
        self._save(state)
        return ConsultationCreated(
            id=consultation_id,
            status="collecting",
            risk_level=None,
            selected_hospital_id=None,
            recommended_department_id=None,
            created_at=now,
            updated_at=now,
        )

    async def send_message(
        self, consultation_id: int, user_id: int, content: str
    ) -> ConsultationTurnResponse:
        state = self._owned(consultation_id, user_id)
        if state["status"] != "collecting":
            raise self._state_conflict()

        messages: list[dict[str, Any]] = state["messages"]
        previous_user_messages = [item["content"] for item in messages if item["role"] == "user"]
        messages.append(self._message("user", content))
        matches = [item.as_dict() for item in self.red_flags.scan(content, previous_user_messages)]
        state["risk_assessments"].append(
            {
                "id": len(state["risk_assessments"]) + 1,
                "risk_level": "emergency" if matches else None,
                "matched_rules": matches,
                "rule_version": self.red_flags.version,
                "created_at": self._now(),
            }
        )
        if matches:
            state.update(status="emergency", risk_level="emergency", missing_fields=[])
            messages.append(self._message("assistant", EMERGENCY_REPLY, {"matched_red_flags": matches}))
            self._save(state)
            return ConsultationTurnResponse(
                consultation_id=consultation_id,
                status="emergency",
                agent_reply=EMERGENCY_REPLY,
                risk_level="emergency",
                matched_red_flags=[RedFlagItem(**item) for item in matches],
                missing_fields=[],
                summary=None,
            )

        output, used_fallback = await self._collect(state, content)
        merged = self._merge(state["structured_state"], output.extracted_state)
        missing_required = [
            field for field in SUMMARY_REQUIRED_FIELDS if not self._answered(merged, field)
        ]
        state["structured_state"] = merged
        state["missing_fields"] = self._unique([*missing_required, *output.missing_fields])

        if output.ready_for_summary and not missing_required:
            state["status"] = "summary_review"
            state["risk_level"] = "routine"
            state["summary"] = merged
            state["summary_revisions"].append(
                {
                    "revision_number": len(state["summary_revisions"]) + 1,
                    "summary": merged,
                    "confirmed": False,
                    "created_at": self._now(),
                }
            )
            reply = "我已根据刚才的描述整理出预问诊摘要，请核对并补充不准确的地方。"
        else:
            reply = self._reply(output, missing_required, used_fallback)

        messages.append(self._message("assistant", reply, output.model_dump(mode="json")))
        self._save(state)
        return ConsultationTurnResponse(
            consultation_id=consultation_id,
            status=state["status"],
            agent_reply=reply,
            risk_level=state["risk_level"],
            matched_red_flags=[],
            missing_fields=state["missing_fields"],
            summary=state["summary"],
        )

    def get(self, consultation_id: int, user_id: int) -> ConsultationDetail:
        return self._detail(self._owned(consultation_id, user_id))

    def update_summary(
        self, consultation_id: int, user_id: int, payload: ConsultationSummaryUpdate
    ) -> ConsultationDetail:
        state = self._owned(consultation_id, user_id)
        if state["status"] != "summary_review":
            raise self._state_conflict()
        state["summary"] = payload.summary
        state["structured_state"] = payload.summary
        state["summary_revisions"].append(
            {
                "revision_number": len(state["summary_revisions"]) + 1,
                "summary": payload.summary,
                "confirmed": payload.confirmed,
                "created_at": self._now(),
            }
        )
        if payload.confirmed:
            state["status"] = "summary_confirmed"
        self._save(state)
        return self._detail(state)

    async def _collect(
        self, state: dict[str, Any], content: str
    ) -> tuple[CollectionOutput, bool]:
        # Apply deterministic, unambiguous answers before consulting the model.
        # This both shortens the dialogue and prevents a transient model failure
        # from losing an answer such as "没有服用药物".
        heuristic = self._fallback(state["structured_state"], content)
        enriched_state = {**state, "structured_state": heuristic.extracted_state}
        try:
            output = await PreConsultationAgent(self.provider).invoke(
                messages=[{"role": item["role"], "content": item["content"]} for item in enriched_state["messages"]],
                structured_state=enriched_state["structured_state"],
            )
            normalized = CollectionOutput.model_validate(output.model_dump(mode="python"))
            return normalized.model_copy(
                update={
                    "extracted_state": self._merge(
                        heuristic.extracted_state, normalized.extracted_state
                    )
                }
            ), False
        except (PreConsultationProviderError, ValidationError, AttributeError, RuntimeError) as exc:
            # Do not log message content or provider details here: both can contain
            # PHI or credentials. The exception class remains enough to distinguish
            # provider outages from schema-validation regressions.
            logger.warning("Pre-consultation provider degraded: %s", type(exc).__name__)
            return heuristic, True

    @staticmethod
    def _merge(current: dict[str, Any], update: dict[str, Any]) -> dict[str, Any]:
        return {**current, **{key: value for key, value in update.items() if value not in (None, "", [])}}

    def _reply(
        self,
        output: CollectionOutput,
        missing_required: list[str],
        used_fallback: bool,
    ) -> str:
        # Models sometimes restate every follow-up in assistant_reply as well
        # as follow_up_questions. Keep the acknowledgement, then append only
        # questions that are not already present in it.
        parts = [output.assistant_reply] if output.assistant_reply else []
        reply_normalized = self._normalize_reply_text(output.assistant_reply or "")
        appended_questions: set[str] = set()
        if not used_fallback and output.follow_up_questions:
            # Advance one concise topic at a time; remaining fields can be
            # collected naturally in later turns.
            for question in output.follow_up_questions[:1]:
                normalized = self._normalize_reply_text(question)
                if not normalized or normalized in appended_questions:
                    continue
                appended_questions.add(normalized)
                if normalized and normalized in reply_normalized:
                    continue
                parts.append(question)
        if parts:
            return " ".join(parts)
        return self._fallback_question(missing_required)

    @staticmethod
    def _normalize_reply_text(text: str) -> str:
        """Normalize punctuation so semantically identical rendered questions match."""
        return re.sub(r"[\s，。！？、：:；;（）()【】\[\]—－-]+", "", text)

    def _fallback(self, state: dict[str, Any], content: str) -> CollectionOutput:
        """模型不可用时，也尽量从用户原话中避免重复提问。"""
        extracted = dict(state)
        text = content.strip()
        extracted.setdefault("chief_complaint", text)
        onset = re.search(
            r"(?:从|于)?((?:今|昨|前|大前)天(?:早上|上午|下午|晚上)?|\d+\s*(?:天|小时|周|个月|月|年))(?:开始|起|以来)?",
            text,
        )
        if onset and not self._answered(extracted, "onset"):
            extracted["onset"] = onset.group(1)
        duration = re.search(
            r"(?:持续(?:了)?|已有|已经有|有)?\s*(\d+(?:\.\d+)?\s*(?:分钟|小时|天|周|个月|月|年))",
            text,
        )
        if duration and not self._answered(extracted, "duration"):
            extracted["duration"] = duration.group(1)
        severity = re.search(r"明显加重|严重|影响生活|轻微", text)
        if severity and not self._answered(extracted, "severity"):
            extracted["severity"] = severity.group(0)
        trend = re.search(r"逐渐加重|加重|缓解|减轻|无变化|没有变化|反复|时轻时重", text)
        if trend and not self._answered(extracted, "trend"):
            extracted["trend"] = trend.group(0)
        if re.search(r"(?:没有|无)(?:其他|明显)?(?:伴随)?症状", text):
            extracted.setdefault("associated_symptoms", ["无"])
        if re.search(r"(?:没有|未|无)(?:正在)?(?:服用|使用|吃)(?:任何)?(?:药物|药)", text):
            extracted.setdefault("current_medications", "无")
        # A short negative answer is commonly a direct response to the prior
        # combined history/allergy/medication question. Preserve that answer
        # instead of repeatedly asking the same three fields in fallback mode.
        short_negative = text.strip(" \t\r\n，。！？、；;")
        if re.fullmatch(r"(?:都没有|没有|无|均无|都无|没有的)", short_negative):
            for field, value in {
                "associated_symptoms": ["无"],
                "medical_history": "无",
                "allergies": "无",
                "current_medications": "无",
            }.items():
                extracted.setdefault(field, value)
        for field, pattern in {
            "medical_history": r"(?:既往病史|既往疾病|病史)(?:是|：|:)?([^，。；;]+)",
            "allergies": r"(?:过敏史|过敏)(?:是|：|:)?([^，。；;]+)",
            "current_medications": r"(?:正在用药|目前用药|服用)(?:是|：|:)?([^，。；;]+)",
        }.items():
            match = re.search(pattern, text)
            if match and not self._answered(extracted, field):
                extracted[field] = match.group(1).strip()
        missing = [field for field in SUMMARY_REQUIRED_FIELDS if not self._answered(extracted, field)]
        return CollectionOutput(
            extracted_state=extracted,
            missing_fields=missing,
            follow_up_questions=[self._fallback_question(missing)],
            # 模型不可用时宁可继续收集，也不根据有限正则结果提前出摘要。
            ready_for_summary=False,
        )

    @staticmethod
    def _fallback_question(missing: list[str]) -> str:
        needed = set(missing)
        if "chief_complaint" in needed:
            return "想先了解一下，这次最困扰你的不适是什么？"
        if needed & {"onset", "duration"}:
            return "头痛是从什么时候开始的，已经持续多久了？"
        if needed & {"trend", "severity"}:
            return "现在疼痛大概多严重，是在加重、缓解，还是没什么变化？"
        if "associated_symptoms" in needed:
            return "除了头痛，还有其他不舒服吗？没有的话回复“没有”即可。"
        if needed & {"medical_history", "allergies", "current_medications"}:
            return "有既往病史、过敏或正在用药吗？都没有的话回复“都没有”即可。"
        return "还有什么你觉得需要补充的吗？"

    def _owned(self, consultation_id: int, user_id: int) -> dict[str, Any]:
        try:
            state = self.sessions.get(self.sessions.consultation_key(user_id, consultation_id))
        except SessionStoreUnavailable as exc:
            raise api_error(503, "SESSION_STORE_UNAVAILABLE", str(exc)) from exc
        if state is None:
            raise api_error(404, "CONSULTATION_NOT_FOUND", "预问诊会话不存在或已过期")
        return state

    def _save(self, state: dict[str, Any]) -> None:
        state["updated_at"] = self._now()
        try:
            self.sessions.set(self.sessions.consultation_key(state["user_id"], state["id"]), state)
        except SessionStoreUnavailable as exc:
            raise api_error(503, "SESSION_STORE_UNAVAILABLE", str(exc)) from exc

    @staticmethod
    def _message(role: str, content: str, structured_data: dict[str, Any] | None = None) -> dict[str, Any]:
        return {"id": randbits(MAX_CLIENT_SAFE_ID_BITS), "role": role, "content": content, "structured_data": structured_data, "created_at": ConsultationService._now()}

    @staticmethod
    def _answered(state: dict[str, Any], field: str) -> bool:
        value = state.get(field)
        return value is not None and (not isinstance(value, str) or bool(value.strip()))

    @staticmethod
    def _unique(values: list[str]) -> list[str]:
        return list(dict.fromkeys(values))

    @staticmethod
    def _state_conflict():
        return api_error(409, "CONSULTATION_STATE_CONFLICT", "当前预问诊状态不允许执行此操作")

    @staticmethod
    def _now() -> str:
        return datetime.now(UTC).isoformat()

    @staticmethod
    def _detail(state: dict[str, Any]) -> ConsultationDetail:
        return ConsultationDetail(
            id=state["id"], status=state["status"], risk_level=state["risk_level"],
            selected_hospital_id=state["selected_hospital_id"], recommended_department_id=state["recommended_department_id"],
            structured_state=state["structured_state"], missing_fields=state["missing_fields"], summary=state["summary"],
            messages=[ConsultationMessageView(**item) for item in state["messages"]],
            risk_assessments=[RiskAssessmentView(**item) for item in state["risk_assessments"]],
            summary_revisions=[SummaryRevisionView(**item) for item in state["summary_revisions"]],
            created_at=state["created_at"], updated_at=state["updated_at"],
        )

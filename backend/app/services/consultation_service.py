"""Natural pre-consultation dialogue with Redis-backed short-term memory."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from secrets import randbits
from typing import Any

from pydantic import ValidationError

from app.agents.pre_consultation.graph import PreConsultationAgent
from app.agents.pre_consultation.provider import CollectionOutput, DeepSeekError, DeepSeekProvider
from app.agents.pre_consultation.safety import RedFlagEngine
from app.core.errors import api_error
from app.schemas.consultation import (
    ConsultationCreated,
    ConsultationDetail,
    ConsultationMessageView,
    ConsultationSummaryUpdate,
    ConsultationTurnResponse,
    RedFlagItem,
    RiskAssessmentView,
    SummaryRevisionView,
)
from app.services.session_store import SessionStore, SessionStoreUnavailable


MAX_CLIENT_SAFE_ID_BITS = 52
# 这些信息可以通过几轮自然对话合并获取；任一项缺失都不能提前生成摘要。
SUMMARY_REQUIRED_FIELDS = (
    "chief_complaint", "onset", "duration", "severity", "trend",
    "associated_symptoms", "medical_history", "allergies", "current_medications",
)
EMERGENCY_REPLY = "你描述的情况可能需要立即就医，请尽快联系急救或前往就近急诊。"


class ConsultationService:
    """Coordinates one natural conversation and its extracted working summary."""

    def __init__(
        self,
        sessions: SessionStore,
        provider: DeepSeekProvider,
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
        try:
            output = await PreConsultationAgent(self.provider).invoke(
                messages=[{"role": item["role"], "content": item["content"]} for item in state["messages"]],
                structured_state=state["structured_state"],
            )
            return CollectionOutput.model_validate(output.model_dump(mode="python")), False
        except (DeepSeekError, ValidationError, AttributeError, RuntimeError):
            return self._fallback(state["structured_state"], content), True

    @staticmethod
    def _merge(current: dict[str, Any], update: dict[str, Any]) -> dict[str, Any]:
        return {**current, **{key: value for key, value in update.items() if value not in (None, "", [])}}

    def _reply(
        self,
        output: CollectionOutput,
        missing_required: list[str],
        used_fallback: bool,
    ) -> str:
        # 模型可先回答用户问题，再自然地衔接信息采集。
        parts = [output.assistant_reply] if output.assistant_reply else []
        if not used_fallback and output.follow_up_questions:
            parts.extend(output.follow_up_questions)
        if parts:
            return " ".join(parts)
        return self._fallback_question(missing_required)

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
        questions: list[str] = []
        if "chief_complaint" in needed:
            questions.append("请用自己的话说说这次最困扰你的不适是什么。")
        timing: list[str] = []
        if "onset" in needed:
            timing.append("从什么时候开始")
        if "duration" in needed:
            timing.append("持续多久")
        if timing:
            questions.append("请补充一下它" + "、".join(timing) + "。")
        course: list[str] = []
        if "trend" in needed:
            course.append("是变轻、没变化还是加重")
        if "severity" in needed:
            course.append("目前影响生活到什么程度")
        if course:
            questions.append("另外，" + "、".join(course) + "？")
        if "associated_symptoms" in needed:
            questions.append("除了这个不适，还有没有其他伴随症状？没有也可以直接说明。")
        if needed & {"medical_history", "allergies", "current_medications"}:
            questions.append("另外，请补充既往疾病、药物或食物过敏，以及目前正在使用的药物；没有或不清楚也请说明。")
        return " ".join(questions[:3]) or "请补充你认为重要的症状信息。"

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

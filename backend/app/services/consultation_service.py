from datetime import UTC, datetime
from typing import Any

from app.core.errors import api_error
from pydantic import ValidationError

from app.integrations.deepseek import (
    CollectionOutput,
    DeepSeekError,
    DeepSeekProvider,
)
from app.medical_rules.red_flags import RedFlagEngine
from app.models.consultation import Consultation, ConsultationStatus, MessageRole
from app.repositories.consultation_repository import ConsultationRepository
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


EMERGENCY_REPLY = (
    "你描述的情况可能需要立即就医，请尽快联系急救或前往就近急诊。"
)


class ConsultationService:
    def __init__(
        self,
        repository: ConsultationRepository,
        provider: DeepSeekProvider,
        red_flag_engine: RedFlagEngine | None = None,
    ) -> None:
        self.repository = repository
        self.provider = provider
        self.red_flag_engine = red_flag_engine or RedFlagEngine()

    def create(self, user_id: int) -> ConsultationCreated:
        consultation = self.repository.create(user_id)
        return self._created(consultation)

    def send_message(
        self, consultation_id: int, user_id: int, content: str
    ) -> ConsultationTurnResponse:
        consultation = self._owned(consultation_id, user_id)
        if consultation.status != ConsultationStatus.COLLECTING:
            raise self._state_conflict()

        prior_user_messages = [
            message.content
            for message in consultation.messages
            if message.role == MessageRole.USER
        ]
        user_message = self.repository.add_message(
            consultation, MessageRole.USER, content
        )
        matches = self.red_flag_engine.scan(content, prior_user_messages)
        matched_rules = [match.as_dict() for match in matches]
        self.repository.add_risk_assessment(
            consultation,
            user_message.id,
            matched_rules,
            self.red_flag_engine.version,
        )

        if matches:
            consultation.status = ConsultationStatus.EMERGENCY
            consultation.risk_level = "emergency"
            consultation.structured_state.missing_fields = []
            consultation.updated_at = datetime.now(UTC)
            self.repository.add_message(
                consultation,
                MessageRole.ASSISTANT,
                EMERGENCY_REPLY,
                {"matched_red_flags": matched_rules},
            )
            self.repository.commit()
            return ConsultationTurnResponse(
                consultation_id=consultation.id,
                status=consultation.status.value,
                agent_reply=EMERGENCY_REPLY,
                risk_level="emergency",
                matched_red_flags=[RedFlagItem(**item) for item in matched_rules],
                missing_fields=[],
                summary=None,
            )

        # The message and deterministic risk assessment are durable before any model call.
        self.repository.commit()
        model_messages = [
            {"role": message.role.value, "content": message.content}
            for message in consultation.messages
        ]
        try:
            provider_output = self.provider.collect(
                messages=model_messages,
                structured_state=consultation.structured_state.data,
            )
            # Provider implementations and test doubles are both untrusted boundaries.
            output = CollectionOutput.model_validate(
                provider_output.model_dump(mode="python")
            )
        except (DeepSeekError, ValidationError, AttributeError) as exc:
            raise api_error(
                503,
                "MODEL_UNAVAILABLE",
                "预问诊模型未配置或暂时不可用，请稍后重试",
            ) from exc

        merged_state = {
            **consultation.structured_state.data,
            **output.extracted_state,
        }
        consultation.structured_state.data = merged_state
        consultation.structured_state.missing_fields = output.missing_fields
        consultation.structured_state.version += 1
        consultation.updated_at = datetime.now(UTC)
        if output.ready_for_summary:
            if not merged_state.get("chief_complaint"):
                raise api_error(
                    503,
                    "MODEL_UNAVAILABLE",
                    "预问诊模型返回的信息不完整，请稍后重试",
                )
            consultation.status = ConsultationStatus.SUMMARY_REVIEW
            consultation.risk_level = "routine"
            consultation.current_summary = merged_state
            agent_reply = "请确认以下预问诊摘要。"
            self.repository.add_summary_revision(
                consultation, merged_state, confirmed=False
            )
        else:
            agent_reply = " ".join(output.follow_up_questions)

        self.repository.add_message(
            consultation,
            MessageRole.ASSISTANT,
            agent_reply,
            output.model_dump(mode="json"),
        )
        self.repository.commit()
        return ConsultationTurnResponse(
            consultation_id=consultation.id,
            status=consultation.status.value,
            agent_reply=agent_reply,
            risk_level=consultation.risk_level,
            matched_red_flags=[],
            missing_fields=consultation.structured_state.missing_fields,
            summary=consultation.current_summary,
        )

    def get(self, consultation_id: int, user_id: int) -> ConsultationDetail:
        return self._detail(self._owned(consultation_id, user_id))

    def update_summary(
        self,
        consultation_id: int,
        user_id: int,
        payload: ConsultationSummaryUpdate,
    ) -> ConsultationDetail:
        consultation = self._owned(consultation_id, user_id)
        if consultation.status != ConsultationStatus.SUMMARY_REVIEW:
            raise self._state_conflict()
        consultation.current_summary = payload.summary
        consultation.structured_state.data = payload.summary
        consultation.structured_state.version += 1
        consultation.updated_at = datetime.now(UTC)
        self.repository.add_summary_revision(
            consultation, payload.summary, payload.confirmed
        )
        if payload.confirmed:
            consultation.status = ConsultationStatus.SUMMARY_CONFIRMED
        self.repository.commit()
        refreshed = self._owned(consultation_id, user_id)
        return self._detail(refreshed)

    def _owned(self, consultation_id: int, user_id: int) -> Consultation:
        consultation = self.repository.get_owned(consultation_id, user_id)
        if consultation is None:
            raise api_error(
                404, "CONSULTATION_NOT_FOUND", "预问诊会话不存在"
            )
        return consultation

    @staticmethod
    def _state_conflict():
        return api_error(
            409,
            "CONSULTATION_STATE_CONFLICT",
            "当前预问诊状态不允许执行此操作",
        )

    @staticmethod
    def _created(consultation: Consultation) -> ConsultationCreated:
        return ConsultationCreated(
            id=consultation.id,
            status=consultation.status.value,
            risk_level=consultation.risk_level,
            selected_hospital_id=consultation.selected_hospital_id,
            recommended_department_id=consultation.recommended_department_id,
            created_at=consultation.created_at,
            updated_at=consultation.updated_at,
        )

    @staticmethod
    def _detail(consultation: Consultation) -> ConsultationDetail:
        return ConsultationDetail(
            id=consultation.id,
            status=consultation.status.value,
            risk_level=consultation.risk_level,
            selected_hospital_id=consultation.selected_hospital_id,
            recommended_department_id=consultation.recommended_department_id,
            structured_state=consultation.structured_state.data,
            missing_fields=consultation.structured_state.missing_fields,
            summary=consultation.current_summary,
            messages=[
                ConsultationMessageView(
                    id=message.id,
                    role=message.role.value,
                    content=message.content,
                    structured_data=message.structured_data,
                    created_at=message.created_at,
                )
                for message in consultation.messages
            ],
            risk_assessments=[
                RiskAssessmentView(
                    id=assessment.id,
                    risk_level=assessment.risk_level,
                    matched_rules=[
                        RedFlagItem(**item) for item in assessment.matched_rules
                    ],
                    rule_version=assessment.rule_version,
                    created_at=assessment.created_at,
                )
                for assessment in consultation.risk_assessments
            ],
            summary_revisions=[
                SummaryRevisionView(
                    revision_number=revision.revision_number,
                    summary=revision.summary,
                    confirmed=revision.confirmed,
                    created_at=revision.created_at,
                )
                for revision in consultation.summary_revisions
            ],
            created_at=consultation.created_at,
            updated_at=consultation.updated_at,
        )

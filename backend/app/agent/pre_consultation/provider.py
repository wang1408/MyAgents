"""Provider-neutral contracts for the pre-consultation workflow."""

import inspect
import re
from typing import Any, Protocol

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


ALLOWED_FIELDS = frozenset(
    {
        "chief_complaint", "onset", "duration", "severity", "trend",
        "associated_symptoms", "medical_history", "allergies",
        "current_medications", "patient_context",
    }
)
FIELD_ALIASES = {
    # Some OpenAI-compatible structured-output implementations return this
    # intuitive English synonym despite the schema field name. Keep the
    # boundary strict after normalizing it to the canonical protocol field.
    "symptom": "chief_complaint",
    "主诉": "chief_complaint", "起病时间": "onset", "发病时间": "onset",
    "持续时间": "duration", "严重程度": "severity", "变化趋势": "trend",
    "伴随症状": "associated_symptoms", "既往史": "medical_history", "病史": "medical_history",
    "过敏史": "allergies", "当前用药": "current_medications", "用药情况": "current_medications",
    "患者背景": "patient_context", "患者信息": "patient_context",
}


class CollectionOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    extracted_state: dict[str, Any] = Field(default_factory=dict)
    missing_fields: list[str] = Field(default_factory=list, max_length=10)
    follow_up_questions: list[str] = Field(min_length=0, max_length=3)
    assistant_reply: str | None = Field(default=None, max_length=400)
    ready_for_summary: bool = False

    @model_validator(mode="before")
    @classmethod
    def normalize_known_field_aliases(cls, value: Any) -> Any:
        if not isinstance(value, dict):
            return value
        normalized = dict(value)
        if isinstance(state := normalized.get("extracted_state"), dict):
            normalized_state: dict[str, Any] = {}
            for key, field_value in state.items():
                canonical = FIELD_ALIASES.get(key, key)
                if canonical in normalized_state:
                    raise ValueError(f"duplicate structured field: {canonical}")
                normalized_state[canonical] = field_value
            normalized["extracted_state"] = normalized_state
        if isinstance(missing := normalized.get("missing_fields"), list):
            normalized["missing_fields"] = [
                FIELD_ALIASES.get(item, item) if isinstance(item, str) else item
                for item in missing
            ]
        return normalized

    @field_validator("follow_up_questions")
    @classmethod
    def validate_questions(cls, questions: list[str]) -> list[str]:
        forbidden = re.compile(r"(?:你患有|你得了|已经确诊为|建议服用|请服用|建议挂号|建议挂.{0,8}科)")
        for question in questions:
            if not question.strip() or len(question) > 200:
                raise ValueError("follow-up question must contain 1-200 characters")
            if forbidden.search(question):
                raise ValueError("follow-up question crosses the workflow boundary")
        return questions

    @field_validator("assistant_reply")
    @classmethod
    def validate_assistant_reply(cls, reply: str | None) -> str | None:
        if reply is None:
            return None
        if not reply.strip():
            raise ValueError("assistant reply cannot be blank")
        if re.search(r"(?:你患有|你得了|已经确诊为|建议服用|请服用|建议挂号|建议挂.{0,8}科)", reply):
            raise ValueError("assistant reply crosses the workflow boundary")
        return reply

    @model_validator(mode="after")
    def validate_workflow_output(self) -> "CollectionOutput":
        unknown = set(self.extracted_state) - ALLOWED_FIELDS
        if unknown:
            raise ValueError(f"unsupported structured fields: {sorted(unknown)}")
        invalid_missing = set(self.missing_fields) - ALLOWED_FIELDS
        if invalid_missing:
            raise ValueError(f"unsupported missing fields: {sorted(invalid_missing)}")
        if self.ready_for_summary:
            if self.missing_fields or self.follow_up_questions:
                raise ValueError("ready summary cannot contain missing fields or questions")
        elif not self.follow_up_questions:
            raise ValueError("collecting output requires at least one question")
        return self


class PreConsultationProviderError(RuntimeError):
    """Provider failure at the pre-consultation workflow boundary."""


class PreConsultationProvider(Protocol):
    def collect(
        self, *, messages: list[dict[str, str]], structured_state: dict[str, Any],
        context: dict[str, Any] | None = None,
    ) -> CollectionOutput: ...


async def collect_from_provider(
    provider: PreConsultationProvider, *, messages: list[dict[str, str]],
    structured_state: dict[str, Any], context: dict[str, Any] | None = None,
) -> CollectionOutput:
    async_collect = getattr(provider, "acollect", None)
    collector = async_collect or provider.collect
    kwargs: dict[str, Any] = {"messages": messages, "structured_state": structured_state}
    # Existing provider doubles remain valid while production providers can
    # receive the bounded ContextEnvelope assembled by the workflow.
    if context is not None and "context" in inspect.signature(collector).parameters:
        kwargs["context"] = context
    result = collector(**kwargs)
    if inspect.isawaitable(result):
        result = await result
    return result


__all__ = ["CollectionOutput", "PreConsultationProviderError", "PreConsultationProvider", "collect_from_provider"]

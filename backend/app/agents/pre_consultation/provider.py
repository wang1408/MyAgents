"""DeepSeek transport and schema validation for pre-consultation."""

import inspect
import json
import re
from typing import Any, Protocol

import httpx
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    field_validator,
    model_validator,
)

from app.core.config import Settings


ALLOWED_FIELDS = frozenset(
    {
        "chief_complaint",
        "onset",
        "duration",
        "severity",
        "trend",
        "associated_symptoms",
        "medical_history",
        "allergies",
        "current_medications",
        "patient_context",
    }
)

FIELD_ALIASES = {
    "主诉": "chief_complaint",
    "起病时间": "onset",
    "发病时间": "onset",
    "持续时间": "duration",
    "严重程度": "severity",
    "变化趋势": "trend",
    "伴随症状": "associated_symptoms",
    "既往史": "medical_history",
    "病史": "medical_history",
    "过敏史": "allergies",
    "当前用药": "current_medications",
    "用药情况": "current_medications",
    "患者背景": "patient_context",
    "患者信息": "patient_context",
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
        """Normalize only explicitly allowed model-localized schema keys."""
        if not isinstance(value, dict):
            return value
        normalized = dict(value)
        state = normalized.get("extracted_state")
        if isinstance(state, dict):
            normalized_state: dict[str, Any] = {}
            for key, field_value in state.items():
                canonical = FIELD_ALIASES.get(key, key)
                if canonical in normalized_state:
                    raise ValueError(f"duplicate structured field: {canonical}")
                normalized_state[canonical] = field_value
            normalized["extracted_state"] = normalized_state
        missing = normalized.get("missing_fields")
        if isinstance(missing, list):
            normalized["missing_fields"] = [
                FIELD_ALIASES.get(item, item) if isinstance(item, str) else item
                for item in missing
            ]
        return normalized

    @field_validator("follow_up_questions")
    @classmethod
    def validate_questions(cls, questions: list[str]) -> list[str]:
        forbidden = re.compile(
            r"(?:你患有|你得了|已经确诊为|建议服用|请服用|建议挂号|建议挂.{0,8}科)"
        )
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
        forbidden = re.compile(
            r"(?:你患有|你得了|已经确诊为|建议服用|请服用|建议挂号|建议挂.{0,8}科)"
        )
        if forbidden.search(reply):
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


class DeepSeekError(RuntimeError):
    pass


class DeepSeekProvider(Protocol):
    def collect(
        self,
        *,
        messages: list[dict[str, str]],
        structured_state: dict[str, Any],
    ) -> CollectionOutput: ...


class HttpDeepSeekProvider:
    def __init__(self, settings: Settings) -> None:
        self.api_key = settings.deepseek_api_key
        self.base_url = settings.deepseek_api_base_url.rstrip("/")
        self.model = settings.deepseek_model
        # Pre-consultation needs a quick next question, not a long-form answer.
        self.timeout = min(settings.deepseek_request_timeout_seconds, 8.0)

    def collect(
        self,
        *,
        messages: list[dict[str, str]],
        structured_state: dict[str, Any],
    ) -> CollectionOutput:
        """Compatibility entry point; the LangGraph path uses ``acollect``."""
        if not self.api_key:
            raise DeepSeekError("DeepSeek is not configured")
        system_prompt = self._system_prompt(structured_state)
        try:
            response = httpx.post(
                f"{self.base_url}/chat/completions",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json=self._request_body(system_prompt, messages),
                timeout=self.timeout,
            )
            return self._parse_response(response)
        except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError, ValidationError) as exc:
            raise DeepSeekError("DeepSeek request or output validation failed") from exc

    async def acollect(
        self,
        *,
        messages: list[dict[str, str]],
        structured_state: dict[str, Any],
    ) -> CollectionOutput:
        if not self.api_key:
            raise DeepSeekError("DeepSeek is not configured")
        system_prompt = self._system_prompt(structured_state)
        try:
            # Native async I/O keeps slow model calls off the FastAPI event loop.
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(
                    f"{self.base_url}/chat/completions",
                    headers={"Authorization": f"Bearer {self.api_key}"},
                    json=self._request_body(system_prompt, messages),
                )
            return self._parse_response(response)
        except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError, ValidationError) as exc:
            raise DeepSeekError("DeepSeek request or output validation failed") from exc

    @staticmethod
    def _system_prompt(structured_state: dict[str, Any]) -> str:
        """Keep medical boundaries identical for sync compatibility and async use."""
        return (
            "你是耐心、自然的预问诊信息采集助手。请从整个对话中提取和更新结构化信息，"
            "不要机械地逐字段盘问，也不要重复用户已经回答过的内容；把相关缺失信息合并成"
            "1到3个自然、简短的追问。用户提出与症状或预问诊有关的普通问题时，可以先在"
            "assistant_reply 中自然、简短地回应，再衔接追问；不得诊断、处方、给药物剂量"
            "或给出最终挂号科室。"
            "只输出JSON，字段为 extracted_state、missing_fields、follow_up_questions、"
            "assistant_reply、ready_for_summary。"
            "extracted_state和missing_fields中的字段名必须保持以下英文原文，禁止翻译："
            "chief_complaint、onset、duration、severity、trend、associated_symptoms、"
            "medical_history、allergies、current_medications、patient_context。"
            "只有以下信息都已从用户对话明确获得（包括用户明确说无或不清楚）才可以把"
            "ready_for_summary 设为 true：chief_complaint、onset、duration、severity、trend、"
            "associated_symptoms、medical_history、allergies、current_medications。"
            "当仍有任何一项缺失时必须为 false。示例：{\"extracted_state\":{\"chief_complaint\":\"咳嗽\","
            "\"duration\":\"3天\"},\"missing_fields\":[\"severity\"],"
            "\"follow_up_questions\":[\"症状程度如何？\"],\"assistant_reply\":null,"
            "\"ready_for_summary\":false}。"
            f"当前结构化状态：{json.dumps(structured_state, ensure_ascii=False)}"
        )
    def _request_body(
        self, system_prompt: str, messages: list[dict[str, str]]
    ) -> dict[str, Any]:
        return {
            "model": self.model,
            "messages": [{"role": "system", "content": system_prompt}, *messages],
            # V4 Pro defaults to thinking mode. With a short JSON response this can
            # consume the entire output budget in reasoning and leave content empty.
            "thinking": {"type": "disabled"},
            "response_format": {"type": "json_object"},
            "temperature": 0,
            "max_tokens": 320,
        }

    @staticmethod
    def _parse_response(response: httpx.Response) -> CollectionOutput:
        response.raise_for_status()
        content = response.json()["choices"][0]["message"]["content"]
        return CollectionOutput.model_validate_json(content)


async def collect_from_provider(
    provider: DeepSeekProvider,
    *,
    messages: list[dict[str, str]],
    structured_state: dict[str, Any],
) -> CollectionOutput:
    """Await production providers and support small synchronous test doubles."""
    async_collect = getattr(provider, "acollect", None)
    if async_collect is not None:
        return await async_collect(messages=messages, structured_state=structured_state)
    result = provider.collect(messages=messages, structured_state=structured_state)
    if inspect.isawaitable(result):
        result = await result
    return result

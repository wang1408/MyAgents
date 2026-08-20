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


class CollectionOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    extracted_state: dict[str, Any] = Field(default_factory=dict)
    missing_fields: list[str] = Field(default_factory=list, max_length=10)
    follow_up_questions: list[str] = Field(min_length=0, max_length=3)
    ready_for_summary: bool = False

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
        self.timeout = settings.deepseek_request_timeout_seconds

    def collect(
        self,
        *,
        messages: list[dict[str, str]],
        structured_state: dict[str, Any],
    ) -> CollectionOutput:
        if not self.api_key:
            raise DeepSeekError("DeepSeek is not configured")
        system_prompt = (
            "你是预问诊信息采集器，只提取结构化信息并提出1到3个简短问题。"
            "禁止诊断、处方、药物剂量和最终挂号科室。只输出JSON，字段为"
            "extracted_state、missing_fields、follow_up_questions、ready_for_summary。"
            f"当前结构化状态：{json.dumps(structured_state, ensure_ascii=False)}"
        )
        try:
            response = httpx.post(
                f"{self.base_url}/chat/completions",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json={
                    "model": self.model,
                    "messages": [{"role": "system", "content": system_prompt}, *messages],
                    "response_format": {"type": "json_object"},
                    "temperature": 0,
                },
                timeout=self.timeout,
            )
            response.raise_for_status()
            content = response.json()["choices"][0]["message"]["content"]
            output = CollectionOutput.model_validate_json(content)
        except (
            httpx.HTTPError,
            KeyError,
            IndexError,
            TypeError,
            ValueError,
            ValidationError,
        ) as exc:
            raise DeepSeekError("DeepSeek request or output validation failed") from exc
        return output

"""Independent provider failure-mode tests."""

from types import SimpleNamespace

import httpx
import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.agents.pre_consultation.provider import CollectionOutput, DeepSeekError, HttpDeepSeekProvider


def provider() -> HttpDeepSeekProvider:
    return HttpDeepSeekProvider(
        Settings(
            database_url="sqlite://",
            jwt_secret_key="qa-jwt-secret-that-is-long-enough-for-tests",
            profile_encryption_secret="qa-profile-secret-that-is-long-enough-for-tests",
            deepseek_api_key="qa-key",
        )
    )


def test_provider_timeout_is_wrapped_without_leaking_upstream(monkeypatch):
    def timeout(*_args, **_kwargs):
        raise httpx.ReadTimeout("secret upstream timeout detail")

    monkeypatch.setattr(httpx, "post", timeout)
    with pytest.raises(DeepSeekError, match="validation failed"):
        provider().collect(messages=[], structured_state={})


@pytest.mark.parametrize(
    "content",
    [
        "not-json",
        '{"extracted_state":[],"missing_fields":[],"follow_up_questions":[]}',
        '{"extracted_state":{"diagnosis":"肺炎"},"missing_fields":[],"follow_up_questions":["继续？"]}',
        '{"extracted_state":{},"missing_fields":[],"follow_up_questions":[],"ready_for_summary":false}',
    ],
)
def test_malformed_structures_are_rejected(monkeypatch, content):
    response = SimpleNamespace(
        raise_for_status=lambda: None,
        json=lambda: {"choices": [{"message": {"content": content}}]},
    )
    monkeypatch.setattr(httpx, "post", lambda *_args, **_kwargs: response)
    with pytest.raises(DeepSeekError):
        provider().collect(messages=[], structured_state={})


@pytest.mark.parametrize(
    "question",
    [
        "你患有肺炎吗？",
        "请服用阿莫西林500mg。",
        "建议挂号到呼吸内科。",
    ],
)
def test_boundary_crossing_model_questions_are_rejected(question):
    with pytest.raises(ValidationError):
        CollectionOutput(
            extracted_state={"chief_complaint": "咳嗽"},
            missing_fields=["duration"],
            follow_up_questions=[question],
        )

from types import SimpleNamespace

import httpx
import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.agents.pre_consultation.provider import (
    CollectionOutput,
    DeepSeekError,
    HttpDeepSeekProvider,
)


def settings(**overrides) -> Settings:
    return Settings(
        database_url="sqlite://",
        jwt_secret_key="test-jwt-secret-that-is-long-enough-for-tests",
        profile_encryption_secret="test-profile-encryption-secret-that-is-long-enough",
        **overrides,
    )


def test_collection_output_rejects_more_than_three_questions() -> None:
    with pytest.raises(ValidationError):
        CollectionOutput(
            missing_fields=["severity"],
            follow_up_questions=["一？", "二？", "三？", "四？"],
        )


def test_collection_output_rejects_boundary_crossing_and_unknown_fields() -> None:
    with pytest.raises(ValidationError):
        CollectionOutput(
            extracted_state={"recommended_department_id": 1},
            follow_up_questions=["建议挂号到内科。"],
        )


def test_collection_output_normalizes_known_chinese_field_aliases() -> None:
    output = CollectionOutput.model_validate(
        {
            "extracted_state": {"主诉": "咳嗽", "持续时间": "3天"},
            "missing_fields": ["严重程度"],
            "follow_up_questions": ["症状程度如何？"],
            "ready_for_summary": False,
        }
    )

    assert output.extracted_state == {
        "chief_complaint": "咳嗽",
        "duration": "3天",
    }
    assert output.missing_fields == ["severity"]


def test_collection_output_rejects_unsafe_normal_chat_reply() -> None:
    with pytest.raises(ValidationError):
        CollectionOutput(
            assistant_reply="你患有肺炎，请服用阿莫西林。",
            follow_up_questions=["咳嗽持续多久了？"],
        )


def test_v4_pro_request_disables_thinking_for_short_json_output() -> None:
    provider = HttpDeepSeekProvider(settings(deepseek_api_key="fake-key"))

    body = provider._request_body("system", [{"role": "user", "content": "头痛"}])

    assert body["thinking"] == {"type": "disabled"}
    assert body["response_format"] == {"type": "json_object"}


def test_unconfigured_provider_fails_explicitly() -> None:
    with pytest.raises(DeepSeekError):
        HttpDeepSeekProvider(settings()).collect(messages=[], structured_state={})


def test_malformed_model_json_is_rejected(monkeypatch) -> None:
    response = SimpleNamespace(
        raise_for_status=lambda: None,
        json=lambda: {
            "choices": [
                {
                    "message": {
                        "content": '{"follow_up_questions":["建议挂号到内科。"]}'
                    }
                }
            ]
        },
    )
    monkeypatch.setattr(httpx, "post", lambda *_args, **_kwargs: response)
    provider = HttpDeepSeekProvider(settings(deepseek_api_key="fake-key"))
    with pytest.raises(DeepSeekError):
        provider.collect(messages=[], structured_state={})

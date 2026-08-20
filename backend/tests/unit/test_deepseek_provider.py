from types import SimpleNamespace

import httpx
import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.integrations.deepseek import (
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

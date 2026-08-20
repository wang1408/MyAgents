"""Independent malformed-upstream tests for the AMap adapter."""

from types import SimpleNamespace

import httpx
import pytest

from app.core.config import Settings
from app.integrations.amap import AmapAdapter


@pytest.fixture
def adapter() -> AmapAdapter:
    return AmapAdapter(
        Settings(
            database_url="sqlite://",
            jwt_secret_key="qa-jwt-secret-that-is-long-enough-for-tests",
            profile_encryption_secret="qa-profile-secret-that-is-long-enough-for-tests",
            amap_api_key="qa-key",
        )
    )


def result_for(adapter: AmapAdapter):
    return adapter.plan_route(
        origin_latitude=31.2,
        origin_longitude=121.4,
        destination_latitude=31.23,
        destination_longitude=121.47,
        destination_name="演示医院",
        mode="driving",
    )


@pytest.mark.parametrize(
    "payload",
    [
        {"status": "0"},
        {"status": "1", "route": {"paths": []}},
        {"status": "1", "route": {"paths": [{}]}},
        {"status": "1", "route": {"paths": [{"distance": "x", "duration": "1"}]}},
    ],
)
def test_malformed_or_rejected_upstream_degrades(adapter, monkeypatch, payload):
    response = SimpleNamespace(raise_for_status=lambda: None, json=lambda: payload)
    monkeypatch.setattr(httpx, "get", lambda *_args, **_kwargs: response)
    result = result_for(adapter)
    assert result.status == "navigation_only"
    assert result.distance_meters is None
    assert result.duration_seconds is None


def test_http_status_failure_degrades(adapter, monkeypatch):
    def raise_status():
        raise httpx.HTTPStatusError(
            "bad gateway",
            request=httpx.Request("GET", "https://restapi.amap.com"),
            response=httpx.Response(502),
        )

    response = SimpleNamespace(raise_for_status=raise_status)
    monkeypatch.setattr(httpx, "get", lambda *_args, **_kwargs: response)
    result = result_for(adapter)
    assert result.status == "navigation_only"
    assert (result.distance_meters, result.duration_seconds) == (None, None)


def test_negative_provider_values_are_not_accepted_as_available(
    adapter, monkeypatch
):
    response = SimpleNamespace(
        raise_for_status=lambda: None,
        json=lambda: {
            "status": "1",
            "route": {"paths": [{"distance": "-100", "duration": "-20"}]},
        },
    )
    monkeypatch.setattr(httpx, "get", lambda *_args, **_kwargs: response)
    result = result_for(adapter)
    assert result.status == "navigation_only"
    assert (result.distance_meters, result.duration_seconds) == (None, None)


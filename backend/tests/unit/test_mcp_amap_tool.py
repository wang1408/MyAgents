"""AMap is exposed through the MCP tool contract, not a business adapter."""

from types import SimpleNamespace

import httpx

from app.core.config import Settings
from app.mcp_server.tools.amap import AmapRouteInput, create_amap_tool


def _settings(**changes) -> Settings:
    values = {
        "database_url": "sqlite://",
        "jwt_secret_key": "test-jwt-secret-that-is-long-enough-for-tests",
        "profile_encryption_secret": "test-profile-encryption-secret-that-is-long-enough",
        "amap_api_key": "test-key",
    }
    values.update(changes)
    return Settings(**values)


def test_amap_mcp_tool_validates_contract_and_returns_provider_route(monkeypatch) -> None:
    response = SimpleNamespace(
        raise_for_status=lambda: None,
        json=lambda: {"status": "1", "route": {"paths": [{"distance": "3600", "duration": "900"}]}},
    )
    monkeypatch.setattr(httpx, "get", lambda *_args, **_kwargs: response)

    result = create_amap_tool(_settings()).invoke(
        AmapRouteInput(
            origin_latitude=31.22, origin_longitude=121.45,
            destination_latitude=31.23, destination_longitude=121.47,
            destination_name="演示医院", mode="driving",
        )
    )

    assert result.status == "available"
    assert (result.distance_meters, result.duration_seconds) == (3600, 900)


def test_amap_mcp_tool_keeps_navigation_only_fallback() -> None:
    result = create_amap_tool(_settings(amap_api_key=None)).invoke(
        AmapRouteInput(
            origin_latitude=31.22, origin_longitude=121.45,
            destination_latitude=31.23, destination_longitude=121.47,
            destination_name="演示医院",
        )
    )

    assert result.status == "navigation_only"
    assert result.distance_meters is None

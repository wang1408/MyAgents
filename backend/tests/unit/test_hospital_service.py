from types import SimpleNamespace

import httpx

from app.core.config import Settings
from app.integrations.amap import AmapAdapter
from app.services.hospital_service import HospitalService


def test_haversine_returns_expected_distance() -> None:
    distance = HospitalService.haversine_km(
        31.2304, 121.4737, 31.2450, 121.5000
    )
    assert 2.9 < distance < 3.1


def test_amap_without_key_returns_navigation_only() -> None:
    adapter = AmapAdapter(
        Settings(
            database_url="sqlite://",
            jwt_secret_key="test-jwt-secret-that-is-long-enough-for-tests",
            profile_encryption_secret=(
                "test-profile-encryption-secret-that-is-long-enough"
            ),
        )
    )
    result = adapter.plan_route(
        origin_latitude=31.22,
        origin_longitude=121.45,
        destination_latitude=31.23,
        destination_longitude=121.47,
        destination_name="明德综合医院（演示数据）",
        mode="driving",
    )
    assert result.status == "navigation_only"
    assert result.distance_meters is None
    assert result.duration_seconds is None
    assert result.navigation_url.startswith("https://uri.amap.com/navigation?")


def test_amap_failure_does_not_invent_distance(monkeypatch) -> None:
    settings = Settings(
        database_url="sqlite://",
        jwt_secret_key="test-jwt-secret-that-is-long-enough-for-tests",
        profile_encryption_secret="test-profile-encryption-secret-that-is-long-enough",
        amap_api_key="demo-key",
    )
    adapter = AmapAdapter(settings)

    def fail(*_args, **_kwargs):
        raise httpx.ConnectError("unavailable")

    monkeypatch.setattr(httpx, "get", fail)
    result = adapter.plan_route(
        origin_latitude=31.22,
        origin_longitude=121.45,
        destination_latitude=31.23,
        destination_longitude=121.47,
        destination_name="演示医院",
        mode="walking",
    )
    assert result.status == "navigation_only"
    assert (result.distance_meters, result.duration_seconds) == (None, None)


def test_amap_available_route_uses_provider_values(monkeypatch) -> None:
    settings = Settings(
        database_url="sqlite://",
        jwt_secret_key="test-jwt-secret-that-is-long-enough-for-tests",
        profile_encryption_secret="test-profile-encryption-secret-that-is-long-enough",
        amap_api_key="demo-key",
    )
    adapter = AmapAdapter(settings)
    response = SimpleNamespace(
        raise_for_status=lambda: None,
        json=lambda: {
            "status": "1",
            "route": {"paths": [{"distance": "3600", "duration": "900"}]},
        },
    )
    monkeypatch.setattr(httpx, "get", lambda *_args, **_kwargs: response)
    result = adapter.plan_route(
        origin_latitude=31.22,
        origin_longitude=121.45,
        destination_latitude=31.23,
        destination_longitude=121.47,
        destination_name="演示医院",
        mode="driving",
    )
    assert result.status == "available"
    assert result.distance_meters == 3600
    assert result.duration_seconds == 900

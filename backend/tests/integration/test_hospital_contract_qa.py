"""Independent QA acceptance coverage for hospital and navigation contracts."""

from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from sqlalchemy import select

from app.business.models.hospital import Hospital, HospitalDepartment, HospitalType, RecordStatus


def assert_contract_error(response, status_code: int, code: str | None = None) -> None:
    assert response.status_code == status_code
    detail = response.json().get("detail")
    assert isinstance(detail, dict)
    assert isinstance(detail.get("code"), str)
    assert isinstance(detail.get("message"), str)
    if code:
        assert detail["code"] == code


def nearby(client, headers, **overrides):
    params = {"latitude": 31.2304, "longitude": 121.4737, **overrides}
    return client.get("/api/v1/hospitals/nearby", params=params, headers=headers)


@pytest.mark.parametrize(
    ("params", "expected_status"),
    [
        ({"latitude": -90, "longitude": -180, "radius_km": 1}, 200),
        ({"latitude": 90, "longitude": 180, "radius_km": 100}, 200),
        ({"latitude": -90.0001, "longitude": 0}, 422),
        ({"latitude": 90.0001, "longitude": 0}, 422),
        ({"latitude": 0, "longitude": -180.0001}, 422),
        ({"latitude": 0, "longitude": 180.0001}, 422),
        ({"latitude": 0, "longitude": 0, "radius_km": 0.999}, 422),
        ({"latitude": 0, "longitude": 0, "radius_km": 100.001}, 422),
    ],
)
def test_nearby_coordinate_and_radius_boundaries(
    client, auth_headers, params, expected_status
):
    response = client.get(
        "/api/v1/hospitals/nearby", params=params, headers=auth_headers
    )
    assert response.status_code == expected_status
    if expected_status == 422:
        assert_contract_error(response, 422, "REQUEST_VALIDATION_ERROR")


@pytest.mark.parametrize(
    "params",
    [
        {"longitude": 121.4737},
        {"latitude": 31.2304},
    ],
)
def test_nearby_requires_both_coordinates(client, auth_headers, params):
    response = client.get(
        "/api/v1/hospitals/nearby", params=params, headers=auth_headers
    )
    assert_contract_error(response, 422, "REQUEST_VALIDATION_ERROR")


def test_default_radius_distance_order_and_zero_distance(client, auth_headers):
    response = nearby(client, auth_headers)
    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == len(payload["items"]) == 3
    distances = [item["distance_km"] for item in payload["items"]]
    assert distances == sorted(distances)
    assert distances[0] == 0


def test_demo_seed_contains_three_types_and_distinct_respiratory_names(
    client, auth_headers
):
    items = nearby(client, auth_headers, radius_km=100).json()["items"]
    assert {item["hospital_type"] for item in items} == {
        HospitalType.GENERAL.value,
        HospitalType.MATERNAL.value,
        HospitalType.CHILDREN.value,
    }
    names: set[str] = set()
    for hospital in items:
        assert "演示数据" in hospital["name"]
        detail = client.get(
            f"/api/v1/hospitals/{hospital['id']}", headers=auth_headers
        ).json()
        assert "演示" in detail["introduction"] or "虚构" in detail["introduction"]
        departments = client.get(
            f"/api/v1/hospitals/{hospital['id']}/departments", headers=auth_headers
        ).json()["items"]
        names.update(
            department["name"]
            for department in departments
            if department["standard_domain_code"] == "respiratory"
        )
    assert len(names) == 3


def test_domain_filter_is_structured_and_unknown_domain_is_not_ignored(
    client, auth_headers
):
    filtered = nearby(client, auth_headers, clinical_domain="pediatrics")
    assert filtered.status_code == 200
    assert filtered.json()["total"] == 1
    assert filtered.json()["items"][0]["hospital_type"] == "children"
    assert "服务能力" in filtered.json()["items"][0]["matched_capability"]
    assert "推荐" not in filtered.json()["items"][0]["matched_capability"]

    unknown = nearby(client, auth_headers, clinical_domain="does_not_exist")
    assert unknown.json() == {"items": [], "total": 0}


def test_disabled_hospital_and_department_are_hidden_and_cross_hospital_isolated(
    client, auth_headers
):
    with client.app.state.database.session_factory() as session:
        hospitals = list(session.scalars(select(Hospital).order_by(Hospital.id)))
        first, disabled = hospitals[0], hospitals[-1]
        first_department_ids = {
            department.id for department in first.departments
        }
        foreign_department_ids = {
            department.id for department in disabled.departments
        }
        disabled_department = first.departments[0]
        disabled_department.status = RecordStatus.INACTIVE
        disabled.status = RecordStatus.INACTIVE
        disabled_id = disabled.id
        disabled_department_id = disabled_department.id
        session.commit()

    result = nearby(client, auth_headers, radius_km=100).json()
    assert disabled_id not in {item["id"] for item in result["items"]}
    assert_contract_error(
        client.get(f"/api/v1/hospitals/{disabled_id}", headers=auth_headers),
        404,
        "HOSPITAL_NOT_FOUND",
    )
    assert_contract_error(
        client.get(
            f"/api/v1/hospitals/{disabled_id}/departments", headers=auth_headers
        ),
        404,
        "HOSPITAL_NOT_FOUND",
    )

    departments = client.get(
        f"/api/v1/hospitals/{first.id}/departments", headers=auth_headers
    ).json()["items"]
    returned_ids = {department["id"] for department in departments}
    assert disabled_department_id not in returned_ids
    assert returned_ids <= first_department_ids
    assert returned_ids.isdisjoint(foreign_department_ids)


@pytest.mark.parametrize("mode", ["driving", "walking", "transit"])
def test_route_without_key_is_navigation_only_and_targets_hospital(
    client, auth_headers, mode
):
    hospital = nearby(client, auth_headers).json()["items"][0]
    response = client.get(
        f"/api/v1/hospitals/{hospital['id']}/route",
        params={
            "origin_latitude": 31.2,
            "origin_longitude": 121.4,
            "mode": mode,
        },
        headers=auth_headers,
    )
    assert response.status_code == 200
    route = response.json()
    assert route["status"] == "navigation_only"
    assert route["distance_meters"] is None
    assert route["duration_seconds"] is None
    parsed = urlparse(route["navigation_url"])
    assert parsed.scheme == "https" and parsed.netloc == "uri.amap.com"
    destination = parse_qs(parsed.query)["to"][0]
    assert destination.startswith(f"{hospital['longitude']},{hospital['latitude']},")


@pytest.mark.parametrize(
    ("origin_latitude", "origin_longitude", "expected"),
    [(-90, -180, 200), (90, 180, 200), (-90.01, 0, 422), (0, 180.01, 422)],
)
def test_route_origin_boundaries(
    client,
    auth_headers,
    origin_latitude,
    origin_longitude,
    expected,
):
    response = client.get(
        "/api/v1/hospitals/1/route",
        params={
            "origin_latitude": origin_latitude,
            "origin_longitude": origin_longitude,
        },
        headers=auth_headers,
    )
    assert response.status_code == expected


def test_route_upstream_timeout_degrades_without_inventing_values(
    client, auth_headers, monkeypatch
):
    adapter = client.app.state.amap_adapter
    adapter.api_key = "qa-demo-key"

    def timeout(*_args, **_kwargs):
        raise httpx.ReadTimeout("upstream timed out")

    monkeypatch.setattr(httpx, "get", timeout)
    response = client.get(
        "/api/v1/hospitals/1/route",
        params={"origin_latitude": 31.2, "origin_longitude": 121.4},
        headers=auth_headers,
    )
    assert response.status_code == 200
    assert response.json()["status"] == "navigation_only"
    assert response.json()["distance_meters"] is None
    assert response.json()["duration_seconds"] is None


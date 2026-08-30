from sqlalchemy import func, select

from app.business.models.hospital import Hospital, HospitalDepartment, StandardClinicalDomain
from app.business.services.demo_seed import seed_demo_hospitals


def test_hospital_endpoints_require_authentication(client) -> None:
    response = client.get(
        "/api/v1/hospitals/nearby",
        params={"latitude": 31.2304, "longitude": 121.4737},
    )
    assert response.status_code == 401
    assert response.json()["detail"]["code"] == "AUTH_UNAUTHORIZED"


def test_nearby_hospitals_are_sorted_and_labeled_demo(client, auth_headers) -> None:
    response = client.get(
        "/api/v1/hospitals/nearby",
        params={
            "latitude": 31.2304,
            "longitude": 121.4737,
            "radius_km": 20,
        },
        headers=auth_headers,
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 3
    distances = [item["distance_km"] for item in payload["items"]]
    assert distances == sorted(distances)
    assert all("演示数据" in item["name"] for item in payload["items"])
    assert all(item["matched_capability"] is None for item in payload["items"])


def test_nearby_hospital_filters_by_structured_domain(client, auth_headers) -> None:
    response = client.get(
        "/api/v1/hospitals/nearby",
        params={
            "latitude": 31.2304,
            "longitude": 121.4737,
            "radius_km": 20,
            "clinical_domain": "respiratory",
        },
        headers=auth_headers,
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 3
    assert all(
        item["matched_capability"] == "具有呼吸系统相关服务能力"
        for item in payload["items"]
    )
    assert all(
            item["verification_status"] == "demo"
        for item in payload["items"]
    )


def test_unknown_domain_and_small_radius_return_no_match(client, auth_headers) -> None:
    unknown = client.get(
        "/api/v1/hospitals/nearby",
        params={
            "latitude": 31.2304,
            "longitude": 121.4737,
            "clinical_domain": "unknown",
        },
        headers=auth_headers,
    )
    assert unknown.status_code == 200
    assert unknown.json() == {"items": [], "total": 0}

    nearby = client.get(
        "/api/v1/hospitals/nearby",
        params={
            "latitude": 31.2304,
            "longitude": 121.4737,
            "radius_km": 1,
        },
        headers=auth_headers,
    )
    assert nearby.status_code == 200
    assert nearby.json()["total"] == 1


def test_detail_and_active_departments_use_hospital_specific_names(
    client, auth_headers
) -> None:
    nearby = client.get(
        "/api/v1/hospitals/nearby",
        params={"latitude": 31.2304, "longitude": 121.4737},
        headers=auth_headers,
    ).json()
    hospital_ids = [item["id"] for item in nearby["items"]]
    respiratory_names = set()
    for hospital_id in hospital_ids:
        detail = client.get(
            f"/api/v1/hospitals/{hospital_id}", headers=auth_headers
        )
        assert detail.status_code == 200
        assert "演示数据" in detail.json()["name"]
        departments = client.get(
            f"/api/v1/hospitals/{hospital_id}/departments", headers=auth_headers
        )
        assert departments.status_code == 200
        for department in departments.json()["items"]:
            if department["standard_domain_code"] == "respiratory":
                respiratory_names.add(department["name"])
    assert respiratory_names == {
        "呼吸与危重症医学科",
        "孕产妇内科联合门诊",
        "儿童呼吸中心门诊",
    }


def test_missing_hospital_has_contract_error(client, auth_headers) -> None:
    response = client.get("/api/v1/hospitals/99999", headers=auth_headers)
    assert response.status_code == 404
    assert response.json()["detail"] == {
        "code": "HOSPITAL_NOT_FOUND",
        "message": "医院不存在或未启用",
    }


def test_route_without_amap_key_returns_navigation_only(client, auth_headers) -> None:
    hospital_id = client.get(
        "/api/v1/hospitals/nearby",
        params={"latitude": 31.2304, "longitude": 121.4737},
        headers=auth_headers,
    ).json()["items"][0]["id"]
    response = client.get(
        f"/api/v1/hospitals/{hospital_id}/route",
        params={
            "origin_latitude": 31.2304,
            "origin_longitude": 121.4737,
            "mode": "driving",
        },
        headers=auth_headers,
    )
    assert response.status_code == 200
    assert response.json()["status"] == "navigation_only"
    assert response.json()["distance_meters"] is None
    assert response.json()["duration_seconds"] is None
    assert response.json()["navigation_url"].startswith(
        "https://uri.amap.com/navigation?"
    )


def test_seed_is_idempotent(client) -> None:
    with client.app.state.database.session_factory() as session:
        seed_demo_hospitals(session)
        seed_demo_hospitals(session)
        assert session.scalar(select(func.count(Hospital.id))) == 3
        assert session.scalar(select(func.count(StandardClinicalDomain.id))) == 4
        assert session.scalar(select(func.count(HospitalDepartment.id))) == 6


def test_invalid_location_and_mode_return_422(client, auth_headers) -> None:
    invalid_location = client.get(
        "/api/v1/hospitals/nearby",
        params={"latitude": 91, "longitude": 121.47},
        headers=auth_headers,
    )
    assert invalid_location.status_code == 422
    invalid_mode = client.get(
        "/api/v1/hospitals/1/route",
        params={
            "origin_latitude": 31.23,
            "origin_longitude": 121.47,
            "mode": "flying",
        },
        headers=auth_headers,
    )
    assert invalid_mode.status_code == 422

from app.business.services.hospital_service import HospitalService


def test_haversine_returns_expected_distance() -> None:
    distance = HospitalService.haversine_km(
        31.2304, 121.4737, 31.2450, 121.5000
    )
    assert 2.9 < distance < 3.1

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.business.services.demo_seed import seed_demo_hospitals


@pytest.fixture
def client(tmp_path):
    database_path = (tmp_path / "test.db").as_posix()
    settings = Settings(
        environment="test",
        database_url=f"sqlite:///{database_path}",
        create_database_tables=True,
        jwt_secret_key="test-jwt-secret-that-is-long-enough-for-tests",
        profile_encryption_secret="test-profile-encryption-secret-that-is-long-enough",
        report_storage_path=str(tmp_path / "private-reports"),
    )
    with TestClient(create_app(settings)) as test_client:
        with test_client.app.state.database.session_factory() as session:
            seed_demo_hospitals(session)
        yield test_client


@pytest.fixture
def registered_user(client):
    payload = {
        "username": "demo_user",
        "password": "StrongPass123",
        "phone": "13800000000",
    }
    response = client.post("/api/v1/auth/register", json=payload)
    assert response.status_code == 201
    return payload


@pytest.fixture
def auth_headers(client, registered_user):
    response = client.post(
        "/api/v1/auth/login",
        json={
            "username": registered_user["username"],
            "password": registered_user["password"],
        },
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}

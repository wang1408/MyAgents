def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "mediguide-api"}


def test_register_login_and_get_current_user(client, registered_user):
    login = client.post(
        "/api/v1/auth/login",
        json={"username": "DEMO_USER", "password": registered_user["password"]},
    )
    assert login.status_code == 200
    token = login.json()
    assert token["token_type"] == "bearer"
    assert token["expires_in"] == 3600

    current = client.get(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {token['access_token']}"},
    )
    assert current.status_code == 200
    assert current.json()["username"] == "demo_user"
    assert current.json()["profile"] == {
        "nickname": None,
        "birth_date": None,
        "biological_sex": None,
        "allergies": None,
        "medical_history": None,
        "current_medications": None,
    }


def test_registration_conflicts_return_contract_error(client, registered_user):
    response = client.post(
        "/api/v1/auth/register",
        json={
            "username": "another_user",
            "password": "StrongPass456",
            "phone": registered_user["phone"],
        },
    )
    assert response.status_code == 409
    assert response.json() == {
        "detail": {
            "code": "AUTH_ACCOUNT_CONFLICT",
            "message": "用户名或手机号已存在",
        }
    }


def test_bad_login_and_missing_token_return_401(client, registered_user):
    bad_login = client.post(
        "/api/v1/auth/login",
        json={"username": "demo_user", "password": "WrongPass123"},
    )
    assert bad_login.status_code == 401
    assert bad_login.json()["detail"]["code"] == "AUTH_INVALID_CREDENTIALS"

    missing_token = client.get("/api/v1/users/me")
    assert missing_token.status_code == 401
    assert missing_token.json()["detail"]["code"] == "AUTH_UNAUTHORIZED"


def test_invalid_registration_is_422(client):
    response = client.post(
        "/api/v1/auth/register",
        json={"username": "x", "password": "password", "phone": "123"},
    )
    assert response.status_code == 422


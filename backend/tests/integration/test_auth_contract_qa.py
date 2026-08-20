"""Independent acceptance tests owned by QA for the stage-one API contract."""

from datetime import UTC, datetime, timedelta

import jwt


def assert_contract_error(response, status_code: int, code: str | None = None) -> None:
    assert response.status_code == status_code
    detail = response.json().get("detail")
    assert isinstance(detail, dict), "error detail must use the documented object shape"
    assert isinstance(detail.get("code"), str)
    assert isinstance(detail.get("message"), str)
    if code is not None:
        assert detail["code"] == code


def test_registration_requires_phone_per_public_contract(client):
    response = client.post(
        "/api/v1/auth/register",
        json={"username": "no_phone_user", "password": "StrongPass123"},
    )
    assert_contract_error(response, 422)


def test_duplicate_username_and_phone_are_both_conflicts(client, registered_user):
    duplicate_username = client.post(
        "/api/v1/auth/register",
        json={
            "username": registered_user["username"].upper(),
            "password": "AnotherPass123",
            "phone": "13800000001",
        },
    )
    assert_contract_error(duplicate_username, 409, "AUTH_ACCOUNT_CONFLICT")

    duplicate_phone = client.post(
        "/api/v1/auth/register",
        json={
            "username": "another_contract_user",
            "password": "AnotherPass123",
            "phone": registered_user["phone"],
        },
    )
    assert_contract_error(duplicate_phone, 409, "AUTH_ACCOUNT_CONFLICT")


def test_unknown_user_and_wrong_password_have_same_public_error(client, registered_user):
    wrong_password = client.post(
        "/api/v1/auth/login",
        json={"username": registered_user["username"], "password": "WrongPass123"},
    )
    unknown_user = client.post(
        "/api/v1/auth/login",
        json={"username": "unknown_contract_user", "password": "WrongPass123"},
    )
    assert_contract_error(wrong_password, 401, "AUTH_INVALID_CREDENTIALS")
    assert unknown_user.status_code == wrong_password.status_code
    assert unknown_user.json() == wrong_password.json()


def test_invalid_and_expired_tokens_are_rejected_without_internal_details(client):
    invalid = client.get(
        "/api/v1/users/me",
        headers={"Authorization": "Bearer definitely-not-a-jwt"},
    )
    assert_contract_error(invalid, 401, "AUTH_UNAUTHORIZED")

    settings = client.app.state.settings
    now = datetime.now(UTC)
    expired_token = jwt.encode(
        {
            "sub": "1",
            "type": "access",
            "iat": now - timedelta(hours=2),
            "exp": now - timedelta(hours=1),
        },
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )
    expired = client.get(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {expired_token}"},
    )
    assert_contract_error(expired, 401, "AUTH_UNAUTHORIZED")


def test_profile_update_requires_authentication_and_does_not_mutate(client, auth_headers):
    unauthenticated = client.put(
        "/api/v1/users/me/profile",
        json={"nickname": "不应保存"},
    )
    assert_contract_error(unauthenticated, 401, "AUTH_UNAUTHORIZED")

    current = client.get("/api/v1/users/me", headers=auth_headers)
    assert current.status_code == 200
    assert current.json()["profile"]["nickname"] is None


def test_validation_errors_follow_the_documented_error_envelope(client):
    response = client.post(
        "/api/v1/auth/register",
        json={"username": "x", "password": "weak", "phone": "123"},
    )
    assert_contract_error(response, 422)


from sqlalchemy import text

from app.business.models.user import User


def _row_counts(client) -> dict[str, int]:
    with client.app.state.database.session_factory() as session:
        tables = session.execute(
            text("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")
        ).scalars()
        return {
            name: session.execute(text(f'SELECT COUNT(*) FROM "{name}"')).scalar_one()
            for name in tables
        }


def test_pre_consultation_is_short_lived_and_never_creates_sql_rows(client, auth_headers) -> None:
    before = _row_counts(client)

    created = client.post("/api/v1/pre-consultations", json={}, headers=auth_headers)
    assert created.status_code == 201
    consultation_id = created.json()["id"]
    with client.app.state.database.session_factory() as session:
        user_id = session.query(User.id).filter_by(username="demo_user").scalar()
    redis_key = client.app.state.consultation_sessions.consultation_key(
        user_id, consultation_id
    )
    assert client.app.state.consultation_sessions.client.ttl(redis_key) > 0
    turn = client.post(
        f"/api/v1/pre-consultations/{consultation_id}/messages",
        json={"content": "咳嗽三天"},
        headers=auth_headers,
    )

    assert turn.status_code == 200
    cached = client.app.state.consultation_sessions.get(redis_key)
    assert cached is not None
    assert cached["messages"][0]["content"] == "咳嗽三天"
    assert _row_counts(client) == before


def test_short_lived_consultation_id_is_safe_for_javascript_clients(client, auth_headers) -> None:
    created = client.post("/api/v1/pre-consultations", json={}, headers=auth_headers)

    assert created.status_code == 201
    assert 0 < created.json()["id"] <= 2**53 - 1


def test_short_lived_consultation_is_scoped_to_its_owner(client, auth_headers) -> None:
    created = client.post("/api/v1/pre-consultations", json={}, headers=auth_headers)
    consultation_id = created.json()["id"]
    other = client.post(
        "/api/v1/auth/register",
        json={"username": "memory_other", "password": "StrongPass123", "phone": "13800000001"},
    )
    assert other.status_code == 201
    login = client.post(
        "/api/v1/auth/login", json={"username": "memory_other", "password": "StrongPass123"}
    )
    other_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    response = client.get(f"/api/v1/pre-consultations/{consultation_id}", headers=other_headers)

    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "CONSULTATION_NOT_FOUND"

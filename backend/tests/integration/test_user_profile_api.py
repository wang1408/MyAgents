from sqlalchemy import text


def test_update_profile_is_partial_and_round_trips(client, auth_headers):
    payload = {
        "nickname": "小明",
        "birth_date": "1995-06-15",
        "biological_sex": "male",
        "allergies": "青霉素",
        "medical_history": "无",
        "current_medications": "无",
    }
    response = client.put("/api/v1/users/me/profile", json=payload, headers=auth_headers)
    assert response.status_code == 200
    assert response.json()["profile"] == payload

    partial = client.put(
        "/api/v1/users/me/profile",
        json={"nickname": "新昵称"},
        headers=auth_headers,
    )
    assert partial.status_code == 200
    assert partial.json()["profile"]["nickname"] == "新昵称"
    assert partial.json()["profile"]["allergies"] == "青霉素"


def test_sensitive_health_fields_are_encrypted_at_rest(client, auth_headers):
    response = client.put(
        "/api/v1/users/me/profile",
        json={"allergies": "青霉素"},
        headers=auth_headers,
    )
    assert response.status_code == 200
    database = client.app.state.database
    with database.engine.connect() as connection:
        stored = connection.execute(text("select allergies from patient_profiles")).scalar_one()
    assert stored != "青霉素"
    assert "青霉素" not in stored


def test_future_birth_date_is_rejected(client, auth_headers):
    response = client.put(
        "/api/v1/users/me/profile",
        json={"birth_date": "2999-01-01"},
        headers=auth_headers,
    )
    assert response.status_code == 422


from app.integrations.deepseek import CollectionOutput, DeepSeekError


class FakeProvider:
    def __init__(self, outputs: list[CollectionOutput] | None = None) -> None:
        self.outputs = outputs or []
        self.calls = 0

    def collect(self, *, messages, structured_state) -> CollectionOutput:
        self.calls += 1
        return self.outputs.pop(0)


class FailingProvider:
    def collect(self, *, messages, structured_state) -> CollectionOutput:
        raise DeepSeekError("provider failed")


def create_consultation(client, auth_headers) -> int:
    response = client.post(
        "/api/v1/pre-consultations", json={}, headers=auth_headers
    )
    assert response.status_code == 201
    payload = response.json()
    assert payload["status"] == "collecting"
    assert payload["selected_hospital_id"] is None
    assert payload["recommended_department_id"] is None
    return payload["id"]


def register_and_login(client, username: str, phone: str) -> dict[str, str]:
    password = "StrongPass123"
    assert client.post(
        "/api/v1/auth/register",
        json={"username": username, "password": password, "phone": phone},
    ).status_code == 201
    token = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    ).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_danger_is_screened_before_model_call(client, auth_headers) -> None:
    provider = FakeProvider()
    client.app.state.preconsult_provider = provider
    consultation_id = create_consultation(client, auth_headers)
    response = client.post(
        f"/api/v1/pre-consultations/{consultation_id}/messages",
        json={"content": "我现在胸痛并且呼吸困难"},
        headers=auth_headers,
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "emergency"
    assert payload["risk_level"] == "emergency"
    assert payload["matched_red_flags"][0]["code"] == (
        "CHEST_PAIN_BREATHING_DIFFICULTY"
    )
    assert provider.calls == 0


def test_danger_can_be_assembled_from_prior_context_before_model_call(
    client, auth_headers
) -> None:
    provider = FakeProvider(
        [
            CollectionOutput(
                extracted_state={"chief_complaint": "胸痛"},
                missing_fields=["associated_symptoms"],
                follow_up_questions=["是否伴有呼吸困难？"],
            )
        ]
    )
    client.app.state.preconsult_provider = provider
    consultation_id = create_consultation(client, auth_headers)
    first = client.post(
        f"/api/v1/pre-consultations/{consultation_id}/messages",
        json={"content": "我从早上开始胸痛"},
        headers=auth_headers,
    )
    assert first.status_code == 200
    second = client.post(
        f"/api/v1/pre-consultations/{consultation_id}/messages",
        json={"content": "现在呼吸很困难"},
        headers=auth_headers,
    )
    assert second.status_code == 200
    assert second.json()["status"] == "emergency"
    assert provider.calls == 1


def test_normal_collection_without_key_returns_503_but_keeps_risk_audit(
    client, auth_headers
) -> None:
    consultation_id = create_consultation(client, auth_headers)
    response = client.post(
        f"/api/v1/pre-consultations/{consultation_id}/messages",
        json={"content": "我咳嗽三天"},
        headers=auth_headers,
    )
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "MODEL_UNAVAILABLE"
    detail = client.get(
        f"/api/v1/pre-consultations/{consultation_id}", headers=auth_headers
    ).json()
    assert [message["content"] for message in detail["messages"]] == [
        "我咳嗽三天"
    ]
    assert len(detail["risk_assessments"]) == 1
    assert detail["risk_assessments"][0]["matched_rules"] == []


def test_collection_to_summary_review_and_confirmation_is_audited(
    client, auth_headers
) -> None:
    provider = FakeProvider(
        [
            CollectionOutput(
                extracted_state={"chief_complaint": "咳嗽", "duration": "3天"},
                missing_fields=["severity", "associated_symptoms"],
                follow_up_questions=["症状严重程度如何？", "是否还有发热？"],
            ),
            CollectionOutput(
                extracted_state={
                    "chief_complaint": "咳嗽",
                    "duration": "3天",
                    "severity": "轻度",
                    "associated_symptoms": ["无发热", "无呼吸困难"],
                },
                missing_fields=[],
                follow_up_questions=[],
                ready_for_summary=True,
            ),
        ]
    )
    client.app.state.preconsult_provider = provider
    consultation_id = create_consultation(client, auth_headers)
    first = client.post(
        f"/api/v1/pre-consultations/{consultation_id}/messages",
        json={"content": "我咳嗽三天"},
        headers=auth_headers,
    )
    assert first.status_code == 200
    assert first.json()["status"] == "collecting"
    assert len(first.json()["agent_reply"].split("？")) - 1 == 2
    second = client.post(
        f"/api/v1/pre-consultations/{consultation_id}/messages",
        json={"content": "轻度，没有发热和呼吸困难"},
        headers=auth_headers,
    )
    assert second.status_code == 200
    assert second.json()["status"] == "summary_review"
    assert second.json()["summary"]["chief_complaint"] == "咳嗽"

    before = client.get(
        f"/api/v1/pre-consultations/{consultation_id}", headers=auth_headers
    ).json()
    original_messages = [item["content"] for item in before["messages"]]
    updated_summary = {
        **second.json()["summary"],
        "severity": "中度",
    }
    confirmed = client.put(
        f"/api/v1/pre-consultations/{consultation_id}/summary",
        json={"summary": updated_summary, "confirmed": True},
        headers=auth_headers,
    )
    assert confirmed.status_code == 200
    payload = confirmed.json()
    assert payload["status"] == "summary_confirmed"
    assert payload["summary"]["severity"] == "中度"
    assert [item["confirmed"] for item in payload["summary_revisions"]] == [
        False,
        True,
    ]
    assert [item["content"] for item in payload["messages"]] == original_messages
    assert payload["selected_hospital_id"] is None
    assert payload["recommended_department_id"] is None


def test_emergency_cannot_be_reopened_as_summary(client, auth_headers) -> None:
    consultation_id = create_consultation(client, auth_headers)
    client.post(
        f"/api/v1/pre-consultations/{consultation_id}/messages",
        json={"content": "伤口大量出血，止不住"},
        headers=auth_headers,
    )
    response = client.put(
        f"/api/v1/pre-consultations/{consultation_id}/summary",
        json={"summary": {"chief_complaint": "出血"}, "confirmed": True},
        headers=auth_headers,
    )
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "CONSULTATION_STATE_CONFLICT"


def test_summary_cannot_inject_department_or_diagnosis_fields(
    client, auth_headers
) -> None:
    consultation_id = create_consultation(client, auth_headers)
    response = client.put(
        f"/api/v1/pre-consultations/{consultation_id}/summary",
        json={
            "summary": {
                "chief_complaint": "咳嗽",
                "recommended_department_id": 10,
            },
            "confirmed": True,
        },
        headers=auth_headers,
    )
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "REQUEST_VALIDATION_ERROR"


def test_consultations_are_hidden_from_other_users(client, auth_headers) -> None:
    consultation_id = create_consultation(client, auth_headers)
    other_headers = register_and_login(client, "other_user", "13900000000")
    get_response = client.get(
        f"/api/v1/pre-consultations/{consultation_id}", headers=other_headers
    )
    send_response = client.post(
        f"/api/v1/pre-consultations/{consultation_id}/messages",
        json={"content": "咳嗽"},
        headers=other_headers,
    )
    assert get_response.status_code == send_response.status_code == 404
    assert get_response.json()["detail"]["code"] == "CONSULTATION_NOT_FOUND"


def test_provider_failure_is_contract_503(client, auth_headers) -> None:
    client.app.state.preconsult_provider = FailingProvider()
    consultation_id = create_consultation(client, auth_headers)
    response = client.post(
        f"/api/v1/pre-consultations/{consultation_id}/messages",
        json={"content": "头疼一天"},
        headers=auth_headers,
    )
    assert response.status_code == 503
    assert response.json()["detail"] == {
        "code": "MODEL_UNAVAILABLE",
        "message": "预问诊模型未配置或暂时不可用，请稍后重试",
    }

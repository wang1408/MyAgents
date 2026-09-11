from app.agent.pre_consultation.provider import CollectionOutput, PreConsultationProviderError


class FakeProvider:
    def __init__(self, outputs: list[CollectionOutput] | None = None) -> None:
        self.outputs = outputs or []
        self.calls = 0

    def collect(self, *, messages, structured_state) -> CollectionOutput:
        self.calls += 1
        return self.outputs.pop(0)


class FailingProvider:
    def collect(self, *, messages, structured_state) -> CollectionOutput:
        raise PreConsultationProviderError("provider failed")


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


def test_normal_collection_is_kept_in_redis_short_term_memory(client, auth_headers) -> None:
    client.app.state.preconsult_provider = FailingProvider()
    consultation_id = create_consultation(client, auth_headers)
    response = client.post(
        f"/api/v1/pre-consultations/{consultation_id}/messages",
        json={"content": "我咳嗽三天"},
        headers=auth_headers,
    )
    assert response.status_code == 200
    assert response.json()["status"] == "collecting"
    detail = client.get(
        f"/api/v1/pre-consultations/{consultation_id}", headers=auth_headers
    ).json()
    assert [message["content"] for message in detail["messages"]][:1] == ["我咳嗽三天"]
    assert len(detail["risk_assessments"]) == 1
    assert detail["risk_assessments"][0]["matched_rules"] == []


def test_fallback_never_creates_summary_from_incomplete_information(
    client, auth_headers
) -> None:
    client.app.state.preconsult_provider = FailingProvider()
    consultation_id = create_consultation(client, auth_headers)
    first = client.post(
        f"/api/v1/pre-consultations/{consultation_id}/messages",
        json={"content": "胃痛"},
        headers=auth_headers,
    )
    assert first.status_code == 200
    assert set(first.json()["missing_fields"]) == {
        "onset", "duration", "severity", "trend", "associated_symptoms",
        "medical_history", "allergies", "current_medications",
    }

    result = first
    for answer in ("前天", "影响生活"):
        result = client.post(
            f"/api/v1/pre-consultations/{consultation_id}/messages",
            json={"content": answer},
            headers=auth_headers,
        )
        assert result.status_code == 200

    assert result.json()["status"] == "collecting"
    assert result.json()["summary"] is None
    assert {"duration", "trend", "associated_symptoms"} <= set(
        result.json()["missing_fields"]
    )


def test_fallback_extracts_answered_timing_without_repeating_it(client, auth_headers) -> None:
    client.app.state.preconsult_provider = FailingProvider()
    consultation_id = create_consultation(client, auth_headers)

    response = client.post(
        f"/api/v1/pre-consultations/{consultation_id}/messages",
        json={"content": "我从今天早上开始头痛，持续了3小时"},
        headers=auth_headers,
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "collecting"
    assert "从什么时候开始" not in payload["agent_reply"]
    detail = client.get(
        f"/api/v1/pre-consultations/{consultation_id}", headers=auth_headers
    ).json()
    assert detail["structured_state"]["onset"] == "今天早上"
    assert detail["structured_state"]["duration"] == "3小时"


def test_collection_to_summary_review_and_confirmation_is_audited(
    client, auth_headers
) -> None:
    provider = FakeProvider(
        [
            CollectionOutput(
                extracted_state={
                    "chief_complaint": "咳嗽", "onset": "三天前", "duration": "3天",
                    "trend": "无明显变化", "medical_history": "无", "allergies": "无",
                    "current_medications": "无",
                },
                missing_fields=["severity", "associated_symptoms"],
                follow_up_questions=["症状严重程度如何？", "是否还有发热？"],
            ),
            CollectionOutput(
                extracted_state={
                    "chief_complaint": "咳嗽",
                    "duration": "3天",
                    "severity": "轻度",
                    "associated_symptoms": ["无发热", "无呼吸困难"],
                    "onset": "三天前",
                    "trend": "无明显变化",
                    "medical_history": "无",
                    "allergies": "无",
                    "current_medications": "无",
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
    assert "现在不适大概有多严重" in first.json()["agent_reply"]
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


def test_model_cannot_create_summary_before_all_required_facts_are_extracted(
    client, auth_headers
) -> None:
    client.app.state.preconsult_provider = FakeProvider(
        [
            CollectionOutput(
                extracted_state={
                    "chief_complaint": "胃部不适", "onset": "昨天", "severity": "明显加重"
                },
                missing_fields=[],
                follow_up_questions=[],
                ready_for_summary=True,
            )
        ]
    )
    consultation_id = create_consultation(client, auth_headers)

    response = client.post(
        f"/api/v1/pre-consultations/{consultation_id}/messages",
        json={"content": "胃不舒服"},
        headers=auth_headers,
    )

    assert response.status_code == 200
    assert response.json()["status"] == "collecting"
    assert response.json()["summary"] is None
    assert set(response.json()["missing_fields"]) == {
        "duration", "trend", "associated_symptoms", "medical_history",
        "allergies", "current_medications",
    }


def test_agent_can_answer_then_continue_natural_preconsultation(
    client, auth_headers
) -> None:
    client.app.state.preconsult_provider = FakeProvider(
        [
            CollectionOutput(
                extracted_state={"chief_complaint": "头痛"},
                missing_fields=["onset", "severity"],
                assistant_reply="我可以帮你先把情况梳理清楚，但这里不能代替医生诊断。",
                follow_up_questions=["头痛从什么时候开始？目前影响生活到什么程度？"],
            )
        ]
    )
    consultation_id = create_consultation(client, auth_headers)

    response = client.post(
        f"/api/v1/pre-consultations/{consultation_id}/messages",
        json={"content": "头痛一般需要说哪些情况？"},
        headers=auth_headers,
    )

    assert response.status_code == 200
    assert response.json()["status"] == "collecting"
    assert "不能代替医生诊断" in response.json()["agent_reply"]
    assert "这种不适是从什么时候开始" in response.json()["agent_reply"]


def test_complete_required_fields_close_collection_even_without_model_ready_flag(
    client, auth_headers
) -> None:
    client.app.state.preconsult_provider = FakeProvider(
        [
            CollectionOutput(
                extracted_state={
                    "chief_complaint": "胃部不适",
                    "onset": "前天",
                    "duration": "两天",
                    "severity": "4分",
                    "trend": "时好时坏",
                    "associated_symptoms": ["恶心", "反酸"],
                    "medical_history": "急性肠胃炎",
                    "allergies": "无",
                    "current_medications": "无",
                },
                missing_fields=[],
                follow_up_questions=["还有什么需要补充的吗？"],
                ready_for_summary=False,
            )
        ]
    )
    consultation_id = create_consultation(client, auth_headers)

    response = client.post(
        f"/api/v1/pre-consultations/{consultation_id}/messages",
        json={"content": "我胃不舒服"},
        headers=auth_headers,
    )

    assert response.status_code == 200
    assert response.json()["status"] == "summary_review"
    assert "还有什么需要补充" not in response.json()["agent_reply"]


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


def test_provider_failure_uses_safe_short_lived_fallback(client, auth_headers) -> None:
    client.app.state.preconsult_provider = FailingProvider()
    consultation_id = create_consultation(client, auth_headers)
    response = client.post(
        f"/api/v1/pre-consultations/{consultation_id}/messages",
        json={"content": "头疼一天"},
        headers=auth_headers,
    )
    assert response.status_code == 200
    assert response.json()["status"] == "collecting"
    assert response.json()["agent_reply"]
    assert {"onset", "severity", "associated_symptoms", "medical_history"} <= set(
        response.json()["missing_fields"]
    )

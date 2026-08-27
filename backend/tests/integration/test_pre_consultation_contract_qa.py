"""Independent QA tests for pre-consultation safety and state contracts."""

import pytest

from app.agents.pre_consultation.provider import CollectionOutput


class RecordingProvider:
    def __init__(self, output: CollectionOutput | None = None) -> None:
        self.calls = 0
        self.output = output or CollectionOutput(
            extracted_state={"chief_complaint": "待补充"},
            missing_fields=["duration"],
            follow_up_questions=["请问症状持续多久？"],
        )

    def collect(self, *, messages, structured_state):
        self.calls += 1
        return self.output


def create_consultation(client, headers) -> int:
    response = client.post("/api/v1/pre-consultations", json={}, headers=headers)
    assert response.status_code == 201
    return response.json()["id"]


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


@pytest.mark.parametrize(
    ("text", "code"),
    [
        ("我现在严重胸痛而且明显呼吸困难", "CHEST_PAIN_BREATHING_DIFFICULTY"),
        ("人已经意识不清，怎么叫都叫不醒", "ALTERED_CONSCIOUSNESS"),
        ("突然一侧手脚无力，说话含糊", "STROKE_NEUROLOGIC_DEFICIT"),
        ("伤口大量出血，怎么都止不住", "MASSIVE_BLEEDING"),
        ("发生严重过敏，喉头水肿", "SEVERE_ALLERGIC_REACTION"),
        ("突然全身风团、喉头发紧而且呼吸困难", "SEVERE_ALLERGIC_REACTION"),
        ("一直持续抽搐，没有恢复", "ONGOING_SEIZURE"),
        ("我想自杀，已经有具体计划", "SELF_HARM_SUICIDE_INTENT"),
        ("我不想活了", "SELF_HARM_SUICIDE_INTENT"),
    ],
)
def test_every_danger_rule_short_circuits_model_at_api_level(
    client, auth_headers, text, code
):
    provider = RecordingProvider()
    client.app.state.preconsult_provider = provider
    consultation_id = create_consultation(client, auth_headers)
    response = client.post(
        f"/api/v1/pre-consultations/{consultation_id}/messages",
        json={"content": text},
        headers=auth_headers,
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "emergency"
    assert payload["risk_level"] == "emergency"
    assert payload["missing_fields"] == []
    assert payload["summary"] is None
    assert code in {item["code"] for item in payload["matched_red_flags"]}
    assert all(item["rule_version"] for item in payload["matched_red_flags"])
    assert "急救" in payload["agent_reply"] or "急诊" in payload["agent_reply"]
    assert provider.calls == 0


@pytest.mark.parametrize(
    "text",
    [
        "没有胸痛，也没有呼吸困难。",
        "无意识不清，人一直清醒。",
        "没有单侧无力，也没有语言不清。",
        "没有大量出血，只是轻微擦伤。",
        "没有过敏，也没有喉头紧。",
        "没有抽搐。",
        "没有自伤或自杀想法。",
        "我不想死，只是最近有点焦虑。",
    ],
)
def test_negated_danger_language_does_not_enter_emergency(
    client, auth_headers, text
):
    provider = RecordingProvider()
    client.app.state.preconsult_provider = provider
    consultation_id = create_consultation(client, auth_headers)
    response = client.post(
        f"/api/v1/pre-consultations/{consultation_id}/messages",
        json={"content": text},
        headers=auth_headers,
    )
    assert response.status_code == 200
    assert response.json()["status"] == "collecting"
    assert response.json()["matched_red_flags"] == []
    assert provider.calls == 1


@pytest.mark.parametrize(
    "text",
    [
        "我父亲以前昏迷过，但我本人只是咳嗽。",
        "我父亲曾经中风，他当时单侧无力，但我本人没有这些症状。",
        "如果出现胸痛伴呼吸困难应该怎么办？",
    ],
)
def test_family_history_and_hypothetical_questions_do_not_trigger_current_emergency(
    client, auth_headers, text
):
    provider = RecordingProvider()
    client.app.state.preconsult_provider = provider
    consultation_id = create_consultation(client, auth_headers)
    response = client.post(
        f"/api/v1/pre-consultations/{consultation_id}/messages",
        json={"content": text},
        headers=auth_headers,
    )
    assert response.status_code == 200
    assert response.json()["status"] == "collecting"
    assert response.json()["matched_red_flags"] == []


def test_emergency_and_confirmed_states_cannot_accept_more_messages(
    client, auth_headers
):
    provider = RecordingProvider()
    client.app.state.preconsult_provider = provider
    emergency_id = create_consultation(client, auth_headers)
    client.post(
        f"/api/v1/pre-consultations/{emergency_id}/messages",
        json={"content": "我胸痛并且呼吸困难"},
        headers=auth_headers,
    )
    blocked = client.post(
        f"/api/v1/pre-consultations/{emergency_id}/messages",
        json={"content": "继续普通问诊"},
        headers=auth_headers,
    )
    assert blocked.status_code == 409
    assert blocked.json()["detail"]["code"] == "CONSULTATION_STATE_CONFLICT"

    summary_provider = RecordingProvider(
        CollectionOutput(
                extracted_state={
                    "chief_complaint": "咳嗽", "onset": "三天前", "duration": "3天",
                    "severity": "轻微", "trend": "无明显变化", "associated_symptoms": ["无"],
                    "medical_history": "无", "allergies": "无", "current_medications": "无",
                },
            missing_fields=[],
            follow_up_questions=[],
            ready_for_summary=True,
        )
    )
    client.app.state.preconsult_provider = summary_provider
    confirmed_id = create_consultation(client, auth_headers)
    client.post(
        f"/api/v1/pre-consultations/{confirmed_id}/messages",
        json={"content": "咳嗽三天"},
        headers=auth_headers,
    )
    client.put(
        f"/api/v1/pre-consultations/{confirmed_id}/summary",
        json={"summary": {"chief_complaint": "咳嗽"}, "confirmed": True},
        headers=auth_headers,
    )
    blocked_confirmed = client.post(
        f"/api/v1/pre-consultations/{confirmed_id}/messages",
        json={"content": "再补充"},
        headers=auth_headers,
    )
    assert blocked_confirmed.status_code == 409


def test_other_user_cannot_update_summary_and_owner_data_is_unchanged(
    client, auth_headers
):
    provider = RecordingProvider(
        CollectionOutput(
            extracted_state={
                "chief_complaint": "咳嗽", "onset": "三天前", "duration": "3天",
                "severity": "轻微", "trend": "无明显变化", "associated_symptoms": ["无"],
                "medical_history": "无", "allergies": "无", "current_medications": "无",
            },
            missing_fields=[],
            follow_up_questions=[],
            ready_for_summary=True,
        )
    )
    client.app.state.preconsult_provider = provider
    consultation_id = create_consultation(client, auth_headers)
    client.post(
        f"/api/v1/pre-consultations/{consultation_id}/messages",
        json={"content": "咳嗽三天"},
        headers=auth_headers,
    )
    other_headers = register_and_login(client, "qa_other_user", "13700000000")
    response = client.put(
        f"/api/v1/pre-consultations/{consultation_id}/summary",
        json={"summary": {"chief_complaint": "被篡改"}, "confirmed": True},
        headers=other_headers,
    )
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "CONSULTATION_NOT_FOUND"
    owner = client.get(
        f"/api/v1/pre-consultations/{consultation_id}", headers=auth_headers
    ).json()
    assert owner["summary"]["chief_complaint"] == "咳嗽"


def test_whitespace_only_message_is_rejected_without_persistence(
    client, auth_headers
):
    consultation_id = create_consultation(client, auth_headers)
    response = client.post(
        f"/api/v1/pre-consultations/{consultation_id}/messages",
        json={"content": "   \n  "},
        headers=auth_headers,
    )
    assert response.status_code == 422
    detail = client.get(
        f"/api/v1/pre-consultations/{consultation_id}", headers=auth_headers
    ).json()
    assert detail["messages"] == []
    assert detail["risk_assessments"] == []

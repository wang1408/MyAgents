"""Release-gate API journeys across the two independent Agents."""

from sqlalchemy import select

from app.agent.pre_consultation.provider import CollectionOutput
from app.business.models.hospital import Hospital


class JourneyPreconsultProvider:
    def __init__(self) -> None:
        self.calls = 0

    def collect(self, *, messages, structured_state) -> CollectionOutput:
        del messages, structured_state
        self.calls += 1
        return CollectionOutput(
            extracted_state={
                "chief_complaint": "儿童咳嗽",
                "onset": "三天前",
                "duration": "3天",
                "severity": "轻度",
                "trend": "无明显变化",
                "associated_symptoms": ["无呼吸困难"],
                "medical_history": "无",
                "allergies": "无",
                "current_medications": "无",
                "patient_context": {"age": 14},
            },
            missing_fields=[],
            follow_up_questions=[],
            ready_for_summary=True,
        )


def _hospitals(client):
    with client.app.state.database.session_factory() as session:
        return list(session.scalars(select(Hospital).order_by(Hospital.id)))


def test_release_journey_preconsult_select_query_and_switch_hospital(
    client, auth_headers
) -> None:
    provider = JourneyPreconsultProvider()
    client.app.state.preconsult_provider = provider
    first_hospital, _, second_hospital = _hospitals(client)

    created = client.post(
        "/api/v1/pre-consultations", json={}, headers=auth_headers
    )
    assert created.status_code == 201
    consultation_id = created.json()["id"]

    turn = client.post(
        f"/api/v1/pre-consultations/{consultation_id}/messages",
        json={"content": "孩子咳嗽三天，没有呼吸困难"},
        headers=auth_headers,
    )
    assert turn.status_code == 200
    assert turn.json()["status"] == "summary_review"
    assert provider.calls == 1

    confirmed = client.put(
        f"/api/v1/pre-consultations/{consultation_id}/summary",
        json={"summary": turn.json()["summary"], "confirmed": True},
        headers=auth_headers,
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["status"] == "summary_confirmed"

    selected = client.post(
        f"/api/v1/pre-consultations/{consultation_id}/hospital-selection",
        json={"hospital_id": first_hospital.id},
        headers=auth_headers,
    )
    assert selected.status_code == 200
    assert selected.json()["recommended_department_id"] is None

    first_recommendation = client.get(
        f"/api/v1/pre-consultations/{consultation_id}/department-recommendation",
        headers=auth_headers,
    )
    assert first_recommendation.status_code == 200
    first_payload = first_recommendation.json()
    assert first_payload["hospital"]["id"] == first_hospital.id
    assert first_payload["department"] is not None
    assert first_payload["citations"]

    knowledge = client.post(
        f"/api/v1/hospitals/{first_hospital.id}/knowledge/query",
        json={"question": f"{first_payload['department']['name']}在哪里？"},
        headers=auth_headers,
    )
    assert knowledge.status_code == 200
    assert knowledge.json()["hospital_id"] == first_hospital.id
    assert knowledge.json()["grounded"] is True
    assert knowledge.json()["citations"]

    switched = client.post(
        f"/api/v1/pre-consultations/{consultation_id}/hospital-selection",
        json={"hospital_id": second_hospital.id},
        headers=auth_headers,
    )
    assert switched.status_code == 200
    assert switched.json()["recommended_department_id"] is None

    second_recommendation = client.get(
        f"/api/v1/pre-consultations/{consultation_id}/department-recommendation",
        headers=auth_headers,
    ).json()
    assert second_recommendation["hospital"]["id"] == second_hospital.id
    assert second_recommendation["department"] is not None
    assert second_recommendation["department"]["name"] != (
        first_payload["department"]["name"]
    )
    assert first_payload["department"]["name"] not in str(second_recommendation)


def test_release_journey_red_flag_terminates_before_model_and_cannot_be_bypassed(
    client, auth_headers
) -> None:
    provider = JourneyPreconsultProvider()
    client.app.state.preconsult_provider = provider
    consultation_id = client.post(
        "/api/v1/pre-consultations", json={}, headers=auth_headers
    ).json()["id"]
    emergency = client.post(
        f"/api/v1/pre-consultations/{consultation_id}/messages",
        json={"content": "我现在胸痛并且呼吸困难"},
        headers=auth_headers,
    )
    assert emergency.status_code == 200
    assert emergency.json()["status"] == "emergency"
    assert provider.calls == 0

    summary = client.put(
        f"/api/v1/pre-consultations/{consultation_id}/summary",
        json={"summary": {"chief_complaint": "胸痛"}, "confirmed": True},
        headers=auth_headers,
    )
    hospital = client.post(
        f"/api/v1/pre-consultations/{consultation_id}/hospital-selection",
        json={"hospital_id": _hospitals(client)[0].id},
        headers=auth_headers,
    )
    assert summary.status_code == hospital.status_code == 409


def test_release_journey_report_confirm_interpret_select_and_switch(
    client, auth_headers
) -> None:
    first_hospital, _, second_hospital = _hospitals(client)
    source = "咳嗽 151 次/日 参考范围 1-10"
    uploaded = client.post(
        "/api/v1/report-interpretations",
        files={"file": ("release-demo.txt", source.encode(), "text/plain")},
        headers=auth_headers,
    )
    assert uploaded.status_code == 201
    report_id = uploaded.json()["id"]
    assert uploaded.json()["status"] == "extraction_review"

    blocked = client.get(
        f"/api/v1/report-interpretations/{report_id}/result",
        headers=auth_headers,
    )
    assert blocked.status_code == 409

    confirmed = client.put(
        f"/api/v1/report-interpretations/{report_id}/extraction",
        json={
            "raw_text": source,
            "indicators": [
                {
                    "name": "咳嗽",
                    "value": "151",
                    "unit": "次/日",
                    "reference_low": 1,
                    "reference_high": 10,
                    "reference_text": "1-10",
                    "source_text": source,
                }
            ],
            "confirmed": True,
        },
        headers=auth_headers,
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["indicators"][0]["abnormal_flag"] == "high"

    result = client.get(
        f"/api/v1/report-interpretations/{report_id}/result",
        headers=auth_headers,
    )
    assert result.status_code == 200
    assert result.json()["status"] == "interpreted"
    assert result.json()["evidence"][0]["source_text"] == source
    assert "不构成诊断" in result.json()["disclaimer"]

    first_selection = client.post(
        f"/api/v1/report-interpretations/{report_id}/hospital-selection",
        json={"hospital_id": first_hospital.id},
        headers=auth_headers,
    )
    assert first_selection.status_code == 200
    assert first_selection.json()["followup_department_id"] is None

    followup = client.get(
        f"/api/v1/report-interpretations/{report_id}/followup-department",
        headers=auth_headers,
    )
    assert followup.status_code == 200
    assert followup.json()["hospital"]["id"] == first_hospital.id

    switched = client.post(
        f"/api/v1/report-interpretations/{report_id}/hospital-selection",
        json={"hospital_id": second_hospital.id},
        headers=auth_headers,
    )
    assert switched.status_code == 200
    assert switched.json()["followup_department_id"] is None
    assert switched.json()["status"] == "hospital_selected"

from sqlalchemy import func, select

from app.agent.pre_consultation.provider import CollectionOutput
from app.business.models.consultation import Consultation
from app.business.models.report import ReportAgentRun, ReportInterpretation, ReportStatus


class CompleteJourneyPreconsultProvider:
    def collect(self, *, messages, structured_state):
        del messages, structured_state
        return CollectionOutput(
            extracted_state={
                "chief_complaint": "持续咳嗽",
                "onset": "三天前",
                "duration": "3天",
                "severity": "轻度",
                "trend": "无明显变化",
                "associated_symptoms": ["无呼吸困难"],
                "medical_history": "无特殊",
                "allergies": "无",
                "current_medications": "无",
                "patient_context": {"age": 30, "biological_sex": "male"},
            },
            missing_fields=[],
            follow_up_questions=[],
            ready_for_summary=True,
        )


def _register_login_profile(client):
    credentials = {
        "username": "journey_user",
        "password": "JourneyPass123",
        "phone": "13712345678",
    }
    assert client.post("/api/v1/auth/register", json=credentials).status_code == 201
    token = client.post(
        "/api/v1/auth/login",
        json={"username": credentials["username"], "password": credentials["password"]},
    ).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    profile = client.put(
        "/api/v1/users/me/profile",
        json={
            "nickname": "旅程用户",
            "birth_date": "1996-01-01",
            "biological_sex": "male",
            "allergies": "无",
            "medical_history": "无特殊",
            "current_medications": "无",
        },
        headers=headers,
    )
    assert profile.status_code == 200
    assert profile.json()["profile"]["nickname"] == "旅程用户"
    return headers


def test_complete_preconsultation_and_hospital_knowledge_journey(client):
    headers = _register_login_profile(client)
    original = client.app.state.preconsult_provider
    client.app.state.preconsult_provider = CompleteJourneyPreconsultProvider()
    try:
        consultation_id = client.post(
            "/api/v1/pre-consultations", json={}, headers=headers
        ).json()["id"]
        turn = client.post(
            f"/api/v1/pre-consultations/{consultation_id}/messages",
            json={"content": "我咳嗽三天，没有呼吸困难"},
            headers=headers,
        )
    finally:
        client.app.state.preconsult_provider = original
    assert turn.status_code == 200
    assert turn.json()["status"] == "summary_review"
    summary = turn.json()["summary"]
    confirmed = client.put(
        f"/api/v1/pre-consultations/{consultation_id}/summary",
        json={"summary": summary, "confirmed": True},
        headers=headers,
    )
    assert confirmed.json()["status"] == "summary_confirmed"
    nearby = client.get(
        "/api/v1/hospitals/nearby?latitude=31.2304&longitude=121.4737&radius_km=20",
        headers=headers,
    ).json()
    hospital_id = nearby["items"][0]["id"]
    selected = client.post(
        f"/api/v1/pre-consultations/{consultation_id}/hospital-selection",
        json={"hospital_id": hospital_id},
        headers=headers,
    )
    assert selected.json()["status"] == "hospital_selected"
    recommendation = client.get(
        f"/api/v1/pre-consultations/{consultation_id}/department-recommendation",
        headers=headers,
    )
    assert recommendation.status_code == 200
    assert recommendation.json()["hospital"]["id"] == hospital_id
    assert recommendation.json()["department"] is not None
    answer = client.post(
        f"/api/v1/hospitals/{hospital_id}/knowledge/query",
        json={"question": "呼吸与危重症医学科在哪里，门诊时间是什么？"},
        headers=headers,
    )
    assert answer.status_code == 200
    assert answer.json()["hospital_id"] == hospital_id
    assert answer.json()["grounded"] is True


def test_complete_report_journey_and_agent_state_isolation(client):
    headers = _register_login_profile(client)
    with client.app.state.database.session_factory() as session:
        consultation_count = session.scalar(select(func.count(Consultation.id)))
    uploaded = client.post(
        "/api/v1/report-interpretations",
        files={"file": ("blood.txt", "血红蛋白 151 g/L 参考范围 115-150".encode(), "text/plain")},
        headers=headers,
    )
    assert uploaded.status_code == 201
    report_id = uploaded.json()["id"]
    extraction = client.get(
        f"/api/v1/report-interpretations/{report_id}/extraction", headers=headers
    ).json()
    confirmed = client.put(
        f"/api/v1/report-interpretations/{report_id}/extraction",
        json={
            "raw_text": extraction["raw_text"],
            "indicators": [
                {
                    "name": item["name"], "value": item["value"], "unit": item["unit"],
                    "reference_low": item["reference_low"], "reference_high": item["reference_high"],
                    "reference_text": item["reference_text"], "source_text": item["source_text"],
                }
                for item in extraction["indicators"]
            ],
            "confirmed": True,
        },
        headers=headers,
    )
    assert confirmed.json()["status"] == "extraction_confirmed"
    result = client.get(
        f"/api/v1/report-interpretations/{report_id}/result", headers=headers
    )
    assert result.status_code == 200
    assert result.json()["status"] == "interpreted"
    hospital_id = client.get(
        "/api/v1/hospitals/nearby?latitude=31.2304&longitude=121.4737",
        headers=headers,
    ).json()["items"][0]["id"]
    selected = client.post(
        f"/api/v1/report-interpretations/{report_id}/hospital-selection",
        json={"hospital_id": hospital_id},
        headers=headers,
    )
    assert selected.json()["status"] == "hospital_selected"
    followup = client.get(
        f"/api/v1/report-interpretations/{report_id}/followup-department",
        headers=headers,
    )
    assert followup.status_code == 200
    assert followup.json()["hospital"]["id"] == hospital_id
    with client.app.state.database.session_factory() as session:
        report = session.get(ReportInterpretation, report_id)
        run = session.scalar(select(ReportAgentRun).where(ReportAgentRun.report_id == report_id))
        assert report is not None and report.status in {
            ReportStatus.HOSPITAL_SELECTED, ReportStatus.DEPARTMENT_RECOMMENDED
        }
        assert run is not None and run.prompt_version.startswith("report-")
        assert session.scalar(select(func.count(Consultation.id))) == consultation_count

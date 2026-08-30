from sqlalchemy import select

from app.business.models.report import ReportAgentRun, ReportExtractionRevision, ReportInterpretation


def _upload(client, headers, text: str = "血红蛋白 151 g/L 参考范围 115-150"):
    return client.post(
        "/api/v1/report-interpretations",
        files={"file": ("blood.txt", text.encode("utf-8"), "text/plain")},
        headers=headers,
    )


def test_report_txt_upload_confirmation_and_safe_interpretation(client, auth_headers):
    created = _upload(client, auth_headers)
    assert created.status_code == 201
    report_id = created.json()["id"]
    extraction = client.get(
        f"/api/v1/report-interpretations/{report_id}/extraction",
        headers=auth_headers,
    ).json()
    assert extraction["indicators"][0]["abnormal_flag"] == "high"

    confirmed = client.put(
        f"/api/v1/report-interpretations/{report_id}/extraction",
        json={
            "raw_text": extraction["raw_text"],
            "indicators": [
                {
                    "name": "血红蛋白",
                    "value": "151",
                    "unit": "g/L",
                    "reference_low": 115,
                    "reference_high": 150,
                    "reference_text": "115-150",
                    "source_text": extraction["raw_text"],
                }
            ],
            "confirmed": True,
        },
        headers=auth_headers,
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["status"] == "extraction_confirmed"
    result = client.get(
        f"/api/v1/report-interpretations/{report_id}/result",
        headers=auth_headers,
    )
    assert result.status_code == 200
    payload = result.json()
    assert payload["status"] == "interpreted"
    assert payload["abnormal_findings"][0]["abnormal_flag"] == "high"
    assert "诊断" not in payload["interpretation"]
    with client.app.state.database.session_factory() as session:
        report = session.get(ReportInterpretation, report_id)
        revisions = list(
            session.scalars(
                select(ReportExtractionRevision).where(
                    ReportExtractionRevision.report_id == report_id
                )
            )
        )
        run = session.scalar(
            select(ReportAgentRun).where(ReportAgentRun.report_id == report_id)
        )
        assert report is not None and len(revisions) == 2 and run is not None


def test_report_owner_isolation_and_state_conflict(client, auth_headers):
    report_id = _upload(client, auth_headers).json()["id"]
    assert client.get(
        f"/api/v1/report-interpretations/{report_id}/result",
        headers=auth_headers,
    ).status_code == 409
    client.post(
        "/api/v1/auth/register",
        json={"username": "report_other", "password": "StrongPass123", "phone": "13911112222"},
    )
    token = client.post(
        "/api/v1/auth/login",
        json={"username": "report_other", "password": "StrongPass123"},
    ).json()["access_token"]
    hidden = client.get(
        f"/api/v1/report-interpretations/{report_id}/extraction",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert hidden.status_code == 404
    assert hidden.json()["detail"]["code"] == "REPORT_NOT_FOUND"


def test_report_rejects_magic_mismatch(client, auth_headers):
    response = client.post(
        "/api/v1/report-interpretations",
        files={"file": ("fake.pdf", b"not-pdf", "application/pdf")},
        headers=auth_headers,
    )
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "REPORT_FILE_INVALID"

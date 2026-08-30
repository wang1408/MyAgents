from sqlalchemy import select

from app.business.models.hospital import Hospital
from app.business.models.user import User, UserRole


def _make_hospital_admin(client) -> int:
    with client.app.state.database.session_factory() as session:
        user = session.scalar(select(User).where(User.username == "demo_user"))
        hospital = session.scalar(select(Hospital).order_by(Hospital.id))
        assert user is not None and hospital is not None
        user.role = UserRole.HOSPITAL_ADMIN
        user.hospital_id = hospital.id
        session.commit()
        return hospital.id


def test_hospital_admin_can_upload_list_and_delete_own_hospital_documents(client, auth_headers) -> None:
    hospital_id = _make_hospital_admin(client)
    upload = client.post(
        "/api/v1/knowledge-base/documents/upload",
        files=[
            ("files", ("guide.txt", "呼吸科门诊位于三层", "text/plain")),
            ("files", ("notice.md", "请预约后就诊", "text/markdown")),
        ],
        headers=auth_headers,
    )

    assert upload.status_code == 201
    documents = upload.json()
    assert {item["file_name"] for item in documents} == {"guide.txt", "notice.md"}
    assert all(item["hospital_id"] == hospital_id for item in documents)
    assert all(item["status"] == "active" for item in documents)

    listed = client.get("/api/v1/knowledge-base/documents", headers=auth_headers)
    assert listed.status_code == 200
    assert {item["id"] for item in listed.json()} >= {item["id"] for item in documents}
    deleted = client.delete(f"/api/v1/knowledge-base/documents/{documents[0]['id']}", headers=auth_headers)
    assert deleted.status_code == 204


def test_patient_and_cross_hospital_admin_cannot_manage_knowledge_documents(client, auth_headers) -> None:
    patient = client.get("/api/v1/knowledge-base/documents", headers=auth_headers)
    assert patient.status_code == 403

    own_hospital_id = _make_hospital_admin(client)
    with client.app.state.database.session_factory() as session:
        foreign_hospital = session.scalar(select(Hospital).where(Hospital.id != own_hospital_id))
        assert foreign_hospital is not None
        foreign_id = foreign_hospital.id
    denied = client.get(
        "/api/v1/knowledge-base/documents",
        params={"hospital_id": foreign_id},
        headers=auth_headers,
    )
    assert denied.status_code == 403
    assert denied.json()["detail"]["code"] == "HOSPITAL_KNOWLEDGE_FORBIDDEN"

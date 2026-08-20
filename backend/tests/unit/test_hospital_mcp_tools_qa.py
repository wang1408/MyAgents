"""Independent MCP whitelist, validation, ownership, and audit tests."""

import pytest
from sqlalchemy import select

from app.mcp.hospital_tools import (
    HospitalToolRegistry,
    ToolExecutionError,
)
from app.models.consultation import Consultation, ConsultationStatus
from app.models.hospital import Hospital, HospitalDepartment, RecordStatus
from app.models.knowledge import KnowledgeDocument, ToolCallAudit
from app.models.user import User
from app.repositories.consultation_repository import ConsultationRepository
from app.repositories.hospital_repository import HospitalRepository
from app.repositories.knowledge_repository import KnowledgeRepository
from app.schemas.knowledge import ToolContext
from app.schemas.hospital import HospitalDepartmentList
from app.schemas.knowledge import (
    Citation,
    DepartmentBrief,
    DepartmentRecommendationResponse,
    HospitalBrief,
    KnowledgeQueryResponse,
)
from app.services.hospital_service import HospitalService
from app.services.knowledge_service import HospitalKnowledgeService


def _registry(client):
    session = client.app.state.database.session_factory()
    hospital_repository = HospitalRepository(session)
    knowledge_repository = KnowledgeRepository(session)
    knowledge_service = HospitalKnowledgeService(
        ConsultationRepository(session),
        hospital_repository,
        knowledge_repository,
        client.app.state.rag_engine,
    )
    registry = HospitalToolRegistry(
        HospitalService(hospital_repository, client.app.state.amap_adapter),
        knowledge_service,
        hospital_repository,
        knowledge_repository,
    )
    return session, registry


def _context(session, *, hospital_index: int = 0, consultation_id=None):
    user = session.scalar(select(User).order_by(User.id))
    hospitals = list(session.scalars(select(Hospital).order_by(Hospital.id)))
    assert user is not None and hospitals
    return ToolContext(
        user_id=user.id,
        hospital_id=hospitals[hospital_index].id,
        consultation_id=consultation_id,
    )


def test_registry_exposes_only_contract_whitelist() -> None:
    assert HospitalToolRegistry.WHITELIST == {
        "list_hospital_departments",
        "search_hospital_knowledge",
        "match_hospital_department",
    }


def test_unknown_tool_is_rejected_and_audited(client, registered_user) -> None:
    session, registry = _registry(client)
    try:
        context = _context(session)
        with pytest.raises(ToolExecutionError) as error:
            registry.execute("delete_hospital", {}, context)
        assert error.value.code == "TOOL_NOT_ALLOWED"
        audit = session.scalar(select(ToolCallAudit).order_by(ToolCallAudit.id.desc()))
        assert audit is not None
        assert audit.tool_name == "delete_hospital"
        assert audit.hospital_id == context.hospital_id
        assert audit.status == "rejected"
        assert audit.error_code == "TOOL_NOT_ALLOWED"
    finally:
        session.close()


@pytest.mark.parametrize(
    ("tool_name", "arguments"),
    [
        ("list_hospital_departments", {"extra": "field"}),
        ("search_hospital_knowledge", {"query": "位置", "extra": True}),
        ("match_hospital_department", {"extra": 1}),
        ("search_hospital_knowledge", {"query": ""}),
        ("search_hospital_knowledge", {"query": "x" * 501}),
    ],
)
def test_tool_arguments_are_strictly_validated(
    client, registered_user, tool_name, arguments
) -> None:
    session, registry = _registry(client)
    try:
        with pytest.raises(ToolExecutionError) as error:
            registry.execute(tool_name, arguments, _context(session))
        assert error.value.code == "TOOL_INPUT_INVALID"
    finally:
        session.close()


def test_blank_knowledge_query_is_rejected(client, registered_user) -> None:
    session, registry = _registry(client)
    try:
        with pytest.raises(ToolExecutionError) as error:
            registry.execute(
                "search_hospital_knowledge", {"query": "   "}, _context(session)
            )
        assert error.value.code == "TOOL_INPUT_INVALID"
    finally:
        session.close()


@pytest.mark.parametrize("injected_key", ["hospital_id", "consultation_id"])
def test_business_ids_cannot_be_supplied_by_model_arguments(
    client, registered_user, injected_key
) -> None:
    session, registry = _registry(client)
    try:
        context = _context(session)
        with pytest.raises(ToolExecutionError) as error:
            registry.execute(
                "search_hospital_knowledge",
                {"query": "位置", injected_key: 999},
                context,
            )
        assert error.value.code == "TOOL_CONTEXT_INJECTION"
    finally:
        session.close()


def test_list_departments_returns_only_active_context_hospital_rows(
    client, registered_user
) -> None:
    session, registry = _registry(client)
    try:
        context = _context(session)
        foreign_ids = set(
            session.scalars(
                select(HospitalDepartment.id).where(
                    HospitalDepartment.hospital_id != context.hospital_id
                )
            )
        )
        disabled = session.scalar(
            select(HospitalDepartment).where(
                HospitalDepartment.hospital_id == context.hospital_id
            )
        )
        assert disabled is not None
        disabled.status = RecordStatus.INACTIVE
        disabled_id = disabled.id
        session.commit()

        result = registry.execute("list_hospital_departments", {}, context)
        assert result.hospital_id == context.hospital_id
        returned_ids = {item["id"] for item in result.data["items"]}
        assert disabled_id not in returned_ids
        assert returned_ids.isdisjoint(foreign_ids)
    finally:
        session.close()


def test_match_department_requires_consultation_selected_hospital_match(
    client, registered_user
) -> None:
    session, registry = _registry(client)
    try:
        base_context = _context(session)
        consultation = Consultation(
            user_id=base_context.user_id,
            status=ConsultationStatus.HOSPITAL_SELECTED,
            selected_hospital_id=base_context.hospital_id,
            current_summary={"chief_complaint": "咳嗽"},
        )
        session.add(consultation)
        session.commit()
        foreign_context = _context(
            session, hospital_index=1, consultation_id=consultation.id
        )
        with pytest.raises(ToolExecutionError) as error:
            registry.execute("match_hospital_department", {}, foreign_context)
        assert error.value.code == "TOOL_OWNERSHIP_FAILED"
    finally:
        session.close()


def test_malformed_tool_output_is_rejected_before_agent_context(
    client, registered_user, monkeypatch
) -> None:
    session, registry = _registry(client)

    class MalformedOutput:
        def model_dump(self, **_kwargs):
            return {"hospital_id": context.hospital_id, "items": "bad", "total": -1}

    try:
        context = _context(session)
        monkeypatch.setattr(
            registry.hospital_service, "departments", lambda _hospital_id: MalformedOutput()
        )
        with pytest.raises(ToolExecutionError) as error:
            registry.execute("list_hospital_departments", {}, context)
        assert error.value.code == "TOOL_OUTPUT_INVALID"
    finally:
        session.close()


def test_valid_schema_foreign_department_output_is_rejected_by_tool_layer(
    client, registered_user, monkeypatch
) -> None:
    session, registry = _registry(client)
    try:
        context = _context(session)
        foreign_context = _context(session, hospital_index=1)
        foreign_payload = registry.hospital_service.departments(
            foreign_context.hospital_id
        ).model_dump(mode="json")
        foreign_payload["hospital_id"] = context.hospital_id
        forged = HospitalDepartmentList.model_validate(foreign_payload)
        monkeypatch.setattr(
            registry.hospital_service, "departments", lambda _hospital_id: forged
        )
        with pytest.raises(ToolExecutionError) as error:
            registry.execute("list_hospital_departments", {}, context)
        assert error.value.code == "TOOL_OWNERSHIP_FAILED"
    finally:
        session.close()


def test_valid_schema_foreign_citation_output_is_rejected_by_tool_layer(
    client, registered_user, monkeypatch
) -> None:
    session, registry = _registry(client)
    try:
        context = _context(session)
        foreign_document = session.scalar(
            select(KnowledgeDocument).where(
                KnowledgeDocument.hospital_id != context.hospital_id
            )
        )
        assert foreign_document is not None and foreign_document.chunks
        foreign_chunk = foreign_document.chunks[0]
        forged = KnowledgeQueryResponse(
            hospital_id=context.hospital_id,
            answer="伪造的跨院回答",
            grounded=True,
            citations=[
                Citation(
                    document_id=foreign_document.id,
                    document=foreign_document.title,
                    section=foreign_chunk.section,
                    chunk_id=foreign_chunk.id,
                )
            ],
        )
        monkeypatch.setattr(
            registry.knowledge_service,
            "query_knowledge",
            lambda _hospital_id, _query: forged,
        )
        with pytest.raises(ToolExecutionError) as error:
            registry.execute(
                "search_hospital_knowledge", {"query": "门诊时间"}, context
            )
        assert error.value.code == "TOOL_OWNERSHIP_FAILED"
    finally:
        session.close()


def test_valid_schema_foreign_matched_department_is_rejected_by_tool_layer(
    client, registered_user, monkeypatch
) -> None:
    session, registry = _registry(client)
    try:
        base_context = _context(session)
        consultation = Consultation(
            user_id=base_context.user_id,
            status=ConsultationStatus.HOSPITAL_SELECTED,
            selected_hospital_id=base_context.hospital_id,
            current_summary={"chief_complaint": "咳嗽"},
        )
        session.add(consultation)
        session.commit()
        context = ToolContext(
            user_id=base_context.user_id,
            hospital_id=base_context.hospital_id,
            consultation_id=consultation.id,
        )
        foreign_department = session.scalar(
            select(HospitalDepartment).where(
                HospitalDepartment.hospital_id != context.hospital_id
            )
        )
        assert foreign_department is not None
        current_hospital = session.get(Hospital, context.hospital_id)
        assert current_hospital is not None
        forged = DepartmentRecommendationResponse(
            consultation_id=consultation.id,
            hospital=HospitalBrief(id=current_hospital.id, name=current_hospital.name),
            department=DepartmentBrief(
                id=foreign_department.id,
                name=foreign_department.name,
                location=foreign_department.location,
                opening_hours=foreign_department.opening_hours,
            ),
            confidence=0.9,
            reason="伪造跨院结果",
            alternatives=[],
            citations=[],
            disclaimer="不构成诊断",
        )
        monkeypatch.setattr(
            registry.knowledge_service,
            "recommend_department",
            lambda _consultation_id, _user_id: forged,
        )
        with pytest.raises(ToolExecutionError) as error:
            registry.execute("match_hospital_department", {}, context)
        assert error.value.code == "TOOL_OWNERSHIP_FAILED"
    finally:
        session.close()


def test_runtime_tool_failure_is_contract_error_and_audited(
    client, registered_user, monkeypatch
) -> None:
    session, registry = _registry(client)
    try:
        context = _context(session)

        def timeout(*_args, **_kwargs):
            raise TimeoutError("upstream timeout")

        monkeypatch.setattr(registry.knowledge_service, "query_knowledge", timeout)
        with pytest.raises(ToolExecutionError) as error:
            registry.execute(
                "search_hospital_knowledge", {"query": "门诊时间"}, context
            )
        assert error.value.code == "TOOL_EXECUTION_FAILED"
        audit = session.scalar(select(ToolCallAudit).order_by(ToolCallAudit.id.desc()))
        assert audit is not None
        assert audit.tool_name == "search_hospital_knowledge"
        assert audit.status == "failed"
        assert audit.error_code == "TOOL_EXECUTION_FAILED"
    finally:
        session.close()


def test_success_audit_records_business_ids_status_and_latency_without_full_query(
    client, registered_user
) -> None:
    session, registry = _registry(client)
    try:
        context = _context(session)
        sensitive_query = "患者姓名张三，身份证号123456789012345678，门诊在哪里"
        registry.execute(
            "search_hospital_knowledge", {"query": sensitive_query}, context
        )
        audit = session.scalar(select(ToolCallAudit).order_by(ToolCallAudit.id.desc()))
        assert audit is not None
        assert audit.tool_name == "search_hospital_knowledge"
        assert audit.user_id == context.user_id
        assert audit.hospital_id == context.hospital_id
        assert audit.status == "success"
        assert sensitive_query not in str(audit.request_data)
        assert getattr(audit, "duration_ms", None) is not None
        assert audit.duration_ms >= 0
    finally:
        session.close()

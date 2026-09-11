import re
from pathlib import PurePath

from fastapi import APIRouter, Request, status

from app.api.dependencies import CurrentUser, DbSession
from app.core.errors import api_error
from app.business.repositories.hospital import HospitalRepository
from app.business.repositories.knowledge import KnowledgeRepository
from app.business.repositories.report import ReportRepository
from app.business.schemas.report import (
    FollowupDepartmentResponse,
    ReportCreated,
    ReportExtractionResponse,
    ReportExtractionUpdate,
    ReportHospitalSelectionRequest,
    ReportHospitalSelectionResponse,
    ReportResultResponse,
)
from app.agent.report_interpretation.service import ReportService
from app.agent.decision.service import DepartmentDecisionService
from app.business.schemas.agent_run import AgentRunView
from app.api.v1.agent_runs import _view as agent_run_view

router = APIRouter()


def _service(db: DbSession, request: Request) -> ReportService:
    return ReportService(
        ReportRepository(db), HospitalRepository(db), KnowledgeRepository(db),
        request.app.state.rag_engine, request.app.state.report_extraction_pipeline,
        request.app.state.report_agent_provider,
    )


def _multipart_file(content_type: str, body: bytes, max_bytes: int) -> tuple[str, str, bytes]:
    match = re.search(r"boundary=(?:\"([^\"]+)\"|([^;]+))", content_type)
    if not content_type.lower().startswith("multipart/form-data") or not match:
        raise api_error(422, "REPORT_MULTIPART_INVALID", "请求必须为 multipart/form-data")
    boundary = (match.group(1) or match.group(2)).encode("ascii", errors="strict")
    for part in body.split(b"--" + boundary):
        if b"\r\n\r\n" not in part:
            continue
        raw_headers, content = part.split(b"\r\n\r\n", 1)
        headers = raw_headers.decode("latin-1", errors="ignore")
        disposition = re.search(r'Content-Disposition:\s*form-data;[^\r\n]*name="file"[^\r\n]*filename="([^"]*)"', headers, re.I)
        if not disposition:
            continue
        mime = re.search(r"Content-Type:\s*([^\r\n;]+)", headers, re.I)
        if not mime:
            raise api_error(422, "REPORT_FILE_INVALID", "缺少文件 MIME")
        content = content[:-2] if content.endswith(b"\r\n") else content
        if len(content) > max_bytes:
            raise api_error(413, "REPORT_FILE_TOO_LARGE", "文件超过 10 MiB")
        supplied = disposition.group(1).replace("\\", "/")
        file_name = PurePath(supplied).name
        if not file_name:
            raise api_error(422, "REPORT_FILE_INVALID", "文件名不能为空")
        return file_name, mime.group(1).strip().lower(), content
    raise api_error(422, "REPORT_MULTIPART_INVALID", "multipart 中缺少 file 字段")


@router.post("", response_model=ReportCreated, status_code=status.HTTP_201_CREATED)
async def create_report_interpretation(request: Request, user: CurrentUser, db: DbSession) -> ReportCreated:
    maximum = request.app.state.settings.report_max_file_bytes
    declared = request.headers.get("content-length")
    if declared and int(declared) > maximum + 65536:
        raise api_error(413, "REPORT_FILE_TOO_LARGE", "文件超过 10 MiB")
    body = await request.body()
    if len(body) > maximum + 65536:
        raise api_error(413, "REPORT_FILE_TOO_LARGE", "文件超过 10 MiB")
    file_name, media_type, content = _multipart_file(request.headers.get("content-type", ""), body, maximum)
    return _service(db, request).create(user.id, file_name, media_type, content)


@router.get("/{report_id}/extraction", response_model=ReportExtractionResponse)
def get_report_extraction(report_id: int, request: Request, user: CurrentUser, db: DbSession) -> ReportExtractionResponse:
    return _service(db, request).extraction_result(report_id, user.id)


@router.put("/{report_id}/extraction", response_model=ReportExtractionResponse)
def update_report_extraction(report_id: int, payload: ReportExtractionUpdate, request: Request, user: CurrentUser, db: DbSession) -> ReportExtractionResponse:
    return _service(db, request).update_extraction(report_id, user.id, payload)


@router.get("/{report_id}/result", response_model=ReportResultResponse)
def get_report_result(report_id: int, request: Request, user: CurrentUser, db: DbSession) -> ReportResultResponse:
    return _service(db, request).result(report_id, user.id)


@router.post("/{report_id}/hospital-selection", response_model=ReportHospitalSelectionResponse)
def select_report_hospital(report_id: int, payload: ReportHospitalSelectionRequest, request: Request, user: CurrentUser, db: DbSession) -> ReportHospitalSelectionResponse:
    return _service(db, request).select_hospital(report_id, user.id, payload.hospital_id)


@router.get("/{report_id}/followup-department", response_model=FollowupDepartmentResponse)
def get_report_followup_department(report_id: int, request: Request, user: CurrentUser, db: DbSession) -> FollowupDepartmentResponse:
    return _service(db, request).followup_department(report_id, user.id)


@router.post("/{report_id}/followup-decision-runs", response_model=AgentRunView)
def create_report_followup_decision_run(report_id: int, request: Request, user: CurrentUser, db: DbSession) -> AgentRunView:
    run, _ = DepartmentDecisionService(
        sessions=request.app.state.consultation_sessions, hospitals=HospitalRepository(db),
        knowledge=KnowledgeRepository(db), reports=ReportRepository(db), rag=request.app.state.rag_engine, db=db,
        draft_model=request.app.state.department_route_model,
    ).start_for_report(report_id, user.id)
    return agent_run_view(run)

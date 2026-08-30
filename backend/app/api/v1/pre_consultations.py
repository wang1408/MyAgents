"""HTTP and SSE endpoints for the pre-consultation workflow."""

import asyncio
import json
from collections.abc import AsyncIterator

from fastapi import APIRouter, Request, status
from fastapi.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool

from app.api.dependencies import CurrentUser, DbSession
from app.agent.pre_consultation.provider import PreConsultationProvider
from app.business.repositories.hospital import HospitalRepository
from app.business.repositories.knowledge import KnowledgeRepository
from app.business.schemas.consultation import (
    ConsultationCreate,
    ConsultationCreated,
    ConsultationDetail,
    ConsultationMessageCreate,
    ConsultationSummaryUpdate,
    ConsultationTurnResponse,
)
from app.agent.pre_consultation.service import ConsultationService
from app.business.schemas.knowledge import (
    DepartmentRecommendationResponse,
    HospitalSelectionRequest,
    HospitalSelectionResponse,
)
from app.business.services.knowledge_service import HospitalKnowledgeService


router = APIRouter()


def _service(db: DbSession, request: Request) -> ConsultationService:
    del db
    provider: PreConsultationProvider = request.app.state.preconsult_provider
    return ConsultationService(request.app.state.consultation_sessions, provider)


def _knowledge_service(db: DbSession, request: Request) -> HospitalKnowledgeService:
    return HospitalKnowledgeService(
        None,
        HospitalRepository(db),
        KnowledgeRepository(db),
        request.app.state.rag_engine,
        request.app.state.consultation_sessions,
    )


@router.post("", response_model=ConsultationCreated, status_code=status.HTTP_201_CREATED)
async def create_pre_consultation(
    payload: ConsultationCreate,
    user: CurrentUser,
    db: DbSession,
    request: Request,
) -> ConsultationCreated:
    del payload
    # Legacy SQLAlchemy repositories are isolated from the async event loop.
    return await run_in_threadpool(_service(db, request).create, user.id)


@router.post("/{consultation_id}/messages", response_model=ConsultationTurnResponse)
async def send_pre_consultation_message(
    consultation_id: int,
    payload: ConsultationMessageCreate,
    user: CurrentUser,
    db: DbSession,
    request: Request,
) -> ConsultationTurnResponse:
    return await _service(db, request).send_message(
        consultation_id, user.id, payload.content
    )


def _sse(event: str, data: dict | str) -> str:
    """Encode one SSE frame without leaking Python representations to clients."""
    payload = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False)
    return f"event: {event}\ndata: {payload}\n\n"


@router.post("/{consultation_id}/messages/stream")
async def stream_pre_consultation_message(
    consultation_id: int,
    payload: ConsultationMessageCreate,
    user: CurrentUser,
    db: DbSession,
    request: Request,
) -> StreamingResponse:
    """Stream progress, reply text, and the authoritative final turn over SSE."""
    service = _service(db, request)

    async def events() -> AsyncIterator[str]:
        # The immediate acknowledgement removes the blank waiting state in the UI.
        yield _sse("accepted", {"consultation_id": consultation_id})
        yield _sse("token", "正在整理症状信息…")
        try:
            result = await service.send_message(
                consultation_id, user.id, payload.content
            )
            # Small semantic chunks render naturally while avoiding one event per glyph.
            for offset in range(0, len(result.agent_reply), 6):
                if await request.is_disconnected():
                    return
                yield _sse("token", result.agent_reply[offset : offset + 6])
                await asyncio.sleep(0)
            yield _sse("done", result.model_dump(mode="json"))
        except Exception as exc:
            # Streaming responses cannot change HTTP status after headers are sent.
            detail = getattr(exc, "detail", None)
            error = detail if isinstance(detail, dict) else {
                "code": "STREAM_FAILED",
                "message": "预问诊回复生成失败，请稍后重试",
            }
            yield _sse("error", error)

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/{consultation_id}", response_model=ConsultationDetail)
async def get_pre_consultation(
    consultation_id: int,
    user: CurrentUser,
    db: DbSession,
    request: Request,
) -> ConsultationDetail:
    return await run_in_threadpool(
        _service(db, request).get, consultation_id, user.id
    )


@router.put("/{consultation_id}/summary", response_model=ConsultationDetail)
async def update_pre_consultation_summary(
    consultation_id: int,
    payload: ConsultationSummaryUpdate,
    user: CurrentUser,
    db: DbSession,
    request: Request,
) -> ConsultationDetail:
    return await run_in_threadpool(
        _service(db, request).update_summary, consultation_id, user.id, payload
    )


@router.post(
    "/{consultation_id}/hospital-selection",
    response_model=HospitalSelectionResponse,
)
async def select_pre_consultation_hospital(
    consultation_id: int,
    payload: HospitalSelectionRequest,
    user: CurrentUser,
    db: DbSession,
    request: Request,
) -> HospitalSelectionResponse:
    # The RAG engine currently shares request-scoped state with this transaction.
    return _knowledge_service(db, request).select_hospital(
        consultation_id, user.id, payload.hospital_id
    )


@router.get(
    "/{consultation_id}/department-recommendation",
    response_model=DepartmentRecommendationResponse,
)
async def get_department_recommendation(
    consultation_id: int,
    user: CurrentUser,
    db: DbSession,
    request: Request,
) -> DepartmentRecommendationResponse:
    return _knowledge_service(db, request).recommend_department(
        consultation_id, user.id
    )

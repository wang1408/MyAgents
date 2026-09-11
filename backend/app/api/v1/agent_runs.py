import asyncio
import json
from collections.abc import AsyncIterator

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from app.api.dependencies import CurrentUser, DbSession, KnowledgeAdmin
from app.business.models.user import UserRole
from app.business.repositories.agent_run import AgentRunRepository
from app.business.schemas.agent_run import AgentReviewTaskView, AgentRunEventView, AgentRunView, ReviewResolutionRequest
from app.business.services.agent_run_service import AgentRunService


router = APIRouter()


def _view(run) -> AgentRunView:
    result = run.result_data or {}
    return AgentRunView(
        id=run.id, status=run.status.value if hasattr(run.status, "value") else run.status,
        task_type=run.task_type, decision_status=run.decision_status,
        review_verdict=run.review_verdict.value if hasattr(run.review_verdict, "value") else run.review_verdict,
        handoff_reason=run.handoff_reason, department_id=result.get("department_id"), citations=result.get("citations", []), result=result,
        error_code=run.error_code, created_at=run.created_at, updated_at=run.updated_at,
    )


@router.get("/review-queue", response_model=list[AgentReviewTaskView])
def review_queue(user: KnowledgeAdmin, db: DbSession):
    hospital_id = None if user.role == UserRole.PLATFORM_ADMIN else user.hospital_id
    return AgentRunRepository(db).pending_reviews(hospital_id)


@router.get("/{run_id}", response_model=AgentRunView)
def get_run(run_id: str, user: CurrentUser, db: DbSession):
    return _view(AgentRunService(AgentRunRepository(db)).get_owned(run_id, user))


@router.get("/{run_id}/events", response_model=list[AgentRunEventView])
def get_events(run_id: str, user: CurrentUser, db: DbSession):
    service = AgentRunService(AgentRunRepository(db)); service.get_owned(run_id, user)
    return AgentRunRepository(db).events(run_id)


@router.get("/{run_id}/events/stream")
async def stream_events(run_id: str, user: CurrentUser, db: DbSession, request: Request) -> StreamingResponse:
    repository = AgentRunRepository(db)
    AgentRunService(repository).get_owned(run_id, user)
    events = repository.events(run_id)

    async def body() -> AsyncIterator[str]:
        for event in events:
            if await request.is_disconnected():
                return
            payload = {"sequence": event.sequence, "event_type": event.event_type, "payload": event.payload,
                       "created_at": event.created_at.isoformat()}
            yield f"event: {event.event_type}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
            await asyncio.sleep(0)
    return StreamingResponse(body(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


@router.post("/{run_id}/review", response_model=AgentRunView)
def resolve_review(run_id: str, payload: ReviewResolutionRequest, user: CurrentUser, db: DbSession):
    run = AgentRunService(AgentRunRepository(db)).resolve(run_id, user, payload.decision == "approve", payload.note)
    return _view(run)

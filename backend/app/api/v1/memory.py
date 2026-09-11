"""Explicit user controls for durable agent memory."""

from fastapi import APIRouter, Request

from app.agent.memory import InMemoryMemoryService
from app.agent.memory.service import SqlAlchemyMemoryService
from app.business.schemas.memory import MemoryActionResponse, MemoryCandidateView
from app.core.errors import api_error
from app.core.security import ProfileCipher
from app.api.dependencies import CurrentUser, DbSession


router = APIRouter(tags=["memory"])


def _service(request: Request, db):
    memory = getattr(request.app.state, "memory_service", None)
    if memory is not None:
        return memory
    return SqlAlchemyMemoryService(
        db,
        ProfileCipher(request.app.state.settings.profile_encryption_secret),
    )


@router.get("/memory/candidates", response_model=list[MemoryCandidateView])
def pending_candidates(request: Request, user: CurrentUser, db: DbSession):
    service = _service(request, db)
    return [MemoryCandidateView.model_validate(item) for item in service.pending(user.id)]


@router.post("/memory/candidates/{candidate_id}/confirm", response_model=MemoryActionResponse)
def confirm_candidate(candidate_id: str, request: Request, user: CurrentUser, db: DbSession):
    service = _service(request, db)
    try:
        record = service.confirm_by_id(candidate_id, user_id=user.id)
    except KeyError as exc:
        raise api_error(404, "MEMORY_CANDIDATE_NOT_FOUND", "记忆候选不存在") from exc
    if record is None:
        return MemoryActionResponse(id=candidate_id, status="dismissed", persisted=False)
    if not isinstance(service, InMemoryMemoryService):
        db.commit()
    return MemoryActionResponse(id=candidate_id, status="confirmed", persisted=True)


@router.post("/memory/candidates/{candidate_id}/dismiss", response_model=MemoryActionResponse)
def dismiss_candidate(candidate_id: str, request: Request, user: CurrentUser, db: DbSession):
    service = _service(request, db)
    try:
        service.dismiss(candidate_id, user_id=user.id)
    except KeyError as exc:
        raise api_error(404, "MEMORY_CANDIDATE_NOT_FOUND", "记忆候选不存在") from exc
    if not isinstance(service, InMemoryMemoryService):
        db.commit()
    return MemoryActionResponse(id=candidate_id, status="dismissed", persisted=False)

from fastapi import APIRouter, Request, status

from app.api.dependencies import CurrentUser, DbSession
from app.integrations.deepseek import DeepSeekProvider
from app.repositories.consultation_repository import ConsultationRepository
from app.repositories.hospital_repository import HospitalRepository
from app.repositories.knowledge_repository import KnowledgeRepository
from app.schemas.consultation import (
    ConsultationCreate,
    ConsultationCreated,
    ConsultationDetail,
    ConsultationMessageCreate,
    ConsultationSummaryUpdate,
    ConsultationTurnResponse,
)
from app.services.consultation_service import ConsultationService
from app.schemas.knowledge import (
    DepartmentRecommendationResponse,
    HospitalSelectionRequest,
    HospitalSelectionResponse,
)
from app.services.knowledge_service import HospitalKnowledgeService


router = APIRouter()


def _service(db: DbSession, request: Request) -> ConsultationService:
    provider: DeepSeekProvider = request.app.state.preconsult_provider
    return ConsultationService(ConsultationRepository(db), provider)


def _knowledge_service(db: DbSession, request: Request) -> HospitalKnowledgeService:
    return HospitalKnowledgeService(
        ConsultationRepository(db),
        HospitalRepository(db),
        KnowledgeRepository(db),
        request.app.state.rag_engine,
    )


@router.post("", response_model=ConsultationCreated, status_code=status.HTTP_201_CREATED)
def create_pre_consultation(
    payload: ConsultationCreate,
    user: CurrentUser,
    db: DbSession,
    request: Request,
) -> ConsultationCreated:
    del payload
    return _service(db, request).create(user.id)


@router.post("/{consultation_id}/messages", response_model=ConsultationTurnResponse)
def send_pre_consultation_message(
    consultation_id: int,
    payload: ConsultationMessageCreate,
    user: CurrentUser,
    db: DbSession,
    request: Request,
) -> ConsultationTurnResponse:
    return _service(db, request).send_message(
        consultation_id, user.id, payload.content
    )


@router.get("/{consultation_id}", response_model=ConsultationDetail)
def get_pre_consultation(
    consultation_id: int,
    user: CurrentUser,
    db: DbSession,
    request: Request,
) -> ConsultationDetail:
    return _service(db, request).get(consultation_id, user.id)


@router.put("/{consultation_id}/summary", response_model=ConsultationDetail)
def update_pre_consultation_summary(
    consultation_id: int,
    payload: ConsultationSummaryUpdate,
    user: CurrentUser,
    db: DbSession,
    request: Request,
) -> ConsultationDetail:
    return _service(db, request).update_summary(
        consultation_id, user.id, payload
    )


@router.post(
    "/{consultation_id}/hospital-selection",
    response_model=HospitalSelectionResponse,
)
def select_pre_consultation_hospital(
    consultation_id: int,
    payload: HospitalSelectionRequest,
    user: CurrentUser,
    db: DbSession,
    request: Request,
) -> HospitalSelectionResponse:
    return _knowledge_service(db, request).select_hospital(
        consultation_id, user.id, payload.hospital_id
    )


@router.get(
    "/{consultation_id}/department-recommendation",
    response_model=DepartmentRecommendationResponse,
)
def get_department_recommendation(
    consultation_id: int,
    user: CurrentUser,
    db: DbSession,
    request: Request,
) -> DepartmentRecommendationResponse:
    return _knowledge_service(db, request).recommend_department(
        consultation_id, user.id
    )

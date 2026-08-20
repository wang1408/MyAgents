from typing import Annotated, Literal

from fastapi import APIRouter, Query, Request

from app.api.dependencies import CurrentUser, DbSession
from app.integrations.amap import AmapAdapter
from app.repositories.hospital_repository import HospitalRepository
from app.repositories.consultation_repository import ConsultationRepository
from app.repositories.knowledge_repository import KnowledgeRepository
from app.schemas.hospital import (
    HospitalDepartmentList,
    HospitalDetail,
    HospitalRoute,
    NearbyHospitalList,
)
from app.services.hospital_service import HospitalService
from app.schemas.knowledge import KnowledgeQueryRequest, KnowledgeQueryResponse
from app.services.knowledge_service import HospitalKnowledgeService


router = APIRouter()

Latitude = Annotated[float, Query(ge=-90, le=90)]
Longitude = Annotated[float, Query(ge=-180, le=180)]


def _service(db: DbSession, request: Request) -> HospitalService:
    adapter: AmapAdapter = request.app.state.amap_adapter
    return HospitalService(HospitalRepository(db), adapter)


def _knowledge_service(db: DbSession, request: Request) -> HospitalKnowledgeService:
    return HospitalKnowledgeService(
        ConsultationRepository(db),
        HospitalRepository(db),
        KnowledgeRepository(db),
        request.app.state.rag_engine,
    )


@router.get("/nearby", response_model=NearbyHospitalList)
def nearby_hospitals(
    user: CurrentUser,
    db: DbSession,
    request: Request,
    latitude: Latitude,
    longitude: Longitude,
    radius_km: Annotated[float, Query(ge=1, le=100)] = 20,
    clinical_domain: Annotated[str | None, Query(min_length=1, max_length=64)] = None,
) -> NearbyHospitalList:
    del user
    return _service(db, request).nearby(
        latitude=latitude,
        longitude=longitude,
        radius_km=radius_km,
        clinical_domain=clinical_domain,
    )


@router.get("/{hospital_id}", response_model=HospitalDetail)
def hospital_detail(
    hospital_id: int,
    user: CurrentUser,
    db: DbSession,
    request: Request,
) -> HospitalDetail:
    del user
    return _service(db, request).detail(hospital_id)


@router.get("/{hospital_id}/departments", response_model=HospitalDepartmentList)
def hospital_departments(
    hospital_id: int,
    user: CurrentUser,
    db: DbSession,
    request: Request,
) -> HospitalDepartmentList:
    del user
    return _service(db, request).departments(hospital_id)


@router.get("/{hospital_id}/route", response_model=HospitalRoute)
def hospital_route(
    hospital_id: int,
    user: CurrentUser,
    db: DbSession,
    request: Request,
    origin_latitude: Latitude,
    origin_longitude: Longitude,
    mode: Literal["driving", "walking", "transit"] = "driving",
) -> HospitalRoute:
    del user
    return _service(db, request).route(
        hospital_id=hospital_id,
        origin_latitude=origin_latitude,
        origin_longitude=origin_longitude,
        mode=mode,
    )


@router.post("/{hospital_id}/knowledge/query", response_model=KnowledgeQueryResponse)
def query_hospital_knowledge(
    hospital_id: int,
    payload: KnowledgeQueryRequest,
    user: CurrentUser,
    db: DbSession,
    request: Request,
) -> KnowledgeQueryResponse:
    del user
    return _knowledge_service(db, request).query_knowledge(
        hospital_id, payload.question
    )

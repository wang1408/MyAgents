from typing import Annotated, Literal

from fastapi import APIRouter, Query, Request

from app.api.dependencies import CurrentUser, DbSession
from app.business.repositories.hospital import HospitalRepository
from app.business.repositories.knowledge import KnowledgeRepository
from app.business.schemas.hospital import (
    HospitalDepartmentList,
    HospitalDetail,
    HospitalRoute,
    NearbyHospitalList,
)
from app.business.services.hospital_service import HospitalService
from app.business.schemas.knowledge import KnowledgeQueryRequest, KnowledgeQueryResponse
from app.business.services.knowledge_service import HospitalKnowledgeService


router = APIRouter()

Latitude = Annotated[float, Query(ge=-90, le=90)]
Longitude = Annotated[float, Query(ge=-180, le=180)]


def _service(db: DbSession, request: Request) -> HospitalService:
    return HospitalService(HospitalRepository(db), request.app.state.map_tool_client)


def _knowledge_service(db: DbSession, request: Request) -> HospitalKnowledgeService:
    return HospitalKnowledgeService(
        None,
        HospitalRepository(db),
        KnowledgeRepository(db),
        request.app.state.rag_engine,
        request.app.state.consultation_sessions,
        request.app.state.department_route_model,
        request.app.state.department_route_fact_checker,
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

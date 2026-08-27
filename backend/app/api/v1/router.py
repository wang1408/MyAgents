from fastapi import APIRouter

from app.api.v1 import auth, hospitals, knowledge_base, pre_consultations, report_interpretations, users


api_router = APIRouter()
api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(users.router, prefix="/users", tags=["users"])
api_router.include_router(hospitals.router, prefix="/hospitals", tags=["hospitals"])
api_router.include_router(knowledge_base.router, prefix="/knowledge-base", tags=["knowledge-base"])
api_router.include_router(
    pre_consultations.router,
    prefix="/pre-consultations",
    tags=["pre-consultations"],
)
api_router.include_router(
    report_interpretations.router,
    prefix="/report-interpretations",
    tags=["report-interpretations"],
)

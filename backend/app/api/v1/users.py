from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.dependencies import CurrentUser, DbSession, get_app_settings
from app.core.config import Settings
from app.business.repositories.user import UserRepository
from app.business.schemas.user import CurrentUserResponse, PatientProfileUpdate
from app.business.services.user_service import UserService


router = APIRouter()


@router.get("/me", response_model=CurrentUserResponse)
def get_me(
    user: CurrentUser,
    db: DbSession,
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> CurrentUserResponse:
    return UserService(UserRepository(db), settings).serialize_current_user(user)


@router.put("/me/profile", response_model=CurrentUserResponse)
def update_profile(
    payload: PatientProfileUpdate,
    user: CurrentUser,
    db: DbSession,
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> CurrentUserResponse:
    service = UserService(UserRepository(db), settings)
    updated_user = service.update_profile(user, payload)
    return service.serialize_current_user(updated_user)

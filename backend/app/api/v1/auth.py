from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.api.dependencies import DbSession, get_app_settings
from app.core.config import Settings
from app.core.errors import api_error
from app.core.security import create_access_token
from app.business.repositories.user import UserRepository
from app.business.schemas.auth import LoginRequest, RegisterRequest, TokenResponse
from app.business.schemas.user import UserPublic
from app.business.services.user_service import UserConflictError, UserService


router = APIRouter()


@router.post("/register", response_model=UserPublic, status_code=status.HTTP_201_CREATED)
def register(
    payload: RegisterRequest,
    db: DbSession,
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> UserPublic:
    service = UserService(UserRepository(db), settings)
    try:
        return UserPublic.model_validate(service.register(payload))
    except UserConflictError as exc:
        raise api_error(
            status.HTTP_409_CONFLICT,
            "AUTH_ACCOUNT_CONFLICT",
            "用户名或手机号已存在",
        ) from exc


@router.post("/login", response_model=TokenResponse)
def login(
    payload: LoginRequest,
    db: DbSession,
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> TokenResponse:
    service = UserService(UserRepository(db), settings)
    user = service.authenticate(payload.username, payload.password)
    if user is None:
        raise api_error(
            status.HTTP_401_UNAUTHORIZED,
            "AUTH_INVALID_CREDENTIALS",
            "用户名或密码错误",
        )
    return TokenResponse(
        access_token=create_access_token(user.id, settings),
        expires_in=settings.access_token_expire_seconds,
    )

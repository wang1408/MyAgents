from typing import Annotated

import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import api_error, unauthorized
from app.core.security import decode_access_token
from app.database import get_db
from app.business.models.user import User, UserRole, UserStatus
from app.business.repositories.user import UserRepository


bearer_scheme = HTTPBearer(auto_error=False)
DbSession = Annotated[Session, Depends(get_db)]


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_current_user(
    db: DbSession,
    settings: Annotated[Settings, Depends(get_app_settings)],
    credentials: Annotated[
        HTTPAuthorizationCredentials | None, Depends(bearer_scheme)
    ],
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise unauthorized()
    try:
        user_id = decode_access_token(credentials.credentials, settings)
    except jwt.PyJWTError as exc:
        raise unauthorized() from exc
    user = UserRepository(db).get_by_id(user_id)
    if user is None or user.status != UserStatus.ACTIVE:
        raise unauthorized()
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_hospital_knowledge_admin(user: CurrentUser) -> User:
    if user.role not in {UserRole.HOSPITAL_ADMIN, UserRole.PLATFORM_ADMIN}:
        raise api_error(403, "KNOWLEDGE_ADMIN_REQUIRED", "需要医院知识库管理员权限")
    return user


KnowledgeAdmin = Annotated[User, Depends(require_hospital_knowledge_admin)]

from sqlalchemy.exc import IntegrityError

from app.core.config import Settings
from app.core.security import ProfileCipher, hash_password, verify_password
from app.business.models.user import PatientProfile, User, UserStatus
from app.business.repositories.user import UserRepository
from app.business.schemas.auth import RegisterRequest
from app.business.schemas.user import (
    CurrentUserResponse,
    PatientProfileResponse,
    PatientProfileUpdate,
)


class UserConflictError(Exception):
    pass


class UserService:
    _SENSITIVE_FIELDS = ("allergies", "medical_history", "current_medications")

    def __init__(self, repository: UserRepository, settings: Settings) -> None:
        self.repository = repository
        self.cipher = ProfileCipher(settings.profile_encryption_secret)

    def register(self, data: RegisterRequest) -> User:
        username = data.username.lower()
        if self.repository.find_conflict(username, data.phone):
            raise UserConflictError
        user = User(
            username=username,
            phone=data.phone,
            password_hash=hash_password(data.password),
            profile=PatientProfile(),
        )
        try:
            return self.repository.add(user)
        except IntegrityError as exc:
            self.repository.session.rollback()
            raise UserConflictError from exc

    def authenticate(self, username: str, password: str) -> User | None:
        user = self.repository.get_by_username(username.lower())
        if (
            user is None
            or user.status != UserStatus.ACTIVE
            or not verify_password(password, user.password_hash)
        ):
            return None
        return user

    def serialize_current_user(self, user: User) -> CurrentUserResponse:
        profile = user.profile
        response_profile = PatientProfileResponse(
            nickname=profile.nickname,
            birth_date=profile.birth_date,
            biological_sex=profile.biological_sex,
            **{
                field: self.cipher.decrypt(getattr(profile, field))
                for field in self._SENSITIVE_FIELDS
            },
        )
        return CurrentUserResponse(
            id=user.id,
            username=user.username,
            phone=user.phone,
            role=user.role,
            status=user.status,
            profile=response_profile,
        )

    def update_profile(self, user: User, data: PatientProfileUpdate) -> User:
        changes = data.model_dump(exclude_unset=True)
        for field, value in changes.items():
            if field in self._SENSITIVE_FIELDS:
                value = self.cipher.encrypt(value)
            setattr(user.profile, field, value)
        return self.repository.update_profile(user.profile)

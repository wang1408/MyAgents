from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.business.models.user import BiologicalSex, UserRole, UserStatus


class UserPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    phone: str | None
    role: UserRole
    status: UserStatus
    created_at: datetime


class PatientProfileResponse(BaseModel):
    nickname: str | None = None
    birth_date: date | None = None
    biological_sex: BiologicalSex | None = None
    allergies: str | None = None
    medical_history: str | None = None
    current_medications: str | None = None


class CurrentUserResponse(BaseModel):
    id: int
    username: str
    phone: str | None
    role: UserRole
    status: UserStatus
    profile: PatientProfileResponse


class PatientProfileUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    nickname: str | None = Field(default=None, max_length=64)
    birth_date: date | None = None
    biological_sex: BiologicalSex | None = None
    allergies: str | None = Field(default=None, max_length=4000)
    medical_history: str | None = Field(default=None, max_length=8000)
    current_medications: str | None = Field(default=None, max_length=4000)

    @field_validator("birth_date")
    @classmethod
    def birth_date_cannot_be_in_future(cls, value: date | None) -> date | None:
        if value is not None and value > date.today():
            raise ValueError("birth_date cannot be in the future")
        return value


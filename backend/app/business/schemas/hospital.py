from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class NearbyHospitalItem(BaseModel):
    id: int
    name: str
    level: str
    hospital_type: str
    address: str
    latitude: float
    longitude: float
    distance_km: float
    emergency_available: bool
    matched_capability: str | None
    verification_status: Literal["official_verified", "demo"]
    verification_date: date | None


class NearbyHospitalList(BaseModel):
    items: list[NearbyHospitalItem]
    total: int


class HospitalDetail(BaseModel):
    id: int
    name: str
    level: str
    hospital_type: str
    address: str
    latitude: float
    longitude: float
    phone: str | None
    introduction: str
    emergency_available: bool
    status: str
    verification_status: Literal["official_verified", "demo"]
    verification_date: date | None


class HospitalDepartmentItem(BaseModel):
    id: int
    name: str
    alias: str | None
    standard_domain_code: str
    description: str
    location: str | None
    phone: str | None
    opening_hours: str | None
    age_min: int | None
    age_max: int | None
    gender_restriction: str | None
    requires_referral: bool
    is_emergency: bool


class HospitalDepartmentList(BaseModel):
    model_config = ConfigDict(extra="forbid")

    hospital_id: int
    items: list[HospitalDepartmentItem]
    total: int = Field(ge=0)


class HospitalRoute(BaseModel):
    hospital_id: int
    provider: Literal["amap"]
    mode: Literal["driving", "walking", "transit"]
    distance_meters: int | None
    duration_seconds: int | None
    navigation_url: str
    status: Literal["available", "navigation_only"]

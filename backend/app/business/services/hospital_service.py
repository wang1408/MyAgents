from math import asin, cos, radians, sin, sqrt

from app.core.errors import api_error
from typing import Literal
from app.business.services.map_tool_client import MapToolClient
from app.business.models.hospital import Hospital, HospitalDepartment, RecordStatus
from app.business.services.department_display import (
    UNVERIFIED_LOCATION,
    UNVERIFIED_OPENING_HOURS,
    UNVERIFIED_PHONE,
    display_department_value,
)
from app.business.repositories.hospital import HospitalRepository
from app.business.schemas.hospital import (
    HospitalDepartmentItem,
    HospitalDepartmentList,
    HospitalDetail,
    HospitalRoute,
    NearbyHospitalItem,
    NearbyHospitalList,
)


class HospitalService:
    def __init__(
        self, repository: HospitalRepository, map_tools: MapToolClient
    ) -> None:
        self.repository = repository
        self.map_tools = map_tools

    def nearby(
        self,
        *,
        latitude: float,
        longitude: float,
        radius_km: float,
        clinical_domain: str | None,
    ) -> NearbyHospitalList:
        items: list[NearbyHospitalItem] = []
        for hospital in self.repository.list_active():
            matched_departments = self._matching_departments(
                hospital, clinical_domain
            )
            if clinical_domain is not None and not matched_departments:
                continue
            distance = self.haversine_km(
                latitude, longitude, hospital.latitude, hospital.longitude
            )
            if distance > radius_km:
                continue
            domain_name = (
                matched_departments[0].standard_domain.name
                if matched_departments
                else None
            )
            items.append(
                NearbyHospitalItem(
                    id=hospital.id,
                    name=hospital.name,
                    level=hospital.level,
                    hospital_type=hospital.hospital_type.value,
                    address=hospital.address,
                    latitude=hospital.latitude,
                    longitude=hospital.longitude,
                    distance_km=round(distance, 2),
                    emergency_available=hospital.emergency_available,
                    matched_capability=(
                        f"具有{domain_name}相关服务能力" if domain_name else None
                    ),
                    verification_status=hospital.data_source.value,
                    verification_date=hospital.verification_date,
                )
            )
        items.sort(key=lambda item: item.distance_km)
        return NearbyHospitalList(items=items, total=len(items))

    def detail(self, hospital_id: int) -> HospitalDetail:
        hospital = self._get_active(hospital_id)
        return HospitalDetail(
            id=hospital.id,
            name=hospital.name,
            level=hospital.level,
            hospital_type=hospital.hospital_type.value,
            address=hospital.address,
            latitude=hospital.latitude,
            longitude=hospital.longitude,
            phone=hospital.phone,
            introduction=hospital.introduction,
            emergency_available=hospital.emergency_available,
            status=hospital.status.value,
            verification_status=hospital.data_source.value,
            verification_date=hospital.verification_date,
        )

    def departments(self, hospital_id: int) -> HospitalDepartmentList:
        self._get_active(hospital_id)
        departments = self.repository.list_active_departments(hospital_id)
        items = [
            HospitalDepartmentItem(
                id=department.id,
                name=department.name,
                alias=department.alias,
                standard_domain_code=department.standard_domain.code,
                description=department.description,
                # Return safe text even for legacy rows imported before defaults existed.
                location=display_department_value(department.location, UNVERIFIED_LOCATION),
                phone=display_department_value(department.phone, UNVERIFIED_PHONE),
                opening_hours=display_department_value(department.opening_hours, UNVERIFIED_OPENING_HOURS),
                age_min=department.age_min,
                age_max=department.age_max,
                gender_restriction=department.gender_restriction,
                requires_referral=department.requires_referral,
                is_emergency=department.is_emergency,
            )
            for department in departments
        ]
        return HospitalDepartmentList(
            hospital_id=hospital_id, items=items, total=len(items)
        )

    def route(
        self,
        *,
        hospital_id: int,
        origin_latitude: float,
        origin_longitude: float,
        mode: Literal["driving", "walking", "transit"],
    ) -> HospitalRoute:
        hospital = self._get_active(hospital_id)
        # Traditional REST still uses the same MCP tool contract as Agents;
        # it never imports or calls the AMap HTTP provider.
        route = self.map_tools.plan_route(
            origin_latitude=origin_latitude,
            origin_longitude=origin_longitude,
            destination_latitude=hospital.latitude,
            destination_longitude=hospital.longitude,
            destination_name=hospital.name,
            mode=mode,
        )
        return HospitalRoute(
            hospital_id=hospital.id,
            provider="amap",
            mode=mode,
            distance_meters=route.distance_meters,
            duration_seconds=route.duration_seconds,
            navigation_url=route.navigation_url,
            status=route.status,
        )

    def _get_active(self, hospital_id: int) -> Hospital:
        hospital = self.repository.get_active(hospital_id)
        if hospital is None:
            raise api_error(404, "HOSPITAL_NOT_FOUND", "医院不存在或未启用")
        return hospital

    @staticmethod
    def _matching_departments(
        hospital: Hospital, clinical_domain: str | None
    ) -> list[HospitalDepartment]:
        if clinical_domain is None:
            return []
        return [
            department
            for department in hospital.departments
            if department.status == RecordStatus.ACTIVE
            and department.standard_domain.code == clinical_domain
        ]

    @staticmethod
    def haversine_km(
        latitude_a: float,
        longitude_a: float,
        latitude_b: float,
        longitude_b: float,
    ) -> float:
        earth_radius_km = 6371.0088
        latitude_delta = radians(latitude_b - latitude_a)
        longitude_delta = radians(longitude_b - longitude_a)
        a = sin(latitude_delta / 2) ** 2 + (
            cos(radians(latitude_a))
            * cos(radians(latitude_b))
            * sin(longitude_delta / 2) ** 2
        )
        return 2 * earth_radius_km * asin(sqrt(a))

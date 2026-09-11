from datetime import date
from enum import StrEnum

from sqlalchemy import (
    Boolean,
    Date,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.business.models.base import Base


class HospitalType(StrEnum):
    GENERAL = "general"
    MATERNAL = "maternal"
    CHILDREN = "children"


class RecordStatus(StrEnum):
    ACTIVE = "active"
    INACTIVE = "inactive"


class HospitalDataSource(StrEnum):
    """Distinguish official imports from the local demonstration seed."""

    OFFICIAL_VERIFIED = "official_verified"
    DEMO = "demo"


class StandardClinicalDomain(Base):
    __tablename__ = "standard_clinical_domains"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(100))
    parent_id: Mapped[int | None] = mapped_column(
        ForeignKey("standard_clinical_domains.id"), nullable=True
    )
    description: Mapped[str | None] = mapped_column(Text)


class Hospital(Base):
    __tablename__ = "hospitals"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(150), unique=True)
    level: Mapped[str] = mapped_column(String(32))
    hospital_type: Mapped[HospitalType] = mapped_column(
        Enum(
            HospitalType,
            native_enum=False,
            values_callable=lambda enum: [item.value for item in enum],
        )
    )
    address: Mapped[str] = mapped_column(String(255))
    latitude: Mapped[float] = mapped_column(Float)
    longitude: Mapped[float] = mapped_column(Float)
    phone: Mapped[str | None] = mapped_column(String(32))
    introduction: Mapped[str] = mapped_column(Text)
    emergency_available: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[RecordStatus] = mapped_column(
        Enum(
            RecordStatus,
            native_enum=False,
            values_callable=lambda enum: [item.value for item in enum],
        ),
        default=RecordStatus.ACTIVE,
        index=True,
    )
    data_source: Mapped[HospitalDataSource] = mapped_column(
        Enum(HospitalDataSource, native_enum=False, values_callable=lambda enum: [item.value for item in enum]),
        default=HospitalDataSource.OFFICIAL_VERIFIED,
        server_default=HospitalDataSource.OFFICIAL_VERIFIED.value,
        index=True,
    )
    verification_date: Mapped[date | None] = mapped_column(Date)
    departments: Mapped[list["HospitalDepartment"]] = relationship(
        back_populates="hospital", cascade="all, delete-orphan"
    )


class HospitalDepartment(Base):
    __tablename__ = "hospital_departments"
    __table_args__ = (
        UniqueConstraint("hospital_id", "name", name="uq_hospital_department_name"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    hospital_id: Mapped[int] = mapped_column(
        ForeignKey("hospitals.id", ondelete="CASCADE"), index=True
    )
    standard_domain_id: Mapped[int] = mapped_column(
        ForeignKey("standard_clinical_domains.id"), index=True
    )
    name: Mapped[str] = mapped_column(String(150))
    alias: Mapped[str | None] = mapped_column(String(150))
    description: Mapped[str] = mapped_column(Text)
    location: Mapped[str | None] = mapped_column(String(255))
    phone: Mapped[str | None] = mapped_column(String(32))
    opening_hours: Mapped[str | None] = mapped_column(String(255))
    age_min: Mapped[int | None] = mapped_column(Integer)
    age_max: Mapped[int | None] = mapped_column(Integer)
    gender_restriction: Mapped[str | None] = mapped_column(String(16))
    requires_referral: Mapped[bool] = mapped_column(Boolean, default=False)
    is_emergency: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[RecordStatus] = mapped_column(
        Enum(
            RecordStatus,
            native_enum=False,
            values_callable=lambda enum: [item.value for item in enum],
        ),
        default=RecordStatus.ACTIVE,
        index=True,
    )
    hospital: Mapped[Hospital] = relationship(back_populates="departments")
    standard_domain: Mapped[StandardClinicalDomain] = relationship()
    service_scopes: Mapped[list["DepartmentServiceScope"]] = relationship(
        back_populates="department", cascade="all, delete-orphan"
    )


class DepartmentServiceScope(Base):
    __tablename__ = "department_service_scopes"
    __table_args__ = (
        UniqueConstraint(
            "hospital_department_id",
            "scope_type",
            "scope_name",
            name="uq_department_service_scope",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    hospital_department_id: Mapped[int] = mapped_column(
        ForeignKey("hospital_departments.id", ondelete="CASCADE"), index=True
    )
    scope_type: Mapped[str] = mapped_column(String(32))
    scope_name: Mapped[str] = mapped_column(String(150))
    description: Mapped[str | None] = mapped_column(Text)
    priority: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[RecordStatus] = mapped_column(
        Enum(
            RecordStatus,
            native_enum=False,
            values_callable=lambda enum: [item.value for item in enum],
        ),
        default=RecordStatus.ACTIVE,
    )
    department: Mapped[HospitalDepartment] = relationship(
        back_populates="service_scopes"
    )

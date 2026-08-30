from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.business.models.hospital import (
    Hospital,
    HospitalDepartment,
    RecordStatus,
)


class HospitalRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def list_active(self) -> list[Hospital]:
        statement = (
            select(Hospital)
            .where(Hospital.status == RecordStatus.ACTIVE)
            .options(
                selectinload(Hospital.departments).joinedload(
                    HospitalDepartment.standard_domain
                )
            )
        )
        return list(self.session.scalars(statement).unique())

    def get_active(self, hospital_id: int) -> Hospital | None:
        return self.session.scalar(
            select(Hospital).where(
                Hospital.id == hospital_id,
                Hospital.status == RecordStatus.ACTIVE,
            )
        )

    def list_active_departments(
        self, hospital_id: int
    ) -> list[HospitalDepartment]:
        statement = (
            select(HospitalDepartment)
            .where(
                HospitalDepartment.hospital_id == hospital_id,
                HospitalDepartment.status == RecordStatus.ACTIVE,
            )
            .options(joinedload(HospitalDepartment.standard_domain))
            .order_by(HospitalDepartment.id)
        )
        return list(self.session.scalars(statement).unique())

    def get_active_department(
        self, hospital_id: int, department_id: int
    ) -> HospitalDepartment | None:
        return self.session.scalar(
            select(HospitalDepartment).where(
                HospitalDepartment.id == department_id,
                HospitalDepartment.hospital_id == hospital_id,
                HospitalDepartment.status == RecordStatus.ACTIVE,
            )
        )

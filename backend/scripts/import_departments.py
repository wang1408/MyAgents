"""Import reviewed department directories and their service-scope constraints."""

from __future__ import annotations

import csv
from pathlib import Path

from sqlalchemy import select

from app.core.config import get_settings
from app.database import Database
from app.business.models.hospital import (
    DepartmentServiceScope,
    Hospital,
    HospitalDepartment,
    RecordStatus,
    StandardClinicalDomain,
)
from app.business.services.department_display import (
    UNVERIFIED_LOCATION,
    UNVERIFIED_OPENING_HOURS,
    UNVERIFIED_PHONE,
    display_department_value,
)


DATA_DIRECTORY = Path(__file__).resolve().parents[1] / "data" / "import"

# Domains are created by code so a new verified department does not need a schema change.
DOMAINS = {
    "respiratory": "呼吸系统",
    "cardiovascular": "心血管方向",
    "gastroenterology": "消化方向",
    "neurology": "神经方向",
    "emergency": "急诊方向",
    "pediatrics": "儿科方向",
    "ophthalmology": "眼科方向",
    "obstetrics_gynecology": "妇产方向",
    "orthopedics": "骨科方向",
    "rehabilitation": "康复方向",
    "nephrology": "肾病方向",
    "endocrinology": "内分泌方向",
    "oncology": "肿瘤方向",
    "hematology": "血液方向",
    "critical_care": "重症医学方向",
    "traditional_chinese_medicine": "中医方向",
    "otolaryngology": "耳鼻咽喉方向",
    "general_medicine": "全科医学方向",
}


def _as_bool(value: str) -> bool:
    """Parse CSV booleans strictly to keep recommendation rules auditable."""
    if value.lower() == "true":
        return True
    if value.lower() == "false":
        return False
    raise ValueError(f"Invalid boolean value: {value}")


def _load_csv(name: str) -> list[dict[str, str]]:
    """Read UTF-8 CSV while accepting a spreadsheet-export BOM."""
    with (DATA_DIRECTORY / name).open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def main() -> None:
    """Upsert departments first, then attach their reviewed service scopes."""
    database = Database(get_settings())
    try:
        with database.session_factory() as session:
            domains: dict[str, StandardClinicalDomain] = {}
            for code, name in DOMAINS.items():
                domain = session.scalar(select(StandardClinicalDomain).where(StandardClinicalDomain.code == code))
                if domain is None:
                    domain = StandardClinicalDomain(code=code, name=name, description=f"{name}相关服务能力")
                    session.add(domain)
                domains[code] = domain
            session.flush()

            for row in _load_csv("departments.csv"):
                hospital = session.scalar(select(Hospital).where(Hospital.code == row["hospital_code"]))
                if hospital is None:
                    # Keep reviewed rows for hospitals still awaiting coordinate approval,
                    # but never create a partial hospital record just to import a department.
                    if row["status"] == RecordStatus.INACTIVE.value:
                        continue
                    raise ValueError(f"Hospital not imported: {row['hospital_code']}")
                department = session.scalar(select(HospitalDepartment).where(HospitalDepartment.hospital_id == hospital.id, HospitalDepartment.name == row["department_name"]))
                if department is None:
                    department = HospitalDepartment(hospital_id=hospital.id, name=row["department_name"], standard_domain_id=domains[row["domain_code"]].id, description="")
                    session.add(department)
                department.standard_domain_id = domains[row["domain_code"]].id
                department.alias = row["alias"] or None
                department.description = row["description"]
                # Persist safe defaults so API consumers never receive empty service details.
                department.location = display_department_value(row["location"], UNVERIFIED_LOCATION)
                department.phone = display_department_value(row["phone"], UNVERIFIED_PHONE)
                department.opening_hours = display_department_value(row["opening_hours"], UNVERIFIED_OPENING_HOURS)
                department.age_min = int(row["age_min"]) if row["age_min"] else None
                department.age_max = int(row["age_max"]) if row["age_max"] else None
                department.gender_restriction = row["gender_restriction"] or None
                department.requires_referral = _as_bool(row["requires_referral"])
                department.is_emergency = row["domain_code"] == "emergency"
                department.status = RecordStatus(row["status"])
            session.flush()

            for row in _load_csv("department_service_scopes.csv"):
                hospital = session.scalar(select(Hospital).where(Hospital.code == row["hospital_code"]))
                department = session.scalar(select(HospitalDepartment).where(HospitalDepartment.hospital_id == hospital.id, HospitalDepartment.name == row["department_name"])) if hospital else None
                if department is None:
                    # The source CSV can retain scopes for hospitals that are pending
                    # coordinate verification.  They become importable with the hospital.
                    if hospital is None:
                        continue
                    raise ValueError(f"Department not imported: {row['hospital_code']}/{row['department_name']}")
                scope = session.scalar(select(DepartmentServiceScope).where(DepartmentServiceScope.hospital_department_id == department.id, DepartmentServiceScope.scope_type == row["scope_type"], DepartmentServiceScope.scope_name == row["scope_name"]))
                if scope is None:
                    scope = DepartmentServiceScope(hospital_department_id=department.id, scope_type=row["scope_type"], scope_name=row["scope_name"])
                    session.add(scope)
                scope.description = row["description"]
                scope.priority = int(row["priority"])
                scope.status = RecordStatus(row["status"])
            session.commit()
    finally:
        database.dispose()


if __name__ == "__main__":
    main()

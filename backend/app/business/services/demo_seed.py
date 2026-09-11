from dataclasses import dataclass
from datetime import UTC, date, datetime
from hashlib import sha256

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.business.models.hospital import (
    DepartmentServiceScope,
    Hospital,
    HospitalDataSource,
    HospitalDepartment,
    HospitalType,
    RecordStatus,
    StandardClinicalDomain,
)
from app.business.models.knowledge import (
    KnowledgeChunk,
    KnowledgeDocument,
    KnowledgeStatus,
)


@dataclass(frozen=True)
class DepartmentSeed:
    domain_code: str
    name: str
    alias: str
    description: str
    location: str
    phone: str
    opening_hours: str
    age_min: int | None = None
    age_max: int | None = None
    gender_restriction: str | None = None
    requires_referral: bool = False
    is_emergency: bool = False
    scopes: tuple[tuple[str, str, str], ...] = ()


DOMAINS = (
    ("respiratory", "呼吸系统", "呼吸系统相关服务能力"),
    ("obstetrics_gynecology", "妇产方向", "妇产相关服务能力"),
    ("pediatrics", "儿科方向", "儿童常见健康问题服务能力"),
    ("general_medicine", "综合内科", "未明确专科方向的初步就医服务能力"),
)

HOSPITALS = (
    {
        "code": "DEMO_GENERAL_001",
        "name": "明德综合医院（演示数据）",
        "level": "三级",
        "hospital_type": HospitalType.GENERAL,
        "address": "模拟市健康路 1 号（演示地址）",
        "latitude": 31.2304,
        "longitude": 121.4737,
        "phone": "400-000-0001",
        "introduction": "用于项目演示的虚构综合医院，所有信息均为演示数据。",
        "emergency_available": True,
        "departments": (
            DepartmentSeed(
                "respiratory",
                "呼吸与危重症医学科",
                "呼吸科",
                "接诊成人呼吸系统相关问题。",
                "门诊楼三层东区",
                "400-000-0011",
                "周一至周五 08:00-17:00",
                age_min=14,
                scopes=(("symptom", "咳嗽", "持续咳嗽等呼吸系统症状"),),
            ),
            DepartmentSeed(
                "general_medicine",
                "全科医学科",
                "全科",
                "提供未明确专科方向的初步就医服务。",
                "门诊楼二层",
                "400-000-0012",
                "周一至周五 08:00-17:00",
                scopes=(("body_system", "综合", "未明确专科方向"),),
            ),
        ),
    },
    {
        "code": "DEMO_MATERNAL_001",
        "name": "安禾妇幼医院（演示数据）",
        "level": "三级",
        "hospital_type": HospitalType.MATERNAL,
        "address": "模拟市安康路 88 号（演示地址）",
        "latitude": 31.2180,
        "longitude": 121.4550,
        "phone": "400-000-0002",
        "introduction": "用于项目演示的虚构妇幼专科医院，所有信息均为演示数据。",
        "emergency_available": True,
        "departments": (
            DepartmentSeed(
                "respiratory",
                "孕产妇内科联合门诊",
                "孕产内科",
                "面向孕产期人群的呼吸及内科相关联合评估。",
                "妇产门诊楼二层",
                "400-000-0021",
                "周一、周三、周五 08:00-16:00",
                gender_restriction="female",
                scopes=(("population", "孕产期人群", "孕产期内科相关问题"),),
            ),
            DepartmentSeed(
                "obstetrics_gynecology",
                "围产医学中心",
                "围产中心",
                "提供围产期相关门诊服务。",
                "妇产门诊楼三层",
                "400-000-0022",
                "周一至周日 08:00-17:00",
                gender_restriction="female",
                scopes=(("population", "孕期", "孕期相关就医服务"),),
            ),
        ),
    },
    {
        "code": "DEMO_CHILDREN_001",
        "name": "星芽儿童医院（演示数据）",
        "level": "三级",
        "hospital_type": HospitalType.CHILDREN,
        "address": "模拟市童心路 66 号（演示地址）",
        "latitude": 31.2450,
        "longitude": 121.5000,
        "phone": "400-000-0003",
        "introduction": "用于项目演示的虚构儿童专科医院，所有信息均为演示数据。",
        "emergency_available": True,
        "departments": (
            DepartmentSeed(
                "respiratory",
                "儿童呼吸中心门诊",
                "儿童呼吸",
                "面向儿童的呼吸系统相关门诊服务。",
                "儿童门诊楼四层",
                "400-000-0031",
                "周一至周日 08:00-17:00",
                age_max=14,
                scopes=(("symptom", "儿童咳嗽", "儿童呼吸系统相关症状"),),
            ),
            DepartmentSeed(
                "pediatrics",
                "儿童综合诊疗科",
                "综合儿科",
                "提供儿童常见健康问题的综合门诊服务。",
                "儿童门诊楼二层",
                "400-000-0032",
                "周一至周日 08:00-20:00",
                age_max=14,
                scopes=(("population", "儿童", "儿童常见健康问题"),),
            ),
        ),
    },
)


def seed_demo_hospitals(session: Session) -> None:
    domains: dict[str, StandardClinicalDomain] = {}
    for code, name, description in DOMAINS:
        domain = session.scalar(
            select(StandardClinicalDomain).where(StandardClinicalDomain.code == code)
        )
        if domain is None:
            domain = StandardClinicalDomain(code=code, name=name)
            session.add(domain)
        domain.name = name
        domain.description = description
        domains[code] = domain
    session.flush()

    for item in HOSPITALS:
        hospital = session.scalar(
            select(Hospital).where(Hospital.code == item["code"])
        )
        if hospital is None:
            hospital = Hospital(code=item["code"], name=item["name"])
            session.add(hospital)
        for field in (
            "name",
            "level",
            "hospital_type",
            "address",
            "latitude",
            "longitude",
            "phone",
            "introduction",
            "emergency_available",
        ):
            setattr(hospital, field, item[field])
        hospital.status = RecordStatus.ACTIVE
        hospital.data_source = HospitalDataSource.DEMO
        hospital.verification_date = None
        session.flush()

        for department_seed in item["departments"]:
            department = session.scalar(
                select(HospitalDepartment).where(
                    HospitalDepartment.hospital_id == hospital.id,
                    HospitalDepartment.name == department_seed.name,
                )
            )
            if department is None:
                department = HospitalDepartment(
                    hospital_id=hospital.id,
                    name=department_seed.name,
                    standard_domain_id=domains[department_seed.domain_code].id,
                )
                session.add(department)
            for field in (
                "alias",
                "description",
                "location",
                "phone",
                "opening_hours",
                "age_min",
                "age_max",
                "gender_restriction",
                "requires_referral",
                "is_emergency",
            ):
                setattr(department, field, getattr(department_seed, field))
            department.standard_domain_id = domains[department_seed.domain_code].id
            department.status = RecordStatus.ACTIVE
            session.flush()

            for scope_type, scope_name, description in department_seed.scopes:
                scope = session.scalar(
                    select(DepartmentServiceScope).where(
                        DepartmentServiceScope.hospital_department_id == department.id,
                        DepartmentServiceScope.scope_type == scope_type,
                        DepartmentServiceScope.scope_name == scope_name,
                    )
                )
                if scope is None:
                    scope = DepartmentServiceScope(
                        hospital_department_id=department.id,
                        scope_type=scope_type,
                        scope_name=scope_name,
                    )
                    session.add(scope)
                scope.description = description
                scope.priority = 100
                scope.status = RecordStatus.ACTIVE
    session.flush()
    _seed_demo_knowledge(session)
    session.commit()


def _seed_demo_knowledge(session: Session) -> None:
    hospitals = list(session.scalars(select(Hospital).order_by(Hospital.id)))
    for hospital in hospitals:
        title = f"{hospital.name}科室接诊范围与就诊指南"
        document = session.scalar(
            select(KnowledgeDocument).where(
                KnowledgeDocument.hospital_id == hospital.id,
                KnowledgeDocument.title == title,
                KnowledgeDocument.version == "1.0",
            )
        )
        if document is None:
            document = KnowledgeDocument(
                hospital_id=hospital.id,
                document_type="department_scope",
                title=title,
                version="1.0",
                effective_date=date(2026, 1, 1),
                source_url="seed://demo",
            )
            session.add(document)
        document.status = KnowledgeStatus.ACTIVE
        document.expires_at = None
        document.source_url = "seed://demo"
        document.source_published_at = None
        # Demo material is deliberately labelled as reviewed fixture data so
        # the evidence gate can exercise the same verified-source invariant as
        # production documents.
        document.verified_at = datetime(2026, 1, 1, tzinfo=UTC)
        session.flush()

        departments = list(
            session.scalars(
                select(HospitalDepartment)
                .where(HospitalDepartment.hospital_id == hospital.id)
                .order_by(HospitalDepartment.id)
            )
        )
        chunk_specs: list[tuple[int | None, str, str]] = [
            (
                None,
                "就诊流程",
                f"{hospital.name}演示就诊流程：先完成挂号，再按门诊楼指引到对应科室报到候诊。",
            )
        ]
        for department in departments:
            scopes = list(
                session.scalars(
                    select(DepartmentServiceScope).where(
                        DepartmentServiceScope.hospital_department_id == department.id,
                        DepartmentServiceScope.status == RecordStatus.ACTIVE,
                    )
                )
            )
            scope_text = "；".join(
                f"{scope.scope_name}：{scope.description or ''}" for scope in scopes
            )
            content = (
                f"{department.name}（{department.alias or department.name}）"
                f"接诊范围：{department.description}{scope_text}。"
                f"位置：{department.location or '请咨询工作人员'}。"
                f"门诊时间：{department.opening_hours or '以现场安排为准'}。"
            )
            chunk_specs.append((department.id, department.name, content))

        for index, (department_id, section, content) in enumerate(chunk_specs):
            content_hash = sha256(content.encode("utf-8")).hexdigest()
            chunk = session.scalar(
                select(KnowledgeChunk).where(
                    KnowledgeChunk.document_id == document.id,
                    KnowledgeChunk.content_hash == content_hash,
                )
            )
            if chunk is None:
                chunk = KnowledgeChunk(
                    hospital_id=hospital.id,
                    document_id=document.id,
                    department_id=department_id,
                    chunk_index=index,
                    section=section,
                    content=content,
                    content_hash=content_hash,
                    vector_id=f"demo-{hospital.code.lower()}-{content_hash[:20]}",
                    metadata_json={},
                )
                session.add(chunk)
            session.flush()
            chunk.metadata_json = {
                "hospital_id": hospital.id,
                "document_id": document.id,
                "chunk_id": chunk.id,
                "department_id": department_id,
                "document_type": document.document_type,
                "title": document.title,
                "section": section,
                "version": document.version,
                "status": document.status.value,
                "effective_date": document.effective_date.isoformat(),
                "content_hash": content_hash,
            }

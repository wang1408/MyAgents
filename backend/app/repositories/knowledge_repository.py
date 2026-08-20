from datetime import date

from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session, joinedload

from app.models.knowledge import (
    DepartmentRecommendation,
    KnowledgeChunk,
    KnowledgeDocument,
    KnowledgeStatus,
    ToolCallAudit,
)
from app.models.hospital import HospitalDepartment, RecordStatus


class KnowledgeRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def eligible_chunks(
        self,
        hospital_id: int,
        *,
        document_types: set[str] | None = None,
    ) -> list[KnowledgeChunk]:
        today = date.today()
        statement = (
            select(KnowledgeChunk)
            .join(KnowledgeChunk.document)
            .where(
                KnowledgeChunk.hospital_id == hospital_id,
                KnowledgeDocument.hospital_id == hospital_id,
                KnowledgeDocument.status == KnowledgeStatus.ACTIVE,
                KnowledgeDocument.effective_date <= today,
                or_(
                    KnowledgeDocument.expires_at.is_(None),
                    KnowledgeDocument.expires_at >= today,
                ),
            )
            .options(joinedload(KnowledgeChunk.document))
        )
        if document_types:
            statement = statement.where(
                KnowledgeDocument.document_type.in_(document_types)
            )
        return list(self.session.scalars(statement).unique())

    def active_departments_owned(
        self, hospital_id: int, department_ids: set[int]
    ) -> bool:
        if not department_ids:
            return True
        found = set(
            self.session.scalars(
                select(HospitalDepartment.id).where(
                    HospitalDepartment.id.in_(department_ids),
                    HospitalDepartment.hospital_id == hospital_id,
                    HospitalDepartment.status == RecordStatus.ACTIVE,
                )
            )
        )
        return found == department_ids

    def citations_are_eligible(
        self,
        hospital_id: int,
        citations: list[dict],
        *,
        department_id: int | None = None,
    ) -> bool:
        if not citations:
            return False
        chunk_ids = {item.get("chunk_id") for item in citations}
        if None in chunk_ids or len(chunk_ids) != len(citations):
            return False
        eligible = {
            chunk.id: chunk
            for chunk in self.eligible_chunks(hospital_id)
            if chunk.id in chunk_ids
        }
        if set(eligible) != chunk_ids:
            return False
        for citation in citations:
            chunk = eligible[citation["chunk_id"]]
            if (
                chunk.hospital_id != hospital_id
                or chunk.document.hospital_id != hospital_id
                or chunk.document_id != citation.get("document_id")
                or chunk.document.title != citation.get("document")
                or chunk.section != citation.get("section")
                or (
                    department_id is not None
                    and chunk.department_id != department_id
                )
            ):
                return False
        return True

    def clear_current_recommendations(self, consultation_id: int) -> None:
        self.session.execute(
            update(DepartmentRecommendation)
            .where(
                DepartmentRecommendation.consultation_id == consultation_id,
                DepartmentRecommendation.is_current.is_(True),
            )
            .values(is_current=False)
        )

    def add_recommendation(
        self,
        *,
        consultation_id: int,
        hospital_id: int,
        department_id: int | None,
        confidence: float,
        reason: str,
        citations: list[dict],
    ) -> DepartmentRecommendation:
        self.clear_current_recommendations(consultation_id)
        recommendation = DepartmentRecommendation(
            consultation_id=consultation_id,
            hospital_id=hospital_id,
            department_id=department_id,
            confidence=confidence,
            reason=reason,
            citations=citations,
            is_current=True,
        )
        self.session.add(recommendation)
        return recommendation

    def add_tool_audit(
        self,
        *,
        user_id: int,
        consultation_id: int | None,
        hospital_id: int,
        tool_name: str,
        request_data: dict,
        response_data: dict | None,
        status: str,
        error_code: str | None = None,
        duration_ms: int = 0,
    ) -> None:
        self.session.add(
            ToolCallAudit(
                user_id=user_id,
                consultation_id=consultation_id,
                hospital_id=hospital_id,
                tool_name=tool_name,
                request_data=request_data,
                response_data=response_data,
                status=status,
                error_code=error_code,
                duration_ms=duration_ms,
            )
        )

    def commit(self) -> None:
        self.session.commit()

    def rollback(self) -> None:
        self.session.rollback()

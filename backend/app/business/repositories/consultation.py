from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.business.models.consultation import (
    Consultation,
    ConsultationMessage,
    ConsultationStructuredState,
    MessageRole,
    RiskAssessment,
    SummaryRevision,
)


class ConsultationRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def create(self, user_id: int) -> Consultation:
        consultation = Consultation(user_id=user_id)
        consultation.structured_state = ConsultationStructuredState(
            data={}, missing_fields=[]
        )
        self.session.add(consultation)
        self.session.commit()
        return self.get_owned(consultation.id, user_id)  # type: ignore[return-value]

    def get_owned(self, consultation_id: int, user_id: int) -> Consultation | None:
        statement = (
            select(Consultation)
            .where(
                Consultation.id == consultation_id,
                Consultation.user_id == user_id,
            )
            .options(
                selectinload(Consultation.messages),
                selectinload(Consultation.structured_state),
                selectinload(Consultation.risk_assessments),
                selectinload(Consultation.summary_revisions),
            )
        )
        return self.session.scalar(statement)

    def add_message(
        self,
        consultation: Consultation,
        role: MessageRole,
        content: str,
        structured_data: dict | None = None,
    ) -> ConsultationMessage:
        message = ConsultationMessage(
            consultation=consultation,
            role=role,
            content=content,
            structured_data=structured_data,
        )
        self.session.add(message)
        self.session.flush()
        return message

    def add_risk_assessment(
        self,
        consultation: Consultation,
        source_message_id: int,
        matched_rules: list[dict[str, str]],
        rule_version: str,
    ) -> RiskAssessment:
        assessment = RiskAssessment(
            consultation=consultation,
            source_message_id=source_message_id,
            risk_level="emergency" if matched_rules else None,
            matched_rules=matched_rules,
            rule_version=rule_version,
        )
        self.session.add(assessment)
        return assessment

    def add_summary_revision(
        self,
        consultation: Consultation,
        summary: dict,
        confirmed: bool,
    ) -> SummaryRevision:
        current_max = self.session.scalar(
            select(func.max(SummaryRevision.revision_number)).where(
                SummaryRevision.consultation_id == consultation.id
            )
        )
        revision = SummaryRevision(
            consultation=consultation,
            revision_number=(current_max or 0) + 1,
            summary=summary,
            confirmed=confirmed,
        )
        self.session.add(revision)
        return revision

    def commit(self) -> None:
        self.session.commit()

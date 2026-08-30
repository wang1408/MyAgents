from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, selectinload

from app.business.models.report import (
    CriticalValueRule,
    ReportAgentRun,
    ReportDepartmentRecommendation,
    ReportExtractionRevision,
    ReportIndicator,
    ReportInterpretation,
)


class ReportRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get_owned(self, report_id: int, user_id: int) -> ReportInterpretation | None:
        return self.session.scalar(
            select(ReportInterpretation)
            .where(ReportInterpretation.id == report_id, ReportInterpretation.user_id == user_id)
            .options(selectinload(ReportInterpretation.revisions).selectinload(ReportExtractionRevision.indicators))
        )

    def add_revision(self, report: ReportInterpretation, raw_text: str, confidence: float, confirmed: bool, indicators: list[dict]) -> ReportExtractionRevision:
        maximum = self.session.scalar(select(func.max(ReportExtractionRevision.revision_number)).where(ReportExtractionRevision.report_id == report.id)) or 0
        revision = ReportExtractionRevision(report=report, revision_number=maximum + 1, raw_text=raw_text, extraction_confidence=confidence, confirmed=confirmed)
        revision.indicators = [ReportIndicator(**item) for item in indicators]
        self.session.add(revision)
        self.session.flush()
        report.current_revision_id = revision.id
        return revision

    @staticmethod
    def current_revision(report: ReportInterpretation) -> ReportExtractionRevision:
        revision = next((item for item in report.revisions if item.id == report.current_revision_id), None)
        if revision is None:
            raise RuntimeError("report current revision is missing")
        return revision

    def clear_recommendations(self, report_id: int) -> None:
        self.session.execute(update(ReportDepartmentRecommendation).where(ReportDepartmentRecommendation.report_id == report_id, ReportDepartmentRecommendation.is_current.is_(True)).values(is_current=False))

    def add_recommendation(self, report_id: int, hospital_id: int, department_id: int | None, confidence: float, reason: str, citations: list[dict]) -> None:
        self.clear_recommendations(report_id)
        self.session.add(ReportDepartmentRecommendation(report_id=report_id, hospital_id=hospital_id, department_id=department_id, confidence=confidence, reason=reason, citations=citations, is_current=True))

    def critical_rules(self, indicator_name: str, unit: str) -> list[CriticalValueRule]:
        return list(self.session.scalars(select(CriticalValueRule).where(CriticalValueRule.indicator_name == indicator_name, CriticalValueRule.unit == unit, CriticalValueRule.status == "active")))

    def add_agent_run(self, **values) -> None:
        self.session.add(ReportAgentRun(**values))

    def commit(self) -> None:
        self.session.commit()

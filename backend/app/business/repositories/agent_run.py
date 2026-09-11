from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.business.models.agent_run import AgentReviewTask, AgentRun, AgentRunEvent, AgentRunStatus, ReviewDecision


class AgentRunRepository:
    """Append-only trace store; callers never persist raw patient input."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def create(self, **values: Any) -> AgentRun:
        run = AgentRun(**values)
        self.session.add(run)
        self.session.flush()
        return run

    def get(self, run_id: str) -> AgentRun | None:
        return self.session.get(AgentRun, run_id)

    def events(self, run_id: str) -> list[AgentRunEvent]:
        return list(self.session.scalars(select(AgentRunEvent).where(AgentRunEvent.run_id == run_id).order_by(AgentRunEvent.sequence)))

    def pending_reviews(self, hospital_id: int | None = None) -> list[AgentReviewTask]:
        statement = select(AgentReviewTask).where(AgentReviewTask.status == ReviewDecision.PENDING).order_by(AgentReviewTask.created_at)
        if hospital_id is not None:
            statement = statement.where(AgentReviewTask.hospital_id == hospital_id)
        return list(self.session.scalars(statement))

    def append(self, run_id: str, event_type: str, payload: dict[str, Any]) -> AgentRunEvent:
        sequence = len(self.events(run_id)) + 1
        event = AgentRunEvent(run_id=run_id, sequence=sequence, event_type=event_type, payload=payload)
        self.session.add(event)
        self.session.flush()
        return event

    def handoff(self, run: AgentRun, reason: str) -> AgentReviewTask:
        run.status = AgentRunStatus.AWAITING_HUMAN
        run.handoff_reason = reason
        existing = self.session.scalar(select(AgentReviewTask).where(AgentReviewTask.run_id == run.id))
        if existing:
            return existing
        task = AgentReviewTask(run_id=run.id, hospital_id=run.hospital_id, status=ReviewDecision.PENDING, reason=reason)
        self.session.add(task)
        self.session.flush()
        return task

    def resolve_review(self, run: AgentRun, *, approved: bool, reviewer_id: int, note: str | None) -> AgentReviewTask:
        review = self.session.scalar(select(AgentReviewTask).where(AgentReviewTask.run_id == run.id))
        if review is None:
            raise ValueError("review task missing")
        review.status = ReviewDecision.APPROVED if approved else ReviewDecision.REJECTED
        review.resolved_by_id = reviewer_id
        review.resolution_note = note
        review.resolved_at = datetime.now(UTC)
        run.review_verdict = review.status
        run.status = AgentRunStatus.COMPLETED
        run.decision_status = "human_approved" if approved else "human_rejected"
        return review

    def commit(self) -> None:
        self.session.commit()

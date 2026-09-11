from app.business.models.agent_run import AgentRun, AgentRunStatus
from app.business.models.user import User, UserRole
from app.business.repositories.agent_run import AgentRunRepository
from app.core.errors import api_error


class AgentRunService:
    def __init__(self, runs: AgentRunRepository) -> None:
        self.runs = runs

    def get_owned(self, run_id: str, user: User) -> AgentRun:
        run = self.runs.get(run_id)
        if run is None or not self._may_access(run, user):
            raise api_error(404, "AGENT_RUN_NOT_FOUND", "Agent 运行记录不存在")
        return run

    def resolve(self, run_id: str, user: User, approved: bool, note: str | None):
        run = self.get_owned(run_id, user)
        if user.role not in {UserRole.HOSPITAL_ADMIN, UserRole.PLATFORM_ADMIN}:
            raise api_error(403, "AGENT_REVIEW_FORBIDDEN", "需要医院知识库管理员权限")
        if run.status != AgentRunStatus.AWAITING_HUMAN:
            raise api_error(409, "AGENT_RUN_STATE_CONFLICT", "当前运行不需要人工复核")
        review = self.runs.resolve_review(run, approved=approved, reviewer_id=user.id, note=note)
        self.runs.append(run.id, "human_input_received", {"decision": review.status.value})
        self.runs.append(run.id, "run_completed", {"decision_status": run.decision_status})
        self.runs.commit()
        return run

    @staticmethod
    def _may_access(run: AgentRun, user: User) -> bool:
        return run.user_id == user.id or user.role == UserRole.PLATFORM_ADMIN or (
            user.role == UserRole.HOSPITAL_ADMIN and user.hospital_id == run.hospital_id
        )

"""Read-only hospital-directory and knowledge tools exposed through MCP."""

from collections.abc import Callable

from pydantic import BaseModel, ConfigDict, Field

from app.business.schemas.hospital import HospitalDepartmentList
from app.business.schemas.knowledge import KnowledgeQueryResponse


class HospitalDepartmentsInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    hospital_id: int = Field(gt=0)


class HospitalKnowledgeInput(HospitalDepartmentsInput):
    question: str = Field(min_length=1, max_length=500)


class HospitalMcpTools:
    """MCP owns validation; business services own authorization-free read logic."""

    def __init__(
        self,
        departments: Callable[[int], HospitalDepartmentList],
        knowledge: Callable[[int, str], KnowledgeQueryResponse],
    ) -> None:
        self._departments = departments
        self._knowledge = knowledge

    def list_departments(self, payload: HospitalDepartmentsInput) -> HospitalDepartmentList:
        return self._departments(payload.hospital_id)

    def query_knowledge(self, payload: HospitalKnowledgeInput) -> KnowledgeQueryResponse:
        return self._knowledge(payload.hospital_id, payload.question)

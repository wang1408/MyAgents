"""Evidence-to-department drafting and independent claim verification."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import TYPE_CHECKING, Any, Protocol

from pydantic import BaseModel, ConfigDict, Field, field_validator


if TYPE_CHECKING:
    from app.agent.decision.core import DecisionTask, RetrievalResult


class DepartmentRouteDraft(BaseModel):
    """The only shape a route explanation model may return."""

    model_config = ConfigDict(extra="forbid")

    department_id: int
    reason: str = Field(min_length=1, max_length=600)
    citation_ids: list[int] = Field(min_length=1, max_length=5)
    confidence: float = Field(ge=0, le=1)

    @field_validator("citation_ids")
    @classmethod
    def unique_citations(cls, value: list[int]) -> list[int]:
        if len(value) != len(set(value)):
            raise ValueError("citation_ids must be unique")
        return value


class DepartmentRouteDraftPort(Protocol):
    def draft(
        self,
        task: DecisionTask,
        *,
        evidence: tuple[Any, ...],
        candidate_department_ids: frozenset[int],
    ) -> DepartmentRouteDraft: ...


class DeterministicDepartmentDraft:
    """Offline-safe model port used in tests and when no LLM is configured."""

    def draft(
        self,
        task: DecisionTask,
        *,
        evidence: tuple[Any, ...],
        candidate_department_ids: frozenset[int],
    ) -> DepartmentRouteDraft:
        del task
        counts: dict[int, int] = {}
        for item in evidence:
            department_id = getattr(item.chunk, "department_id", None)
            if department_id in candidate_department_ids:
                counts[department_id] = counts.get(department_id, 0) + 1
        if not counts:
            raise ValueError("no eligible department evidence")
        department_id = max(counts, key=counts.get)
        citations = [
            item.chunk.id
            for item in evidence
            if getattr(item.chunk, "department_id", None) == department_id
        ][:3]
        return DepartmentRouteDraft(
            department_id=department_id,
            reason="根据当前医院已审核资料，所选科室的接诊范围与预问诊信息相符。",
            citation_ids=citations,
            confidence=min(0.95, 0.55 + 0.1 * counts[department_id]),
        )


@dataclass(frozen=True, slots=True)
class EvidenceClaimCheck:
    passed: bool
    violations: tuple[str, ...] = ()


class DepartmentRouteFactChecker:
    """Deterministic output gate; an LLM cannot create a department/citation."""

    def check(
        self,
        task: DecisionTask,
        retrieval: RetrievalResult,
        draft: DepartmentRouteDraft,
    ) -> EvidenceClaimCheck:
        evidence_by_id = {item.chunk.id: item for item in retrieval.evidence}
        violations: list[str] = []
        if draft.department_id not in task.allowed_department_ids:
            violations.append("department is outside the eligible hospital department set")
        if not draft.citation_ids:
            violations.append("draft has no citations")
        for citation_id in draft.citation_ids:
            item = evidence_by_id.get(citation_id)
            if item is None:
                violations.append(f"citation {citation_id} was not retrieved")
                continue
            chunk = item.chunk
            document = chunk.document
            if chunk.hospital_id != task.hospital_id or document.hospital_id != task.hospital_id:
                violations.append(f"citation {citation_id} crosses hospital scope")
            if chunk.department_id != draft.department_id:
                violations.append(f"citation {citation_id} does not support selected department")
            if not document.source_url or document.verified_at is None:
                violations.append(f"citation {citation_id} is not verified official evidence")
            status = getattr(document, "status", None)
            if status is not None and getattr(status, "value", status) != "active":
                violations.append(f"citation {citation_id} comes from an inactive document")
            effective_date = getattr(document, "effective_date", None)
            if effective_date is not None and effective_date > date.today():
                violations.append(f"citation {citation_id} is not effective yet")
            expires_at = getattr(document, "expires_at", None)
            if expires_at is not None and expires_at < date.today():
                violations.append(f"citation {citation_id} has expired")
            verified_at = getattr(document, "verified_at", None)
            if verified_at is not None:
                normalized_verified_at = verified_at
                if normalized_verified_at.tzinfo is None:
                    normalized_verified_at = normalized_verified_at.replace(tzinfo=UTC)
                if normalized_verified_at > datetime.now(UTC):
                    violations.append(f"citation {citation_id} has a future verification time")
        return EvidenceClaimCheck(not violations, tuple(violations))


def evidence_for_prompt(retrieval: RetrievalResult) -> tuple[dict[str, Any], ...]:
    """Serialize exactly the retrieved evidence that is passed to the model."""

    rows: list[dict[str, Any]] = []
    for item in retrieval.evidence:
        chunk = item.chunk
        document = chunk.document
        rows.append(
            {
                "citation_id": chunk.id,
                "hospital_id": chunk.hospital_id,
                "department_id": chunk.department_id,
                "content": chunk.content,
                "section": getattr(chunk, "parent_section", None) or chunk.section,
                "document": document.title,
                "source_url": document.source_url,
                "verified_at": document.verified_at.isoformat() if document.verified_at else None,
                "retrieval_score": item.score,
            }
        )
    return tuple(rows)


__all__ = [
    "DepartmentRouteDraft",
    "DepartmentRouteDraftPort",
    "DepartmentRouteFactChecker",
    "DeterministicDepartmentDraft",
    "EvidenceClaimCheck",
    "evidence_for_prompt",
]

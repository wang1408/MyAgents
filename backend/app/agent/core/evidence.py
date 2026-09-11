"""Scoped evidence values.

Evidence is always associated with one hospital scope. The invariant is
enforced when an evidence set is built and again when a reducer applies it to
state, so a caller cannot accidentally join evidence from two hospitals.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import math
from typing import Any, Iterable, Mapping

from ._immutability import freeze, same_scope


@dataclass(frozen=True, slots=True)
class EvidenceItem:
    """One retrievable, citable piece of external knowledge."""

    evidence_id: str
    hospital_id: str | int
    content: str
    source: str = ""
    score: float = 0.0
    document_id: str | None = None
    department_id: str | int | None = None
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.evidence_id, str) or not self.evidence_id.strip():
            raise ValueError("evidence_id must not be empty")
        if self.hospital_id is None:
            raise ValueError("evidence item must have a hospital_id")
        if not isinstance(self.content, str) or not self.content.strip():
            raise ValueError("evidence content must not be empty")
        if not isinstance(self.score, (int, float)) or not math.isfinite(self.score):
            raise ValueError("evidence score must be a finite number")
        object.__setattr__(self, "metadata", freeze(self.metadata))

    @property
    def id(self) -> str:
        return self.evidence_id


@dataclass(frozen=True, slots=True)
class EvidenceSet:
    """An immutable retrieval result with one hospital scope."""

    hospital_id: str | int | None = None
    items: tuple[EvidenceItem, ...] = ()
    query: str = ""
    retrieval_id: str = ""

    def __post_init__(self) -> None:
        items = tuple(self.items)
        scope = self.hospital_id
        seen: set[str] = set()
        for item in items:
            if not isinstance(item, EvidenceItem):
                raise TypeError("EvidenceSet.items must contain EvidenceItem values")
            if scope is None:
                scope = item.hospital_id
            if not same_scope(scope, item.hospital_id):
                raise ValueError(
                    "EvidenceSet cannot contain evidence from different hospitals"
                )
            if item.evidence_id in seen:
                raise ValueError(f"duplicate evidence_id: {item.evidence_id}")
            seen.add(item.evidence_id)
        object.__setattr__(self, "hospital_id", scope)
        object.__setattr__(self, "items", items)
        if not isinstance(self.query, str):
            raise TypeError("query must be a string")
        if not isinstance(self.retrieval_id, str):
            raise TypeError("retrieval_id must be a string")

    @classmethod
    def empty(cls, hospital_id: str | int | None = None) -> EvidenceSet:
        return cls(hospital_id=hospital_id)

    def merge(self, other: EvidenceSet) -> EvidenceSet:
        """Merge in stable order while preserving the scope invariant."""

        if not isinstance(other, EvidenceSet):
            raise TypeError("other must be an EvidenceSet")
        if self.hospital_id is not None and other.hospital_id is not None:
            if not same_scope(self.hospital_id, other.hospital_id):
                raise ValueError(
                    "cannot merge evidence sets from different hospitals"
                )
        scope = self.hospital_id if self.hospital_id is not None else other.hospital_id
        existing = {item.evidence_id for item in self.items}
        items = self.items + tuple(
            item for item in other.items if item.evidence_id not in existing
        )
        return EvidenceSet(
            hospital_id=scope,
            items=items,
            query=other.query or self.query,
            retrieval_id=other.retrieval_id or self.retrieval_id,
        )

    def contains(self, evidence_id: str) -> bool:
        return any(item.evidence_id == evidence_id for item in self.items)

    def __iter__(self) -> Iterable[EvidenceItem]:
        return iter(self.items)

    def __len__(self) -> int:
        return len(self.items)

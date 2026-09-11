from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta

from .models import MemoryCandidate, MemoryKind


@dataclass(frozen=True, slots=True)
class MemoryPolicy:
    """Product policy, independent of the storage backend."""

    working_ttl_seconds: int = 3600
    episodic_ttl_days: int = 365
    semantic_ttl_days: int | None = None
    allow_sensitive_semantic: bool = False

    def can_persist(self, candidate: MemoryCandidate) -> bool:
        if candidate.kind is MemoryKind.WORKING:
            return True
        if candidate.kind is MemoryKind.SEMANTIC and candidate.sensitive:
            return self.allow_sensitive_semantic
        return True

    def expires_after(self, kind: MemoryKind):
        if kind is MemoryKind.WORKING:
            return timedelta(seconds=self.working_ttl_seconds)
        if kind is MemoryKind.EPISODIC:
            return timedelta(days=self.episodic_ttl_days)
        return timedelta(days=self.semantic_ttl_days) if self.semantic_ttl_days else None

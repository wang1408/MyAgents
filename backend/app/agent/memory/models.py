from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, Mapping
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field


class MemoryKind(StrEnum):
    WORKING = "working"
    EPISODIC = "episodic"
    SEMANTIC = "semantic"


class MemoryStatus(StrEnum):
    PROPOSED = "proposed"
    CONFIRMED = "confirmed"
    DISMISSED = "dismissed"
    EXPIRED = "expired"


class MemoryCandidate(BaseModel):
    """A fact the agent may remember; it is never durable by default."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(default_factory=lambda: str(uuid4()), min_length=1, max_length=80)
    user_id: int
    kind: MemoryKind
    key: str = Field(min_length=1, max_length=100)
    value: str = Field(min_length=1, max_length=2000)
    reason: str = Field(min_length=1, max_length=300)
    source_turn_id: str = Field(min_length=1, max_length=100)
    sensitive: bool = True
    status: MemoryStatus = MemoryStatus.PROPOSED
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class MemoryRecord(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    user_id: int
    kind: MemoryKind
    key: str
    value: str
    source_turn_id: str
    created_at: datetime
    expires_at: datetime | None = None
    metadata: Mapping[str, Any] = {}

    def active(self, now: datetime | None = None) -> bool:
        current = now or datetime.now(UTC)
        return self.expires_at is None or self.expires_at > current

"""Memory lifecycle service.

Working context is session/run scoped, episodic memory stores confirmed
encounters, and semantic memory stores confirmed stable preferences/facts.
Long-lived sensitive facts require an explicit confirmation call.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Mapping

from app.agent.core import AgentState, Task
from app.core.security import ProfileCipher
from app.business.models.agent_memory import AgentMemory
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import MemoryCandidate, MemoryKind, MemoryRecord, MemoryStatus
from .policy import MemoryPolicy


class MemoryService:
    def __init__(self, *, policy: MemoryPolicy | None = None) -> None:
        self.policy = policy or MemoryPolicy()

    def propose(
        self,
        *,
        user_id: int,
        kind: MemoryKind,
        key: str,
        value: str,
        reason: str,
        source_turn_id: str,
        sensitive: bool = True,
    ) -> MemoryCandidate:
        return MemoryCandidate(
            user_id=user_id,
            kind=kind,
            key=key,
            value=value,
            reason=reason,
            source_turn_id=source_turn_id,
            sensitive=sensitive,
        )

    def confirm(self, candidate: MemoryCandidate) -> MemoryRecord | None:
        if candidate.status is not MemoryStatus.PROPOSED:
            raise ValueError("only proposed memory can be confirmed")
        if not self.policy.can_persist(candidate):
            return None
        created = datetime.now(UTC)
        expires = created + self.policy.expires_after(candidate.kind) if self.policy.expires_after(candidate.kind) else None
        return MemoryRecord(
            id=candidate.id,
            user_id=candidate.user_id,
            kind=candidate.kind,
            key=candidate.key,
            value=candidate.value,
            source_turn_id=candidate.source_turn_id,
            created_at=created,
            expires_at=expires,
            metadata={"confirmed": True, "sensitive": candidate.sensitive},
        )

    def read_records(
        self,
        records: list[MemoryRecord],
        *,
        user_id: int,
        kinds: set[MemoryKind] | None = None,
        limit: int = 20,
    ) -> tuple[MemoryRecord, ...]:
        now = datetime.now(UTC)
        selected = [
            item for item in records
            if item.user_id == user_id
            and item.active(now)
            and (kinds is None or item.kind in kinds)
        ]
        return tuple(sorted(selected, key=lambda item: item.created_at, reverse=True)[:limit])

    def read(self, task: Task, state: AgentState) -> Mapping[str, Any]:
        del state
        records = self._records_for_user(task.user_id)
        return {
            "episodic": [item.model_dump(mode="json") for item in self.read_records(records, user_id=int(task.user_id or 0), kinds={MemoryKind.EPISODIC}, limit=5)],
            "semantic": [item.model_dump(mode="json") for item in self.read_records(records, user_id=int(task.user_id or 0), kinds={MemoryKind.SEMANTIC}, limit=10)],
        }

    def write(self, task: Task, state: AgentState) -> None:
        # Runtime integration must call confirm() with a user-approved
        # candidate before storage. This method is intentionally a no-op for
        # automatic end-of-run writes so a model cannot create durable memory.
        del task, state

    def _records_for_user(self, user_id: int | str | None) -> list[MemoryRecord]:
        del user_id
        return []


class InMemoryMemoryService(MemoryService):
    def __init__(self, *, policy: MemoryPolicy | None = None) -> None:
        super().__init__(policy=policy)
        self._records: dict[str, MemoryRecord] = {}
        self._candidates: dict[str, MemoryCandidate] = {}

    def save_candidate(self, candidate: MemoryCandidate) -> MemoryCandidate:
        self._candidates[candidate.id] = candidate
        return candidate

    def dismiss(self, candidate_id: str, *, user_id: int | None = None) -> None:
        candidate = self._candidates.get(candidate_id)
        if candidate is None or (user_id is not None and candidate.user_id != user_id):
            raise KeyError(candidate_id)
        self._candidates[candidate_id] = candidate.model_copy(update={"status": MemoryStatus.DISMISSED})

    def confirm_by_id(self, candidate_id: str, *, user_id: int | None = None) -> MemoryRecord | None:
        candidate = self._candidates.get(candidate_id)
        if candidate is None:
            raise KeyError(candidate_id)
        if user_id is not None and candidate.user_id != user_id:
            raise KeyError(candidate_id)
        record = self.confirm(candidate)
        if record is not None:
            self._records[record.id] = record
            self._candidates[candidate_id] = candidate.model_copy(update={"status": MemoryStatus.CONFIRMED})
        return record

    def pending(self, user_id: int) -> tuple[MemoryCandidate, ...]:
        return tuple(item for item in self._candidates.values() if item.user_id == user_id and item.status is MemoryStatus.PROPOSED)

    def _records_for_user(self, user_id: int | str | None) -> list[MemoryRecord]:
        return list(self._records.values())


class SqlAlchemyMemoryService(MemoryService):
    """Production adapter: values are encrypted at rest and user scoped."""

    def __init__(self, session: Session, cipher: ProfileCipher, *, policy: MemoryPolicy | None = None) -> None:
        super().__init__(policy=policy)
        self.session = session
        self.cipher = cipher

    def save_candidate(self, candidate: MemoryCandidate) -> MemoryCandidate:
        self.session.add(AgentMemory(
            id=candidate.id,
            user_id=candidate.user_id,
            kind=candidate.kind.value,
            key=candidate.key,
            value_ciphertext=self.cipher.encrypt(candidate.value) or "",
            reason=candidate.reason,
            source_turn_id=candidate.source_turn_id,
            sensitive=candidate.sensitive,
            status=candidate.status.value,
            created_at=candidate.created_at,
        ))
        self.session.flush()
        return candidate

    def pending(self, user_id: int) -> tuple[MemoryCandidate, ...]:
        rows = self.session.scalars(
            select(AgentMemory).where(AgentMemory.user_id == user_id, AgentMemory.status == MemoryStatus.PROPOSED.value)
        )
        return tuple(self._candidate(row) for row in rows)

    def confirm_by_id(self, candidate_id: str, *, user_id: int | None = None) -> MemoryRecord | None:
        row = self.session.get(AgentMemory, candidate_id)
        if row is None or (user_id is not None and row.user_id != user_id):
            raise KeyError(candidate_id)
        candidate = self._candidate(row)
        record = self.confirm(candidate)
        row.status = MemoryStatus.CONFIRMED.value if record is not None else MemoryStatus.DISMISSED.value
        if record is not None:
            row.expires_at = record.expires_at
        self.session.flush()
        return record

    def dismiss(self, candidate_id: str, *, user_id: int | None = None) -> None:
        row = self.session.get(AgentMemory, candidate_id)
        if row is None or (user_id is not None and row.user_id != user_id):
            raise KeyError(candidate_id)
        if row.status != MemoryStatus.PROPOSED.value:
            raise ValueError("only proposed memory can be dismissed")
        row.status = MemoryStatus.DISMISSED.value
        self.session.flush()

    def read(self, task: Task, state: AgentState) -> Mapping[str, Any]:
        del state
        records = self._records_for_user(task.user_id)
        user_id = int(task.user_id or 0)
        return {
            "episodic": [item.model_dump(mode="json") for item in self.read_records(records, user_id=user_id, kinds={MemoryKind.EPISODIC}, limit=5)],
            "semantic": [item.model_dump(mode="json") for item in self.read_records(records, user_id=user_id, kinds={MemoryKind.SEMANTIC}, limit=10)],
        }

    def _records_for_user(self, user_id: int | str | None) -> list[MemoryRecord]:
        if user_id is None:
            return []
        rows = self.session.scalars(
            select(AgentMemory).where(
                AgentMemory.user_id == int(user_id),
                AgentMemory.status == MemoryStatus.CONFIRMED.value,
            )
        )
        return tuple(self._record(row) for row in rows)

    def _candidate(self, row: AgentMemory) -> MemoryCandidate:
        return MemoryCandidate(
            id=row.id,
            user_id=row.user_id,
            kind=MemoryKind(row.kind),
            key=row.key,
            value=self.cipher.decrypt(row.value_ciphertext) or "",
            reason=row.reason,
            source_turn_id=row.source_turn_id,
            sensitive=row.sensitive,
            status=MemoryStatus(row.status),
            created_at=row.created_at,
        )

    def _record(self, row: AgentMemory) -> MemoryRecord:
        return MemoryRecord(
            id=row.id,
            user_id=row.user_id,
            kind=MemoryKind(row.kind),
            key=row.key,
            value=self.cipher.decrypt(row.value_ciphertext) or "",
            source_turn_id=row.source_turn_id,
            created_at=row.created_at,
            expires_at=row.expires_at,
            metadata={"sensitive": row.sensitive},
        )


__all__ = ["InMemoryMemoryService", "MemoryService", "SqlAlchemyMemoryService"]

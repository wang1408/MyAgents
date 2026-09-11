from __future__ import annotations

from app.agent.memory import InMemoryMemoryService, MemoryKind
from app.agent.memory.policy import MemoryPolicy


def test_sensitive_semantic_memory_requires_policy_opt_in_and_confirmation():
    service = InMemoryMemoryService()
    candidate = service.save_candidate(service.propose(
        user_id=1,
        kind=MemoryKind.SEMANTIC,
        key="allergy",
        value="青霉素",
        reason="用户明确提及",
        source_turn_id="turn-1",
    ))

    assert service.confirm_by_id(candidate.id) is None
    assert service.pending(1)

    allowed = InMemoryMemoryService(policy=MemoryPolicy(allow_sensitive_semantic=True))
    second = allowed.save_candidate(allowed.propose(
        user_id=1,
        kind=MemoryKind.SEMANTIC,
        key="allergy",
        value="青霉素",
        reason="用户明确提及",
        source_turn_id="turn-1",
    ))
    record = allowed.confirm_by_id(second.id)
    assert record is not None
    assert record.kind is MemoryKind.SEMANTIC


def test_episodic_memory_is_user_scoped_and_readable_only_after_confirmation():
    service = InMemoryMemoryService()
    candidate = service.save_candidate(service.propose(
        user_id=3,
        kind=MemoryKind.EPISODIC,
        key="visit_summary",
        value="用户确认了预问诊摘要",
        reason="本次会话结束",
        source_turn_id="turn-2",
        sensitive=False,
    ))
    service.confirm_by_id(candidate.id)
    records = service.read_records(list(service._records.values()), user_id=3)
    other = service.read_records(list(service._records.values()), user_id=4)
    assert len(records) == 1
    assert other == ()

from __future__ import annotations

from app.agent.memory import MemoryKind


def test_memory_candidate_requires_explicit_user_confirmation(client, auth_headers):
    service = client.app.state.memory_service
    candidate = service.save_candidate(service.propose(
        user_id=1,
        kind=MemoryKind.EPISODIC,
        key="visit_summary",
        value="用户确认过的摘要",
        reason="后续就诊可复用",
        source_turn_id="turn-1",
        sensitive=True,
    ))

    pending = client.get("/api/v1/memory/candidates", headers=auth_headers)
    assert pending.status_code == 200
    assert pending.json()[0]["id"] == candidate.id

    confirmed = client.post(
        f"/api/v1/memory/candidates/{candidate.id}/confirm",
        headers=auth_headers,
    )
    assert confirmed.status_code == 200
    assert confirmed.json() == {"id": candidate.id, "status": "confirmed", "persisted": True}


def test_memory_candidate_is_user_scoped(client, auth_headers):
    service = client.app.state.memory_service
    candidate = service.save_candidate(service.propose(
        user_id=999,
        kind=MemoryKind.EPISODIC,
        key="private",
        value="other user",
        reason="test",
        source_turn_id="turn-2",
    ))
    response = client.post(
        f"/api/v1/memory/candidates/{candidate.id}/confirm",
        headers=auth_headers,
    )
    assert response.status_code == 404

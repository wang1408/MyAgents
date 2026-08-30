from uuid import uuid4

import pytest

from app.business.services.session_store import SessionStore, SessionStoreUnavailable


def test_redis_session_round_trip_and_ttl() -> None:
    store = SessionStore("redis://127.0.0.1:6379/0", 60)
    key = f"mediguide:test:{uuid4()}"
    available = False
    try:
        try:
            store.ensure_available()
        except SessionStoreUnavailable:
            pytest.skip("Redis is not available for the external-store contract test")
        available = True
        store.set(key, {"status": "collecting", "messages": [{"content": "胃痛"}]})

        assert store.get(key) == {"status": "collecting", "messages": [{"content": "胃痛"}]}
        assert store.client.ttl(key) > 0
    finally:
        if available:
            store.delete(key)

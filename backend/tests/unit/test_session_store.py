from uuid import uuid4

from app.services.session_store import SessionStore


def test_redis_session_round_trip_and_ttl() -> None:
    store = SessionStore("redis://127.0.0.1:6379/0", 60)
    key = f"mediguide:test:{uuid4()}"
    try:
        store.ensure_available()
        store.set(key, {"status": "collecting", "messages": [{"content": "胃痛"}]})

        assert store.get(key) == {"status": "collecting", "messages": [{"content": "胃痛"}]}
        assert store.client.ttl(key) > 0
    finally:
        store.delete(key)

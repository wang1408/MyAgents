"""Redis-only storage for short-lived, sensitive workflow sessions."""

from __future__ import annotations

import json
from typing import Any


class SessionStoreUnavailable(RuntimeError):
    """Raised when Redis cannot safely hold a temporary conversation."""


class SessionStore:
    """One Redis key owns one TTL-bound workflow session.

    No SQL, file, or process-memory fallback is used. A fallback hides broken
    Redis configuration and creates state loss whenever Uvicorn reloads.
    """

    namespace = "mediguide:session:v1"

    def __init__(self, redis_url: str, ttl_seconds: int) -> None:
        if ttl_seconds <= 0:
            raise ValueError("session TTL must be positive")
        # 延迟导入：依赖安装错误时给出明确的 Redis 配置错误，而不是让应用
        # 在导入阶段直接崩溃或悄悄降级为本地缓存。
        try:
            from redis import Redis
            from redis.exceptions import RedisError
        except (ImportError, SyntaxError) as exc:
            raise SessionStoreUnavailable(
                "Redis Python 客户端不可用，请安装 redis>=5,<7"
            ) from exc
        try:
            self.client = Redis.from_url(redis_url, decode_responses=True)
        except (RedisError, ValueError) as exc:
            raise SessionStoreUnavailable("Redis 连接地址无效") from exc
        self._redis_error = RedisError
        self.ttl_seconds = ttl_seconds

    def ensure_available(self) -> None:
        try:
            self.client.ping()
        except self._redis_error as exc:
            raise SessionStoreUnavailable("Redis 不可用，无法创建临时会话") from exc

    def get(self, key: str) -> dict[str, Any] | None:
        try:
            raw = self.client.get(key)
        except self._redis_error as exc:
            raise SessionStoreUnavailable("Redis 读取失败") from exc
        if raw is None:
            return None
        try:
            return json.loads(raw)
        except json.JSONDecodeError as exc:
            self.delete(key)
            raise SessionStoreUnavailable("临时会话数据无效") from exc

    def set(self, key: str, value: dict[str, Any]) -> None:
        try:
            self.client.set(key, json.dumps(value, ensure_ascii=False), ex=self.ttl_seconds)
        except (self._redis_error, TypeError, ValueError) as exc:
            raise SessionStoreUnavailable("Redis 写入失败") from exc

    def delete(self, key: str) -> None:
        try:
            self.client.delete(key)
        except self._redis_error as exc:
            raise SessionStoreUnavailable("Redis 删除失败") from exc

    @classmethod
    def consultation_key(cls, user_id: int, consultation_id: int) -> str:
        return f"{cls.namespace}:pre-consultation:{user_id}:{consultation_id}"

    @classmethod
    def report_key(cls, user_id: int, report_id: int) -> str:
        return f"{cls.namespace}:report:{user_id}:{report_id}"


class InMemorySessionStore:
    """Deterministic test-only replacement for Redis-backed session storage.

    It is instantiated exclusively by ``Settings.environment == 'test'``;
    production retains the fail-closed Redis implementation above.
    """

    namespace = SessionStore.namespace

    def __init__(self, ttl_seconds: int) -> None:
        if ttl_seconds <= 0:
            raise ValueError("session TTL must be positive")
        self.ttl_seconds = ttl_seconds
        self._values: dict[str, dict[str, Any]] = {}
        # Existing tests inspect the Redis client's TTL surface. The test
        # store intentionally exposes the same minimal method.
        self.client = self

    def ensure_available(self) -> None:
        return None

    def ttl(self, key: str) -> int:
        return self.ttl_seconds if key in self._values else -2

    def get(self, key: str) -> dict[str, Any] | None:
        value = self._values.get(key)
        return json.loads(json.dumps(value)) if value is not None else None

    def set(self, key: str, value: dict[str, Any]) -> None:
        self._values[key] = json.loads(json.dumps(value))

    def delete(self, key: str) -> None:
        self._values.pop(key, None)

    @classmethod
    def consultation_key(cls, user_id: int, consultation_id: int) -> str:
        return SessionStore.consultation_key(user_id, consultation_id)

    @classmethod
    def report_key(cls, user_id: int, report_id: int) -> str:
        return SessionStore.report_key(user_id, report_id)

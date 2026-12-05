import json
from typing import Any, Protocol


class CartStore(Protocol):
    def get_cart(self, user_id: str) -> dict[str, Any] | None: ...
    def save_cart(self, user_id: str, data: dict[str, Any], ttl_seconds: int) -> None: ...
    def delete_cart(self, user_id: str) -> None: ...
    def ping(self) -> bool: ...


class InMemoryCartStore:
    """In-memory CartStore implementation for isolated unit tests."""

    def __init__(self) -> None:
        self._store: dict[str, str] = {}

    def get_cart(self, user_id: str) -> dict[str, Any] | None:
        raw = self._store.get(f"cart:{user_id}")
        return json.loads(raw) if raw else None

    def save_cart(self, user_id: str, data: dict[str, Any], ttl_seconds: int) -> None:
        self._store[f"cart:{user_id}"] = json.dumps(data)

    def delete_cart(self, user_id: str) -> None:
        self._store.pop(f"cart:{user_id}", None)

    def ping(self) -> bool:
        return True


class RedisCartStore:
    """Redis-backed CartStore adapter."""

    def __init__(self, redis_url: str) -> None:
        self.redis_url = redis_url
        self._client: Any = None

    def _get_client(self) -> Any:
        if self._client is None:
            import redis  # type: ignore[import-not-found]

            self._client = redis.Redis.from_url(
                self.redis_url,
                decode_responses=True,
                socket_connect_timeout=2,
                socket_timeout=2,
            )
        return self._client

    def get_cart(self, user_id: str) -> dict[str, Any] | None:
        raw = self._get_client().get(f"cart:{user_id}")
        return json.loads(raw) if raw else None

    def save_cart(self, user_id: str, data: dict[str, Any], ttl_seconds: int) -> None:
        self._get_client().setex(f"cart:{user_id}", ttl_seconds, json.dumps(data))

    def delete_cart(self, user_id: str) -> None:
        self._get_client().delete(f"cart:{user_id}")

    def ping(self) -> bool:
        try:
            return bool(self._get_client().ping())
        except Exception:
            return False

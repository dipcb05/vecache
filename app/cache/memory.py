import time
from typing import Any

from app.cache.base import ExactCacheStore


class MemoryExactCacheStore(ExactCacheStore):
    name = "memory"

    def __init__(self) -> None:
        self.values: dict[tuple[str, str], tuple[float, dict[str, Any]]] = {}

    async def get(self, namespace: str, cache_hash: str) -> dict[str, Any] | None:
        key = (namespace, cache_hash)
        item = self.values.get(key)
        if not item:
            return None
        expires_at, value = item
        if expires_at <= time.time():
            self.values.pop(key, None)
            return None
        return value

    async def set(
        self, namespace: str, cache_hash: str, value: dict[str, Any], ttl_seconds: int
    ) -> None:
        self.values[(namespace, cache_hash)] = (time.time() + ttl_seconds, value)

    async def invalidate(self, namespace: str, key_prefix: str | None = None) -> int:
        selected = [
            key
            for key in self.values
            if key[0] == namespace and (key_prefix is None or key[1].startswith(key_prefix))
        ]
        for key in selected:
            self.values.pop(key, None)
        return len(selected)

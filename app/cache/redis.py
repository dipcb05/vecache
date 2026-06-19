from typing import Any

from app.cache.base import ExactCacheStore
from app.redis_cache import RedisCache


class RedisExactCacheStore(ExactCacheStore):
    name = "redis"

    def __init__(self, redis_cache: RedisCache) -> None:
        self.redis_cache = redis_cache

    async def get(self, namespace: str, cache_hash: str) -> dict[str, Any] | None:
        return await self.redis_cache.get(namespace, cache_hash)

    async def set(
        self, namespace: str, cache_hash: str, value: dict[str, Any], ttl_seconds: int
    ) -> None:
        await self.redis_cache.set(namespace, cache_hash, value)

    async def invalidate(self, namespace: str, key_prefix: str | None = None) -> int:
        return await self.redis_cache.invalidate(namespace, key_prefix)

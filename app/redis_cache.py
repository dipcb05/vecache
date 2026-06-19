import json
from typing import Any

from redis.asyncio import Redis


class RedisCache:
    def __init__(self, redis: Redis, ttl_seconds: int, scan_count: int) -> None:
        self.redis = redis
        self.ttl_seconds = ttl_seconds
        self.scan_count = scan_count

    @staticmethod
    def response_key(namespace: str, cache_hash: str) -> str:
        return f"cache:{namespace}:response:{cache_hash}"

    @staticmethod
    def index_key(namespace: str) -> str:
        return f"cache:{namespace}:keys"

    async def get(self, namespace: str, cache_hash: str) -> dict[str, Any] | None:
        value = await self.redis.get(self.response_key(namespace, cache_hash))
        return json.loads(value) if value else None

    async def set(self, namespace: str, cache_hash: str, value: dict[str, Any]) -> None:
        key = self.response_key(namespace, cache_hash)
        pipe = self.redis.pipeline()
        pipe.setex(key, self.ttl_seconds, json.dumps(value, separators=(",", ":"), ensure_ascii=False))
        pipe.sadd(self.index_key(namespace), cache_hash)
        await pipe.execute()

    async def invalidate(self, namespace: str, key_prefix: str | None = None) -> int:
        hashes = await self.redis.smembers(self.index_key(namespace))
        selected = [
            item.decode()
            for item in hashes
            if key_prefix is None or item.decode().startswith(key_prefix)
        ]
        if not selected:
            return 0

        keys = [self.response_key(namespace, cache_hash) for cache_hash in selected]
        pipe = self.redis.pipeline()
        pipe.delete(*keys)
        pipe.srem(self.index_key(namespace), *selected)
        result = await pipe.execute()
        return int(result[0] or 0)


from typing import Any

from app.background.base import BackgroundDispatcher
from app.cache.base import ExactCacheStore


class ChainedExactCacheStore(ExactCacheStore):
    name = "chain"

    def __init__(
        self,
        stores: list[ExactCacheStore],
        ttl_seconds: int,
        dispatcher: BackgroundDispatcher,
        write_mode: str = "background",
    ) -> None:
        if not stores:
            raise ValueError("At least one exact cache store is required")
        self.stores = stores
        self.ttl_seconds = ttl_seconds
        self.dispatcher = dispatcher
        self.write_mode = write_mode

    async def get(self, namespace: str, cache_hash: str) -> dict[str, Any] | None:
        for index, store in enumerate(self.stores):
            value = await store.get(namespace, cache_hash)
            if value is None:
                continue
            await self._hydrate_previous(index, namespace, cache_hash, value)
            return value
        return None

    async def set(
        self, namespace: str, cache_hash: str, value: dict[str, Any], ttl_seconds: int | None = None
    ) -> None:
        ttl = ttl_seconds or self.ttl_seconds
        await self.stores[0].set(namespace, cache_hash, value, ttl)
        await self._write_later_stores(namespace, cache_hash, value, ttl)

    async def invalidate(self, namespace: str, key_prefix: str | None = None) -> int:
        counts = await self.dispatcher.gather(
            store.invalidate(namespace, key_prefix) for store in self.stores
        )
        return sum(count for count in counts if isinstance(count, int))

    async def _hydrate_previous(
        self, hit_index: int, namespace: str, cache_hash: str, value: dict[str, Any]
    ) -> None:
        if hit_index == 0:
            return
        await self.dispatcher.gather(
            store.set(namespace, cache_hash, value, self.ttl_seconds)
            for store in self.stores[:hit_index]
        )

    async def _write_later_stores(
        self, namespace: str, cache_hash: str, value: dict[str, Any], ttl_seconds: int
    ) -> None:
        later_writes = [
            store.set(namespace, cache_hash, value, ttl_seconds) for store in self.stores[1:]
        ]
        if self.write_mode == "sync":
            await self.dispatcher.gather(later_writes)
            return
        await self.dispatcher.enqueue_many(later_writes)

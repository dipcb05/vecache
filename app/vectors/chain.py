from typing import Any

from app.background.base import BackgroundDispatcher
from app.vectors.base import SemanticVectorStore


class ChainedVectorStore(SemanticVectorStore):
    name = "chain"

    def __init__(
        self,
        stores: list[SemanticVectorStore],
        ttl_seconds: int,
        dispatcher: BackgroundDispatcher,
        write_mode: str = "background",
    ) -> None:
        if not stores:
            raise ValueError("At least one vector store is required")
        self.stores = stores
        self.ttl_seconds = ttl_seconds
        self.dispatcher = dispatcher
        self.write_mode = write_mode

    async def initialize(self) -> None:
        await self.dispatcher.gather(store.initialize() for store in self.stores)

    async def upsert(
        self,
        namespace: str,
        cache_hash: str,
        prompt: str,
        request_json: dict[str, Any],
        response_json: dict[str, Any],
        embedding: list[float],
        ttl_seconds: int,
        estimated_tokens: int,
    ) -> None:
        await self.stores[0].upsert(
            namespace,
            cache_hash,
            prompt,
            request_json,
            response_json,
            embedding,
            ttl_seconds,
            estimated_tokens,
        )
        writes = [
            store.upsert(
                namespace,
                cache_hash,
                prompt,
                request_json,
                response_json,
                embedding,
                ttl_seconds,
                estimated_tokens,
            )
            for store in self.stores[1:]
        ]
        if self.write_mode == "sync":
            await self.dispatcher.gather(writes)
            return
        await self.dispatcher.enqueue_many(writes)

    async def search(
        self, namespace: str, embedding: list[float], threshold: float, limit: int = 1
    ) -> dict[str, Any] | None:
        for index, store in enumerate(self.stores):
            value = await store.search(namespace, embedding, threshold, limit)
            if value is None:
                continue
            await self._hydrate_previous(index, namespace, embedding, value)
            return value
        return None

    async def invalidate(self, namespace: str, key_prefix: str | None = None) -> int:
        counts = await self.dispatcher.gather(
            store.invalidate(namespace, key_prefix) for store in self.stores
        )
        return sum(count for count in counts if isinstance(count, int))

    async def _hydrate_previous(
        self, hit_index: int, namespace: str, embedding: list[float], value: dict[str, Any]
    ) -> None:
        if hit_index == 0:
            return
        writes = [
            store.upsert(
                namespace=namespace,
                cache_hash=value["cache_hash"],
                prompt=value["prompt"],
                request_json={},
                response_json=value["response_json"],
                embedding=embedding,
                ttl_seconds=self.ttl_seconds,
                estimated_tokens=int(value["estimated_tokens"]),
            )
            for store in self.stores[:hit_index]
        ]
        await self.dispatcher.gather(writes)

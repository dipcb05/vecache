from abc import ABC, abstractmethod
from typing import Any


class SemanticVectorStore(ABC):
    name: str

    @abstractmethod
    async def initialize(self) -> None:
        raise NotImplementedError

    @abstractmethod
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
        raise NotImplementedError

    @abstractmethod
    async def search(
        self, namespace: str, embedding: list[float], threshold: float, limit: int = 1
    ) -> dict[str, Any] | None:
        raise NotImplementedError

    @abstractmethod
    async def invalidate(self, namespace: str, key_prefix: str | None = None) -> int:
        raise NotImplementedError

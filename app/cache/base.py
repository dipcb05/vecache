from abc import ABC, abstractmethod
from typing import Any


class ExactCacheStore(ABC):
    name: str

    @abstractmethod
    async def get(self, namespace: str, cache_hash: str) -> dict[str, Any] | None:
        raise NotImplementedError

    @abstractmethod
    async def set(
        self, namespace: str, cache_hash: str, value: dict[str, Any], ttl_seconds: int
    ) -> None:
        raise NotImplementedError

    @abstractmethod
    async def invalidate(self, namespace: str, key_prefix: str | None = None) -> int:
        raise NotImplementedError

from abc import ABC, abstractmethod
from typing import Any

from app.schemas import CacheRequest


class LLMProvider(ABC):
    """Adapter interface for upstream LLM providers."""

    name: str = "base"

    @abstractmethod
    async def normalize_request(
        self, namespace: str, path: str, payload: dict[str, Any], headers: dict[str, str]
    ) -> CacheRequest:
        raise NotImplementedError

    @abstractmethod
    async def complete(self, path: str, payload: dict[str, Any], headers: dict[str, str]) -> dict[str, Any]:
        raise NotImplementedError

import time
from typing import Any

from app.vectors.base import SemanticVectorStore


class MemoryVectorStore(SemanticVectorStore):
    name = "memory"

    def __init__(self) -> None:
        self.entries: list[dict[str, Any]] = []

    async def initialize(self) -> None:
        return None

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
        await self._delete_expired()
        self.entries = [
            entry
            for entry in self.entries
            if not (entry["namespace"] == namespace and entry["cache_hash"] == cache_hash)
        ]
        self.entries.append(
            {
                "namespace": namespace,
                "cache_hash": cache_hash,
                "prompt": prompt,
                "request_json": request_json,
                "response_json": response_json,
                "embedding": embedding,
                "estimated_tokens": estimated_tokens,
                "expires_at": time.time() + ttl_seconds,
            }
        )

    async def search(
        self, namespace: str, embedding: list[float], threshold: float, limit: int = 1
    ) -> dict[str, Any] | None:
        await self._delete_expired()
        matches = []
        for entry in self.entries:
            if entry["namespace"] != namespace:
                continue
            similarity = _cosine_similarity(embedding, entry["embedding"])
            if similarity >= threshold:
                matches.append((similarity, entry))
        if not matches:
            return None
        similarity, entry = max(matches, key=lambda item: item[0])
        return {
            "cache_hash": entry["cache_hash"],
            "prompt": entry["prompt"],
            "response_json": entry["response_json"],
            "estimated_tokens": entry["estimated_tokens"],
            "similarity": similarity,
        }

    async def invalidate(self, namespace: str, key_prefix: str | None = None) -> int:
        before = len(self.entries)
        self.entries = [
            entry
            for entry in self.entries
            if entry["namespace"] != namespace
            or (key_prefix is not None and not entry["cache_hash"].startswith(key_prefix))
        ]
        return before - len(self.entries)

    async def _delete_expired(self) -> None:
        now = time.time()
        self.entries = [entry for entry in self.entries if entry["expires_at"] > now]


def _cosine_similarity(left: list[float], right: list[float]) -> float:
    dot = sum(a * b for a, b in zip(left, right))
    left_norm = sum(item * item for item in left) ** 0.5
    right_norm = sum(item * item for item in right) ** 0.5
    if left_norm == 0 or right_norm == 0:
        return 0.0
    return dot / (left_norm * right_norm)

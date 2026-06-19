import time
from typing import Any

from app.schemas import CacheStats, LatencyStats, TopMissedQuery
from app.stats import percentile


class InMemoryRedisCache:
    def __init__(self, ttl_seconds: int) -> None:
        self.ttl_seconds = ttl_seconds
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

    async def set(self, namespace: str, cache_hash: str, value: dict[str, Any]) -> None:
        self.values[(namespace, cache_hash)] = (time.time() + self.ttl_seconds, value)

    async def invalidate(self, namespace: str, key_prefix: str | None = None) -> int:
        selected = [
            key
            for key in self.values
            if key[0] == namespace and (key_prefix is None or key[1].startswith(key_prefix))
        ]
        for key in selected:
            self.values.pop(key, None)
        return len(selected)


class InMemoryStatsStore:
    def __init__(self, max_latencies: int, top_misses_limit: int) -> None:
        self.max_latencies = max_latencies
        self.top_misses_limit = top_misses_limit
        self.counters: dict[str, dict[str, int]] = {}
        self.latencies: dict[str, list[float]] = {}
        self.top_misses: dict[str, dict[str, int]] = {}

    async def record(
        self,
        namespace: str,
        outcome: str,
        latency_ms: float,
        estimated_token_savings: int = 0,
        missed_query: str | None = None,
    ) -> None:
        counters = self.counters.setdefault(namespace, {})
        counters["requests"] = counters.get("requests", 0) + 1
        counters[outcome] = counters.get(outcome, 0) + 1
        counters["estimated_token_savings"] = (
            counters.get("estimated_token_savings", 0) + estimated_token_savings
        )

        latencies = self.latencies.setdefault(namespace, [])
        latencies.append(latency_ms)
        del latencies[: max(0, len(latencies) - self.max_latencies)]

        if missed_query:
            misses = self.top_misses.setdefault(namespace, {})
            query = missed_query[:500]
            misses[query] = misses.get(query, 0) + 1

    async def snapshot(self, namespace: str) -> CacheStats:
        counters = self.counters.get(namespace, {})
        requests = counters.get("requests", 0)
        hits = counters.get("exact_hits", 0) + counters.get("semantic_hits", 0)
        latencies = self.latencies.get(namespace, [])
        top_misses = sorted(
            self.top_misses.get(namespace, {}).items(),
            key=lambda item: item[1],
            reverse=True,
        )[: self.top_misses_limit]

        return CacheStats(
            requests=requests,
            exact_hits=counters.get("exact_hits", 0),
            semantic_hits=counters.get("semantic_hits", 0),
            misses=counters.get("misses", 0),
            hit_rate=round(hits / requests, 4) if requests else 0.0,
            estimated_token_savings=counters.get("estimated_token_savings", 0),
            latency_ms=LatencyStats(
                p50=percentile(latencies, 50),
                p95=percentile(latencies, 95),
                p99=percentile(latencies, 99),
            ),
            top_missed_queries=[
                TopMissedQuery(query=query, count=count) for query, count in top_misses
            ],
        )


class InMemoryVectorStore:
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

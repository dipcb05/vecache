import time
from typing import Any
from uuid import uuid4

from redis.asyncio import Redis

from app.schemas import CacheStats, LatencyStats, TopMissedQuery


class StatsStore:
    def __init__(self, redis: Redis, max_latencies: int, top_misses_limit: int) -> None:
        self.redis = redis
        self.max_latencies = max_latencies
        self.top_misses_limit = top_misses_limit

    async def record(
        self,
        namespace: str,
        outcome: str,
        latency_ms: float,
        estimated_token_savings: int = 0,
        missed_query: str | None = None,
    ) -> None:
        pipe = self.redis.pipeline()
        prefix = f"stats:{namespace}"
        pipe.hincrby(prefix, "requests", 1)
        pipe.hincrby(prefix, outcome, 1)
        if estimated_token_savings:
            pipe.hincrby(prefix, "estimated_token_savings", estimated_token_savings)

        lat_key = f"{prefix}:latencies"
        member = f"{time.time_ns()}:{uuid4().hex}"
        pipe.zadd(lat_key, {member: latency_ms})
        pipe.zremrangebyrank(lat_key, 0, -(self.max_latencies + 1))

        if missed_query:
            top_key = f"{prefix}:top_misses"
            pipe.zincrby(top_key, 1, missed_query[:500])

        await pipe.execute()

    async def snapshot(self, namespace: str) -> CacheStats:
        prefix = f"stats:{namespace}"
        raw = await self.redis.hgetall(prefix)
        counters = {key.decode(): int(value) for key, value in raw.items()}
        requests = counters.get("requests", 0)
        hits = counters.get("exact_hits", 0) + counters.get("semantic_hits", 0)

        latencies = [
            float(score)
            for _, score in await self.redis.zrange(f"{prefix}:latencies", 0, -1, withscores=True)
        ]
        top_misses = await self.redis.zrevrange(
            f"{prefix}:top_misses", 0, self.top_misses_limit - 1, withscores=True
        )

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
                TopMissedQuery(query=query.decode(), count=int(score))
                for query, score in top_misses
            ],
        )


def percentile(values: list[float], pct: int) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round((pct / 100) * (len(ordered) - 1))))
    return round(ordered[index], 3)

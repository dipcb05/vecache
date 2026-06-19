from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class InvalidateResponse(BaseModel):
    namespace: str
    redis_deleted: int
    vector_deleted: int


class HealthResponse(BaseModel):
    status: str
    storage: str


class LatencyStats(BaseModel):
    p50: float
    p95: float
    p99: float


class TopMissedQuery(BaseModel):
    query: str
    count: int


class CacheStats(BaseModel):
    requests: int
    exact_hits: int
    semantic_hits: int
    misses: int
    hit_rate: float
    estimated_token_savings: int
    latency_ms: LatencyStats
    top_missed_queries: list[TopMissedQuery]


class CacheMetadata(BaseModel):
    namespace: str
    key: str
    prompt: str
    source: Literal["miss", "exact", "semantic"]
    similarity: float | None = None
    estimated_tokens: int = Field(default=0, ge=0)


class CacheRequest(BaseModel):
    namespace: str
    path: str
    payload: dict[str, Any]
    headers: dict[str, str]
    prompt: str


class CachedResponse(BaseModel):
    response: dict[str, Any]
    estimated_tokens: int = Field(default=0, ge=0)
    prompt: str


class SemanticCacheHit(BaseModel):
    model_config = ConfigDict(extra="ignore")

    cache_hash: str
    prompt: str
    response_json: dict[str, Any]
    estimated_tokens: int = Field(ge=0)
    similarity: float

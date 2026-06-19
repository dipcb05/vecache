from typing import Any

from pydantic import BaseModel, ConfigDict
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from app.background import BackgroundDispatcher, CeleryDispatcher, InlineDispatcher
from app.cache import ChainedExactCacheStore, ExactCacheStore, MemoryExactCacheStore, RedisExactCacheStore
from app.config import Settings
from app.core import ProxyService
from app.embeddings import EmbeddingProvider
from app.providers import LLMProvider, OpenAICompatibleProvider
from app.redis_cache import RedisCache
from app.stats import StatsStore
from app.vectors import ChainedVectorStore, MemoryVectorStore, PgVectorStore, SemanticVectorStore


class AppState(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    settings: Settings
    storage_mode: str
    dispatcher: BackgroundDispatcher
    redis: Redis | None
    exact_cache: ExactCacheStore
    pg_engine: AsyncEngine | None
    vector_store: SemanticVectorStore
    embeddings: EmbeddingProvider
    provider: LLMProvider
    stats: Any
    proxy: ProxyService


async def build_external_services(
    settings: Settings,
    dispatcher: BackgroundDispatcher,
) -> tuple[Redis, AsyncEngine, SemanticVectorStore, ExactCacheStore, StatsStore]:
    redis = Redis.from_url(settings.redis_url)
    try:
        await redis.ping()
        pg_engine = create_async_engine(sqlalchemy_async_dsn(settings.postgres_dsn), pool_size=10)
        try:
            exact_cache = build_exact_cache(settings, dispatcher, redis)
            vector_store = build_vector_store(settings, dispatcher, pg_engine)
            await vector_store.initialize()
        except Exception:
            await pg_engine.dispose()
            raise
        return (
            redis,
            pg_engine,
            vector_store,
            exact_cache,
            StatsStore(redis, settings.max_stats_latencies, settings.top_misses_limit),
        )
    except Exception:
        await redis.aclose()
        raise


def build_dispatcher(settings: Settings) -> BackgroundDispatcher:
    if settings.background_backend == "celery":
        return CeleryDispatcher(settings.cache_failure_mode)
    return InlineDispatcher(settings.cache_failure_mode)


def build_provider(settings: Settings) -> LLMProvider:
    if settings.llm_provider not in {"openai", "openai-compatible"}:
        raise ValueError(f"Unsupported LLM_PROVIDER: {settings.llm_provider}")
    return OpenAICompatibleProvider(
        str(settings.upstream_base_url),
        settings.upstream_api_key,
        settings.upstream_timeout_seconds,
    )


def build_exact_cache(
    settings: Settings, dispatcher: BackgroundDispatcher, redis: Redis
) -> ExactCacheStore:
    stores: list[ExactCacheStore] = []
    for name in csv(settings.exact_cache_stores):
        if name == "memory":
            stores.append(MemoryExactCacheStore())
        elif name == "redis":
            stores.append(
                RedisExactCacheStore(
                    RedisCache(redis, settings.cache_ttl_seconds, settings.redis_scan_count)
                )
            )
        else:
            raise ValueError(f"Unsupported exact cache store: {name}")
    return ChainedExactCacheStore(
        stores,
        settings.cache_ttl_seconds,
        dispatcher,
        settings.cache_write_mode,
    )


def build_vector_store(
    settings: Settings, dispatcher: BackgroundDispatcher, pg_engine: AsyncEngine
) -> SemanticVectorStore:
    stores: list[SemanticVectorStore] = []
    for name in csv(settings.vector_stores):
        if name == "memory":
            stores.append(MemoryVectorStore())
        elif name == "pgvector":
            stores.append(PgVectorStore(pg_engine, settings.embedding_dimension))
        else:
            raise ValueError(f"Unsupported vector store: {name}")
    return ChainedVectorStore(
        stores,
        settings.cache_ttl_seconds,
        dispatcher,
        settings.cache_write_mode,
    )


def csv(value: str) -> list[str]:
    return [item.strip().lower() for item in value.split(",") if item.strip()]


def sqlalchemy_async_dsn(dsn: str) -> str:
    if dsn.startswith("postgresql+asyncpg://"):
        return dsn
    if dsn.startswith("postgresql://"):
        return dsn.replace("postgresql://", "postgresql+asyncpg://", 1)
    return dsn


def is_production(settings: Settings) -> bool:
    return settings.environment.lower() in {"production", "prod"}

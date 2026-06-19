import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncEngine

from app.api import register_routes
from app.cache import ChainedExactCacheStore, MemoryExactCacheStore
from app.config import get_settings
from app.core import ProxyService
from app.dev_store import InMemoryStatsStore
from app.embeddings import build_lazy_embedding_provider
from app.helper import (
    AppState,
    build_dispatcher,
    build_external_services,
    build_provider,
    is_production,
)
from app.vectors import ChainedVectorStore, MemoryVectorStore


@asynccontextmanager
async def lifespan(application: FastAPI):
    settings = get_settings()
    redis: Redis | None = None
    pg_engine: AsyncEngine | None = None
    dispatcher = build_dispatcher(settings)
    storage_mode = "external"

    try:
        setup = build_external_services(settings, dispatcher)
        if is_production(settings):
            redis, pg_engine, vector_store, exact_cache, stats = await setup
        else:
            redis, pg_engine, vector_store, exact_cache, stats = await asyncio.wait_for(
                setup, timeout=settings.external_startup_timeout_seconds
            )
    except Exception:
        if is_production(settings):
            raise
        if redis is not None:
            await redis.aclose()
        if pg_engine is not None:
            await pg_engine.dispose()
        redis = None
        pg_engine = None
        storage_mode = "memory"
        exact_cache = ChainedExactCacheStore(
            [MemoryExactCacheStore()],
            settings.cache_ttl_seconds,
            dispatcher,
            settings.cache_write_mode,
        )
        vector_store = ChainedVectorStore(
            [MemoryVectorStore()],
            settings.cache_ttl_seconds,
            dispatcher,
            settings.cache_write_mode,
        )
        stats = InMemoryStatsStore(settings.max_stats_latencies, settings.top_misses_limit)
        await vector_store.initialize()

    embeddings = build_lazy_embedding_provider(settings)
    provider = build_provider(settings)

    application.state.services = AppState(
        settings=settings,
        storage_mode=storage_mode,
        dispatcher=dispatcher,
        redis=redis,
        exact_cache=exact_cache,
        pg_engine=pg_engine,
        vector_store=vector_store,
        embeddings=embeddings,
        provider=provider,
        stats=stats,
        proxy=ProxyService(
            settings,
            exact_cache,
            vector_store,
            embeddings,
            provider,
            stats,
        ),
    )

    try:
        yield
    finally:
        await dispatcher.shutdown()
        if redis is not None:
            await redis.aclose()
        if pg_engine is not None:
            await pg_engine.dispose()


def create_app() -> FastAPI:
    application = FastAPI(title="Vecache", version="0.1.0", lifespan=lifespan)
    register_routes(application)
    return application


app = create_app()


__all__ = ["app", "create_app", "lifespan"]

from typing import Any

from fastapi import FastAPI, Header, Request, Response
from sqlalchemy import text

from app.schemas import CacheStats, HealthResponse, InvalidateResponse


def register_routes(app: FastAPI) -> None:
    app.add_api_route("/healthz", healthz, methods=["GET"], response_model=HealthResponse)
    app.add_api_route("/stats", stats, methods=["GET"], response_model=CacheStats)
    app.add_api_route(
        "/cache/{namespace}",
        invalidate_namespace,
        methods=["DELETE"],
        response_model=InvalidateResponse,
    )
    app.add_api_route("/v1/chat/completions", chat_completions, methods=["POST"])
    app.add_api_route("/v1/completions", completions, methods=["POST"])


async def healthz(request: Request) -> HealthResponse:
    services: Any = request.app.state.services
    if services.redis is not None:
        await services.redis.ping()
    if services.pg_engine is not None:
        async with services.pg_engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
    return HealthResponse(status="ok", storage=services.storage_mode)


async def stats(
    request: Request,
    x_cache_namespace: str | None = Header(default=None),
) -> dict[str, Any]:
    services: Any = request.app.state.services
    namespace = x_cache_namespace or services.settings.default_namespace
    return await services.stats.snapshot(namespace)


async def invalidate_namespace(
    namespace: str,
    request: Request,
    key_prefix: str | None = None,
) -> InvalidateResponse:
    services: Any = request.app.state.services
    redis_deleted = await services.exact_cache.invalidate(namespace, key_prefix)
    vector_deleted = await services.vector_store.invalidate(namespace, key_prefix)
    return InvalidateResponse(
        namespace=namespace,
        redis_deleted=redis_deleted,
        vector_deleted=vector_deleted,
    )


async def chat_completions(request: Request, response: Response) -> dict[str, Any]:
    services: Any = request.app.state.services
    return await services.proxy.proxy_cached(request, response, "/chat/completions")


async def completions(request: Request, response: Response) -> dict[str, Any]:
    services: Any = request.app.state.services
    return await services.proxy.proxy_cached(request, response, "/completions")

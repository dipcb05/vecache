import time
from typing import Any

import httpx
from fastapi import HTTPException, Request, Response
from pydantic import TypeAdapter, ValidationError

from app.cache.base import ExactCacheStore
from app.config import Settings
from app.embeddings import EmbeddingProvider
from app.providers import LLMProvider
from app.schemas import CachedResponse, SemanticCacheHit
from app.stats import StatsStore
from app.utils import estimate_tokens, make_cache_hash
from app.vectors.base import SemanticVectorStore

PayloadAdapter = TypeAdapter(dict[str, Any])


class ProxyService:
    def __init__(
        self,
        settings: Settings,
        exact_cache: ExactCacheStore,
        vector_store: SemanticVectorStore,
        embeddings: EmbeddingProvider,
        provider: LLMProvider,
        stats: StatsStore,
    ) -> None:
        self.settings = settings
        self.exact_cache = exact_cache
        self.vector_store = vector_store
        self.embeddings = embeddings
        self.provider = provider
        self.stats = stats

    async def proxy_cached(
        self, request: Request, response: Response, upstream_path: str
    ) -> dict[str, Any]:
        started = time.perf_counter()
        namespace = request.headers.get("x-cache-namespace", self.settings.default_namespace)
        threshold = _threshold_from_header(request, self.settings.similarity_threshold)
        try:
            payload = PayloadAdapter.validate_python(await request.json())
        except ValidationError as exc:
            raise HTTPException(status_code=400, detail="Request body must be a JSON object")
        if payload.get("stream") is True:
            raise HTTPException(status_code=400, detail="Streaming requests are not cacheable yet")

        cache_request = await self.provider.normalize_request(
            namespace,
            upstream_path,
            payload,
            {key.lower(): value for key, value in request.headers.items()},
        )
        if not cache_request.prompt:
            raise HTTPException(status_code=400, detail="Could not extract prompt text")

        cache_hash = make_cache_hash(namespace, payload)
        exact = await self.exact_cache.get(namespace, cache_hash)
        if exact:
            cached = CachedResponse.model_validate(exact)
            _mark_headers(response, "exact", namespace, cache_hash)
            await self._record(namespace, "exact_hits", started, cached.estimated_tokens)
            return cached.response

        embedding = await self.embeddings.embed(cache_request.prompt)
        semantic = await self.vector_store.search(namespace, embedding, threshold)
        if semantic:
            semantic_hit = SemanticCacheHit.model_validate(semantic)
            cached = CachedResponse(
                response=semantic_hit.response_json,
                estimated_tokens=semantic_hit.estimated_tokens,
                prompt=semantic_hit.prompt,
            )
            await self.exact_cache.set(
                namespace, cache_hash, cached.model_dump(), self.settings.cache_ttl_seconds
            )
            _mark_headers(response, "semantic", namespace, cache_hash, semantic_hit.similarity)
            await self._record(
                namespace,
                "semantic_hits",
                started,
                semantic_hit.estimated_tokens,
            )
            return semantic_hit.response_json

        try:
            upstream_response = await self.provider.complete(
                cache_request.path,
                cache_request.payload,
                cache_request.headers,
            )
        except httpx.HTTPStatusError as exc:
            raise HTTPException(status_code=exc.response.status_code, detail=exc.response.text) from exc
        except httpx.HTTPError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

        estimated = estimate_tokens(cache_request.prompt, upstream_response)
        await self.vector_store.upsert(
            namespace=namespace,
            cache_hash=cache_hash,
            prompt=cache_request.prompt,
            request_json=payload,
            response_json=upstream_response,
            embedding=embedding,
            ttl_seconds=self.settings.cache_ttl_seconds,
            estimated_tokens=estimated,
        )
        await self.exact_cache.set(
            namespace,
            cache_hash,
            CachedResponse(
                response=upstream_response,
                estimated_tokens=estimated,
                prompt=cache_request.prompt,
            ).model_dump(),
            self.settings.cache_ttl_seconds,
        )
        _mark_headers(response, "miss", namespace, cache_hash)
        await self._record(namespace, "misses", started, missed_query=cache_request.prompt)
        return upstream_response

    async def _record(
        self,
        namespace: str,
        outcome: str,
        started: float,
        estimated_token_savings: int = 0,
        missed_query: str | None = None,
    ) -> None:
        latency_ms = (time.perf_counter() - started) * 1000
        await self.stats.record(
            namespace,
            outcome,
            latency_ms,
            estimated_token_savings=estimated_token_savings,
            missed_query=missed_query,
        )


def _threshold_from_header(request: Request, default: float) -> float:
    raw = request.headers.get("x-cache-similarity-threshold")
    if raw is None:
        return default
    try:
        threshold = float(raw)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid x-cache-similarity-threshold") from exc
    if threshold < 0 or threshold > 1:
        raise HTTPException(status_code=400, detail="Similarity threshold must be between 0 and 1")
    return threshold


def _mark_headers(
    response: Response,
    status: str,
    namespace: str,
    cache_hash: str,
    similarity: float | None = None,
) -> None:
    response.headers["x-cache"] = status
    response.headers["x-cache-namespace"] = namespace
    response.headers["x-cache-key"] = cache_hash
    if similarity is not None:
        response.headers["x-cache-similarity"] = f"{similarity:.4f}"

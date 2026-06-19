import json
from typing import Any

from sqlalchemy.exc import DBAPIError
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine


class VectorStore:
    def __init__(self, engine: AsyncEngine, dimension: int) -> None:
        self.engine = engine
        self.dimension = dimension

    async def initialize(self) -> None:
        async with self.engine.begin() as conn:
            try:
                await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
            except DBAPIError as exc:
                if "extension \"vector\" is not available" in str(exc):
                    raise RuntimeError(
                        "PostgreSQL is missing the pgvector extension. "
                        "Start the bundled pgvector service with `docker compose up -d postgres`, "
                        "or install pgvector on the PostgreSQL server configured by POSTGRES_DSN."
                    ) from exc
                raise
            await conn.execute(
                text(
                    f"""
                CREATE TABLE IF NOT EXISTS cache_entries (
                    id BIGSERIAL PRIMARY KEY,
                    namespace TEXT NOT NULL,
                    cache_hash TEXT NOT NULL,
                    prompt TEXT NOT NULL,
                    prompt_prefix TEXT NOT NULL,
                    request_json JSONB NOT NULL,
                    response_json JSONB NOT NULL,
                    embedding vector({self.dimension}) NOT NULL,
                    estimated_tokens INTEGER NOT NULL DEFAULT 0,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                    expires_at TIMESTAMPTZ NOT NULL,
                    UNIQUE(namespace, cache_hash)
                )
                """
                )
            )
            await conn.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS cache_entries_namespace_hash_idx "
                    "ON cache_entries(namespace, cache_hash)"
                )
            )
            await conn.execute(
                text("CREATE INDEX IF NOT EXISTS cache_entries_expiry_idx ON cache_entries(expires_at)")
            )
            await conn.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS cache_entries_embedding_cos_idx "
                    "ON cache_entries USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100)"
                )
            )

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
        vector = _vector_literal(embedding)
        async with self.engine.begin() as conn:
            await conn.execute(
                text(
                    """
                INSERT INTO cache_entries (
                    namespace, cache_hash, prompt, prompt_prefix, request_json, response_json,
                    embedding, estimated_tokens, expires_at
                )
                VALUES (
                    :namespace,
                    :cache_hash,
                    :prompt,
                    :prompt_prefix,
                    CAST(:request_json AS jsonb),
                    CAST(:response_json AS jsonb),
                    CAST(:embedding AS vector),
                    :estimated_tokens,
                    now() + make_interval(secs => :ttl_seconds)
                )
                ON CONFLICT (namespace, cache_hash) DO UPDATE SET
                    prompt = EXCLUDED.prompt,
                    prompt_prefix = EXCLUDED.prompt_prefix,
                    request_json = EXCLUDED.request_json,
                    response_json = EXCLUDED.response_json,
                    embedding = EXCLUDED.embedding,
                    estimated_tokens = EXCLUDED.estimated_tokens,
                    expires_at = EXCLUDED.expires_at
                """
                ),
                {
                    "namespace": namespace,
                    "cache_hash": cache_hash,
                    "prompt": prompt,
                    "prompt_prefix": cache_hash[:16],
                    "request_json": json.dumps(request_json),
                    "response_json": json.dumps(response_json),
                    "embedding": vector,
                    "estimated_tokens": estimated_tokens,
                    "ttl_seconds": ttl_seconds,
                },
            )

    async def search(
        self, namespace: str, embedding: list[float], threshold: float, limit: int = 1
    ) -> dict[str, Any] | None:
        await self._delete_expired()
        vector = _vector_literal(embedding)
        async with self.engine.connect() as conn:
            result = await conn.execute(
                text(
                    """
                SELECT cache_hash, prompt, response_json, estimated_tokens, 1 - (embedding <=> CAST(:embedding AS vector)) AS similarity
                FROM cache_entries
                WHERE namespace = :namespace
                  AND expires_at > now()
                  AND 1 - (embedding <=> CAST(:embedding AS vector)) >= :threshold
                ORDER BY embedding <=> CAST(:embedding AS vector)
                LIMIT :limit
                """,
                ),
                {
                    "namespace": namespace,
                    "embedding": vector,
                    "threshold": threshold,
                    "limit": limit,
                },
            )
            row = result.mappings().first()
        if not row:
            return None
        result = dict(row)
        if isinstance(result["response_json"], str):
            result["response_json"] = json.loads(result["response_json"])
        return result

    async def invalidate(self, namespace: str, key_prefix: str | None = None) -> int:
        async with self.engine.begin() as conn:
            if key_prefix is None:
                result = await conn.execute(
                    text("DELETE FROM cache_entries WHERE namespace = :namespace"),
                    {"namespace": namespace},
                )
            else:
                result = await conn.execute(
                    text(
                        "DELETE FROM cache_entries "
                        "WHERE namespace = :namespace AND cache_hash LIKE :key_prefix"
                    ),
                    {"namespace": namespace, "key_prefix": f"{key_prefix}%"},
                )
        return result.rowcount if result.rowcount is not None else 0

    async def _delete_expired(self) -> None:
        async with self.engine.begin() as conn:
            await conn.execute(text("DELETE FROM cache_entries WHERE expires_at <= now()"))


def _vector_literal(vector: list[float]) -> str:
    return "[" + ",".join(str(float(item)) for item in vector) + "]"

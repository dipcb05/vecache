# Vecache Documentation

Vecache is an async LLM cache middleware and proxy. It can run as a standalone API, inside Docker, or as a Python-created FastAPI app. Its main job is to reduce repeated LLM calls by serving exact or semantic cache hits before forwarding misses to an upstream provider.

## Objective

Vecache aims to provide:

- A provider-agnostic cache proxy for LLM applications.
- Exact request caching for repeated payloads.
- Semantic caching for prompts that mean the same thing.
- Pluggable cache and vector stores.
- Async request handling from API to upstream call.
- Layered storage, such as memory first and Redis/Postgres later.
- Optional Celery workers for background persistence and pressure handling.

## How It Helps

Vecache is useful when:

- Your users ask repeated or equivalent questions.
- You want lower LLM latency.
- You want to reduce upstream token cost.
- You want cache isolation by tenant, app, or namespace.
- You want memory cache locally, Redis in shared environments, and pgvector for durable semantic search.
- You want the option to self-host the API or embed the app in your own Python service.

## High-Level Architecture

```text
Client
  -> FastAPI route
  -> ProxyService
      -> Provider adapter
      -> Request normalization
      -> Exact cache chain
      -> Embedding provider
      -> Vector store chain
      -> Upstream provider call
      -> Cache/stat write
  -> Response
```

Request lifecycle:

1. Client sends a provider-shaped request.
2. Vecache resolves namespace from `x-cache-namespace` or `DEFAULT_NAMESPACE`.
3. Provider adapter normalizes the request into a `CacheRequest`.
4. Vecache builds a deterministic cache hash.
5. Exact cache chain is checked, usually memory then Redis.
6. On exact miss, Vecache embeds the prompt.
7. Vector store chain is checked, usually memory vector then pgvector.
8. On semantic miss, Vecache forwards to the upstream LLM.
9. Response is cached and returned.
10. Later store writes can run in background mode.

## Install And Run

### 1. Docker Compose

Best when you want the full stack: API, Redis, Postgres/pgvector, and worker.

```bash
cp .env.example .env
docker compose up --build
```

The API runs at:

```text
http://localhost:8000
```

For Docker, `.env` should use service hostnames:

```env
REDIS_URL=redis://redis:6379/0
POSTGRES_DSN=postgresql://vecache:vecache@postgres:5432/vecache
CELERY_BROKER_URL=redis://redis:6379/1
CELERY_RESULT_BACKEND=redis://redis:6379/2
```

### 2. Local Self-Hosted API

Best when you want to run the FastAPI app directly on your machine.

```bash
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
uvicorn main:app --reload
```

For local Uvicorn with local services:

```env
REDIS_URL=redis://localhost:6379/0
POSTGRES_DSN=postgresql://vecache:vecache@localhost:5432/vecache
```

In development mode, Vecache can still boot with in-memory cache/vector/stats if external services are unavailable.

### 3. Python App Factory

Best when you want to use Vecache like a library or mount it inside another Python service.

```python
from main import create_app

app = create_app()
```

Example mounting inside another FastAPI app:

```python
from fastapi import FastAPI
from main import create_app as create_vecache_app

root_app = FastAPI()
root_app.mount("/vecache", create_vecache_app())
```

Then Vecache routes are available under:

```text
/vecache/v1/chat/completions
/vecache/stats
/vecache/healthz
```

### 4. Existing ASGI Hosting

You can host with any ASGI server:

```bash
uvicorn main:app --host 0.0.0.0 --port 8000
```

Dockerfile uses the same target:

```text
main:app
```

## API Usage

### Chat Completions

```bash
curl http://localhost:8000/v1/chat/completions \
  -H "content-type: application/json" \
  -H "authorization: Bearer $OPENAI_API_KEY" \
  -H "x-cache-namespace: demo" \
  -d '{
    "model": "gpt-4o-mini",
    "messages": [{"role": "user", "content": "Explain vector search briefly."}]
  }'
```

### Completions

```bash
curl http://localhost:8000/v1/completions \
  -H "content-type: application/json" \
  -H "authorization: Bearer $OPENAI_API_KEY" \
  -H "x-cache-namespace: demo" \
  -d '{
    "model": "gpt-3.5-turbo-instruct",
    "prompt": "Explain cache invalidation in one sentence."
  }'
```

### Health

```bash
curl http://localhost:8000/healthz
```

Response:

```json
{
  "status": "ok",
  "storage": "external"
}
```

Storage can be `external` or `memory`.

### Stats

```bash
curl http://localhost:8000/stats -H "x-cache-namespace: demo"
```

### Invalidation

Delete a namespace:

```bash
curl -X DELETE http://localhost:8000/cache/demo
```

Delete by cache key prefix:

```bash
curl -X DELETE "http://localhost:8000/cache/demo?key_prefix=abc123"
```

## Headers

Request headers:

| Header | Purpose |
| --- | --- |
| `authorization` | Forwarded to upstream if `UPSTREAM_API_KEY` is empty |
| `x-cache-namespace` | Tenant/app namespace |
| `x-cache-similarity-threshold` | Per-request semantic threshold override |

Response headers:

| Header | Purpose |
| --- | --- |
| `x-cache` | `exact`, `semantic`, or `miss` |
| `x-cache-key` | Hash key for the request |
| `x-cache-namespace` | Namespace used |
| `x-cache-similarity` | Semantic similarity on semantic hits |

## Configuration

Configuration is loaded from `.env` and environment variables. Required settings fail fast if missing.

Core:

| Variable | Purpose |
| --- | --- |
| `APP_NAME` | Application name |
| `ENVIRONMENT` | `development`, `production`, etc. |
| `LOG_LEVEL` | Log level label |
| `DEFAULT_NAMESPACE` | Namespace when no header is provided |
| `CACHE_TTL_SECONDS` | Cache TTL |
| `SIMILARITY_THRESHOLD` | Semantic hit threshold |

Provider:

| Variable | Purpose |
| --- | --- |
| `LLM_PROVIDER` | Required provider adapter, currently `openai-compatible` or `openai` |
| `UPSTREAM_BASE_URL` | Upstream LLM API base URL |
| `UPSTREAM_API_KEY` | Optional upstream API key |
| `UPSTREAM_TIMEOUT_SECONDS` | Upstream timeout |

Exact cache:

| Variable | Purpose |
| --- | --- |
| `EXACT_CACHE_STORES` | Ordered stores, for example `memory,redis` |
| `REDIS_URL` | Redis URL |
| `REDIS_SCAN_COUNT` | Redis invalidation scan size |

Semantic cache:

| Variable | Purpose |
| --- | --- |
| `VECTOR_STORES` | Ordered stores, for example `memory,pgvector` |
| `POSTGRES_DSN` | Postgres/pgvector DSN |
| `EMBEDDING_PROVIDER` | `sentence-transformers` or `openai` |
| `EMBEDDING_DIMENSION` | Embedding vector size |
| `SENTENCE_TRANSFORMER_MODEL` | Local embedding model |
| `OPENAI_API_KEY` | Required when `EMBEDDING_PROVIDER=openai` |
| `OPENAI_BASE_URL` | Embedding API base URL |
| `OPENAI_EMBEDDING_MODEL` | OpenAI embedding model |

Background:

| Variable | Purpose |
| --- | --- |
| `CACHE_WRITE_MODE` | `background` or `sync` |
| `CACHE_FAILURE_MODE` | `ignore` or `strict` |
| `BACKGROUND_BACKEND` | `inline` or `celery` |
| `CELERY_BROKER_URL` | Celery broker |
| `CELERY_RESULT_BACKEND` | Celery result backend |
| `CELERY_CACHE_QUEUE` | Cache queue name |
| `CELERY_STATS_QUEUE` | Stats queue name |
| `CELERY_MAINTENANCE_QUEUE` | Maintenance queue name |

Pressure controls:

| Variable | Purpose |
| --- | --- |
| `PRESSURE_MODE` | `normal`, `high`, or `strict` |
| `MAX_CONCURRENT_UPSTREAM_REQUESTS` | Future upstream concurrency limit |
| `MAX_CONCURRENT_EMBEDDINGS` | Future embedding concurrency limit |
| `MAX_CONCURRENT_VECTOR_SEARCHES` | Future vector search concurrency limit |

## Storage Modes

### Memory Only

Useful for local development:

```env
EXACT_CACHE_STORES=memory
VECTOR_STORES=memory
```

### Memory + Redis + pgvector

Recommended production-style setup:

```env
EXACT_CACHE_STORES=memory,redis
VECTOR_STORES=memory,pgvector
CACHE_WRITE_MODE=background
```

Read behavior:

```text
memory -> Redis
memory vector -> pgvector
```

Write behavior:

```text
write memory immediately
write Redis/pgvector according to CACHE_WRITE_MODE
```

## Celery Worker

Run a worker manually:

```bash
celery -A app.celery_app.celery_app worker --loglevel=INFO -Q cache,stats,maintenance
```

Docker Compose includes a `worker` service.

Celery is for background pressure work: persistence, stats, maintenance, cleanup, and future reindexing jobs. It is not used for hot-path reads.

## File Map

Root:

| File | Purpose |
| --- | --- |
| `main.py` | FastAPI app factory, lifespan orchestration, ASGI `app` |
| `Dockerfile` | Container image |
| `docker-compose.yml` | App, worker, Redis, Postgres/pgvector |
| `.env.example` | Example configuration |
| `requirements.txt` | Runtime dependencies |
| `pyproject.toml` | Python project metadata and pytest config |

App:

| Path | Purpose |
| --- | --- |
| `app/api.py` | Route registration and API handlers |
| `app/helper.py` | App state, service builders, provider/cache/vector setup helpers |
| `app/config.py` | Pydantic settings loaded from env |
| `app/schemas.py` | Pydantic API and internal structured models |
| `app/core/proxy.py` | Main cache proxy request flow |
| `app/utils.py` | Prompt extraction, hashing, token estimate helpers |
| `app/embeddings.py` | Embedding provider implementations and lazy loading |
| `app/redis_cache.py` | Redis exact cache implementation |
| `app/vector_store.py` | pgvector semantic store implementation |
| `app/stats.py` | Redis-backed stats store |
| `app/dev_store.py` | In-memory development stores |
| `app/celery_app.py` | Celery app setup |

Packages:

| Path | Purpose |
| --- | --- |
| `app/providers/` | LLM provider adapter interfaces and implementations |
| `app/cache/` | Exact cache interfaces, memory store, Redis store, chain |
| `app/vectors/` | Semantic vector interfaces, memory store, pgvector wrapper, chain |
| `app/background/` | Background dispatcher interface and implementations |
| `app/tasks/` | Celery task modules |

Tests:

| Path | Purpose |
| --- | --- |
| `tests/` | Unit tests |

## Extending Providers

Add a provider by implementing `LLMProvider`:

```python
class MyProvider(LLMProvider):
    name = "my-provider"

    async def normalize_request(self, namespace, path, payload, headers):
        ...

    async def complete(self, path, payload, headers):
        ...
```

Then wire it in `build_provider` in `app/helper.py`.

## Extending Cache Stores

Exact stores implement:

```python
class ExactCacheStore:
    async def get(self, namespace, cache_hash): ...
    async def set(self, namespace, cache_hash, value, ttl_seconds): ...
    async def invalidate(self, namespace, key_prefix=None): ...
```

Add the store to `app/cache/`, then wire it in `build_exact_cache`.

## Extending Vector Stores

Vector stores implement:

```python
class SemanticVectorStore:
    async def initialize(self): ...
    async def search(self, namespace, embedding, threshold, limit=1): ...
    async def upsert(...): ...
    async def invalidate(self, namespace, key_prefix=None): ...
```

Add the store to `app/vectors/`, then wire it in `build_vector_store`.

## Threshold Tuning

Start with:

```env
SIMILARITY_THRESHOLD=0.92
```

General guide:

| Threshold | Behavior |
| --- | --- |
| `0.97` to `0.99` | Very strict, near paraphrase only |
| `0.92` to `0.96` | Balanced default |
| `0.86` to `0.91` | Higher hit rate, more risk |
| `<0.86` | Aggressive reuse |

Use stricter namespaces when system prompts, tools, user data, or safety requirements differ.

## Development

```bash
pip install -r requirements.txt
pytest
uvicorn main:app --reload
```

Compile check:

```bash
python -m compileall app main.py
```
In `ENVIRONMENT=development`, Vecache can fall back to in-memory cache/stats/vector storage if Redis/Postgres/pgvector are unavailable.

## License

Vecache is released under the MIT License. See [LICENSE](LICENSE).

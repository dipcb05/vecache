# Vecache

Vecache is a provider-agnostic, async cache proxy for LLM applications. It can run as a Docker service, a self-hosted FastAPI API, or as a Python app object you import and mount/create in your own runtime.

It is designed to sit between your application and any LLM provider, adding exact caching, semantic caching, layered storage, and background persistence without forcing your app to know where cache data is stored.

## Why Vecache

LLM calls are expensive, slow, and often repetitive. Vecache helps by:

- Returning exact cached responses for repeated requests.
- Returning semantic cached responses for equivalent prompts.
- Keeping the request path async.
- Allowing background persistence.

## Architecture

```text
Client
  -> Vecache FastAPI app
      -> Provider adapter
      -> Request normalizer
      -> Exact cache chain
      -> Embedding provider
      -> Vector cache chain
      -> Upstream LLM
      -> Background dispatcher
  -> Response
```

Storage is layered:

```text
Exact cache:   memory -> Redis
Semantic cache: memory vector -> pgvector
```

## Quick API Example

```bash
curl [endpoint]/v1/chat/completions \
  -H "content-type: application/json" \
  -H "authorization: Bearer $OPENAI_API_KEY" \
  -H "x-cache-namespace: demo" \
  -d '{
    "model": "gpt-4o-mini",
    "messages": [{"role": "user", "content": "Explain cosine similarity in one sentence."}]
  }'
```

Useful response headers:

| Header | Meaning |
| --- | --- |
| `x-cache` | `exact`, `semantic`, or `miss` |
| `x-cache-key` | Cache key for debugging/invalidation |
| `x-cache-namespace` | Namespace used for the request |
| `x-cache-similarity` | Similarity score for semantic hits |


## Documentation

Full documentation is in [DOCUMENTATION.md](DOCUMENTATION.md)


## License

MIT License. See [LICENSE](LICENSE).

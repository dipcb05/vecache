from abc import ABC, abstractmethod

import anyio
import httpx

from app.config import Settings


class EmbeddingProvider(ABC):
    @abstractmethod
    async def embed(self, text: str) -> list[float]:
        raise NotImplementedError


class LazyEmbeddingProvider(EmbeddingProvider):
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.provider: EmbeddingProvider | None = None

    async def embed(self, text: str) -> list[float]:
        if self.provider is None:
            self.provider = build_embedding_provider(self.settings)
        return await self.provider.embed(text)


class SentenceTransformerEmbeddingProvider(EmbeddingProvider):
    def __init__(self, model_name: str) -> None:
        from sentence_transformers import SentenceTransformer

        self.model = SentenceTransformer(model_name)

    async def embed(self, text: str) -> list[float]:
        vector = await anyio.to_thread.run_sync(
            lambda: self.model.encode(text, normalize_embeddings=True).tolist()
        )
        return [float(item) for item in vector]


class OpenAIEmbeddingProvider(EmbeddingProvider):
    def __init__(self, base_url: str, api_key: str, model: str, timeout: float = 60.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.client = httpx.AsyncClient(timeout=timeout)

    async def embed(self, text: str) -> list[float]:
        response = await self.client.post(
            f"{self.base_url}/embeddings",
            headers={"Authorization": f"Bearer {self.api_key}"},
            json={"model": self.model, "input": text},
        )
        response.raise_for_status()
        return [float(item) for item in response.json()["data"][0]["embedding"]]


def build_embedding_provider(settings: Settings) -> EmbeddingProvider:
    if settings.embedding_provider == "openai":
        if not settings.openai_api_key:
            raise RuntimeError("OPENAI_API_KEY is required when EMBEDDING_PROVIDER=openai")
        return OpenAIEmbeddingProvider(
            str(settings.openai_base_url),
            settings.openai_api_key,
            settings.openai_embedding_model,
        )
    return SentenceTransformerEmbeddingProvider(settings.sentence_transformer_model)


def build_lazy_embedding_provider(settings: Settings) -> EmbeddingProvider:
    return LazyEmbeddingProvider(settings)

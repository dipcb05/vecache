from functools import lru_cache
from typing import Literal

from pydantic import AnyHttpUrl, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str
    environment: str
    log_level: str

    redis_url: str
    postgres_dsn: str

    cache_ttl_seconds: int = Field(ge=1)
    similarity_threshold: float = Field(ge=0.0, le=1.0)
    default_namespace: str
    redis_scan_count: int = Field(ge=10)

    embedding_provider: Literal["sentence-transformers", "openai"]
    sentence_transformer_model: str
    embedding_dimension: int = Field(ge=1)
    openai_embedding_model: str
    openai_api_key: str | None = None
    openai_base_url: AnyHttpUrl

    upstream_base_url: AnyHttpUrl
    upstream_api_key: str | None = None
    upstream_timeout_seconds: float = Field(gt=0)

    max_stats_latencies: int = Field(ge=100)
    top_misses_limit: int = Field(ge=1)

    llm_provider: str
    exact_cache_stores: str
    vector_stores: str
    cache_write_mode: Literal["sync", "background"]
    cache_failure_mode: Literal["ignore", "strict"]
    background_backend: Literal["inline", "celery"]
    celery_broker_url: str
    celery_result_backend: str
    celery_cache_queue: str
    celery_stats_queue: str
    celery_maintenance_queue: str
    external_startup_timeout_seconds: float = Field(gt=0)
    max_concurrent_upstream_requests: int = Field(ge=1)
    max_concurrent_embeddings: int = Field(ge=1)
    max_concurrent_vector_searches: int = Field(ge=1)
    pressure_mode: Literal["normal", "high", "strict"]

    @field_validator("*", mode="before")
    @classmethod
    def empty_strings_are_missing(cls, value: object) -> object:
        if isinstance(value, str) and value.strip() == "":
            return None
        return value

    @model_validator(mode="after")
    def validate_conditional_requirements(self) -> "Settings":
        if self.embedding_provider == "openai" and not self.openai_api_key:
            raise ValueError("OPENAI_API_KEY is required when EMBEDDING_PROVIDER=openai")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()

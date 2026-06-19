from typing import Any

import httpx

from app.providers.base import CacheRequest, LLMProvider
from app.utils import extract_prompt_text


class OpenAICompatibleProvider(LLMProvider):
    name = "openai-compatible"

    def __init__(self, base_url: str, api_key: str | None, timeout: float) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.client = httpx.AsyncClient(timeout=timeout)

    async def complete(self, path: str, payload: dict[str, Any], headers: dict[str, str]) -> dict[str, Any]:
        outbound_headers = {
            "content-type": "application/json",
            "accept": "application/json",
        }
        if self.api_key:
            outbound_headers["authorization"] = f"Bearer {self.api_key}"
        elif authorization := headers.get("authorization"):
            outbound_headers["authorization"] = authorization

        response = await self.client.post(f"{self.base_url}{path}", headers=outbound_headers, json=payload)
        response.raise_for_status()
        return response.json()

    async def normalize_request(
        self, namespace: str, path: str, payload: dict[str, Any], headers: dict[str, str]
    ) -> CacheRequest:
        return CacheRequest(
            namespace=namespace,
            path=path,
            payload=payload,
            headers=headers,
            prompt=extract_prompt_text(payload),
        )

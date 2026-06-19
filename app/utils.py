import hashlib
import json
import re
from collections.abc import Mapping
from typing import Any


_WHITESPACE = re.compile(r"\s+")


def canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def normalize_prompt_text(text: str) -> str:
    return _WHITESPACE.sub(" ", text).strip()


def extract_prompt_text(payload: Mapping[str, Any]) -> str:
    """Extract semantic text from chat/completion-style payloads."""
    if "messages" in payload and isinstance(payload["messages"], list):
        parts: list[str] = []
        for message in payload["messages"]:
            if not isinstance(message, Mapping):
                continue
            role = str(message.get("role", "user"))
            content = message.get("content", "")
            if isinstance(content, str):
                parts.append(f"{role}: {content}")
            elif isinstance(content, list):
                content_parts: list[str] = []
                for item in content:
                    if isinstance(item, Mapping) and item.get("type") == "text":
                        content_parts.append(str(item.get("text", "")))
                    elif isinstance(item, str):
                        content_parts.append(item)
                if content_parts:
                    parts.append(f"{role}: {' '.join(content_parts)}")
        return normalize_prompt_text("\n".join(parts))

    prompt = payload.get("prompt", "")
    if isinstance(prompt, list):
        return normalize_prompt_text("\n".join(str(item) for item in prompt))
    return normalize_prompt_text(str(prompt))


def make_cache_hash(namespace: str, payload: Mapping[str, Any]) -> str:
    return sha256_text(f"{namespace}:{canonical_json(payload)}")


def estimate_tokens(*values: Any) -> int:
    text = " ".join(canonical_json(value) if not isinstance(value, str) else value for value in values)
    return max(1, len(text) // 4)

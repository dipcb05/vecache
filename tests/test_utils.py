from app.utils import estimate_tokens, extract_prompt_text, make_cache_hash


def test_extract_prompt_text_from_chat_messages() -> None:
    payload = {
        "messages": [
            {"role": "system", "content": "Be concise."},
            {"role": "user", "content": " Explain vector search. "},
        ]
    }

    assert extract_prompt_text(payload) == "system: Be concise. user: Explain vector search."


def test_extract_prompt_text_from_multimodal_text_parts() -> None:
    payload = {
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "first"},
                    {"type": "image_url", "image_url": {"url": "https://example.test/a.png"}},
                    {"type": "text", "text": "second"},
                ],
            }
        ]
    }

    assert extract_prompt_text(payload) == "user: first second"


def test_cache_hash_is_namespace_scoped_and_stable() -> None:
    left = {"model": "x", "messages": [{"role": "user", "content": "hello"}]}
    right = {"messages": [{"content": "hello", "role": "user"}], "model": "x"}

    assert make_cache_hash("tenant-a", left) == make_cache_hash("tenant-a", right)
    assert make_cache_hash("tenant-a", left) != make_cache_hash("tenant-b", left)


def test_estimate_tokens_is_positive() -> None:
    assert estimate_tokens("") == 1
    assert estimate_tokens("hello world") >= 1


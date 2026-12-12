"""Anthropic Messages API — minimal generate + test."""
from __future__ import annotations

import os
import requests

# Default for Test / generate when no model is stored. Use a current alias — dated Claude 3
# snapshots often return not_found_error on the Messages API. Override with ZENAF_ANTHROPIC_MODEL.
DEFAULT_MODEL = (os.environ.get("ZENAF_ANTHROPIC_MODEL") or "").strip() or "claude-haiku-4-5"


def _effective_model(model: str | None) -> str:
    """Return a non-empty model id; default when missing or blank."""
    m = (model or "").strip()
    return m if m else DEFAULT_MODEL
BASE = "https://api.anthropic.com/v1"


def test_connection(api_key: str, model: str | None = None) -> tuple[bool, str]:
    key = (api_key or "").strip()
    if not key:
        return False, "Missing API key"
    m = _effective_model(model)
    try:
        r = requests.post(
            f"{BASE}/messages",
            headers={
                "x-api-key": key,
                "anthropic-version": "2023-06-01",
                "Content-Type": "application/json",
            },
            json={
                "model": m,
                "max_tokens": 8,
                "messages": [{"role": "user", "content": "Reply with OK"}],
            },
            timeout=25,
        )
        if r.status_code < 400:
            return True, ""
        return False, r.text[:500] or f"HTTP {r.status_code}"
    except Exception as e:
        return False, str(e)


#: The output-token cap when a caller names none. The cap covers
#: thinking AND visible text together (the Messages API has one
#: output budget), so a caller whose replies must survive heavy
#: thinking — the docgen discussion path — names a larger one.
DEFAULT_MAX_TOKENS = 4096


def _post_message(key: str, prompt: str, model: str | None, timeout: int,
                  max_tokens: int | None = None) -> dict:
    """POST one Messages API call; return the parsed response body."""
    r = requests.post(
        f"{BASE}/messages",
        headers={
            "x-api-key": key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        },
        json={
            "model": _effective_model(model),
            "max_tokens": max_tokens if max_tokens else DEFAULT_MAX_TOKENS,
            "messages": [{"role": "user", "content": prompt}],
        },
        timeout=timeout,
    )
    r.raise_for_status()
    return r.json()


def _reply_text(data: dict) -> str:
    blocks = data.get("content") or []
    parts = [b.get("text", "") for b in blocks if isinstance(b, dict) and b.get("type") == "text"]
    return "\n".join(parts).strip()


def generate(api_key: str, prompt: str, *, model: str | None = None, timeout: int = 120,
             max_tokens: int | None = None) -> str:
    key = (api_key or "").strip()
    data = _post_message(key, prompt, model, timeout, max_tokens)
    return _reply_text(data)


def generate_with_usage(
    api_key: str, prompt: str, *, model: str | None = None, timeout: int = 120,
    max_tokens: int | None = None
) -> tuple[str, dict | None]:
    """Parallel to generate(): identical POST, plus the usage block.

    Returns (text, usage-dict-or-None) — the Build Room pattern
    (providers/openai.py). Anthropic's usage block carries
    input_tokens / output_tokens (no total); it is preserved
    exactly as reported — never synthesized or estimated here.
    None when the response carries no usage block.
    """
    key = (api_key or "").strip()
    data = _post_message(key, prompt, model, timeout, max_tokens)
    usage = data.get("usage")
    return _reply_text(data), usage if isinstance(usage, dict) else None

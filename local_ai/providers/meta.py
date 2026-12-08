"""Meta Model API provider — minimal generate + test.

OpenAI-compatible Chat Completions wire at https://api.meta.ai/v1.
Default model is muse-spark-1.3 (Standard tier, Meta's recommended default).
Key from META_API_KEY (Meta's docs also name MODEL_API_KEY; we accept both).
"""
from __future__ import annotations

import json
import os
from typing import Iterator

import requests

BASE = "https://api.meta.ai/v1"
DEFAULT_MODEL = (os.environ.get("ZENAF_META_MODEL") or "").strip() or "muse-spark-1.3"


def _effective_model(model: str | None) -> str:
    m = (model or "").strip()
    return m if m else DEFAULT_MODEL


def _api_key(api_key: str | None = None) -> str:
    return (
        (api_key or "").strip()
        or (os.environ.get("META_API_KEY") or "").strip()
        or (os.environ.get("MODEL_API_KEY") or "").strip()
    )


def test_connection(api_key: str, model: str | None = None) -> tuple[bool, str]:
    key = _api_key(api_key)
    if not key:
        return False, "Missing API key"
    try:
        r = requests.get(
            f"{BASE}/models",
            headers={"Authorization": f"Bearer {key}"},
            timeout=30,
        )
    except Exception as exc:
        return False, f"request failed: {exc}"
    if r.status_code == 200:
        return True, "ok"
    return False, f"HTTP {r.status_code}: {r.text[:200]}"


def _request_body(
    prompt: str,
    *,
    model: str | None = None,
    reasoning_effort: str | None = None,
) -> dict:
    """The chat-completions request body — the ONE construction.

    Every non-streaming POST this provider makes is built here,
    and :func:`generation_configuration` derives the dispatch's
    configuration identity from this same construction, so the
    identity cannot drift from the wire: a parameter added to
    this body is in the configuration the moment it is sent.
    """
    body: dict = {
        "model": _effective_model(model),
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.7,
    }
    if reasoning_effort:
        body["reasoning_effort"] = reasoning_effort
    return body


def generation_configuration(
    *,
    model: str | None = None,
    reasoning_effort: str | None = None,
) -> dict:
    """The effective generation configuration of this dispatch:
    the request body's parameters, minus the message content.

    Derived from :func:`_request_body` itself — never a
    hand-maintained parameter list — so assessment identity
    (the narrative abstention condition key's capability
    dimension) moves when the effective configuration moves,
    including parameters this function does not know by name.
    Credentials, transport metadata, and the prompt content are
    not configuration and never appear here.
    """
    body = _request_body(
        "", model=model, reasoning_effort=reasoning_effort
    )
    return {k: v for k, v in body.items() if k != "messages"}


def _chat_completion(
    key: str,
    prompt: str,
    *,
    model: str | None = None,
    timeout: int = 120,
    reasoning_effort: str | None = None,
) -> dict:
    """POST one chat completion; return the parsed response body."""
    body = _request_body(
        prompt, model=model, reasoning_effort=reasoning_effort
    )
    r = requests.post(
        f"{BASE}/chat/completions",
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        json=body,
        timeout=timeout,
    )
    r.raise_for_status()
    return r.json()


def _reply_text(data: dict) -> str:
    try:
        return data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        raise RuntimeError(f"Unexpected Meta API response: {str(data)[:200]}")


def _reply_completion(data: dict) -> dict | None:
    """The response's completion metadata, exactly as reported:
    the first choice's ``finish_reason`` (``stop`` / ``length`` /
    ``content_filter`` / … on the OpenAI-compatible wire).

    Returns ``{"finish_reason": <str>}`` when the wire reports
    one, else None — "not reported" stays distinguishable from
    every reported value, because a caller classifying an
    outcome (a decline vs. a truncation vs. a refusal) must
    never have a completion state synthesized for it here.
    """
    try:
        finish = data["choices"][0].get("finish_reason")
    except (KeyError, IndexError, TypeError, AttributeError):
        return None
    if isinstance(finish, str) and finish:
        return {"finish_reason": finish}
    return None


def generate(
    api_key: str,
    prompt: str,
    *,
    model: str | None = None,
    timeout: int = 120,
    reasoning_effort: str | None = None,
) -> str:
    """Send prompt to the Meta Model API; return the reply text.

    reasoning_effort (minimal/low/medium/high/xhigh) controls how long Muse
    Spark reasons before answering. Reasoning is always on and its tokens
    bill as output — so short-reply surfaces (like the landing demo) should
    pass "low" or "minimal" to cut both latency and cost. None = API default.
    """
    key = _api_key(api_key)
    if not key:
        raise RuntimeError("Meta API key is not configured. Set META_API_KEY.")
    data = _chat_completion(
        key, prompt, model=model, timeout=timeout,
        reasoning_effort=reasoning_effort,
    )
    return _reply_text(data)


def generate_with_usage(
    api_key: str,
    prompt: str,
    *,
    model: str | None = None,
    timeout: int = 120,
    reasoning_effort: str | None = None,
) -> tuple[str, dict | None]:
    """Parallel to generate(): identical POST, plus the usage block.

    Returns (text, usage-dict-or-None) — the Build Room pattern
    (providers/openai.py). The wire is OpenAI-compatible, so the
    usage block carries prompt_tokens / completion_tokens /
    total_tokens when the API reports it; None when it does not.
    Usage is preserved exactly as reported — never synthesized or
    estimated here.

    The companion dict additionally carries the choice's
    ``finish_reason`` when the wire reports one (see
    :func:`_reply_completion`) — the completion metadata rides
    this existing companion channel, exactly as reported, so a
    consumer that must distinguish a completed decline from a
    truncation or a refusal can; text-only consumers are
    unaffected. When the wire reports neither usage nor a finish
    reason, the companion is None, as before.
    """
    key = _api_key(api_key)
    if not key:
        raise RuntimeError("Meta API key is not configured. Set META_API_KEY.")
    data = _chat_completion(
        key, prompt, model=model, timeout=timeout,
        reasoning_effort=reasoning_effort,
    )
    usage = data.get("usage")
    companion: dict | None = dict(usage) if isinstance(usage, dict) else None
    completion = _reply_completion(data)
    if completion is not None:
        if companion is None:
            companion = {}
        companion.setdefault("finish_reason", completion["finish_reason"])
    return _reply_text(data), companion


def generate_stream(
    api_key: str,
    prompt: str,
    *,
    model: str | None = None,
    timeout: int = 120,
    reasoning_effort: str | None = None,
) -> Iterator[str]:
    """Yield reply text chunks (OpenAI-compatible SSE) from the Meta Model API.

    Same contract as generate(), but streams. Raises RuntimeError if the key
    is missing; raises on HTTP errors before yielding.
    """
    key = _api_key(api_key)
    if not key:
        raise RuntimeError("Meta API key is not configured. Set META_API_KEY.")
    body: dict = {
        "model": _effective_model(model),
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.7,
        "stream": True,
    }
    if reasoning_effort:
        body["reasoning_effort"] = reasoning_effort
    with requests.post(
        f"{BASE}/chat/completions",
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        json=body,
        timeout=timeout,
        stream=True,
    ) as r:
        r.raise_for_status()
        # Decode bytes as UTF-8 explicitly: iter_lines(decode_unicode=True) would
        # use the response's declared encoding (Latin-1 fallback for text/*),
        # mojibake-ing every em-dash and curly quote into â€”-style garbage.
        for raw_line in r.iter_lines(decode_unicode=False):
            if not raw_line:
                continue
            try:
                line = raw_line.decode("utf-8")
            except UnicodeDecodeError:
                continue
            if not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if data == "[DONE]":
                break
            try:
                chunk = json.loads(data)["choices"][0]["delta"].get("content")
            except (ValueError, KeyError, IndexError, TypeError):
                continue
            if chunk:
                yield chunk


class MetaProvider:
    """Meta Model API provider instance. Single method used by Zenaf: generate(prompt) -> response text."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        timeout: int | None = None,
    ):
        # None key means "read from env" (META_API_KEY, then MODEL_API_KEY) at generate time.
        self._api_key_kwarg = api_key
        self.model = model
        self.timeout = timeout

    def generate(
        self,
        prompt: str,
        *,
        timeout: int | None = None,
        reasoning_effort: str | None = None,
    ) -> str:
        """Send prompt to the Meta Model API; return model response text. Raises on HTTP/API errors."""
        key = ((self._api_key_kwarg or "").strip()) or None
        return generate(
            key or "",
            prompt,
            model=self.model,
            timeout=timeout if timeout is not None else (self.timeout or 120),
            reasoning_effort=reasoning_effort,
        )

    def generate_with_usage(
        self,
        prompt: str,
        *,
        timeout: int | None = None,
        reasoning_effort: str | None = None,
    ) -> tuple[str, dict | None]:
        """Parallel to generate(): (text, usage-dict-or-None)."""
        key = ((self._api_key_kwarg or "").strip()) or None
        return generate_with_usage(
            key or "",
            prompt,
            model=self.model,
            timeout=timeout if timeout is not None else (self.timeout or 120),
            reasoning_effort=reasoning_effort,
        )

"""Intake LLM wiring: provider-agnostic key resolution, generation, and metering.

The intake (sorter, project miner, Muse chat) talks to *a* provider through
the prompt→text contract — not hardcoded to Anthropic. Which provider runs
is chosen by ZENAF_INTAKE_PROVIDER (default "meta"); "anthropic" selects
the Anthropic sorter engine.

Billing rule: a user's own Settings key first, then the server env key.
Every resolution is metered to ~/.zenaf/agent_intake_usage.jsonl so
shared-key usage can be factored into pricing later.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

_USAGE_LOG = Path.home() / ".zenaf" / "agent_intake_usage.jsonl"


def resolve_intake_provider() -> str:
    """Which provider the intake pipeline uses. Env-overridable, default meta."""
    return (os.environ.get("ZENAF_INTAKE_PROVIDER") or "").strip().lower() or "meta"


def resolve_dispatch_model(provider_id: str | None = None) -> str:
    """The effective model the intake dispatch will run for a
    provider, resolved exactly as :func:`generate` dispatches:
    the wired provider module's own model resolution (its
    env-overridable default). Providers whose wiring names no
    model resolve to the provider id itself — identity is stated
    truthfully or not at all.

    This is the dispatch's backend identity, for provenance
    labels and assessment condition keys (callers that must not
    import provider machinery themselves — the narrative package
    — resolve it here). It decides nothing: the generation path
    re-resolves on every call exactly as it always has.
    """
    from local_ai.llm.provider_registry import normalize_provider_id

    pid = normalize_provider_id(provider_id or resolve_intake_provider())
    if pid == "meta":
        from local_ai.providers import meta as provider

        return provider.DEFAULT_MODEL
    if pid == "anthropic":
        from local_ai.providers import anthropic as provider

        return provider.DEFAULT_MODEL
    return pid


def resolve_dispatch_configuration(provider_id: str | None = None) -> dict:
    """The effective generation configuration the intake dispatch
    will send for a provider, resolved exactly as the dispatch
    constructs it: the wired provider module's own request-body
    construction, minus the message content (see the provider's
    ``generation_configuration``).

    This is the configuration half of the dispatch's backend
    identity, for assessment condition keys: because it is
    derived from the construction itself, a parameter added to
    the request body enters the configuration — and therefore
    the identity — without anyone remembering to list it.
    Providers whose wiring exposes no construction resolve to
    an empty dict: identity is stated truthfully or not at all.
    """
    from local_ai.llm.provider_registry import normalize_provider_id

    pid = normalize_provider_id(provider_id or resolve_intake_provider())
    if pid == "meta":
        from local_ai.providers import meta as provider

        return provider.generation_configuration()
    return {}


def resolve_key(
    provider_id: str | None = None,
    user_id: str | None = None,
    operation: str = "intake",
) -> str | None:
    """Return the key to bill this user's operation to, if any.

    Order: the user's own Settings key (per-account storage) first, then the
    server env key for that provider.
    """
    from local_ai.llm.provider_registry import normalize_provider_id

    pid = normalize_provider_id(provider_id or resolve_intake_provider())
    key, source = None, "none"
    uid = (user_id or "").strip()
    if uid:
        try:
            from local_ai.llm.credentials import resolve_cloud_api_key
            from local_ai.llm.execution_principal import authenticated_account_principal

            key, source = resolve_cloud_api_key(authenticated_account_principal(uid), pid)
            key = (key or "").strip() or None
        except Exception:
            key, source = None, "none"
    if not key:
        key = _provider_env_key(pid)
        source = "server_env" if key else "none"
    if key:
        _log_usage(uid or "anonymous", pid, source, operation)
    return key


def _provider_env_key(pid: str) -> str | None:
    env_names = {
        "anthropic": ("ANTHROPIC_API_KEY",),
        "meta": ("META_API_KEY", "MODEL_API_KEY"),
        "openai": ("OPENAI_API_KEY",),
        "google": ("GOOGLE_API_KEY", "GEMINI_API_KEY"),
        "xai": ("XAI_API_KEY",),
    }
    for name in env_names.get(pid, ()):
        v = (os.environ.get(name) or "").strip()
        if v:
            return v
    return None


def _resolve_dispatch(
    provider_id: str | None,
    api_key: str | None,
    user_id: str | None,
    operation: str,
) -> tuple[str, str]:
    """Resolve (provider_id, key) for one generation, exactly as
    generate() always has: the caller's key first, then the
    metered per-user/server resolution. Raises RuntimeError when
    no key is usable."""
    from local_ai.llm.provider_registry import normalize_provider_id

    pid = normalize_provider_id(provider_id or resolve_intake_provider())
    key = (api_key or "").strip() or resolve_key(pid, user_id, operation)
    if not key:
        raise RuntimeError(f"No API key for intake provider '{pid}'")
    return pid, key


def generate(
    prompt: str,
    *,
    provider_id: str | None = None,
    api_key: str | None = None,
    user_id: str | None = None,
    operation: str = "intake",
    timeout: int = 120,
    reasoning_effort: str | None = None,
) -> str:
    """Generate text via the intake provider. Raises RuntimeError when unusable.

    ``reasoning_effort`` is forwarded only to the Meta provider —
    the one wired provider whose generate() accepts it — and only
    when set: with it unset (None), every provider is called
    exactly as before, so the parameter's absence from the wire is
    preserved byte-for-byte. Other providers ignore it (their APIs
    are not passed a value they never accepted).
    """
    pid, key = _resolve_dispatch(provider_id, api_key, user_id, operation)
    if pid == "anthropic":
        from local_ai.providers import anthropic as provider

        return provider.generate(key, prompt, timeout=timeout)
    if pid == "meta":
        from local_ai.providers import meta as provider

        if reasoning_effort:
            return provider.generate(
                key, prompt, timeout=timeout, reasoning_effort=reasoning_effort
            )
        return provider.generate(key, prompt, timeout=timeout)
    if pid == "openai":
        from local_ai.providers import openai as provider

        return provider.generate(key, prompt, timeout=timeout)
    raise RuntimeError(f"Intake provider '{pid}' is not wired for generation")


def _normalize_usage(usage: object) -> dict | None:
    """Map a provider's raw usage block onto the shared field names.

    OpenAI-shaped blocks (meta, openai) report prompt_tokens /
    completion_tokens / total_tokens; Anthropic reports
    input_tokens / output_tokens and no total. The normalized dict
    carries only the fields the provider actually reported, under
    prompt_tokens / completion_tokens / total_tokens — a total is
    never computed here, and no figure is ever estimated. Returns
    None when the provider reported no usage (or no recognizable
    token fields), so "not reported" stays distinguishable from a
    zero count.

    The provider's ``*_details`` sub-objects (e.g.
    ``completion_tokens_details`` — where the OpenAI-shaped family
    reports the reasoning-token split — and
    ``prompt_tokens_details``) are carried VERBATIM under their own
    names, alongside the totals: the record keeps the complete
    reported usage block, so a split the wire sent is never dropped
    here. Details are copied only when they are dicts, exactly as
    reported — never reshaped, renamed, or computed. When the
    provider reported no details, the normalized dict is exactly
    what it was before this preservation.
    """
    if not isinstance(usage, dict):
        return None

    def _take(*names: str) -> int | None:
        for name in names:
            value = usage.get(name)
            if isinstance(value, bool):
                continue
            if isinstance(value, (int, float)):
                return int(value)
        return None

    normalized: dict[str, Any] = {}
    prompt_tokens = _take("prompt_tokens", "input_tokens")
    if prompt_tokens is not None:
        normalized["prompt_tokens"] = prompt_tokens
    completion_tokens = _take("completion_tokens", "output_tokens")
    if completion_tokens is not None:
        normalized["completion_tokens"] = completion_tokens
    total_tokens = _take("total_tokens")
    if total_tokens is not None:
        normalized["total_tokens"] = total_tokens
    if not normalized:
        # No recognizable token fields: "not reported" — details
        # never manufacture a usage record on their own.
        return None
    # The provider's completion metadata rides the same verbatim
    # rule as the *_details blocks: a reported ``finish_reason``
    # is carried under its own name, exactly as reported, so a
    # settlement or classification reading this record can see
    # how the generation ended. It never manufactures a record
    # on its own (the token-field gate above stands).
    finish = usage.get("finish_reason")
    if isinstance(finish, str) and finish:
        normalized["finish_reason"] = finish
    for name, value in usage.items():
        if (
            isinstance(name, str)
            and name.endswith("_details")
            and isinstance(value, dict)
        ):
            normalized[name] = value
    return normalized


def generate_with_usage(
    prompt: str,
    *,
    provider_id: str | None = None,
    api_key: str | None = None,
    user_id: str | None = None,
    operation: str = "intake",
    timeout: int = 120,
    reasoning_effort: str | None = None,
) -> tuple[str, dict | None]:
    """generate()'s twin: identical dispatch, plus reported usage.

    Returns (text, usage-or-None) where usage is the provider's own
    usage block normalized by :func:`_normalize_usage`. Providers
    that report no usage yield None — never a synthesized figure.
    Raises RuntimeError when unusable, exactly like generate().
    ``reasoning_effort`` follows generate()'s rule: forwarded only
    to the Meta provider, and only when set.
    """
    pid, key = _resolve_dispatch(provider_id, api_key, user_id, operation)
    if pid == "anthropic":
        from local_ai.providers import anthropic as provider

        text, usage = provider.generate_with_usage(key, prompt, timeout=timeout)
    elif pid == "meta":
        from local_ai.providers import meta as provider

        if reasoning_effort:
            text, usage = provider.generate_with_usage(
                key, prompt, timeout=timeout, reasoning_effort=reasoning_effort
            )
        else:
            text, usage = provider.generate_with_usage(key, prompt, timeout=timeout)
    elif pid == "openai":
        from local_ai.providers import openai as provider

        text, usage = provider.generate_with_usage(key, prompt, timeout=timeout)
    else:
        raise RuntimeError(f"Intake provider '{pid}' is not wired for generation")
    return text, _normalize_usage(usage)


class GenerationText(str):
    """Generation text carrying its completion metadata.

    A ``str`` in every respect — every existing text consumer
    (parsing, stripping, comparison) treats it exactly as the
    text it wraps — that additionally carries what the dispatch
    learned about how the generation ENDED: ``finish_reason``
    (the provider's reported completion state, e.g. ``stop`` /
    ``length`` / ``content_filter``; None when the provider
    reported none, which stays distinguishable from every
    reported value) and ``usage`` (the normalized usage dict,
    or None). A classifier that must distinguish a completed
    decline from a truncation, a refusal, or an unverified
    completion reads the attributes; everyone else just reads
    the text.
    """

    finish_reason: str | None
    usage: dict | None

    def __new__(
        cls,
        text: str,
        *,
        finish_reason: str | None = None,
        usage: dict | None = None,
    ) -> "GenerationText":
        obj = super().__new__(cls, text)
        obj.finish_reason = finish_reason
        obj.usage = usage
        return obj


def generate_with_completion(
    prompt: str,
    *,
    provider_id: str | None = None,
    api_key: str | None = None,
    user_id: str | None = None,
    operation: str = "intake",
    timeout: int = 120,
    reasoning_effort: str | None = None,
) -> GenerationText:
    """generate_with_usage()'s dispatch, returning GenerationText.

    Identical resolution, identical POST, identical metering —
    the completion-aware face of the same dispatch, for callers
    whose outcome classification depends on how the generation
    ended (the narrative recognition outlets: a genuine
    abstention is an explicit decline returned by a NORMALLY
    COMPLETED generation, and only the finish reason proves the
    completion). Providers that report no finish reason yield
    ``finish_reason=None`` — unverified completion, never a
    synthesized state. Raises RuntimeError when unusable,
    exactly like generate().
    """
    pid, key = _resolve_dispatch(provider_id, api_key, user_id, operation)
    if pid == "anthropic":
        from local_ai.providers import anthropic as provider

        text, companion = provider.generate_with_usage(
            key, prompt, timeout=timeout
        )
    elif pid == "meta":
        from local_ai.providers import meta as provider

        if reasoning_effort:
            text, companion = provider.generate_with_usage(
                key, prompt, timeout=timeout, reasoning_effort=reasoning_effort
            )
        else:
            text, companion = provider.generate_with_usage(
                key, prompt, timeout=timeout
            )
    elif pid == "openai":
        from local_ai.providers import openai as provider

        text, companion = provider.generate_with_usage(
            key, prompt, timeout=timeout
        )
    else:
        raise RuntimeError(f"Intake provider '{pid}' is not wired for generation")
    finish = companion.get("finish_reason") if isinstance(companion, dict) else None
    return GenerationText(
        text or "",
        finish_reason=finish if isinstance(finish, str) and finish else None,
        usage=_normalize_usage(companion),
    )


def _log_usage(user_id: str, provider: str, source: str, operation: str) -> None:
    try:
        _USAGE_LOG.parent.mkdir(parents=True, exist_ok=True)
        with _USAGE_LOG.open("a") as f:
            f.write(json.dumps({
                "ts": time.time(),
                "user_id": user_id,
                "provider": provider,
                "key_source": source,
                "operation": operation,
            }) + "\n")
    except Exception:
        pass


# Backwards-compat alias for the previous Anthropic-only helper.
def resolve_anthropic_key(user_id: str | None = None, operation: str = "intake") -> str | None:
    return resolve_key("anthropic", user_id, operation)

"""Completion metadata + configuration identity at the dispatch
(founder correction 2026-12-07).

The recognition abstention correction rests on two dispatch
properties, pinned here at the layer that owns them:

- The provider's completion metadata (the OpenAI-compatible
  wire's ``finish_reason``) is carried through the existing
  dispatch path — the provider's usage companion channel and
  the intake dispatch's completion-aware face — so a caller can
  distinguish a normally completed generation from a
  truncation, a filter refusal, or an unverified completion.
  Text-only consumers are unaffected: the completion-aware
  return IS a str.

- The dispatch's effective generation configuration is derived
  from the request construction itself, so the assessment
  identity's capability dimension moves when the parameters
  actually sent move — including parameters nobody remembered
  to list.

No real backend is touched: the provider's HTTP is stubbed at
``requests.post`` and the intake key is an env fixture.
"""

from __future__ import annotations

import pytest

from local_ai.agent_intake import llm_keys
from local_ai.providers import meta as meta_provider


class _FakeResponse:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self._payload


def _stub_meta_wire(monkeypatch, payload, captured):
    def fake_post(url, *, headers, json, timeout):
        captured["url"] = url
        captured["body"] = json
        return _FakeResponse(payload)

    monkeypatch.setattr(meta_provider.requests, "post", fake_post)


def _payload(content, finish_reason, *, usage=True):
    body = {
        "choices": [
            {
                "message": {"content": content},
                "finish_reason": finish_reason,
            }
        ]
    }
    if usage:
        body["usage"] = {
            "prompt_tokens": 11,
            "completion_tokens": 7,
            "total_tokens": 18,
        }
    return body


# ---------------------------------------------------------------------------
# Provider layer — finish_reason rides the usage companion
# ---------------------------------------------------------------------------


def test_meta_generate_with_usage_surfaces_finish_reason(monkeypatch):
    captured: dict = {}
    _stub_meta_wire(
        monkeypatch, _payload("NONE", "stop"), captured
    )
    text, companion = meta_provider.generate_with_usage("key", "prompt")
    assert text == "NONE"
    # The usage block is preserved as reported, and the finish
    # reason rides alongside it, exactly as reported.
    assert companion["prompt_tokens"] == 11
    assert companion["completion_tokens"] == 7
    assert companion["finish_reason"] == "stop"


def test_meta_generate_with_usage_finish_reason_without_usage(monkeypatch):
    captured: dict = {}
    _stub_meta_wire(
        monkeypatch, _payload("", "length", usage=False), captured
    )
    text, companion = meta_provider.generate_with_usage("key", "prompt")
    assert text == ""
    assert companion == {"finish_reason": "length"}


def test_meta_generate_with_usage_no_metadata_stays_none(monkeypatch):
    captured: dict = {}
    payload = {"choices": [{"message": {"content": "ok"}}]}
    _stub_meta_wire(monkeypatch, payload, captured)
    text, companion = meta_provider.generate_with_usage("key", "prompt")
    assert text == "ok"
    assert companion is None  # not reported stays distinguishable


def test_meta_generate_text_path_unchanged(monkeypatch):
    captured: dict = {}
    _stub_meta_wire(monkeypatch, _payload("hello", "stop"), captured)
    assert meta_provider.generate("key", "prompt") == "hello"


# ---------------------------------------------------------------------------
# Configuration identity — derived from the request construction
# ---------------------------------------------------------------------------


def test_generation_configuration_is_the_wire_body_minus_messages(
    monkeypatch,
):
    """The configuration the identity keys on IS the request
    body the dispatch sends (minus the message content): capture
    the real POST and compare. A hand-maintained parameter list
    would fail this the first time the construction gained a
    parameter the list forgot."""
    captured: dict = {}
    _stub_meta_wire(monkeypatch, _payload("ok", "stop"), captured)
    meta_provider.generate("key", "the prompt")
    body = captured["body"]
    configuration = meta_provider.generation_configuration()
    assert configuration == {
        k: v for k, v in body.items() if k != "messages"
    }
    assert configuration["temperature"] == 0.7
    assert configuration["model"] == meta_provider.DEFAULT_MODEL
    # Credentials and content are not configuration.
    assert "messages" not in configuration


def test_generation_configuration_moves_with_parameters():
    base = meta_provider.generation_configuration()
    varied = meta_provider.generation_configuration(
        reasoning_effort="low"
    )
    assert varied != base
    assert varied["reasoning_effort"] == "low"


def test_resolve_dispatch_configuration_reads_the_construction():
    configuration = llm_keys.resolve_dispatch_configuration("meta")
    assert configuration == meta_provider.generation_configuration()
    # A provider whose wiring exposes no construction states
    # nothing rather than inventing a configuration.
    assert llm_keys.resolve_dispatch_configuration("anthropic") == {}


# ---------------------------------------------------------------------------
# Intake dispatch — the completion-aware face
# ---------------------------------------------------------------------------


@pytest.fixture()
def intake_env(monkeypatch, tmp_path):
    monkeypatch.setenv("META_API_KEY", "test-key")
    monkeypatch.setattr(llm_keys, "_USAGE_LOG", tmp_path / "usage.jsonl")


def test_generate_with_completion_carries_finish_reason(
    monkeypatch, intake_env
):
    captured: dict = {}
    _stub_meta_wire(
        monkeypatch, _payload("NONE", "stop"), captured
    )
    result = llm_keys.generate_with_completion(
        "prompt", provider_id="meta", operation="narrative-recognition"
    )
    # A str in every respect — existing text consumers unaffected.
    assert isinstance(result, str)
    assert result == "NONE"
    assert result.strip() == "NONE"
    # …carrying the completion metadata the classification needs.
    assert result.finish_reason == "stop"
    assert result.usage["prompt_tokens"] == 11
    assert result.usage["finish_reason"] == "stop"


def test_generate_with_completion_truncation_is_visible(
    monkeypatch, intake_env
):
    captured: dict = {}
    _stub_meta_wire(
        monkeypatch, _payload("", "length", usage=False), captured
    )
    result = llm_keys.generate_with_completion(
        "prompt", provider_id="meta", operation="narrative-recognition"
    )
    assert result == ""
    assert result.finish_reason == "length"
    assert result.usage is None


def test_generate_with_completion_unreported_finish_is_none(
    monkeypatch, intake_env
):
    captured: dict = {}
    payload = {"choices": [{"message": {"content": "ok"}}]}
    _stub_meta_wire(monkeypatch, payload, captured)
    result = llm_keys.generate_with_completion(
        "prompt", provider_id="meta", operation="narrative-recognition"
    )
    assert result == "ok"
    # Unverified completion: None, never a synthesized state.
    assert result.finish_reason is None

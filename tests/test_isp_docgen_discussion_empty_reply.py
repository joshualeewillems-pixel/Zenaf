"""Discussion empty replies + the discussion output budget.

Founder-hit live 2026-12-11: on a real multi-turn session, a
discussion reply took ~45s and rendered as an EMPTY bubble, and the
pattern repeated — three consecutive replies stored as empty system
messages. The mechanism (synthetic e2e Finding 5, confirmed at the
storage level on the live session): thinking and visible text share
ONE output budget (the provider default, 4096); as the discussion
context grows, the thinking grows with it, until it consumes the
whole budget and no visible text survives. The founder could not
tell working from stuck.

These tests pin the fix (ALL fixtures SYNTHETIC):

- an empty visible reply is a FAILED turn, not a message: no empty
  system message is stored, the result carries reply_failed with the
  limitation stated plainly, and the dispatch resolution IS recorded
  (marked reply_outcome "empty");
- the retry re-runs the turn over the captured message — the
  founder's message is not captured twice — and recovers;
- a normal reply is unaffected, and a proposals-only reply stores no
  empty bubble either (proposals are content);
- the discussion path's production calls carry the larger output
  budget (service.DISCUSSION_MAX_OUTPUT_TOKENS) through the factory,
  the scoped-config builder and the cloud adapter into the Anthropic
  request, while population calls keep the provider default.
"""
from __future__ import annotations

import pytest

from local_ai.isp_docgen.service import (
    DISCUSSION_MAX_OUTPUT_TOKENS,
    DocGenError,
    DocGenService,
    _default_model_factory,
)
from local_ai.isp_docgen.store import DocGenStore


def _install_fake_fernet(monkeypatch):
    """Reversible, key-bound stand-in for cryptography.fernet, for
    environments where the real package (a production dependency) is
    not installed — the test_settings_key_persistence.py pattern."""
    import base64
    import hashlib
    import sys
    import types

    class InvalidToken(Exception):
        pass

    class _FakeFernet:
        def __init__(self, key):
            raw = base64.urlsafe_b64decode(key)
            if len(raw) != 32:
                raise ValueError(
                    "Fernet key must be 32 url-safe base64 bytes")
            self._raw = raw

        @classmethod
        def generate_key(cls):
            return base64.urlsafe_b64encode(
                hashlib.sha256(b"docgen-test-fernet-key").digest())

        def _stream(self, n):
            out, counter = b"", 0
            while len(out) < n:
                out += hashlib.sha256(
                    self._raw + counter.to_bytes(4, "big")).digest()
                counter += 1
            return out

        def encrypt(self, data):
            stream = self._stream(len(data))
            body = bytes(b ^ s for b, s in zip(data, stream))
            return (b"FAKEFERNET1"
                    + hashlib.sha256(self._raw).digest()[:8] + body)

        def decrypt(self, token):
            head = b"FAKEFERNET1"
            fingerprint = hashlib.sha256(self._raw).digest()[:8]
            if not token.startswith(head) or \
                    token[len(head):len(head) + 8] != fingerprint:
                raise InvalidToken("bad token")
            body = token[len(head) + 8:]
            stream = self._stream(len(body))
            return bytes(b ^ s for b, s in zip(body, stream))

    pkg = types.ModuleType("cryptography")
    pkg.__path__ = []
    sub = types.ModuleType("cryptography.fernet")
    sub.Fernet = _FakeFernet
    sub.InvalidToken = InvalidToken
    monkeypatch.setitem(sys.modules, "cryptography", pkg)
    monkeypatch.setitem(sys.modules, "cryptography.fernet", sub)


@pytest.fixture(autouse=True)
def _docgen_settings_key(monkeypatch):
    """Token maps are stored encrypted at rest via the app's
    settings-encryption helper (Fernet). Pin a test-only key through
    the env var the helper honours so store writes can encrypt."""
    try:
        from cryptography.fernet import Fernet
    except ImportError:
        _install_fake_fernet(monkeypatch)
        from cryptography.fernet import Fernet
    monkeypatch.setenv("ZENAF_SETTINGS_ENCRYPTION_KEY",
                       Fernet.generate_key().decode())
    from local_ai.vision_execution import storage as _ve_storage
    monkeypatch.setattr(_ve_storage, "_settings_key_cache", None)


USER = "user-a"

OBSERVATIONS = (
    "Session notes, October 2026. Daniel Reyes tapped his travel card "
    "unprompted on the bus to the library in two sessions."
)


class ScriptedModel:
    """Discussion replies come from a script (one per discussion
    call, in order); section prompts answer INSUFFICIENT, as a
    disciplined model with nothing to add does. If a prompt never
    reaches this callable, nothing was dispatched."""

    def __init__(self, discussion_replies=()):
        self.prompts: list[str] = []
        self._discussion_replies = list(discussion_replies)

    def generate(self, prompt: str) -> str:
        self.prompts.append(prompt)
        if "document-preparation assistant" in prompt:
            if self._discussion_replies:
                return self._discussion_replies.pop(0)
            return "A further reply grounded in the material."
        return "INSUFFICIENT"


def _service(tmp_path, model):
    store = DocGenStore(tmp_path / "docgen.db")
    return DocGenService(store=store, model_factory=lambda uid: model.generate)


def _project(service):
    project = service.create_project(USER, "Daniel Reyes — ILS renewal", ["ILS"])
    service.add_input(
        USER, project["id"], filename="october-notes.txt",
        input_type="observations", period="October 2026",
        source="session notes", text=OBSERVATIONS)
    return project


# -- an empty reply is a failed turn, not a message -----------------------------

@pytest.mark.parametrize("empty_reply", ["", "   \n  "])
def test_empty_discussion_reply_is_a_failed_turn(tmp_path, empty_reply):
    model = ScriptedModel([empty_reply])
    service = _service(tmp_path, model)
    project = _project(service)
    result = service.discuss(USER, project["id"], "What is missing?")
    assert model.prompts, "the turn was dispatched"
    # The failure surface: no reply, captured contribution, the
    # limitation stated plainly, and the retry flag for the view.
    assert result["reply"] is None
    assert result["captured"] is True
    assert result["reply_failed"] is True
    assert "came back empty" in result["limitation"]
    assert "Retry the reply" in result["limitation"]
    # NO empty assistant message was stored: the founder's captured
    # message stands alone, and the returned message list agrees.
    stored = service.store.list_messages(project["id"])
    assert [m["role"] for m in stored] == ["founder"]
    assert [m["role"] for m in result["messages"]] == ["founder"]
    # The dispatch resolution IS recorded for the failed call,
    # marked as an empty reply.
    resolutions = service.store.list_dispatch_resolutions(project["id"])
    discussion_records = [r["record"] for r in resolutions
                          if r["kind"] == "discussion"]
    assert len(discussion_records) == 1
    assert discussion_records[0]["reply_outcome"] == "empty"
    assert result["dispatch"]["reply_outcome"] == "empty"


def test_retry_discussion_recovers_after_empty_reply(tmp_path):
    model = ScriptedModel(["", "The Diagnosis section still has no basis."])
    service = _service(tmp_path, model)
    project = _project(service)
    failed = service.discuss(USER, project["id"], "What is missing?")
    assert failed["reply_failed"] is True
    recovered = service.retry_discussion(USER, project["id"])
    assert recovered["reply"] == "The Diagnosis section still has no basis."
    assert not recovered.get("reply_failed")
    # The founder's message was captured ONCE (the retry re-runs the
    # turn; it does not re-capture), and the recovered reply is the
    # one stored assistant message.
    stored = service.store.list_messages(project["id"])
    assert [m["role"] for m in stored] == ["founder", "system"]
    assert stored[1]["washed_text"] == "The Diagnosis section still has no basis."
    # Both turns recorded resolutions: the failed one marked empty,
    # the recovered one an ordinary dispatch.
    records = [r["record"] for r in
               service.store.list_dispatch_resolutions(project["id"])
               if r["kind"] == "discussion"]
    assert len(records) == 2
    assert records[0]["reply_outcome"] == "empty"
    assert "reply_outcome" not in records[1]


def test_retry_discussion_can_fail_again_and_still_record(tmp_path):
    model = ScriptedModel(["", ""])
    service = _service(tmp_path, model)
    project = _project(service)
    service.discuss(USER, project["id"], "What is missing?")
    again = service.retry_discussion(USER, project["id"])
    assert again["reply_failed"] is True
    stored = service.store.list_messages(project["id"])
    assert [m["role"] for m in stored] == ["founder"]
    records = [r["record"] for r in
               service.store.list_dispatch_resolutions(project["id"])
               if r["kind"] == "discussion"]
    assert len(records) == 2
    assert all(r["reply_outcome"] == "empty" for r in records)


def test_retry_discussion_requires_an_unanswered_message(tmp_path):
    model = ScriptedModel(["A grounded reply."])
    service = _service(tmp_path, model)
    project = _project(service)
    # Nothing said yet: nothing to retry.
    with pytest.raises(DocGenError):
        service.retry_discussion(USER, project["id"])
    # A completed turn: the latest message is the assistant's, so
    # there is still nothing unanswered to retry.
    service.discuss(USER, project["id"], "What is missing?")
    with pytest.raises(DocGenError):
        service.retry_discussion(USER, project["id"])


def test_normal_discussion_reply_unaffected(tmp_path):
    model = ScriptedModel(["The material establishes the bus travel goal."])
    service = _service(tmp_path, model)
    project = _project(service)
    result = service.discuss(USER, project["id"], "What is established?")
    assert result["reply"] == "The material establishes the bus travel goal."
    assert not result.get("reply_failed")
    stored = service.store.list_messages(project["id"])
    assert [m["role"] for m in stored] == ["founder", "system"]
    records = [r["record"] for r in
               service.store.list_dispatch_resolutions(project["id"])
               if r["kind"] == "discussion"]
    assert len(records) == 1
    assert "reply_outcome" not in records[0]


def test_proposals_only_reply_stores_no_empty_message(tmp_path):
    fence = ('```proposal\n{"service": "ILS", "target": "goal", "goal": 1, '
             '"element": "baseline", "text": "Baseline from the notes."}\n```')
    model = ScriptedModel([fence])
    service = _service(tmp_path, model)
    project = _project(service)
    result = service.discuss(USER, project["id"], "Propose a baseline.")
    # The proposal IS the content: it is returned as data, the turn
    # is not a failure, and no empty assistant bubble is stored.
    assert not result.get("reply_failed")
    assert len(result["proposals"]) == 1
    stored = service.store.list_messages(project["id"])
    assert [m["role"] for m in stored] == ["founder"]


def test_population_paths_unchanged(tmp_path):
    model = ScriptedModel(["A grounded reply."])
    service = _service(tmp_path, model)
    project = _project(service)
    view = service.generate(USER, project["id"], "ILS")
    assert view["sections"]
    assert all(s["status"] == "incomplete" for s in view["sections"])
    assert view["dispatch"]["outcome"] == "dispatched"


# -- the discussion output budget ------------------------------------------------

def test_anthropic_provider_default_and_named_max_tokens(monkeypatch):
    from local_ai.providers import anthropic as anthropic_mod

    bodies = []

    class _Resp:
        def raise_for_status(self):
            pass

        def json(self):
            return {"content": [{"type": "text", "text": "ok"}]}

    def fake_post(url, headers=None, json=None, timeout=None):
        bodies.append(json)
        return _Resp()

    monkeypatch.setattr(anthropic_mod.requests, "post", fake_post)
    assert anthropic_mod.generate("key", "prompt") == "ok"
    assert bodies[-1]["max_tokens"] == anthropic_mod.DEFAULT_MAX_TOKENS == 4096
    assert anthropic_mod.generate(
        "key", "prompt", max_tokens=DISCUSSION_MAX_OUTPUT_TOKENS) == "ok"
    assert bodies[-1]["max_tokens"] == DISCUSSION_MAX_OUTPUT_TOKENS


def test_cloud_adapter_threads_metadata_max_tokens(monkeypatch):
    from local_ai.llm.adapter import LLMRequest
    from local_ai.llm.resolver import _CloudLLMAdapter
    from local_ai.providers import anthropic as anthropic_mod

    seen = {}

    def fake_generate(api_key, prompt, *, model=None, timeout=120,
                      max_tokens=None):
        seen.update(api_key=api_key, prompt=prompt, model=model,
                    timeout=timeout, max_tokens=max_tokens)
        return "ok"

    monkeypatch.setattr(anthropic_mod, "generate", fake_generate)
    adapter = _CloudLLMAdapter("anthropic", "key", "claude-sonnet-5")
    out = adapter.generate_text(LLMRequest(
        task="isp_docgen", prompt="p", timeout=300,
        metadata={"max_tokens": DISCUSSION_MAX_OUTPUT_TOKENS}))
    assert out == "ok"
    assert seen["max_tokens"] == DISCUSSION_MAX_OUTPUT_TOKENS
    # No named budget: the provider default stands (None passes through).
    adapter.generate_text(LLMRequest(task="isp_docgen", prompt="p"))
    assert seen["max_tokens"] is None


def test_scoped_generate_threads_max_tokens(monkeypatch):
    from local_ai.isp_docgen import provider_config
    from local_ai.llm import resolver as resolver_mod

    requests_seen = []

    class _RecordingAdapter:
        def __init__(self, provider, api_key, model):
            self.provider, self.api_key, self.model = provider, api_key, model

        def generate_text(self, request):
            requests_seen.append(request)
            return "ok"

    monkeypatch.setattr(resolver_mod, "_CloudLLMAdapter", _RecordingAdapter)
    config = provider_config.ScopedProviderConfig(
        provider="anthropic", model="claude-sonnet-5", api_key="key",
        clearance=dict(provider_config.FOUNDER_CLEARANCE),
        key_source="account")
    generate = provider_config.build_scoped_generate(
        config, max_tokens=DISCUSSION_MAX_OUTPUT_TOKENS)
    assert generate("prompt") == "ok"
    assert requests_seen[-1].metadata == {
        "max_tokens": DISCUSSION_MAX_OUTPUT_TOKENS}
    generate_default = provider_config.build_scoped_generate(config)
    assert generate_default("prompt") == "ok"
    assert requests_seen[-1].metadata == {}


def test_default_model_factory_threads_max_tokens(monkeypatch):
    from local_ai.llm import adapter as adapter_mod

    requests_seen = []

    class _RecordingAdapter:
        def generate_text(self, request):
            requests_seen.append(request)
            return "ok"

    monkeypatch.setattr(adapter_mod, "get_llm_adapter",
                        lambda principal: _RecordingAdapter())
    generate = _default_model_factory(
        USER, store=None, max_tokens=DISCUSSION_MAX_OUTPUT_TOKENS)
    assert generate("prompt") == "ok"
    assert requests_seen[-1].metadata == {
        "max_tokens": DISCUSSION_MAX_OUTPUT_TOKENS}
    generate_default = _default_model_factory(USER, store=None)
    assert generate_default("prompt") == "ok"
    assert requests_seen[-1].metadata == {}

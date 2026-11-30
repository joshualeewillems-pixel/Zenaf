"""Talk reasoning-effort TRIAL (founder-approved 2026-11-29 as a
reversible trial, NOT permanent adoption; consultation record
Item B/R4; comparison evidence: low was the strongest cell).

One static, per-surface setting for Talk generations, read from
configuration (``ZENAF_TALK_REASONING_EFFORT``) so the trial is
reversible by configuration alone. Pinned here:

  E1. the resolver: unset / empty / unrecognized -> None (the
      provider default); supported values round-trip, case- and
      whitespace-insensitively.
  E2. llm_keys dispatch: with no effort resolved, the Meta
      provider is called with exactly its historical arguments
      (no reasoning_effort key anywhere); with "low", the Meta
      provider — the one wired provider that accepts it —
      receives reasoning_effort="low" on BOTH generate() and
      generate_with_usage(); other providers are never passed a
      value their generate() never accepted.
  E3. generate_voice_reply forwards the effort only when its
      caller resolved and passed one: it never reads the
      environment itself (the meeting path and the voice route,
      which never pass it, are therefore untouched even with the
      variable set), and with none passed the dispatch arguments
      are exactly the historical ones. A passed effort is also
      stamped on the generation manifest (provenance for the
      trial); an unpassed one leaves no key.
  E4. service level: with the trial unset, a Talk turn's
      generations — ordinary, and an invocation turn's initial +
      follow-up — carry no reasoning_effort; with it set to
      "low", EVERY generation of the turn carries it.
  E5. with the trial set, the persisted manifest on an invocation
      turn carries BOTH generations' preserved usage (the
      reasoning split riding completion_tokens_details, per
      PR #525) and the effort stamp.

Conventions mirror test_discovery_d5 / test_s7_pr4: ALICE = "u1";
the VE store is an in-memory connection; the conversation store
is a tmp file. No real provider calls.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

import local_ai.agent_intake.llm_keys as llm_keys
import local_ai.conversation.reply as reply_mod
from local_ai.conversation.service import ConversationService
from local_ai.conversation.store import ConversationStore
from local_ai.providers import anthropic as anthropic_provider
from local_ai.providers import meta as meta_provider
from local_ai.vision_execution import models as M
from local_ai.vision_execution import service as ve_service
from local_ai.vision_execution import storage as S

ALICE = "u1"
ENV = reply_mod.TALK_REASONING_EFFORT_ENV

HISTORICAL_KWARGS = {"provider_id", "user_id", "operation", "timeout"}


# ---------------------------------------------------------------------------
# E1 — the resolver
# ---------------------------------------------------------------------------


def test_e1_resolver_defaults_to_none(monkeypatch):
    monkeypatch.delenv(ENV, raising=False)
    assert reply_mod.talk_reasoning_effort() is None
    monkeypatch.setenv(ENV, "")
    assert reply_mod.talk_reasoning_effort() is None
    monkeypatch.setenv(ENV, "   ")
    assert reply_mod.talk_reasoning_effort() is None
    monkeypatch.setenv(ENV, "bogus")
    assert reply_mod.talk_reasoning_effort() is None


@pytest.mark.parametrize(
    "raw", ["minimal", "low", "medium", "high", "xhigh", " LOW ", "Low"]
)
def test_e1_resolver_accepts_supported_values(monkeypatch, raw):
    monkeypatch.setenv(ENV, raw)
    assert reply_mod.talk_reasoning_effort() == raw.strip().lower()


# ---------------------------------------------------------------------------
# E2 — llm_keys dispatch
# ---------------------------------------------------------------------------


class _ProviderRecorder:
    def __init__(self, usage=None):
        self.calls: list[dict] = []
        self.usage = usage

    def generate(self, key, prompt, **kwargs):
        self.calls.append({"key": key, "prompt": prompt, **kwargs})
        return "text"

    def generate_with_usage(self, key, prompt, **kwargs):
        self.calls.append({"key": key, "prompt": prompt, **kwargs})
        return "text", self.usage


def _dispatch_as(monkeypatch, pid):
    monkeypatch.setattr(
        llm_keys, "_resolve_dispatch", lambda *a, **kw: (pid, "test-key")
    )


def test_e2_meta_dispatch_unset_is_historical(monkeypatch):
    _dispatch_as(monkeypatch, "meta")
    rec = _ProviderRecorder(usage={"prompt_tokens": 3, "completion_tokens": 2})
    monkeypatch.setattr(meta_provider, "generate", rec.generate)
    monkeypatch.setattr(
        meta_provider, "generate_with_usage", rec.generate_with_usage
    )
    assert llm_keys.generate("p") == "text"
    text, usage = llm_keys.generate_with_usage("p")
    assert text == "text"
    assert usage == {"prompt_tokens": 3, "completion_tokens": 2}
    assert len(rec.calls) == 2
    for call in rec.calls:
        assert "reasoning_effort" not in call
        assert call["timeout"] == 120


def test_e2_meta_dispatch_forwards_low(monkeypatch):
    _dispatch_as(monkeypatch, "meta")
    rec = _ProviderRecorder()
    monkeypatch.setattr(meta_provider, "generate", rec.generate)
    monkeypatch.setattr(
        meta_provider, "generate_with_usage", rec.generate_with_usage
    )
    llm_keys.generate("p", reasoning_effort="low")
    llm_keys.generate_with_usage("p", reasoning_effort="low")
    assert [c["reasoning_effort"] for c in rec.calls] == ["low", "low"]


def test_e2_other_providers_never_receive_it(monkeypatch):
    _dispatch_as(monkeypatch, "anthropic")
    rec = _ProviderRecorder()
    monkeypatch.setattr(anthropic_provider, "generate", rec.generate)
    monkeypatch.setattr(
        anthropic_provider, "generate_with_usage", rec.generate_with_usage
    )
    llm_keys.generate("p", reasoning_effort="low")
    llm_keys.generate_with_usage("p", reasoning_effort="low")
    assert len(rec.calls) == 2
    for call in rec.calls:
        assert "reasoning_effort" not in call


# ---------------------------------------------------------------------------
# E3 — generate_voice_reply threading + the surface boundary
# ---------------------------------------------------------------------------


class _ReplyRecorder:
    """Injectable with-usage fn: records (prompt, kwargs) per call."""

    def __init__(self, usage=None):
        self.calls: list[dict] = []
        self.usage = usage

    def __call__(self, prompt: str, **kwargs):
        self.calls.append(kwargs)
        return "A reply.", self.usage


def test_e3_unpassed_effort_forwards_nothing_even_with_env_set(monkeypatch):
    # The boundary pin: generate_voice_reply never reads the
    # environment itself. Meetings and the voice route call it
    # without the parameter, so their dispatch is untouched no
    # matter what the variable holds.
    monkeypatch.setenv(ENV, "low")
    rec = _ReplyRecorder()
    reply = reply_mod.generate_voice_reply(
        ALICE, "maverick", "hi", [], generate_with_usage_fn=rec
    )
    assert len(rec.calls) == 1
    assert set(rec.calls[0]) == HISTORICAL_KWARGS
    assert reply.generation_manifest is not None
    assert "reasoning_effort" not in reply.generation_manifest


def test_e3_passed_effort_rides_dispatch_and_manifest():
    usage = {
        "prompt_tokens": 900,
        "completion_tokens": 300,
        "total_tokens": 1200,
        "completion_tokens_details": {"reasoning_tokens": 260},
    }
    rec = _ReplyRecorder(usage=usage)
    reply = reply_mod.generate_voice_reply(
        ALICE,
        "maverick",
        "hi",
        [],
        generate_with_usage_fn=rec,
        reasoning_effort="low",
    )
    assert rec.calls[0]["reasoning_effort"] == "low"
    manifest = reply.generation_manifest
    assert manifest is not None
    assert manifest["reasoning_effort"] == "low"
    # The preserved split (PR #525) rides the same manifest.
    assert manifest["usage"] == usage
    assert manifest["usage"]["completion_tokens_details"] == {
        "reasoning_tokens": 260
    }


# ---------------------------------------------------------------------------
# service fixtures (mirror test_discovery_d5 / test_s7_pr4)
# ---------------------------------------------------------------------------


@pytest.fixture()
def ve_conn(monkeypatch: pytest.MonkeyPatch):
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    conn.row_factory = sqlite3.Row
    S.init_db(conn)
    monkeypatch.setattr(S, "get_connection", lambda: conn)
    yield conn
    conn.close()


@pytest.fixture()
def conv_store(tmp_path: Path):
    store = ConversationStore(db_path=tmp_path / "conv.db")
    yield store
    store.close()


def _world() -> dict:
    person = ve_service.create_person(M.PersonCreate(name="Sam Reyes"), ALICE)
    S.upsert_capacity_profile(
        M.CapacityProfileUpsert(
            person_id=person["id"], weekly_capacity_hours=25
        ),
        ALICE,
    )
    trials = ve_service.create_project(
        M.ProjectCreate(
            title="Validation trials",
            status="Draft",
            owner_id=person["id"],
        ),
        ALICE,
    )
    for i, hours in enumerate([4, 4, 3, 3, 3, 3, 5]):
        ve_service.create_task(
            M.TaskCreate(
                title=f"Validation task {i + 1}",
                project_id=trials["id"],
                estimated_hours=hours,
            ),
            ALICE,
        )
    return {"person": person, "trials": trials}


class _KwargsScripted:
    """Text-only generate_fn: replies consumed in order (the last
    repeats); every call's kwargs are recorded."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.calls: list[dict] = []

    def __call__(self, prompt: str, **kwargs) -> str:
        self.calls.append(kwargs)
        if len(self.replies) > 1:
            return self.replies.pop(0)
        return self.replies[0]


def _invoke_turn(gen, conv_store, trials_id, conversation_id):
    svc = ConversationService(conv_store, generate_fn=gen)
    return svc.turn(
        ALICE,
        "champion",
        "Where does Validation trials stand?",
        conversation_id=conversation_id,
        context={"sheet_type": "bench"},
    )


def _invoke_replies(trials_id):
    return [
        "Checking the record.\n"
        f'[[invoke: temporal.standing {{"project_id": "{trials_id}"}}]]',
        "Here is where it stands.",
    ]


# ---------------------------------------------------------------------------
# E4 — service level: unset passes nothing; "low" rides every generation
# ---------------------------------------------------------------------------


def test_e4_unset_ordinary_turn_passes_nothing(ve_conn, conv_store, monkeypatch):
    monkeypatch.delenv(ENV, raising=False)
    _world()
    gen = _KwargsScripted(["A plain answer."])
    svc = ConversationService(conv_store, generate_fn=gen)
    svc.turn(
        ALICE,
        "champion",
        "How are things?",
        conversation_id="effort-e4-plain",
        context={"sheet_type": "bench"},
    )
    assert len(gen.calls) == 1
    assert set(gen.calls[0]) == HISTORICAL_KWARGS


def test_e4_unset_invocation_turn_passes_nothing(ve_conn, conv_store, monkeypatch):
    monkeypatch.delenv(ENV, raising=False)
    w = _world()
    gen = _KwargsScripted(_invoke_replies(w["trials"]["id"]))
    result = _invoke_turn(gen, conv_store, w["trials"]["id"], "effort-e4-unset")
    assert result.reply.reply == "Here is where it stands."
    assert len(gen.calls) == 2  # initial + capability follow-up
    for call in gen.calls:
        assert set(call) == HISTORICAL_KWARGS


def test_e4_low_rides_every_generation(ve_conn, conv_store, monkeypatch):
    monkeypatch.setenv(ENV, "low")
    w = _world()
    gen = _KwargsScripted(_invoke_replies(w["trials"]["id"]))
    result = _invoke_turn(gen, conv_store, w["trials"]["id"], "effort-e4-low")
    assert result.reply.reply == "Here is where it stands."
    assert len(gen.calls) == 2
    for call in gen.calls:
        assert call["reasoning_effort"] == "low"


def test_e4_low_rides_ordinary_turn(ve_conn, conv_store, monkeypatch):
    monkeypatch.setenv(ENV, "low")
    _world()
    gen = _KwargsScripted(["A plain answer."])
    svc = ConversationService(conv_store, generate_fn=gen)
    svc.turn(
        ALICE,
        "champion",
        "How are things?",
        conversation_id="effort-e4-plain-low",
        context={"sheet_type": "bench"},
    )
    assert [c.get("reasoning_effort") for c in gen.calls] == ["low"]


def test_e4_unrecognized_value_behaves_as_unset(ve_conn, conv_store, monkeypatch):
    monkeypatch.setenv(ENV, "turbo")
    _world()
    gen = _KwargsScripted(["A plain answer."])
    svc = ConversationService(conv_store, generate_fn=gen)
    svc.turn(
        ALICE,
        "champion",
        "How are things?",
        conversation_id="effort-e4-bogus",
        context={"sheet_type": "bench"},
    )
    assert len(gen.calls) == 1
    assert set(gen.calls[0]) == HISTORICAL_KWARGS


# ---------------------------------------------------------------------------
# E5 — persisted manifest: both generations' preserved split + the stamp
# ---------------------------------------------------------------------------


class _UsageScripted:
    def __init__(self, handler):
        self.handler = handler
        self.calls: list[dict] = []

    def __call__(self, prompt: str, **kwargs):
        self.calls.append(kwargs)
        return self.handler(prompt, len(self.calls))


def test_e5_manifest_carries_split_and_stamp_on_both_generations(
    ve_conn, conv_store, monkeypatch
):
    monkeypatch.setenv(ENV, "low")
    w = _world()
    trials_id = w["trials"]["id"]
    usage_initial = {
        "prompt_tokens": 1000,
        "completion_tokens": 400,
        "total_tokens": 1400,
        "completion_tokens_details": {"reasoning_tokens": 380},
    }
    usage_followup = {
        "prompt_tokens": 1600,
        "completion_tokens": 200,
        "total_tokens": 1800,
        "completion_tokens_details": {"reasoning_tokens": 150},
    }

    def handler(prompt: str, call: int):
        if call == 1:
            return (
                "Checking the record.\n"
                f'[[invoke: temporal.standing {{"project_id": "{trials_id}"}}]]',
                usage_initial,
            )
        return "Here is where it stands.", usage_followup

    gen = _UsageScripted(handler)
    svc = ConversationService(conv_store, generate_with_usage_fn=gen)
    result = svc.turn(
        ALICE,
        "champion",
        "Where does Validation trials stand?",
        conversation_id="effort-e5",
        context={"sheet_type": "bench"},
    )
    assert result.reply.reply == "Here is where it stands."
    assert len(gen.calls) == 2
    for call in gen.calls:
        assert call["reasoning_effort"] == "low"

    stored = conv_store.history(ALICE, "effort-e5")
    manifest = stored[-1]["context"]["generation_manifest"]
    assert manifest["reasoning_effort"] == "low"
    assert manifest["usage"] == usage_followup
    stamps = manifest["generation_usages"]
    assert [s["role"] for s in stamps] == ["initial", "followup"]
    assert stamps[0]["usage"] == usage_initial
    assert stamps[0]["usage"]["completion_tokens_details"] == {
        "reasoning_tokens": 380
    }
    assert stamps[1]["usage"] == usage_followup

"""Remediation S7 PR4 (K7) — provider usage preservation.

The S7 battery could not measure invocation economics because
token usage was parsed by the provider layer and then dropped:
the conversation path's generate returned text only. These tests
pin the preservation chain end to end:

  U1  a plain conversation turn's generation manifest carries the
      fake provider's exact usage figures;
  U2  an invocation turn (two generations) carries BOTH
      generations' figures, separately stamped — the initial
      generation's in ``generation_usages`` and the follow-up's as
      the manifest's own ``usage``;
  U3  a provider reporting no usage leaves an explicit absence on
      the manifest (``usage: None`` with the provider named), and
      the turn completes normally — likewise for a text-only
      generate_fn, which reports no usage by contract;
  U4  the text-only generate path is unaffected: provider
      generate() returns the same text as before, llm_keys
      generate() dispatches as before, and the Build Room's
      existing generate_with_usage (OpenAI) is untouched.

Plus the provider/dispatch units: meta and anthropic gain
generate_with_usage in the Build Room pattern, and llm_keys
normalizes each provider's field names onto prompt_tokens /
completion_tokens / total_tokens — carrying only what the
provider reported, never a synthesized total.

Extension (2026-11-29, founder direction): normalization also
carries the provider's *_details sub-objects verbatim (e.g.
completion_tokens_details with the reasoning-token split), so
the manifest preserves the complete reported usage block. The
U5 / details unit gates below pin it: present -> verbatim;
absent -> exactly the old shape.

No real provider calls: HTTP is faked at requests.post, and the
service-level tests inject a scripted with-usage generate_fn (or
monkeypatch the reply module's default). Conventions mirror
test_capability_access / test_generation_manifest.
"""

from __future__ import annotations

import hashlib
import sqlite3
from pathlib import Path

import pytest

import local_ai.agent_intake.llm_keys as llm_keys
import local_ai.conversation.reply as reply_mod
from local_ai.conversation.service import ConversationService
from local_ai.conversation.store import ConversationStore
from local_ai.providers import anthropic as anthropic_provider
from local_ai.providers import meta as meta_provider
from local_ai.providers import openai as openai_provider
from local_ai.vision_execution import models as M
from local_ai.vision_execution import service as ve_service
from local_ai.vision_execution import storage as S
from local_ai.vision_execution import temporal_diagnosis as TD

ALICE = "u1"


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# provider units (U4 groundwork): generate_with_usage in the
# Build Room pattern; generate() text unchanged.
# ---------------------------------------------------------------------------


class _FakeResponse:
    def __init__(self, payload: dict):
        self._payload = payload
        self.ok = True
        self.status_code = 200
        self.text = ""

    def json(self) -> dict:
        return self._payload

    def raise_for_status(self) -> None:
        pass


def test_meta_generate_with_usage_returns_text_and_raw_usage(monkeypatch):
    payload = {
        "choices": [{"message": {"content": "Meta reply."}}],
        "usage": {"prompt_tokens": 41, "completion_tokens": 9, "total_tokens": 50},
    }
    monkeypatch.setattr(
        meta_provider.requests, "post", lambda *a, **k: _FakeResponse(payload)
    )
    text, usage = meta_provider.generate_with_usage("key", "prompt")
    assert text == "Meta reply."
    assert usage == {"prompt_tokens": 41, "completion_tokens": 9, "total_tokens": 50}
    # The text-only entry point returns exactly the same text.
    assert meta_provider.generate("key", "prompt") == "Meta reply."


def test_meta_generate_with_usage_none_when_unreported(monkeypatch):
    payload = {"choices": [{"message": {"content": "Meta reply."}}]}
    monkeypatch.setattr(
        meta_provider.requests, "post", lambda *a, **k: _FakeResponse(payload)
    )
    text, usage = meta_provider.generate_with_usage("key", "prompt")
    assert text == "Meta reply."
    assert usage is None


def test_anthropic_generate_with_usage_returns_text_and_raw_usage(monkeypatch):
    payload = {
        "content": [{"type": "text", "text": "Claude reply."}],
        "usage": {"input_tokens": 33, "output_tokens": 12},
    }
    monkeypatch.setattr(
        anthropic_provider.requests, "post", lambda *a, **k: _FakeResponse(payload)
    )
    text, usage = anthropic_provider.generate_with_usage("key", "prompt")
    assert text == "Claude reply."
    assert usage == {"input_tokens": 33, "output_tokens": 12}
    assert anthropic_provider.generate("key", "prompt") == "Claude reply."


def test_openai_generate_with_usage_pattern_unchanged(monkeypatch):
    payload = {
        "choices": [{"message": {"content": "OpenAI reply."}}],
        "usage": {"prompt_tokens": 5, "completion_tokens": 3, "total_tokens": 8},
    }
    monkeypatch.setattr(
        openai_provider.requests, "post", lambda *a, **k: _FakeResponse(payload)
    )
    text, usage = openai_provider.generate_with_usage("key", "prompt")
    assert text == "OpenAI reply."
    assert usage == {"prompt_tokens": 5, "completion_tokens": 3, "total_tokens": 8}
    assert openai_provider.generate("key", "prompt") == "OpenAI reply."


# ---------------------------------------------------------------------------
# dispatch units: llm_keys.generate_with_usage normalizes field
# names and never synthesizes; generate() is untouched.
# ---------------------------------------------------------------------------


def test_llm_keys_normalizes_anthropic_fields_without_synthesizing_total(
    monkeypatch,
):
    monkeypatch.setattr(
        anthropic_provider,
        "generate_with_usage",
        lambda key, prompt, timeout=120: (
            "text",
            {"input_tokens": 33, "output_tokens": 12},
        ),
    )
    text, usage = llm_keys.generate_with_usage(
        "p", provider_id="anthropic", api_key="k"
    )
    assert text == "text"
    # Anthropic reports no total — none is computed for it.
    assert usage == {"prompt_tokens": 33, "completion_tokens": 12}


def test_llm_keys_carries_meta_usage_and_none(monkeypatch):
    monkeypatch.setattr(
        meta_provider,
        "generate_with_usage",
        lambda key, prompt, timeout=120: (
            "text",
            {"prompt_tokens": 41, "completion_tokens": 9, "total_tokens": 50},
        ),
    )
    text, usage = llm_keys.generate_with_usage("p", provider_id="meta", api_key="k")
    assert (text, usage) == (
        "text",
        {"prompt_tokens": 41, "completion_tokens": 9, "total_tokens": 50},
    )

    monkeypatch.setattr(
        meta_provider,
        "generate_with_usage",
        lambda key, prompt, timeout=120: ("text", None),
    )
    text, usage = llm_keys.generate_with_usage("p", provider_id="meta", api_key="k")
    assert (text, usage) == ("text", None)


# ---------------------------------------------------------------------------
# Usage-details preservation (founder direction 2026-11-29): the
# complete provider usage block — the *_details sub-objects
# verbatim — survives normalization, so the manifest can carry the
# reasoning split the wire reported. Additive only: no details
# reported, no change at all.
# ---------------------------------------------------------------------------


def test_llm_keys_preserves_details_subobjects_verbatim(monkeypatch):
    raw = {
        "prompt_tokens": 1909,
        "completion_tokens": 1510,
        "total_tokens": 3419,
        "completion_tokens_details": {
            "reasoning_tokens": 1402,
            "accepted_prediction_tokens": 0,
            "rejected_prediction_tokens": 0,
        },
        "prompt_tokens_details": {"cached_tokens": 512},
    }
    monkeypatch.setattr(
        meta_provider,
        "generate_with_usage",
        lambda key, prompt, timeout=120: ("text", raw),
    )
    text, usage = llm_keys.generate_with_usage("p", provider_id="meta", api_key="k")
    assert text == "text"
    # Totals normalized exactly as before; both details sub-objects
    # carried verbatim under their own names.
    assert usage == raw
    assert usage["completion_tokens_details"]["reasoning_tokens"] == 1402
    assert usage["prompt_tokens_details"] == {"cached_tokens": 512}


def test_llm_keys_details_absent_is_exactly_the_old_shape(monkeypatch):
    monkeypatch.setattr(
        meta_provider,
        "generate_with_usage",
        lambda key, prompt, timeout=120: (
            "text",
            {"prompt_tokens": 41, "completion_tokens": 9, "total_tokens": 50},
        ),
    )
    _, usage = llm_keys.generate_with_usage("p", provider_id="meta", api_key="k")
    assert usage == {"prompt_tokens": 41, "completion_tokens": 9, "total_tokens": 50}
    assert not any(name.endswith("_details") for name in usage)


def test_llm_keys_non_dict_details_not_carried():
    # A *_details key whose value is not a dict is not a reported
    # sub-object; it is not carried, reshaped, or counted.
    assert llm_keys._normalize_usage(
        {
            "prompt_tokens": 10,
            "completion_tokens": 4,
            "total_tokens": 14,
            "completion_tokens_details": "unstructured",
        }
    ) == {"prompt_tokens": 10, "completion_tokens": 4, "total_tokens": 14}


def test_llm_keys_details_alone_do_not_manufacture_usage():
    # No recognizable totals -> "not reported" (None), exactly as
    # before; a details sub-object on its own is not a usage record.
    assert (
        llm_keys._normalize_usage(
            {"completion_tokens_details": {"reasoning_tokens": 7}}
        )
        is None
    )


def test_llm_keys_text_only_generate_dispatch_unchanged(monkeypatch):
    monkeypatch.setattr(
        meta_provider, "generate", lambda key, prompt, timeout=120: "plain text"
    )
    assert llm_keys.generate("p", provider_id="meta", api_key="k") == "plain text"


# ---------------------------------------------------------------------------
# service-level gates U1–U3
# ---------------------------------------------------------------------------


class _ScriptedUsage:
    """An injectable generate_with_usage_fn: replies (and usage)
    are produced by a handler(prompt, call_number); every prompt
    is recorded."""

    def __init__(self, handler):
        self.handler = handler
        self.prompts: list[str] = []

    def __call__(self, prompt: str, **kwargs):
        self.prompts.append(prompt)
        return self.handler(prompt, len(self.prompts))


def _assistant(store: ConversationStore, user=ALICE, conversation="skeleton"):
    hist = store.history(user, conversation)
    voices = [m for m in hist if m["role"] == "voice"]
    assert voices, "expected a persisted voice message"
    return voices[-1]


def test_u1_plain_turn_manifest_carries_exact_usage(tmp_path):
    usage = {"prompt_tokens": 812, "completion_tokens": 47, "total_tokens": 859}
    gen = _ScriptedUsage(lambda prompt, call: ("A measured reply.", usage))
    store = ConversationStore(db_path=tmp_path / "conv.db")
    svc = ConversationService(store, generate_with_usage_fn=gen)
    result = svc.turn(ALICE, "mentor", "I need to plan my week")

    assert result.reply.reply == "A measured reply."
    assert result.reply.usage == usage
    manifest = _assistant(store)["context"]["generation_manifest"]
    assert manifest["provider"] == "meta"
    assert manifest["usage"] == usage
    # One generation ran: no per-generation list is needed.
    assert "generation_usages" not in manifest
    store.close()


def test_u5_plain_turn_manifest_carries_usage_details_verbatim(tmp_path):
    # End to end: the details the provider reported reach the
    # manifest unchanged — the reasoning split is inspectable
    # provenance from this build on.
    usage = {
        "prompt_tokens": 812,
        "completion_tokens": 700,
        "total_tokens": 1512,
        "completion_tokens_details": {"reasoning_tokens": 655},
        "prompt_tokens_details": {"cached_tokens": 0},
    }
    gen = _ScriptedUsage(lambda prompt, call: ("A measured reply.", usage))
    store = ConversationStore(db_path=tmp_path / "conv.db")
    svc = ConversationService(store, generate_with_usage_fn=gen)
    result = svc.turn(ALICE, "mentor", "I need to plan my week")

    assert result.reply.reply == "A measured reply."
    assert result.reply.usage == usage
    manifest = _assistant(store)["context"]["generation_manifest"]
    assert manifest["usage"] == usage
    assert manifest["usage"]["completion_tokens_details"] == {
        "reasoning_tokens": 655
    }
    store.close()


def test_u3_no_usage_reported_records_explicit_absence(tmp_path):
    gen = _ScriptedUsage(lambda prompt, call: ("A reply, unmeasured.", None))
    store = ConversationStore(db_path=tmp_path / "conv.db")
    svc = ConversationService(store, generate_with_usage_fn=gen)
    result = svc.turn(ALICE, "mentor", "I need to plan my week")

    assert result.reply.reply == "A reply, unmeasured."
    assert result.reply.usage is None
    manifest = _assistant(store)["context"]["generation_manifest"]
    # The absence is explicit and attributable: the key is present,
    # null, and the manifest names the provider that was asked.
    assert "usage" in manifest
    assert manifest["usage"] is None
    assert manifest["provider"] == "meta"
    store.close()


def test_u3_text_only_generate_fn_records_absence(tmp_path):
    # A caller-injected text-only generate_fn keeps its contract:
    # it reports no usage, and the manifest records exactly that.
    def text_only(prompt: str, **kwargs) -> str:
        return "Text-only reply."

    store = ConversationStore(db_path=tmp_path / "conv.db")
    svc = ConversationService(store, generate_fn=text_only)
    result = svc.turn(ALICE, "mentor", "I need to plan my week")

    assert result.reply.reply == "Text-only reply."
    manifest = _assistant(store)["context"]["generation_manifest"]
    assert manifest["usage"] is None
    assert manifest["provider"] == "meta"
    store.close()


def test_default_dispatch_is_the_with_usage_twin(tmp_path, monkeypatch):
    # Production wiring: neither fn injected — the reply builder's
    # default must be the with-usage dispatch, so usage is stamped
    # without any caller change.
    usage = {"prompt_tokens": 10, "completion_tokens": 4, "total_tokens": 14}
    seen: list[str] = []

    def fake_default(prompt: str, **kwargs):
        seen.append(prompt)
        return "Default-path reply.", usage

    monkeypatch.setattr(reply_mod, "_default_generate_with_usage", fake_default)
    store = ConversationStore(db_path=tmp_path / "conv.db")
    svc = ConversationService(store)
    result = svc.turn(ALICE, "mentor", "I need to plan my week")

    assert result.reply.reply == "Default-path reply."
    assert len(seen) == 1
    manifest = _assistant(store)["context"]["generation_manifest"]
    assert manifest["usage"] == usage
    store.close()


# ---------------------------------------------------------------------------
# U2: an invocation turn stamps BOTH generations, separately.
# World fixtures mirror test_capability_access.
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


def _world(capacity: float = 10.0) -> dict:
    person = ve_service.create_person(M.PersonCreate(name="Sam Reyes"), ALICE)
    S.upsert_capacity_profile(
        M.CapacityProfileUpsert(
            person_id=person["id"], weekly_capacity_hours=capacity
        ),
        ALICE,
    )
    active = ve_service.create_project(
        M.ProjectCreate(
            title="Existing build",
            status="Active",
            owner_id=person["id"],
            estimated_weekly_hours=5,
        ),
        ALICE,
    )
    a1 = ve_service.create_task(
        M.TaskCreate(
            title="Existing core work",
            project_id=active["id"],
            estimated_hours=20,
            completion_criteria="core work merged",
        ),
        ALICE,
    )
    tier2 = ve_service.create_project(
        M.ProjectCreate(
            title="Tier 2 — Validation trials",
            status="Draft",
            owner_id=person["id"],
        ),
        ALICE,
    )
    t2a = ve_service.create_task(
        M.TaskCreate(
            title="Design the trials",
            project_id=tier2["id"],
            estimated_hours=10,
            completion_criteria="trial plan recorded",
            dependency_ids=[a1["id"]],
        ),
        ALICE,
    )
    ve_service.create_task(
        M.TaskCreate(
            title="Run the trials",
            project_id=tier2["id"],
            estimated_hours=15,
            completion_criteria="trial results recorded",
            dependency_ids=[t2a["id"]],
        ),
        ALICE,
    )
    proposal = TD.assemble_diagnosis(ALICE, tier2["id"])
    return {"person": person, "active": active, "tier2": tier2, "proposal": proposal}


def test_u2_invocation_turn_stamps_both_generations_separately(
    ve_conn, conv_store
):
    w = _world()
    tier2_id = w["tier2"]["id"]
    invoke = (
        "Let me compute that against the record.\n"
        f'[[invoke: temporal.hypothetical {{"project_id": "{tier2_id}", '
        '"deltas": {"capacity_hours_per_week": 20}}]]'
    )
    usage_initial = {"prompt_tokens": 1000, "completion_tokens": 40, "total_tokens": 1040}
    usage_followup = {"prompt_tokens": 1500, "completion_tokens": 30, "total_tokens": 1530}

    def handler(prompt: str, call: int):
        if call == 1:
            return invoke, usage_initial
        assert "Computed capability result" in prompt
        return "The follow-up answer.", usage_followup

    gen = _ScriptedUsage(handler)
    svc = ConversationService(conv_store, generate_with_usage_fn=gen)
    result = svc.turn(
        ALICE,
        "champion",
        "What if I double my weekly hours?",
        conversation_id="cap-u2",
        context={
            "sheet_type": "bench",
            "entity_type": "project",
            "entity_id": tier2_id,
        },
    )
    assert len(gen.prompts) == 2
    assert result.reply.reply == "The follow-up answer."
    assert result.reply.usage == usage_followup

    stored = conv_store.history(ALICE, "cap-u2")
    manifest = stored[-1]["context"]["generation_manifest"]
    # The manifest is the final generation's own fingerprint, and
    # its usage stamp is the FOLLOW-UP generation's figures.
    assert manifest["usage"] == usage_followup
    assert manifest["prompt_sha256"] == _sha(gen.prompts[1])
    # Both generations are stamped, in run order, each with its own
    # fingerprint and its own figures — never merged into a total.
    stamps = manifest["generation_usages"]
    assert [s["role"] for s in stamps] == ["initial", "followup"]
    assert stamps[0]["usage"] == usage_initial
    assert stamps[0]["prompt_sha256"] == _sha(gen.prompts[0])
    assert stamps[1]["usage"] == usage_followup
    assert stamps[1]["prompt_sha256"] == _sha(gen.prompts[1])

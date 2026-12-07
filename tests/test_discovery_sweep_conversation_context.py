"""Discovery conversational context — the sweep call-site wiring (§2 completion).

PR #610 built the §2 exchange resolver into ``discover()`` /
``run_discovery_pass()`` behind optional parameters that default
off, and the sweep's call site supplied neither — so in production
the discovery pass never resolved a conversational exchange. The
sweep now accepts a ``discovery_context_provider`` (the §4 span
provider's plumbing pattern: a per-user callable injected at the
app assembly, never a store import inside the narrative package)
and invokes it inside the discovery pass's consent gate.

These tests pin the wiring contract:

- with consent and a context provider, a sweep cycle resolves
  exchanges for discovery — the §2 widening behaviour (a pair that
  exists only in the visitor's retained words) exercised through
  ``run_sweep_for_user``, not just ``discover()``;
- without consent the provider is never invoked and no exchange
  read occurs — the gate covers the new reads;
- a provider failure is isolated exactly like a pass failure and
  never breaks the sweep;
- the provider threads through ``run_sweep`` (the loop's entry).
"""

from __future__ import annotations

import json

import pytest

from local_ai.activity import ActivityEvent
from local_ai.conversation.store import ConversationStore
from local_ai.narrative import NarrativeStore
from local_ai.narrative import sweep as sweep_module
from local_ai.narrative.refs import SourceRef

USER = "user-1"
SEAT = "mentor"  # the Gardener's archetype id
CID = "conv-1"
SHARED = "project:rare-alpha"


@pytest.fixture()
def narrative(tmp_path):
    return NarrativeStore(db_path=tmp_path / "narrative.db")


@pytest.fixture()
def conversations(tmp_path):
    return ConversationStore(db_path=tmp_path / "conversations.db")


def _say(store, cid, role, body, seat=SEAT):
    store.ensure_conversation(USER, cid)
    return store.append_message(USER, cid, seat, role, body)


def _activity_event(event_id, cid, message_id, seat=SEAT):
    """An activity-log record in its production shape: the
    fellowship conversation_turn line as ``activity_events_for_actor``
    returns it (detail JSON carrying the payload)."""
    detail = json.dumps(
        {
            "summary": "",
            "evidence": "",
            "payload": {"archetype_id": seat, "message_id": message_id},
        }
    )
    return ActivityEvent(
        id=event_id,
        type="conversation_turn",
        entity_type="conversation",
        entity_id=cid,
        related_entity_id=None,
        actor=USER,
        source="fellowship",
        detail=detail,
        created_at="2026-12-01T00:00:00+00:00",
    )


def _thread(store, title, ref_id, *, entity_ref=None):
    ref = SourceRef(kind="event", ref_id=ref_id, evidence_kind="quote")
    thread = store.create_thread(
        USER, origin="user_declared", title=title, evidence_refs=[ref]
    )
    if entity_ref is not None:
        store.annotate_evidence_entities(
            USER, thread.id, {(ref.kind, ref.ref_id): entity_ref}
        )
    store.set_thread_status(USER, thread.id, "active")
    return store.get_thread(USER, thread.id)


def _seed(narrative, conversations):
    """The §2 widening scenario: thread A carries the annotated
    ref; thread B's event layer does NOT — the ref appears only in
    B's visitor words in the retained exchange. On the event layer
    alone there is no pair; exchange resolution creates it."""
    m1 = _say(
        conversations, CID, "user",
        f"I keep circling {SHARED} and my sleep suffers",
    )
    _say(
        conversations, CID, "assistant",
        f"You always avoid {SHARED}; you always avoid rest too",
    )
    _thread(narrative, "Annotated", "evt-1", entity_ref=SHARED)
    m_other = _say(conversations, "conv-2", "user", f"Also {SHARED} again")
    _thread(narrative, "Unannotated", "evt-2")
    events = [
        _activity_event("evt-1", CID, m1["id"]),
        _activity_event("evt-2", "conv-2", m_other["id"]),
    ]
    return events


def _provider(conversations, events, calls=None):
    def provide(user_id):
        if calls is not None:
            calls.append(user_id)
        return conversations, events

    return provide


def _sweep(store, tmp_path, consent, **kwargs):
    log_path = tmp_path / "activity.log"
    if not log_path.exists():
        log_path.write_text("")
    return sweep_module.run_sweep_for_user(
        store,
        USER,
        log_path=log_path,
        generate_fn=None,
        consent_reader=lambda uid: consent,
        **kwargs,
    )


def _discovery_threads(store):
    return [
        thread
        for thread in store.threads_for(USER, limit=None)
        if thread.origin == "steward_proposal"
        and (thread.title or "").startswith("Shared pattern:")
    ]


def test_sweep_without_provider_event_layer_only(narrative, conversations, tmp_path):
    _seed(narrative, conversations)
    result = _sweep(narrative, tmp_path, consent=True)
    assert result.error is None
    assert result.discovery is not None
    # No provider: discovery runs on the event layer alone and the
    # exchange-only pair never forms (the pre-wiring behaviour).
    assert result.discovery["candidates"] == 0
    assert _discovery_threads(narrative) == []


def test_sweep_with_provider_resolves_exchanges(
    narrative, conversations, tmp_path
):
    events = _seed(narrative, conversations)
    calls = []
    result = _sweep(
        narrative,
        tmp_path,
        consent=True,
        discovery_context_provider=_provider(conversations, events, calls),
    )
    assert result.error is None
    assert calls == [USER]
    assert result.discovery is not None
    assert result.discovery["candidates"] == 1
    assert len(result.discovery["proposed_thread_ids"]) == 1
    proposed = _discovery_threads(narrative)
    assert len(proposed) == 1
    assert proposed[0].id == result.discovery["proposed_thread_ids"][0]
    assert proposed[0].status == "nascent"


def test_sweep_provider_never_invoked_without_consent(
    narrative, conversations, tmp_path, monkeypatch
):
    events = _seed(narrative, conversations)
    calls = []
    history_reads = []
    real_history = conversations.history

    def counting_history(*args, **kwargs):
        history_reads.append(args)
        return real_history(*args, **kwargs)

    monkeypatch.setattr(conversations, "history", counting_history)
    result = _sweep(
        narrative,
        tmp_path,
        consent=False,
        discovery_context_provider=_provider(conversations, events, calls),
    )
    assert result.discovery is None
    # The gate covers the new reads: the provider was never invoked
    # and the conversation store was never read.
    assert calls == []
    assert history_reads == []
    assert _discovery_threads(narrative) == []


def test_sweep_provider_failure_is_isolated(narrative, conversations, tmp_path):
    _seed(narrative, conversations)

    def boom(user_id):
        raise RuntimeError("context provider exploded")

    result = _sweep(
        narrative, tmp_path, consent=True, discovery_context_provider=boom
    )
    assert result.error is None
    assert result.discovery == {"error": "discovery pass failed"}
    # The sweep itself completed its pass (cursor committed).
    assert result.offset_after == result.offset_before
    assert _discovery_threads(narrative) == []


def test_run_sweep_threads_provider(narrative, conversations, tmp_path):
    events = _seed(narrative, conversations)
    log_path = tmp_path / "activity.log"
    log_path.write_text("")
    results = sweep_module.run_sweep(
        narrative,
        user_ids=[USER],
        log_path=log_path,
        generate_fn=None,
        consent_reader=lambda uid: True,
        discovery_context_provider=_provider(conversations, events),
    )
    assert results[USER].discovery is not None
    assert results[USER].discovery["candidates"] == 1
    assert len(_discovery_threads(narrative)) == 1

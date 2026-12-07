"""Discovery wiring — the Phase 3 emergent-discovery pass in the sweep.

``narrative/discovery.py`` was implemented and test-verified but
had no production caller: the steward sweep now runs
``run_discovery_pass`` once per user per pass, inside the same
consent gate as recognition, failure-isolated like the other
store-side passes. These tests pin the wiring contract:

- discovery runs under the sweep only with consent; with consent
  absent it never runs and writes nothing;
- its proposals land in the review lifecycle as ordinary ``birth``
  items (nascent ``steward_proposal`` threads) — no new proposal
  kinds, no auto-acceptance;
- a discovery cycle over material spanning multiple conversations
  surfaces a cross-conversation relationship candidate that no
  single-conversation pass produced (the mechanism's designed
  purpose);
- a second sweep pass proposes no duplicate (the coverage dedupe
  sees the standing proposal);
- a discovery failure never breaks the sweep.
"""

from __future__ import annotations

import pytest

from local_ai.narrative import NarrativeStore
from local_ai.narrative import sweep as sweep_module
from local_ai.narrative.discovery import discover
from local_ai.narrative.refs import SourceRef
from local_ai.narrative.review import pending_review_items

USER = "user-1"
SHARED_REF = "project:alpha"


@pytest.fixture()
def store(tmp_path):
    return NarrativeStore(db_path=tmp_path / "narrative.db")


def _thread(store, title, ref, entity_ref=SHARED_REF):
    thread = store.create_thread(
        USER, origin="user_declared", title=title, evidence_refs=[ref]
    )
    store.set_thread_status(USER, thread.id, "active")
    if entity_ref is not None:
        store.annotate_evidence_entities(
            USER, thread.id, {(ref.kind, ref.ref_id): entity_ref}
        )
    return store.get_thread(USER, thread.id)


def _cross_conversation_pair(store):
    """Two active threads whose evidence comes from two different
    conversations, sharing one distinctive entity ref."""
    ref_a = SourceRef(
        kind="event", ref_id="conv-arden:turn-3", evidence_kind="entity_ref"
    )
    ref_b = SourceRef(
        kind="event", ref_id="conv-birch:turn-7", evidence_kind="entity_ref"
    )
    thread_a = _thread(store, "Arden story", ref_a)
    thread_b = _thread(store, "Birch story", ref_b)
    return thread_a, thread_b


def _sweep(store, tmp_path, consent):
    log_path = tmp_path / "activity.log"
    if not log_path.exists():
        log_path.write_text("")
    return sweep_module.run_sweep_for_user(
        store,
        USER,
        log_path=log_path,
        generate_fn=None,
        consent_reader=lambda uid: consent,
    )


def _discovery_threads(store):
    return [
        thread
        for thread in store.threads_for(USER, limit=None)
        if thread.origin == "steward_proposal"
        and (thread.title or "").startswith("Shared pattern:")
    ]


def test_sweep_discovery_proposes_reviewable_birth_with_consent(
    store, tmp_path
):
    thread_a, thread_b = _cross_conversation_pair(store)
    result = _sweep(store, tmp_path, consent=True)
    assert result.error is None
    assert result.discovery is not None
    assert result.discovery["candidates"] == 1
    assert result.discovery["pairs_examined"] == 1
    assert len(result.discovery["proposed_thread_ids"]) == 1
    proposed = _discovery_threads(store)
    assert len(proposed) == 1
    assert proposed[0].id == result.discovery["proposed_thread_ids"][0]
    assert proposed[0].status == "nascent"
    assert {thread_a.id, thread_b.id} != {proposed[0].id}
    # The proposal is an ordinary birth item in the review queue —
    # proposed, never auto-accepted.
    items = pending_review_items(store, USER)
    birth_items = [i for i in items if i.item_kind == "birth"]
    assert any(i.thread_id == proposed[0].id for i in birth_items)


def test_sweep_discovery_never_runs_without_consent(store, tmp_path):
    _cross_conversation_pair(store)
    before = len(store.threads_for(USER, limit=None))
    result = _sweep(store, tmp_path, consent=False)
    assert result.discovery is None
    assert _discovery_threads(store) == []
    assert len(store.threads_for(USER, limit=None)) == before


def test_sweep_discovery_not_called_without_consent(
    store, tmp_path, monkeypatch
):
    _cross_conversation_pair(store)
    calls = []
    real = sweep_module.run_discovery_pass

    def spy(store_, user_id, **kwargs):
        calls.append(user_id)
        return real(store_, user_id, **kwargs)

    monkeypatch.setattr(sweep_module, "run_discovery_pass", spy)
    _sweep(store, tmp_path, consent=False)
    assert calls == []
    _sweep(store, tmp_path, consent=True)
    assert calls == [USER]


def test_cross_conversation_candidate_needs_both_conversations(
    store, tmp_path
):
    # One conversation's material alone: no pair exists, discovery
    # abstains, and the sweep writes no proposal.
    ref_a = SourceRef(
        kind="event", ref_id="conv-arden:turn-3", evidence_kind="entity_ref"
    )
    _thread(store, "Arden story", ref_a)
    alone = discover(store, USER)
    assert alone.candidates == []
    result = _sweep(store, tmp_path, consent=True)
    assert result.discovery is not None
    assert result.discovery["candidates"] == 0
    assert _discovery_threads(store) == []
    # The second conversation's thread arrives: the relationship
    # exists only across the two conversations, and the next sweep
    # cycle surfaces it.
    ref_b = SourceRef(
        kind="event", ref_id="conv-birch:turn-7", evidence_kind="entity_ref"
    )
    _thread(store, "Birch story", ref_b)
    result2 = _sweep(store, tmp_path, consent=True)
    assert result2.discovery["candidates"] == 1
    assert len(_discovery_threads(store)) == 1


def test_sweep_discovery_second_pass_proposes_no_duplicate(
    store, tmp_path
):
    _cross_conversation_pair(store)
    first = _sweep(store, tmp_path, consent=True)
    assert first.discovery["candidates"] == 1
    second = _sweep(store, tmp_path, consent=True)
    assert second.discovery is not None
    assert second.discovery["candidates"] == 0
    assert second.discovery["proposed_thread_ids"] == []
    assert len(_discovery_threads(store)) == 1


def test_sweep_discovery_failure_is_isolated(store, tmp_path, monkeypatch):
    _cross_conversation_pair(store)

    def boom(store_, user_id, **kwargs):
        raise RuntimeError("discovery exploded")

    monkeypatch.setattr(sweep_module, "run_discovery_pass", boom)
    result = _sweep(store, tmp_path, consent=True)
    assert result.error is None
    assert result.discovery == {"error": "discovery pass failed"}
    # The sweep itself completed its pass (cursor committed).
    assert result.offset_after == result.offset_before

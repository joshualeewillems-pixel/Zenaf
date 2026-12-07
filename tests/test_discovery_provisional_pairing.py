"""Discovery over provisional material (founder ruling 2026-12-07).

Discovery must not require prior establishment: nascent and other
provisional threads pair alongside established threads, with their
standing, evidence grades, provenance and uncertainty preserved.
A relationship derived from provisional interpretations remains
provisional; no recursive association manufactures support; and
rejection, currency, erasure and dismissal restrictions hold.

Fixtures are founder-shaped: the live store held 1 active, 0
dormant and 14 nascent threads, so the old active/dormant-only
pairing examined zero pairs over the founder's actual material.
"""

from __future__ import annotations

import pytest

from local_ai.narrative import NarrativeStore
from local_ai.narrative.derivation import birth_signature_from_keys
from local_ai.narrative.discovery import discover, propose, run_discovery_pass
from local_ai.narrative.refs import SourceRef

USER = "user-1"
SHARED = "project:rare-alpha"


@pytest.fixture()
def store(tmp_path):
    return NarrativeStore(db_path=tmp_path / "narrative.db")


def _thread(store, title, ref_id, *, status="nascent", origin="user_declared",
            entity_ref=SHARED):
    ref = SourceRef(kind="event", ref_id=ref_id, evidence_kind="entity_ref")
    thread = store.create_thread(
        USER, origin=origin, title=title, evidence_refs=[ref]
    )
    if entity_ref is not None:
        store.annotate_evidence_entities(
            USER, thread.id, {(ref.kind, ref.ref_id): entity_ref}
        )
    if status != "nascent":
        store.set_thread_status(USER, thread.id, status)
    return store.get_thread(USER, thread.id)


def _founder_store(store):
    """1 active + several nascent (derivation-born style) threads.

    Only the active thread and one nascent thread share the rare
    entity ref; the other nascent threads carry their own refs.
    No verdict has been given on any input.
    """
    active = _thread(store, "Established story", "evt-active", status="active")
    nascent = _thread(
        store, "Provisional story", "evt-nascent",
        origin="steward_proposal",
    )
    others = [
        _thread(
            store, f"Other nascent {i}", f"evt-other-{i}",
            origin="steward_proposal", entity_ref=f"project:other-{i}",
        )
        for i in range(3)
    ]
    return active, nascent, others


def _shared_key_set(store, thread_a, thread_b):
    keys_a = {
        (row.ref_kind, row.ref_id)
        for row in store.evidence_for(USER, thread_a.id)
        if row.entity_ref == SHARED
    }
    keys_b = {
        (row.ref_kind, row.ref_id)
        for row in store.evidence_for(USER, thread_b.id)
        if row.entity_ref == SHARED
    }
    return keys_a, keys_b


# ------------------------------------------------------------ founder fixture

def test_founder_fixture_pass_surfaces_provisional_candidate(store):
    active, nascent, _others = _founder_store(store)
    result = run_discovery_pass(store, USER)
    assert result.candidates == 1
    assert result.pairs_examined > 0
    assert len(result.proposed_thread_ids) == 1
    proposal = store.get_thread(USER, result.proposed_thread_ids[0])
    assert proposal is not None
    assert proposal.status == "nascent"
    assert proposal.origin == "steward_proposal"
    assert proposal.scope.startswith("discovery: threads share")
    # No verdict on any input was required — or given.
    assert store.get_thread(USER, active.id).status == "active"
    assert store.get_thread(USER, nascent.id).status == "nascent"


def test_standing_pin_and_evidence_keys_exact(store):
    active, nascent, _ = _founder_store(store)
    result = discover(store, USER)
    assert len(result.candidates) == 1
    candidate = result.candidates[0]
    assert {candidate.thread_a_id, candidate.thread_b_id} == {
        active.id, nascent.id,
    }
    assert candidate.provisional is True
    assert {candidate.thread_a_status, candidate.thread_b_status} == {
        "active", "nascent",
    }
    # evidence_keys are EXACTLY the shared Tier E evidence rows:
    # one key per shared ref, taken from the inputs' own rows.
    keys_a, keys_b = _shared_key_set(store, active, nascent)
    assert {(k, r) for k, r, _ in candidate.evidence_keys} == keys_a
    assert keys_a and keys_b
    proposed = propose(store, USER, result.candidates)
    assert len(proposed) == 1
    assert "one established, one provisional" in (proposed[0].scope or "")
    assert "provisional until verdict" in (proposed[0].scope or "")
    cited = {
        (row.ref_kind, row.ref_id)
        for row in store.evidence_for(USER, proposed[0].id)
    }
    assert cited == {(k, r) for k, r, _ in candidate.evidence_keys}


def test_both_provisional_scope_wording(store):
    a = _thread(store, "Nascent A", "evt-na", origin="steward_proposal")
    b = _thread(store, "Nascent B", "evt-nb", origin="steward_proposal")
    result = discover(store, USER)
    assert len(result.candidates) == 1
    candidate = result.candidates[0]
    assert candidate.provisional is True
    assert candidate.thread_a_status == candidate.thread_b_status == "nascent"
    proposed = propose(store, USER, result.candidates)
    assert "both provisional (nascent, unverdicted)" in (
        proposed[0].scope or ""
    )
    assert a.id != proposed[0].id and b.id != proposed[0].id


def test_mixed_standing_active_times_nascent(store):
    active = _thread(store, "Active", "evt-a", status="active")
    nascent = _thread(store, "Nascent", "evt-n")
    result = discover(store, USER)
    assert len(result.candidates) == 1
    candidate = result.candidates[0]
    assert candidate.provisional is True
    by_id = {
        candidate.thread_a_id: candidate.thread_a_status,
        candidate.thread_b_id: candidate.thread_b_status,
    }
    assert by_id[active.id] == "active"
    assert by_id[nascent.id] == "nascent"
    proposed = propose(store, USER, result.candidates)
    assert "one established, one provisional" in (proposed[0].scope or "")


def test_standing_reading_distinction_carried(store):
    # An established thread WITH a standing reading vs one with
    # only proposed readings: the distinction rides the candidate.
    ref = SourceRef(kind="event", ref_id="evt-s", evidence_kind="entity_ref")
    active = _thread(store, "With standing", "evt-s", status="active")
    reading = store.propose_reading(
        USER, active.id, author="steward",
        reading={"tensions": ["t"], "open_questions": [], "milestones": []},
        evidence_refs=[ref],
    )
    store.accept_reading(USER, reading.id)
    active = store.get_thread(USER, active.id)
    nascent = _thread(store, "Nascent", "evt-n2")
    result = discover(store, USER)
    assert len(result.candidates) == 1
    candidate = result.candidates[0]
    standing_by_id = {
        candidate.thread_a_id: candidate.thread_a_standing_reading_id,
        candidate.thread_b_id: candidate.thread_b_standing_reading_id,
    }
    assert standing_by_id[active.id] == reading.id
    assert standing_by_id[nascent.id] is None


# ------------------------------------------------------------ dismissal memory

def test_archived_rejected_thread_never_pairs(store):
    _thread(store, "Active", "evt-a", status="active")
    rejected = _thread(store, "Rejected birth", "evt-r", status="active")
    store.set_thread_status(USER, rejected.id, "archived")
    result = discover(store, USER)
    assert result.candidates == []
    assert result.pairs_examined == 0


def test_dismissed_pair_signature_is_skipped(store):
    _thread(store, "Active", "evt-a", status="active")
    _thread(store, "Nascent", "evt-n")
    first = discover(store, USER)
    assert len(first.candidates) == 1
    signature = birth_signature_from_keys(
        f"{kind}:{ref_id}"
        for kind, ref_id, _ in first.candidates[0].evidence_keys
    )
    store.record_dismissal(USER, kind="thread_birth", signature=signature)
    second = discover(store, USER)
    assert second.candidates == []
    # Both threads still stand eligible — the dismissal, not a
    # status change, is what skipped the pair.
    assert second.pairs_examined == 1


# ------------------------------------------------------------ readings context

def _propose_reading(store, thread, ref_id):
    ref = SourceRef(kind="event", ref_id=ref_id, evidence_kind="entity_ref")
    return store.propose_reading(
        USER, thread.id, author="steward",
        reading={"tensions": ["t"], "open_questions": [], "milestones": []},
        evidence_refs=[ref],
    )


def test_current_proposed_readings_are_context_not_evidence(store):
    a = _thread(store, "A", "evt-a", status="active")
    b = _thread(store, "B", "evt-b")
    reading_a = _propose_reading(store, a, "evt-a")
    reading_b = _propose_reading(store, b, "evt-b")
    result = discover(store, USER)
    assert len(result.candidates) == 1
    candidate = result.candidates[0]
    assert set(candidate.context_reading_ids) == {reading_a.id, reading_b.id}
    # Context never enters evidence, and never moves the score.
    assert candidate.score == 1.0
    cited_ref_ids = {ref_id for _, ref_id, _ in candidate.evidence_keys}
    assert reading_a.id not in cited_ref_ids
    assert reading_b.id not in cited_ref_ids
    proposed = propose(store, USER, result.candidates)
    scope = proposed[0].scope or ""
    assert "interpretations cited as context only, not evidence" in scope
    assert reading_a.id in scope and reading_b.id in scope


def test_superseded_and_rejected_readings_never_context(store):
    a = _thread(store, "A", "evt-a", status="active")
    b = _thread(store, "B", "evt-b")
    old = _propose_reading(store, a, "evt-a")
    new = _propose_reading(store, a, "evt-a")
    # Organic supersession: a change record retires `old` in
    # favour of `new` while `old`'s stored status stays proposed —
    # currency, not raw status, must decide.
    store.record_change(
        USER, a.id, kind="extended",
        evidence_refs=[
            SourceRef(kind="event", ref_id="evt-a2", evidence_kind="entity_ref")
        ],
        prior_reading_id=old.id, new_reading_id=new.id,
    )
    rejected = _propose_reading(store, b, "evt-b")
    store.reject_reading(USER, rejected.id)
    result = discover(store, USER)
    assert len(result.candidates) == 1
    candidate = result.candidates[0]
    # B carries no CURRENT proposed reading, so no context at all;
    # the organically superseded reading never appears either.
    assert candidate.context_reading_ids == ()
    assert old.id not in candidate.context_reading_ids


def test_current_successor_reading_is_context_superseded_is_not(store):
    a = _thread(store, "A", "evt-a", status="active")
    b = _thread(store, "B", "evt-b")
    old = _propose_reading(store, a, "evt-a")
    new = _propose_reading(store, a, "evt-a")
    store.record_change(
        USER, a.id, kind="extended",
        evidence_refs=[
            SourceRef(kind="event", ref_id="evt-a2", evidence_kind="entity_ref")
        ],
        prior_reading_id=old.id, new_reading_id=new.id,
    )
    reading_b = _propose_reading(store, b, "evt-b")
    result = discover(store, USER)
    assert len(result.candidates) == 1
    candidate = result.candidates[0]
    assert set(candidate.context_reading_ids) == {new.id, reading_b.id}
    assert old.id not in candidate.context_reading_ids


# ------------------------------------------------------------ recursion discipline

def test_discovery_proposal_never_pairs_and_nothing_is_upgraded(store):
    a = _thread(store, "A", "evt-a", status="active")
    b = _thread(store, "B", "evt-b")
    reading_b = _propose_reading(store, b, "evt-b")
    before_evidence = {
        t.id: [row.id for row in store.evidence_for(USER, t.id)]
        for t in (a, b)
    }
    first = discover(store, USER)
    assert len(first.candidates) == 1
    proposed = propose(store, USER, first.candidates)
    assert len(proposed) == 1
    proposal = proposed[0]
    # Even with its borrowed evidence annotated with the shared
    # entity ref, the discovery proposal is not a pairing input.
    store.annotate_evidence_entities(
        USER, proposal.id,
        {(k, r): SHARED for k, r, _ in first.candidates[0].evidence_keys},
    )
    second = discover(store, USER)
    assert second.candidates == []
    # Only the original pair was examined — the proposal paired
    # with nothing — and the original pair is not re-proposed.
    assert second.pairs_examined == 1
    # No thread's or reading's status moved; no new evidence rows
    # appeared on the inputs; the proposal cites the same Tier E
    # rows the candidate carried.
    assert store.get_thread(USER, a.id).status == "active"
    assert store.get_thread(USER, b.id).status == "nascent"
    assert store.get_thread(USER, proposal.id).status == "nascent"
    assert store.readings_for(USER, b.id)[0].status == reading_b.status
    for t in (a, b):
        assert [
            row.id for row in store.evidence_for(USER, t.id)
        ] == before_evidence[t.id]
    proposal_rows = store.evidence_for(USER, proposal.id)
    assert {(row.ref_kind, row.ref_id) for row in proposal_rows} == {
        (k, r) for k, r, _ in first.candidates[0].evidence_keys
    }

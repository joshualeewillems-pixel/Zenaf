"""Discovery meaning signals (founder approval in principle, 2026-12-07).

The governing direction's §7 prescribes comparison by shared
entity refs, shared distinctive tokens, and strand similarity;
discovery historically implemented only refs. Two prescribed
signals now feed the EXISTING assessment over discovery's own
pairing universe: token cohesion at thread grain (derivation's
≥2-distinctive-token bar over the threads' cited visitor words)
and reading-payload overlap (tensions / open questions across
the inputs' current readings, §8.2 recognition-grounded
candidacy).

Discipline pinned here: association is not corroboration — a
meaning signal selects a pair for assessment and contributes
NOTHING to score, rarity, or standing; the proposal cites Tier E
rows, never the similarity; support counts DISTINCT cited
evidence, with retellings of the same material collapsed to one
line (§5.6), so shared source lineage never inflates support;
dismissal, coverage, currency, consent, and the correspondence
outlet's established-universe behaviour are all unchanged.

Fixtures are the meaning-audit's two verified live clusters
(discovery-meaning-capacity-audit-2026-12-07, Part B §4): three
threads birthed from substantially identical visitor material
(daunting work / creative strength / website business), and two
threads over one dripping-tap matter.
"""

from __future__ import annotations

import pytest

from local_ai.conversation.store import ConversationStore
from local_ai.fellowship.events import FellowshipEvent
from local_ai.narrative import NarrativeStore
from local_ai.narrative import sweep as sweep_module
from local_ai.narrative.derivation import birth_signature_from_keys
from local_ai.narrative.discovery import (
    _live_threads,
    discover,
    propose,
    run_discovery_pass,
)
from local_ai.narrative.refs import SourceRef

USER = "user-1"
SEAT = "mentor"


@pytest.fixture()
def narrative(tmp_path):
    return NarrativeStore(db_path=tmp_path / "narrative.db")


@pytest.fixture()
def conversations(tmp_path):
    return ConversationStore(db_path=tmp_path / "conversations.db")


def _say(store, cid, role, body, seat=SEAT):
    store.ensure_conversation(USER, cid)
    return store.append_message(USER, cid, seat, role, body)


def _event(event_id, cid, message_id):
    return FellowshipEvent(
        id=event_id, kind="conversation_turn", user_id=USER,
        entity_type="conversation", entity_id=cid,
        evidence_text="", summary="",
        payload={"archetype_id": SEAT, "message_id": message_id},
        created_at="2026-11-21T00:00:00+00:00",
    )


def _thread(store, title, ref_id, *, entity_ref=None, status="nascent",
            origin="steward_proposal"):
    ref = SourceRef(kind="event", ref_id=ref_id, evidence_kind="quote")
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


def _reading(store, thread, ref_id, tensions, questions=()):
    ref = SourceRef(kind="event", ref_id=ref_id, evidence_kind="quote")
    return store.propose_reading(
        USER, thread.id, author="steward",
        reading={
            "tensions": list(tensions),
            "open_questions": list(questions),
            "milestones": [],
        },
        evidence_refs=[ref],
    )


# ------------------------------------------------------------ work cluster
#
# Three conversations carrying substantially the SAME visitor
# material (the audit's verified cluster: threads #2/#3/#6 on
# staging). Each thread cites one event from its own conversation
# and its rows are annotated with that conversation's own ref —
# refs exist but are never shared, exactly as on staging.

_WORK_1 = (
    "My work is daunting. I never get any sleep, and I'm "
    "financially impoverished regardless of how hard I work."
)
_WORK_2 = (
    "My work is daunting. I never get any sleep, and I'm "
    "financially impoverished no matter how hard I work."
)
_WORK_3 = (
    "My work is daunting. I never get enough sleep, and I'm "
    "financially impoverished regardless of how hard I work."
)
_WORK_PLAN = (
    "The thing is, I'm good at creative stuff. I've come up with "
    "a plan to start a website business."
)


def _work_cluster(narrative, conversations):
    threads = []
    events = []
    for i, opener in enumerate((_WORK_1, _WORK_2, _WORK_3), start=1):
        cid = f"conv-w{i}"
        m1 = _say(conversations, cid, "user", opener)
        _say(conversations, cid, "assistant", "I hear you.")
        _say(conversations, cid, "user", _WORK_PLAN)
        _say(conversations, cid, "assistant", "Noted.")
        thread = _thread(
            narrative, f"Work telling {i}", f"evt-w{i}",
            entity_ref=f"conversation:talk-w{i}",
        )
        threads.append(thread)
        events.append(_event(f"evt-w{i}", cid, m1["id"]))
    return threads, events


def test_work_cluster_surfaces_by_token_cohesion(narrative, conversations):
    threads, events = _work_cluster(narrative, conversations)
    result = discover(
        narrative, USER,
        conversation_store=conversations, activity_events=events,
    )
    assert result.pairs_examined == 3
    assert len(result.candidates) == 3
    pairs = {
        frozenset((c.thread_a_id, c.thread_b_id))
        for c in result.candidates
    }
    assert pairs == {
        frozenset((threads[0].id, threads[1].id)),
        frozenset((threads[0].id, threads[2].id)),
        frozenset((threads[1].id, threads[2].id)),
    }
    for candidate in result.candidates:
        # Candidacy came from the words alone: no shared refs, and
        # the meaning match contributed NOTHING to the score.
        assert candidate.candidacy_signals == ("token_cohesion",)
        assert candidate.shared_entity_refs == ()
        assert candidate.score == 0.0
        assert len(candidate.shared_tokens) >= 2
        assert "daunt" in candidate.shared_tokens
        # Provisional in, provisional out.
        assert candidate.provisional is True


def test_work_cluster_support_counts_shared_lineage_once(
    narrative, conversations
):
    _threads, events = _work_cluster(narrative, conversations)
    result = discover(
        narrative, USER,
        conversation_store=conversations, activity_events=events,
    )
    assert len(result.candidates) == 3
    for candidate in result.candidates:
        # Two cited records (one per input) — but they are
        # retellings of substantially the same material, so the
        # pair's support is ONE distinct line, not two, and the
        # shared lineage is on the record.
        assert candidate.support_cited == 2
        assert candidate.support_distinct == 1
        assert candidate.shared_lineage is True
    proposed = propose(narrative, USER, result.candidates)
    assert len(proposed) == 3
    for thread in proposed:
        assert thread.status == "nascent"
        assert thread.origin == "steward_proposal"
        scope = thread.scope or ""
        assert scope.startswith("discovery: threads share")
        assert "token cohesion" in scope
        assert "shared lineage counted once" in scope
        assert "not themselves evidence" in scope


def test_work_cluster_needs_the_exchange_read(narrative, conversations):
    # Without a conversation store there are no cited visitor
    # words to compare: the token signal is honestly absent (the
    # same absence the exchange-ref channel has), and with no
    # readings either, discovery abstains.
    _work_cluster(narrative, conversations)
    result = discover(narrative, USER)
    assert result.candidates == []
    assert result.abstained is True


def test_work_cluster_second_pass_is_noop(narrative, conversations):
    _threads, events = _work_cluster(narrative, conversations)
    first = run_discovery_pass(
        narrative, USER,
        conversation_store=conversations, activity_events=events,
    )
    assert len(first.proposed_thread_ids) == 3
    second = run_discovery_pass(
        narrative, USER,
        conversation_store=conversations, activity_events=events,
    )
    assert second.candidates == 0
    assert second.proposed_thread_ids == []


def test_dismissed_meaning_pair_stays_dismissed(narrative, conversations):
    threads, events = _work_cluster(narrative, conversations)
    first = discover(
        narrative, USER,
        conversation_store=conversations, activity_events=events,
    )
    target = next(
        c for c in first.candidates
        if {c.thread_a_id, c.thread_b_id}
        == {threads[0].id, threads[1].id}
    )
    signature = birth_signature_from_keys(
        f"{kind}:{ref_id}" for kind, ref_id, _ in target.evidence_keys
    )
    narrative.record_dismissal(
        USER, kind="thread_birth", signature=signature
    )
    second = discover(
        narrative, USER,
        conversation_store=conversations, activity_events=events,
    )
    remaining = {
        frozenset((c.thread_a_id, c.thread_b_id))
        for c in second.candidates
    }
    assert len(second.candidates) == 2
    assert frozenset((threads[0].id, threads[1].id)) not in remaining


# ------------------------------------------------------------ tap cluster
#
# Two conversations over one dripping-tap matter (the audit's
# threads #4/#5). Their readings' tensions are near-identical in
# different words, and their visitor words cohere — both meaning
# signals fire.

_TAP_1A = "I need to fix the dripping tap this weekend and I keep putting it off."
_TAP_1B = "The part is cheap. It's the getting under the sink I dread."
_TAP_2A = "The dripping tap again — Saturday morning, then, under the sink."
_TAP_2B = "The part is cheap, I just dread getting under there."


def _tap_cluster(narrative, conversations):
    m1 = _say(conversations, "conv-t1", "user", _TAP_1A)
    _say(conversations, "conv-t1", "assistant", "Mm.")
    _say(conversations, "conv-t1", "user", _TAP_1B)
    m2 = _say(conversations, "conv-t2", "user", _TAP_2A)
    _say(conversations, "conv-t2", "assistant", "Mm.")
    _say(conversations, "conv-t2", "user", _TAP_2B)
    t1 = _thread(
        narrative, "Fixing the dripping tap", "evt-t1",
        entity_ref="conversation:talk-t1",
    )
    t2 = _thread(
        narrative, "under sink Saturday morning", "evt-t2",
        entity_ref="conversation:talk-t2",
    )
    r1 = _reading(
        narrative, t1, "evt-t1",
        tensions=[
            "cheap part vs dreading under sink",
            "need to fix vs putting off",
        ],
        questions=["when will I actually do it?"],
    )
    r2 = _reading(
        narrative, t2, "evt-t2",
        tensions=["part cheap vs dread under sink"],
        questions=["what is stopping me?"],
    )
    events = [
        _event("evt-t1", "conv-t1", m1["id"]),
        _event("evt-t2", "conv-t2", m2["id"]),
    ]
    return t1, t2, r1, r2, events


def test_tap_cluster_surfaces_by_both_meaning_signals(
    narrative, conversations
):
    t1, t2, r1, r2, events = _tap_cluster(narrative, conversations)
    result = discover(
        narrative, USER,
        conversation_store=conversations, activity_events=events,
    )
    assert len(result.candidates) == 1
    candidate = result.candidates[0]
    assert {candidate.thread_a_id, candidate.thread_b_id} == {t1.id, t2.id}
    assert candidate.candidacy_signals == (
        "token_cohesion", "reading_payload_overlap",
    )
    assert candidate.score == 0.0
    assert set(candidate.overlap_reading_ids) == {r1.id, r2.id}
    # The readings are context: neither reading id is cited as
    # evidence; the citation is the Tier E event rows.
    cited_ref_ids = {ref_id for _, ref_id, _ in candidate.evidence_keys}
    assert cited_ref_ids == {"evt-t1", "evt-t2"}
    assert r1.id not in cited_ref_ids and r2.id not in cited_ref_ids
    proposed = propose(narrative, USER, result.candidates)
    scope = proposed[0].scope or ""
    assert "reading-payload overlap" in scope
    assert "context, not evidence" in scope
    assert "not corroboration" in scope


# ------------------------------------------------- payload-only candidacy
#
# Interpretation similarity over DISTINCT, unrelated evidence:
# the pair surfaces for examination, and gains NOTHING from the
# similarity — score stays 0.0 and support is exactly the
# distinct cited evidence, no more.


def test_payload_overlap_alone_surfaces_without_support_inflation(narrative):
    p = _thread(narrative, "Workshop story", "evt-p", origin="user_declared")
    q = _thread(narrative, "Harbour story", "evt-q", origin="user_declared")
    rp = _reading(
        narrative, p, "evt-p",
        tensions=["control vs surrender in the workshop"],
    )
    rq = _reading(
        narrative, q, "evt-q",
        tensions=["surrender vs control at the harbour"],
    )
    result = discover(narrative, USER)
    assert len(result.candidates) == 1
    candidate = result.candidates[0]
    assert candidate.candidacy_signals == ("reading_payload_overlap",)
    # The similarity itself is worth nothing: no refs, no score,
    # and support is the two distinct cited records — the two
    # overlapping interpretations add no support of their own.
    assert candidate.score == 0.0
    assert candidate.support_cited == 2
    assert candidate.support_distinct == 2
    assert candidate.shared_lineage is False
    assert {(k, r) for k, r, _ in candidate.evidence_keys} == {
        ("event", "evt-p"), ("event", "evt-q"),
    }
    assert set(candidate.overlap_reading_ids) == {rp.id, rq.id}
    proposed = propose(narrative, USER, result.candidates)
    assert "not corroboration" in (proposed[0].scope or "")


def test_payload_citation_counts_a_shared_record_once(narrative):
    # Both threads cite the SAME underlying event, and both
    # readings rest on it: the record is one line of support,
    # however many interpretations cite it.
    r = _thread(narrative, "First telling", "evt-shared", origin="user_declared")
    s = _thread(narrative, "Second telling", "evt-shared", origin="user_declared")
    _reading(
        narrative, r, "evt-shared",
        tensions=["control vs surrender in the workshop"],
    )
    _reading(
        narrative, s, "evt-shared",
        tensions=["surrender vs control at the harbour"],
    )
    result = discover(narrative, USER)
    assert len(result.candidates) == 1
    candidate = result.candidates[0]
    assert candidate.candidacy_signals == ("reading_payload_overlap",)
    assert [(k, rid) for k, rid, _ in candidate.evidence_keys] == [
        ("event", "evt-shared")
    ]
    assert candidate.support_cited == 1
    assert candidate.support_distinct == 1


def test_history_readings_never_ground_payload_candidacy(narrative):
    # A superseded reading is history: its tensions cannot select
    # a pair, however much they resemble another thread's.
    p = _thread(narrative, "Workshop story", "evt-p", origin="user_declared")
    q = _thread(narrative, "Harbour story", "evt-q", origin="user_declared")
    old = _reading(
        narrative, p, "evt-p",
        tensions=["control vs surrender in the workshop"],
    )
    new = _reading(
        narrative, p, "evt-p",
        tensions=["an entirely different preoccupation with ceramics"],
    )
    narrative.record_change(
        USER, p.id, kind="extended",
        evidence_refs=[
            SourceRef(kind="event", ref_id="evt-p2", evidence_kind="quote")
        ],
        prior_reading_id=old.id, new_reading_id=new.id,
    )
    _reading(
        narrative, q, "evt-q",
        tensions=["surrender vs control at the harbour"],
    )
    result = discover(narrative, USER)
    assert result.candidates == []


# ------------------------------------------- correspondence width preserved
#
# The new signals feed discovery's own universe only. The
# assessment over an explicitly supplied universe — the
# established set recognition's correspondence outlet consumes —
# is exactly the pre-integration assessment: the work cluster's
# material produces no candidate there.


def test_supplied_universe_assessment_is_unchanged(narrative, conversations):
    threads, events = _work_cluster(narrative, conversations)
    for thread in threads:
        narrative.set_thread_status(USER, thread.id, "active")
    supplied = discover(
        narrative, USER,
        threads=_live_threads(narrative, USER),
        conversation_store=conversations, activity_events=events,
    )
    assert supplied.candidates == []
    assert supplied.pairs_examined == 3
    own = discover(
        narrative, USER,
        conversation_store=conversations, activity_events=events,
    )
    assert len(own.candidates) == 3


# ------------------------------------------------------------- consent gate
#
# Through the production sweep path: with consent closed, the
# discovery pass never runs and no meaning-signal candidacy is
# produced; with consent open, the payload candidate is proposed
# as an ordinary reviewable birth.


def _sweep(narrative, tmp_path, consent):
    log_path = tmp_path / "activity.log"
    if not log_path.exists():
        log_path.write_text("")
    return sweep_module.run_sweep_for_user(
        narrative,
        USER,
        log_path=log_path,
        generate_fn=None,
        consent_reader=lambda uid: consent,
    )


def test_sweep_consent_gates_meaning_candidacy(narrative, tmp_path):
    p = _thread(narrative, "Workshop story", "evt-p", origin="user_declared")
    q = _thread(narrative, "Harbour story", "evt-q", origin="user_declared")
    _reading(
        narrative, p, "evt-p",
        tensions=["control vs surrender in the workshop"],
    )
    _reading(
        narrative, q, "evt-q",
        tensions=["surrender vs control at the harbour"],
    )
    closed = _sweep(narrative, tmp_path, consent=False)
    assert closed.discovery is None
    assert [
        t for t in narrative.threads_for(USER, limit=None)
        if (t.title or "").startswith("Shared pattern:")
    ] == []
    opened = _sweep(narrative, tmp_path, consent=True)
    assert opened.discovery is not None
    assert opened.discovery["candidates"] == 1
    assert len(opened.discovery["proposed_thread_ids"]) == 1

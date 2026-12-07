"""Discovery conversational context (§2, founder ruling 2026-12-07).

Retrospective discovery and the evidence-access path must read the
retained conversational exchanges and meeting material behind a
thread's evidence — in place, with speaker attribution and the
visitor-words / seat-expression typing preserved. A seat's
statement is evidence of its expression, never evidence about the
visitor; nothing is copied into a parallel store.
"""

from __future__ import annotations

import sqlite3

import pytest

from local_ai.conversation.meeting import MeetingService, MeetingStore
from local_ai.conversation.store import ConversationStore
from local_ai.fellowship.events import FellowshipEvent
from local_ai.narrative import NarrativeStore
from local_ai.narrative.conversational_context import (
    SEAT_EXPRESSION,
    VISITOR_WORDS,
    resolve_meeting_segments,
    resolve_thread_exchanges,
    resolve_thread_meeting_segments,
    traverse_developmental_chain,
)
from local_ai.narrative.discovery import discover, propose
from local_ai.narrative.refs import SourceRef

USER = "user-1"
SEAT = "mentor"  # the Gardener's archetype id (a SEAT_JURISDICTIONS key)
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


def _event(event_id, cid, message_id, seat=SEAT, kind="conversation_turn"):
    return FellowshipEvent(
        id=event_id, kind=kind, user_id=USER,
        entity_type="conversation", entity_id=cid,
        evidence_text="", summary="",
        payload={"archetype_id": seat, "message_id": message_id},
        created_at="2026-12-01T00:00:00+00:00",
    )


def _thread(store, title, ref_id, *, entity_ref=None, status="active"):
    ref = SourceRef(kind="event", ref_id=ref_id, evidence_kind="quote")
    thread = store.create_thread(USER, origin="user_declared", title=title,
                                 evidence_refs=[ref])
    if entity_ref is not None:
        store.annotate_evidence_entities(
            USER, thread.id, {(ref.kind, ref.ref_id): entity_ref}
        )
    if status != "nascent":
        store.set_thread_status(USER, thread.id, status)
    return store.get_thread(USER, thread.id)


def _seed_exchange(conversations):
    """visitor cites the shared ref; the seat replies about it."""
    m1 = _say(conversations, CID, "user",
              f"I keep circling {SHARED} and my sleep suffers")
    m2 = _say(conversations, CID, "assistant",
              f"You always avoid {SHARED}; you always avoid rest too")
    m3 = _say(conversations, CID, "user", "That is not right — I rested Tuesday")
    m4 = _say(conversations, CID, "assistant", "Noted. Tuesday counts.")
    return m1, m2, m3, m4


# ------------------------------------------------------- exchange resolution

def test_exchange_resolution_typed_segments_and_envelopes(narrative, conversations):
    m1, m2, _m3, _m4 = _seed_exchange(conversations)
    thread = _thread(narrative, "Sleep story", "evt-1", entity_ref=SHARED)
    resolutions = resolve_thread_exchanges(
        narrative, USER, thread.id, conversations, [_event("evt-1", CID, m1["id"])]
    )
    assert len(resolutions) == 1
    segments = resolutions[0].segments
    by_id = {s.message_id: s for s in segments}
    visitor = by_id[m1["id"]]
    assert visitor.typing == VISITOR_WORDS
    assert visitor.speaker == "visitor"
    seat = by_id[m2["id"]]
    assert seat.typing == SEAT_EXPRESSION
    assert seat.speaker == SEAT
    assert seat.role == "assistant"
    env_v = visitor.envelope()
    assert env_v.speaker_or_author == "visitor"
    assert env_v.source_ids == (m1["id"],)
    assert env_v.about_target == CID
    env_s = seat.envelope()
    assert env_s.speaker_or_author == SEAT
    assert env_s.content == m2["body"]


def test_seat_assertion_never_visitor_evidence(narrative, conversations):
    m1, m2, _m3, _m4 = _seed_exchange(conversations)
    thread = _thread(narrative, "Sleep story", "evt-1", entity_ref=SHARED)
    resolutions = resolve_thread_exchanges(
        narrative, USER, thread.id, conversations, [_event("evt-1", CID, m1["id"])]
    )
    resolution = resolutions[0]
    # The seat's "you always avoid X" text is scanned for NOTHING:
    # visitor refs come only from the visitor's own message, once
    # (dedupe by message id — the event layer carries the same words).
    assert resolution.visitor_entity_refs() == (SHARED,)
    seat_segments = resolution.seat_segments
    assert seat_segments and all(
        s.typing == SEAT_EXPRESSION for s in seat_segments
    )
    # No Tier E ref is ever produced for a seat message: every
    # segment's envelope is provenance for the segment, and the
    # discovery evidence keys (below) cite only the event row.
    other = _thread(narrative, "Other story", "evt-2")
    m_other = _say(conversations, "conv-2", "user", f"Also {SHARED} again")
    result = discover(
        narrative, USER,
        conversation_store=conversations,
        activity_events=[
            _event("evt-1", CID, m1["id"]),
            _event("evt-2", "conv-2", m_other["id"]),
        ],
    )
    assert len(result.candidates) == 1
    candidate = result.candidates[0]
    cited_ids = {ref_id for _k, ref_id, _e in candidate.evidence_keys}
    assert cited_ids <= {"evt-1", "evt-2"}
    assert m2["id"] not in cited_ids
    # Seat expression rides as context only: ids + typing, no body.
    assert candidate.exchange_context
    for entry in candidate.exchange_context:
        assert entry.typing == SEAT_EXPRESSION
        assert entry.seat_archetype_id == SEAT
    proposed = propose(narrative, USER, result.candidates)
    scope = proposed[0].scope or ""
    assert "seat expression context (seat_expression, not evidence)" in scope
    assert m2["body"] not in scope  # context carries ids, never transcript text


def test_exchange_linkage_widens_pairing_and_marks_provenance(
    narrative, conversations
):
    # Thread A carries the annotated ref; thread B's event layer
    # does NOT — the ref appears only in B's visitor words in the
    # retained exchange. Without exchanges: no pair. With: pair,
    # marked exchange-resolved.
    m1, _m2, _m3, _m4 = _seed_exchange(conversations)
    _thread(narrative, "Annotated", "evt-1", entity_ref=SHARED)
    m_other = _say(conversations, "conv-2", "user", f"Also {SHARED} again")
    _thread(narrative, "Unannotated", "evt-2")
    events = [
        _event("evt-1", CID, m1["id"]),
        _event("evt-2", "conv-2", m_other["id"]),
    ]
    assert discover(narrative, USER).candidates == []
    result = discover(
        narrative, USER, conversation_store=conversations,
        activity_events=events,
    )
    assert len(result.candidates) == 1
    candidate = result.candidates[0]
    assert candidate.shared_entity_refs == (SHARED,)
    assert candidate.exchange_resolved_refs == (SHARED,)
    assert candidate.score == 1.0
    # Cited evidence is the underlying Tier E event row, not a
    # message id and not seat text.
    assert {(k, r) for k, r, _e in candidate.evidence_keys} == {
        ("event", "evt-1")
    } or {(k, r) for k, r, _e in candidate.evidence_keys} == {
        ("event", "evt-2")
    }


def test_no_copy_pin(narrative, conversations, tmp_path):
    m1, m2, _m3, _m4 = _seed_exchange(conversations)
    _thread(narrative, "Annotated", "evt-1", entity_ref=SHARED)
    m_other = _say(conversations, "conv-2", "user", f"Also {SHARED} again")
    _thread(narrative, "Unannotated", "evt-2")
    events = [
        _event("evt-1", CID, m1["id"]),
        _event("evt-2", "conv-2", m_other["id"]),
    ]
    conn = sqlite3.connect(str(tmp_path / "narrative.db"))
    tables_before = {
        r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )
    }
    result = discover(
        narrative, USER, conversation_store=conversations,
        activity_events=events,
    )
    proposed = propose(narrative, USER, result.candidates)
    tables_after = {
        r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )
    }
    assert tables_after == tables_before
    # No transcript body was written into any narrative row of the
    # proposal: its stored fields carry refs/ids only.
    proposal = proposed[0]
    stored_text = " ".join(
        str(v) for v in proposal.to_dict().values() if isinstance(v, str)
    )
    for row in narrative.evidence_for(USER, proposal.id):
        stored_text += " " + row.note + " " + row.ref_id
    assert m1["body"] not in stored_text
    assert m2["body"] not in stored_text
    assert m_other["body"] not in stored_text


# ------------------------------------------------------------- four-beat chain

def _reading_and_claims(narrative, conversations, *, corrected: bool):
    m1, m2, m3, m4 = _seed_exchange(conversations)
    thread = _thread(narrative, "Sleep story", "evt-1", entity_ref=SHARED)
    ref = SourceRef(kind="event", ref_id="evt-1", evidence_kind="quote")
    reading = narrative.propose_reading(
        USER, thread.id, author=SEAT,
        reading={"tensions": ["avoidance"], "open_questions": [],
                 "milestones": []},
        evidence_refs=[ref],
    )
    claims = []
    if corrected:
        claim_ref = SourceRef(
            kind="claim", ref_id="claim-1", evidence_kind="quote"
        )
        # Attach the claim through the store's tier-checked path by
        # proposing a second reading citing it, then mark corrected
        # (the same record friction's O2 reads: status "corrected").
        narrative.propose_reading(
            USER, thread.id, author=SEAT,
            reading={"tensions": ["t"], "open_questions": [],
                     "milestones": []},
            evidence_refs=[claim_ref],
        )
        claims = [{
            "id": "claim-1", "status": "corrected",
            "created_at": "2026-12-02T00:00:00+00:00",
            "updated_at": "2026-12-02T01:00:00+00:00",
        }]
    events = [_event("evt-1", CID, m1["id"])]
    return thread, reading, claims, events, (m1, m2, m3, m4)


def test_chain_all_four_beats(narrative, conversations):
    thread, reading, claims, events, (m1, m2, m3, m4) = _reading_and_claims(
        narrative, conversations, corrected=True
    )
    chain = traverse_developmental_chain(
        narrative, USER, thread.id, reading.id, conversations, events,
        claims=claims,
    )
    assert [b.beat for b in chain] == [1, 2, 3, 4]
    assert all(not b.absent for b in chain)
    b1, b2, b3, b4 = chain
    assert b1.message_id == m2["id"] and b1.typing == SEAT_EXPRESSION
    assert b1.speaker == SEAT
    assert b2.message_id == m3["id"] and b2.typing == VISITOR_WORDS
    assert b3.source_ref == {
        "kind": "claim", "ref_id": "claim-1", "evidence_kind": "quote",
    }
    assert b4.message_id == m4["id"] and b4.typing == SEAT_EXPRESSION
    # The reading is Tier I context on every beat, never a beat's ref.
    assert all(b.reading_id == reading.id for b in chain)
    assert all(
        (b.source_ref or {}).get("ref_id") != reading.id for b in chain
    )


def test_chain_correction_absent_never_inferred(narrative, conversations):
    thread, reading, claims, events, (m1, m2, m3, m4) = _reading_and_claims(
        narrative, conversations, corrected=False
    )
    chain = traverse_developmental_chain(
        narrative, USER, thread.id, reading.id, conversations, events,
        claims=claims,
    )
    assert [b.beat for b in chain] == [1, 2, 3, 4]
    assert chain[2].absent is True
    assert chain[2].source_ref is None
    # The visitor's disagreeing response (beat 2) did NOT become a
    # correction by tone or position; the other beats stay intact.
    assert chain[0].message_id == m2["id"]
    assert chain[1].message_id == m3["id"]
    assert chain[3].message_id == m4["id"]


# ------------------------------------------------------------------- meetings

@pytest.fixture()
def meeting_service(tmp_path):
    conversations = ConversationStore(db_path=tmp_path / "conv.db")
    meetings = MeetingStore(db_path=tmp_path / "meetings.db")
    return MeetingService(conversations, meetings)


def _seed_meeting(meeting_service):
    svc = meeting_service
    cid = "meeting-mentor-1-run-1"
    svc.meetings.create_encounter(
        run_id="run-1", user_id=USER, archetype_id=SEAT, keystone_index=1,
        run_number=1, conversation_id=cid, status="complete",
        finalized_at="2026-12-01T00:00:00Z",
    )
    svc.conversations.ensure_conversation(USER, cid)
    svc.conversations.append_message(
        USER, cid, SEAT, "user", "In meetings I go quiet first",
        via_meeting=True,
    )
    svc.conversations.append_message(
        USER, cid, SEAT, "voice", "You withdraw when pressed",
        via_meeting=True,
    )
    return cid


def test_meeting_segments_via_claim_ref(narrative, meeting_service):
    _seed_meeting(meeting_service)
    claim_id = "meeting-mentor-1:impression:none:run1"
    ref = SourceRef(kind="claim", ref_id=claim_id, evidence_kind="quote")
    thread = narrative.create_thread(
        USER, origin="user_declared", title="Meeting story",
        evidence_refs=[ref],
    )
    segments = resolve_thread_meeting_segments(
        narrative, USER, thread.id, meeting_service=meeting_service
    )
    assert len(segments) == 2
    visitor, seat = segments
    assert visitor.typing == VISITOR_WORDS and visitor.speaker == "visitor"
    assert seat.typing == SEAT_EXPRESSION and seat.speaker == SEAT
    # Direct resolver agrees, and seat text is never visitor evidence.
    direct = resolve_meeting_segments(
        USER, meeting_service=meeting_service, claim_ref_id=claim_id
    )
    assert [s.message_id for s in direct] == [s.message_id for s in segments]


def test_meeting_segments_via_meeting_completed_event(narrative, meeting_service):
    cid = _seed_meeting(meeting_service)
    event = FellowshipEvent(
        id="evt-meet", kind="meeting_completed", user_id=USER,
        entity_type="meeting", entity_id=cid, evidence_text="", summary="",
        payload={"archetype_id": SEAT, "keystone_index": 1},
        created_at="2026-12-01T00:00:00+00:00",
    )
    ref = SourceRef(kind="event", ref_id="evt-meet", evidence_kind="quote")
    thread = narrative.create_thread(
        USER, origin="user_declared", title="Meeting story",
        evidence_refs=[ref],
    )
    segments = resolve_thread_meeting_segments(
        narrative, USER, thread.id, meeting_service=meeting_service,
        events=[event],
    )
    assert len(segments) == 2
    assert {s.typing for s in segments} == {VISITOR_WORDS, SEAT_EXPRESSION}

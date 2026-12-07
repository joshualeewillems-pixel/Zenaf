"""Noting disposition semantics (founder ruling 2026-12-07).

The ruling answered the noting lifecycle verification's Findings
A/B (consensus sitting Q2): a verdict must have a functional
consequence for subsequent intelligence, not merely change the
note's label. Each clause is pinned here against the EXISTING
mechanisms it was mapped onto — no new store, no new verdict
architecture:

1. KEPT — a kept note (and its linked reading's material) stays
   eligible for the existing expression paths (pencil context,
   obligation gate) through their status reads, gated by the
   same consent/provenance/standing checks as everything else.
2. CORRECTION — correcting a note establishes a successor
   note/reading over the same evidence; the original stands
   superseded in an inspectable trajectory.
3. DISMISSAL — the dismissed interpretation is withdrawn from
   every expression path INCLUDING via its linked reading
   (rejected through the existing transition), dismissal memory
   prevents equivalent reproposal on unchanged grounds, and the
   underlying evidence + unrelated understandings are untouched.
4. UNRESOLVED — stays unresolved, reconsideration available; a
   verdicted-held note is exempt from the §6 expiry bound (the
   bound governs UNEXAMINED material), while unexamined material
   still expires exactly as before.
5. MODALITY — acceptance never upgrades the material's nature:
   the linked reading stays a seat-authored proposal, a kept
   objection renders as an objection (verbatim), never as its
   conclusion.

Seeding follows tests/test_noting_inbox_review.py (the capture
writer against a temp NarrativeStore with a stub event
resolver); the pencil item builder is driven directly with a
stub evidence-text resolver.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from local_ai.narrative import review as steward_review
from local_ai.narrative.context import (
    _pencil_item_for_thread,
    _render_pencil_block,
)
from local_ai.narrative.currency import derive_currency
from local_ai.narrative.noting import NotingCaptureWriter
from local_ai.narrative.obligation_gate import gather_candidates
from local_ai.narrative.refs import SourceRef
from local_ai.narrative.store import NarrativeStore

USER = "u-noting-disposition"
CONVO = "disposition-convo"
SEAT = "champion"
VERBATIM = "I keep circling back to the orchard decision."


@pytest.fixture()
def store(tmp_path):
    return NarrativeStore(tmp_path / "narrative.db")


@pytest.fixture()
def writer(store):
    return NotingCaptureWriter(
        store, event_resolver=lambda u, c, m: f"evt-{m}"
    )


def capture(writer, *, notes, user_msg="m-user-1", reply_msg="m-reply-1",
            event="evt-m-user-1", convo=CONVO):
    return writer.capture_turn(
        user_id=USER,
        conversation_id=convo,
        archetype_id=SEAT,
        notes=notes,
        user_message_id=user_msg,
        reply_message_id=reply_msg,
        turn_event_id=event,
    )


def _held_row(store, held_id):
    rows = store.held_notes_for(USER, include_expired=True)
    return next(r for r in rows if r["id"] == held_id)


def _pencil(store, thread_id):
    thread = store.get_thread(USER, thread_id)
    return _pencil_item_for_thread(
        store, USER, thread,
        evidence_text_resolver=lambda event_id: VERBATIM,
    )


def _arc_subjects(store):
    subjects, _tid, _refs, _candidates = gather_candidates(
        store, USER, conversation_id=CONVO, archetype_id=SEAT
    )
    return subjects


def _verdict(store, held_id, verdict, **kwargs):
    return steward_review.apply_verdict(
        store, USER, f"note:{held_id}", verdict, **kwargs
    )


def _past_bound(store, held_id):
    past = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
    store._conn.execute(
        "UPDATE held_notes SET expires_at = ? WHERE id = ?",
        (past, held_id),
    )
    store._conn.commit()


# -- Clause 1: KEPT eligibility -------------------------------------------------


def test_kept_objection_stays_in_pencil_objection_slot(store, writer):
    summary = capture(writer, notes=[
        {"kind": "recognition", "statement": "Circling a decision"},
        {"kind": "objection", "message_id": "m-user-1"},
    ])
    thread_id = summary["encounter_thread_id"]
    objection_id = summary["held_note_ids"][1]

    item = _pencil(store, thread_id)
    assert item is not None and item["objection_quote"] == VERBATIM

    _verdict(store, objection_id, "accepted")
    assert _held_row(store, objection_id)["status"] == "kept"
    # Kept material remains eligible: the objection still
    # expresses (previously, keeping it REMOVED this path — the
    # verification's Finding A asymmetry).
    item = _pencil(store, thread_id)
    assert item is not None and item["objection_quote"] == VERBATIM


def test_kept_recognition_stays_in_gate_subjects(store, writer):
    summary = capture(writer, notes=[
        {"kind": "recognition", "statement": "Circling a decision"},
    ])
    held_id = summary["held_note_ids"][0]
    assert "Circling a decision" in _arc_subjects(store)
    _verdict(store, held_id, "accepted")
    assert "Circling a decision" in _arc_subjects(store)


def test_kept_note_is_not_extinguished_by_its_born_bound(store):
    thread = store.create_thread(
        USER, origin="steward_proposal", title="Encounter",
        evidence_refs=[SourceRef(kind="event", ref_id="evt-1",
                                 evidence_kind="quote")],
    )
    past = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
    held = store.add_held_note(
        USER, thread.id, conversation_id=CONVO, archetype_id=SEAT,
        kind="recognition", statement="Kept past its bound",
        author=SEAT, expires_at=past,
    )
    store.set_held_note_status(USER, held["id"], "kept")
    # The bound governs material still held; a decided note is
    # read through the expression statuses regardless of it.
    rows = store.held_notes_for(
        USER, thread.id, statuses=("held", "kept")
    )
    assert [r["id"] for r in rows] == [held["id"]]
    assert store.expire_held_notes(USER) == 0


# -- Clause 5: MODALITY preservation ---------------------------------------------


def test_acceptance_preserves_the_readings_modality(store, writer):
    summary = capture(writer, notes=[
        {"kind": "recognition", "statement": "Possibly circling a decision"},
    ])
    thread_id = summary["encounter_thread_id"]
    held_id = summary["held_note_ids"][0]
    reading_id = summary["reading_ids"][0]
    standing_before = store.get_thread(USER, thread_id).standing_reading_id

    _verdict(store, held_id, "accepted")

    # The reading is NOT accepted: it stays the seat's proposal,
    # the thread's standing pointer unmoved — the kept material
    # expresses AS what it is.
    readings = store.readings_for(USER, thread_id)
    assert [r.status for r in readings if r.id == reading_id] == ["proposed"]
    assert store.get_thread(USER, thread_id).standing_reading_id == (
        standing_before
    )
    currency = derive_currency(
        store.get_thread(USER, thread_id),
        readings,
        store.changes_for(USER, thread_id),
    )
    assert currency[reading_id].placement == "current"
    # And the pencil renders it as the seat's own words, framed
    # as a possibility the seat noticed — never as system fact.
    item = _pencil(store, thread_id)
    assert item is not None
    assert item["recognition"] == "Possibly circling a decision"
    block = _render_pencil_block("Valen", [item], 0)
    assert 'own recognition, in its own words: "Possibly circling' in block


def test_kept_objection_renders_as_objection_never_conclusion(store, writer):
    summary = capture(writer, notes=[
        {"kind": "recognition", "statement": "Circling a decision"},
        {"kind": "objection", "message_id": "m-user-1"},
    ])
    thread_id = summary["encounter_thread_id"]
    _verdict(store, summary["held_note_ids"][1], "accepted")
    item = _pencil(store, thread_id)
    block = _render_pencil_block("Valen", [item], 0)
    # The objection travels under its own framing — the visitor's
    # verbatim words marked AS an objection.
    assert f'visitor objection, verbatim: "{VERBATIM}"' in block


# -- Clause 3: DISMISSAL ----------------------------------------------------------


def test_dismissed_recognition_withdrawn_from_pencil_and_gate(store, writer):
    summary = capture(writer, notes=[
        {"kind": "recognition", "statement": "Withdraw me"},
    ])
    thread_id = summary["encounter_thread_id"]
    held_id = summary["held_note_ids"][0]
    assert _pencil(store, thread_id)["recognition"] == "Withdraw me"
    assert "Withdraw me" in _arc_subjects(store)

    _verdict(store, held_id, "rejected")

    # Withdrawn from affirmative use on BOTH paths — including
    # via the linked reading (the verification's Finding B gap:
    # the statement kept expressing through its still-proposed
    # reading after the note was dismissed).
    assert _pencil(store, thread_id) is None
    assert "Withdraw me" not in _arc_subjects(store)
    # The underlying evidence is NOT erased.
    assert store.evidence_for(USER, thread_id)


def test_dismissal_leaves_unrelated_understandings_untouched(store, writer):
    first = capture(writer, notes=[
        {"kind": "recognition", "statement": "First take"},
    ])
    second = capture(
        writer,
        notes=[{"kind": "recognition", "statement": "Second take"}],
        user_msg="m-user-2", reply_msg="m-reply-2", event="evt-m-user-2",
    )
    thread_id = second["encounter_thread_id"]

    _verdict(store, first["held_note_ids"][0], "rejected")

    readings = {
        r.id: r for r in store.readings_for(USER, thread_id)
    }
    assert readings[first["reading_ids"][0]].status == "rejected"
    assert readings[second["reading_ids"][0]].status == "proposed"
    item = _pencil(store, thread_id)
    assert item is not None and item["recognition"] == "Second take"
    subjects = _arc_subjects(store)
    assert "Second take" in subjects and "First take" not in subjects


def test_dismissed_recognition_not_reproposed_on_unchanged_grounds(
    store, writer
):
    summary = capture(writer, notes=[
        {"kind": "recognition", "statement": "Same old reading"},
    ])
    _verdict(store, summary["held_note_ids"][0], "rejected")

    # Same statement, same turn evidence: suppressed before any
    # side effect — no new note, no new reading, no change.
    again = capture(writer, notes=[
        {"kind": "recognition", "statement": "Same old reading"},
    ])
    assert again["suppressed_notes"] == 1
    assert again["held_note_ids"] == []
    assert again["reading_ids"] == []
    assert len(store.held_notes_for(USER, include_expired=True)) == 1

    # A different statement on the same evidence is a different
    # interpretation: it lands.
    different = capture(writer, notes=[
        {"kind": "recognition", "statement": "A genuinely different take"},
    ])
    assert different["suppressed_notes"] == 0
    assert len(different["held_note_ids"]) == 1

    # The same statement on NEW evidence (a later turn) also
    # lands: the dismissal binds the grounds, not the topic.
    new_turn = capture(
        writer,
        notes=[{"kind": "recognition", "statement": "Same old reading"}],
        user_msg="m-user-2", reply_msg="m-reply-2", event="evt-m-user-2",
    )
    assert new_turn["suppressed_notes"] == 0
    assert len(new_turn["held_note_ids"]) == 1


def test_dismissed_objection_not_renoted_on_same_message(store, writer):
    summary = capture(writer, notes=[
        {"kind": "objection", "message_id": "m-user-0"},
    ])
    _verdict(store, summary["held_note_ids"][0], "rejected")

    again = capture(writer, notes=[
        {"kind": "objection", "message_id": "m-user-0"},
    ])
    assert again["suppressed_notes"] == 1
    assert again["held_note_ids"] == []

    other = capture(writer, notes=[
        {"kind": "objection", "message_id": "m-user-9"},
    ])
    assert other["suppressed_notes"] == 0
    assert len(other["held_note_ids"]) == 1


def test_dismissal_without_evidence_records_no_fingerprint(store):
    writer = NotingCaptureWriter(store, event_resolver=lambda u, c, m: None)
    summary = capture(
        writer, notes=[{"kind": "objection", "message_id": "m-gone"}],
        event=None,
    )
    held_id = summary["held_note_ids"][0]
    assert _held_row(store, held_id)["evidence_ref_id"] is None
    # No evidence ref, no fingerprint: the rejection lands and
    # writes no dismissal row (none is invented).
    _verdict(store, held_id, "rejected")
    assert store.dismissals_for(USER) == []


# -- Clause 2: CORRECTION ----------------------------------------------------------


def test_correction_establishes_successor_and_preserves_trajectory(
    store, writer
):
    summary = capture(writer, notes=[
        {"kind": "recognition", "statement": "First take"},
    ])
    thread_id = summary["encounter_thread_id"]
    held_id = summary["held_note_ids"][0]
    reading_id = summary["reading_ids"][0]

    result = _verdict(
        store, held_id, "corrected", correction="Second, corrected take"
    )

    # The original stands superseded — in the trajectory, not
    # deleted, not edited.
    assert _held_row(store, held_id)["status"] == "superseded"
    assert _held_row(store, held_id)["statement"] == "First take"
    # The successor is a fresh pending proposal carrying the
    # corrected statement, returned as the verdict's item.
    assert result.status == "held"
    successor_id = result.item_id.split(":", 1)[1]
    assert successor_id != held_id
    successor = _held_row(store, successor_id)
    assert successor["status"] == "held"
    assert successor["statement"] == "Second, corrected take"
    assert successor["thread_id"] == thread_id
    # Successor reading over the same evidence; original reading
    # superseded; currency derives the trajectory.
    readings = {r.id: r for r in store.readings_for(USER, thread_id)}
    assert readings[reading_id].status == "superseded"
    successor_reading = readings[successor["reading_id"]]
    assert successor_reading.status == "proposed"
    assert successor_reading.reading["recognition"] == (
        "Second, corrected take"
    )
    assert successor_reading.evidence_refs == readings[reading_id].evidence_refs
    currency = derive_currency(
        store.get_thread(USER, thread_id),
        list(readings.values()),
        store.changes_for(USER, thread_id),
    )
    assert currency[reading_id].placement == "history"
    assert currency[successor_reading.id].placement == "current"
    # Subsequent expression uses the successor.
    item = _pencil(store, thread_id)
    assert item is not None
    assert item["recognition"] == "Second, corrected take"
    # The verdict log records the correction against the original.
    verdicts = store.verdicts_for(USER, item_kind="note")
    assert [(v.item_id, v.verdict) for v in verdicts] == [
        (held_id, "corrected")
    ]
    # The review queue holds the successor, not the original.
    pending = [
        i.item_id
        for i in steward_review.pending_review_items(store, USER)
        if i.item_kind == "note"
    ]
    assert pending == [f"note:{successor_id}"]


def test_correction_of_objection_carries_its_evidence(store, writer):
    summary = capture(writer, notes=[
        {"kind": "objection", "message_id": "m-user-0"},
    ])
    held_id = summary["held_note_ids"][0]
    result = _verdict(
        store, held_id, "corrected",
        correction="The objection is about the timeline",
    )
    successor = _held_row(store, result.item_id.split(":", 1)[1])
    assert successor["kind"] == "objection"
    assert successor["statement"] == "The objection is about the timeline"
    assert successor["cited_message_id"] == "m-user-0"
    assert successor["evidence_ref_id"] == "evt-m-user-0"
    assert successor["reading_id"] is None
    assert _held_row(store, held_id)["status"] == "superseded"


def test_correction_requires_pending_note_and_a_statement(store, writer):
    summary = capture(writer, notes=[
        {"kind": "recognition", "statement": "Correctable"},
    ])
    held_id = summary["held_note_ids"][0]
    with pytest.raises(ValueError):
        _verdict(store, held_id, "corrected", correction="   ")
    with pytest.raises(ValueError, match="no pending review item"):
        _verdict(store, "hld-nope", "corrected", correction="New text")
    # A decided note is no longer pending: it cannot be corrected
    # (its own successor path was the decision itself).
    _verdict(store, held_id, "accepted")
    with pytest.raises(ValueError, match="no pending review item"):
        _verdict(store, held_id, "corrected", correction="New text")
    # "corrected" is a notes-only verdict.
    with pytest.raises(ValueError):
        steward_review.apply_verdict(
            store, USER, "reading:whatever", "corrected",
            correction="New text",
        )


def test_correct_route(tmp_path, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    import api.routes.steward_review_routes as review_routes
    from api.routes.auth_routes import get_current_user

    store = NarrativeStore(db_path=tmp_path / "narrative.db")
    try:
        writer = NotingCaptureWriter(
            store, event_resolver=lambda u, c, m: f"evt-{m}"
        )
        summary = writer.capture_turn(
            user_id=USER, conversation_id=CONVO, archetype_id=SEAT,
            notes=[{"kind": "recognition", "statement": "Route take"}],
            user_message_id="m-user-1", reply_message_id="m-reply-1",
            turn_event_id="evt-m-user-1",
        )
        held_id = summary["held_note_ids"][0]
    finally:
        store.close()

    app = FastAPI()
    app.include_router(review_routes.router)
    app.dependency_overrides[get_current_user] = lambda: {"id": USER}
    monkeypatch.setattr(
        review_routes,
        "get_narrative_store",
        lambda: NarrativeStore(db_path=tmp_path / "narrative.db"),
    )
    client = TestClient(app, raise_server_exceptions=False)

    resp = client.post(
        f"/steward/review/note/{held_id}/correct",
        json={"statement": "Route-corrected take"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["item_kind"] == "note"
    assert body["status"] == "held"
    assert body["item_id"] != f"note:{held_id}"
    assert body["payload"]["statement"] == "Route-corrected take"

    empty = client.post(
        f"/steward/review/note/{body['item_id'].split(':', 1)[1]}/correct",
        json={"statement": "  "},
    )
    assert empty.status_code == 400
    unknown = client.post(
        "/steward/review/note/nope/correct",
        json={"statement": "New text"},
    )
    assert unknown.status_code == 404


# -- Clause 4: UNRESOLVED + the expiry bound ---------------------------------------


def test_unresolved_note_survives_its_bound_and_stays_reconsiderable(
    store, writer
):
    summary = capture(writer, notes=[
        {"kind": "recognition", "statement": "Still thinking it over"},
    ])
    held_id = summary["held_note_ids"][0]
    _verdict(store, held_id, "unresolved")
    _past_bound(store, held_id)

    # Examined material is exempt from the bound: the note stays
    # in the live read set and in the review queue, and the sweep
    # does not flip it.
    assert [r["id"] for r in store.held_notes_for(USER)] == [held_id]
    pending = [
        i.item_id
        for i in steward_review.pending_review_items(store, USER)
        if i.item_kind == "note"
    ]
    assert pending == [f"note:{held_id}"]
    assert store.expire_held_notes(USER) == 0
    assert _held_row(store, held_id)["status"] == "held"

    # Reconsideration remains available: a later verdict lands.
    _verdict(store, held_id, "accepted")
    assert _held_row(store, held_id)["status"] == "kept"


def test_unexamined_note_still_expires_at_the_bound(store, writer):
    """The contrast case for the exemption: §6's bound is
    untouched for material that was never examined."""
    summary = capture(writer, notes=[
        {"kind": "recognition", "statement": "Never looked at"},
    ])
    held_id = summary["held_note_ids"][0]
    _past_bound(store, held_id)
    assert store.held_notes_for(USER) == []
    assert store.expire_held_notes(USER) == 1
    assert _held_row(store, held_id)["status"] == "expired"

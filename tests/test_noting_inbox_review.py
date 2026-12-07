"""Noting -> inbox (audit Domain 2 C3, consensus Tranche 2 item 3).

Held notes land in the steward review queue as a tenth review
kind, ``note``, following the diagnosis kind precedent (PR #553):

- enumeration: live (held, unexpired) notes appear as proposals
  with the seat's interpretation (``statement``) and the resolved
  verbatim visitor quote (``evidence_quote``) as SEPARATE payload
  fields; expired and decided notes do not enumerate.
- verdicts record through the generic verdict log plus the one
  new held-note status transition: accept = kept, reject =
  dismissed, unresolve = back to held.
- DISPOSITION SEMANTICS (founder ruling 2026-12-07, answering
  consensus sitting Q2 — originally the verdict decided the
  note itself only): acceptance keeps the note eligible for
  expression but does NOT accept the linked reading (modality
  preservation); rejection withdraws the linked reading
  (rejected through the existing transition) and records
  dismissal memory; neither verdict promotes/dissolves the
  encounter thread. The full per-clause pins live in
  tests/test_noting_disposition_semantics.py.

Seeding follows tests/test_noting_store.py (the capture writer
against a temp NarrativeStore with a stub event resolver); the
verbatim-quote resolver in narrative/context.py is monkeypatched
so tests never touch the activity log.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from local_ai.narrative import review as steward_review
from local_ai.narrative.noting import NotingCaptureWriter
from local_ai.narrative.refs import SourceRef
from local_ai.narrative.store import NarrativeStore

USER = "u-noting-inbox"
OTHER = "u-noting-inbox-other"
CONVO = "inbox-convo"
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


@pytest.fixture(autouse=True)
def _verbatim_resolver(monkeypatch):
    monkeypatch.setattr(
        "local_ai.narrative.context._resolve_event_evidence_text",
        lambda event_id: VERBATIM if event_id else None,
    )


def capture(writer, *, notes, user_msg="m-user-1", reply_msg="m-reply-1",
            event="evt-m-user-1"):
    return writer.capture_turn(
        user_id=USER,
        conversation_id=CONVO,
        archetype_id=SEAT,
        notes=notes,
        user_message_id=user_msg,
        reply_message_id=reply_msg,
        turn_event_id=event,
    )


def _note_items(store, user=USER):
    return [
        item
        for item in steward_review.pending_review_items(store, user)
        if item.item_kind == "note"
    ]


def _held_row(store, held_id, user=USER):
    rows = store.held_notes_for(user, include_expired=True)
    return next(r for r in rows if r["id"] == held_id)


# -- enumeration --------------------------------------------------------------


def test_recognition_note_enumerates_with_evidence_separate(store, writer):
    summary = capture(
        writer,
        notes=[{"kind": "recognition",
                "statement": "The visitor is circling a decision"}],
    )
    items = _note_items(store)
    assert len(items) == 1
    item = items[0]
    held_id = summary["held_note_ids"][0]
    assert item.item_id == f"note:{held_id}"
    assert item.surface == "queue_card"
    assert item.status == "held"
    assert item.thread_id == summary["encounter_thread_id"]
    payload = item.payload
    # Interpretation and verbatim evidence are separate fields.
    assert payload["statement"] == "The visitor is circling a decision"
    assert payload["evidence_quote"] == VERBATIM
    assert payload["statement"] != payload["evidence_quote"]
    assert payload["kind"] == "recognition"
    assert payload["author"] == SEAT
    assert payload["archetype_id"] == SEAT
    assert payload["conversation_id"] == CONVO
    assert payload["reading_id"] == summary["reading_ids"][0]
    assert payload["created_at"]
    assert payload["expires_at"]


def test_objection_note_enumerates_with_quote_and_citation(store, writer):
    capture(writer, notes=[{"kind": "objection", "message_id": "m-user-0"}])
    items = _note_items(store)
    assert len(items) == 1
    payload = items[0].payload
    assert payload["kind"] == "objection"
    # Objections carry no seat statement; the visitor's words are
    # the content, in their own separate field.
    assert payload["statement"] == ""
    assert payload["evidence_quote"] == VERBATIM
    assert payload["cited_message_id"] == "m-user-0"
    assert payload["reading_id"] is None


def test_unresolvable_evidence_enumerates_without_quote(store, writer, monkeypatch):
    monkeypatch.setattr(
        "local_ai.narrative.context._resolve_event_evidence_text",
        lambda event_id: None,
    )
    capture(
        writer,
        notes=[{"kind": "recognition", "statement": "No quote available"}],
    )
    items = _note_items(store)
    assert len(items) == 1
    assert items[0].payload["statement"] == "No quote available"
    assert items[0].payload["evidence_quote"] is None


def test_expired_notes_do_not_enumerate(store, writer):
    capture(
        writer,
        notes=[{"kind": "recognition", "statement": "Live note"}],
    )
    thread_id = store.open_encounter_for(USER, CONVO, SEAT)["thread_id"]
    past = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
    store.add_held_note(
        USER, thread_id, conversation_id=CONVO, archetype_id=SEAT,
        kind="recognition", statement="Already past bound",
        author=SEAT, expires_at=past,
    )
    items = _note_items(store)
    assert [i.payload["statement"] for i in items] == ["Live note"]


def test_recognition_note_is_not_double_presented_as_reading(store, writer):
    summary = capture(
        writer,
        notes=[{"kind": "recognition", "statement": "One moment, one card"}],
    )
    items = steward_review.pending_review_items(store, USER)
    reading_items = [i for i in items if i.item_kind == "reading"]
    # The seat-authored reading is not itself a review item, so the
    # noted moment appears exactly once — as the note.
    assert reading_items == []
    assert len([i for i in items if i.item_kind == "note"]) == 1
    assert summary["reading_ids"]


def test_other_users_notes_do_not_enumerate(store, writer):
    capture(
        writer,
        notes=[{"kind": "recognition", "statement": "Not yours"}],
    )
    assert _note_items(store, user=OTHER) == []


# -- verdicts: the note itself only -------------------------------------------


def test_accept_keeps_note_only(store, writer):
    summary = capture(
        writer,
        notes=[{"kind": "recognition", "statement": "Keep this one"}],
    )
    held_id = summary["held_note_ids"][0]
    thread_id = summary["encounter_thread_id"]
    reading_id = summary["reading_ids"][0]
    thread_before = store.get_thread(USER, thread_id)

    result = steward_review.apply_verdict(
        store, USER, f"note:{held_id}", "accepted"
    )
    assert result.status == "kept"
    assert _held_row(store, held_id)["status"] == "kept"
    # Decided notes leave the pending queue.
    assert _note_items(store) == []
    # MODALITY PRESERVATION (ruling 2026-12-07): acceptance does
    # NOT accept the linked reading — it stays the seat's
    # proposal — and the encounter thread is untouched (not
    # promoted).
    readings = store.readings_for(USER, thread_id)
    assert [r.status for r in readings if r.id == reading_id] == ["proposed"]
    thread_after = store.get_thread(USER, thread_id)
    assert thread_after.status == thread_before.status
    # The verdict is in the generic log under kind "note".
    verdicts = store.verdicts_for(USER, item_kind="note")
    assert [(v.item_id, v.verdict) for v in verdicts] == [
        (held_id, "accepted")
    ]


def test_reject_dismisses_note_and_withdraws_reading(store, writer):
    """Updated to the founder's noting disposition ruling
    (2026-12-07), which superseded this test's original
    strict-boundary pin: dismissal now withdraws the dismissed
    interpretation from affirmative conversational use — the
    linked reading is rejected through the existing transition —
    and records dismissal memory. The thread itself is still NOT
    dissolved/archived by the note verdict, and the verbatim
    evidence stays."""
    summary = capture(
        writer,
        notes=[{"kind": "recognition", "statement": "Dismiss this one"}],
    )
    held_id = summary["held_note_ids"][0]
    thread_id = summary["encounter_thread_id"]
    reading_id = summary["reading_ids"][0]

    result = steward_review.apply_verdict(
        store, USER, f"note:{held_id}", "rejected"
    )
    assert result.status == "dismissed"
    assert _held_row(store, held_id)["status"] == "dismissed"
    assert _note_items(store) == []
    # WITHDRAWAL: the linked reading is rejected, so every
    # currency-based expression path drops the interpretation.
    readings = store.readings_for(USER, thread_id)
    assert [r.status for r in readings if r.id == reading_id] == ["rejected"]
    # The thread is NOT dissolved/archived by the note verdict,
    # and the verbatim evidence rows stay (dismissal erases
    # nothing).
    assert store.get_thread(USER, thread_id).status != "archived"
    assert store.evidence_for(USER, thread_id)
    # DISMISSAL MEMORY: the equivalent interpretation is on
    # record as dismissed over its cited evidence.
    from local_ai.narrative.derivation import note_signature_from_fields

    assert store.is_dismissed(
        USER,
        kind="note",
        signature=note_signature_from_fields(
            thread_id, "recognition", "Dismiss this one",
            ["event:evt-m-user-1"],
        ),
    )
    verdicts = store.verdicts_for(USER, item_kind="note")
    assert [(v.item_id, v.verdict) for v in verdicts] == [
        (held_id, "rejected")
    ]


def test_unresolve_returns_note_to_held_and_records(store, writer):
    summary = capture(
        writer,
        notes=[{"kind": "recognition", "statement": "Not yet decided"}],
    )
    held_id = summary["held_note_ids"][0]
    result = steward_review.apply_verdict(
        store, USER, f"note:{held_id}", "unresolved"
    )
    assert result.status == "held"
    assert _held_row(store, held_id)["status"] == "held"
    # Still pending: the note remains in the queue.
    assert [i.item_id for i in _note_items(store)] == [f"note:{held_id}"]
    verdicts = store.verdicts_for(USER, item_kind="note")
    assert [(v.item_id, v.verdict) for v in verdicts] == [
        (held_id, "unresolved")
    ]


def test_decided_note_stops_feeding_held_readers(store, writer):
    """held_notes_for's live set is what the pre-verdict readers
    consume; a decided note leaves it (the mechanical consequence
    of the status transition, not a change to either reader)."""
    summary = capture(
        writer,
        notes=[{"kind": "recognition", "statement": "Decide me"}],
    )
    held_id = summary["held_note_ids"][0]
    assert len(store.held_notes_for(USER)) == 1
    steward_review.apply_verdict(store, USER, f"note:{held_id}", "accepted")
    assert store.held_notes_for(USER) == []


def test_set_held_note_status_rejects_unknown_status_and_note(store):
    thread = store.create_thread(
        USER, origin="steward_proposal", title="Encounter",
        evidence_refs=[SourceRef(kind="event", ref_id="evt-1",
                                 evidence_kind="quote")],
    )
    future = (datetime.now(timezone.utc) + timedelta(days=7)).isoformat()
    held = store.add_held_note(
        USER, thread.id, conversation_id=CONVO, archetype_id=SEAT,
        kind="recognition", statement="Direct", author=SEAT,
        expires_at=future,
    )
    with pytest.raises(ValueError):
        store.set_held_note_status(USER, held["id"], "expired")
    with pytest.raises(ValueError):
        store.set_held_note_status(USER, "hld-nope", "kept")
    with pytest.raises(ValueError):
        store.set_held_note_status(OTHER, held["id"], "kept")
    updated = store.set_held_note_status(USER, held["id"], "kept")
    assert updated["status"] == "kept"


# -- routes (kind-generic verdicts; correction has its own route,
#    pinned in test_noting_disposition_semantics.py) ---------------------------


def _route_client(tmp_path, monkeypatch, user=USER):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    import api.routes.steward_review_routes as review_routes
    from api.routes.auth_routes import get_current_user

    app = FastAPI()
    app.include_router(review_routes.router)
    app.dependency_overrides[get_current_user] = lambda: {"id": user}
    monkeypatch.setattr(
        review_routes,
        "get_narrative_store",
        lambda: NarrativeStore(db_path=tmp_path / "narrative.db"),
    )
    return TestClient(app, raise_server_exceptions=False)


def _route_store(tmp_path):
    return NarrativeStore(db_path=tmp_path / "narrative.db")


def test_route_lists_and_verdicts_note(tmp_path, monkeypatch):
    store = _route_store(tmp_path)
    try:
        writer = NotingCaptureWriter(
            store, event_resolver=lambda u, c, m: f"evt-{m}"
        )
        summary = capture(writer, notes=[
            {"kind": "recognition", "statement": "Route-visible note"}
        ])
        held_id = summary["held_note_ids"][0]
    finally:
        store.close()

    client = _route_client(tmp_path, monkeypatch)
    resp = client.get("/steward/review")
    assert resp.status_code == 200
    notes = [
        i for i in resp.json()["items"] if i["item_kind"] == "note"
    ]
    assert len(notes) == 1
    assert notes[0]["item_id"] == f"note:{held_id}"
    assert notes[0]["payload"]["statement"] == "Route-visible note"
    assert notes[0]["payload"]["evidence_quote"] == VERBATIM

    resp = client.post(f"/steward/review/note/{held_id}/accept")
    assert resp.status_code == 200
    assert resp.json()["status"] == "kept"
    resp = client.get("/steward/review")
    assert [
        i for i in resp.json()["items"] if i["item_kind"] == "note"
    ] == []


def test_route_unknown_and_foreign_note_ids_are_404(tmp_path, monkeypatch):
    store = _route_store(tmp_path)
    try:
        writer = NotingCaptureWriter(
            store, event_resolver=lambda u, c, m: f"evt-{m}"
        )
        summary = capture(writer, notes=[
            {"kind": "recognition", "statement": "Mine only"}
        ])
        held_id = summary["held_note_ids"][0]
    finally:
        store.close()

    client = _route_client(tmp_path, monkeypatch)
    unknown = client.post("/steward/review/note/nope/accept")
    assert unknown.status_code == 404
    foreign_client = _route_client(tmp_path, monkeypatch, user=OTHER)
    foreign = foreign_client.post(f"/steward/review/note/{held_id}/accept")
    assert foreign.status_code == 404
    assert foreign.json() == unknown.json()
    # And the note is untouched.
    store = _route_store(tmp_path)
    try:
        assert _held_row(store, held_id)["status"] == "held"
    finally:
        store.close()

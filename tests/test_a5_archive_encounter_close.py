"""A5 — archive disposition closes the encounter (founder ruling,
2026-12-07).

The ruling: "Archive disposition may close the encounter through the
existing close-out mechanism. It does not close the relationship,
settle unresolved narrative material, establish acceptance or
extinguish longer-lived threads. Reopening may begin a new encounter
within the continuing narrative."

These tests drive the real disposition route (POST
/conversation/disposition, action ``archive``) against a temp
ConversationStore + NarrativeStore, with encounters opened through
the real NotingCaptureWriter. Each test pins one clause of the
ruling. The close itself must be the existing
``NarrativeStore.close_encounter_scope`` — reached via the writer's
``close_conversation_encounters`` — never a parallel close path.
"""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import api.routes.conversation_routes as conv_routes
from api.routes.auth_routes import get_current_user
from local_ai.conversation.store import ConversationStore
from local_ai.narrative.noting import NotingCaptureWriter
from local_ai.narrative.store import NarrativeStore

ALICE = {"id": "user-alice", "email": "alice@x", "display_name": "Alice"}
BOB = {"id": "user-bob", "email": "bob@x", "display_name": "Bob"}
USER = ALICE["id"]

TALK = "talk-cccccccccccccccccccccccccccccccc"
SEAT_A = "champion"
SEAT_B = "mentor"


@pytest.fixture()
def world(tmp_path, monkeypatch):
    conv = ConversationStore(db_path=tmp_path / "conv.db")
    narrative = NarrativeStore(tmp_path / "narrative.db")
    writer = NotingCaptureWriter(
        narrative, event_resolver=lambda u, c, m: f"evt-{m}"
    )
    monkeypatch.setattr(conv_routes, "_store", lambda: conv)
    # The factory double accepts (and ignores) the factory's keyword
    # arguments: PR #604 extended default_noting_writer with the
    # optional span_messages span reader, and the archive-close call
    # site passes it. The double stands in for the factory, so it
    # tracks the factory's signature; the writer it returns is the
    # plain capture writer (no synopsis generator), which is exactly
    # the close-out behaviour these tests pin.
    monkeypatch.setattr(
        conv_routes, "default_noting_writer", lambda **_kwargs: writer
    )
    app = FastAPI()
    app.include_router(conv_routes.router)
    app.dependency_overrides[get_current_user] = lambda: ALICE
    yield TestClient(app), conv, narrative, writer
    conv.close()
    narrative.close()


def _client_for(tmp_path, monkeypatch, conv, narrative, writer, user):
    monkeypatch.setattr(conv_routes, "_store", lambda: conv)
    monkeypatch.setattr(
        conv_routes, "default_noting_writer", lambda **_kwargs: writer
    )
    app = FastAPI()
    app.include_router(conv_routes.router)
    app.dependency_overrides[get_current_user] = lambda: user
    return TestClient(app)


def _msg(conv, seat, role, body):
    row = conv.append_message(USER, TALK, seat, role, body)
    return row["id"]


def _capture(writer, seat, user_msg, reply_msg, notes=()):
    return writer.capture_turn(
        user_id=USER,
        conversation_id=TALK,
        archetype_id=seat,
        notes=list(notes),
        user_message_id=user_msg,
        reply_message_id=reply_msg,
        turn_event_id=f"evt-{user_msg}",
    )


def _seed_encounters(conv, writer):
    """Two seats hold open encounters on one conversation; the
    champion's encounter carries unresolved material (a held note +
    its proposed recognition reading). Returns the two scope rows."""
    conv.ensure_conversation(USER, TALK)
    a_user = _msg(conv, SEAT_A, "user", "I keep circling this decision")
    a_reply = _msg(conv, SEAT_A, "voice", "Then let us circle it well.")
    _capture(
        writer,
        SEAT_A,
        a_user,
        a_reply,
        notes=[
            {
                "kind": "recognition",
                "statement": "The visitor is circling a decision",
            }
        ],
    )
    b_user = _msg(conv, SEAT_B, "user", "A quieter matter, but mine")
    b_reply = _msg(conv, SEAT_B, "voice", "Say on.")
    _capture(writer, SEAT_B, b_user, b_reply)
    return writer._narrative_store().open_encounter_scopes_for_conversation(
        USER, TALK
    )


def _seed_long_lived_thread(narrative):
    """A narrative thread that spans encounters: opened before the
    encounters, still active, not an encounter arc."""
    thread = narrative.create_thread(
        USER, origin="user_declared", title="The long arc"
    )
    narrative.set_thread_status(USER, thread.id, "active")
    return thread.id


def _snapshot(narrative):
    """Everything the close must NOT touch: thread statuses, reading
    statuses, held-note statuses, and the verdict log. Encounter
    scopes are deliberately excluded — they are what the close
    legitimately moves."""
    threads = {
        t.id: t.status for t in narrative.threads_for(USER, limit=None)
    }
    readings = {}
    for tid in threads:
        for r in narrative.readings_for(USER, tid):
            readings[r.id] = r.status
    with narrative._lock:
        held = {
            row["id"]: row["status"]
            for row in narrative._conn.execute(
                "SELECT id, status FROM held_notes WHERE user_id = ?",
                (USER,),
            ).fetchall()
        }
    return {
        "threads": threads,
        "readings": readings,
        "held_notes": held,
        "verdicts": len(narrative.verdicts_for(USER)),
    }


def _disposition(c, cid, action):
    r = c.post(
        "/conversation/disposition",
        json={"conversation_id": cid, "action": action},
    )
    assert r.status_code == 200, r.text
    return r.json()["conversation"]


def test_archive_closes_all_open_encounters_through_existing_mechanism(world):
    """Clause: closing succeeds through the existing close-out
    mechanism — every seat's open scope for the conversation closes,
    span end fixed at the conversation's latest message, and a
    second archive is a no-op (first close wins; no parallel path
    re-fixes the span)."""
    c, conv, narrative, writer = world
    scopes = _seed_encounters(conv, writer)
    assert len(scopes) == 2
    assert {s["archetype_id"] for s in scopes} == {SEAT_A, SEAT_B}
    span_end = conv.latest_message_id(USER, TALK)
    assert span_end is not None

    row = _disposition(c, TALK, "archive")
    assert row["archived"] is True

    assert narrative.open_encounter_scopes_for_conversation(USER, TALK) == []
    closed = {}
    for s in scopes:
        after = narrative.encounter_scope_for(USER, s["thread_id"])
        assert after["state"] == "closed"
        assert after["span_end_message_id"] == span_end
        assert after["closed_at"] is not None
        assert narrative.open_encounter_for(USER, TALK, s["archetype_id"]) is None
        closed[s["thread_id"]] = after

    # Idempotent: archiving again re-drives the close and changes
    # nothing — the standing rows are returned untouched.
    _disposition(c, TALK, "archive")
    for tid, before in closed.items():
        assert narrative.encounter_scope_for(USER, tid) == before


def test_archive_close_touches_nothing_but_the_scopes(world):
    """Clauses: the relationship is not closed and longer-lived
    threads are not extinguished — the whole narrative state
    (threads, readings, held notes, verdict log) is identical
    before and after; only encounter scopes moved. The encounter
    arc threads themselves are NOT archived as threads, and the
    conversation's messages all remain."""
    c, conv, narrative, writer = world
    scopes = _seed_encounters(conv, writer)
    long_lived = _seed_long_lived_thread(narrative)
    messages_before = conv.count_messages(USER, TALK)
    before = _snapshot(narrative)

    _disposition(c, TALK, "archive")

    after = _snapshot(narrative)
    assert after == before
    # The relationship continues: the long-lived thread is still
    # live, and no thread — encounter arcs included — was archived.
    assert narrative.get_thread(USER, long_lived).status == "active"
    assert "archived" not in set(after["threads"].values())
    for s in scopes:
        arc = narrative.get_thread(USER, s["thread_id"])
        assert arc is not None and arc.status == before["threads"][arc.id]
    # The conversation itself is archived-for-data, not deleted.
    assert conv.count_messages(USER, TALK) == messages_before
    assert conv.get_conversation(USER, TALK)["archived"] is True


def test_archive_close_leaves_unresolved_material_unresolved(world):
    """Clause: unresolved narrative material remains unresolved —
    the held note is still held (and still surfaces in held reads),
    and its recognition reading is still proposed."""
    c, conv, narrative, writer = world
    _seed_encounters(conv, writer)
    held_before = narrative.held_notes_for(USER)
    assert len(held_before) == 1
    note = held_before[0]
    assert note["status"] == "held"
    reading = narrative.readings_for(USER, note["thread_id"])[0]
    assert reading.status == "proposed"

    _disposition(c, TALK, "archive")

    held_after = narrative.held_notes_for(USER)
    assert [n["id"] for n in held_after] == [note["id"]]
    assert held_after[0]["status"] == "held"
    readings_after = narrative.readings_for(USER, note["thread_id"])
    assert [r.id for r in readings_after] == [reading.id]
    assert readings_after[0].status == "proposed"


def test_archive_close_establishes_no_acceptance(world):
    """Clause: no acceptance is established — no reading anywhere
    becomes accepted, and the disposition records no review verdict
    (acceptance flows only through the governed verdict path)."""
    c, conv, narrative, writer = world
    _seed_encounters(conv, writer)
    before = _snapshot(narrative)
    assert "accepted" not in set(before["readings"].values())

    _disposition(c, TALK, "archive")

    after = _snapshot(narrative)
    assert after["readings"] == before["readings"]
    assert "accepted" not in set(after["readings"].values())
    assert after["verdicts"] == before["verdicts"] == 0


def test_capture_after_archive_opens_new_encounter_in_same_narrative(world):
    """Clause: reopening begins a NEW encounter within the SAME
    continuing narrative — a fresh scope on a fresh arc thread,
    while the closed scope keeps its fixed span and the rest of
    the narrative (including the long-lived thread) stands."""
    c, conv, narrative, writer = world
    scopes = _seed_encounters(conv, writer)
    long_lived = _seed_long_lived_thread(narrative)
    old = next(s for s in scopes if s["archetype_id"] == SEAT_A)

    _disposition(c, TALK, "archive")
    closed_old = narrative.encounter_scope_for(USER, old["thread_id"])
    assert closed_old["state"] == "closed"

    new_user = _msg(conv, SEAT_A, "user", "I am back to this")
    new_reply = _msg(conv, SEAT_A, "voice", "Welcome back.")
    summary = _capture(writer, SEAT_A, new_user, new_reply)

    reopened = narrative.open_encounter_for(USER, TALK, SEAT_A)
    assert reopened is not None
    assert reopened["thread_id"] == summary["encounter_thread_id"]
    assert reopened["thread_id"] != old["thread_id"]
    assert reopened["span_start_message_id"] == new_user
    # The old encounter stays closed, span untouched.
    standing = narrative.encounter_scope_for(USER, old["thread_id"])
    assert standing == closed_old
    # Same continuing narrative: both arcs and the long-lived
    # thread are threads of this user's one narrative.
    assert narrative.get_thread(USER, reopened["thread_id"]) is not None
    assert narrative.get_thread(USER, old["thread_id"]) is not None
    assert narrative.get_thread(USER, long_lived).status == "active"


def test_keep_open_does_not_close_encounters(world):
    """The close rides the archive disposition only: keep_open
    leaves every open encounter open, span unfixed."""
    c, conv, narrative, writer = world
    _seed_encounters(conv, writer)

    row = _disposition(c, TALK, "keep_open")
    assert row["archived"] is False

    scopes = narrative.open_encounter_scopes_for_conversation(USER, TALK)
    assert len(scopes) == 2
    assert all(s["span_end_message_id"] is None for s in scopes)


def test_archive_without_encounters_is_a_clean_noop(world):
    """A conversation with no captures archives exactly as before:
    no scopes exist, none are invented, nothing fails."""
    c, conv, narrative, writer = world
    conv.ensure_conversation(USER, TALK)
    _msg(conv, SEAT_A, "user", "No noting here")
    _msg(conv, SEAT_A, "voice", "Indeed.")

    row = _disposition(c, TALK, "archive")
    assert row["archived"] is True
    assert narrative.open_encounter_scopes_for_conversation(USER, TALK) == []
    assert narrative.threads_for(USER, limit=None) == []


def test_archive_close_is_owner_scoped(world, tmp_path, monkeypatch):
    """Another user's archive disposition on the same conversation
    id writes only their own row — the owner's encounters stay
    open (the close keys on the caller's id throughout)."""
    c, conv, narrative, writer = world
    _seed_encounters(conv, writer)

    bob = _client_for(tmp_path, monkeypatch, conv, narrative, writer, BOB)
    r = bob.post(
        "/conversation/disposition",
        json={"conversation_id": TALK, "action": "archive"},
    )
    assert r.status_code == 200, r.text

    scopes = narrative.open_encounter_scopes_for_conversation(USER, TALK)
    assert len(scopes) == 2
    assert conv.get_conversation(USER, TALK)["archived"] is False

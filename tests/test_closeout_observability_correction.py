"""Observability correction — the A5 archive-close path (founder
ruling, 2026-12-07).

The deficiency (failure-isolation finding, 2026-12-07): a failed
encounter close on the archive disposition left no record but one
ERROR log line; a partial close's progress was discarded; nothing
surfaced "archived but still open"; a stale open scope was silently
reused by later captures, defeating the A5 reopening clause; and a
recovered close was indistinguishable from a never-failed close.

The correction, in the existing grain:

* OWED, DERIVED — the incomplete-close set is re-derived from
  authoritative state (open encounter scopes × archived
  conversation dispositions) by ``owed_closeout_conversations``,
  the synopsis owed-set pattern; the steward sweep discharges it
  on the synopsis stage's consent/failure-isolation discipline.
* CAPTURE RESPECTS THE DISPOSITION — a capture whose conversation
  stands archived completes the owed close (recorded as a
  recovery) and opens the new encounter the A5 reopening clause
  prescribes; it never writes into the stale scope.
* RECOVERY DISTINGUISHABLE — the scope row's ``close_recovered``
  marker, written only on the open→closed transition a recovery
  drives. (Derivation from timing demonstrably cannot carry the
  distinction: a re-drive rewrites the conversation row's
  ``updated_at``, and an uninterrupted multi-scope close
  interleaves synopsis generation between scope closes.)
* IDEMPOTENT — repeated recovery is a byte-identical no-op.

Each test pins one cell of the ruling's verification matrix.
"""

from __future__ import annotations

import sqlite3

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import api.routes.conversation_routes as conv_routes
from api.routes.auth_routes import get_current_user
from local_ai.conversation.store import ConversationStore
from local_ai.narrative import sweep as sweep_module
from local_ai.narrative.noting import (
    NotingCaptureWriter,
    owed_closeout_conversations,
    run_closeout_pass,
)
from local_ai.narrative.store import NarrativeStore

ALICE = {"id": "user-alice", "email": "alice@x", "display_name": "Alice"}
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
    monkeypatch.setattr(
        conv_routes, "default_noting_writer", lambda **_kwargs: writer
    )
    app = FastAPI()
    app.include_router(conv_routes.router)
    app.dependency_overrides[get_current_user] = lambda: ALICE
    yield TestClient(app), conv, narrative, writer
    conv.close()
    narrative.close()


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
    """Two seats hold open encounters on one conversation."""
    conv.ensure_conversation(USER, TALK)
    a_user = _msg(conv, SEAT_A, "user", "I keep circling this decision")
    a_reply = _msg(conv, SEAT_A, "voice", "Then let us circle it well.")
    _capture(writer, SEAT_A, a_user, a_reply)
    b_user = _msg(conv, SEAT_B, "user", "A quieter matter, but mine")
    b_reply = _msg(conv, SEAT_B, "voice", "Say on.")
    _capture(writer, SEAT_B, b_user, b_reply)
    return writer._narrative_store().open_encounter_scopes_for_conversation(
        USER, TALK
    )


def _disposition(c, cid, action):
    r = c.post(
        "/conversation/disposition",
        json={"conversation_id": cid, "action": action},
    )
    assert r.status_code == 200, r.text
    return r.json()["conversation"]


def _reader():
    """The production disposition reader, bound to the patched
    conversation store exactly as the route module composes it."""
    return conv_routes._noting_archived_span_end


def _owed(narrative):
    return owed_closeout_conversations(narrative, USER, _reader())


def _fail_close(monkeypatch, writer):
    """Make the writer's close raise before any scope closes;
    returns a restore callable."""
    original = writer.close_conversation_encounters

    def _boom(**_kwargs):
        raise RuntimeError("narrative store unavailable")

    monkeypatch.setattr(writer, "close_conversation_encounters", _boom)
    return lambda: monkeypatch.setattr(
        writer, "close_conversation_encounters", original
    )


# -- (a) successful completion -------------------------------------------------


def test_successful_close_records_no_recovery_and_owes_nothing(world):
    """Matrix (a): an uninterrupted close lands with the recovery
    marker at 0 on every scope, and the owed derivation is empty —
    the baseline a recovery must be distinguishable FROM."""
    c, conv, narrative, writer = world
    scopes = _seed_encounters(conv, writer)
    span_end = conv.latest_message_id(USER, TALK)

    row = _disposition(c, TALK, "archive")
    assert row["archived"] is True

    for s in scopes:
        after = narrative.encounter_scope_for(USER, s["thread_id"])
        assert after["state"] == "closed"
        assert after["span_end_message_id"] == span_end
        assert after["close_recovered"] == 0
    assert _owed(narrative) == []


# -- (b) complete secondary failure --------------------------------------------


def test_complete_close_failure_disposition_stands_close_owed(world, monkeypatch):
    """Matrix (b): the close throws before any scope closes — the
    disposition stands archived, both scopes stay open, and the
    debt is discoverable through the derivation (not a log line).
    The sweep's closeout pass then discharges it as a recovery."""
    c, conv, narrative, writer = world
    scopes = _seed_encounters(conv, writer)
    span_end = conv.latest_message_id(USER, TALK)
    restore = _fail_close(monkeypatch, writer)

    row = _disposition(c, TALK, "archive")
    assert row["archived"] is True
    assert conv.get_conversation(USER, TALK)["archived"] is True

    still_open = narrative.open_encounter_scopes_for_conversation(USER, TALK)
    assert {s["thread_id"] for s in still_open} == {
        s["thread_id"] for s in scopes
    }
    assert _owed(narrative) == [TALK]

    restore()
    result = run_closeout_pass(narrative, USER, archived_span_end=_reader())
    assert result.owed == [TALK]
    assert result.closed_scopes == 2
    assert result.owed_remaining == []
    for s in scopes:
        after = narrative.encounter_scope_for(USER, s["thread_id"])
        assert after["state"] == "closed"
        assert after["span_end_message_id"] == span_end
        assert after["close_recovered"] == 1
    assert _owed(narrative) == []


# -- (c) partial secondary failure ----------------------------------------------


def test_partial_close_failure_preserves_progress_remainder_owed(
    world, monkeypatch
):
    """Matrix (c): the close throws mid-loop — the scope already
    closed STAYS closed (progress is not lost, and its row is not
    the recovery's to rewrite), the remainder stays owed and
    discoverable, and the re-drive completes only the remainder,
    recorded as a recovery."""
    c, conv, narrative, writer = world
    scopes = _seed_encounters(conv, writer)

    original_close = narrative.close_encounter_scope
    calls = {"n": 0}

    def _flaky(user_id, thread_id, **kwargs):
        calls["n"] += 1
        if calls["n"] == 2:
            raise RuntimeError("store failed mid-close")
        return original_close(user_id, thread_id, **kwargs)

    monkeypatch.setattr(narrative, "close_encounter_scope", _flaky)

    row = _disposition(c, TALK, "archive")
    assert row["archived"] is True

    states = {
        s["thread_id"]: narrative.encounter_scope_for(USER, s["thread_id"])
        for s in scopes
    }
    closed = [s for s in states.values() if s["state"] == "closed"]
    opened = [s for s in states.values() if s["state"] == "open"]
    assert len(closed) == 1 and len(opened) == 1
    assert closed[0]["close_recovered"] == 0
    closed_snapshot = closed[0]
    assert _owed(narrative) == [TALK]

    monkeypatch.setattr(narrative, "close_encounter_scope", original_close)
    _disposition(c, TALK, "archive")

    recovered = narrative.encounter_scope_for(USER, opened[0]["thread_id"])
    assert recovered["state"] == "closed"
    assert recovered["close_recovered"] == 1
    # The first drive's completed work is byte-identical: recovery
    # accommodated it, never rewrote it.
    assert (
        narrative.encounter_scope_for(USER, closed_snapshot["thread_id"])
        == closed_snapshot
    )
    assert _owed(narrative) == []


# -- (d) repeated recovery -------------------------------------------------------


def test_repeated_recovery_is_byte_identical_noop(world, monkeypatch):
    """Matrix (d): first re-drive completes the owed close as a
    recovery (distinguishable from (a): marker 1, not 0); a second
    re-drive changes nothing — every scope row byte-identical and
    the disposition standing archived."""
    c, conv, narrative, writer = world
    scopes = _seed_encounters(conv, writer)
    restore = _fail_close(monkeypatch, writer)
    _disposition(c, TALK, "archive")
    restore()

    _disposition(c, TALK, "archive")
    standing = {}
    for s in scopes:
        after = narrative.encounter_scope_for(USER, s["thread_id"])
        assert after["state"] == "closed"
        assert after["close_recovered"] == 1
        standing[s["thread_id"]] = after

    row = _disposition(c, TALK, "archive")
    assert row["archived"] is True
    for tid, before in standing.items():
        assert narrative.encounter_scope_for(USER, tid) == before
    assert _owed(narrative) == []


# -- (e) capture before recovery ---------------------------------------------------


def test_capture_before_recovery_completes_owed_close_never_reuses_stale_scope(
    world, monkeypatch
):
    """Matrix (e): a capture arriving while the close is still owed
    does NOT write into the stale scope. It completes the owed
    close for its seat (span end at the last pre-capture message,
    recorded as a recovery) and lands in the NEW encounter the A5
    reopening clause prescribes. The other seat's scope stays owed
    — capture discharges only its own seat's scope."""
    c, conv, narrative, writer = world
    scopes = _seed_encounters(conv, writer)
    old_a = next(s for s in scopes if s["archetype_id"] == SEAT_A)
    span_end_at_archive = conv.latest_message_id(USER, TALK)
    restore = _fail_close(monkeypatch, writer)
    _disposition(c, TALK, "archive")
    restore()
    assert _owed(narrative) == [TALK]

    reader_writer = NotingCaptureWriter(
        narrative,
        event_resolver=lambda u, cm, m: f"evt-{m}",
        archived_span_end=_reader(),
    )
    new_user = _msg(conv, SEAT_A, "user", "I am back to this")
    new_reply = _msg(conv, SEAT_A, "voice", "Welcome back.")
    summary = _capture(
        reader_writer,
        SEAT_A,
        new_user,
        new_reply,
        notes=[
            {
                "kind": "recognition",
                "statement": "The visitor returned to the decision",
            }
        ],
    )

    stale = narrative.encounter_scope_for(USER, old_a["thread_id"])
    assert stale["state"] == "closed"
    assert stale["close_recovered"] == 1
    assert stale["span_end_message_id"] == span_end_at_archive

    reopened = narrative.open_encounter_for(USER, TALK, SEAT_A)
    assert reopened is not None
    assert reopened["thread_id"] == summary["encounter_thread_id"]
    assert reopened["thread_id"] != old_a["thread_id"]
    assert reopened["span_start_message_id"] == new_user
    # The capture's own material landed in the NEW encounter.
    held = narrative.held_notes_for(USER)
    assert len(held) == 1
    assert held[0]["thread_id"] == reopened["thread_id"]
    # Seat B's close is still owed; the derivation still surfaces it.
    assert narrative.open_encounter_for(USER, TALK, SEAT_B) is not None
    assert _owed(narrative) == [TALK]


# -- (f) capture after recovery ----------------------------------------------------


def test_capture_after_recovery_opens_new_encounter_recovered_scope_untouched(
    world, monkeypatch
):
    """Matrix (f): after recovery completes the close, a capture
    opens a new encounter per the reopening clause, and the
    recovered scope's row stands byte-identical."""
    c, conv, narrative, writer = world
    scopes = _seed_encounters(conv, writer)
    old_a = next(s for s in scopes if s["archetype_id"] == SEAT_A)
    restore = _fail_close(monkeypatch, writer)
    _disposition(c, TALK, "archive")
    restore()
    _disposition(c, TALK, "archive")
    recovered = narrative.encounter_scope_for(USER, old_a["thread_id"])
    assert recovered["state"] == "closed"
    assert recovered["close_recovered"] == 1

    new_user = _msg(conv, SEAT_A, "user", "Once more, then")
    new_reply = _msg(conv, SEAT_A, "voice", "Once more.")
    summary = _capture(writer, SEAT_A, new_user, new_reply)

    reopened = narrative.open_encounter_for(USER, TALK, SEAT_A)
    assert reopened is not None
    assert reopened["thread_id"] == summary["encounter_thread_id"]
    assert reopened["thread_id"] != old_a["thread_id"]
    assert narrative.encounter_scope_for(USER, old_a["thread_id"]) == recovered


# -- sweep wiring: discharge, consent gate, failure isolation ---------------------


def _sweep(narrative, tmp_path, *, consent, provider):
    log_path = tmp_path / "activity.log"
    if not log_path.exists():
        log_path.write_text("")
    return sweep_module.run_sweep_for_user(
        narrative,
        USER,
        log_path=log_path,
        generate_fn=None,
        consent_reader=lambda uid: consent,
        archived_conversations_provider=provider,
    )


def test_sweep_closeout_stage_discharges_owed_closes(world, monkeypatch, tmp_path):
    """The closeout stage runs inside the sweep on the synopsis
    stage's discipline: owed closes are discharged as recoveries
    and reported on the pass result; a second pass finds nothing
    owed and changes nothing."""
    c, conv, narrative, writer = world
    scopes = _seed_encounters(conv, writer)
    restore = _fail_close(monkeypatch, writer)
    _disposition(c, TALK, "archive")
    restore()

    result = _sweep(
        narrative, tmp_path, consent=True, provider=lambda uid: _reader()
    )
    assert result.error is None
    assert result.closeout == {
        "owed": [TALK],
        "closed_scopes": 2,
        "owed_remaining": [],
    }
    standing = {}
    for s in scopes:
        after = narrative.encounter_scope_for(USER, s["thread_id"])
        assert after["state"] == "closed"
        assert after["close_recovered"] == 1
        standing[s["thread_id"]] = after

    result2 = _sweep(
        narrative, tmp_path, consent=True, provider=lambda uid: _reader()
    )
    assert result2.closeout == {
        "owed": [],
        "closed_scopes": 0,
        "owed_remaining": [],
    }
    for tid, before in standing.items():
        assert narrative.encounter_scope_for(USER, tid) == before


def test_sweep_closeout_stage_never_reads_dispositions_without_consent(
    world, monkeypatch, tmp_path
):
    """Consent gate: with the gate closed the provider is never
    invoked (no conversation reads occur), the stage reports
    nothing, and the debt stands undischarged for a consenting
    pass — the synopsis stage's own pin, carried to closeout."""
    c, conv, narrative, writer = world
    _seed_encounters(conv, writer)
    restore = _fail_close(monkeypatch, writer)
    _disposition(c, TALK, "archive")
    restore()

    invoked = []

    def _spy(uid):
        invoked.append(uid)
        return _reader()

    result = _sweep(narrative, tmp_path, consent=False, provider=_spy)
    assert result.closeout is None
    assert invoked == []
    assert len(narrative.open_encounter_scopes_for_conversation(USER, TALK)) == 2
    assert _owed(narrative) == [TALK]


def test_sweep_closeout_failure_is_isolated(world, monkeypatch, tmp_path):
    """Failure isolation: a provider failure surfaces as the
    stage's error entry, never as a sweep failure, and the debt
    stands for the next pass."""
    c, conv, narrative, writer = world
    _seed_encounters(conv, writer)
    restore = _fail_close(monkeypatch, writer)
    _disposition(c, TALK, "archive")
    restore()

    def _boom(uid):
        raise RuntimeError("conversation store unavailable")

    result = _sweep(narrative, tmp_path, consent=True, provider=_boom)
    assert result.error is None
    assert result.closeout == {"error": "closeout pass failed"}
    assert len(narrative.open_encounter_scopes_for_conversation(USER, TALK)) == 2
    assert _owed(narrative) == [TALK]


# -- the reader contract both consumers share --------------------------------------


def test_disposition_reader_contract(world):
    """None while the conversation stands open; the latest message
    id once archived; the strict predecessor when a current-turn
    message is named; None for a conversation that does not
    exist."""
    c, conv, narrative, writer = world
    _seed_encounters(conv, writer)
    reader = _reader()
    latest = conv.latest_message_id(USER, TALK)

    assert reader(USER, TALK, None) is None
    assert reader(USER, TALK, latest) is None

    _disposition(c, TALK, "archive")
    assert reader(USER, TALK, None) == latest
    # The predecessor of the latest message is the seed's third.
    history = conv.history_before(USER, TALK, latest, limit=1)
    assert reader(USER, TALK, latest) == history[0]["id"]
    assert reader(USER, "talk-does-not-exist", None) is None


# -- migration: pre-correction databases --------------------------------------------


def test_close_recovered_column_migrates_onto_existing_databases(tmp_path):
    """A database created before the correction gains the column
    additively; rows already standing read 0 (no recovery was
    recorded for them — all the marker ever claims)."""
    db_path = tmp_path / "legacy.db"
    conn = sqlite3.connect(db_path)
    conn.execute(
        "CREATE TABLE encounter_scopes ("
        "  thread_id TEXT PRIMARY KEY,"
        "  user_id TEXT NOT NULL,"
        "  conversation_id TEXT NOT NULL,"
        "  archetype_id TEXT NOT NULL,"
        "  state TEXT NOT NULL DEFAULT 'open',"
        "  span_start_message_id TEXT NOT NULL DEFAULT '',"
        "  span_end_message_id TEXT,"
        "  opened_at TEXT NOT NULL,"
        "  closed_at TEXT"
        ")"
    )
    conn.execute(
        "INSERT INTO encounter_scopes VALUES ("
        "'thread-legacy', ?, ?, 'champion', 'closed', 'm1', 'm2',"
        " '2026-12-01T00:00:00+00:00', '2026-12-01T01:00:00+00:00')",
        (USER, TALK),
    )
    conn.commit()
    conn.close()

    store = NarrativeStore(db_path)
    try:
        row = store.encounter_scope_for(USER, "thread-legacy")
        assert row["state"] == "closed"
        assert row["close_recovered"] == 0
    finally:
        store.close()

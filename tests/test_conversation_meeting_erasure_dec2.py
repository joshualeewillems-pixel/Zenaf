"""DEC-2 store primitives — acceptance tests (founder ruling
2026-12-07: enumerate conversations and meetings into selective
erasure through the generation-manifest mechanism, with
corresponding takeout sections; archival immutability does not
prohibit authorized erasure; derivatives of conversation material
in these databases are in the erase set, not survivors of it).

Hermetic: temp stores only, no live/founder record is touched, no
model calls. Pins, for both stores (ConversationStore /
conversations.db and MeetingStore / meetings.db):

- every schema table is classified (governance: a table in neither
  the ERASE tuple nor the retained-global mapping fails the test);
- erase removes ALL classified material for user A — archives and
  the upload derivative family included — and nothing of user B's
  (B's rows byte-identical after);
- recount converges to zero after erase;
- export returns A's material in shaped form and nothing of B's;
- the primitives on an empty store are clean no-ops.
"""

from __future__ import annotations

import sqlite3

import pytest

from local_ai.conversation.meeting import (
    MEETING_ERASURE_RETAINED_GLOBAL_TABLES,
    MEETING_ERASURE_USER_TABLES,
    MeetingStore,
)
from local_ai.conversation.store import (
    CONV_ERASURE_RETAINED_GLOBAL_TABLES,
    CONV_ERASURE_USER_TABLES,
    ConversationStore,
)

A = "dec2-user-a"
B = "dec2-user-b"
NOW = "2026-12-07T00:00:00+00:00"


# -- seeding (raw rows, one per classified table, tagged per user) ---------

def _seed_conversations(store: ConversationStore, user: str, tag: str) -> None:
    cid = f"conv-{tag}"
    doc = f"doc-{tag}"
    job = f"job-{tag}"
    rows: dict[str, dict] = {
        "conversations": {
            "user_id": user, "conversation_id": cid, "kind": "skeleton",
            "created_at": NOW, "updated_at": NOW,
        },
        "messages": {
            "id": f"msg-{tag}", "user_id": user, "conversation_id": cid,
            "archetype_id": "mentor", "role": "user",
            "body": f"{tag} message body", "mode": "trained",
            "context_json": "{}", "created_at": NOW,
        },
        "conversation_write_fence": {
            "user_id": user, "conversation_id": cid, "state": "open",
        },
        "thread_state": {
            "user_id": user, "conversation_id": cid,
            "archetype_id": "mentor", "summary": f"{tag} rolling summary",
            "last_active": NOW,
        },
        "suggestion_runs": {
            "user_id": user, "conversation_id": cid,
            "up_to_message_id": f"msg-{tag}", "suggestions_json": "[]",
            "created_at": NOW,
        },
        "conversation_subjects": {
            "user_id": user, "conversation_id": cid,
            "subject_json": "{}", "updated_at": NOW,
        },
        "invitations": {
            "id": f"inv-{tag}", "user_id": user, "conversation_id": cid,
            "seat": "mentor", "created_at": NOW, "expires_at": NOW,
        },
        "round_parked_ids": {
            "user_id": user, "conversation_id": cid, "kind": "offer",
            "item_id": f"item-{tag}", "parked_at": NOW,
        },
        "round_reserved_ids": {
            "user_id": user, "kind": "offer", "item_id": f"item-{tag}",
            "reserved_at": NOW,
        },
        "round_decline_cooldowns": {"user_id": user, "declined_at": NOW},
        "strand_threads": {
            "user_id": user, "strand_key": f"strand-{tag}",
            "conversation_id": cid, "created_at": NOW, "updated_at": NOW,
        },
        "strand_topic_boundaries": {
            "id": f"bound-{tag}", "user_id": user,
            "strand_key": f"strand-{tag}", "topic": f"{tag} topic",
            "topic_normalized": f"{tag} topic", "created_at": NOW,
        },
        "strand_sources": {
            "id": f"src-{tag}", "user_id": user,
            "strand_key": f"strand-{tag}", "conversation_id": cid,
            "kind": "paste", "ref": f"ref-{tag}",
            "label": f"{tag} source", "excerpt_redacted": f"{tag} excerpt",
            "created_at": NOW,
        },
        "upload_spans": {
            "span_id": f"span-{tag}", "user_id": user, "document_id": doc,
            "document_version": 1, "segment_id": "seg-1",
            "span_text": f"{tag} span text", "redaction_stage": "redacted",
            "location": "p1", "span_hash": f"hash-{tag}",
            "created_at": NOW,
        },
        "upload_observations": {
            "observation_id": f"obs-{tag}", "user_id": user,
            "document_id": doc, "document_version": 1,
            "claim": f"{tag} observation claim", "created_at": NOW,
        },
        "upload_interpretations": {
            "interpretation_id": f"interp-{tag}", "user_id": user,
            "document_id": doc, "document_version": 1, "lens": "garden",
            "lens_kind": "seat", "text": f"{tag} interpretation text",
            "origin": "upload", "created_at": NOW,
        },
        "upload_outcomes": {
            "outcome_id": f"out-{tag}", "user_id": user,
            "document_id": doc, "document_version": 1,
            "interpretation_id": f"interp-{tag}", "kind": "task",
            "created_at": NOW,
        },
        "upload_rounds": {
            "round_id": f"round-{tag}", "user_id": user,
            "conversation_id": cid, "document_id": doc,
            "document_version": 1, "lens": "garden", "created_at": NOW,
            "updated_at": NOW,
        },
        "upload_offers": {
            "offer_id": f"offer-{tag}", "user_id": user,
            "document_id": doc, "lens": "garden", "created_at": NOW,
            "updated_at": NOW,
        },
        "upload_extraction_jobs": {
            "job_id": job, "user_id": user, "document_id": doc,
            "document_version": 1, "created_at": NOW, "updated_at": NOW,
        },
        "upload_extraction_job_calls": {
            "call_id": f"call-{tag}", "job_id": job,
            "call_kind": "extract", "state": "done", "started_at": NOW,
        },
        "upload_artifacts": {
            "artifact_id": f"art-{tag}", "user_id": user,
            "conversation_id": cid, "document_id": doc,
            "document_version": 1, "lens": "garden", "lens_kind": "seat",
            "artifact_kind": "note", "artifact_text": f"{tag} artifact text",
            "created_at": NOW,
        },
    }
    assert set(rows) == set(CONV_ERASURE_USER_TABLES)
    with store._lock:
        for table, row in rows.items():
            cols = ", ".join(row)
            marks = ", ".join("?" for _ in row)
            store._conn.execute(
                f"INSERT INTO {table} ({cols}) VALUES ({marks})",
                tuple(row.values()),
            )
        store._conn.commit()


def _seed_meetings(store: MeetingStore, user: str, tag: str) -> None:
    rows: dict[str, dict] = {
        "meetings": {
            "user_id": user, "archetype_id": "mentor", "keystone_index": 1,
            "readback_claim": f"{tag} readback claim", "created_at": NOW,
            "updated_at": NOW,
        },
        "meeting_archives": {
            "user_id": user, "archetype_id": "mentor", "keystone_index": 1,
            "transcript_json": f'[["{tag} archived transcript"]]',
            "readback_claim": f"{tag} archived readback",
            "archived_at": NOW,
        },
        "meeting_encounters": {
            "run_id": f"run-{tag}", "user_id": user,
            "archetype_id": "mentor", "keystone_index": 1, "run_number": 1,
            "conversation_id": f"meeting-mentor-1-{tag}",
            "transcript_json": f'[["{tag} encounter transcript"]]',
            "readback_claim": f"{tag} encounter readback",
            "created_at": NOW,
        },
        "meet_again_requests": {
            "user_id": user, "request_id": f"req-{tag}",
            "predecessor_run_id": f"run-old-{tag}",
            "successor_run_id": f"run-{tag}", "created_at": NOW,
        },
    }
    assert set(rows) == set(MEETING_ERASURE_USER_TABLES)
    with store._lock:
        for table, row in rows.items():
            cols = ", ".join(row)
            marks = ", ".join("?" for _ in row)
            store._conn.execute(
                f"INSERT INTO {table} ({cols}) VALUES ({marks})",
                tuple(row.values()),
            )
        store._conn.commit()


def _snapshot(store, user: str) -> dict[str, list[tuple]]:
    """Every row belonging to ``user`` (direct key; the parent-keyed
    job-calls table resolves through its parent job), as raw tuples."""
    out: dict[str, list[tuple]] = {}
    tables = (
        CONV_ERASURE_USER_TABLES
        if isinstance(store, ConversationStore)
        else MEETING_ERASURE_USER_TABLES
    )
    with store._lock:
        for table in tables:
            if table == "upload_extraction_job_calls":
                rows = store._conn.execute(
                    f"SELECT * FROM {table} WHERE job_id IN "
                    "(SELECT job_id FROM upload_extraction_jobs "
                    "WHERE user_id = ?) ORDER BY rowid",
                    (user,),
                ).fetchall()
            else:
                rows = store._conn.execute(
                    f"SELECT * FROM {table} WHERE user_id = ? ORDER BY rowid",
                    (user,),
                ).fetchall()
            out[table] = [tuple(r) for r in rows]
    return out


def _schema_tables(store) -> set[str]:
    with store._lock:
        rows = store._conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' "
            "AND name NOT LIKE 'sqlite_%'"
        ).fetchall()
    return {r[0] for r in rows}


# -- governance: no schema table left unclassified ---------------------------

def test_conversation_schema_fully_classified(tmp_path):
    store = ConversationStore(tmp_path / "conversations.db")
    classified = set(CONV_ERASURE_USER_TABLES) | set(
        CONV_ERASURE_RETAINED_GLOBAL_TABLES
    )
    assert _schema_tables(store) == classified
    # Every classified table is actually in the schema (no stale names).
    assert set(CONV_ERASURE_USER_TABLES) <= _schema_tables(store)


def test_meeting_schema_fully_classified(tmp_path):
    store = MeetingStore(tmp_path / "meetings.db")
    classified = set(MEETING_ERASURE_USER_TABLES) | set(
        MEETING_ERASURE_RETAINED_GLOBAL_TABLES
    )
    assert _schema_tables(store) == classified
    assert set(MEETING_ERASURE_USER_TABLES) <= _schema_tables(store)


def test_boundary_participation_exposed(tmp_path):
    conv = ConversationStore(tmp_path / "conversations.db")
    meet = MeetingStore(tmp_path / "meetings.db")
    for store in (conv, meet):
        assert store.boundary_state is not None
        assert isinstance(store._conn, sqlite3.Connection)


# -- erase / recount / export -------------------------------------------------

def test_conversation_erase_all_and_only_a(tmp_path):
    store = ConversationStore(tmp_path / "conversations.db")
    _seed_conversations(store, A, "aaa")
    _seed_conversations(store, B, "bbb")
    b_before = _snapshot(store, B)

    census = store.erasure_census(A)
    assert census["actionable"] == len(CONV_ERASURE_USER_TABLES)
    assert all(n == 1 for n in census["tables"].values())

    counts = store.erase_user_material(A)
    assert set(counts) == set(CONV_ERASURE_USER_TABLES)
    assert all(n == 1 for n in counts.values())

    recount = store.erasure_recount(A)
    assert recount["total"] == 0
    assert all(recount[t] == 0 for t in CONV_ERASURE_USER_TABLES)
    # User B byte-identical, and a second erase is a clean no-op.
    assert _snapshot(store, B) == b_before
    assert all(n == 0 for n in store.erase_user_material(A).values())


def test_meeting_erase_includes_archives(tmp_path):
    store = MeetingStore(tmp_path / "meetings.db")
    _seed_meetings(store, A, "aaa")
    _seed_meetings(store, B, "bbb")
    b_before = _snapshot(store, B)

    counts = store.erase_user_material(A)
    # DEC-2: the archive row is erased, not retained as a survivor.
    assert counts["meeting_archives"] == 1
    assert all(n == 1 for n in counts.values())
    recount = store.erasure_recount(A)
    assert recount["total"] == 0
    assert _snapshot(store, B) == b_before


def test_conversation_export_only_a_shaped(tmp_path):
    store = ConversationStore(tmp_path / "conversations.db")
    _seed_conversations(store, A, "aaa")
    _seed_conversations(store, B, "bbb")
    export = store.export_user_material(A)
    assert set(export) == set(CONV_ERASURE_USER_TABLES)
    assert all(len(rows) == 1 for rows in export.values())
    assert export["messages"][0]["body"] == "aaa message body"
    # The parent-keyed calls ride with A's own job.
    assert export["upload_extraction_job_calls"][0]["job_id"] == "job-aaa"
    assert "bbb" not in repr(export)


def test_meeting_export_only_a_shaped(tmp_path):
    store = MeetingStore(tmp_path / "meetings.db")
    _seed_meetings(store, A, "aaa")
    _seed_meetings(store, B, "bbb")
    export = store.export_user_material(A)
    assert set(export) == set(MEETING_ERASURE_USER_TABLES)
    assert export["meeting_archives"][0]["readback_claim"] == (
        "aaa archived readback"
    )
    assert "bbb" not in repr(export)


# -- empty-store behaviour ------------------------------------------------------

def test_empty_stores_are_clean_noops(tmp_path):
    conv = ConversationStore(tmp_path / "conversations.db")
    meet = MeetingStore(tmp_path / "meetings.db")
    for store, tables in (
        (conv, CONV_ERASURE_USER_TABLES),
        (meet, MEETING_ERASURE_USER_TABLES),
    ):
        census = store.erasure_census("nobody")
        assert census["actionable"] == 0
        assert all(n == 0 for n in census["tables"].values())
        assert all(n == 0 for n in store.erase_user_material("nobody").values())
        assert store.erasure_recount("nobody")["total"] == 0
        export = store.export_user_material("nobody")
        assert set(export) == set(tables)
        assert all(rows == [] for rows in export.values())
        store.vacuum()

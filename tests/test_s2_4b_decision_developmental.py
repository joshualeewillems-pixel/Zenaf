"""Stage 2 §4b — decision-history carrier + developmental-history discovery.

Pins:
- discover_records "decision": owned only, bounded, addressing-only.
- decision_history_block renders / "" when empty; subject block
  byte-identical when no decisions, carries decisions about the
  entity in play when they exist.
- discover_records "development": index entries from the
  development home, author-scoped; another user's material
  unreachable; no content copies.
- native_development_enabled flag behaviour unchanged.
"""
from __future__ import annotations

import sqlite3

import pytest

from local_ai.conversation import discovery as D
from local_ai.conversation import subject_context as SC
from local_ai.development import native_development_enabled
from local_ai.development.service import DevelopmentService
from local_ai.development.store import DevelopmentStore
from local_ai.vision_execution import models as M
from local_ai.vision_execution import service as ve_service
from local_ai.vision_execution import storage as S

ALICE = "u1"
BOB = "u2"
CHAR = "mentor"


@pytest.fixture()
def ve_conn(monkeypatch):
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    conn.row_factory = sqlite3.Row
    S.init_db(conn)
    monkeypatch.setattr(S, "get_connection", lambda: conn)
    yield conn
    conn.close()


def _project(user, title, **kw):
    return ve_service.create_project(M.ProjectCreate(title=title, **kw), user)


def _decision(user, entity_id, dtype="priority_change", entity_type="project"):
    return S.create_decision(
        M.DecisionCreate(
            user_id=user,
            entity_type=entity_type,
            entity_id=entity_id,
            decision_type=dtype,
            final_values_snapshot={"priority": "high", "secret_note": "DO-NOT-LEAK"},
        )
    )


def _world(ve_conn):
    p = _project(ALICE, "Alpha project")
    q = _project(BOB, "Bob project")
    d1 = _decision(ALICE, p["id"])
    d2 = _decision(ALICE, p["id"], dtype="evaluation_applied")
    db = _decision(BOB, q["id"], dtype="priority_change")
    return p, q, d1, d2, db


# -- decision discovery -----------------------------------------------------

def test_discover_decision_owned_only_addressing_only(ve_conn):
    p, q, d1, d2, db = _world(ve_conn)
    out = D.discover_records(ALICE, "priority_change", kind="decision")
    ids = [m["id"] for m in out.matches]
    assert ids == [d1["id"]]
    m = out.matches[0]
    assert m["decision_type"] == "priority_change"
    assert m["entity_type"] == "project"
    assert m["entity_id"] == p["id"]
    assert m["created_at"]
    # Addressing only: no snapshot content anywhere in the match.
    assert "final_values_snapshot" not in m
    assert "DO-NOT-LEAK" not in str(out.matches)
    # Bob's decision is never surfaced to Alice, even by its type+entity query.
    out2 = D.discover_records(ALICE, "priority_change", kind="decision")
    assert db["id"] not in [x["id"] for x in out2.matches]
    # And Bob sees his own.
    own = D.discover_records(BOB, "priority_change", kind="decision")
    assert [x["id"] for x in own.matches] == [db["id"]]


def test_discover_decision_bounded(ve_conn):
    p = _project(ALICE, "Bounded project")
    for i in range(14):
        _decision(ALICE, p["id"], dtype="priority_change")
    out = D.discover_records(ALICE, "priority_change", kind="decision")
    assert out.matches_total == 14
    assert len(out.matches) == D.MAX_CANDIDATES == 12


def test_decision_history_block_renders_and_empty(ve_conn):
    p, q, d1, d2, db = _world(ve_conn)
    block = D.decision_history_block(ALICE, entity_type="project", entity_id=p["id"])
    assert "Decision history" in block
    assert "priority_change" in block
    assert "evaluation_applied" in block
    assert "DO-NOT-LEAK" not in block
    # Bounded.
    assert len(block.splitlines()) <= 6
    block2 = D.decision_history_block(ALICE, entity_type="project", entity_id=p["id"], limit=1)
    assert len(block2.splitlines()) == 2
    # Empty cases.
    assert D.decision_history_block(ALICE, entity_type="project", entity_id="nope") == ""
    assert D.decision_history_block(BOB, entity_type="project", entity_id=p["id"]) == ""
    assert D.decision_history_block("") == ""


def test_subject_block_byte_identical_without_decisions_and_carries_with(ve_conn):
    p = _project(ALICE, "Subject project", status="Active")
    ctx = {"sheet_type": "campaign_board", "entity_type": "project", "entity_id": p["id"]}
    before = SC.build_subject_context(ALICE, ctx)
    assert before is not None
    assert "Decision history" not in before
    _decision(ALICE, p["id"])
    after = SC.build_subject_context(ALICE, ctx)
    assert after is not None
    assert "Decision history (most recent first):" in after
    assert "priority_change" in after
    # A decision about a different entity does not ride this subject.
    other = _project(ALICE, "Other project")
    _decision(ALICE, other["id"], dtype="evaluation_applied")
    after2 = SC.build_subject_context(ALICE, ctx)
    assert "evaluation_applied" not in after2
    # Foreign subject still yields no block.
    assert SC.build_subject_context(BOB, ctx) is None


# -- developmental history ---------------------------------------------------

@pytest.fixture()
def dev_env(tmp_path, monkeypatch):
    db = tmp_path / "dev.db"
    monkeypatch.setenv("ZENAF_DEV_DB_PATH", str(db))
    store = DevelopmentStore(db_path=db)
    svc = DevelopmentService(store)
    store.register_authorship(CHAR, ALICE)
    store.register_authorship(CHAR, BOB)
    svc.record_correction(
        author_id=ALICE, character_id=CHAR,
        verbatim="Alice secret perspective wording",
        ops=[{"op": "add", "body": "Alice secret body"}],
    )
    svc.record_correction(
        author_id=BOB, character_id=CHAR,
        verbatim="Bob secret perspective wording",
        ops=[{"op": "add", "body": "Bob secret body"}],
    )
    yield svc, store
    store.close()


def test_developmental_index_author_scoped_no_content(dev_env):
    idx = D.developmental_history_index(ALICE, CHAR)
    assert idx["character_id"] == CHAR
    assert idx["author_id"] == ALICE
    assert idx["act_count"] == 1
    assert idx["verdict_count"] == 1
    assert idx["material_count"] == 1
    assert idx["acts"][0]["id"]
    assert idx["acts"][0]["created_at"]
    assert idx["material"][0]["id"]
    blob = str(idx)
    assert "Alice secret" not in blob
    assert "Bob secret" not in blob
    # Bob's index is his own single act, with different ids.
    idx_b = D.developmental_history_index(BOB, CHAR)
    assert idx_b["act_count"] == 1
    assert idx_b["acts"][0]["id"] != idx["acts"][0]["id"]
    assert idx_b["material"][0]["id"] != idx["material"][0]["id"]
    # A non-author user sees nothing.
    idx_c = D.developmental_history_index("carol", CHAR)
    assert idx_c["act_count"] == 0
    assert idx_c["material_count"] == 0


def test_discover_development_via_records_discover(dev_env):
    out = D.discover_records(ALICE, CHAR, kind="development")
    assert out.matches_total == 1
    m = out.matches[0]
    assert m["id"] == CHAR
    assert m["character_id"] == CHAR
    assert m["act_count"] == 1
    assert m["material_count"] == 1
    assert "secret" not in str(out.matches).lower()
    # Another user with no material for a different character: nothing.
    out2 = D.discover_records("carol", CHAR, kind="development")
    assert out2.matches == []
    # Capability seam surfaces it too.
    from local_ai.conversation import capability_access as CA
    res = CA.execute_capability(ALICE, "guardian", "records.discover", {"query": CHAR, "kind": "development"})
    assert res["status"] == "ok"
    assert res["detail"]["matches"][0]["character_id"] == CHAR
    assert res["detail"]["matches"][0]["act_count"] == 1


def test_discover_development_custom_character_direct(dev_env, tmp_path, monkeypatch):
    # Non-foundational character addressed exactly by query.
    svc, store = dev_env
    store.register_authorship("custom_char", ALICE)
    svc.record_correction(
        author_id=ALICE, character_id="custom_char",
        verbatim="custom wording", ops=[{"op": "add", "body": "custom body"}],
    )
    out = D.discover_records(ALICE, "custom_char", kind="development")
    assert out.matches_total == 1
    assert out.matches[0]["character_id"] == "custom_char"


def test_native_development_flag_unchanged(monkeypatch):
    monkeypatch.delenv("ZENAF_NATIVE_DEVELOPMENT", raising=False)
    assert native_development_enabled() is False
    monkeypatch.setenv("ZENAF_NATIVE_DEVELOPMENT", "1")
    assert native_development_enabled() is True
    monkeypatch.setenv("ZENAF_NATIVE_DEVELOPMENT", "off")
    assert native_development_enabled() is False


def test_supported_kinds_include_new_kinds():
    assert D.supported_kinds() == ["decision", "development", "project"]

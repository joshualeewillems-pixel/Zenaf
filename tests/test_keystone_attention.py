"""Living Tree keystone attention markers ("!").

Covers the marker-state rules (local_ai.vision_execution.keystone_seeding
.keystone_attention) and the read-only GET /vision-execution/keystone-attention
route:

- no initiative seeded → seeded=False, no markers, no error
- fresh account → ONLY the Guardian (entry seat), reason "intro"
- guardian's first keystone Done → ONLY the next seat in JOURNEY_ORDER
  lights up ("meet") — one at a time; the guardian itself goes dark
  until recognition (a mid-chain seat carries no marker — "meet"
  lights only while a seat's first keystone is undone, and only on
  the journey's next unfinished seat)
- a seat with keystones 1–3 Done and 4 open → reason "recognition",
  independent of journey position and of the entry intro
- markers are a pure function of current keystone states: reopening
  the entry keystone re-lights "intro" and darkens "meet", while
  seat_unlocks access sticks (the gate side lives in
  tests/test_sticky_seat_unlock.py)
- a seat with all four Done → no marker
- per-user isolation

Runs against a real temp SQLite DB (same fixture pattern as test_keystones).
"""
from __future__ import annotations

import threading

import pytest

from local_ai.council import keystones as KD
from local_ai.vision_execution import keystone_seeding
from local_ai.vision_execution import models as M
from local_ai.vision_execution import service as ve

SEAT_REFS = [s["seat_ref"] for s in KD.SEATS]
ENTRY = keystone_seeding.ENTRY_SEAT_REF


@pytest.fixture()
def ve_ctx(tmp_path, monkeypatch):
    """Isolate the VE SQLite DB per test."""
    import local_ai.vision_execution.storage as ve_store

    ve_db = tmp_path / "ve.db"
    monkeypatch.setattr(ve_store, "_DB_PATH", ve_db)
    monkeypatch.setattr(ve_store, "_DB_DIR", tmp_path)
    monkeypatch.setattr(ve_store, "_init_done_paths", set())
    monkeypatch.setattr(ve_store, "_thread_local", threading.local())
    return {}


def _make_user(email="ally@example.com"):
    user = ve.create_user_account(email, "pw-hunter2", "Ally")
    # Permissions Slice 1: the attention read model now consults
    # fellowship_derivation at consumption (B-F1). These tests
    # predate the gate; run them with derivation permitted for the
    # created user. The gate itself is covered in
    # tests/test_permissions_slice1_consumption.py.
    import local_ai.vision_execution.storage as ve_store

    ve_store.upsert_user_permissions_settings(
        user["id"],
        permissions={"fellowship_derivation": True},
        consent_acknowledged=False,
        consent_version="",
    )
    return user


def _seed(user_id):
    keystone_seeding.seed_meet_your_council(user_id)


def _seat_tasks(user_id, seat_ref):
    """The seat's 4 keystone tasks, ordered 1→2→3→4."""
    tasks = [t for t in ve.list_tasks(user_id) if t.get("seat_ref") == seat_ref]
    return keystone_seeding._chain_order(tasks)


def _complete(user_id, seat_ref, count):
    """Mark the seat's first `count` keystones Done."""
    for task in _seat_tasks(user_id, seat_ref)[:count]:
        ve.update_task(task["id"], M.TaskUpdate(status="Done"), user_id)


def _lit(state):
    """{seat_ref: reason} for seats whose marker is lit."""
    return {
        ref: m["reason"]
        for ref, m in state["markers"].items()
        if m["attention"]
    }


# ------------------------------------------------------------------ rules


def test_entry_seat_is_guardian():
    assert ENTRY == "guardian"


def test_exactly_one_entry_flag_configured():
    flagged = [s["seat_ref"] for s in KD.SEATS if s.get("entry") == "true"]
    assert flagged == ["guardian"]


def test_entry_validation_raises_on_zero_flags():
    seats = tuple({k: v for k, v in s.items() if k != "entry"} for s in KD.SEATS)
    with pytest.raises(ValueError, match="no entry seat configured"):
        keystone_seeding.validate_entry_seat_configuration(seats)


def test_entry_validation_raises_on_two_flags():
    seats = [dict(s) for s in KD.SEATS]
    seats[0]["entry"] = "true"  # conductor flagged as well as guardian
    with pytest.raises(ValueError, match="multiple entry seats configured"):
        keystone_seeding.validate_entry_seat_configuration(tuple(seats))


def test_journey_order_is_the_ruled_order():
    assert KD.JOURNEY_ORDER == (
        "guardian",
        "conductor",
        "champion",
        "mentor",
        "ambassador",
        "maverick",
        "skeptic",
    )
    assert KD.JOURNEY_ORDER[0] == ENTRY


def test_no_initiative_no_markers(ve_ctx):
    user = _make_user()
    state = keystone_seeding.keystone_attention(user["id"])
    assert state["seeded"] is False
    assert set(state["markers"].keys()) == set(SEAT_REFS)
    assert _lit(state) == {}


def test_fresh_account_only_guardian_intro(ve_ctx):
    user = _make_user()
    _seed(user["id"])
    state = keystone_seeding.keystone_attention(user["id"])
    assert state["seeded"] is True
    assert _lit(state) == {"guardian": "intro"}


def test_guardian_intro_done_lights_next_only(ve_ctx):
    user = _make_user()
    _seed(user["id"])
    _complete(user["id"], "guardian", 1)
    state = keystone_seeding.keystone_attention(user["id"])
    lit = _lit(state)
    # One at a time (O-I-6): ONLY the next seat in JOURNEY_ORDER (the
    # conductor) carries "meet"; the guardian is mid-chain and goes
    # dark until recognition — a completed first meeting must not
    # keep "!" over the seat. (Deliberate semantics change, 2026-11-05:
    # "meet" lights only while a seat's first keystone is undone.)
    assert lit == {"conductor": "meet"}


def test_meet_marker_walks_journey_order_one_at_a_time(ve_ctx):
    user = _make_user()
    _seed(user["id"])
    _complete(user["id"], "guardian", 1)
    for ref, nxt in (
        ("conductor", "champion"),
        ("champion", "mentor"),
        ("mentor", "ambassador"),
        ("ambassador", "maverick"),
        ("maverick", "skeptic"),
    ):
        state = keystone_seeding.keystone_attention(user["id"])
        assert _lit(state) == {ref: "meet"}, ref
        _complete(user["id"], ref, 1)
    state = keystone_seeding.keystone_attention(user["id"])
    assert _lit(state) == {"skeptic": "meet"}
    _complete(user["id"], "skeptic", 1)
    state = keystone_seeding.keystone_attention(user["id"])
    assert _lit(state) == {}


def test_meet_marker_skips_a_seat_completed_out_of_order(ve_ctx):
    user = _make_user()
    _seed(user["id"])
    _complete(user["id"], "guardian", 1)
    _complete(user["id"], "champion", 1)  # waived/completed out of order
    state = keystone_seeding.keystone_attention(user["id"])
    assert _lit(state) == {"conductor": "meet"}
    _complete(user["id"], "conductor", 1)
    state = keystone_seeding.keystone_attention(user["id"])
    # Champion already Done — the offering moves past it to mentor.
    assert _lit(state) == {"mentor": "meet"}


def test_reopen_entry_relights_intro_darkens_meet_access_sticks(ve_ctx):
    user = _make_user()
    _seed(user["id"])
    _complete(user["id"], "guardian", 1)
    state = keystone_seeding.keystone_attention(user["id"])
    assert _lit(state) == {"conductor": "meet"}
    # Reopen the entry keystone (Reopen toggle through the same
    # task-update path): markers follow CURRENT state — "intro"
    # re-lights on the guardian and "meet" goes dark — while the
    # recorded access sticks (seat_unlocks governs the gate only).
    guardian_k1 = _seat_tasks(user["id"], "guardian")[0]
    ve.update_task(guardian_k1["id"], M.TaskUpdate(status="Todo"), user["id"])
    state = keystone_seeding.keystone_attention(user["id"])
    assert _lit(state) == {"guardian": "intro"}
    assert keystone_seeding.seat_unlocked(user["id"], "conductor") is True


def test_recognition_when_only_keystone_four_remains(ve_ctx):
    user = _make_user()
    _seed(user["id"])
    _complete(user["id"], "guardian", 1)
    _complete(user["id"], "mentor", 3)
    state = keystone_seeding.keystone_attention(user["id"])
    assert state["markers"]["mentor"] == {
        "attention": True,
        "reason": "recognition",
    }
    # Recognition coexists with the journey's current "meet" offering
    # (addendum §3): the conductor still carries "meet".
    assert state["markers"]["conductor"]["reason"] == "meet"


def test_conductor_recognition_lights_before_entry_intro(ve_ctx):
    """Recognition is independent of the entry-intro gate (addendum
    §3.2): a non-entry seat at the recognition stage lights even
    while the guardian's intro is still undone."""
    user = _make_user()
    _seed(user["id"])
    _complete(user["id"], "conductor", 3)
    state = keystone_seeding.keystone_attention(user["id"])
    assert state["markers"]["conductor"]["reason"] == "recognition"
    assert state["markers"]["guardian"]["reason"] == "intro"


def test_guardian_recognition(ve_ctx):
    user = _make_user()
    _seed(user["id"])
    _complete(user["id"], "guardian", 3)
    state = keystone_seeding.keystone_attention(user["id"])
    assert state["markers"]["guardian"]["reason"] == "recognition"


def test_completed_seat_has_no_marker(ve_ctx):
    user = _make_user()
    _seed(user["id"])
    _complete(user["id"], "guardian", 4)
    state = keystone_seeding.keystone_attention(user["id"])
    assert state["markers"]["guardian"] == {"attention": False, "reason": None}
    # And everything fully done → nothing lit at all.
    for ref in ("conductor", "mentor", "champion", "ambassador", "skeptic", "maverick"):
        _complete(user["id"], ref, 4)
    state = keystone_seeding.keystone_attention(user["id"])
    assert _lit(state) == {}


def test_attention_is_per_user(ve_ctx):
    u1 = _make_user("one@example.com")
    u2 = _make_user("two@example.com")
    _seed(u1["id"])
    state2 = keystone_seeding.keystone_attention(u2["id"])
    assert state2["seeded"] is False
    assert _lit(state2) == {}


# ------------------------------------------------------------------ route


def test_route_returns_state(ve_ctx):
    from api.routes.vision_execution import get_keystone_attention

    user = _make_user()
    out = get_keystone_attention({"id": user["id"]})
    assert out["seeded"] is False
    assert _lit(out) == {}

    _seed(user["id"])
    out = get_keystone_attention({"id": user["id"]})
    assert out["seeded"] is True
    assert _lit(out) == {"guardian": "intro"}


# ------------------------------------------------------------------ invitations
# (Capability C visible-UX slice: additive invitation fields on the
# keystone-attention route. The route must not disturb any pre-existing
# marker field, must not flip attention or reason for invitations, and
# must omit (not zero) the new fields when the invitation read fails.)

_NEW_FIELDS = ("invitation_count", "invitation_conversation_ids")


def _inv_store(tmp_path, monkeypatch):
    """Conversation store on an isolated DB, patched in as the class the
    route lazily imports (so the route's in-function import resolves it)."""
    import local_ai.conversation.store as store_mod
    from local_ai.conversation.store import ConversationStore

    store = ConversationStore(db_path=tmp_path / "inv.db")
    monkeypatch.setattr(store_mod, "ConversationStore", lambda *a, **k: store)
    return store


def _create_inv(store, user_id, conv, seat, reason="a reason"):
    return store.create_or_refresh_invitation(
        user_id,
        conv,
        seat,
        reason,
        evidence={"user_message": "hello", "assistant_reply": "hi"},
    )


def _strip_new(marker):
    return {k: v for k, v in marker.items() if k not in _NEW_FIELDS}


def test_invitation_fields_do_not_disturb_existing_markers(ve_ctx, tmp_path, monkeypatch):
    from api.routes.vision_execution import get_keystone_attention

    user = _make_user()
    store = _inv_store(tmp_path, monkeypatch)
    baseline = get_keystone_attention({"id": user["id"]})
    assert baseline["markers"]["guardian"]["invitation_count"] == 0
    assert baseline["markers"]["guardian"]["invitation_conversation_ids"] == []

    _create_inv(store, user["id"], "talk-1", "guardian")
    _create_inv(store, user["id"], "talk-2", "guardian")
    _create_inv(store, user["id"], "talk-1", "mentor")
    out = get_keystone_attention({"id": user["id"]})
    # Every pre-existing field, for every seat, byte-identical to baseline.
    for ref in SEAT_REFS:
        assert _strip_new(out["markers"][ref]) == _strip_new(baseline["markers"][ref]), ref
    assert out["seeded"] == baseline["seeded"]
    # New fields: count is invitations, ids most-recent-first, deduped.
    assert out["markers"]["guardian"]["invitation_count"] == 2
    assert out["markers"]["guardian"]["invitation_conversation_ids"] == ["talk-2", "talk-1"]
    assert out["markers"]["mentor"]["invitation_count"] == 1
    assert out["markers"]["mentor"]["invitation_conversation_ids"] == ["talk-1"]
    assert out["markers"]["conductor"]["invitation_count"] == 0
    assert out["markers"]["conductor"]["invitation_conversation_ids"] == []
    store.close()


def test_invitation_fields_dedup_duplicate_rows(ve_ctx, tmp_path, monkeypatch):
    """Defensive dedup: even if duplicate rows ever appear (contrary to
    refresh-not-stack), one entry per conversation is returned."""
    import json

    from api.routes.vision_execution import get_keystone_attention

    user = _make_user()
    store = _inv_store(tmp_path, monkeypatch)
    _create_inv(store, user["id"], "talk-1", "guardian")
    # Direct duplicate row (same user/conversation/seat, new id).
    store._conn.execute(
        "INSERT INTO invitations (id, user_id, conversation_id, seat, observation_ids,"
        " reason, evidence_json, status, created_at, expires_at, accepted_message_id)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?, NULL)",
        (
            "dup-row-id",
            user["id"],
            "talk-1",
            "guardian",
            json.dumps([]),
            "dup reason",
            json.dumps({}),
            "2026-01-01T00:00:00+00:00",
            "2999-01-01T00:00:00+00:00",
        ),
    )
    store._conn.commit()
    out = get_keystone_attention({"id": user["id"]})
    assert out["markers"]["guardian"]["invitation_count"] == 2
    assert out["markers"]["guardian"]["invitation_conversation_ids"] == ["talk-1"]
    store.close()


def test_invitation_fields_are_per_user(ve_ctx, tmp_path, monkeypatch):
    from api.routes.vision_execution import get_keystone_attention

    u1 = _make_user("one@example.com")
    u2 = _make_user("two@example.com")
    store = _inv_store(tmp_path, monkeypatch)
    _create_inv(store, u1["id"], "talk-1", "guardian")
    out = get_keystone_attention({"id": u2["id"]})
    assert out["markers"]["guardian"]["invitation_count"] == 0
    assert out["markers"]["guardian"]["invitation_conversation_ids"] == []
    store.close()


def test_invitation_unknown_seat_creates_no_marker(ve_ctx, tmp_path, monkeypatch):
    from api.routes.vision_execution import get_keystone_attention

    user = _make_user()
    store = _inv_store(tmp_path, monkeypatch)
    _create_inv(store, user["id"], "talk-1", "not-a-seat")
    out = get_keystone_attention({"id": user["id"]})
    assert set(out["markers"].keys()) == set(SEAT_REFS)
    for ref in SEAT_REFS:
        assert out["markers"][ref]["invitation_count"] == 0
        assert out["markers"][ref]["invitation_conversation_ids"] == []
    store.close()


def test_invitation_read_failure_omits_fields(ve_ctx, tmp_path, monkeypatch):
    import local_ai.conversation.store as store_mod
    from api.routes.vision_execution import get_keystone_attention

    user = _make_user()
    _seed(user["id"])

    def _boom(*a, **k):
        raise RuntimeError("invitation read down")

    monkeypatch.setattr(store_mod, "ConversationStore", _boom)
    out = get_keystone_attention({"id": user["id"]})
    # Unavailable data is never rendered as authoritative empty: the
    # fields are absent, while everything else is intact.
    for ref in SEAT_REFS:
        assert "invitation_count" not in out["markers"][ref]
        assert "invitation_conversation_ids" not in out["markers"][ref]
    assert _lit(out) == {"guardian": "intro"}


def test_obligation_merge_unchanged_with_invitations(ve_ctx, tmp_path, monkeypatch):
    import local_ai.vision_execution.obligations as obligations_mod
    from api.routes.vision_execution import get_keystone_attention

    user = _make_user()
    store = _inv_store(tmp_path, monkeypatch)
    _create_inv(store, user["id"], "talk-1", "guardian")
    monkeypatch.setattr(
        obligations_mod,
        "obligation_attention",
        lambda user_id: {
            "obligation_status": "ok",
            "overdue_count": 1,
            "due_soon_count": 2,
            "next_due": "2026-11-20",
        },
    )
    out = get_keystone_attention({"id": user["id"]})
    champ = out["markers"]["champion"]
    # Obligation merge behaves exactly as before (counts, reason
    # fallback only when reason empty), alongside invitation fields.
    assert champ["obligation_status"] == "ok"
    assert champ["overdue_count"] == 1
    assert champ["due_soon_count"] == 2
    assert champ["next_due"] == "2026-11-20"
    assert champ["attention"] is True
    assert champ["reason"] == "obligation"
    assert out["markers"]["guardian"]["invitation_count"] == 1
    store.close()


def test_obligation_unknown_still_omits_with_invitations(ve_ctx, tmp_path, monkeypatch):
    import local_ai.vision_execution.obligations as obligations_mod
    from api.routes.vision_execution import get_keystone_attention

    user = _make_user()
    store = _inv_store(tmp_path, monkeypatch)
    _create_inv(store, user["id"], "talk-1", "guardian")

    def _boom(user_id):
        raise RuntimeError("obligation read down")

    monkeypatch.setattr(obligations_mod, "obligation_attention", _boom)
    out = get_keystone_attention({"id": user["id"]})
    champ = out["markers"]["champion"]
    assert champ["obligation_status"] == "unknown"
    assert "overdue_count" not in champ
    assert "due_soon_count" not in champ
    assert "next_due" not in champ
    assert out["markers"]["guardian"]["invitation_count"] == 1
    store.close()

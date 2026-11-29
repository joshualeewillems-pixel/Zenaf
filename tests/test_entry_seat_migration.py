"""Entry-seat migration derivation (O-I-5 brief §7 + addendum §2;
gate E3).

The backfill is a pure derivation over each visitor's pre-change
state, verified against the six worked cases of addendum §2.3:

    P = pre-change open-door set   (entry seat = conductor)
    Q = post-change open-door set without backfill (entry = guardian)
    backfill rows = P ∖ Q, minus the exempted old-entry door

Door sets are computed over seats whose keystone-1 is NOT Done (a
completed seat needs no door). Preservation is a SUPERSET comparison
(post ⊇ pre, exempted door aside), never equality. Nothing here runs
against a live store: fixtures only, temp VE DB.
"""
from __future__ import annotations

import threading

import pytest

from local_ai.vision_execution import entry_seat_migration as mig
from local_ai.vision_execution import keystone_seeding
from local_ai.vision_execution import models as M
from local_ai.vision_execution import service as ve

OLD = mig.OLD_ENTRY_SEAT_REF  # "conductor"
NEW = mig.NEW_ENTRY_SEAT_REF  # "guardian"
SIX_NON_OLD = {"guardian", "champion", "mentor", "ambassador", "maverick", "skeptic"}
ALL = SIX_NON_OLD | {OLD}


def _state(k1_done=None, unlocks=(), activity=False, initiative=True, uid="u"):
    return mig.VisitorDoorState(
        user_id=uid,
        k1_done=dict(k1_done or {}),
        unlocks=set(unlocks),
        has_initiative=initiative,
        old_entry_completed_in_activity=activity,
    )


def _pre(state):
    return mig.open_door_set(state.k1_done, state.unlocks, OLD)


def _post(state, rows=()):
    return mig.post_change_door_set(state, rows)


# ------------------------------------------------- addendum §2.3 cases


def test_case1_fresh_user_no_backfill():
    state = _state()
    assert _pre(state) == {"conductor"}
    assert _post(state) == {"guardian"}
    # Never completed → the old entry door is exempt.
    assert mig.old_entry_door_exempt(state) is True
    assert mig.derive_backfill(state) == set()
    assert mig.verify_preservation(state) is True


def test_case2_conductor_done_no_rows_backfills_five():
    # Pre-sticky completion: conductor K1 Done, no seat_unlocks rows.
    # The TASK_COMPLETED activity evidence exists (the flip logged
    # one), so the exemption does not apply — and is not needed.
    state = _state(k1_done={"conductor": True}, activity=True)
    assert _pre(state) == SIX_NON_OLD  # all undone K1s
    assert _post(state) == {"guardian"}
    assert mig.old_entry_door_exempt(state) is False
    assert mig.derive_backfill(state) == {
        "champion", "mentor", "ambassador", "maverick", "skeptic",
    }
    assert mig.verify_preservation(state) is True


def test_case3_conductor_done_rows_present_no_backfill():
    state = _state(k1_done={"conductor": True}, unlocks=SIX_NON_OLD)
    assert _pre(state) == SIX_NON_OLD
    assert _post(state) == SIX_NON_OLD
    assert mig.derive_backfill(state) == set()
    assert mig.verify_preservation(state) is True


def test_case4_completed_and_reopened_entry_backfills_conductor():
    # Conductor K1 Todo NOW, but the six rows persist (sticky access).
    state = _state(unlocks=SIX_NON_OLD, activity=True)
    assert _pre(state) == ALL
    assert _post(state) == ALL - {"conductor"}
    # Without backfill the superset invariant FAILS for this user —
    # the case brief §7.4's six-row rule missed entirely.
    assert not _post(state) >= _pre(state)
    assert mig.old_entry_door_exempt(state) is False
    assert mig.derive_backfill(state) == {"conductor"}
    assert _post(state, mig.derive_backfill(state)) >= _pre(state)
    assert mig.verify_preservation(state) is True


def test_case5_nonstandard_order_no_backfill():
    # Champion K1 Done via waiver, conductor Todo, no rows. The
    # activity evidence for the exemption concerns the OLD ENTRY
    # seat's K1 only — the champion flip does not defeat it.
    state = _state(k1_done={"champion": True})
    assert _pre(state) == {"conductor"}
    assert _post(state) == {"guardian"}
    assert mig.old_entry_door_exempt(state) is True
    assert mig.derive_backfill(state) == set()
    assert mig.verify_preservation(state) is True


def test_case6_guardian_done_already_no_backfill():
    state = _state(k1_done={"guardian": True})
    assert _pre(state) == {"conductor"}
    # Guardian K1 Done opens every undone seat under the new gate.
    assert _post(state) == ALL - {"guardian"}
    assert mig.derive_backfill(state) == set()
    assert mig.verify_preservation(state) is True


# ------------------------------------------------------------- census


def test_census_stop_classes():
    assert mig.classify_census_state(_state()) == []
    assert mig.classify_census_state(
        _state(k1_done={"conductor": True}, activity=True)) == []
    assert mig.classify_census_state(_state(unlocks=SIX_NON_OLD)) == []

    unknown = mig.classify_census_state(_state(unlocks={"not-a-seat"}))
    assert any("unknown seat_ref" in s for s in unknown)

    no_initiative = mig.classify_census_state(
        _state(unlocks={"mentor"}, initiative=False))
    assert any("no keystone initiative" in s for s in no_initiative)

    partial = mig.classify_census_state(_state(unlocks={"mentor"}))
    assert any("partial seat_unlocks set" in s for s in partial)


# ------------------------------------------------------- live fixtures


@pytest.fixture()
def ve_ctx(tmp_path, monkeypatch):
    """Isolate the vision-execution SQLite DB per test."""
    import local_ai.vision_execution.storage as ve_store

    monkeypatch.setattr(ve_store, "_DB_PATH", tmp_path / "ve.db")
    monkeypatch.setattr(ve_store, "_DB_DIR", tmp_path)
    monkeypatch.setattr(ve_store, "_init_done_paths", set())
    monkeypatch.setattr(ve_store, "_thread_local", threading.local())
    return {}


def _seeded_user(email="mig@example.com"):
    user = ve.create_user_account(email, "pw", "Mig")
    keystone_seeding.seed_meet_your_council(user["id"])
    return user["id"]


def _k1_done(user_id, seat_ref):
    tasks = [
        t for t in ve.list_tasks(user_id) if t.get("seat_ref") == seat_ref
    ]
    k1 = keystone_seeding._chain_order(tasks)[0]
    if k1["status"] != "Done":
        ve.update_task(k1["id"], M.TaskUpdate(status="Done"), user_id)


def test_end_to_end_backfill_on_fixture_store(ve_ctx):
    """A pre-sticky-shaped state (conductor K1 Done, no rows) read
    from a real fixture store: the runner records exactly the five
    derived rows, and the derivation is then exhausted."""
    uid = _seeded_user()
    _k1_done(uid, "conductor")  # non-entry flip: records no rows today

    state = mig.read_visitor_state(uid)
    assert state.k1_done.get("conductor") is True
    assert state.unlocks == set()
    assert mig.classify_census_state(state) == []
    assert mig.verify_preservation(state) is True

    recorded = mig.run_backfill_for_user(uid)
    assert recorded == {
        "champion", "mentor", "ambassador", "maverick", "skeptic",
    }
    assert ve.get_seat_unlocks(uid) == recorded

    after = mig.read_visitor_state(uid)
    assert mig.derive_backfill(after) == set()
    assert mig.open_door_set(after.k1_done, after.unlocks, NEW) >= _pre(state)


def test_existing_user_nonstandard_order_superset_and_markers(ve_ctx):
    """E3 fixture: pre-change unlocks incl. a nonstandard completion
    order — post-change doors are a superset, no earned unlock is
    lost, and only the next unfinished seat in JOURNEY_ORDER carries
    the guided meet marker."""
    uid = _seeded_user()
    _k1_done(uid, "guardian")   # records the six sticky rows
    _k1_done(uid, "conductor")
    _k1_done(uid, "skeptic")    # nonstandard: last seat met early

    state = mig.read_visitor_state(uid)
    rows_before = set(ve.get_seat_unlocks(uid))
    backfill = mig.derive_backfill(state)
    post = mig.post_change_door_set(state, backfill)
    assert post >= _pre(state)
    assert mig.verify_preservation(state) is True
    # No recorded unlock row is lost or disturbed.
    assert set(ve.get_seat_unlocks(uid)) == rows_before

    # Markers: guardian + conductor + skeptic K1s are Done, so the
    # offering sits on the champion — the next unfinished seat.
    attention = keystone_seeding.keystone_attention(uid)
    lit = {
        ref: m["reason"]
        for ref, m in attention["markers"].items() if m["attention"]
    }
    assert lit == {"champion": "meet"}

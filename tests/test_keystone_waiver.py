"""Visitor-initiated keystone waivers (O-I-5 addendum §1 / gate E4).

A waiver is an explicit visitor-initiated event recorded at the
trusted boundary — the task-update route carrying the waiver marker
(TaskUpdate.waiver). It is recorded in the existing VE entity-activity
log as a `keystone_waived` event, distinguishable from a meeting
completion (which records only `task_completed`, via _do_reveal).

Pinned here:
- a marker-carrying flip of a later seat's K1 with the Guardian's K1
  still Todo succeeds, records the waiver event BEFORE the
  completion event, waives nothing else, records no unlock rows,
  and creates no introduction (no meeting row, no marker change);
- waiving the ENTRY seat's K1 records the event AND the six sticky
  unlock rows, and satisfies the gate;
- a bare toggle (no marker) records NO waiver event — provenance
  unknown — while its ordinary effects (the flip, unlock recording
  for the entry seat) are unchanged;
- a genuine meeting completion records no waiver event;
- the marker on a non-keystone-1 task records nothing.
"""
from __future__ import annotations

import threading

import pytest

import local_ai.activity as activity_mod
from local_ai.conversation.meeting import MeetingError, MeetingService, MeetingStore
from local_ai.conversation.store import ConversationStore
from local_ai.vision_execution import keystone_seeding
from local_ai.vision_execution import models as M
from local_ai.vision_execution import service as ve

SIX = [
    "conductor", "champion", "mentor", "ambassador", "maverick", "skeptic",
]


@pytest.fixture()
def ve_ctx(tmp_path, monkeypatch):
    """Isolate the vision-execution SQLite DB per test."""
    import local_ai.vision_execution.storage as ve_store

    monkeypatch.setattr(ve_store, "_DB_PATH", tmp_path / "ve.db")
    monkeypatch.setattr(ve_store, "_DB_DIR", tmp_path)
    monkeypatch.setattr(ve_store, "_init_done_paths", set())
    monkeypatch.setattr(ve_store, "_thread_local", threading.local())
    return {}


@pytest.fixture()
def activity_records(monkeypatch):
    records: list[dict] = []

    def _fake_log(**kwargs):
        records.append(kwargs)
        return f"evt-{len(records)}"

    monkeypatch.setattr(activity_mod, "log_activity_simple", _fake_log)
    return records


def _seeded_user(email="waiver@example.com"):
    user = ve.create_user_account(email, "pw", "Waive")
    keystone_seeding.seed_meet_your_council(user["id"])
    return user["id"]


def _k1(user_id, seat_ref):
    tasks = [
        t for t in ve.list_tasks(user_id) if t.get("seat_ref") == seat_ref
    ]
    return keystone_seeding._chain_order(tasks)[0]


def _status(user_id, seat_ref):
    return _k1(user_id, seat_ref)["status"]


def _types_for(records, task_id):
    return [r["type"] for r in records if r.get("entity_id") == task_id]


def _lit(user_id):
    state = keystone_seeding.keystone_attention(user_id)
    return {
        ref: m["reason"] for ref, m in state["markers"].items() if m["attention"]
    }


class FakeGen:
    def __call__(self, prompt, **kwargs):
        if "READ-BACK" in prompt or "has just corrected your first impression" in prompt:
            return (
                "A first impression, anchored in [[u]]your words[[/u]] — correct me."
                "\nStrands: Compass, Logic"
            )
        if "ENCOUNTER" in prompt:
            return "An engaged reply that hears two tensions together."
        return "A plain reply."


_TEACHING_SENTENCE = (
    "My ground is the council and the tree, where parts of your "
    "life need hearing together; bring me the competing priorities "
    "that will not sit together; every new voice changes what the "
    "whole orchestra can play, and I keep the whole of it in ear."
)


def _teaching(gen):
    def wrapper(prompt, **kwargs):
        out = gen(prompt, **kwargs)
        lines = out.split("\n")
        for i, line in enumerate(lines):
            if line.strip().lower().startswith("strands:"):
                lines.insert(i, _TEACHING_SENTENCE)
                break
        else:
            lines.append(_TEACHING_SENTENCE)
        return "\n".join(lines)

    return wrapper


def test_waiver_of_later_seat_records_distinct_event(ve_ctx, activity_records, tmp_path):
    uid = _seeded_user()
    champ_k1 = _k1(uid, "champion")
    ve.update_task(
        champ_k1["id"], M.TaskUpdate(status="Done", waiver=True), uid)

    assert _status(uid, "champion") == "Done"
    types = _types_for(activity_records, champ_k1["id"])
    assert "keystone_waived" in types
    assert "task_completed" in types
    # The waiver is logged before the completion it rides on.
    assert types.index("keystone_waived") < types.index("task_completed")

    # Nothing else was waived: every other K1 is untouched.
    for ref in ("guardian", "conductor", "mentor", "ambassador", "maverick", "skeptic"):
        assert _status(uid, ref) == "Todo", ref
    # No unlock rows (only the ENTRY seat's completion records those).
    assert ve.get_seat_unlocks(uid) == set()
    # No introduction was created: markers unchanged, no meeting row.
    assert _lit(uid) == {"guardian": "intro"}
    svc = MeetingService(
        ConversationStore(tmp_path / "conv.db"),
        MeetingStore(tmp_path / "meetings.db"),
        generate_fn=FakeGen(),
    )
    assert svc.meetings.get(uid, "champion", 1) is None
    # And the waived seat's own meeting still waits for the Guardian:
    # a waiver satisfies no gate but its own task.
    with pytest.raises(MeetingError, match="Guardian opens the council"):
        svc.start(uid, "mentor")


def test_entry_waiver_records_event_unlocks_and_satisfies_gate(
    ve_ctx, activity_records, tmp_path
):
    uid = _seeded_user()
    guardian_k1 = _k1(uid, "guardian")
    ve.update_task(
        guardian_k1["id"], M.TaskUpdate(status="Done", waiver=True), uid)

    types = _types_for(activity_records, guardian_k1["id"])
    assert "keystone_waived" in types
    assert sorted(ve.get_seat_unlocks(uid)) == sorted(SIX)

    svc = MeetingService(
        ConversationStore(tmp_path / "conv.db"),
        MeetingStore(tmp_path / "meetings.db"),
        generate_fn=FakeGen(),
    )
    script = svc._check_beginnable(uid, "mentor", 1)
    assert script is not None


def test_bare_toggle_records_no_waiver_event(ve_ctx, activity_records):
    """No marker → provenance unknown: the flip and (for the entry
    seat) the unlock recording happen exactly as before, but no
    keystone_waived event is recorded."""
    uid = _seeded_user()
    guardian_k1 = _k1(uid, "guardian")
    ve.update_task(guardian_k1["id"], M.TaskUpdate(status="Done"), uid)

    types = _types_for(activity_records, guardian_k1["id"])
    assert "task_completed" in types
    assert "keystone_waived" not in types
    assert sorted(ve.get_seat_unlocks(uid)) == sorted(SIX)


def test_meeting_completion_records_no_waiver_event(ve_ctx, activity_records, tmp_path):
    """A genuine completion through _do_reveal is distinguishable:
    task_completed only, never keystone_waived."""
    uid = _seeded_user()
    svc = MeetingService(
        ConversationStore(tmp_path / "conv.db"),
        MeetingStore(tmp_path / "meetings.db"),
        generate_fn=_teaching(FakeGen()),
    )
    svc.start(uid, "guardian")
    svc.turn(uid, "guardian", "I keep the house running — bills, kids, the calendar.")
    svc.turn(uid, "guardian", "And when something slips, I notice first.")
    state = svc.turn(uid, "guardian", "That's right.")
    if state["status"] != "complete":
        state = svc.complete(uid, "guardian")
    assert state["status"] == "complete"

    types = _types_for(activity_records, _k1(uid, "guardian")["id"])
    assert "task_completed" in types
    assert "keystone_waived" not in types


def test_waiver_marker_on_non_keystone_task_records_nothing(ve_ctx, activity_records):
    uid = _seeded_user()
    tasks = [
        t for t in ve.list_tasks(uid) if t.get("seat_ref") == "champion"
    ]
    k2 = keystone_seeding._chain_order(tasks)[1]
    ve.update_task(k2["id"], M.TaskUpdate(status="Done", waiver=True), uid)
    assert "keystone_waived" not in _types_for(activity_records, k2["id"])

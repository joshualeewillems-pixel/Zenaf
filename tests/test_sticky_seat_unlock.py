"""Sticky seat unlock (Joshua's rule, 2026-10-30: "Once it's open it
should stay open") — as corrected by the entry-seat ruling (O-I-5,
2026-11-11): sticky ACCESS, not sticky markers.

Once a seat's begin door has become available — recorded in
seat_unlocks when the Guardian's (entry seat's) keystone 1 completed
— it stays available even if the Guardian's task later returns to
Todo (Reopen toggle). The MARKERS do not stick: they are a pure
function of current keystone states + JOURNEY_ORDER, so a reopened
entry keystone re-lights the Guardian's "intro" and the guided
"meet" offering goes dark, while the recorded access remains.
Likewise a begun six-seat meeting keeps its tree path. What stays
unchanged: never-opened seats (locked behind Guardian-first ordering
until the Guardian completes or the seat was previously unlocked),
and the availability sets (released / held / unreleased).

Fixture pattern copied from tests/test_meetings.py (temp SQLite DBs,
fake generation) and tests/test_keystone_attention.py (temp VE DB).
"""
from __future__ import annotations

import threading

import pytest

from local_ai.council import meetings as MT
from local_ai.conversation.meeting import MeetingError, MeetingService, MeetingStore
from local_ai.conversation.store import ConversationStore
from local_ai.council import naming
from local_ai.vision_execution import keystone_seeding
from local_ai.vision_execution import models as M
from local_ai.vision_execution import service as ve

SEAT_REFS = [s["seat_ref"] for s in keystone_seeding.KD.SEATS]
SIX = [r for r in SEAT_REFS if r != keystone_seeding.ENTRY_SEAT_REF]


@pytest.fixture()
def ve_ctx(tmp_path, monkeypatch):
    """Isolate the vision-execution SQLite DB per test."""
    import local_ai.vision_execution.storage as ve_store

    monkeypatch.setattr(ve_store, "_DB_PATH", tmp_path / "ve.db")
    monkeypatch.setattr(ve_store, "_DB_DIR", tmp_path)
    monkeypatch.setattr(ve_store, "_init_done_paths", set())
    monkeypatch.setattr(ve_store, "_thread_local", threading.local())
    return {}


class FakeGen:
    """Records prompts; answers by beat so tests can see which frame ran."""

    def __init__(self):
        self.prompts: list[str] = []

    def __call__(self, prompt, **kwargs):
        self.prompts.append(prompt)
        if "has just corrected your first impression" in prompt:
            return (
                "A first impression, anchored in [[u]]your words[[/u]] — correct me."
                "\nStrands: Compass, Logic"
            )
        if "READ-BACK" in prompt:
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


def _svc(tmp_path):
    return MeetingService(
        ConversationStore(tmp_path / "conv.db"),
        MeetingStore(tmp_path / "meetings.db"),
        generate_fn=_teaching(FakeGen()),
    )


def _seeded_user(email="sticky@example.com"):
    user = ve.create_user_account(email, "pw", "Sticky")
    keystone_seeding.seed_meet_your_council(user["id"])
    return user["id"]


def _seat_tasks(user_id, seat_ref):
    tasks = [t for t in ve.list_tasks(user_id) if t.get("seat_ref") == seat_ref]
    return keystone_seeding._chain_order(tasks)


def _set_task(user_id, seat_ref, index, status):
    task = _seat_tasks(user_id, seat_ref)[index]
    ve.update_task(task["id"], M.TaskUpdate(status=status), user_id)


def _lit(user_id):
    state = keystone_seeding.keystone_attention(user_id)
    return {
        ref: m["reason"] for ref, m in state["markers"].items() if m["attention"]
    }


def _meet_again(svc, uid, arch):
    """Open the next run after the latest completed one (the
    non-destructive replacement for restart())."""
    import uuid

    latest = svc.meetings.get_latest_encounter(uid, arch, 1)
    return svc.meet_again(
        uid, arch, 1,
        predecessor_run_id=latest["run_id"],
        request_id=uuid.uuid4().hex,
    )


def _run_guardian_to_completion(svc, uid):
    """Drive the Guardian's (entry seat's) meeting to its close."""
    svc.start(uid, "guardian")
    svc.turn(uid, "guardian", "I keep the house running — bills, kids, the calendar, all of it.")
    svc.turn(
        uid,
        "guardian",
        "And when something slips, I'm the one who notices first.",
    )
    state = svc.turn(uid, "guardian", "That's right.")
    if state["status"] != "complete":
        state = svc.turn(uid, "guardian", "Got it.")
    if state["status"] != "complete":
        state = svc.complete(uid, "guardian")
    assert state["status"] == "complete"
    return state


# ------------------------------------------------------------------ (a)


def test_meet_again_keeps_six_doors_open(ve_ctx, tmp_path):
    """Guardian Done → six doors open → Guardian meet-again → six
    STILL open. "Open" is recorded access (seat_unlocks); the guided
    "meet" marker sits on the journey's next seat only (one at a
    time). The Guardian's own door goes dark (not "intro"): her first
    meeting stays complete — meeting again never un-meets her (the
    keystone never reverts, AC13)."""
    uid = _seeded_user()
    svc = _svc(tmp_path)
    _run_guardian_to_completion(svc, uid)
    for ref in SIX:
        assert keystone_seeding.seat_unlocked(uid, ref) is True, ref
    assert _lit(uid) == {"conductor": "meet"}

    _meet_again(svc, uid, "guardian")

    for ref in SIX:
        assert keystone_seeding.seat_unlocked(uid, ref) is True, ref
    # Guardian's own state stays met: no intro marker, keystone Done.
    # (seat_unlocked is never True for the entry seat itself — the
    # unlock table records only the six non-entry seats.)
    assert "guardian" not in _lit(uid)
    assert naming.keystone_one_done(uid, "guardian") is True


# ------------------------------------------------------------------ (b)


def test_reopen_toggle_keeps_six_doors_open(ve_ctx):
    """Guardian Done (bare toggle) → open → Reopen toggle → STILL open.

    The toggle path is the critical one: it emits no meeting event,
    so a derivation from meeting_completed events alone would miss
    it. The recording hook lives on the task update itself, so the
    toggle records exactly like a genuine completion. Access sticks;
    markers do not — after the reopen, the Guardian's "intro"
    re-lights and no seat carries "meet" (markers are a pure
    function of current keystone states).
    """
    uid = _seeded_user()
    _set_task(uid, "guardian", 0, "Done")
    assert _lit(uid) == {"conductor": "meet"}
    for ref in SIX:
        assert keystone_seeding.seat_unlocked(uid, ref) is True

    _set_task(uid, "guardian", 0, "Todo")

    for ref in SIX:
        assert keystone_seeding.seat_unlocked(uid, ref) is True, ref
    assert _lit(uid) == {"guardian": "intro"}


# ------------------------------------------------------------------ (c)


def test_in_progress_six_meeting_keeps_door_after_guardian_reset(ve_ctx, tmp_path):
    """A begun six meeting keeps its tree path after the Guardian resets."""
    uid = _seeded_user()
    svc = _svc(tmp_path)
    _set_task(uid, "guardian", 0, "Done")
    started = svc.start(uid, "mentor")
    assert started["status"] == "active"

    _set_task(uid, "guardian", 0, "Todo")

    # Access still recorded (the tree path back in) and the row still
    # active (resume needs no begin check, so the overlay reopens
    # it). The mentor carries no marker now — markers follow current
    # keystone states, and the reopened Guardian re-lights "intro".
    assert keystone_seeding.seat_unlocked(uid, "mentor") is True
    assert _lit(uid) == {"guardian": "intro"}
    row = svc.meetings.get(uid, "mentor", 1)
    assert row is not None and row["status"] == "active"
    assert svc.state(uid, "mentor")["status"] == "active"


# ------------------------------------------------------------------ (d)


def test_never_opened_stays_locked_before_guardian_completes(ve_ctx):
    """Fresh account: no six doors, and the begin guard refuses."""
    uid = _seeded_user()
    assert _lit(uid) == {"guardian": "intro"}
    for ref in SIX:
        assert keystone_seeding.seat_unlocked(uid, ref) is False


def test_begin_guard_refuses_never_opened(ve_ctx, tmp_path):
    uid = _seeded_user()
    svc = _svc(tmp_path)
    with pytest.raises(MeetingError, match="meet her first"):
        svc._check_beginnable(uid, "mentor", 1)


# ------------------------------------------------------------------ (e)


def test_guardian_own_door_stays_met_on_meet_again(ve_ctx, tmp_path):
    """The Guardian's own door does NOT revert on Meet Again.

    After meeting again, the Guardian's door is dark (not "intro"):
    her first meeting stays complete and the keystone stays Done —
    while the six stay open (recorded access) and the journey's
    "meet" offering sits on the conductor. Meeting again never
    un-meets her. (seat_unlocked is never True for the entry seat
    itself — the unlock table records only the six non-entry seats.)
    """
    uid = _seeded_user()
    svc = _svc(tmp_path)
    _run_guardian_to_completion(svc, uid)
    assert naming.keystone_one_done(uid, "guardian") is True

    _meet_again(svc, uid, "guardian")

    assert "guardian" not in _lit(uid)
    assert naming.keystone_one_done(uid, "guardian") is True
    for ref in SIX:
        assert keystone_seeding.seat_unlocked(uid, ref) is True, ref
    assert _lit(uid) == {"conductor": "meet"}


# ------------------------------------------------------------------ guard


def test_begin_guard_allows_previously_unlocked_after_reset(ve_ctx, tmp_path):
    """A lit door must actually begin: the guard consults the record.

    Without this, the sticky door would lead to a refusal — a door
    that cannot begin is not "open". The availability sets are
    untouched; only the entry condition gains the sticky exception.
    """
    uid = _seeded_user()
    svc = _svc(tmp_path)
    _set_task(uid, "guardian", 0, "Done")
    _set_task(uid, "guardian", 0, "Todo")

    script = svc._check_beginnable(uid, "mentor", 1)
    assert script is not None
    assert MT.get_script("mentor", 1) is not None


# ------------------------------------------------------------------ misc


def test_toggle_only_completion_records_unlock(ve_ctx):
    """A Done flip on a NON-entry task records nothing."""
    uid = _seeded_user()
    _set_task(uid, "mentor", 0, "Done")
    for ref in SIX:
        assert keystone_seeding.seat_unlocked(uid, ref) is False
    assert _lit(uid) == {"guardian": "intro"}


def test_unlock_is_per_user(ve_ctx):
    """One user's unlock never leaks to another user's tree."""
    u1 = _seeded_user("one@example.com")
    u2 = _seeded_user("two@example.com")
    _set_task(u1, "guardian", 0, "Done")
    for ref in SIX:
        assert keystone_seeding.seat_unlocked(u1, ref) is True, ref
    assert _lit(u1) == {"conductor": "meet"}
    assert _lit(u2) == {"guardian": "intro"}
    for ref in SIX:
        assert keystone_seeding.seat_unlocked(u2, ref) is False


def test_rerecord_is_idempotent_and_recompletion_reopens(ve_ctx):
    """Done → Todo → Done re-records harmlessly; access never flickers."""
    uid = _seeded_user()
    _set_task(uid, "guardian", 0, "Done")
    _set_task(uid, "guardian", 0, "Todo")
    for ref in SIX:
        assert keystone_seeding.seat_unlocked(uid, ref) is True, ref
    assert _lit(uid) == {"guardian": "intro"}
    _set_task(uid, "guardian", 0, "Done")
    for ref in SIX:
        assert keystone_seeding.seat_unlocked(uid, ref) is True, ref
    assert _lit(uid) == {"conductor": "meet"}
    # The guardian is mid-chain after recompletion ([Done, Todo, Todo,
    # Todo]) and carries no marker — "meet" lights only while a seat's
    # first keystone is undone (deliberate semantics change, 2026-11-05).
    assert "guardian" not in _lit(uid)

"""Keystone meetings — the first-meeting encounter and its host service.

Semantics under test (Joshua's design, 2026-10-19 + corrections 2026-10-22;
the encounter runtime, Fellowship P3, 2026-10-23; the Weaver pattern,
2026-10-23):
  - A first meeting is an encounter with objectives, not a stage walk:
    her scripted INTRODUCTION (four bubbles, Joshua's authored text
    verbatim — the greeting and its promise, the two camps among
    her friends, her fascination, her open question) →
    collaboration on the user's own material → one tentative,
    correctable read-back impression (gated on the shared-work
    exchange) → reveal (scripted), and completing it marks keystone
    1 Done. The stage values asserted below are the derived position
    labels the API has always surfaced, not the engine's mechanism.
  - The Guardian is met first; no other seat's first meeting begins until
    the Guardian's keystone 1 is complete. Nobody is introduced by proxy.
    Tests that drive another seat's meeting as their vehicle open the
    entry gate first (_open_entry_gate) — the gate is entry-only.
  - A seat with no written script has no meeting yet — refused honestly.
  - Passing is participation. For the Weaver there is no bank to
    pass through (retired with the dilemma): a pass is conversation.
    The generic bank machinery remains for future scripts.
  - The read-back claim and the user's response are stored verbatim on the
    meeting record as the first impression. Nothing here files training.
  - The redesign's correction semantics (2026-10-23) — a correction
    replaces the stored impression, an acknowledgment leaves it standing,
    and the dialogue carries no system explanation — are covered in
    tests/test_weaver_rewrite.py; filing the impression into the review
    queue is covered by tests/test_meeting_impressions.py.
  - Meetings resume: re-starting never repeats the opening.
"""

from __future__ import annotations

import dataclasses
import json
import threading

import pytest
from fastapi import HTTPException

from local_ai.council import meetings as MT
from local_ai.conversation.meeting import (
    MeetingError,
    MeetingNotFoundError,
    MeetingService,
    MeetingStore,
)
from local_ai.conversation.store import ConversationStore
from local_ai.vision_execution import keystone_seeding
from local_ai.vision_execution import models as M
from local_ai.vision_execution import service as ve


@pytest.fixture()
def ve_ctx(tmp_path, monkeypatch):
    """Isolate the vision-execution SQLite DB per test (test_you_profile pattern)."""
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



#: Test fake voice: every generation output carries a teaching
#: sentence (the fake's dialogue content). No beat trailers: the
#: tutorial-beat mechanism is deleted, and no frame invites them.
#: The first-meeting philosophy is pinned by
#: tests/test_first_meeting_intentions.py; these suites pin the
#: other behaviors.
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


def _svc(tmp_path, gen=None):
    return MeetingService(
        ConversationStore(tmp_path / "conv.db"),
        MeetingStore(tmp_path / "meetings.db"),
        generate_fn=_teaching(gen or FakeGen()),
    )


def _seeded_user(email="meet@example.com"):
    user = ve.create_user_account(email, "pw", "Meet")
    keystone_seeding.seed_meet_your_council(user["id"])
    return user["id"]


def _conductor_k1_status(uid):
    from local_ai.conversation.meeting import _seat_keystone_tasks

    tasks = _seat_keystone_tasks(uid, "conductor")
    return tasks[0]["status"] if tasks else None


def _open_entry_gate(uid):
    """Mark the ENTRY seat's keystone-1 task Done so another seat's first
    meeting may begin (entry-seat correction, O-I-5: the gate is
    entry-only, so a test driving a non-entry seat as its vehicle opens
    the gate first — the same record a completed entry meeting leaves:
    the flip also records the sticky unlocks)."""
    from local_ai.conversation.meeting import _seat_keystone_tasks

    entry = keystone_seeding.ENTRY_SEAT_REF
    tasks = _seat_keystone_tasks(uid, entry)
    ve.update_task(tasks[0]["id"], M.TaskUpdate(status="Done"), uid)


# ------------------------------------------------------------------ start


def test_start_delivers_opening_and_first_question(ve_ctx, tmp_path):
    """FINAL (Joshua, 2026-10-23, ~22:45 PT): the delivered opening
    is her INTRODUCTION, whole — his authored text verbatim, four
    bubbles (the greeting and its promise, the two camps, her
    fascination, her open question), and she waits for the answer.
    (The pattern build served a single scenery question; the
    introduction is the real first move, and nothing else is
    scripted to serve before the user's first turn.)"""
    uid = _seeded_user()
    _open_entry_gate(uid)
    svc = _svc(tmp_path)
    state = svc.start(uid, "conductor")

    assert state["status"] == "active"
    assert state["stage"] == "encounter"
    # Non-destructive Meet Again (Slice 2): the conversation id is
    # run-specific — one conversation per encounter, never shared
    # across runs (AC2).
    assert state["conversation_id"] == f"meeting-conductor-1-{state['run_id']}"
    assert state["run_id"]
    assert state["read_only"] is False
    script = MT.get_script("conductor", 1)
    bodies = [m["body"] for m in state["messages"]]
    assert bodies == list(script.opening)
    assert len(bodies) == 4
    assert bodies[0].startswith("Ah! A new instrument for the orchestra!")
    # The last bubble is her question, left open — it trails off
    # with no terminal punctuation, exactly as he wrote it.
    assert bodies[-1].endswith("Or is the question itself a misunderstanding")
    assert all(m["role"] == "voice" for m in state["messages"])
    assert _conductor_k1_status(uid) != "Done"


def test_resume_never_repeats_opening(ve_ctx, tmp_path):
    uid = _seeded_user()
    _open_entry_gate(uid)
    svc = _svc(tmp_path)
    first = svc.start(uid, "conductor")
    second = svc.start(uid, "conductor")
    assert len(second["messages"]) == len(first["messages"])


def test_start_refusals(ve_ctx, tmp_path):
    svc = _svc(tmp_path)
    user = ve.create_user_account("unseeded@example.com", "pw", "U")
    with pytest.raises(MeetingError, match="hasn't been seeded"):
        svc.start(user["id"], "conductor")
    with pytest.raises(ValueError, match="Unknown seat"):
        svc.start(user["id"], "not-a-seat")

    uid = _seeded_user("seeded@example.com")
    # Mentor's script is registered and released (all-six release,
    # 2026-10-29) — for a seeded user without the Guardian's keystone
    # 1 Done, the refusal is the entry order, not a missing script.
    with pytest.raises(MeetingError, match="Guardian opens the council"):
        svc.start(uid, "mentor")
    # Keystone 2 has no meeting in this build either.
    with pytest.raises(MeetingError, match="isn't written yet"):
        svc.start(uid, "conductor", keystone_index=2)


def test_all_six_seats_released_and_registered():
    """All-six release (2026-10-29): every seat's first meeting is
    registered and released, and neither hold set blocks any seat."""
    from local_ai.conversation.meeting import _UNRELEASED_MEETINGS

    for arch_id in (
        "conductor",
        "mentor",
        "champion",
        "ambassador",
        "skeptic",
        "maverick",
        "guardian",
    ):
        assert MT.get_script(arch_id, 1) is not None
        assert arch_id in MT.RELEASED_FIRST_MEETING_SEATS
        assert (arch_id, 1) not in MT.HELD_FIRST_MEETINGS
        assert (arch_id, 1) not in _UNRELEASED_MEETINGS


def test_guardian_first_guard(ve_ctx, tmp_path, monkeypatch):
    """Even with a script registered, another seat's first meeting waits
    for the Guardian's — the entry order is a rule, not a default."""
    uid = _seeded_user()
    fake = dataclasses.replace(MT.get_script("conductor", 1), archetype_id="mentor")
    monkeypatch.setitem(MT.SCRIPTS, ("mentor", 1), fake)
    svc = _svc(tmp_path)
    with pytest.raises(MeetingError, match="Guardian opens the council"):
        svc.start(uid, "mentor")


# -------------------------------------------------------------- the beats


def test_full_meeting_arc_completes_keystone(ve_ctx, tmp_path):
    uid = _seeded_user()
    _open_entry_gate(uid)
    gen = FakeGen()
    svc = _svc(tmp_path, gen)
    svc.start(uid, "conductor")

    # UPDATED for the Weaver pattern: the first substantive turn
    # begins the shared work — the fake's read is offered in the
    # generation and HELD by the impression gate (only the reply
    # movement, or the honest fallback, is spoken). The prompt
    # accounting is the P3 invariant, unchanged: ONE generation
    # carrying both frames (the two-speed responsiveness gate).
    state = svc.turn(uid, "conductor", "I triage by what breaks first if I ignore it.")
    assert state["stage"] == "encounter"
    assert len(gen.prompts) == 1
    assert "ENCOUNTER" in gen.prompts[0]
    assert "READ-BACK" in gen.prompts[0]

    # The second substantive turn: the gate is satisfied, and the
    # impression lands.
    state = svc.turn(
        uid, "conductor",
        "Mostly I protect the mornings before anything else gets a vote.",
    )
    assert state["stage"] == "readback"
    bodies = [m["body"] for m in state["messages"]]
    # The fake's claim text carries weave markers; the spoken claim
    # does not (evidence/expression separation, 2026-10-23): the
    # words survive, the markup does not — dialogue is hers now.
    assert any("A first impression, anchored in your words — correct me." in b for b in bodies)
    assert not any("[[u]]" in b for b in bodies)

    # UPDATED for the adaptivity fix: no orientation beat follows the
    # read-back response. The correction is answered (the revised
    # impression is spoken), and because the fake gives no thread
    # trailer and the correction is substantive new material, the
    # deterministic estimate keeps the encounter open in the
    # post-recognition phase — derived stage label "orientation",
    # as the API has always named that position.
    state = svc.turn(uid, "conductor", "Mostly right — except I protect mornings first.")
    assert state["stage"] == "orientation"
    assert state["status"] == "active"  # not complete yet
    assert _conductor_k1_status(uid) != "Done"
    bodies = [m["body"] for m in state["messages"]]
    # Nothing quotes the record back — no pulled-item excerpt, no
    # "waits in your review" — and the bookkeeping line itself never
    # reaches the user. The strands live on the record.
    assert any("Mostly right — except I protect mornings first." in b for b in bodies)
    assert not any("the heart of my first impression" in b for b in bodies)
    assert not any("waits in your review" in b for b in bodies)
    assert not any(b.strip().startswith("Strands:") for b in bodies)

    state = svc.turn(uid, "conductor", "Got it.")
    # UPDATED for decoupled recognition (no-scripting build,
    # 2026-10-29): the answering turn completes the recognition,
    # not the meeting — the close comes on the visitor's word, and
    # it speaks no scripted reveal.
    assert state["status"] == "active"
    state = svc.complete(uid, "conductor")
    assert state["status"] == "complete"
    assert state["stage"] == "complete"
    script = MT.get_script("conductor", 1)
    bodies = [m["body"] for m in state["messages"]]
    for paragraph in script.reveal:
        assert paragraph not in bodies

    # Keystone 1 flipped; the record kept both sides of the read-back
    # verbatim, and the strand attribution lives on the record (the
    # intelligence layer), not in anything the Weaver said.
    assert _conductor_k1_status(uid) == "Done"
    row = svc.meetings.get(uid, "conductor", 1)
    assert row["readback_claim"].startswith("A first impression")
    assert row["readback_response"] == "Mostly right — except I protect mornings first."
    assert json.loads(row["readback_strands"]) == ["Compass", "Logic"]

    # Attention moves on — one seat at a time (entry-seat correction,
    # PR #520, 2026-11-29; pinned by test_keystone_attention.py): the
    # "meet" marker lights only on the first post-entry seat whose K1
    # is undone — the Champion. The Conductor is mid-chain (K1 Done,
    # chain incomplete) and carries no marker until the recognition
    # stage; the Mentor is not first in journey order.
    attention = keystone_seeding.keystone_attention(uid)
    assert attention["markers"]["champion"] == {"attention": True, "reason": "meet"}
    assert attention["markers"]["conductor"] == {"attention": False, "reason": None}
    assert attention["markers"]["mentor"] == {"attention": False, "reason": None}


def test_pass_is_conversation_for_the_weaver(ve_ctx, tmp_path):
    """REWRITES test_pass_offers_next_question_without_llm and
    test_passing_the_whole_bank_still_reaches_readback (Weaver
    pattern, 2026-10-23): both pinned bank mechanics — a pass
    serving the next scripted question at no generation cost, and
    bank exhaustion forming the impression. The Weaver's bank is
    retired, so neither contract exists for her: a pass is answered
    in character (one conversational generation), no scripted
    question is served (there are none), and no impression can be
    conjured by passing — the gate requires the shared work. The
    generic bank machinery remains in the runtime for future
    scripts; it is unit-tested there (test_weaver_pattern)."""
    uid = _seeded_user()
    _open_entry_gate(uid)
    gen = FakeGen()
    svc = _svc(tmp_path, gen)
    svc.start(uid, "conductor")
    script = MT.get_script("conductor", 1)
    assert script.questions == ()

    state = svc.turn(uid, "conductor", "pass")
    assert state["stage"] == "encounter"
    # One conversational generation under the turn frame — the pass
    # reached the model because there is no bank to answer it.
    assert len(gen.prompts) == 1
    assert "conductor of this workshop" in gen.prompts[0]
    row = svc.meetings.get(uid, "conductor", 1)
    assert row["readback_claim"] == ""

    state = svc.turn(uid, "conductor", "next question")
    assert state["stage"] == "encounter"
    assert len(gen.prompts) == 2
    row = svc.meetings.get(uid, "conductor", 1)
    assert row["readback_claim"] == ""


def test_substantive_no_is_an_answer_not_a_pass(ve_ctx, tmp_path):
    uid = _seeded_user()
    _open_entry_gate(uid)
    svc = _svc(tmp_path)
    svc.start(uid, "conductor")
    # A substantive "no" engages the encounter (it is not routed as
    # navigation): the shared work begins, and the read follows on
    # the next substantive turn — never on this one (the gate).
    state = svc.turn(uid, "conductor", "No — I decide by deadline, every time.")
    assert state["stage"] == "encounter"
    state = svc.turn(
        uid, "conductor", "Deadlines first, then everything else gets scheduled."
    )
    assert state["stage"] == "readback"


# ------------------------------------------------------------------ pause


def test_pause_and_resume(ve_ctx, tmp_path):
    uid = _seeded_user()
    _open_entry_gate(uid)
    svc = _svc(tmp_path)
    svc.start(uid, "conductor")
    state = svc.pause(uid, "conductor")
    assert state["status"] == "paused"
    count = len(state["messages"])
    state = svc.start(uid, "conductor")
    assert state["status"] == "active"
    assert len(state["messages"]) == count  # resumed, not restarted


def test_turn_without_a_meeting_is_refused(ve_ctx, tmp_path):
    uid = _seeded_user()
    svc = _svc(tmp_path)
    with pytest.raises(MeetingError, match="No meeting is in progress"):
        svc.turn(uid, "conductor", "hello?")


def test_completed_meeting_cannot_be_replayed(ve_ctx, tmp_path):
    uid = _seeded_user()
    _open_entry_gate(uid)
    svc = _svc(tmp_path)
    svc.start(uid, "conductor")
    svc.turn(uid, "conductor", "Deadlines first, then everything else.")
    svc.turn(uid, "conductor", "Deadlines first, then everything else, every time.")
    # UPDATED for the adaptivity fix + the Weaver pattern: the
    # read itself took the shared-work exchange first — and
    # UPDATED for decoupled recognition (no-scripting build,
    # 2026-10-29): the answering turn completes the recognition,
    # not the meeting; the visitor's Complete action closes it.
    state = svc.turn(uid, "conductor", "That's right.")
    assert state["status"] == "active"
    state = svc.complete(uid, "conductor")
    assert state["status"] == "complete"
    state = svc.start(uid, "conductor")
    assert state["status"] == "complete"
    # S2: a turn to a completed encounter is refused with the
    # encounter_finalized code (AC7) — the wording changed with the
    # encounter lifecycle; the refusal itself is unchanged.
    with pytest.raises(MeetingError, match="has reached its close") as exc_info:
        svc.turn(uid, "conductor", "again?")
    assert exc_info.value.code == "encounter_finalized"


def test_question_after_recognition_is_answered_in_conversation(ve_ctx, tmp_path):
    """REWRITTEN for the adaptivity fix (was: the orientation beat's
    one Q&A exchange, then the reveal). There is no orientation beat:
    after recognition, a question is ordinary conversation — one
    generation under the conversational frame, with the workshop
    facts riding as prepared context. UPDATED for decoupled
    recognition (no-scripting build, 2026-10-29): a settled turn
    no longer closes either — the meeting closes on the visitor's
    word, silently (no scripted reveal)."""

    class ThreadGen:
        def __init__(self):
            self.prompts: list[str] = []

        def __call__(self, prompt, **kwargs):
            self.prompts.append(prompt)
            if "READ-BACK" in prompt:
                return (
                    "A first impression, anchored in plain words — correct me."
                    "\nStrands: Compass, Logic"
                )
            if "Whatever its valence" in prompt:
                # The answer to the impression leaves a thread open.
                return "Fair enough.\n[[thread:open]]"
            if "conductor of this workshop" in prompt:
                if "settled now" in prompt:
                    return "Then we're heard.\n[[thread:settled]]"
                return "It lives on the bench, same as everything here.\n[[thread:open]]"
            return "A plain reply."

    uid = _seeded_user()
    _open_entry_gate(uid)
    gen = ThreadGen()
    svc = _svc(tmp_path, gen)
    svc.start(uid, "conductor")
    # UPDATED for the Weaver pattern: two substantive turns to the
    # read (the gate), then an answer that leaves the thread open.
    svc.turn(uid, "conductor", "I plan in pencil and improvise in ink.")
    svc.turn(uid, "conductor", "And I keep the pencil sharp — plans are drafts, not promises.")
    svc.turn(uid, "conductor", "Close enough.")
    state = svc.turn(uid, "conductor", "Where does that impression actually live?")
    assert state["status"] == "active"  # the open question holds it open
    bodies = [m["body"] for m in state["messages"]]
    assert any("It lives on the bench, same as everything here." in b for b in bodies)
    # The answer was framed by the workshop facts, not improvised:
    # the facts block rides the conversational frame as context.
    assert "conductor of this workshop" in gen.prompts[-1]
    assert "seven rather incompatible parts" in gen.prompts[-1]

    state = svc.turn(uid, "conductor", "Alright — settled now, thank you.")
    assert state["status"] == "active"  # settled no longer closes
    state = svc.complete(uid, "conductor")
    assert state["status"] == "complete"
    script = MT.get_script("conductor", 1)
    bodies = [m["body"] for m in state["messages"]]
    for paragraph in script.reveal:
        assert paragraph not in bodies


def test_script_without_orientation_goes_straight_to_reveal(ve_ctx, tmp_path, monkeypatch):
    """UPDATED for the adaptivity fix: there is no orientation beat
    for ANY script now. UPDATED for decoupled recognition
    (no-scripting build, 2026-10-29; six-seat references build for
    the Mentor): neither half closes on recognition any more — the
    Weaver closes on the visitor's word, and the mentor stand-in
    now builds through the authored (decoupled) Mentor builder, so
    it too stays active until the visitor's Complete action. The
    shared point stands: no orientation stop anywhere."""
    uid = _seeded_user()
    _open_entry_gate(uid)
    base = MT.get_script("conductor", 1)
    plain = dataclasses.replace(
        base, archetype_id="mentor", character="Gardener",
        orientation_intro=(), pulled_item_template="", pulled_where_template="",
        orientation=(), orientation_frame="", orientation_facts="",
    )
    monkeypatch.setitem(MT.SCRIPTS, ("mentor", 1), plain)
    # The release gate (Guardian build): a stand-in script still has
    # to be released to begin, so this fixture releases the mentor
    # for the test — the test's subject is orientation-less closing,
    # not release policy, which test_guardian_first_meeting covers.
    monkeypatch.setattr(
        MT, "RELEASED_FIRST_MEETING_SEATS", frozenset({"conductor", "mentor"})
    )
    svc = _svc(tmp_path)
    # Conductor first, then the mentor. The Weaver's drive carries
    # the pattern's shape: shared work, the read, then the answer —
    # but recognition no longer closes her meeting; the visitor's
    # Complete action does. The mentor stand-in now builds through
    # the authored (decoupled) Mentor builder, so its drive is the
    # same shape: recognition leaves it active, and the visitor's
    # Complete action closes it.
    svc.start(uid, "conductor")
    svc.turn(uid, "conductor", "Slow is smooth, and smooth is fast in the end.")
    svc.turn(uid, "conductor", "That's how I approach my own work, too.")
    state = svc.turn(uid, "conductor", "Yes.")
    assert state["status"] == "active"
    state = svc.complete(uid, "conductor")
    assert state["status"] == "complete"
    assert _conductor_k1_status(uid) == "Done"

    svc.start(uid, "mentor")
    svc.turn(uid, "mentor", "I learned patience the hard way.")
    state = svc.turn(uid, "mentor", "That's fair.")
    assert state["status"] == "active"  # no orientation stop anywhere
    state = svc.complete(uid, "mentor")
    assert state["status"] == "complete"


# -------------------------------------------------------------------- API


def test_api_flow_and_conflict_mapping(ve_ctx, tmp_path, monkeypatch):
    import api.routes.conversation_routes as routes

    uid = _seeded_user("api@example.com")
    _open_entry_gate(uid)
    svc = _svc(tmp_path)
    monkeypatch.setattr(routes, "_meeting_service", lambda: svc)
    user = {"id": uid}

    state = routes.meeting_start(routes.MeetingStartBody(archetype_id="conductor"), user)
    assert state["status"] == "active"

    # A design refusal maps to 409: for a seeded user who has not
    # completed the entry seat's first meeting, another seat's first
    # meeting is refused by the entry gate (Guardian-first).
    uid2 = _seeded_user("api-fresh@example.com")
    with pytest.raises(HTTPException) as exc:
        routes.meeting_start(
            routes.MeetingStartBody(archetype_id="mentor"), {"id": uid2}
        )
    assert exc.value.status_code == 409

    # UPDATED for the Weaver pattern: the first turn begins the
    # shared work (stage encounter); the read lands on the second.
    state = routes.meeting_turn(
        routes.MeetingTurnBody(archetype_id="conductor", message="I plan, then improvise."),
        user,
    )
    assert state["stage"] == "encounter"

    state = routes.meeting_turn(
        routes.MeetingTurnBody(
            archetype_id="conductor",
            message="I plan in pencil, then improvise in ink, most days.",
        ),
        user,
    )
    assert state["stage"] == "readback"

    fetched = routes.meeting_state("conductor", 1, user)
    assert fetched["stage"] == "readback"
    assert fetched["has_script"] is True

    state = routes.meeting_turn(
        routes.MeetingTurnBody(archetype_id="conductor", message="Right."),
        user,
    )
    # UPDATED for the adaptivity fix: the answering turn completes
    # the recognition; there is no orientation stop where the
    # demeanor is still locked. UPDATED for decoupled recognition
    # (no-scripting build, 2026-10-29): the meeting itself closes
    # on the visitor's Complete action, which unlocks the demeanor.
    assert state["status"] == "active"
    assert state["stage"] == "orientation"
    state = routes.meeting_complete(
        routes.MeetingCompleteBody(archetype_id="conductor"), user
    )
    assert state["status"] == "complete"
    assert state["stage"] == "complete"
    assert state["character"] == "Weaver"
    assert state["demeanor"] and "loose thread" in state["demeanor"]


# ----------------------------------------------------------------- restart


def _run_conductor_to_completion(
    svc, uid,
    answer="I work by deadlines first, then everything else follows.",
    response="That's right.",
):
    """Drive the Weaver's meeting to its close under the pattern's
    shape: a first substantive turn (the shared work begins), a
    second (the read lands), then the response to the impression.
    UPDATED for decoupled recognition (no-scripting build,
    2026-10-29): recognition no longer closes — the visitor's own
    Complete action finishes it."""
    _open_entry_gate(uid)
    svc.start(uid, "conductor")
    svc.turn(uid, "conductor", answer)
    svc.turn(
        uid, "conductor",
        "And in my own work it's the same — what breaks first gets my hands first.",
    )
    state = svc.turn(uid, "conductor", response)
    if state["status"] != "complete":
        # The answer left a thread open (a substantive correction,
        # under the deterministic estimate): one settled turn ends it.
        state = svc.turn(uid, "conductor", "Got it.")
    if state["status"] != "complete":
        # Recognition is a moment, not a close: complete on the
        # visitor's word.
        state = svc.complete(uid, "conductor")
    return state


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


def test_meet_again_refusals(ve_ctx, tmp_path):
    uid = _seeded_user()
    _open_entry_gate(uid)
    svc = _svc(tmp_path)

    # No meeting on record at all.
    with pytest.raises(MeetingNotFoundError, match="No encounter ever existed"):
        svc.meet_again(uid, "conductor", 1, predecessor_run_id="no-such-run", request_id="req-1")
    # A seat with no meeting on record — same gate as above.
    with pytest.raises(MeetingNotFoundError, match="No encounter ever existed"):
        svc.meet_again(uid, "mentor", 1, predecessor_run_id="no-such-run", request_id="req-2")
    with pytest.raises(ValueError, match="Unknown seat"):
        svc.meet_again(uid, "not-a-seat", 1, predecessor_run_id="x", request_id="req-3")

    # In progress (active or paused) is resumable, never a predecessor.
    svc.start(uid, "conductor")
    run = svc.meetings.get_latest_encounter(uid, "conductor", 1)
    with pytest.raises(MeetingError, match="still in progress"):
        svc.meet_again(uid, "conductor", 1, predecessor_run_id=run["run_id"], request_id="req-4")
    svc.pause(uid, "conductor")
    with pytest.raises(MeetingError, match="still in progress"):
        svc.meet_again(uid, "conductor", 1, predecessor_run_id=run["run_id"], request_id="req-5")


# test_restart_archives_run_resets_state_and_reverts_keystone REMOVED
# (Slice 6, AC10): it asserted the delete-based restart — the archive,
# the keystone revert to Todo, the face re-locking. All of it is
# superseded by the non-destructive model; the preservation properties
# it pinned now live in tests/test_meet_again_ac1_ac2_ac4.py (AC1: the
# successor leaves the predecessor byte-identical, including its
# archive rows; the keystone stays Done, AC13).

def test_meet_again_reruns_and_recompletes(ve_ctx, tmp_path):
    uid = _seeded_user()
    svc = _svc(tmp_path)
    _run_conductor_to_completion(svc, uid)
    _meet_again(svc, uid, "conductor")

    # A fresh run delivers the opening again and runs the whole arc;
    # completing it keeps keystone 1 Done (it never reverts, AC13).
    # (Opening shape as in test_start_delivers_opening_and_first_question
    # — her introduction, four authored bubbles.)
    state = svc.start(uid, "conductor")
    assert state["status"] == "active"
    script = MT.get_script("conductor", 1)
    bodies = [m["body"] for m in state["messages"]]
    assert bodies == list(script.opening)

    svc.turn(uid, "conductor", "Second time: I start with people, not tasks.")
    svc.turn(uid, "conductor", "Second time: people first, whatever the deadline says.")
    # UPDATED for the adaptivity fix: the answering turn completes
    # the recognition. UPDATED for decoupled recognition
    # (no-scripting build, 2026-10-29): the rerun itself closes on
    # the visitor's word.
    state = svc.turn(uid, "conductor", "Yes, that's the shape of it.")
    assert state["status"] == "active"
    state = svc.complete(uid, "conductor")
    assert state["status"] == "complete"
    assert _conductor_k1_status(uid) == "Done"

    # A second Meet Again opens run 3; all three runs are retained as
    # encounters (nothing is archived-away), and the second run's
    # transcript still carries its own second-time lines.
    run2 = svc.meetings.get_latest_encounter(uid, "conductor", 1)
    _meet_again(svc, uid, "conductor")
    encounters = svc.list_encounters(uid, "conductor", 1)
    assert [e["run_number"] for e in encounters] == [1, 2, 3]
    run2_bodies = [
        m["body"]
        for m in svc.conversations.history(uid, run2["conversation_id"], limit=500)
    ]
    assert "Second time: I start with people, not tasks." in run2_bodies


def test_restart_route_is_retired():
    """AC3: POST /conversation/meeting/restart is gone — the route
    table carries meet-again and no restart (T-S3-11 pins the
    function-level retirement; this pins the HTTP surface)."""
    import api.routes.conversation_routes as routes

    paths = {r.path for r in routes.router.routes}
    assert "/conversation/meeting/restart" not in paths
    assert "/conversation/meeting/meet-again" in paths
    assert not hasattr(routes, "meeting_restart")
    assert not hasattr(routes, "MeetingRestartBody")


# -- Visitor-initiated completion (the close fix, 2026-10-24) ---------------
# A meeting could only reach its close through the runtime's own verdict:
# a visitor who said "we're done here" and was answered "Done" could still
# find the meeting sitting active, with no way to complete it and therefore
# no way to meet again. complete() is the visitor's own close action.

def test_complete_refusals(ve_ctx, tmp_path):
    uid = _seeded_user()
    svc = _svc(tmp_path)

    # No meeting on record at all.
    with pytest.raises(MeetingError, match="no meeting in progress"):
        svc.complete(uid, "conductor")
    # A seat with no meeting on record — same row gate as above.
    with pytest.raises(MeetingError, match="no meeting in progress"):
        svc.complete(uid, "mentor")
    with pytest.raises(ValueError, match="Unknown seat"):
        svc.complete(uid, "not-a-seat")


def test_complete_active_meeting_without_recognition(ve_ctx, tmp_path):
    """The stuck case: a short exchange that never produced an impression
    still completes cleanly — silent close (no scripted reveal for
    decoupled meetings), task Done, turns refused, Meet Again unlocked.
    Nothing is filed without a read-back."""
    uid = _seeded_user()
    _open_entry_gate(uid)
    svc = _svc(tmp_path)
    svc.start(uid, "conductor")
    svc.turn(uid, "conductor", "Just poking around — a friend said to look in.")

    state = svc.complete(uid, "conductor")

    assert state["status"] == "complete"
    assert _conductor_k1_status(uid) == "Done"
    script = MT.get_script("conductor", 1)
    bodies = [m["body"] for m in state["messages"]]
    for paragraph in script.reveal:
        assert paragraph not in bodies

    # A completed meeting takes no more turns, and Meet again is open.
    # S2: refused with the encounter_finalized code (AC7).
    with pytest.raises(MeetingError, match="has reached its close") as exc_info:
        svc.turn(uid, "conductor", "One more thing.")
    assert exc_info.value.code == "encounter_finalized"
    # Meet Again opens run 2; the keystone never reverts (AC13) and
    # the face stays unlocked — a later run never re-locks it.
    from local_ai.council import naming

    out = _meet_again(svc, uid, "conductor")
    assert out["encounter"]["run_number"] == 2
    assert _conductor_k1_status(uid) == "Done"
    assert naming.keystone_one_done(uid, "conductor") is True


def test_complete_paused_meeting(ve_ctx, tmp_path):
    uid = _seeded_user()
    _open_entry_gate(uid)
    svc = _svc(tmp_path)
    svc.start(uid, "conductor")
    svc.pause(uid, "conductor")
    assert svc.state(uid, "conductor")["status"] == "paused"

    state = svc.complete(uid, "conductor")

    assert state["status"] == "complete"
    assert _conductor_k1_status(uid) == "Done"


def test_complete_is_idempotent(ve_ctx, tmp_path):
    """Completing twice speaks no scripted reveal at all (decoupled
    close, no-scripting build, 2026-10-29) — the second call returns
    the completed state unchanged."""
    uid = _seeded_user()
    _open_entry_gate(uid)
    svc = _svc(tmp_path)
    svc.start(uid, "conductor")
    first = svc.complete(uid, "conductor")
    script = MT.get_script("conductor", 1)
    assert [m["body"] for m in first["messages"]].count(script.reveal[0]) == 0

    second = svc.complete(uid, "conductor")

    assert second["status"] == "complete"
    assert [m["body"] for m in second["messages"]] == [m["body"] for m in first["messages"]]


def test_complete_api_mapping(ve_ctx, tmp_path, monkeypatch):
    import api.routes.conversation_routes as routes

    uid = _seeded_user("complete-api@example.com")
    _open_entry_gate(uid)
    svc = _svc(tmp_path)
    monkeypatch.setattr(routes, "_meeting_service", lambda: svc)
    user = {"id": uid}

    # Nothing in progress → the refusal maps to 409.
    with pytest.raises(HTTPException) as exc:
        routes.meeting_complete(routes.MeetingCompleteBody(archetype_id="conductor"), user)
    assert exc.value.status_code == 409

    svc.start(uid, "conductor")
    state = routes.meeting_complete(routes.MeetingCompleteBody(archetype_id="conductor"), user)
    assert state["status"] == "complete"
    assert _conductor_k1_status(uid) == "Done"


# -- The feel fixes (Joshua's first live run, 2026-10-23) ---------------------

def test_acknowledgment_detection_is_human_shaped():
    """'Ok sounds good' must proceed to the reveal, not be answered as if
    it were a question (the live run's worst break). Contrast words and
    real questions still route to the framed answer."""
    from local_ai.conversation.meeting import _is_acknowledgment

    assert _is_acknowledgment("Ok sounds good")
    assert _is_acknowledgment("ok")
    assert _is_acknowledgment("Yeah, that's right")
    assert _is_acknowledgment("Perfect, thanks")
    assert not _is_acknowledgment("Yes, but what about the review queue?")
    assert not _is_acknowledgment("Where does that impression live?")
    assert not _is_acknowledgment("Ok but actually I disagree with the strands")
    assert not _is_acknowledgment(
        "I mostly agree and the second strand feels right to me overall"
    )


def test_the_record_is_never_quoted_back_in_dialogue(ve_ctx, tmp_path):
    """Redesign (2026-10-23), strengthened by the adaptivity fix: the
    dialogue never quotes the read-back or the user's answer back at
    them — the self-quoting audit log was purged from the Weaver's
    dialogue entirely, and the pause that once carried it is retired.
    The full verbatim texts live on the record and in review
    (interface layer); in the room, each is spoken exactly once: the
    claim by the Weaver, the answer by the user."""
    uid = _seeded_user()
    _open_entry_gate(uid)
    long_answer = (
        "I decide by writing the whole tangle down first, then I sleep on "
        "it, then I ask the one person who will tell me the truth even "
        "when it stings, and only then do I actually choose anything."
    )
    svc = _svc(tmp_path, FakeGen())
    svc.start(uid, "conductor")
    svc.turn(uid, "conductor", long_answer)
    # UPDATED for the Weaver pattern: a second substantive turn
    # carries the read (the gate), then the answer closes it.
    svc.turn(uid, "conductor", "And honestly, the sleeping on it is the part I never skip.")
    state = svc.turn(uid, "conductor", "Close enough.")
    # UPDATED for decoupled recognition (no-scripting build,
    # 2026-10-29): recognition completes the recognition, not the
    # meeting — the meeting proceeds in the orientation phase.
    assert state["stage"] == "orientation"
    bodies = [m["body"] for m in state["messages"]]
    assert bodies.count(long_answer) == 1  # the user's own bubble only
    claim = svc.meetings.get(uid, "conductor", 1)["readback_claim"]
    assert bodies.count(claim) == 1  # the read-back bubble only
    assert not any("the heart of my first impression" in b for b in bodies)
    assert not any("waits in your review" in b for b in bodies)


def test_weave_markers_never_reach_dialogue_or_the_record(ve_ctx, tmp_path, monkeypatch):
    """REWRITTEN for the Mad Lib ruling (Joshua, 2026-10-23): the old
    contract kept [[u]] markers in the spoken claim and on the record
    (for the client's amber rendering) and stripped them only where
    the record was quoted back. That structure is gone. Evidence and
    expression are separate layers now: no frame asks for weaving,
    and when a model emits markers anyway — splicing the user's
    first-person phrases into her sentences, exactly the failure
    this guards — the runtime strips the markup from everything she
    speaks AND from the stored claim. The words survive; the splice
    markup does not. (The user's own verbatim texts, stored as
    evidence, are never touched by this.) The pulled-item templates
    are retired from dialogue entirely: even a template-bearing
    script produces no quoted-record bubble.
    """

    class WovenGen:
        def __init__(self):
            self.prompts: list[str] = []

        def __call__(self, prompt, **kwargs):
            self.prompts.append(prompt)
            if "READ-BACK" in prompt:
                return (
                    "A first impression, plainly put: you lead from "
                    "[[u]]intuition based usually[[/u]], and you only shift "
                    "tracks when [[u]]there's something practical pressing "
                    "hard on the day, the kind of tangle that has to be "
                    "written down in full before it can be slept on[[/u]] "
                    "— tell me where that reading is wrong."
                    "\nStrands: Compass, Logic"
                )
            if "ENCOUNTER" in prompt:
                return "An engaged reply that hears two tensions together."
            return "A plain reply."

    # A template-bearing script (the pre-redesign shape): the runtime
    # must never format it into dialogue now.
    quoting_script = dataclasses.replace(
        MT.CONDUCTOR_FIRST_MEETING,
        pulled_item_template=(
            "Here is the one thing I pulled from it \u2014 the heart of "
            "my first impression: \u201c{claim}\u201d And the heart of "
            "your answer: \u201c{response}\u201d"
        ),
    )
    monkeypatch.setitem(MT.SCRIPTS, ("conductor", 1), quoting_script)

    uid = _seeded_user()
    _open_entry_gate(uid)
    svc = _svc(tmp_path, WovenGen())
    svc.start(uid, "conductor")
    svc.turn(
        uid, "conductor",
        "Intuition based usually, unless something practical is pressing.",
    )
    # UPDATED for the Weaver pattern: the woven impression rides
    # the second substantive turn (the gate holds the first).
    # UPDATED for decoupled recognition (no-scripting build,
    # 2026-10-29): the answer turn completes the recognition, not
    # the meeting.
    svc.turn(uid, "conductor", "Close enough.")
    state = svc.turn(uid, "conductor", "Close enough.")
    assert state["stage"] == "orientation"
    bodies = [m["body"] for m in state["messages"]]
    # No marker — whole, severed, or malformed — in anything spoken.
    assert not any("[[" in b or "[/u" in b for b in bodies)
    # No pulled-item bubble exists to leak through.
    assert not any("the heart of my first impression" in b for b in bodies)
    # The woven words themselves survive in her claim; only the
    # markup is gone — in the bubble and on the record alike.
    assert any("intuition based usually" in b for b in bodies)
    row = svc.meetings.get(uid, "conductor", 1)
    assert "[[" not in row["readback_claim"]
    assert "intuition based usually" in row["readback_claim"]
    assert "there's something practical pressing" in row["readback_claim"]


def test_strip_weave_markers_keeps_words_drops_markup():
    """Unit coverage for the stripper: canonical pairs, the malformed
    closings sanitize_weave tolerates, and plain text passthrough."""
    from local_ai.conversation.weave import strip_weave_markers as _strip_weave_markers

    assert _strip_weave_markers("lead from [[u]]your words[[/u]] here") == \
        "lead from your words here"
    assert _strip_weave_markers("a [[u]]span[/u]] b") == "a span b"
    assert _strip_weave_markers("a [[u]]span[/[/u]] b") == "a span b"
    assert _strip_weave_markers("no markers at all") == "no markers at all"
    assert _strip_weave_markers("") == ""


def test_ok_sounds_good_closes_on_recognition(ve_ctx, tmp_path):
    """REWRITTEN for the adaptivity fix (the live-run break, in its
    new form): 'Ok sounds good' answering the impression must be
    received as the acknowledgment it is — one brief generated
    reply — never answered as if it were a question, and never with
    an improvised second introduction.
    (The orientation beat it once stumbled into no longer exists;
    and acks now generate precisely so the close decision is the
    model's semantic judgment, not a phrase match.)
    UPDATED for decoupled recognition (no-scripting build,
    2026-10-29): the ack completes the recognition, not the meeting
    — the recognition turn spends a second generation on the live
    introduction, and no scripted reveal follows."""
    uid = _seeded_user()
    _open_entry_gate(uid)
    gen = FakeGen()
    svc = _svc(tmp_path, gen)
    svc.start(uid, "conductor")
    svc.turn(uid, "conductor", "I plan in pencil and improvise in ink.")
    # UPDATED for the Weaver pattern: a second substantive turn
    # carries the read before the acknowledgment can answer it.
    svc.turn(uid, "conductor", "I plan in pencil and improvise in ink — the ink is where it gets real.")
    prompts_before = len(gen.prompts)
    state = svc.turn(uid, "conductor", "Ok sounds good")
    assert state["status"] == "active"
    new_prompts = gen.prompts[prompts_before:]
    assert len(new_prompts) == 2  # her reply + the live introduction
    assert not any("ORIENTATION" in p for p in new_prompts)
    bodies = [m["body"] for m in state["messages"]]
    script = MT.get_script("conductor", 1)
    for paragraph in script.reveal:
        assert paragraph not in bodies


# ---------------------------------------------------------------------------
# Amendment E: the naming rule's met set, end to end.
# ---------------------------------------------------------------------------

def test_met_seats_counts_completed_first_meetings_only(tmp_path):
    # A completed K1 unlocks the character name; a begun-but-active
    # meeting, a K2 completion, or another user's row does not.
    # Non-destructive Meet Again (Slice 2): met_seats reads the
    # ENCOUNTERS, never the meetings rows (amendment §1) — the setup
    # creates encounter rows directly, and a meetings row marked
    # complete WITHOUT an encounter row does not count.
    store = MeetingStore(tmp_path / "meetings.db")
    store.create_encounter(
        run_id="run-champion-1", user_id="u1", archetype_id="champion",
        keystone_index=1, run_number=1,
        conversation_id="meeting-champion-1-run-champion-1",
        status="complete", finalized_at="2026-11-09T00:00:00Z",
    )
    store.create_encounter(
        run_id="run-mentor-1", user_id="u1", archetype_id="mentor",
        keystone_index=1, run_number=1,
        conversation_id="meeting-mentor-1-run-mentor-1",
        status="in_progress",
    )
    store.create_encounter(
        run_id="run-conductor-2", user_id="u1", archetype_id="conductor",
        keystone_index=2, run_number=1,
        conversation_id="meeting-conductor-2-run-conductor-2",
        status="complete", finalized_at="2026-11-09T00:00:00Z",
    )
    store.create_encounter(
        run_id="run-champion-u2", user_id="u2", archetype_id="champion",
        keystone_index=1, run_number=1,
        conversation_id="meeting-champion-1-run-champion-u2",
        status="complete", finalized_at="2026-11-09T00:00:00Z",
    )
    store.create("u1", "guardian", 1)
    store.update("u1", "guardian", 1, status="complete")
    assert store.met_seats("u1") == ["champion"]
    assert store.met_seats("nobody") == []


def test_turn_frame_names_met_seats_and_roles_others(ve_ctx, tmp_path):
    # The meeting service feeds completed first meetings into the
    # definition, and the turn frame names the met seat while
    # keeping unmet seats as roles.
    uid = _seeded_user()
    _open_entry_gate(uid)
    gen = FakeGen()
    svc = _svc(tmp_path, gen)
    # S2: met_seats is derived from encounters only (amendment §1) —
    # a meetings-row-only completion no longer counts.
    svc.meetings.create_encounter(
        run_id="run-champion-frame", user_id=uid, archetype_id="champion",
        keystone_index=1, run_number=1,
        conversation_id="meeting-champion-1-run-champion-frame",
        status="complete", finalized_at="2026-11-09T00:00:00Z",
    )
    svc.start(uid, "conductor")
    svc.turn(uid, "conductor", "What is this place?")
    frames = "\n".join(gen.prompts)
    assert "Firebrand (champion)" in frames
    assert "Other seats: roles until met." in frames

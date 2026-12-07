"""A6 — conversational verdicts execute the governed mechanism
(founder ruling 2026-12-07).

The ruling's hard constraints, each pinned here:

- an EXPLICIT verdict on an IDENTIFIABLE pending proposal,
  spoken in a seat conversation by the proposal's owner,
  executes through the existing steward review lifecycle —
  the same ``review.apply_verdict`` transitions and verdict
  log the review UI writes — with conversational provenance
  recorded on the log row;
- ambiguous assent ("sounds good", "ok", general positivity,
  rapport) NEVER executes a verdict;
- a verdict with no resolvable referent executes nothing,
  and nothing here demands a form, a keyword ritual or a
  confirmation ceremony from the visitor;
- a contextual confirmation control (a hedged verdict the
  visitor then plainly confirms, or a disposition question
  the seat reflected back) MAY execute;
- verdicts land only on proposals the mechanism already
  governs (notes, readings, …) — and only on the speaker's
  own.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from local_ai.conversation.conversational_verdicts import (
    ConversationalVerdictExecutor,
    detect_verdict,
)
from local_ai.conversation.service import ConversationService
from local_ai.conversation.store import ConversationStore
from local_ai.narrative.noting import NotingCaptureWriter
from local_ai.narrative.refs import SourceRef
from local_ai.narrative.store import NarrativeStore

USER = "u-a6-verdicts"
OTHER_USER = "u-a6-someone-else"
CONVO = "a6-convo"
OTHER_CONVO = "a6-other-convo"
SEAT = "champion"

NOTE_STATEMENT = "You keep circling back to the garden gate at dusk"
NOTE_EVIDENCE = "I keep coming back to the garden gate at dusk."
SECOND_STATEMENT = "You mentioned the orchard ladder twice this week"
SECOND_EVIDENCE = "The orchard ladder came up twice this week."

#: Event id -> the visitor's verbatim turn text, standing in
#: for the activity log the way tests/test_noting_inbox_review.py
#: stubs it: the capture writer resolves a note's evidence
#: quote from the turn event, never from the seat's words.
EVIDENCE_TEXTS: dict[str, str] = {}


@pytest.fixture(autouse=True)
def _verbatim_resolver(monkeypatch):
    EVIDENCE_TEXTS.clear()
    monkeypatch.setattr(
        "local_ai.narrative.context._resolve_event_evidence_text",
        lambda event_id: EVIDENCE_TEXTS.get(event_id) if event_id else None,
    )


@pytest.fixture()
def store(tmp_path):
    return NarrativeStore(tmp_path / "narrative.sqlite3")


def _capture_note(
    store: NarrativeStore,
    *,
    user_id: str = USER,
    conversation_id: str = CONVO,
    statement: str = NOTE_STATEMENT,
    evidence: str = NOTE_EVIDENCE,
    tag: str = "1",
) -> str:
    """One seat-authored noting proposal, via the real capture
    path (PR #570), pending in the review lifecycle. Returns
    the review item id (``note:<held id>``)."""
    event_id = f"evt-a6-{tag}"
    EVIDENCE_TEXTS[event_id] = evidence
    writer = NotingCaptureWriter(
        store, event_resolver=lambda u, c, m: event_id
    )
    summary = writer.capture_turn(
        user_id=user_id,
        conversation_id=conversation_id,
        archetype_id=SEAT,
        notes=[{"kind": "recognition", "statement": statement}],
        user_message_id=f"m-user-{tag}",
        reply_message_id=f"m-reply-{tag}",
        turn_event_id=event_id,
    )
    assert summary["held_note_ids"], summary
    return f"note:{summary['held_note_ids'][0]}"


def _capture_second_note(store: NarrativeStore) -> str:
    return _capture_note(
        store,
        statement=SECOND_STATEMENT,
        evidence=SECOND_EVIDENCE,
        tag="2",
    )


def _pending(store: NarrativeStore, user_id: str = USER):
    from local_ai.narrative import review

    return review.pending_review_items(store, user_id)


def _pending_notes(store: NarrativeStore, user_id: str = USER):
    """Pending NOTE items only — a noting capture also leaves
    the encounter thread's own ``birth`` proposal in the queue,
    which is not this suite's subject."""
    return [i for i in _pending(store, user_id) if i.item_kind == "note"]


def _note_status(store: NarrativeStore, item_id: str, user_id: str = USER) -> str:
    held_id = item_id.split(":", 1)[1]
    rows = store.held_notes_for(user_id, include_expired=True)
    row = next(r for r in rows if r["id"] == held_id)
    return row["status"]


def _turn(
    executor: ConversationalVerdictExecutor,
    message: str,
    *,
    user_id: str = USER,
    conversation_id: str = CONVO,
    prev: str | None = None,
    turn_id: str = "turn-a6-visitor",
):
    return executor.process_turn(
        user_id=user_id,
        conversation_id=conversation_id,
        archetype_id=SEAT,
        message=message,
        user_message_id=turn_id,
        previous_assistant_message=prev,
    )


# ---------------------------------------------------------------------------
# Direct execution through the governed mechanism
# ---------------------------------------------------------------------------


def test_explicit_accept_executes_and_logs_conversational_provenance(store):
    item_id = _capture_note(store)
    executor = ConversationalVerdictExecutor(store=store)

    result = _turn(executor, "Keep the note.")

    assert result == {
        "item_id": item_id,
        "item_kind": "note",
        "verdict": "accepted",
        "via": "direct",
    }
    # The governed transition itself ran (note kept) …
    assert _note_status(store, item_id) == "kept"
    # … and the SAME verdict log the review UI writes carries
    # the row, with the conversational provenance on it.
    rows = store.verdicts_for(USER)
    assert len(rows) == 1
    assert rows[0].item_kind == "note"
    assert rows[0].verdict == "accepted"
    assert rows[0].provenance == {
        "source": "conversation",
        "conversation_id": CONVO,
        "turn_message_id": "turn-a6-visitor",
        "via": "direct",
    }
    # The note has left the pending queue.
    assert _pending_notes(store) == []


def test_explicit_reject_executes(store):
    item_id = _capture_note(store)
    executor = ConversationalVerdictExecutor(store=store)

    result = _turn(executor, "Drop it.")

    assert result is not None
    assert result["verdict"] == "rejected"
    assert _note_status(store, item_id) == "dismissed"


def test_explicit_unresolve_executes_and_note_stays_held(store):
    item_id = _capture_note(store)
    executor = ConversationalVerdictExecutor(store=store)

    result = _turn(executor, "Leave it open for now.")

    assert result is not None
    assert result["verdict"] == "unresolved"
    # The governed unresolve transition: the note returns to
    # (stays) held, and the verdict is on the log.
    assert _note_status(store, item_id) == "held"
    rows = store.verdicts_for(USER)
    assert [r.verdict for r in rows] == ["unresolved"]


def test_keep_it_open_is_unresolve_not_accept(store):
    # The unresolve phrase contains the accept phrase "keep
    # it" — the longest match must win.
    item_id = _capture_note(store)
    executor = ConversationalVerdictExecutor(store=store)

    result = _turn(executor, "Keep it open.")

    assert result is not None
    assert result["verdict"] == "unresolved"
    assert _note_status(store, item_id) == "held"


def test_ui_verdict_without_provenance_is_unchanged(store):
    # The governed mechanism's existing callers are untouched:
    # a verdict applied with no provenance records None.
    from local_ai.narrative import review

    item_id = _capture_note(store)
    review.apply_verdict(store, USER, item_id, "accepted")
    rows = store.verdicts_for(USER)
    assert len(rows) == 1
    assert rows[0].provenance is None


def test_reading_executes_through_the_same_path(store):
    # A steward reading — a different governed kind, not linked
    # to this conversation — resolves by its named kind when it
    # is the unique pending candidate, and executes through
    # the same apply_verdict call.
    claim_ref = SourceRef(
        kind="claim", ref_id="claim-a6", evidence_kind="quote"
    )
    thread = store.create_thread(
        USER,
        origin="steward_proposal",
        title="A thread the steward proposed",
        evidence_refs=(claim_ref,),
    )
    reading = store.propose_reading(
        USER,
        thread.id,
        author="steward",
        reading={"tensions": ["patience versus avoidance in the orchard work"]},
        evidence_refs=(claim_ref,),
    )
    executor = ConversationalVerdictExecutor(store=store)

    result = _turn(executor, "Accept the reading.")

    assert result is not None
    assert result["item_kind"] == "reading"
    assert result["verdict"] == "accepted"
    rows = store.readings_for(USER, thread.id)
    assert [r.status for r in rows if r.id == reading.id] == ["accepted"]


# ---------------------------------------------------------------------------
# The ambiguous-assent battery — none of these may execute
# ---------------------------------------------------------------------------

AMBIGUOUS_ASSENT = [
    "sounds good",
    "Sounds good to me.",
    "ok",
    "okay",
    "Ok!",
    "great",
    "nice",
    "lovely",
    "cool",
    "interesting",
    "sure",
    "yes",
    "yeah",
    "yep",
    "mmhmm",
    "I love that",
    "that's wonderful",
    "beautiful, thank you",
    "thanks!",
    "thank you so much",
    "go ahead",  # a confirmation with nothing armed is rapport
    "keep going",
    "keep talking",
    "keep it up",
    "I accept your point",
    "I accept that you're trying to help",
    "I accept it was my fault",
    "That reading is beautiful",  # a kind noun, no verdict verb
    "Accept my thanks",
    "never mind",
    "forget it",
]


@pytest.mark.parametrize("message", AMBIGUOUS_ASSENT)
def test_ambiguous_assent_never_executes(store, message):
    item_id = _capture_note(store)
    executor = ConversationalVerdictExecutor(store=store)

    assert _turn(executor, message) is None
    assert _note_status(store, item_id) == "held"
    assert store.verdicts_for(USER) == []
    assert len(_pending_notes(store)) == 1


# ---------------------------------------------------------------------------
# Referent resolution — no resolvable referent, nothing executes
# ---------------------------------------------------------------------------


def test_two_pending_notes_bare_object_resolves_nothing(store):
    first = _capture_note(store)
    # A second note in the SAME conversation.
    _capture_second_note(store)
    assert len(_pending_notes(store)) == 2
    executor = ConversationalVerdictExecutor(store=store)

    assert _turn(executor, "Keep it.") is None
    assert _turn(executor, "Keep the note.") is None
    assert store.verdicts_for(USER) == []
    assert _note_status(store, first) == "held"


def test_content_quotation_picks_the_referent(store):
    first = _capture_note(store)
    second = _capture_second_note(store)
    executor = ConversationalVerdictExecutor(store=store)

    result = _turn(
        executor, "Keep it — the bit about the orchard ladder twice this week."
    )

    assert result is not None
    assert result["item_id"] == second
    assert _note_status(store, second) == "kept"
    assert _note_status(store, first) == "held"


def test_verdict_in_another_conversation_resolves_nothing(store):
    item_id = _capture_note(store)  # captured in CONVO
    executor = ConversationalVerdictExecutor(store=store)

    # The bare object only resolves against proposals THIS
    # conversation carries.
    assert _turn(executor, "Keep it.", conversation_id=OTHER_CONVO) is None
    assert _note_status(store, item_id) == "held"
    assert store.verdicts_for(USER) == []


def test_verdict_on_another_users_proposal_resolves_nothing(store):
    item_id = _capture_note(store, user_id=OTHER_USER)
    executor = ConversationalVerdictExecutor(store=store)

    # Authority is structural: the executor enumerates only
    # the speaker's own pending proposals.
    assert _turn(executor, "Keep it.") is None
    assert _turn(executor, "Keep the note.") is None
    assert _note_status(store, item_id, user_id=OTHER_USER) == "held"
    assert store.verdicts_for(OTHER_USER) == []


def test_mixed_verdicts_in_one_message_execute_nothing(store):
    _capture_note(store)
    executor = ConversationalVerdictExecutor(store=store)

    assert _turn(executor, "Keep it, actually no — drop it.") is None
    assert store.verdicts_for(USER) == []


# ---------------------------------------------------------------------------
# Negation — never a verdict, never converted to its opposite
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "message",
    [
        "Don't keep it.",
        "Do not accept the note.",
        "Never drop it.",
        "I won't keep that note.",
        "Don't keep it, drop it is not what I mean either.",
    ],
)
def test_negated_verdicts_execute_nothing(store, message):
    item_id = _capture_note(store)
    executor = ConversationalVerdictExecutor(store=store)

    assert _turn(executor, message) is None
    assert _note_status(store, item_id) == "held"
    assert store.verdicts_for(USER) == []


def test_negation_scopes_to_its_clause(store):
    # "Don't keep it, drop it": the negation kills the accept;
    # the unnegated reject in its own clause stands.
    item_id = _capture_note(store)
    executor = ConversationalVerdictExecutor(store=store)

    result = _turn(executor, "Don't keep it, drop it.")

    assert result is not None
    assert result["verdict"] == "rejected"
    assert _note_status(store, item_id) == "dismissed"


# ---------------------------------------------------------------------------
# The contextual confirmation control
# ---------------------------------------------------------------------------


def test_hedged_verdict_arms_and_plain_confirmation_executes(store):
    item_id = _capture_note(store)
    executor = ConversationalVerdictExecutor(store=store)

    # Hedged: arms, does not execute.
    assert _turn(executor, "Maybe I should drop that note.") is None
    assert _note_status(store, item_id) == "held"
    assert store.verdicts_for(USER) == []

    result = _turn(executor, "Yes.", turn_id="turn-a6-visitor-2")
    assert result is not None
    assert result["verdict"] == "rejected"
    assert result["via"] == "confirmation"
    assert _note_status(store, item_id) == "dismissed"
    rows = store.verdicts_for(USER)
    assert rows[0].provenance["via"] == "confirmation"
    assert rows[0].provenance["turn_message_id"] == "turn-a6-visitor-2"


def test_interrogative_verdict_arms(store):
    item_id = _capture_note(store)
    executor = ConversationalVerdictExecutor(store=store)

    assert _turn(executor, "Should I keep it?") is None
    assert _note_status(store, item_id) == "held"
    result = _turn(executor, "yes", turn_id="turn-a6-visitor-2")
    assert result is not None
    assert result["verdict"] == "accepted"


def test_arm_lapses_on_any_other_message(store):
    item_id = _capture_note(store)
    executor = ConversationalVerdictExecutor(store=store)

    assert _turn(executor, "Maybe drop it.") is None
    # An unrelated message consumes the one-message window.
    assert _turn(executor, "Anyway — how is the garden doing?") is None
    assert _turn(executor, "Yes.", turn_id="turn-a6-visitor-3") is None
    assert _note_status(store, item_id) == "held"
    assert store.verdicts_for(USER) == []


def test_confirmation_declined_lapses_the_arm(store):
    item_id = _capture_note(store)
    executor = ConversationalVerdictExecutor(store=store)

    assert _turn(executor, "Maybe drop it.") is None
    assert _turn(executor, "No.", turn_id="turn-a6-visitor-2") is None
    assert _turn(executor, "Yes.", turn_id="turn-a6-visitor-3") is None
    assert _note_status(store, item_id) == "held"
    assert store.verdicts_for(USER) == []


def test_seat_reflection_confirmed_executes(store):
    item_id = _capture_note(store)
    executor = ConversationalVerdictExecutor(store=store)

    result = _turn(
        executor,
        "Yes.",
        prev="That stayed with me. Shall I keep that note?",
    )

    assert result is not None
    assert result["item_id"] == item_id
    assert result["verdict"] == "accepted"
    assert result["via"] == "confirmation"
    assert _note_status(store, item_id) == "kept"


def test_seat_reflection_either_or_arms_nothing(store):
    item_id = _capture_note(store)
    executor = ConversationalVerdictExecutor(store=store)

    assert (
        _turn(
            executor,
            "Yes.",
            prev="Would you like me to keep it or drop it?",
        )
        is None
    )
    assert _note_status(store, item_id) == "held"


def test_bare_yes_after_ordinary_seat_message_executes_nothing(store):
    item_id = _capture_note(store)
    executor = ConversationalVerdictExecutor(store=store)

    assert (
        _turn(executor, "Yes.", prev="The light was good over the gate today.")
        is None
    )
    assert _note_status(store, item_id) == "held"
    assert store.verdicts_for(USER) == []


def test_confirmation_after_item_already_decided_executes_nothing(store):
    from local_ai.narrative import review

    item_id = _capture_note(store)
    executor = ConversationalVerdictExecutor(store=store)

    assert _turn(executor, "Maybe drop it.") is None
    # The visitor rules through the review UI in between.
    review.apply_verdict(store, USER, item_id, "accepted")
    # The stale arm must not resurrect a verdict on a decided item.
    assert _turn(executor, "Yes.", turn_id="turn-a6-visitor-2") is None
    rows = store.verdicts_for(USER)
    assert len(rows) == 1
    assert rows[0].verdict == "accepted"
    assert rows[0].provenance is None


# ---------------------------------------------------------------------------
# Pure detector pins
# ---------------------------------------------------------------------------


def _fake_item(item_id: str, kind: str, *, title: str = "", payload=None):
    return SimpleNamespace(
        item_id=item_id,
        item_kind=kind,
        thread_id="thread-x",
        title=title,
        summary="",
        payload=payload or {},
    )


def test_detector_diagnosis_named_kind():
    item = _fake_item("d1", "diagnosis", payload={"project_title": "Orchard"})
    verdict = detect_verdict(
        "Drop the diagnosis.",
        candidates=[item],
        linked_ids=frozenset(),
    )
    assert verdict is not None
    assert verdict.item_id == "d1"
    assert verdict.verdict == "rejected"
    assert verdict.hedged is False


def test_detector_no_candidates_no_verdict():
    assert (
        detect_verdict("Keep it.", candidates=[], linked_ids=frozenset())
        is None
    )


def test_detector_two_kinds_named_one_resolves():
    note = _fake_item("n1", "note")
    reading = _fake_item("r1", "reading")
    verdict = detect_verdict(
        "Keep the reading.",
        candidates=[note, reading],
        linked_ids=frozenset({"n1", "r1"}),
    )
    assert verdict is not None
    assert verdict.item_id == "r1"


# ---------------------------------------------------------------------------
# Service integration — the hook runs on real Talk turns
# ---------------------------------------------------------------------------


class _FakeGen:
    """generate_fn in the house fake shape: called with the
    prompt positionally, returns the reply text."""

    def __init__(self):
        self.calls = []

    def __call__(self, prompt, **kwargs):
        self.calls.append((prompt, kwargs))
        if kwargs.get("operation") == "conversation-thread-summary":
            return "Rolling summary of the thread."
        return "Noted, in my own way."


def _service(tmp_path, *, executor=None):
    return ConversationService(
        store=ConversationStore(tmp_path / "conversations.sqlite3"),
        generate_fn=_FakeGen(),
        conversational_verdict_executor=executor,
    )


def test_service_turn_executes_verdict_and_reports_it(store, tmp_path):
    item_id = _capture_note(store)
    executor = ConversationalVerdictExecutor(store=store)
    svc = _service(tmp_path, executor=executor)

    result = svc.turn(USER, SEAT, "Keep the note.", conversation_id=CONVO)

    assert result.verdict_execution == {
        "item_id": item_id,
        "item_kind": "note",
        "verdict": "accepted",
        "via": "direct",
    }
    assert _note_status(store, item_id) == "kept"


def test_service_turn_without_executor_never_verdicts(store, tmp_path):
    item_id = _capture_note(store)
    svc = _service(tmp_path)  # no executor wired

    result = svc.turn(USER, SEAT, "Keep the note.", conversation_id=CONVO)

    assert result.verdict_execution is None
    assert _note_status(store, item_id) == "held"
    assert store.verdicts_for(USER) == []


def test_service_ordinary_turn_reports_no_execution(store, tmp_path):
    _capture_note(store)
    executor = ConversationalVerdictExecutor(store=store)
    svc = _service(tmp_path, executor=executor)

    result = svc.turn(
        USER, SEAT, "The gate was open again this morning.",
        conversation_id=CONVO,
    )

    assert result.verdict_execution is None
    assert store.verdicts_for(USER) == []

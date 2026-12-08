"""Generation technical failures — the retry discipline
(founder ruling 2026-12-07, the technical-failure extension).

Per-pass caps bound generation expenditure in RATE but not
DURATION: a window whose generation persistently fails
technically (provider errors, truncation, empty or malformed
output, unverified completions) would otherwise be re-bought on
every sweep forever. The extension records those failures in
the same generation-outcome record as abstentions and
validation failures — under a third outcome class with its own
counters and retry state, keyed by the same four-dimensional
assessment identity — and the standing check becomes three-way:

- SUPPRESSED: a completed assessment (abstention / validation
  failure) stands; no re-spend under unchanged conditions.
- RETRY_GATED: only technical failures stand; a retry is
  allowed only when the backoff discipline permits (increasing
  delay, floored at provider retry guidance), and never
  automatically once the configured run is exhausted or the
  failure shape is deterministic for identical inputs
  (filtering, refusal).
- CLEAR: nothing gates an attempt.

A technical failure is never an abstention, a rejection, or a
completed assessment, and nothing interpretive reads the
records. A completed assessment ends a key's failure run; a
material change in any identity dimension yields a new key
with a clean retry budget. Budget exhaustion remains
unrecorded: no assessment was attempted.

All generation is a recorded fake; call counts are the cost
ledger. Time is simulated through the store's recorded_at /
now parameters at the store level and by rewriting the
recorded failure time at the pass level (the abstention
suite's sqlite precedent).
"""

from __future__ import annotations

import sqlite3

import pytest

from local_ai.agent_intake.llm_keys import GenerationText
from local_ai.conversation.store import ConversationStore
from local_ai.narrative import NarrativeStore
from local_ai.narrative import recognition
from local_ai.narrative.derivation import provider_retry_guidance_seconds
from local_ai.narrative.store import (
    evaluate_generation_standing,
    technical_retry_delay,
)
from local_ai.narrative.synopsis import generate_encounter_synopsis
from local_ai.narrative.refs import SourceRef

USER = "user-1"

T0 = "2026-12-01T00:00:00+00:00"

MAX_ATTEMPTS_ENV = "ZENAF_GENERATION_TECHNICAL_RETRY_MAX_ATTEMPTS"
BASE_DELAY_ENV = "ZENAF_GENERATION_TECHNICAL_RETRY_BASE_DELAY_SECONDS"
MAX_DELAY_ENV = "ZENAF_GENERATION_TECHNICAL_RETRY_MAX_DELAY_SECONDS"


@pytest.fixture()
def store(tmp_path):
    return NarrativeStore(db_path=tmp_path / "narrative.db")


@pytest.fixture()
def pass_env(monkeypatch):
    monkeypatch.setenv("ZENAF_RECOGNITION", "1")


def _records(store, user=USER):
    return store.generation_abstentions_for(user)


def _record_failure(
    store,
    *,
    key="progression:k1",
    outlet="progression",
    shape="provider_error",
    at=T0,
    guidance=None,
):
    return store.record_generation_abstention(
        USER,
        outlet=outlet,
        condition_key=key,
        outcome="technical_failure",
        failure_shape=shape,
        retry_guidance_seconds=guidance,
        recorded_at=at,
    )


def _discipline(store, *, key="progression:k1", outlet="progression", now):
    return store.generation_abstention_discipline(
        USER, outlet=outlet, condition_key=key, now=now
    )


# ---------------------------------------------------------------------------
# Store vocabulary and the record's third class
# ---------------------------------------------------------------------------


def test_technical_failure_requires_a_vocabulary_shape(store):
    with pytest.raises(ValueError):
        store.record_generation_abstention(
            USER,
            outlet="progression",
            condition_key="k",
            outcome="technical_failure",
        )
    with pytest.raises(ValueError):
        store.record_generation_abstention(
            USER,
            outlet="progression",
            condition_key="k",
            outcome="technical_failure",
            failure_shape="mystery_shape",
        )
    with pytest.raises(ValueError):
        # A shape on a completed class is a category error.
        store.record_generation_abstention(
            USER,
            outlet="progression",
            condition_key="k",
            outcome="abstention",
            failure_shape="provider_error",
        )
    assert _records(store) == []


def test_technical_failure_is_its_own_class_with_its_own_counters(store):
    record = _record_failure(store)
    assert record.outcome == "technical_failure"
    assert record.technical_failures == 1
    assert record.consecutive_technical_failures == 1
    assert record.abstentions == 0
    assert record.validation_failures == 0
    assert record.last_failure_shape == "provider_error"
    assert record.last_failure_at == T0
    # The synopsis outlet is in the same vocabulary.
    synopsis_record = _record_failure(
        store, key="synopsis:k2", outlet="synopsis", shape="truncation"
    )
    assert synopsis_record.outlet == "synopsis"
    assert synopsis_record.last_failure_shape == "truncation"


# ---------------------------------------------------------------------------
# The discipline — backoff, guidance floor, suspension
# ---------------------------------------------------------------------------


def test_first_failure_gates_until_the_base_delay_elapses(store):
    _record_failure(store)
    standing = _discipline(store, now="2026-12-01T00:00:00+00:00")
    assert standing.status == "retry_gated"
    assert not standing.eligible
    assert standing.next_eligible_at == "2026-12-01T00:10:00+00:00"
    standing = _discipline(store, now="2026-12-01T00:09:59+00:00")
    assert not standing.eligible
    standing = _discipline(store, now="2026-12-01T00:10:00+00:00")
    assert standing.eligible
    assert not standing.suspended


def test_delays_increase_across_consecutive_failures(store):
    _record_failure(store, at="2026-12-01T00:00:00+00:00")
    standing = _discipline(store, now="2026-12-01T00:00:00+00:00")
    assert standing.next_eligible_at == "2026-12-01T00:10:00+00:00"
    # Second failure when the first retry falls due: the delay
    # doubles (20 minutes).
    _record_failure(store, at="2026-12-01T00:10:00+00:00")
    standing = _discipline(store, now="2026-12-01T00:10:00+00:00")
    assert standing.next_eligible_at == "2026-12-01T00:30:00+00:00"
    # Third: 40 minutes.
    _record_failure(store, at="2026-12-01T00:30:00+00:00")
    standing = _discipline(store, now="2026-12-01T00:30:00+00:00")
    assert standing.next_eligible_at == "2026-12-01T01:10:00+00:00"
    record = _records(store)[0]
    assert record.technical_failures == 3
    assert record.consecutive_technical_failures == 3


def test_delay_is_capped(store, monkeypatch):
    monkeypatch.setenv(BASE_DELAY_ENV, "600")
    monkeypatch.setenv(MAX_DELAY_ENV, "900")
    record = _record_failure(store)
    for _ in range(3):
        record = _record_failure(store)
    # Run of 4: uncapped delay would be 600 * 2**3 = 4800.
    assert technical_retry_delay(record) == 900.0


def test_provider_guidance_floors_the_delay(store):
    record = _record_failure(store, guidance=3600.0)
    assert technical_retry_delay(record) == 3600.0
    standing = _discipline(store, now="2026-12-01T00:30:00+00:00")
    assert not standing.eligible
    standing = _discipline(store, now="2026-12-01T01:00:00+00:00")
    assert standing.eligible


def test_suspension_after_the_configured_run(store, monkeypatch):
    monkeypatch.setenv(MAX_ATTEMPTS_ENV, "3")
    _record_failure(store, at="2026-12-01T00:00:00+00:00")
    _record_failure(store, at="2026-12-01T00:10:00+00:00")
    standing = _discipline(store, now="2026-12-01T00:10:00+00:00")
    assert standing.status == "retry_gated"
    assert not standing.suspended
    _record_failure(store, at="2026-12-01T00:30:00+00:00")
    standing = _discipline(store, now="2026-12-01T00:30:00+00:00")
    assert standing.status == "retry_gated"
    assert standing.suspended
    assert not standing.eligible
    # Suspension is not expiry: the key never becomes eligible on
    # its own, however much time passes — and the record still
    # reads as an assessment that never completed.
    standing = _discipline(store, now="2030-01-01T00:00:00+00:00")
    assert standing.suspended
    assert not standing.eligible
    (record,) = _records(store)
    assert record.outcome == "technical_failure"
    assert record.abstentions == 0
    assert record.validation_failures == 0


def test_non_retryable_shapes_never_become_eligible_under_the_key(store):
    for shape in ("filtering", "refusal"):
        record = _record_failure(store, key=f"progression:{shape}", shape=shape)
        standing = evaluate_generation_standing(
            record, now="2030-01-01T00:00:00+00:00"
        )
        assert standing.status == "retry_gated", shape
        assert standing.suspended, shape
        assert not standing.eligible, shape


def test_configuration_comes_from_the_environment(store, monkeypatch):
    monkeypatch.setenv(BASE_DELAY_ENV, "60")
    monkeypatch.setenv(MAX_ATTEMPTS_ENV, "2")
    _record_failure(store, at="2026-12-01T00:00:00+00:00")
    standing = _discipline(store, now="2026-12-01T00:00:00+00:00")
    assert standing.next_eligible_at == "2026-12-01T00:01:00+00:00"
    _record_failure(store, at="2026-12-01T00:01:00+00:00")
    standing = _discipline(store, now="2026-12-01T00:01:00+00:00")
    assert standing.suspended  # the configured run is 2, not 5


def test_completed_assessment_ends_the_failure_run(store):
    _record_failure(store)
    _record_failure(store)
    record = store.record_generation_abstention(
        USER,
        outlet="progression",
        condition_key="progression:k1",
        outcome="abstention",
    )
    assert record.consecutive_technical_failures == 0
    assert record.technical_failures == 2  # history stands
    standing = _discipline(store, now=T0)
    assert standing.status == "suppressed"  # the decline governs


def test_clearing_a_completion_leaves_history_and_ungates(store):
    _record_failure(store)
    _record_failure(store)
    cleared = store.clear_generation_failure_state(
        USER, outlet="progression", condition_key="progression:k1"
    )
    assert cleared is True
    standing = _discipline(store, now=T0)
    assert standing.status == "clear"
    assert standing.eligible
    (record,) = _records(store)
    assert record.technical_failures == 2
    assert record.consecutive_technical_failures == 0
    # Clearing again is a no-op; clearing a key with no record
    # creates nothing.
    assert (
        store.clear_generation_failure_state(
            USER, outlet="progression", condition_key="progression:k1"
        )
        is False
    )
    assert (
        store.clear_generation_failure_state(
            USER, outlet="progression", condition_key="progression:absent"
        )
        is False
    )
    assert len(_records(store)) == 1


def test_legacy_database_gains_the_retry_state_columns(tmp_path):
    """A database created before the extension (the original
    #616 table shape) migrates additively at store open: the
    retry-state columns appear with truthful defaults — zero
    failures recorded — and the extended record works on it."""
    db_path = tmp_path / "legacy.db"
    conn = sqlite3.connect(str(db_path))
    conn.execute(
        "CREATE TABLE steward_generation_abstentions ("
        "id TEXT PRIMARY KEY, user_id TEXT NOT NULL, "
        "outlet TEXT NOT NULL, condition_key TEXT NOT NULL, "
        "evidence_signature TEXT NOT NULL DEFAULT '', "
        "context_digest TEXT NOT NULL DEFAULT '', "
        "instruction_version TEXT NOT NULL DEFAULT '', "
        "capability TEXT NOT NULL DEFAULT '', "
        "outcome TEXT NOT NULL DEFAULT 'abstention', "
        "abstentions INTEGER NOT NULL DEFAULT 0, "
        "validation_failures INTEGER NOT NULL DEFAULT 0, "
        "first_recorded_at TEXT NOT NULL, "
        "last_recorded_at TEXT NOT NULL, "
        "UNIQUE (user_id, outlet, condition_key))"
    )
    conn.execute(
        "INSERT INTO steward_generation_abstentions (id, user_id, "
        "outlet, condition_key, outcome, abstentions, "
        "first_recorded_at, last_recorded_at) VALUES "
        "('gab-legacy', ?, 'progression', 'progression:k0', "
        "'abstention', 1, ?, ?)",
        (USER, T0, T0),
    )
    conn.commit()
    conn.close()

    legacy_store = NarrativeStore(db_path=db_path)
    (record,) = _records(legacy_store)
    assert record.outcome == "abstention"
    assert record.technical_failures == 0
    assert record.consecutive_technical_failures == 0
    assert record.last_failure_shape == ""
    assert record.retry_guidance_seconds is None
    updated = legacy_store.record_generation_abstention(
        USER,
        outlet="progression",
        condition_key="progression:k0",
        outcome="technical_failure",
        failure_shape="provider_error",
        recorded_at=T0,
    )
    assert updated.technical_failures == 1
    assert updated.consecutive_technical_failures == 1


# ---------------------------------------------------------------------------
# Provider retry guidance — read from the failure itself
# ---------------------------------------------------------------------------


class _HttpError(Exception):
    """A requests-shaped failure: the response rides the error."""

    def __init__(self, headers):
        super().__init__("HTTP 429")
        self.response = type(
            "Resp", (), {"headers": headers}
        )()


def test_retry_guidance_extraction():
    assert provider_retry_guidance_seconds(RuntimeError("down")) is None
    assert (
        provider_retry_guidance_seconds(_HttpError({"Retry-After": "120"}))
        == 120.0
    )
    assert (
        provider_retry_guidance_seconds(_HttpError({"Retry-After": "soon"}))
        is None
    )
    assert provider_retry_guidance_seconds(_HttpError({})) is None

    class _SdkError(Exception):
        retry_after = 45

    assert provider_retry_guidance_seconds(_SdkError()) == 45.0


# ---------------------------------------------------------------------------
# Pass level — the standing check gates the spend
# ---------------------------------------------------------------------------


from tests.test_generation_abstentions import (  # noqa: E402
    FakeGen,
    _add,
    _progression_thread,
    _valid_progression_responder,
)


def _age_failure(store, *, seconds):
    """Move the standing failures' recorded times into the past
    (the abstention suite's sqlite precedent for time travel)."""
    from datetime import datetime, timedelta

    conn = sqlite3.connect(str(store.db_path))
    rows = conn.execute(
        "SELECT id, last_failure_at FROM steward_generation_abstentions"
    ).fetchall()
    assert rows  # the helper is meaningless without a failure standing
    for row_id, failed_at in rows:
        when = datetime.fromisoformat(failed_at) - timedelta(seconds=seconds)
        conn.execute(
            "UPDATE steward_generation_abstentions SET last_failure_at = ? "
            "WHERE id = ?",
            (when.isoformat(), row_id),
        )
    conn.commit()
    conn.close()


def _boom(prompt):
    raise RuntimeError("provider down")


def test_pass_spends_nothing_before_eligibility_and_retries_after(
    store, pass_env
):
    _progression_thread(store, "one")
    fake1 = FakeGen(_boom)
    recognition.run_recognition_pass(store, USER, generate_fn=fake1)
    assert fake1.calls == 1
    (record,) = _records(store)
    assert record.outcome == "technical_failure"
    assert record.last_failure_shape == "provider_error"

    # Before the delay elapses, a pass spends nothing on the key.
    fake2 = FakeGen(_boom)
    result2 = recognition.run_recognition_pass(store, USER, generate_fn=fake2)
    assert fake2.calls == 0
    assert any("retry gated" in note for note in result2.notes)
    (record,) = _records(store)
    assert record.technical_failures == 1  # no phantom attempt recorded

    # After the delay, the retry is spent — and fails again,
    # extending the run.
    _age_failure(store, seconds=3600)
    fake3 = FakeGen(_boom)
    recognition.run_recognition_pass(store, USER, generate_fn=fake3)
    assert fake3.calls == 1
    (record,) = _records(store)
    assert record.technical_failures == 2
    assert record.consecutive_technical_failures == 2


def test_pass_suspends_after_the_configured_run(store, pass_env, monkeypatch):
    monkeypatch.setenv(MAX_ATTEMPTS_ENV, "2")
    _progression_thread(store, "one")
    fake1 = FakeGen(_boom)
    recognition.run_recognition_pass(store, USER, generate_fn=fake1)
    assert fake1.calls == 1
    _age_failure(store, seconds=3600)
    fake2 = FakeGen(_boom)
    recognition.run_recognition_pass(store, USER, generate_fn=fake2)
    assert fake2.calls == 1
    (record,) = _records(store)
    assert record.consecutive_technical_failures == 2

    # Suspended: even far past any delay, no further spend, and
    # the record still reads incomplete — not a decline.
    _age_failure(store, seconds=10 * 365 * 24 * 3600)
    fake3 = FakeGen(_boom)
    result3 = recognition.run_recognition_pass(store, USER, generate_fn=fake3)
    assert fake3.calls == 0
    assert any("suspended" in note for note in result3.notes)
    (record,) = _records(store)
    assert record.outcome == "technical_failure"
    assert record.abstentions == 0


def test_suspended_key_reopens_under_a_materially_changed_key(
    store, pass_env, monkeypatch
):
    """Renewed eligibility by construction: suspension binds to
    the condition key, so new evidence — a new key — is assessed
    with a clean retry budget, no visitor administration."""
    monkeypatch.setenv(MAX_ATTEMPTS_ENV, "1")
    thread = _progression_thread(store, "one")
    fake1 = FakeGen(_boom)
    recognition.run_recognition_pass(store, USER, generate_fn=fake1)
    assert fake1.calls == 1
    fake2 = FakeGen(_boom)
    recognition.run_recognition_pass(store, USER, generate_fn=fake2)
    assert fake2.calls == 0  # suspended after one failure

    _add(
        store,
        thread.id,
        "journal_entry",
        "journal-later",
        note="presented again today; it was fine, mostly",
        at="2026-10-01T10:00:00+00:00",
        entity="task:presenting-one",
    )
    fake3 = FakeGen(_boom)
    recognition.run_recognition_pass(store, USER, generate_fn=fake3)
    assert fake3.calls == 1  # the new key is assessed
    records = _records(store)
    assert len(records) == 2
    assert len({r.condition_key for r in records}) == 2


def test_success_after_failures_clears_the_gating(store, pass_env):
    thread = _progression_thread(store, "one")
    fake1 = FakeGen(_boom)
    recognition.run_recognition_pass(store, USER, generate_fn=fake1)
    assert fake1.calls == 1
    (record,) = _records(store)
    key = record.condition_key

    _age_failure(store, seconds=3600)
    fake2 = FakeGen(_valid_progression_responder)
    recognition.run_recognition_pass(store, USER, generate_fn=fake2)
    assert fake2.calls == 1
    assert store.readings_for(USER, thread.id)  # the candidate landed

    (record,) = _records(store)
    assert record.condition_key == key
    assert record.technical_failures == 1  # history remains
    assert record.consecutive_technical_failures == 0  # run cleared
    standing = store.generation_abstention_discipline(
        USER, outlet="progression", condition_key=key, now=T0
    )
    assert standing.status == "clear"


def test_budget_exhaustion_records_no_technical_failure(store, pass_env):
    """The per-pass progression cap is 2: the third thread's
    budget NONE is not an attempted assessment, so no technical
    record stands for it either — and once the recorded windows
    stop consuming the budget (here, by standing retry-gated),
    it is assessed."""
    for tag in ("a", "b", "c"):
        _progression_thread(store, tag)
    fake1 = FakeGen(_boom)
    recognition.run_recognition_pass(store, USER, generate_fn=fake1)
    assert fake1.calls == 2  # the cap, exactly
    records = _records(store)
    assert len(records) == 2
    assert all(r.outcome == "technical_failure" for r in records)

    fake2 = FakeGen(_boom)
    recognition.run_recognition_pass(store, USER, generate_fn=fake2)
    # The two recorded windows are retry-gated (no spend); the
    # never-assessed window is attempted now.
    assert fake2.calls == 1
    assert len(_records(store)) == 3


def test_refusal_is_recorded_non_retryable_at_the_pass(
    store, pass_env, monkeypatch
):
    monkeypatch.setenv(BASE_DELAY_ENV, "0")
    monkeypatch.setenv(MAX_DELAY_ENV, "0")
    _progression_thread(store, "one")
    fake1 = FakeGen(lambda prompt: "", finish_reason="refusal")
    recognition.run_recognition_pass(store, USER, generate_fn=fake1)
    assert fake1.calls == 1
    (record,) = _records(store)
    assert record.outcome == "technical_failure"
    assert record.last_failure_shape == "refusal"
    fake2 = FakeGen(lambda prompt: "", finish_reason="refusal")
    recognition.run_recognition_pass(store, USER, generate_fn=fake2)
    assert fake2.calls == 0  # zero delay cannot revive a refusal


def test_provider_guidance_is_recorded_from_the_failure(
    store, pass_env
):
    _progression_thread(store, "one")

    def rate_limited(prompt):
        raise _HttpError({"Retry-After": "120"})

    fake1 = FakeGen(rate_limited)
    recognition.run_recognition_pass(store, USER, generate_fn=fake1)
    assert fake1.calls == 1
    (record,) = _records(store)
    assert record.retry_guidance_seconds == 120.0
    assert record.last_failure_shape == "provider_error"


# ---------------------------------------------------------------------------
# Synopsis outlet — the same discipline, its own equivalents
# ---------------------------------------------------------------------------


@pytest.fixture()
def conversations(tmp_path):
    return ConversationStore(db_path=tmp_path / "conversations.db")


CONV = "conv-arden"
SEAT = "rumi"
SYNOPSIS_TEXT = (
    "The visitor described the orchard project and said they were "
    "unsure about the budget. The seat (rumi) suggested phasing "
    "the work. The budget question remained unresolved."
)


def _synopsis_scope(store, conversations):
    conversations.ensure_conversation(USER, CONV, kind="talk")
    m1 = conversations.append_message(
        USER, CONV, SEAT, "user", "I am planning the orchard project."
    )
    conversations.append_message(
        USER, CONV, SEAT, "assistant", "Phasing the work could help."
    )
    m3 = conversations.append_message(
        USER, CONV, SEAT, "user", "I am still unsure about the budget."
    )
    ref = SourceRef(
        kind="event", ref_id=f"{CONV}:turn-1", evidence_kind="entity_ref"
    )
    thread = store.create_thread(
        USER,
        origin="user_declared",
        title="Orchard encounter",
        evidence_refs=[ref],
    )
    store.set_thread_status(USER, thread.id, "active")
    store.open_encounter_scope(
        USER,
        thread.id,
        conversation_id=CONV,
        archetype_id=SEAT,
        span_start_message_id=m1["id"],
    )
    store.close_encounter_scope(
        USER, thread.id, span_end_message_id=m3["id"]
    )
    return store.encounter_scope_for(USER, thread.id)


def _span_reader(conversations):
    def _read(user_id, conversation_id, start_id, end_id):
        return conversations.messages_in_span(
            user_id, conversation_id, start_id, end_id
        )

    return _read


def test_synopsis_failure_is_recorded_gated_and_recovers(
    store, conversations
):
    scope = _synopsis_scope(store, conversations)
    calls = []

    def boom(prompt):
        calls.append(prompt)
        raise RuntimeError("backend down")

    record = generate_encounter_synopsis(
        store,
        USER,
        scope,
        span_messages=_span_reader(conversations),
        generate_fn=boom,
    )
    assert record is None
    assert store.encounter_synopses_for(USER) == []
    (failure,) = _records(store)
    assert failure.outlet == "synopsis"
    assert failure.outcome == "technical_failure"
    assert failure.last_failure_shape == "provider_error"
    assert failure.abstentions == 0

    # Gated: a working backend is not even called before the
    # delay elapses — the encounter simply keeps owing its
    # synopsis (a failure record is not a synopsis and advances
    # nothing).
    def working(prompt):
        calls.append(prompt)
        return SYNOPSIS_TEXT

    record = generate_encounter_synopsis(
        store,
        USER,
        scope,
        span_messages=_span_reader(conversations),
        generate_fn=working,
    )
    assert record is None
    assert len(calls) == 1  # only the failed attempt
    assert len(store.closed_scopes_without_synopsis(USER)) == 1

    # After the delay the retry completes: the synopsis lands
    # and the failure run is cleared, its history standing.
    _age_failure(store, seconds=3600)
    record = generate_encounter_synopsis(
        store,
        USER,
        scope,
        span_messages=_span_reader(conversations),
        generate_fn=working,
    )
    assert record is not None
    assert record["synopsis_text"] == SYNOPSIS_TEXT
    (failure,) = _records(store)
    assert failure.technical_failures == 1
    assert failure.consecutive_technical_failures == 0


def test_synopsis_filtering_is_non_retryable(store, conversations):
    scope = _synopsis_scope(store, conversations)
    calls = []

    def filtered(prompt):
        calls.append(prompt)
        return GenerationText("", finish_reason="content_filter")

    record = generate_encounter_synopsis(
        store,
        USER,
        scope,
        span_messages=_span_reader(conversations),
        generate_fn=filtered,
    )
    assert record is None
    (failure,) = _records(store)
    assert failure.last_failure_shape == "filtering"

    _age_failure(store, seconds=10 * 365 * 24 * 3600)
    record = generate_encounter_synopsis(
        store,
        USER,
        scope,
        span_messages=_span_reader(conversations),
        generate_fn=lambda prompt: SYNOPSIS_TEXT,
    )
    assert record is None  # never auto-retried under this key
    assert len(calls) == 1
    assert store.encounter_synopses_for(USER) == []


def test_synopsis_success_without_failure_writes_no_outcome_record(
    store, conversations
):
    scope = _synopsis_scope(store, conversations)
    record = generate_encounter_synopsis(
        store,
        USER,
        scope,
        span_messages=_span_reader(conversations),
        generate_fn=lambda prompt: SYNOPSIS_TEXT,
        generation_model="test:model",
    )
    assert record is not None
    assert _records(store) == []


# ---------------------------------------------------------------------------
# Lifecycle and isolation for the new class
# ---------------------------------------------------------------------------


def test_takeout_names_technical_failures_honestly(store):
    _record_failure(store, shape="truncation", guidance=120.0)
    export = store.export_user_material(USER)
    (row,) = export["steward_generation_abstentions"]
    assert row["outcome"] == "technical_failure"
    assert row["technical_failures"] == 1
    assert row["consecutive_technical_failures"] == 1
    assert row["last_failure_shape"] == "truncation"
    assert row["retry_guidance_seconds"] == 120.0
    assert row["abstentions"] == 0
    # Never folded into the visitor's dismissal memory.
    assert export["steward_dismissals"] == []


def test_erasure_removes_technical_failures_with_the_material(store):
    _record_failure(store)
    _record_failure(store, key="synopsis:k2", outlet="synopsis")
    assert store.erasure_recount(USER)["steward_generation_abstentions"] == 2
    store.erase_user_material(USER)
    assert _records(store) == []


def test_technical_failures_are_invisible_to_interpretive_surfaces(store):
    from local_ai.narrative.review import pending_review_items

    _record_failure(store)
    assert pending_review_items(store, USER) == []
    assert store.dismissals_for(USER) == []

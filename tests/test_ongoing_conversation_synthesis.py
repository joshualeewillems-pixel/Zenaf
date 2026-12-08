"""Ongoing-conversation synthesis — interim synopses (founder
ruling 2026-12-07).

The encounter synopsis floor (governing §4) produces durable
synthesis only at archive close-out. This increment extends the
same machinery — owed-set derivation, sweep discharge, span
reader, generator, Tier V record — to encounters that are still
open: an ongoing conversation accumulates durable synthesis as
its material advances, without the visitor archiving anything.
These tests pin:

- an open encounter crossing the material threshold becomes owed
  (derived from open scope × standing records × span messages —
  no debt state) and the sweep discharges it into an interim
  record: distinct immutable key, interim instruction version as
  the completeness marking, span = the segment it accounts for;
- interim generation reads the new SEGMENT only, with the prior
  account as continuity context — never the whole transcript
  again — and earlier interim records are preserved untouched;
- below the threshold nothing is owed and nothing is spent; the
  threshold is configurable and governs eligibility only;
- the synopsis outlet's abstention discipline: a genuine
  abstention (explicit NONE, normally completed) is recorded and
  consulted before re-spend, and NEVER advances the
  synthesized-through watermark; empty content, unverified
  completion, and truncation are technical failures and are
  never recorded as abstentions;
- at eventual close-out the terminal full-span synopsis is still
  written under the bare key and the interims remain;
- discovery consumes interim synopses at the derivative grade
  with their completeness marking visible, and overlapping
  synopses of one encounter attach as ONE evidentiary line
  (shared lineage never manufactures independent support);
- terminal close-out debt and interim eligibility share the
  pass cap, terminal first;
- no interim discharge without consent.
"""

from __future__ import annotations

import pytest

from local_ai.agent_intake.llm_keys import GenerationText
from local_ai.conversation.store import ConversationStore
from local_ai.narrative import NarrativeStore
from local_ai.narrative import sweep as sweep_module
from local_ai.narrative.refs import (
    InadmissibleEvidenceError,
    RefTier,
    SourceRef,
    require_evidence_tier,
    tier_of,
)
from local_ai.narrative.synopsis import (
    INTERIM_SYNOPSIS_INSTRUCTION_VERSION,
    generate_encounter_synopsis,
    generate_interim_synopsis,
    interim_material_threshold,
    interim_synopsis_owed,
    run_synopsis_pass,
)

USER = "user-1"
CONV = "conv-arden"
SEAT = "rumi"


@pytest.fixture()
def store(tmp_path):
    return NarrativeStore(db_path=tmp_path / "narrative.db")


@pytest.fixture()
def conversations(tmp_path):
    return ConversationStore(db_path=tmp_path / "conversations.db")


def _span_reader(conversations):
    def _read(user_id, conversation_id, start_id, end_id):
        return conversations.messages_in_span(
            user_id, conversation_id, start_id, end_id
        )

    return _read


def _grow(conversations, count, *, conv=CONV, start=0, prefix="turn"):
    """Append ``count`` attributed messages; return their ids."""
    conversations.ensure_conversation(USER, conv, kind="talk")
    ids = []
    for i in range(start, start + count):
        role = "user" if i % 2 == 0 else "assistant"
        msg = conversations.append_message(
            USER, conv, SEAT, role, f"{prefix} {i} body"
        )
        ids.append(msg["id"])
    return ids


def _encounter_thread(store, *, conv=CONV, entity_ref="project:alpha"):
    ref = SourceRef(
        kind="event", ref_id=f"{conv}:turn-1", evidence_kind="entity_ref"
    )
    thread = store.create_thread(
        USER,
        origin="user_declared",
        title=f"Encounter {conv}",
        evidence_refs=[ref],
    )
    store.set_thread_status(USER, thread.id, "active")
    if entity_ref is not None:
        store.annotate_evidence_entities(
            USER, thread.id, {(ref.kind, ref.ref_id): entity_ref}
        )
    return store.get_thread(USER, thread.id)


def _open_scope(store, thread, start_id, *, conv=CONV):
    return store.open_encounter_scope(
        USER,
        thread.id,
        conversation_id=conv,
        archetype_id=SEAT,
        span_start_message_id=start_id,
    )


def _abstentions(store):
    return store.generation_abstentions_for(USER)


# -- eligibility derivation and discharge --------------------------------------


def test_open_encounter_crossing_threshold_is_discharged(
    store, conversations
):
    ids = _grow(conversations, 5)
    thread = _encounter_thread(store)
    _open_scope(store, thread, ids[0])

    owed = interim_synopsis_owed(
        store, USER, span_messages=_span_reader(conversations), threshold=3
    )
    assert [e["scope"]["thread_id"] for e in owed] == [thread.id]

    result = run_synopsis_pass(
        store,
        USER,
        span_messages=_span_reader(conversations),
        generate_fn=lambda prompt: "AN INTERIM ACCOUNT",
        generation_model="test:model",
        interim_threshold=3,
    )
    assert len(result.interim_generated_ids) == 1
    assert result.interim_owed_remaining == 0
    # No terminal record: the bare key stays unwritten while the
    # encounter is open.
    assert store.synopsis_for_encounter(USER, "talk", thread.id) is None
    records = store.synopses_for_encounter(USER, thread.id)
    assert len(records) == 1
    record = records[0]
    assert record["id"] == result.interim_generated_ids[0]
    # Distinct, immutable interim key form.
    assert record["encounter_key"] == f"{thread.id}#interim:{ids[-1]}"
    # The interim instruction version is the completeness marking.
    assert (
        record["instruction_version"]
        == INTERIM_SYNOPSIS_INSTRUCTION_VERSION
    )
    # The record's span is the segment it accounts for.
    assert record["span_start_message_id"] == ids[0]
    assert record["span_end_message_id"] == ids[-1]
    assert record["synopsis_text"] == "AN INTERIM ACCOUNT"
    assert record["consent_basis"] == "steward_derivation"
    assert record["generation_model"] == "test:model"
    # The scope itself is untouched: still open, nothing closed.
    scope = store.encounter_scope_for(USER, thread.id)
    assert scope["state"] == "open"


def test_below_threshold_owes_nothing_and_spends_nothing(
    store, conversations
):
    ids = _grow(conversations, 2)
    thread = _encounter_thread(store)
    _open_scope(store, thread, ids[0])

    calls = []

    def _gen(prompt):
        calls.append(prompt)
        return "SHOULD NOT BE SPENT"

    result = run_synopsis_pass(
        store,
        USER,
        span_messages=_span_reader(conversations),
        generate_fn=_gen,
        interim_threshold=3,
    )
    assert result.interim_generated_ids == []
    assert calls == []
    assert store.encounter_synopses_for(USER) == []
    # The function itself enforces eligibility too.
    scope = store.encounter_scope_for(USER, thread.id)
    assert (
        generate_interim_synopsis(
            store,
            USER,
            scope,
            span_messages=_span_reader(conversations),
            generate_fn=_gen,
            threshold=3,
        )
        is None
    )
    assert calls == []


def test_threshold_is_configurable_and_defaults_to_twenty(monkeypatch):
    monkeypatch.delenv("ZENAF_SYNOPSIS_INTERIM_THRESHOLD", raising=False)
    assert interim_material_threshold() == 20
    monkeypatch.setenv("ZENAF_SYNOPSIS_INTERIM_THRESHOLD", "4")
    assert interim_material_threshold() == 4
    # A malformed value never disables or unbounds eligibility.
    monkeypatch.setenv("ZENAF_SYNOPSIS_INTERIM_THRESHOLD", "bogus")
    assert interim_material_threshold() == 20
    monkeypatch.setenv("ZENAF_SYNOPSIS_INTERIM_THRESHOLD", "0")
    assert interim_material_threshold() == 20


def test_env_threshold_governs_eligibility(store, conversations, monkeypatch):
    ids = _grow(conversations, 4)
    thread = _encounter_thread(store)
    _open_scope(store, thread, ids[0])
    monkeypatch.delenv("ZENAF_SYNOPSIS_INTERIM_THRESHOLD", raising=False)
    result = run_synopsis_pass(
        store,
        USER,
        span_messages=_span_reader(conversations),
        generate_fn=lambda prompt: "ACCOUNT",
    )
    assert result.interim_generated_ids == []
    monkeypatch.setenv("ZENAF_SYNOPSIS_INTERIM_THRESHOLD", "4")
    result = run_synopsis_pass(
        store,
        USER,
        span_messages=_span_reader(conversations),
        generate_fn=lambda prompt: "ACCOUNT",
    )
    assert len(result.interim_generated_ids) == 1


# -- segment discipline and preservation ----------------------------------------


def test_second_interim_reads_segment_only_and_preserves_first(
    store, conversations
):
    ids = _grow(conversations, 3)
    thread = _encounter_thread(store)
    _open_scope(store, thread, ids[0])

    prompts: list[str] = []
    texts = iter(["FIRST ACCOUNT", "SECOND ACCOUNT"])

    def _gen(prompt):
        prompts.append(prompt)
        return next(texts)

    first_pass = run_synopsis_pass(
        store,
        USER,
        span_messages=_span_reader(conversations),
        generate_fn=_gen,
        interim_threshold=3,
    )
    assert len(first_pass.interim_generated_ids) == 1
    first_before = store.synopses_for_encounter(USER, thread.id)[0]

    ids += _grow(conversations, 3, start=3)
    second_pass = run_synopsis_pass(
        store,
        USER,
        span_messages=_span_reader(conversations),
        generate_fn=_gen,
        interim_threshold=3,
    )
    assert len(second_pass.interim_generated_ids) == 1

    records = store.synopses_for_encounter(USER, thread.id)
    assert len(records) == 2
    # The first interim record is preserved byte-identically.
    assert records[0] == first_before
    second = records[1]
    assert second["synopsis_text"] == "SECOND ACCOUNT"
    assert second["span_start_message_id"] == ids[3]
    assert second["span_end_message_id"] == ids[5]

    # The second generation's input was the new segment plus the
    # prior account as continuity — NOT the whole transcript.
    second_prompt = prompts[-1]
    assert "FIRST ACCOUNT" in second_prompt
    assert "turn 3 body" in second_prompt
    assert "turn 5 body" in second_prompt
    assert "turn 0 body" not in second_prompt
    assert "turn 2 body" not in second_prompt


# -- abstention discipline at the synopsis outlet --------------------------------


def test_abstention_records_and_never_advances_the_watermark(
    store, conversations
):
    ids = _grow(conversations, 3)
    thread = _encounter_thread(store)
    _open_scope(store, thread, ids[0])

    def _decline(prompt):
        return GenerationText("NONE", finish_reason="stop")

    result = run_synopsis_pass(
        store,
        USER,
        span_messages=_span_reader(conversations),
        generate_fn=_decline,
        interim_threshold=3,
    )
    assert result.interim_generated_ids == []
    # No synopsis record: the watermark did not move, and the
    # encounter remains owed on the standing records alone.
    assert store.encounter_synopses_for(USER) == []
    owed = interim_synopsis_owed(
        store, USER, span_messages=_span_reader(conversations), threshold=3
    )
    assert [e["scope"]["thread_id"] for e in owed] == [thread.id]
    rows = _abstentions(store)
    assert len(rows) == 1
    assert rows[0].outlet == "synopsis"
    assert rows[0].outcome == "abstention"
    assert rows[0].abstentions == 1

    # A later pass under unchanged conditions spends nothing:
    # the standing record is consulted before the call.
    calls: list[str] = []

    def _counting(prompt):
        calls.append(prompt)
        return "AN ACCOUNT"

    result2 = run_synopsis_pass(
        store,
        USER,
        span_messages=_span_reader(conversations),
        generate_fn=_counting,
        interim_threshold=3,
    )
    assert calls == []
    assert store.encounter_synopses_for(USER) == []

    # Changed conditions — new material, a new segment end, a new
    # condition key — re-open the assessment on their own.
    _grow(conversations, 2, start=3)
    result3 = run_synopsis_pass(
        store,
        USER,
        span_messages=_span_reader(conversations),
        generate_fn=_counting,
        interim_threshold=3,
    )
    assert len(calls) == 1
    assert len(result3.interim_generated_ids) == 1


def test_technical_failures_are_never_recorded_as_abstentions(
    store, conversations
):
    # The outlet's shared discipline (the technical-failure bound):
    # a non-completion is recorded as a TECHNICAL FAILURE under
    # its shape — never as an abstention. Each shape gets its own
    # encounter (a distinct condition key), so one shape's failure
    # state never gates another shape's attempt.

    # Terminal form, abnormal completion (truncation): the
    # completion metadata is evaluated before the content, the
    # partial account is not presented as a whole one, and the
    # failure is recorded under the truncation shape.
    ids = _grow(conversations, 3, conv="conv-term")
    thread = _encounter_thread(store, conv="conv-term")
    _open_scope(store, thread, ids[0], conv="conv-term")
    store.close_encounter_scope(
        USER, thread.id, span_end_message_id=ids[-1]
    )
    closed_scope = store.encounter_scope_for(USER, thread.id)
    assert (
        generate_encounter_synopsis(
            store,
            USER,
            closed_scope,
            span_messages=_span_reader(conversations),
            generate_fn=lambda p: GenerationText(
                "A partial account of the orchard",
                finish_reason="length",
            ),
        )
        is None
    )
    assert store.encounter_synopses_for(USER) == []
    rows = _abstentions(store)
    assert len(rows) == 1
    assert rows[0].outlet == "synopsis"
    assert rows[0].outcome == "technical_failure"
    assert rows[0].last_failure_shape == "truncation"
    assert rows[0].technical_failures == 1
    assert rows[0].abstentions == 0

    def _interim_attempt(conv, generate_fn):
        conv_ids = _grow(conversations, 3, conv=conv)
        conv_thread = _encounter_thread(store, conv=conv)
        _open_scope(store, conv_thread, conv_ids[0], conv=conv)
        scope = store.encounter_scope_for(USER, conv_thread.id)
        return generate_interim_synopsis(
            store,
            USER,
            scope,
            span_messages=_span_reader(conversations),
            generate_fn=generate_fn,
            threshold=3,
        )

    seen_keys = {r.condition_key for r in _abstentions(store)}

    def _only_row():
        new = [
            r
            for r in _abstentions(store)
            if r.condition_key not in seen_keys
        ]
        assert len(new) == 1
        seen_keys.add(new[0].condition_key)
        return new[0]

    # Interim, empty content under a normal completion: absence
    # of output is a technical failure (empty response), not an
    # explicit decline.
    assert (
        _interim_attempt(
            "conv-empty",
            lambda p: GenerationText("", finish_reason="stop"),
        )
        is None
    )
    row = _only_row()
    assert row.outcome == "technical_failure"
    assert row.last_failure_shape == "empty_response"
    assert row.abstentions == 0

    # Interim, an explicit NONE whose completion is unverified
    # (a plain text callable reports no finish reason): not
    # evidence of a decline — a technical failure.
    assert _interim_attempt("conv-unverified", lambda p: "NONE") is None
    row = _only_row()
    assert row.outcome == "technical_failure"
    assert row.last_failure_shape == "unverified_completion"
    assert row.abstentions == 0

    # Interim, a NONE under an abnormal completion (truncation):
    # the finish reason is evaluated before the content.
    assert (
        _interim_attempt(
            "conv-truncated",
            lambda p: GenerationText("NONE", finish_reason="length"),
        )
        is None
    )
    row = _only_row()
    assert row.outcome == "technical_failure"
    assert row.last_failure_shape == "truncation"
    assert row.abstentions == 0
    assert store.encounter_synopses_for(USER) == []

    # The genuine form, for contrast: explicit NONE, normally
    # completed — an abstention, recorded once under the interim
    # condition, and the watermark does not move (no synopsis).
    assert (
        _interim_attempt(
            "conv-decline",
            lambda p: GenerationText("NONE", finish_reason="stop"),
        )
        is None
    )
    row = _only_row()
    assert row.outcome == "abstention"
    assert row.abstentions == 1
    assert store.encounter_synopses_for(USER) == []


# -- terminal close-out after interims -------------------------------------------


def test_terminal_closeout_after_interims_writes_full_span(
    store, conversations
):
    ids = _grow(conversations, 3)
    thread = _encounter_thread(store)
    _open_scope(store, thread, ids[0])
    texts = iter(["FIRST ACCOUNT", "SECOND ACCOUNT", "TERMINAL ACCOUNT"])

    def _gen(prompt):
        return next(texts)

    run_synopsis_pass(
        store,
        USER,
        span_messages=_span_reader(conversations),
        generate_fn=_gen,
        interim_threshold=3,
    )
    ids += _grow(conversations, 3, start=3)
    run_synopsis_pass(
        store,
        USER,
        span_messages=_span_reader(conversations),
        generate_fn=_gen,
        interim_threshold=3,
    )
    interims_before = store.synopses_for_encounter(USER, thread.id)
    assert len(interims_before) == 2

    store.close_encounter_scope(USER, thread.id, span_end_message_id=ids[-1])
    result = run_synopsis_pass(
        store,
        USER,
        span_messages=_span_reader(conversations),
        generate_fn=_gen,
        interim_threshold=3,
    )
    assert len(result.generated_ids) == 1
    terminal = store.synopsis_for_encounter(USER, "talk", thread.id)
    assert terminal is not None
    assert terminal["synopsis_text"] == "TERMINAL ACCOUNT"
    # The terminal account covers the FULL span.
    assert terminal["span_start_message_id"] == ids[0]
    assert terminal["span_end_message_id"] == ids[-1]
    assert terminal["instruction_version"] == "encounter-synopsis-v1"
    # The interim records remain, preserved as written.
    records = store.synopses_for_encounter(USER, thread.id)
    assert len(records) == 3
    assert records[0] == interims_before[0]
    assert records[1] == interims_before[1]


# -- discovery consumption and shared lineage -------------------------------------


def _other_thread(store):
    ref = SourceRef(
        kind="event", ref_id="conv-birch:turn-2", evidence_kind="entity_ref"
    )
    other = store.create_thread(
        USER,
        origin="user_declared",
        title="Birch thread",
        evidence_refs=[ref],
    )
    store.set_thread_status(USER, other.id, "active")
    store.annotate_evidence_entities(
        USER, other.id, {(ref.kind, ref.ref_id): "project:alpha"}
    )
    return store.get_thread(USER, other.id)


def test_discovery_consumes_interim_at_derivative_grade(
    store, conversations
):
    ids = _grow(conversations, 3)
    encounter = _encounter_thread(store)
    _open_scope(store, encounter, ids[0])
    run_synopsis_pass(
        store,
        USER,
        span_messages=_span_reader(conversations),
        generate_fn=lambda prompt: "AN INTERIM ACCOUNT",
        interim_threshold=3,
    )
    record = store.synopses_for_encounter(USER, encounter.id)[0]
    other = _other_thread(store)

    result = run_synopsis_pass(store, USER)
    assert len(result.candidates) == 1
    candidate = result.candidates[0]
    assert candidate["synopsis_id"] == record["id"]
    assert candidate["thread_id"] == other.id
    # The completeness marking is visible to the assessment.
    assert candidate["completeness"] == "interim"
    # Never paired against its own encounter thread.
    assert all(
        c["thread_id"] != encounter.id for c in result.candidates
    )
    assert len(result.attached) == 1
    assert result.attached[0]["completeness"] == "interim"
    rows = [
        r for r in store.evidence_for(USER, other.id)
        if r.ref_kind == "synopsis"
    ]
    assert len(rows) == 1
    assert rows[0].ref_id == record["id"]
    # The citation resolves at the derivative grade, and the
    # strict direct-evidence gate still refuses it.
    ref = SourceRef(
        kind="synopsis", ref_id=record["id"], evidence_kind="entity_ref"
    )
    assert tier_of(ref.kind) == RefTier.DERIVATIVE
    with pytest.raises(InadmissibleEvidenceError):
        require_evidence_tier(ref)


def test_overlapping_synopses_attach_as_one_lineage(store, conversations):
    ids = _grow(conversations, 3)
    encounter = _encounter_thread(store)
    _open_scope(store, encounter, ids[0])
    texts = iter(["INTERIM ACCOUNT", "TERMINAL ACCOUNT"])

    def _gen(prompt):
        return next(texts)

    run_synopsis_pass(
        store,
        USER,
        span_messages=_span_reader(conversations),
        generate_fn=_gen,
        interim_threshold=3,
    )
    store.close_encounter_scope(
        USER, encounter.id, span_end_message_id=ids[-1]
    )
    run_synopsis_pass(
        store,
        USER,
        span_messages=_span_reader(conversations),
        generate_fn=_gen,
        interim_threshold=3,
    )
    terminal = store.synopsis_for_encounter(USER, "talk", encounter.id)
    interim = store.synopses_for_encounter(USER, encounter.id)[0]
    other = _other_thread(store)

    result = run_synopsis_pass(store, USER)
    # Both records are candidacy; only ONE citation attaches —
    # the terminal account is the lineage's representative.
    assert len(result.candidates) == 2
    assert len(result.attached) == 1
    assert result.attached[0]["synopsis_id"] == terminal["id"]
    assert len(result.lineage_suppressed) == 1
    assert result.lineage_suppressed[0]["synopsis_id"] == interim["id"]
    rows = [
        r for r in store.evidence_for(USER, other.id)
        if r.ref_kind == "synopsis"
    ]
    assert len(rows) == 1
    assert rows[0].ref_id == terminal["id"]


def test_lineage_guard_holds_across_passes(store, conversations):
    """The interim attaches while it is the only account; when
    the terminal record later arrives, it does NOT add a second
    line on the same thread — the standing citation is never
    rewritten and the lineage is never double-counted."""
    ids = _grow(conversations, 3)
    encounter = _encounter_thread(store)
    _open_scope(store, encounter, ids[0])
    texts = iter(["INTERIM ACCOUNT", "TERMINAL ACCOUNT"])

    def _gen(prompt):
        return next(texts)

    run_synopsis_pass(
        store,
        USER,
        span_messages=_span_reader(conversations),
        generate_fn=_gen,
        interim_threshold=3,
    )
    other = _other_thread(store)
    first = run_synopsis_pass(store, USER)
    assert len(first.attached) == 1
    interim = store.synopses_for_encounter(USER, encounter.id)[0]
    assert first.attached[0]["synopsis_id"] == interim["id"]

    store.close_encounter_scope(
        USER, encounter.id, span_end_message_id=ids[-1]
    )
    run_synopsis_pass(
        store,
        USER,
        span_messages=_span_reader(conversations),
        generate_fn=_gen,
        interim_threshold=3,
    )
    second = run_synopsis_pass(store, USER)
    terminal = store.synopsis_for_encounter(USER, "talk", encounter.id)
    assert terminal is not None
    suppressed_ids = [
        s["synopsis_id"] for s in second.lineage_suppressed
    ]
    assert terminal["id"] in suppressed_ids
    rows = [
        r for r in store.evidence_for(USER, other.id)
        if r.ref_kind == "synopsis"
    ]
    assert len(rows) == 1
    assert rows[0].ref_id == interim["id"]


# -- shared cap, terminal first ---------------------------------------------------


def test_shared_pass_cap_discharges_terminal_first(store, conversations):
    # Two closed encounters owing terminal synopses.
    for conv in ("conv-a", "conv-b"):
        ids = _grow(conversations, 2, conv=conv, prefix=conv)
        thread = _encounter_thread(store, conv=conv)
        _open_scope(store, thread, ids[0], conv=conv)
        store.close_encounter_scope(
            USER, thread.id, span_end_message_id=ids[-1]
        )
    # Two open encounters over the interim threshold.
    for conv in ("conv-c", "conv-d"):
        ids = _grow(conversations, 3, conv=conv, prefix=conv)
        thread = _encounter_thread(store, conv=conv)
        _open_scope(store, thread, ids[0], conv=conv)

    result = run_synopsis_pass(
        store,
        USER,
        span_messages=_span_reader(conversations),
        generate_fn=lambda prompt: "AN ACCOUNT",
        interim_threshold=3,
    )
    # Cap is 3, shared: both terminal obligations discharge
    # first, one interim spends the remaining slot, the second
    # interim stands owed for the next pass.
    assert len(result.generated_ids) == 2
    assert len(result.interim_generated_ids) == 1
    assert result.interim_owed_remaining == 1


# -- consent -----------------------------------------------------------------------


def _sweep(store, tmp_path, consent, span_provider=None, generate_fn=None):
    log_path = tmp_path / "activity.log"
    if not log_path.exists():
        log_path.write_text("")
    return sweep_module.run_sweep_for_user(
        store,
        USER,
        log_path=log_path,
        generate_fn=generate_fn,
        consent_reader=lambda uid: consent,
        conversation_span_provider=span_provider,
    )


def test_no_interim_discharge_without_consent(
    store, conversations, tmp_path, monkeypatch
):
    ids = _grow(conversations, 3)
    thread = _encounter_thread(store)
    _open_scope(store, thread, ids[0])
    monkeypatch.setenv("ZENAF_SYNOPSIS_INTERIM_THRESHOLD", "3")

    result = _sweep(
        store,
        tmp_path,
        consent=False,
        span_provider=lambda uid: _span_reader(conversations),
        generate_fn=lambda prompt: "AN ACCOUNT",
    )
    assert result.synopsis is None
    assert store.encounter_synopses_for(USER) == []

    # With consent, the full sweep discharges the interim debt.
    result = _sweep(
        store,
        tmp_path,
        consent=True,
        span_provider=lambda uid: _span_reader(conversations),
        generate_fn=lambda prompt: "AN ACCOUNT",
    )
    assert result.error is None
    assert result.synopsis is not None
    assert len(result.synopsis["interim_generated_ids"]) == 1
    record = store.synopses_for_encounter(USER, thread.id)[0]
    assert (
        record["instruction_version"]
        == INTERIM_SYNOPSIS_INSTRUCTION_VERSION
    )

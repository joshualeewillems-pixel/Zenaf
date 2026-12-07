"""Encounter synopses — the synopsis floor (governing direction §4).

The smallest prescribed synthesis increment: every closed
encounter leaves a durable synopsis record (retrospective
discoverability), generated at the encounter close-out or
discharged by the steward sweep, consent-gated on
``steward_derivation``, and consumable by cross-encounter
discovery as DERIVATIVE-grade evidence — never as the visitor's
words, never as direct evidence. These tests pin:

- a synopsis is produced at encounter close from real conversation
  shape (a span of attributed messages in the conversation store);
- the synopsis is NOT the rolling summary: separate stores,
  separate lifecycles, both intact after generation;
- an encounter whose close-out cannot generate owes its synopsis
  to the sweep, which discharges it — and a second pass writes
  nothing new (written once, never overwritten);
- no synopsis without consent (the sweep stage is gated; the owed
  set simply stands);
- a failed generation leaves no record;
- discovery consumes a synopsis as typed derivative evidence: the
  citation row resolves at the derivative grade, the strict
  direct-evidence gate still refuses it, and the synopsis is never
  paired against its own encounter thread (one line, one count);
- the source-retained marker flips, dated, when the verbatim
  source ceases to be readable;
- the span reader (ConversationStore.messages_in_span) is
  inclusive, ordered, and fails closed on foreign ids;
- the chain conversation → synopsis → discovery candidate runs
  end to end on fixtures.
"""

from __future__ import annotations

import pytest

from local_ai.conversation.store import ConversationStore
from local_ai.narrative import NarrativeStore
from local_ai.narrative import sweep as sweep_module
from local_ai.narrative.noting import NotingCaptureWriter
from local_ai.narrative.refs import (
    InadmissibleEvidenceError,
    RefTier,
    SourceRef,
    require_admissible_evidence,
    require_evidence_tier,
    tier_of,
)
from local_ai.narrative.synopsis import (
    generate_encounter_synopsis,
    run_synopsis_pass,
)

USER = "user-1"
CONV = "conv-arden"
SEAT = "rumi"
SYNOPSIS_TEXT = (
    "The visitor described the orchard project and said they were "
    "unsure about the budget. The seat (rumi) suggested phasing "
    "the work. The budget question remained unresolved."
)


@pytest.fixture()
def store(tmp_path):
    return NarrativeStore(db_path=tmp_path / "narrative.db")


@pytest.fixture()
def conversations(tmp_path):
    return ConversationStore(db_path=tmp_path / "conversations.db")


def _conversation_with_span(conversations):
    """A real conversation: three attributed messages, oldest first."""
    conversations.ensure_conversation(USER, CONV, kind="talk")
    m1 = conversations.append_message(
        USER, CONV, SEAT, "user", "I am planning the orchard project."
    )
    m2 = conversations.append_message(
        USER, CONV, SEAT, "assistant", "Phasing the work could help."
    )
    m3 = conversations.append_message(
        USER, CONV, SEAT, "user", "I am still unsure about the budget."
    )
    return m1["id"], m3["id"]


def _span_reader(conversations):
    def _read(user_id, conversation_id, start_id, end_id):
        return conversations.messages_in_span(
            user_id, conversation_id, start_id, end_id
        )

    return _read


def _encounter_thread(store, *, entity_ref="project:alpha"):
    """An encounter thread carrying one annotated evidence row."""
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
    if entity_ref is not None:
        store.annotate_evidence_entities(
            USER, thread.id, {(ref.kind, ref.ref_id): entity_ref}
        )
    return store.get_thread(USER, thread.id)


def _open_scope(store, thread, start_id):
    return store.open_encounter_scope(
        USER,
        thread.id,
        conversation_id=CONV,
        archetype_id=SEAT,
        span_start_message_id=start_id,
    )


# -- production at encounter close -------------------------------------------


def test_synopsis_produced_at_encounter_close(store, conversations):
    start_id, end_id = _conversation_with_span(conversations)
    thread = _encounter_thread(store)
    _open_scope(store, thread, start_id)

    def _generator(narrative_store, user_id, scope):
        return generate_encounter_synopsis(
            narrative_store,
            user_id,
            scope,
            span_messages=_span_reader(conversations),
            generate_fn=lambda prompt: SYNOPSIS_TEXT,
            generation_model="test:model",
        )

    writer = NotingCaptureWriter(store, synopsis_generator=_generator)
    closed = writer.close_encounter(
        user_id=USER,
        conversation_id=CONV,
        archetype_id=SEAT,
        span_end_message_id=end_id,
    )
    assert closed is not None and closed["state"] == "closed"

    record = store.synopsis_for_encounter(USER, "talk", thread.id)
    assert record is not None
    assert record["synopsis_text"] == SYNOPSIS_TEXT
    assert record["conversation_id"] == CONV
    assert record["archetype_id"] == SEAT
    assert record["span_start_message_id"] == start_id
    assert record["span_end_message_id"] == end_id
    assert record["entity_refs_json"] == '["project:alpha"]'
    assert record["source_retained"] == 1
    assert record["generation_model"] == "test:model"
    assert record["instruction_version"] == "encounter-synopsis-v1"
    assert record["consent_basis"] == "steward_derivation"
    # The owed set is empty: the close-out discharged it.
    assert store.closed_scopes_without_synopsis(USER) == []


def test_close_without_generator_owes_synopsis_to_sweep(store, conversations):
    start_id, end_id = _conversation_with_span(conversations)
    thread = _encounter_thread(store)
    _open_scope(store, thread, start_id)
    writer = NotingCaptureWriter(store)  # no synopsis generator wired
    writer.close_encounter(
        user_id=USER,
        conversation_id=CONV,
        archetype_id=SEAT,
        span_end_message_id=end_id,
    )
    assert store.synopsis_for_encounter(USER, "talk", thread.id) is None
    owed = store.closed_scopes_without_synopsis(USER)
    assert [row["thread_id"] for row in owed] == [thread.id]


# -- the synopsis is not the rolling summary ----------------------------------


def test_synopsis_is_not_the_rolling_summary(store, conversations):
    start_id, end_id = _conversation_with_span(conversations)
    rolling = "ROLLING SUMMARY: orchard project, budget pending."
    conversations.update_thread_state(
        USER, CONV, SEAT, summary=rolling, reset_counter=True
    )
    thread = _encounter_thread(store)
    scope = _open_scope(store, thread, start_id)
    store.close_encounter_scope(
        USER, thread.id, span_end_message_id=end_id
    )
    closed_scope = store.encounter_scope_for(USER, thread.id)

    record = generate_encounter_synopsis(
        store,
        USER,
        closed_scope,
        span_messages=_span_reader(conversations),
        generate_fn=lambda prompt: SYNOPSIS_TEXT,
        generation_model="test:model",
    )
    assert record is not None
    # Separate artefacts: the rolling summary is untouched in the
    # conversation store; the synopsis lives in the narrative store
    # and is a different text with a different purpose.
    state = conversations.get_thread_state(USER, CONV, SEAT)
    assert state["summary"] == rolling
    assert record["synopsis_text"] == SYNOPSIS_TEXT
    assert record["synopsis_text"] != rolling
    # Separate lifecycles: overwriting the rolling summary (its
    # normal lifecycle) leaves the synopsis record standing.
    conversations.update_thread_state(
        USER, CONV, SEAT, summary="ROLLING SUMMARY v2", reset_counter=True
    )
    standing = store.synopsis_for_encounter(USER, "talk", thread.id)
    assert standing["id"] == record["id"]
    assert standing["synopsis_text"] == SYNOPSIS_TEXT


# -- sweep discharge, consent, failure ----------------------------------------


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


def test_sweep_discharges_owed_synopsis_with_consent(
    store, conversations, tmp_path
):
    start_id, end_id = _conversation_with_span(conversations)
    thread = _encounter_thread(store)
    _open_scope(store, thread, start_id)
    store.close_encounter_scope(USER, thread.id, span_end_message_id=end_id)

    result = _sweep(
        store,
        tmp_path,
        consent=True,
        span_provider=lambda uid: _span_reader(conversations),
        generate_fn=lambda prompt: SYNOPSIS_TEXT,
    )
    assert result.error is None
    assert result.synopsis is not None
    assert len(result.synopsis["generated_ids"]) == 1
    record = store.synopsis_for_encounter(USER, "talk", thread.id)
    assert record is not None
    assert record["id"] == result.synopsis["generated_ids"][0]
    assert store.closed_scopes_without_synopsis(USER) == []

    # Written once, never overwritten: a second pass generates
    # nothing and the record is byte-identical.
    result2 = _sweep(
        store,
        tmp_path,
        consent=True,
        span_provider=lambda uid: _span_reader(conversations),
        generate_fn=lambda prompt: "A DIFFERENT ACCOUNT",
    )
    assert result2.synopsis["generated_ids"] == []
    standing = store.synopsis_for_encounter(USER, "talk", thread.id)
    assert standing["synopsis_text"] == SYNOPSIS_TEXT


def test_no_synopsis_without_consent(store, conversations, tmp_path):
    start_id, end_id = _conversation_with_span(conversations)
    thread = _encounter_thread(store)
    _open_scope(store, thread, start_id)
    store.close_encounter_scope(USER, thread.id, span_end_message_id=end_id)

    result = _sweep(
        store,
        tmp_path,
        consent=False,
        span_provider=lambda uid: _span_reader(conversations),
        generate_fn=lambda prompt: SYNOPSIS_TEXT,
    )
    assert result.synopsis is None
    assert store.encounter_synopses_for(USER) == []
    # The debt stands, undischarged, for a consenting pass.
    assert len(store.closed_scopes_without_synopsis(USER)) == 1


def test_failed_generation_leaves_no_record(store, conversations):
    start_id, end_id = _conversation_with_span(conversations)
    thread = _encounter_thread(store)
    _open_scope(store, thread, start_id)
    store.close_encounter_scope(USER, thread.id, span_end_message_id=end_id)
    scope = store.encounter_scope_for(USER, thread.id)

    def _boom(prompt):
        raise RuntimeError("backend down")

    record = generate_encounter_synopsis(
        store,
        USER,
        scope,
        span_messages=_span_reader(conversations),
        generate_fn=_boom,
    )
    assert record is None
    assert store.encounter_synopses_for(USER) == []
    assert len(store.closed_scopes_without_synopsis(USER)) == 1


# -- discovery consumption: typed derivative evidence --------------------------


def _chain(store, conversations):
    """Conversation → closed encounter → synopsis, plus a second
    active thread about the same entity in another conversation."""
    start_id, end_id = _conversation_with_span(conversations)
    encounter = _encounter_thread(store)
    _open_scope(store, encounter, start_id)
    store.close_encounter_scope(
        USER, encounter.id, span_end_message_id=end_id
    )
    scope = store.encounter_scope_for(USER, encounter.id)
    record = generate_encounter_synopsis(
        store,
        USER,
        scope,
        span_messages=_span_reader(conversations),
        generate_fn=lambda prompt: SYNOPSIS_TEXT,
        generation_model="test:model",
    )
    assert record is not None
    other_ref = SourceRef(
        kind="event", ref_id="conv-birch:turn-2", evidence_kind="entity_ref"
    )
    other = store.create_thread(
        USER,
        origin="user_declared",
        title="Birch thread",
        evidence_refs=[other_ref],
    )
    store.set_thread_status(USER, other.id, "active")
    store.annotate_evidence_entities(
        USER, other.id, {(other_ref.kind, other_ref.ref_id): "project:alpha"}
    )
    return encounter, store.get_thread(USER, other.id), record


def test_chain_conversation_to_synopsis_to_discovery_candidate(
    store, conversations
):
    encounter, other, record = _chain(store, conversations)
    result = run_synopsis_pass(store, USER)
    # The candidate pairs the synopsis with the OTHER thread…
    assert len(result.candidates) == 1
    candidate = result.candidates[0]
    assert candidate["synopsis_id"] == record["id"]
    assert candidate["thread_id"] == other.id
    assert candidate["shared_entity_refs"] == ["project:alpha"]
    # …and never with its own encounter thread (one line, one count).
    assert all(
        c["thread_id"] != encounter.id for c in result.candidates
    )
    # Attachment: a derivative-grade citation row on the matched
    # thread, pointing at the synopsis record.
    assert len(result.attached) == 1
    rows = store.evidence_for(USER, other.id)
    citations = [r for r in rows if r.ref_kind == "synopsis"]
    assert len(citations) == 1
    assert citations[0].ref_id == record["id"]
    assert citations[0].entity_ref == "project:alpha"
    # The encounter thread itself gained no citation.
    assert all(
        r.ref_kind != "synopsis"
        for r in store.evidence_for(USER, encounter.id)
    )


def test_synopsis_citation_is_derivative_never_direct(store, conversations):
    encounter, other, record = _chain(store, conversations)
    ref = SourceRef(
        kind="synopsis", ref_id=record["id"], evidence_kind="entity_ref"
    )
    # The grade resolves as derivative wherever the ref surfaces.
    assert tier_of(ref.kind) == RefTier.DERIVATIVE
    # The graded gate admits it as derivative evidence (returns
    # the ref, like the strict gate, for chaining)…
    assert require_admissible_evidence(ref) is ref
    # …while the strict direct-evidence gate still refuses it.
    with pytest.raises(InadmissibleEvidenceError):
        require_evidence_tier(ref)
    # And no ordinary attach path can smuggle it in as evidence:
    # thread birth with a synopsis ref raises.
    with pytest.raises(InadmissibleEvidenceError):
        store.create_thread(
            USER,
            origin="user_declared",
            title="Smuggled",
            evidence_refs=[ref],
        )


def test_synopsis_consumption_is_idempotent(store, conversations):
    encounter, other, record = _chain(store, conversations)
    first = run_synopsis_pass(store, USER)
    second = run_synopsis_pass(store, USER)
    assert len(first.attached) == 1
    assert len(second.attached) == 1
    rows = [
        r for r in store.evidence_for(USER, other.id)
        if r.ref_kind == "synopsis"
    ]
    assert len(rows) == 1
    assert second.attached[0]["evidence_row_id"] == rows[0].id


# -- source-retained marker ----------------------------------------------------


def test_source_retained_marker_flips_when_source_is_gone(
    store, conversations
):
    encounter, other, record = _chain(store, conversations)
    assert record["source_retained"] == 1
    gone = run_synopsis_pass(
        store, USER, span_messages=lambda *args: []
    )
    assert record["id"] in gone.markers_flipped
    standing = store.synopsis_for_encounter(USER, "talk", encounter.id)
    assert standing["source_retained"] == 0
    assert standing["source_retained_changed_at"] >= standing["created_at"]


# -- span reader ---------------------------------------------------------------


def test_messages_in_span_is_inclusive_ordered_and_fail_closed(conversations):
    conversations.ensure_conversation(USER, CONV, kind="talk")
    ids = []
    for i, (role, body) in enumerate(
        [("user", "one"), ("assistant", "two"), ("user", "three"),
         ("assistant", "four")]
    ):
        msg = conversations.append_message(USER, CONV, SEAT, role, body)
        ids.append(msg["id"])
    span = conversations.messages_in_span(USER, CONV, ids[1], ids[2])
    assert [m["body"] for m in span] == ["two", "three"]
    # Empty end reads through the latest message.
    tail = conversations.messages_in_span(USER, CONV, ids[2], "")
    assert [m["body"] for m in tail] == ["three", "four"]
    # A foreign or unknown start fails closed.
    assert conversations.messages_in_span(USER, CONV, "nope", "") == []
    assert conversations.messages_in_span("other-user", CONV, ids[0], "") == []
    assert conversations.messages_in_span(USER, "other-conv", ids[0], "") == []

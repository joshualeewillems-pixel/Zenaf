"""Stage 2 §4a — intelligence access through shared preparation.

Evidence contents and prior-reading contents ride the SAME
consent-gated shared preparation as the facts block
(``narrative_context_for``):

- Evidence text travels only through ``evidence_access`` envelopes:
  per-row ownership guard (fail-closed), durability per row, content
  only for RETRIEVABLE / QUOTED, provenance (speaker/author,
  timestamp, form, durability) rendered alongside.
- A CURRENT reading's milestones / cast notes / primary scale /
  progression travel labelled as an interpretation with author +
  date; superseded readings never travel.
- Bounds: ≤3 evidence threads, ≤5 items/thread, ≤300 chars/item;
  ≤2 reading threads, ≤3 milestones, ≤3 cast notes, ≤200 chars/item.
- The skeptic gets the evidence segment with prominence (own
  heading, before the facts); access itself is shared.
"""

from __future__ import annotations

import json
import sqlite3

import pytest

from local_ai.narrative import NarrativeStore
from local_ai.narrative.context import (
    SKEPTIC_BRANCH_ID,
    WEAVER_BRANCH_ID,
    _evidence_envelopes_for_rows,
    narrative_context_for,
)
from local_ai.narrative.models import ProgressionPosition
from local_ai.narrative.refs import SourceRef

USER = "user-1"
OTHER = "user-2"

FLAGS_ON = {"steward_derivation": True, "steward_coordination": True}
FLAGS_OFF = {"steward_derivation": False, "steward_coordination": False}

EVENT_REF = SourceRef(kind="event", ref_id="evt-8", evidence_kind="entity_ref")
CLAIM_REF = SourceRef(kind="claim", ref_id="claim-9", evidence_kind="quote")


@pytest.fixture()
def store(tmp_path):
    return NarrativeStore(db_path=tmp_path / "narrative.db")


def _perm_conn(flags_by_user):
    conn = sqlite3.connect(":memory:")
    conn.execute(
        "CREATE TABLE user_permissions_settings ("
        "user_id TEXT, permissions_json TEXT, updated_at TEXT)"
    )
    for user_id, flags in flags_by_user.items():
        conn.execute(
            "INSERT INTO user_permissions_settings VALUES (?, ?, ?)",
            (user_id, json.dumps(flags), "2026-10-31T00:00:00Z"),
        )
    conn.commit()
    return conn


def _no_asp(uid):
    return None


def _no_asp_perm(uid):
    return False


def _active_thread(store, user=USER, title="Quinlin's school story"):
    thread = store.create_thread(
        user, origin="user_declared", title=title, evidence_refs=(EVENT_REF,)
    )
    store.annotate_evidence_entities(
        user, thread.id, {("event", "evt-8"): "person:quinlin"}
    )
    store.set_thread_status(user, thread.id, "active")
    return store.get_thread(user, thread.id)


def _prepare(store, user=USER, branch=WEAVER_BRANCH_ID, flags=FLAGS_ON, **kw):
    return narrative_context_for(
        store, user, branch,
        attended_entity_refs=("person:quinlin",),
        connection=_perm_conn({user: flags}),
        aspiration_reader=_no_asp,
        aspiration_permission_check=_no_asp_perm,
        **kw,
    )


# -- evidence contents ---------------------------------------------------------


def test_evidence_note_travels_quoted_with_provenance(store):
    thread = _active_thread(store)
    store.add_evidence(
        USER, thread.id, CLAIM_REF,
        note="I never said I was fine with the move",
    )
    prepared = _prepare(store)
    assert prepared.available is True
    assert prepared.evidence_contents_included is True
    assert "Evidence contents" in prepared.block
    assert "I never said I was fine with the move" in prepared.block
    # Provenance + durability ride alongside the content.
    assert "durability: QUOTED" in prepared.block
    assert "form: quoted" in prepared.block
    assert "speaker/author: user" in prepared.block
    assert "source: narrative:claim" in prepared.block


def test_event_evidence_travels_retrievable_via_live_fetch(store):
    _active_thread(store)
    prepared = _prepare(
        store,
        evidence_text_resolver=lambda eid: (
            "the verbatim words from the event" if eid == "evt-8" else None
        ),
    )
    assert prepared.evidence_contents_included is True
    assert "the verbatim words from the event" in prepared.block
    assert "durability: RETRIEVABLE" in prepared.block
    assert "form: verbatim" in prepared.block


def test_unresolvable_evidence_degrades_to_counts_only(store):
    thread = _active_thread(store)
    prepared = _prepare(store, evidence_text_resolver=lambda eid: None)
    assert prepared.available is True
    assert prepared.evidence_contents_included is False
    assert "Evidence contents" not in prepared.block
    # The pre-§4a behaviour is untouched: facts + counts still render.
    assert f"{thread.title} [active]" in prepared.block
    assert "1 evidence ref(s)" in prepared.block


def test_foreign_owned_rows_contribute_no_content(store):
    foreign = _active_thread(store, user=OTHER, title="Someone else's story")
    rows = store.evidence_for(OTHER, foreign.id)
    store.add_evidence(
        OTHER, foreign.id, CLAIM_REF, note="foreign private note text"
    )
    rows = store.evidence_for(OTHER, foreign.id)
    envelopes = _evidence_envelopes_for_rows(USER, foreign, rows)
    assert envelopes == []


def test_consent_denied_segment_absent(store):
    thread = _active_thread(store)
    store.add_evidence(
        USER, thread.id, CLAIM_REF, note="consent-gated note text"
    )
    prepared = _prepare(store, flags=FLAGS_OFF)
    assert prepared.available is False
    assert prepared.block is None
    assert prepared.evidence_contents_included is False


def test_evidence_bounds_item_count_and_chars(store):
    thread = _active_thread(store)
    for i in range(7):
        store.add_evidence(
            USER, thread.id,
            SourceRef(kind="claim", ref_id=f"claim-{i}", evidence_kind="quote"),
            note=f"note-{i} " + "x" * 400,
        )
    prepared = _prepare(store, evidence_text_resolver=lambda eid: None)
    assert prepared.evidence_contents_included is True
    item_lines = [
        line for line in prepared.block.split("\n")
        if "durability: QUOTED" in line
    ]
    assert len(item_lines) == 5  # ≤5 items per thread
    for line in item_lines:
        content = line.split('"')[1]
        assert len(content) <= 300


def test_skeptic_gets_evidence_prominence_others_share_access(store):
    thread = _active_thread(store)
    store.add_evidence(
        USER, thread.id, CLAIM_REF, note="prominence check note"
    )
    skeptic = _prepare(store, branch=SKEPTIC_BRANCH_ID)
    weaver = _prepare(store, branch=WEAVER_BRANCH_ID)
    # Access is shared: both blocks carry the content.
    assert "prominence check note" in skeptic.block
    assert "prominence check note" in weaver.block
    # Prominence by jurisdiction: for the skeptic the segment leads,
    # before the facts summary; for the conductor it follows facts.
    fact_line = f"- {thread.title} [active]"
    assert skeptic.block.index("Evidence contents") < skeptic.block.index(
        fact_line
    )
    assert weaver.block.index("Evidence contents") > weaver.block.index(
        fact_line
    )


# -- prior-reading contents ------------------------------------------------------


def _reading(store, thread, **kw):
    defaults = dict(
        author="steward",
        reading={
            "tensions": ["a tension"],
            "open_questions": ["a question"],
            "milestones": ["First day at the new school"],
            "cast_notes": {"skeptic": "Wants the receipts checked"},
        },
        evidence_refs=(EVENT_REF,),
        scales=["personal"],
        primary_scale="personal",
        progression=ProgressionPosition.positioned(
            "departure_initiation_return", "initiation"
        ),
    )
    defaults.update(kw)
    return store.propose_reading(USER, thread.id, **defaults)


def test_reading_contents_travel_labelled_as_interpretation(store):
    thread = _active_thread(store)
    _reading(store, thread)
    prepared = _prepare(store)
    assert prepared.reading_contents_included is True
    assert "Prior readings — interpretations, not facts:" in prepared.block
    assert "Interpretation — reading by steward," in prepared.block
    assert "milestone: First day at the new school" in prepared.block
    assert "cast note: skeptic: Wants the receipts checked" in prepared.block
    assert "primary scale: personal" in prepared.block
    assert (
        "progression: departure_initiation_return — phase initiation"
        in prepared.block
    )


def test_superseded_reading_does_not_travel(store):
    thread = _active_thread(store)
    old = _reading(
        store, thread,
        reading={"milestones": ["superseded milestone text"]},
    )
    store.accept_reading(USER, old.id)
    new = _reading(
        store, thread,
        reading={"milestones": ["current milestone text"]},
    )
    store.accept_reading(USER, new.id)
    prepared = _prepare(store)
    assert "current milestone text" in prepared.block
    assert "superseded milestone text" not in prepared.block


def test_reading_bounds_milestones_cast_notes_and_chars(store):
    thread = _active_thread(store)
    _reading(
        store, thread,
        reading={
            "milestones": [f"milestone-{i} " + "y" * 300 for i in range(5)],
            "cast_notes": {f"seat{i}": f"note-{i}" for i in range(5)},
        },
    )
    prepared = _prepare(store)
    milestone_lines = [
        line for line in prepared.block.split("\n") if "milestone:" in line
    ]
    cast_lines = [
        line for line in prepared.block.split("\n") if "cast note:" in line
    ]
    assert len(milestone_lines) == 3
    assert len(cast_lines) == 3
    for line in milestone_lines:
        assert len(line.split("milestone: ", 1)[1]) <= 200


def test_reading_with_only_tensions_adds_no_segment(store):
    # Tensions/open questions remain the pencil channel's material;
    # §4a's reading segment carries nothing when a current reading
    # has no milestones, cast notes, scale, or progression.
    thread = _active_thread(store)
    store.propose_reading(
        USER, thread.id, author="steward",
        reading={"tensions": ["pencil-only tension"]},
        evidence_refs=(EVENT_REF,),
    )
    prepared = _prepare(store)
    assert prepared.reading_contents_included is False
    assert "Prior readings" not in prepared.block
    assert "pencil-only tension" not in prepared.block

"""PR-2 — Provisional context (founder ruling 2026-12-07, "Autonomy
Without Administrative Burden", Phase 2 item (ii); audit §5.2).

Nascent (proposed, unverdicted) threads are eligible inputs to
ordinary seat-facing narrative context — facts (§4a segments
included) and pencil — IN THEIR PROVISIONAL REGISTER: rendered
under the explicit label ``PROVISIONAL: Steward proposal the
visitor has not confirmed``, never as established fact. Pins:

(a) a nascent thread's current reading material appears in the
    assembled context, under the provisional label;
(b) an active thread's rendering is unchanged in substance;
(c) archived / retired / resolved threads contribute nothing;
(d) repeated context assembly leaves every thread status and the
    verdict log byte-identical — silence and use never establish;
(e) with derivation consent off, no narrative context is served
    at all (existing behaviour, re-pinned).

Temp stores only; no model calls.
"""

from __future__ import annotations

import json
import sqlite3

import pytest

from local_ai.narrative import NarrativeStore
from local_ai.narrative.context import (
    PENCIL_BRANCH_ID,
    PROVISIONAL_THREAD_LABEL,
    WEAVER_BRANCH_ID,
    narrative_context_for,
    pencil_context_for,
)
from local_ai.narrative.refs import SourceRef

USER = "user-1"

FLAGS_ON = {"steward_derivation": True, "steward_coordination": True}
FLAGS_DERIVATION_OFF = {
    "steward_derivation": False,
    "steward_coordination": True,
}
FLAGS_OFF = {"steward_derivation": False, "steward_coordination": False}

EVENT_REF = SourceRef(kind="event", ref_id="evt-8", evidence_kind="entity_ref")
CLAIM_REF = SourceRef(kind="claim", ref_id="claim-9", evidence_kind="quote")

MILESTONE = "First day at the new school"
TENSION = "progress that does not feel like freedom"


@pytest.fixture()
def store(tmp_path):
    return NarrativeStore(db_path=tmp_path / "narrative.db")


@pytest.fixture()
def pencil_on(monkeypatch):
    monkeypatch.setenv("ZENAF_STEWARD_PENCIL", "1")


def _perm_conn(flags_by_user):
    conn = sqlite3.connect(":memory:")
    conn.execute(
        "CREATE TABLE user_permissions_settings ("
        "user_id TEXT, permissions_json TEXT, updated_at TEXT)"
    )
    for user_id, flags in flags_by_user.items():
        conn.execute(
            "INSERT INTO user_permissions_settings VALUES (?, ?, ?)",
            (user_id, json.dumps(flags), "2026-12-07T00:00:00Z"),
        )
    conn.commit()
    return conn


def _no_asp(uid):
    return None


def _no_asp_perm(uid):
    return False


def _thread(store, title="Quinlin's school story", status=None):
    """A thread (nascent by default) whose evidence carries
    person:quinlin, with a current proposed reading carrying a
    milestone (facts §4a) and a tension (pencil)."""
    thread = store.create_thread(
        USER, origin="steward_proposal", title=title,
        evidence_refs=(EVENT_REF,),
    )
    store.annotate_evidence_entities(
        USER, thread.id, {("event", "evt-8"): "person:quinlin"}
    )
    if status is not None and status != "nascent":
        kwargs = {}
        if status == "retired":
            kwargs["retirement_reason"] = "completed"
        store.set_thread_status(USER, thread.id, status, **kwargs)
    store.propose_reading(
        USER, thread.id, author="steward",
        reading={"milestones": [MILESTONE], "tensions": [TENSION]},
        evidence_refs=(EVENT_REF,),
    )
    return store.get_thread(USER, thread.id)


def _facts(store, flags=FLAGS_ON):
    return narrative_context_for(
        store, USER, WEAVER_BRANCH_ID,
        attended_entity_refs=("person:quinlin",),
        connection=_perm_conn({USER: flags}),
        aspiration_reader=_no_asp,
        aspiration_permission_check=_no_asp_perm,
    )


def _pencil(store, flags=FLAGS_ON):
    return pencil_context_for(
        store, USER, PENCIL_BRANCH_ID,
        attended_entity_refs=("person:quinlin",),
        connection=_perm_conn({USER: flags}),
    )


# -- (a) nascent material appears, under the provisional label -----------------


def test_a_nascent_reading_material_in_facts_context_provisionally(store):
    thread = _thread(store)
    assert thread.status == "nascent"
    prepared = _facts(store)
    assert prepared.available is True
    # The current reading's material travels, labelled an
    # interpretation as before — and the thread it rides on is
    # labelled provisional.
    assert prepared.reading_contents_included is True
    assert f"milestone: {MILESTONE}" in prepared.block
    assert PROVISIONAL_THREAD_LABEL in prepared.block
    # The thread's own facts line carries the exact provisional form.
    assert (
        f"- {thread.title} [nascent — {PROVISIONAL_THREAD_LABEL}]"
        in prepared.block
    )
    # The reading segment header carries the label too.
    assert f"(thread: {thread.title} — {PROVISIONAL_THREAD_LABEL}):" in (
        prepared.block
    )
    # Nothing presents the nascent thread as standing/established.
    assert f"{thread.title} [active]" not in prepared.block
    assert f"{thread.title} [dormant]" not in prepared.block


def test_a_nascent_reading_material_in_pencil_context_provisionally(
    store, pencil_on
):
    thread = _thread(store)
    prepared = _pencil(store)
    assert prepared.available is True
    assert TENSION in prepared.block
    assert (
        f"- {thread.title} [{PROVISIONAL_THREAD_LABEL}]" in prepared.block
    )


def test_a_nascent_evidence_contents_carry_provisional_label(store):
    thread = _thread(store)
    store.add_evidence(
        USER, thread.id, CLAIM_REF, note="a quoted note on the proposal"
    )
    prepared = _facts(store)
    assert prepared.evidence_contents_included is True
    assert "a quoted note on the proposal" in prepared.block
    evidence_lines = [
        line for line in prepared.block.split("\n")
        if "a quoted note on the proposal" in line
    ]
    assert evidence_lines and PROVISIONAL_THREAD_LABEL in evidence_lines[0]


# -- (b) active rendering unchanged in substance --------------------------------


def test_b_active_thread_rendering_unchanged(store):
    thread = _thread(store, status="active")
    prepared = _facts(store)
    assert prepared.available is True
    assert f"- {thread.title} [active]" in prepared.block
    assert f"milestone: {MILESTONE}" in prepared.block
    # No provisional register anywhere when nothing provisional is
    # served, and the standing framing lines are as before.
    assert "PROVISIONAL" not in prepared.block
    assert prepared.block.startswith(
        "Steward context — ongoing threads relevant to this "
        "conversation. Facts only; interpret them in your own voice, "
        "or set them aside if they don't fit.\nPrepared for Weaver."
    )


def test_b_active_thread_pencil_rendering_unchanged(store, pencil_on):
    thread = _thread(store, status="active")
    prepared = _pencil(store)
    assert prepared.available is True
    assert f"- {thread.title} — tension: {TENSION}" in prepared.block
    assert "PROVISIONAL" not in prepared.block


# -- (c) closed threads contribute nothing ---------------------------------------


@pytest.mark.parametrize("status", ["archived", "retired", "resolved"])
def test_c_closed_threads_contribute_nothing(store, pencil_on, status):
    _thread(store, title=f"{status} story", status=status)
    facts = _facts(store)
    assert facts.available is False
    assert facts.reason == "no_standing_threads"
    assert facts.block is None
    pencil = _pencil(store)
    assert pencil.available is False
    assert pencil.block is None


# -- (d) silence / use never establish --------------------------------------------


def _dump(store, table):
    conn = sqlite3.connect(str(store.db_path))
    try:
        rows = conn.execute(f"SELECT * FROM {table} ORDER BY 1, 2").fetchall()
        return repr(rows).encode()
    finally:
        conn.close()


def test_d_repeated_assembly_writes_no_status_or_verdict(store, pencil_on):
    nascent = _thread(store)
    active = _thread(store, title="An active story", status="active")
    threads_before = _dump(store, "narrative_threads")
    verdicts_before = _dump(store, "steward_review_verdicts")
    for _ in range(3):
        assert _facts(store).available is True
        assert _pencil(store).available is True
    assert _dump(store, "narrative_threads") == threads_before
    assert _dump(store, "steward_review_verdicts") == verdicts_before
    assert store.get_thread(USER, nascent.id).status == "nascent"
    assert store.get_thread(USER, active.id).status == "active"


# -- (e) consent off ⇒ nothing served ----------------------------------------------


@pytest.mark.parametrize("flags", [FLAGS_DERIVATION_OFF, FLAGS_OFF])
def test_e_derivation_consent_off_serves_no_context(store, pencil_on, flags):
    _thread(store)
    _thread(store, title="An active story", status="active")
    facts = _facts(store, flags=flags)
    assert facts.available is False
    assert facts.reason == "consent_closed"
    assert facts.block is None
    assert facts.threads == ()
    pencil = _pencil(store, flags=flags)
    assert pencil.available is False
    assert pencil.reason == "consent_closed"
    assert pencil.block is None

"""Native developmental signal preparation (founder ruling 2026-12-07 §5).

The path under test: native narrative material (readings, verdicts,
held notes) -> the EXISTING governed signal-preparation mechanism
(the canonical TrainingSignal store the import path feeds). Pins,
per the ruling and the brief:

- SOURCE FIDELITY: evidence carried by SourceRef, author attribution
  (a seat's expression is the seat's, never the visitor's),
  corrections carrying the correction relationship, rejections
  prepared as signals ABOUT the rejection, longitudinal trajectory
  (position in the material's history, not just its final state).
- FIVE PROPERTIES INDEPENDENT: authorization != evidential support
  != visitor confirmation != prompt-layer eligibility !=
  weight-training eligibility. Preparation requires only the
  development authorization and confers none of the others.
- CONSENT AS IT EXISTS: the development authorization
  (steward_derivation flag + consent version "permissions-v3"),
  read through the machinery's own reader, fail-closed. Grants
  under permissions-v1/v2 do not unlock preparation, and
  train:self is never required (nor granted) here.
- NO TRAINING, NO PUBLISHING: preparation ends at pending signals.

All fixtures are synthetic records in tmp stores — no real user data.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from local_ai.narrative.refs import SourceRef
from local_ai.narrative.store import NarrativeStore
from local_ai.presence_ingest.native_signals import (
    NativePreparationRefused,
    prepare_native_signals,
)
from local_ai.presence_ingest.store import PresenceStore

USER = "u-native-signals"
FUTURE = (datetime.now(timezone.utc) + timedelta(days=7)).isoformat()


# ---------------------------------------------------------------- fixtures


def _permissions_conn(tmp_path, flags: dict | None, version: str = "permissions-v3"):
    # Unique file per call: a test may prepare under several flag states.
    db = tmp_path / f"ve-{len(list(tmp_path.glob('ve-*.db')))}.db"
    conn = sqlite3.connect(str(db))
    conn.execute(
        "CREATE TABLE user_permissions_settings ("
        "user_id TEXT PRIMARY KEY, consent_given INTEGER, "
        "consent_version TEXT, consent_at TEXT, "
        "permissions_json TEXT, updated_at TEXT)"
    )
    if flags is not None:
        conn.execute(
            "INSERT INTO user_permissions_settings VALUES "
            "(?, 1, ?, NULL, ?, '')",
            (USER, version, json.dumps(flags)),
        )
        conn.commit()
    return conn


def _ref(ref_id: str) -> SourceRef:
    return SourceRef(kind="event", ref_id=ref_id, evidence_kind="quote")


def _thread(store: NarrativeStore, **kwargs):
    kwargs.setdefault("title", "The orchard decision")
    return store.create_thread(
        USER, origin="steward_proposal", evidence_refs=[_ref("evt-1")], **kwargs
    )


def _reading(store: NarrativeStore, thread_id: str, *, author="mentor", tensions=None):
    return store.propose_reading(
        USER,
        thread_id,
        author=author,
        reading={
            "tensions": tensions or ["whether to sell the orchard"],
            "open_questions": [],
            "milestones": [],
            "cast_notes": {},
        },
        evidence_refs=[_ref("evt-1")],
    )


_DEFAULT_FLAGS = object()


def _prepare(tmp_path, narrative, signals, *, flags=_DEFAULT_FLAGS, version="permissions-v3"):
    if flags is _DEFAULT_FLAGS:
        flags = {"steward_derivation": True}
    return prepare_native_signals(
        USER,
        narrative_store=narrative,
        signals_store=signals,
        consent_connection=_permissions_conn(tmp_path, flags, version=version),
    )


@pytest.fixture()
def env(tmp_path):
    narrative = NarrativeStore(tmp_path / "narrative.db")
    signals = PresenceStore(db_path=tmp_path / "signals.db")
    return narrative, signals


# ---------------------------------------------------------------- gates


def test_development_authorization_required(tmp_path, env):
    """Preparation succeeds under the development authorization with
    train:self NEVER granted (no identity store is even consulted),
    and refuses under flag-on+v2, flag-on+v1, and flag-off+v3."""
    narrative, signals = env
    thread = _thread(narrative)
    _reading(narrative, thread.id)
    for version in ("permissions-v2", "permissions-v1"):
        with pytest.raises(NativePreparationRefused):
            _prepare(tmp_path, narrative, signals, version=version)
    with pytest.raises(NativePreparationRefused):
        _prepare(tmp_path, narrative, signals, flags={"steward_derivation": False})
    # Fail-closed means fail-closed: nothing was written.
    assert signals.list_signals(status="pending") == []
    assert signals.count_signals("", status=None) == 0
    # And the authorized state prepares.
    result = _prepare(tmp_path, narrative, signals)
    assert len(result.prepared) == 1


def test_steward_derivation_consent_required(tmp_path, env):
    narrative, signals = env
    thread = _thread(narrative)
    _reading(narrative, thread.id)
    # Flag off, and flag row missing entirely: both refuse, identically.
    for flags in ({"steward_derivation": False}, None):
        with pytest.raises(NativePreparationRefused):
            _prepare(tmp_path, narrative, signals, flags=flags)
    assert signals.count_signals("", status=None) == 0


def test_gates_reported_open_on_success(tmp_path, env):
    narrative, signals = env
    thread = _thread(narrative)
    _reading(narrative, thread.id)
    result = _prepare(tmp_path, narrative, signals)
    assert result.gates == {
        "development_authorization": True,
        "steward_derivation": True,
    }
    assert len(result.prepared) == 1


# ------------------------------------------------------- source fidelity


def test_unestablished_material_prepares_and_establishes_nothing(tmp_path, env):
    """A merely proposed reading is preparable (retention suffices);
    preparing its signal leaves its standing exactly as it was."""
    narrative, signals = env
    thread = _thread(narrative)
    reading = _reading(narrative, thread.id)
    result = _prepare(tmp_path, narrative, signals)
    assert result.prepared == [f"native:reading:{reading.id}:proposed"]
    sig = signals.get_signal(result.prepared[0])
    assert sig.kind == "native_development"
    assert sig.status == "pending"  # preparation is not approval
    assert sig.valence == "observed"
    assert sig.session_id == ""  # session-less first-party signal
    assert sig.actor == USER
    # Establishment gate untouched: the reading is still merely proposed.
    after = narrative.readings_for(USER, thread.id)
    assert [r.status for r in after] == ["proposed"]


def test_evidence_by_reference_and_author_attribution(tmp_path, env):
    narrative, signals = env
    thread = _thread(narrative)
    seat_reading = _reading(narrative, thread.id, author="mentor")
    user_reading = _reading(narrative, thread.id, author="user")
    _prepare(tmp_path, narrative, signals)

    seat_sig = signals.get_signal(f"native:reading:{seat_reading.id}:proposed")
    # Evidence by reference: the thread-evidence row's SourceRef,
    # carried as a ref — the underlying record is not copied in.
    assert seat_sig.context_ref["source_refs"] == [
        {"kind": "event", "ref_id": "evt-1", "evidence_kind": "quote"}
    ]
    assert seat_sig.context_ref["record_ref"] == {
        "store": "narrative",
        "kind": "reading",
        "id": seat_reading.id,
    }
    # A seat's expression is attributed to the seat, never the visitor.
    assert seat_sig.provenance["author"] == "mentor"
    assert seat_sig.provenance["author_role"] == "seat"
    assert seat_sig.provenance["source"] == "native"

    user_sig = signals.get_signal(f"native:reading:{user_reading.id}:proposed")
    assert user_sig.provenance["author_role"] == "visitor"


def test_endorsed_reading_signal(tmp_path, env):
    narrative, signals = env
    thread = _thread(narrative)
    reading = _reading(narrative, thread.id)
    narrative.accept_reading(USER, reading.id)
    verdict = narrative.record_review_verdict(USER, "reading", reading.id, "accepted")
    result = _prepare(tmp_path, narrative, signals)
    endorsed_id = f"native:reading:{reading.id}:verdict:{verdict.id}"
    assert endorsed_id in result.prepared
    sig = signals.get_signal(endorsed_id)
    assert sig.valence == "endorsed"
    assert sig.provenance["developmental_event"] == "reading_endorsed"
    assert sig.context_ref["verdict_id"] == verdict.id
    assert sig.status == "pending"  # even an endorsed reading's SIGNAL is unapproved


def test_rejected_reading_signal_is_about_the_rejection(tmp_path, env):
    narrative, signals = env
    thread = _thread(narrative)
    reading = _reading(narrative, thread.id)
    narrative.reject_reading(USER, reading.id)
    verdict = narrative.record_review_verdict(USER, "reading", reading.id, "rejected")
    result = _prepare(tmp_path, narrative, signals)
    sig = signals.get_signal(f"native:reading:{reading.id}:verdict:{verdict.id}")
    assert sig is not None
    assert sig.valence == "rejected"
    assert sig.provenance["developmental_event"] == "reading_rejected"
    # The signal's subject is the rejection event, and the rejected
    # content rides labelled as standing-less.
    assert "rejected" in sig.summary.lower()
    assert "no standing" in sig.summary.lower()
    assert sig.payload_redacted.startswith("Rejected interpretation (no standing):")
    assert sig.status == "pending"


def test_corrected_reading_signal_carries_the_relationship(tmp_path, env):
    narrative, signals = env
    thread = _thread(narrative)
    prior = _reading(narrative, thread.id, tensions=["sell the orchard now"])
    successor = _reading(narrative, thread.id, tensions=["hold the orchard a year"])
    change = narrative.record_change(
        USER,
        thread.id,
        kind="extended",
        evidence_refs=[_ref("evt-2")],
        prior_reading_id=prior.id,
        new_reading_id=successor.id,
    )
    narrative.supersede_reading(USER, prior.id)
    result = _prepare(tmp_path, narrative, signals)
    sig_id = f"native:reading:{prior.id}:superseded:{change.id}"
    assert sig_id in result.prepared
    sig = signals.get_signal(sig_id)
    assert sig.valence == "corrected"
    assert sig.layer == "guidance"
    diff = json.loads(sig.correction_diff)
    assert diff["prior_reading_id"] == prior.id
    assert diff["successor_reading_id"] == successor.id
    assert diff["change_id"] == change.id
    assert sig.context_ref["successor_reading_id"] == successor.id
    # Signal lineage: the correction supersedes the corrected
    # reading's own proposed signal.
    assert sig.supersedes == f"native:reading:{prior.id}:proposed"


def test_note_dispositions(tmp_path, env):
    narrative, signals = env
    thread = _thread(narrative)
    kept = narrative.add_held_note(
        USER,
        thread.id,
        conversation_id="convo-1",
        archetype_id="champion",
        kind="recognition",
        statement="The visitor keeps circling the orchard.",
        cited_message_id="m-1",
        evidence_ref=_ref("evt-1"),
        author="champion",
        expires_at=FUTURE,
    )
    kept_verdict = narrative.record_review_verdict(USER, "note", kept["id"], "accepted")
    narrative.set_held_note_status(USER, kept["id"], "kept")

    dismissed = narrative.add_held_note(
        USER,
        thread.id,
        conversation_id="convo-1",
        archetype_id="champion",
        kind="objection",
        statement="That framing is wrong.",
        cited_message_id="m-2",
        evidence_ref=_ref("evt-1"),
        author="champion",
        expires_at=FUTURE,
    )
    dismissed_verdict = narrative.record_review_verdict(
        USER, "note", dismissed["id"], "rejected"
    )
    narrative.set_held_note_status(USER, dismissed["id"], "dismissed")

    _prepare(tmp_path, narrative, signals)

    kept_sig = signals.get_signal(f"native:note:{kept['id']}:verdict:{kept_verdict.id}")
    assert kept_sig is not None
    # Modality: keeping a note is NOT endorsing its interpretation.
    assert kept_sig.valence == "observed"
    assert kept_sig.provenance["developmental_event"] == "note_kept"
    # The note's evidence + conversation turn travel by reference.
    assert kept_sig.context_ref["source_refs"] == [
        {"kind": "event", "ref_id": "evt-1", "evidence_kind": "entity_ref"}
    ]
    assert kept_sig.context_ref["conversation_ref"]["message_id"] == "m-1"

    dismissed_sig = signals.get_signal(
        f"native:note:{dismissed['id']}:verdict:{dismissed_verdict.id}"
    )
    assert dismissed_sig is not None
    assert dismissed_sig.valence == "rejected"
    assert dismissed_sig.provenance["developmental_event"] == "note_dismissed"
    assert dismissed_sig.payload_redacted.startswith(
        "Dismissed note (interpretation withdrawn):"
    )


def test_corrected_note_signal_names_its_successor(tmp_path, env):
    narrative, signals = env
    thread = _thread(narrative)
    original = narrative.add_held_note(
        USER,
        thread.id,
        conversation_id="convo-1",
        archetype_id="champion",
        kind="objection",
        statement="The deadline is Friday.",
        cited_message_id="m-9",
        evidence_ref=_ref("evt-1"),
        author="champion",
        expires_at=FUTURE,
    )
    successor = narrative.correct_held_note(
        USER,
        original["id"],
        corrected_statement="The deadline is Monday.",
        expires_at=FUTURE,
    )
    corrected_verdict = narrative.record_review_verdict(
        USER, "note", original["id"], "corrected"
    )
    _prepare(tmp_path, narrative, signals)
    sig = signals.get_signal(
        f"native:note:{original['id']}:verdict:{corrected_verdict.id}"
    )
    assert sig is not None
    assert sig.valence == "corrected"
    assert sig.context_ref["successor_note_id"] == successor["id"]
    diff = json.loads(sig.correction_diff)
    assert diff["prior_statement"] == "The deadline is Friday."
    assert diff["corrected_statement"] == "The deadline is Monday."
    assert sig.supersedes == f"native:note:{original['id']}:noted"


def test_trajectory_position_is_recorded(tmp_path, env):
    narrative, signals = env
    thread = _thread(narrative)
    first = _reading(narrative, thread.id, tensions=["first reading"])
    second = _reading(narrative, thread.id, tensions=["second reading"])
    note = narrative.add_held_note(
        USER,
        thread.id,
        conversation_id="convo-1",
        archetype_id="champion",
        kind="recognition",
        statement="A later note.",
        cited_message_id="m-3",
        evidence_ref=_ref("evt-1"),
        author="champion",
        expires_at=FUTURE,
    )
    _prepare(tmp_path, narrative, signals)
    first_sig = signals.get_signal(f"native:reading:{first.id}:proposed")
    note_sig = signals.get_signal(f"native:note:{note['id']}:noted")
    traj_first = first_sig.context_ref["trajectory"]
    traj_note = note_sig.context_ref["trajectory"]
    # The thread's history holds all three records; each signal knows
    # its own position in that history, not just the final state.
    assert traj_first["event_total"] == 3
    assert traj_note["event_total"] == 3
    assert traj_first["event_index"] < traj_note["event_index"]
    assert traj_first["thread_created_at"] == thread.created_at


def test_zone_comes_from_the_threads_own_placement(tmp_path, env):
    narrative, signals = env
    weighted = _thread(
        narrative, title="Weighted", strand_weights={"people": 0.7, "self": 0.2}
    )
    plain = _thread(narrative, title="Plain")
    r1 = _reading(narrative, weighted.id)
    r2 = _reading(narrative, plain.id)
    _prepare(tmp_path, narrative, signals)
    assert signals.get_signal(f"native:reading:{r1.id}:proposed").zone == "people"
    assert signals.get_signal(f"native:reading:{r2.id}:proposed").zone == "general"


# ------------------------------------------- independence of the gates


def test_preparation_touches_nothing_downstream(tmp_path, env):
    """Prompt-layer development and training eligibility are separate
    determinations: after preparation, the approved set (the seed
    mechanism's only input) is still empty, no signal carries any
    eligibility mark, and the narrative record is byte-identical in
    status."""
    narrative, signals = env
    thread = _thread(narrative)
    reading = _reading(narrative, thread.id)
    narrative.accept_reading(USER, reading.id)
    before = [(r.id, r.status) for r in narrative.readings_for(USER, thread.id)]

    _prepare(tmp_path, narrative, signals)

    after = [(r.id, r.status) for r in narrative.readings_for(USER, thread.id)]
    assert before == after  # preparation changed no narrative state
    assert signals.list_signals(status="approved") == []  # nothing confirmed
    for sig in signals.list_signals(status="pending"):
        assert sig.kind == "native_development"
        # No training-eligibility determination is made or marked.
        assert "training" not in sig.provenance
        assert "eligible" not in sig.provenance
        assert sig.provenance["gates"] == {
            "development_authorization": True,
            "steward_derivation": True,
        }


def test_repreparation_never_rewrites_a_reviewed_signal(tmp_path, env):
    narrative, signals = env
    thread = _thread(narrative)
    reading = _reading(narrative, thread.id)
    first = _prepare(tmp_path, narrative, signals)
    assert len(first.prepared) == 1

    # The visitor approves the prepared signal through the canonical
    # review primitive — their act, not preparation's.
    assert signals.review_signals(first.prepared, approve=True) == 1
    approved_before = signals.get_signal(first.prepared[0])
    assert approved_before.status == "approved"

    second = _prepare(tmp_path, narrative, signals)
    assert second.prepared == []
    assert second.already_prepared == 1
    approved_after = signals.get_signal(first.prepared[0])
    # Append-only discipline: the reviewed row is exactly as reviewed.
    assert approved_after.status == "approved"
    assert approved_after.summary == approved_before.summary
    assert approved_after.provenance == approved_before.provenance


# ---------------------------------------------------------------- route


def _route_client(tmp_path, monkeypatch, *, dev_ok=True):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    import api.routes.personality_routes as personality_routes
    import local_ai.presence_ingest.native_signals as native_mod
    from api.routes.auth_routes import get_current_user

    narrative = NarrativeStore(tmp_path / "narrative.db")
    signals = PresenceStore(db_path=tmp_path / "signals.db")

    monkeypatch.setattr(
        native_mod,
        "development_authorization_allowed",
        lambda uid, connection=None: dev_ok,
    )
    monkeypatch.setattr(native_mod, "NarrativeStore", lambda: narrative)
    monkeypatch.setattr(native_mod, "PresenceStore", lambda: signals)

    app = FastAPI()
    app.include_router(personality_routes.router)
    app.dependency_overrides[get_current_user] = lambda: {"id": USER}
    return TestClient(app, raise_server_exceptions=False), narrative, signals


def test_route_prepares_pending_signals(tmp_path, monkeypatch):
    client, narrative, signals = _route_client(tmp_path, monkeypatch)
    thread = _thread(narrative)
    reading = _reading(narrative, thread.id)
    resp = client.post("/personality/native-signals/prepare")
    assert resp.status_code == 200
    body = resp.json()
    assert body["prepared"] == 1
    assert body["signal_ids"] == [f"native:reading:{reading.id}:proposed"]
    assert body["gates"] == {
        "development_authorization": True,
        "steward_derivation": True,
    }
    sig = signals.get_signal(body["signal_ids"][0])
    assert sig is not None and sig.status == "pending"


def test_route_refuses_closed_gates(tmp_path, monkeypatch):
    client, narrative, signals = _route_client(tmp_path, monkeypatch, dev_ok=False)
    thread = _thread(narrative)
    _reading(narrative, thread.id)
    resp = client.post("/personality/native-signals/prepare")
    assert resp.status_code == 403
    assert resp.json()["detail"] == (
        "Native signal preparation needs your development "
        "authorization — grant it in Settings → Data permissions."
    )
    assert signals.count_signals("", status=None) == 0

    client2, narrative2, signals2 = _route_client(
        tmp_path, monkeypatch, dev_ok=False
    )
    thread2 = _thread(narrative2)
    _reading(narrative2, thread2.id)
    resp2 = client2.post("/personality/native-signals/prepare")
    assert resp2.status_code == 403
    assert signals2.count_signals("", status=None) == 0

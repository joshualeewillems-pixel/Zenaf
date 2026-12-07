"""Takeout store-side exports — Governance Completion Plan Step 1.

Each store that joins the erasure enumeration serves its own
takeout section through ``export_user_material(user_id)`` (the
developmental store's landed shape): every record family in the
store's erasure enumeration, in the store's shaped form, scoped
to the owner only. These tests pin, per store:

- export completeness against the erasure enumeration (a family
  in the enumeration but missing from the export fails);
- owner scoping (a second user's material never appears);
- the empty store's stable empty shape;
- the resolver discipline: on a missing database path nothing is
  constructed and no database file is created (the pattern of
  erasure.py's ``_resolve_*_store`` helpers — provenance uses the
  real helper).

Hermetic: every store is a temp file; no service wiring is
touched (the integration phase composes these sections into
build_takeout later).
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest

from local_ai.fellowship.observations import ObservationStore
from local_ai.identity.erasure import _resolve_provenance_store
from local_ai.narrative.store import (
    _ERASURE_THREAD_KEYED_TABLES,
    _ERASURE_USER_TABLES,
    NARRATIVE_EXPORT_TABLES,
    NarrativeStore,
)
from local_ai.narrative.refs import SourceRef
from local_ai.presence_ingest.schema import (
    ContributionClaim,
    ImportSession,
    PresenceEvent,
)
from local_ai.presence_ingest.store import PresenceStore
from local_ai.provenance.store import ProvenanceStore

USER = "export-owner"
OTHER = "export-other"
TS = "2026-01-01T00:00:00+00:00"


def _resolve_or_none(path, factory):
    """The erasure.py resolver discipline, replicated for the
    stores that have no resolver helper of their own: a missing
    file means an empty store — resolve to None WITHOUT
    constructing (construction creates the file)."""
    if not path.exists():
        return None
    return factory(path)


# ---------------------------------------------------------------------
# Narrative
# ---------------------------------------------------------------------


def _sql(store, statement, params=()):
    with store._lock:
        store._conn.execute(statement, params)
        store._conn.commit()


def _seed_narrative(store: NarrativeStore, user: str, tag: str):
    """One row in EVERY narrative erasure family for `user`.

    Threads/evidence/readings go through the store's write API;
    the remaining families are inserted directly, mirroring
    test_steward_d2_erasure.py's seeding of the same families.
    Returns the user's thread id.
    """
    ref = SourceRef(kind="event", ref_id=f"evt-{tag}", evidence_kind="entity_ref")
    thread = store.create_thread(
        user, title=f"{tag} thread", evidence_refs=[ref]
    )
    store.propose_reading(
        user,
        thread.id,
        author="steward",
        reading={"summary": f"{tag} reading"},
        evidence_refs=[ref],
    )
    t = thread.id
    rows = [
        ("INSERT INTO thread_changes (id, thread_id, kind, evidence_refs_json, status, created_at) VALUES (?, ?, 'reinterpreted', '[]', 'proposed', ?)", (f"chg-{tag}", t, TS)),
        ("INSERT INTO lens_fittings (id, thread_id, lens_id, status, evidence_refs_json, proposed_by, created_at) VALUES (?, ?, 'lens-a', 'proposed', '[]', 'steward', ?)", (f"lf-{tag}", t, TS)),
        ("INSERT INTO thread_links (id, user_id, parent_thread_id, child_thread_id, relation, created_at) VALUES (?, ?, ?, ?, 'grew_from', ?)", (f"lnk-{tag}", user, t, t, TS)),
        ("INSERT INTO involvement_measures (id, user_id, subject_kind, subject_id, created_at, updated_at) VALUES (?, ?, 'thread', ?, ?, ?)", (f"im-{tag}", user, t, TS, TS)),
        ("INSERT INTO steward_dismissals (id, user_id, kind, signature, created_at) VALUES (?, ?, 'thread', ?, ?)", (f"dis-{tag}", user, f"sig-{tag}", TS)),
        ("INSERT INTO steward_deferred_prose (id, user_id, thread_id, kind, evidence_signature, evidence_refs_json, evidence_texts_json, created_at, status) VALUES (?, ?, ?, 'birth', 'sig', '[]', '{}', ?, 'pending')", (f"def-{tag}", user, t, TS)),
        ("INSERT INTO steward_observables (id, user_id, thread_id, kind, signal_key, evidence_refs_json, detail_json, first_seen_at, last_seen_at, created_at) VALUES (?, ?, ?, 'thread_dormant', 'k1', '[]', '{}', ?, ?, ?)", (f"obs-{tag}", user, t, TS, TS, TS)),
        ("INSERT INTO steward_signal_states (user_id, signal_kind, signal_id, delivery_status, updated_at) VALUES (?, 'thread_dormant', ?, 'pending', ?)", (user, f"k-{tag}", TS)),
        ("INSERT INTO steward_relevance_assessments (id, user_id, branch_id, thread_id, evidence_refs_json, relevant, reasons_json, inputs_json, created_at) VALUES (?, ?, 'b1', ?, '[]', 1, '[]', '{}', ?)", (f"as-{tag}", user, t, TS)),
        ("INSERT INTO steward_discrepancy_flags (id, user_id, assessment_id, branch_id, objection, evidence_refs_json, status, created_at) VALUES (?, ?, ?, 'b1', 'obj', '[]', 'open', ?)", (f"fl-{tag}", user, f"as-{tag}", TS)),
        ("INSERT INTO steward_review_verdicts (id, user_id, item_kind, item_id, verdict, created_at) VALUES (?, ?, 'thread', ?, 'keep', ?)", (f"vd-{tag}", user, t, TS)),
        ("INSERT INTO steward_correspondences (id, user_id, thread_ids_json, evidence_refs_json, status, created_at) VALUES (?, ?, '[]', '[]', 'proposed', ?)", (f"co-{tag}", user, TS)),
        ("INSERT INTO steward_correspondence_responses (id, correspondence_id, user_id, branch_id, response, created_at) VALUES (?, ?, ?, 'b1', 'resp', ?)", (f"cr-{tag}", f"co-{tag}", user, TS)),
        ("INSERT INTO steward_oversight_proposals (id, user_id, thread_id, kind, reason, status, created_at) VALUES (?, ?, ?, 'merge', 'r', 'proposed', ?)", (f"ov-{tag}", user, t, TS)),
        ("INSERT INTO steward_reading_reconsiderations (id, user_id, reading_id, thread_id, reason, status, created_at) VALUES (?, ?, 'rdg-x', ?, 'r', 'open', ?)", (f"rc-{tag}", user, t, TS)),
        ("INSERT INTO steward_artifacts (id, user_id, thread_id, title, created_at, updated_at) VALUES (?, ?, ?, 'art', ?, ?)", (f"ar-{tag}", user, t, TS, TS)),
        ("INSERT INTO steward_artifact_versions (id, artifact_id, user_id, version_no, content_json, created_at) VALUES (?, ?, ?, 1, '{}', ?)", (f"av-{tag}", f"ar-{tag}", user, TS)),
        ("INSERT INTO steward_candidate_mentions (id, user_id, surface_form, normalized_form, status, ask_state, mention_count, first_seen_at, last_seen_at, promoted_person_ref, promotion_intent_json, user_label, created_at, updated_at) VALUES (?, ?, 'Ana Ruiz', 'ana ruiz', 'candidate', 'not_asked', 1, ?, ?, NULL, '{}', NULL, ?, ?)", (f"cand-{tag}", user, TS, TS, TS, TS)),
        ("INSERT INTO steward_candidate_sightings (id, user_id, ref_kind, ref_id, normalized_form, surface_form, conversation_id, seen_at, created_at) VALUES (?, ?, 'event', ?, 'ana ruiz', 'Ana Ruiz', 'conv-1', ?, ?)", (f"sgt-{tag}", user, f"evt-{tag}", TS, TS)),
        ("INSERT INTO steward_candidate_membership (id, user_id, sighting_id, candidate_id, assigned_by, act_id, created_at, superseded_at) VALUES (?, ?, ?, ?, 'capture', NULL, ?, NULL)", (f"mem-{tag}", user, f"sgt-{tag}", f"cand-{tag}", TS)),
        ("INSERT INTO steward_candidate_acts (id, user_id, kind, detail_json, created_at) VALUES (?, ?, 'alias', '{}', ?)", (f"act-{tag}", user, TS)),
        ("INSERT INTO encounter_scopes (thread_id, user_id, conversation_id, archetype_id, state, span_start_message_id, span_end_message_id, opened_at, closed_at) VALUES (?, ?, 'conv-1', 'rumi', 'open', 'm-1', NULL, ?, NULL)", (t, user, TS)),
        ("INSERT INTO encounter_synopses (id, user_id, encounter_kind, encounter_key, created_at) VALUES (?, ?, 'talk', ?, ?)", (f"syn-{tag}", user, t, TS)),
        ("INSERT INTO steward_generation_abstentions (id, user_id, outlet, condition_key, evidence_signature, context_digest, instruction_version, capability, outcome, abstentions, validation_failures, first_recorded_at, last_recorded_at) VALUES (?, ?, 'progression', ?, 'sig', 'ctx', 'v1', 'cap', 'abstention', 1, 0, ?, ?)", (f"gab-{tag}", user, f"key-{tag}", TS, TS)),
    ]
    for statement, params in rows:
        _sql(store, statement, params)
    future = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    store.add_held_note(
        user,
        t,
        conversation_id="conv-1",
        archetype_id="rumi",
        kind="recognition",
        statement=f"{tag} held note",
        author="rumi",
        expires_at=future,
    )
    return t


@pytest.fixture()
def narrative(tmp_path):
    store = NarrativeStore(tmp_path / "narrative.db")
    yield store
    store.close()


def test_narrative_export_covers_erasure_enumeration(narrative):
    """The export's family set IS the erasure enumeration: any
    family in the enumeration missing from the export fails here,
    and every family's export count matches the independent
    erasure recount (so the parity is not vacuous — the seed puts
    at least one row in every family)."""
    _seed_narrative(narrative, USER, "own")
    export = narrative.export_user_material(USER)
    enumeration = (
        {"narrative_threads"}
        | set(_ERASURE_THREAD_KEYED_TABLES)
        | set(_ERASURE_USER_TABLES)
    )
    assert set(export) == enumeration
    assert set(export) == set(NARRATIVE_EXPORT_TABLES)
    recount = narrative.erasure_recount(USER)
    for family in enumeration:
        assert recount[family] >= 1, family
        assert len(export[family]) == recount[family], family


def test_narrative_export_is_owner_scoped(narrative):
    own_thread = _seed_narrative(narrative, USER, "own")
    other_thread = _seed_narrative(narrative, OTHER, "oth")
    export = narrative.export_user_material(USER)
    blob = json.dumps(export)
    assert own_thread in blob
    assert other_thread not in blob
    assert "oth" not in blob  # the other user's seeded ids/titles
    other_export = narrative.export_user_material(OTHER)
    assert [r["id"] for r in other_export["narrative_threads"]] == [
        other_thread
    ]
    assert own_thread not in json.dumps(other_export)


def test_narrative_export_shaped_form(narrative):
    _seed_narrative(narrative, USER, "own")
    export = narrative.export_user_material(USER)
    thread = export["narrative_threads"][0]
    # *_json columns are parsed and renamed to the bare field name.
    assert thread["strand_weights"] == {}
    assert "strand_weights_json" not in thread
    reading = export["thread_readings"][0]
    assert reading["reading"]["summary"] == "own reading"
    # Evidence refs resolve to the thread's attached evidence rows.
    assert len(reading["evidence_refs"]) == 1
    assert reading["evidence_refs"][0].startswith("tev-")


def test_narrative_export_empty_store_stable_shape(tmp_path):
    store = NarrativeStore(tmp_path / "empty.db")
    try:
        export = store.export_user_material(USER)
    finally:
        store.close()
    assert export == {family: [] for family in NARRATIVE_EXPORT_TABLES}


def test_narrative_export_missing_path_creates_no_database(tmp_path):
    path = tmp_path / "missing" / "narrative.db"
    store = _resolve_or_none(path, NarrativeStore)
    assert store is None  # empty store: the stable empty shape applies
    assert not path.exists()


# ---------------------------------------------------------------------
# Fellowship observations
# ---------------------------------------------------------------------


@pytest.fixture()
def observations(tmp_path):
    store = ObservationStore(tmp_path / "observations.db")
    yield store
    store.close()


def _add_obs(store, user, tag):
    return store.add(
        user_id=user,
        seat="rumi",
        event_ref=f"evt-{tag}",
        event_kind="message",
        evidence=f"entity:event-{tag}",
        evidence_kind="entity_ref",
        interpretation=f"{tag} interpretation",
        derivation={"source": tag},
    )


def test_observations_export_complete_and_owner_scoped(observations):
    first = _add_obs(observations, USER, "one")
    second = _add_obs(observations, USER, "two")
    other = _add_obs(observations, OTHER, "other")
    export = observations.export_user_material(USER)
    # The store's erasure enumeration is this one family
    # (delete_for_user / count_for_user cover observations alone).
    assert set(export) == {"observations"}
    assert len(export["observations"]) == observations.count_for_user(USER)
    assert [o["id"] for o in export["observations"]] == [first.id, second.id]
    # Shaped form: derivation parsed, the record's own fields.
    assert export["observations"][0]["derivation"] == {"source": "one"}
    assert export["observations"][0]["interpretation"] == "one interpretation"
    assert other.id not in json.dumps(export)


def test_observations_export_empty_store_stable_shape(tmp_path):
    store = ObservationStore(tmp_path / "empty.db")
    try:
        assert store.export_user_material(USER) == {"observations": []}
    finally:
        store.close()


def test_observations_export_missing_path_creates_no_database(tmp_path):
    path = tmp_path / "missing" / "observations.db"
    assert _resolve_or_none(path, ObservationStore) is None
    assert not path.exists()


# ---------------------------------------------------------------------
# Provenance
# ---------------------------------------------------------------------


@pytest.fixture()
def provenance(tmp_path):
    store = ProvenanceStore(tmp_path / "provenance.db")
    yield store
    store.close()


def _art(store, creator, custodian, **kw):
    return store.create_artifact(
        creator_user_id=creator, custodian_user_id=custodian, **kw
    )


def test_provenance_export_determinate_rows_shaped(provenance):
    a = _art(provenance, USER, USER, title="alpha")
    b = _art(provenance, USER, USER, title="beta")
    provenance.add_link(b["artifact_id"], a["artifact_id"])
    provenance.log_event(a["artifact_id"], "saved", actor_user_id=OTHER)
    provenance.log_event(b["artifact_id"], "viewed", actor_user_id=USER)
    dispute = provenance.file_dispute(
        a["artifact_id"], OTHER, evidence="mine"
    )
    provenance.bump_reputation(USER, "false_claims")
    provenance.bump_reputation(OTHER, "frivolous_challenges")

    export = provenance.export_user_material(USER)
    assert {r["artifact_id"] for r in export["artifacts"]} == {
        a["artifact_id"],
        b["artifact_id"],
    }
    # Shaped artifact form: cast parsed, manifest as presence flag.
    alpha = next(
        r for r in export["artifacts"] if r["artifact_id"] == a["artifact_id"]
    )
    assert alpha["title"] == "alpha"
    assert alpha["archetype_cast"] == []
    assert alpha["has_c2pa_manifest"] is False
    assert len(export["links"]) == 1
    assert export["links"][0]["child_id"] == b["artifact_id"]
    assert {e["type"] for e in export["events"]} == {"saved", "viewed"}
    assert [d["dispute_id"] for d in export["disputes"]] == [
        dispute["dispute_id"]
    ]
    assert export["reputation"] == [
        {"user_id": USER, "false_claims": 1, "frivolous_challenges": 0}
    ]
    assert export["held_counts"] == {
        "artifacts": 0,
        "disputes": 0,
        "events": 0,
        "links": 0,
    }


def test_provenance_export_held_rows_are_counts_only(provenance):
    """The pin: a held row (A3/A4 artifact, P2 dispute, and the
    events/links that are part of the held record) contributes a
    COUNT and nothing else — no content, no identifiers of the
    other party anywhere in the export."""
    own = _art(provenance, USER, USER, title="own work")
    held = _art(
        provenance, USER, OTHER, title="jointly held secret title"
    )
    theirs = _art(provenance, OTHER, OTHER, title="their work")
    provenance.log_event(held["artifact_id"], "saved", actor_user_id=USER)
    provenance.add_link(held["artifact_id"], own["artifact_id"])
    p2 = provenance.file_dispute(
        theirs["artifact_id"], USER, evidence="the owner's own claim words"
    )
    # A determinate artifact pointing at the held one: the pointer
    # is withheld in the export, for the same reason.
    derived = _art(
        provenance, USER, USER, title="derived",
        variation_of=held["artifact_id"],
    )

    export = provenance.export_user_material(USER)
    assert export["held_counts"] == {
        "artifacts": 1,
        "disputes": 1,
        "events": 1,
        "links": 1,
    }
    blob = json.dumps(export)
    assert held["artifact_id"] not in blob
    assert "jointly held secret title" not in blob
    assert theirs["artifact_id"] not in blob
    assert p2["dispute_id"] not in blob
    assert "the owner's own claim words" not in blob
    # The determinate side still exports, pointer withheld.
    assert {r["artifact_id"] for r in export["artifacts"]} == {
        own["artifact_id"],
        derived["artifact_id"],
    }
    derived_row = next(
        r
        for r in export["artifacts"]
        if r["artifact_id"] == derived["artifact_id"]
    )
    assert derived_row["variation_of"] is None
    assert export["links"] == []
    assert export["disputes"] == []
    assert export["events"] == []


def test_provenance_export_empty_store_stable_shape(tmp_path):
    store = ProvenanceStore(tmp_path / "empty.db")
    try:
        assert store.export_user_material(USER) == {
            "artifacts": [],
            "links": [],
            "events": [],
            "disputes": [],
            "reputation": [],
            "held_counts": {
                "artifacts": 0,
                "disputes": 0,
                "events": 0,
                "links": 0,
            },
        }
    finally:
        store.close()


def test_provenance_export_missing_path_creates_no_database(tmp_path):
    path = tmp_path / "missing" / "provenance.db"
    assert _resolve_provenance_store(provenance_db_path=path) is None
    assert not path.exists()


# ---------------------------------------------------------------------
# Presence ingest
# ---------------------------------------------------------------------


@pytest.fixture()
def presence(tmp_path):
    store = PresenceStore(tmp_path / "signals.db")
    yield store
    store.close()


def _seed_presence(store: PresenceStore):
    store.create_session(
        ImportSession(session_id="imp-1", source="chatgpt", file_name="c.json")
    )
    store.save_events(
        "imp-1",
        [
            PresenceEvent(
                event_id="e1", source="chatgpt", actor="user",
                kind="message", text="first redacted text",
            ),
            PresenceEvent(
                event_id="e2", source="chatgpt", actor="assistant",
                kind="message", text="second redacted text",
            ),
        ],
    )
    store.save_claim(
        ContributionClaim(
            claim_id="clm-1",
            session_id="imp-1",
            event_ids=["e1"],
            work_title="Midnight Run",
            role="guitar",
            parts="lead guitar, verses",
        )
    )


def test_presence_export_events_and_claims_shaped(presence):
    _seed_presence(presence)
    export = presence.export_user_material(USER)
    # Only the two families this export adds: signals and sessions
    # already reach takeout through service-level calls.
    assert set(export) == {"presence_events", "contribution_claims"}
    assert [e["event_id"] for e in export["presence_events"]] == ["e1", "e2"]
    first = export["presence_events"][0]
    assert first["text"] == "first redacted text"
    assert first["session_id"] == "imp-1"
    assert len(export["contribution_claims"]) == 1
    claim = export["contribution_claims"][0]
    assert claim["work_title"] == "Midnight Run"
    assert claim["role"] == "guitar"
    assert claim["event_ids"] == ["e1"]


def test_presence_export_follows_the_census_ownership_rule(presence):
    """The presence store is not user-keyed: the erasure census
    treats the whole store as the installation owner's imported
    material (total-wipe disposition). The export applies the
    same rule — user_id is the shared interface parameter, not a
    filter — so the export is identical whatever id names the
    owner."""
    _seed_presence(presence)
    assert presence.export_user_material(USER) == presence.export_user_material(
        OTHER
    )


def test_presence_export_empty_store_stable_shape(tmp_path):
    store = PresenceStore(tmp_path / "empty.db")
    try:
        assert store.export_user_material(USER) == {
            "presence_events": [],
            "contribution_claims": [],
        }
    finally:
        store.close()


def test_presence_export_missing_path_creates_no_database(tmp_path):
    path = tmp_path / "missing" / "signals.db"
    assert _resolve_or_none(path, PresenceStore) is None
    assert not path.exists()
    # WAL sidecars are part of the same discipline: none appear.
    assert not (tmp_path / "missing").exists()

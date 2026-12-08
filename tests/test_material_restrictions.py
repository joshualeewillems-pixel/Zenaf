"""Material-carried confidentiality restrictions (bounded C3+C4).

Founder principle (2026-12-07 21:15 PT): "Confidentiality
restrictions follow the material, not merely the interface or
capability through which it enters." Bounded direction accepted
21:38 PT; examination: restrictions-follow-material-examination-
2026-12-07.md (drop points D1–D5).

Pins:

- STATE: a closed vocabulary of independently composable
  constraints on the records that originate material; unknown
  provenance is a distinct state from established-unrestricted,
  and silence is never clearance for external inference.
- INHERITANCE: derivations (readings, changes, synopses, signals,
  summaries) inherit the union of their cited sources' states;
  summarization/interpretation/compression never declassify; the
  only relaxation path is an authorized privacy transformation,
  distinguished in the record by its ``via`` provenance.
- ENTRY (D1): a turn held under privacy_mode=local_only lands its
  restriction on the encounter scope, the evidence, the notes, and
  the readings the capture writes.
- READERS: the execution-policy funnel (tighten-only composition;
  a later request's looser preferences never relax material), the
  preparation gates (no_training excludes regardless of the user's
  general development authorization), and context preparation
  (destination-eligible composition).
- REGRESSION: unrestricted material and no-material calls resolve
  exactly as before the carrier existed.

All fixtures are synthetic records in tmp stores.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from local_ai.execution_policy.privacy_apply import (
    ExecutionPolicyBlocked,
    PrivacyPolicyInput,
    privacy_mode_to_partial,
    tighten_privacy_input,
)
from local_ai.execution_policy.resolve import resolve_execution_policy_for_action
from local_ai.execution_policy.types import ActionRoutingContext, PolicyConfig
from local_ai.narrative.context import WEAVER_BRANCH_ID, narrative_context_for
from local_ai.narrative.noting import NotingCaptureWriter
from local_ai.narrative.refs import SourceRef
from local_ai.narrative.store import NarrativeStore
from local_ai.policy.material_restrictions import (
    LOCAL_ONLY,
    NO_EXTERNAL,
    NO_TRAINING,
    RestrictionState,
    after_authorized_transformation,
    inherit,
    merge_attestation,
    privacy_input_for_material,
    restrictions_for_privacy_mode,
)
from local_ai.presence_ingest.native_signals import prepare_native_signals
from local_ai.presence_ingest.schema import ImportSession, PresenceEvent
from local_ai.presence_ingest.service import run_distill
from local_ai.presence_ingest.store import PresenceStore

USER = "u-material-restrictions"
FUTURE = (datetime.now(timezone.utc) + timedelta(days=7)).isoformat()

LOCAL_STATE = RestrictionState.established({LOCAL_ONLY, NO_EXTERNAL})
NO_TRAIN_STATE = RestrictionState.established({NO_TRAINING})


def _ref(ref_id: str, state: RestrictionState | None = None) -> SourceRef:
    return SourceRef(
        kind="event", ref_id=ref_id, evidence_kind="quote", restrictions=state
    )


@pytest.fixture()
def store(tmp_path):
    return NarrativeStore(tmp_path / "narrative.db")


# ------------------------------------------------------------------ state


def test_unknown_is_not_unrestricted():
    unknown = RestrictionState.parse(None)
    assert unknown.provenance == "unknown"
    assert unknown != RestrictionState.unrestricted()
    # Silence is not clearance; established-unrestricted is.
    assert not unknown.affirmatively_cleared_for_external
    assert RestrictionState.unrestricted().affirmatively_cleared_for_external
    # Malformed stored values read as unknown, never as unrestricted.
    assert RestrictionState.parse("{not json").provenance == "unknown"
    assert RestrictionState.parse('{"provenance": "bogus"}').provenance == "unknown"


def test_state_round_trip_and_composable_vocabulary():
    state = RestrictionState.established({LOCAL_ONLY, NO_TRAINING})
    parsed = RestrictionState.parse(state.serialize())
    assert parsed == state
    # The constraints are independent members of a set, not a label:
    # local_only without no_training, and vice versa, both exist.
    assert RestrictionState.established({LOCAL_ONLY}).blocks_external
    assert not RestrictionState.established({LOCAL_ONLY}).blocks_training
    assert RestrictionState.established({NO_TRAINING}).blocks_training
    assert not RestrictionState.established({NO_TRAINING}).blocks_external
    with pytest.raises(ValueError):
        RestrictionState.established({"not_a_constraint"})


def test_inherit_unions_and_tracks_provenance():
    mixed = inherit([LOCAL_STATE, RestrictionState.unrestricted()])
    assert mixed.constraints == LOCAL_STATE.constraints
    assert mixed.provenance == "established"
    # One unknown source: known constraints still bind, provenance partial.
    partial = inherit([LOCAL_STATE, RestrictionState.unknown()])
    assert partial.constraints == LOCAL_STATE.constraints
    assert partial.provenance == "partial"
    assert not partial.affirmatively_cleared_for_external
    assert inherit([RestrictionState.unknown()]).provenance == "unknown"
    assert inherit([]).provenance == "unknown"
    # Inheritance is an ordinary derivation: it never carries a via.
    assert inherit([LOCAL_STATE]).via is None


def test_merge_attestation_tightens_only():
    merged = merge_attestation(RestrictionState.unknown(), LOCAL_STATE)
    assert merged == LOCAL_STATE
    # A permissive later attestation never removes a restriction.
    merged = merge_attestation(LOCAL_STATE, RestrictionState.unrestricted())
    assert merged.constraints == LOCAL_STATE.constraints
    assert merged.provenance == "established"


def test_transformation_discharge_is_distinguished():
    washed = after_authorized_transformation(
        LOCAL_STATE,
        operation="identity_washing",
        discharged={LOCAL_ONLY, NO_EXTERNAL},
    )
    assert washed.constraints == frozenset()
    assert washed.provenance == "established"
    assert washed.via == "washing:identity_washing"
    # A constraint the transformation does not speak to survives it.
    kept = after_authorized_transformation(
        RestrictionState.established({LOCAL_ONLY, NO_TRAINING}),
        operation="identity_washing",
        discharged={LOCAL_ONLY},
    )
    assert kept.constraints == frozenset({NO_TRAINING})


def test_privacy_mode_attestations():
    assert restrictions_for_privacy_mode("local_only") == LOCAL_STATE
    assert restrictions_for_privacy_mode("normal") == RestrictionState.unrestricted()
    # Routing-only modes attest no material constraint.
    assert restrictions_for_privacy_mode("restricted") == RestrictionState.unrestricted()
    assert restrictions_for_privacy_mode(None) is None
    assert restrictions_for_privacy_mode("bogus") is None


def test_privacy_input_for_material_rules():
    # No material presented: no tightening at all.
    assert privacy_input_for_material(None) is None
    # Established unrestricted / no_training-only: tightens nothing.
    assert privacy_input_for_material(RestrictionState.unrestricted()) == PrivacyPolicyInput()
    assert privacy_input_for_material(NO_TRAIN_STATE) == PrivacyPolicyInput()
    # External-bar constraints and unknown/partial provenance localize.
    for state in (
        LOCAL_STATE,
        RestrictionState.unknown(),
        inherit([RestrictionState.unrestricted(), RestrictionState.unknown()]),
    ):
        tightened = privacy_input_for_material(state)
        assert tightened.require_local and not tightened.allow_cloud_fallback


def test_tighten_privacy_input_never_loosens():
    base = PrivacyPolicyInput(require_local=True, allow_cloud_fallback=False)
    out = tighten_privacy_input(base, PrivacyPolicyInput())
    assert out.require_local and not out.allow_cloud_fallback
    out = tighten_privacy_input(
        PrivacyPolicyInput(approved_providers=("ollama", "openai")),
        PrivacyPolicyInput(approved_providers=("openai", "anthropic")),
    )
    assert out.approved_providers == ("openai",)


# ------------------------------------------------------------------ funnel


def _policy(**kwargs) -> PolicyConfig:
    base = {
        "schema_version": 1,
        "global_priority": "balanced",
        "defaults": {
            "local": {"provider": "ollama", "model": None},
            "cloud": {"provider": "openai", "model": "gpt-4.1-mini"},
            "allow_cloud_fallback": True,
            "max_fallback_steps": 3,
        },
        "priority_profiles": {"balanced": {}},
        "overrides_by_action_kind": {},
        "overrides_by_action_intent": {
            "workspace_next_step": {
                "primary": {"provider": "openai", "model": "gpt-4.1-mini"},
                "fallback_chain": [{"provider": "ollama", "model": None}],
            }
        },
    }
    base.update(kwargs)
    return PolicyConfig.from_dict(base)


_CTX = ActionRoutingContext(
    surface="workspace_organizer",
    action_kind="structured_evaluation",
    action_intent="workspace_next_step",
)


def test_funnel_restricted_material_localizes_despite_looser_request():
    """A later request with looser privacy preferences (normal mode,
    i.e. no per-call tightening at all) must not relax what the
    material carries: the cloud primary is displaced by the local
    fallback, and the material's governance is on the flags."""
    outcome = resolve_execution_policy_for_action(
        _CTX,
        policy_config=_policy(),
        privacy=privacy_mode_to_partial("normal"),
        material_restrictions=LOCAL_STATE,
    )
    assert not isinstance(outcome, ExecutionPolicyBlocked)
    assert outcome.primary.provider == "ollama"
    assert outcome.allow_cloud is False
    assert outcome.flags["material_restriction_provenance"] == "established"
    assert outcome.flags["material_restriction_constraints"] == [
        "local_only",
        "no_external",
    ]


def test_funnel_unknown_material_is_not_cleared():
    outcome = resolve_execution_policy_for_action(
        _CTX,
        policy_config=_policy(),
        material_restrictions=RestrictionState.unknown(),
    )
    assert not isinstance(outcome, ExecutionPolicyBlocked)
    assert outcome.primary.provider == "ollama"


def test_funnel_unrestricted_material_resolves_identically():
    plain = resolve_execution_policy_for_action(_CTX, policy_config=_policy())
    with_material = resolve_execution_policy_for_action(
        _CTX,
        policy_config=_policy(),
        material_restrictions=RestrictionState.unrestricted(),
    )
    assert with_material.primary == plain.primary
    assert with_material.fallback_chain == plain.fallback_chain
    assert with_material.allow_cloud == plain.allow_cloud
    # The only flags delta is the material observability stamp.
    extra = set(with_material.flags) - set(plain.flags)
    assert extra == {
        "material_restriction_provenance",
        "material_restriction_constraints",
    }
    for key in plain.flags:
        assert with_material.flags[key] == plain.flags[key]


def test_funnel_restricted_material_without_local_path_blocks():
    policy = _policy(
        overrides_by_action_intent={
            "workspace_next_step": {
                "primary": {"provider": "openai", "model": "gpt-4.1-mini"}
            }
        }
    )
    outcome = resolve_execution_policy_for_action(
        _CTX, policy_config=policy, material_restrictions=LOCAL_STATE
    )
    assert isinstance(outcome, ExecutionPolicyBlocked)


# ------------------------------------------------------- outbound payload


def test_outbound_payload_path_never_externalizes_restricted_material(monkeypatch):
    """The actual delegation payload path — apply_seam_routing then
    maybe_externalize_for_cloud, exactly as workspace_next_step
    drives them: with restricted material the seam resolves local,
    and the externalizer produces NO cloud payload (strategy none,
    the internal prompt untouched). Without material restrictions
    the same path externalizes to OpenAI with an opaque token."""
    from local_ai.execution_policy.externalization import maybe_externalize_for_cloud
    from local_ai.execution_policy.run_context import end_execution_routing
    from local_ai.execution_policy.seam_routing import apply_seam_routing

    monkeypatch.setenv("OPENAI_API_KEY", "sk-env")
    monkeypatch.setattr(
        "local_ai.execution_policy.resolve.load_execution_policy_config",
        lambda policy_path=None: _policy(),
    )
    rc = {
        "surface": "workspace_organizer",
        "action_kind": "structured_evaluation",
        "action_intent": "workspace_next_step",
        "streaming": False,
    }
    prompt = "Plan the next step for subject subj-123 in detail."
    # Control: no material state — the cloud path externalizes.
    teardown, meta = apply_seam_routing(
        mode="next_step", routing_context=rc, user_id="user-1"
    )
    try:
        assert meta["provider_used"] == "openai"
        ext = maybe_externalize_for_cloud(
            mode="next_step",
            routing_context=rc,
            exec_meta=meta,
            internal_prompt=prompt,
            subject_id="subj-123",
        )
        assert ext.strategy == "structured_placeholder_mapping"
        assert "subj-123" not in ext.external_prompt
    finally:
        end_execution_routing(teardown)
    # Restricted material: the seam localizes, no payload is produced.
    teardown, meta = apply_seam_routing(
        mode="next_step",
        routing_context=rc,
        user_id="user-1",
        material_restrictions=LOCAL_STATE,
    )
    try:
        assert meta["provider_used"] == "ollama"
        ext = maybe_externalize_for_cloud(
            mode="next_step",
            routing_context=rc,
            exec_meta=meta,
            internal_prompt=prompt,
            subject_id="subj-123",
        )
        assert ext.strategy == "none"
        assert ext.external_prompt == prompt
    finally:
        end_execution_routing(teardown)


def test_meeting_unwashed_cloud_check_consults_material():
    from local_ai.vision_execution.meeting_external_extract import (
        _policy_allows_unwashed_cloud,
    )

    ok, _ = _policy_allows_unwashed_cloud(
        {"privacy_mode": "normal"},
        requested_provider="openai",
        material_restrictions=LOCAL_STATE,
    )
    assert ok is False
    ok, _ = _policy_allows_unwashed_cloud(
        {"privacy_mode": "normal"},
        requested_provider="openai",
        material_restrictions=RestrictionState.unknown(),
    )
    assert ok is False


# ------------------------------------------------------------------- store


def test_store_inheritance_mixed_sources(store):
    thread = store.create_thread(
        USER, origin="steward_proposal", evidence_refs=[_ref("e1", LOCAL_STATE)]
    )
    assert store.thread_restriction_state(USER, thread.id) == LOCAL_STATE
    store.add_evidence(USER, thread.id, _ref("e2", RestrictionState.unrestricted()))
    # Union: the restricted source governs the thread's material.
    assert store.thread_restriction_state(USER, thread.id) == LOCAL_STATE
    reading = store.propose_reading(
        USER,
        thread.id,
        author="steward",
        reading={"summary": "s"},
        evidence_refs=[_ref("e1", LOCAL_STATE), _ref("e2")],
    )
    assert store.reading_restriction_state(USER, reading.id) == LOCAL_STATE


def test_store_summary_of_restricted_material_stays_restricted(store):
    """A synopsis is a compression — an ordinary derivation. It
    inherits the encounter's state, never weaker."""
    thread = store.create_thread(
        USER, origin="steward_proposal", evidence_refs=[_ref("e1", LOCAL_STATE)]
    )
    store.open_encounter_scope(
        USER,
        thread.id,
        conversation_id="conv-1",
        archetype_id="guardian",
        span_start_message_id="m1",
        restrictions=LOCAL_STATE,
    )
    synopsis = store.record_encounter_synopsis(
        USER,
        encounter_kind="talk",
        encounter_key=thread.id,
        thread_id=thread.id,
        conversation_id="conv-1",
        archetype_id="guardian",
        synopsis_text="a compressed account",
    )
    assert store.synopsis_restriction_state(USER, synopsis["id"]) == LOCAL_STATE


def test_store_transformation_distinction(store):
    thread = store.create_thread(
        USER, origin="steward_proposal", evidence_refs=[_ref("e1", LOCAL_STATE)]
    )
    # An ordinary caller cannot set a reading's state by fiat.
    with pytest.raises(ValueError):
        store.propose_reading(
            USER,
            thread.id,
            author="steward",
            reading={"summary": "s"},
            evidence_refs=[_ref("e1")],
            transformed_restrictions=RestrictionState.unrestricted(),
        )
    # An authorized transformation's state is recorded WITH its via.
    washed = after_authorized_transformation(
        LOCAL_STATE,
        operation="identity_washing",
        discharged={LOCAL_ONLY, NO_EXTERNAL},
    )
    reading = store.propose_reading(
        USER,
        thread.id,
        author="steward",
        reading={"summary": "s"},
        evidence_refs=[_ref("e1")],
        transformed_restrictions=washed,
    )
    recorded = store.reading_restriction_state(USER, reading.id)
    assert recorded.constraints == frozenset()
    assert recorded.via == "washing:identity_washing"


def test_store_synopsis_citation_propagates_restrictions(store):
    """The lineage chain — reading → derivative evidence row →
    synopsis record → encounter — carries the restriction through."""
    thread = store.create_thread(
        USER, origin="steward_proposal", evidence_refs=[_ref("e1", LOCAL_STATE)]
    )
    store.open_encounter_scope(
        USER,
        thread.id,
        conversation_id="conv-1",
        archetype_id="guardian",
        span_start_message_id="m1",
        restrictions=LOCAL_STATE,
    )
    synopsis = store.record_encounter_synopsis(
        USER,
        encounter_kind="talk",
        encounter_key=thread.id,
        thread_id=thread.id,
        synopsis_text="account",
    )
    other = store.create_thread(
        USER, origin="steward_proposal", evidence_refs=[_ref("e9")]
    )
    evidence_id = store.attach_synopsis_evidence(
        USER, other.id, synopsis_id=synopsis["id"]
    )
    assert store.evidence_restriction_state(USER, evidence_id) == LOCAL_STATE
    assert store.thread_restriction_state(USER, other.id).constraints == (
        LOCAL_STATE.constraints
    )


def test_store_legacy_rows_read_unknown(store):
    """Pre-carrier rows (restrictions_json NULL — the state every
    existing database's rows are in after the additive migration)
    read as unknown provenance, distinct from unrestricted."""
    thread = store.create_thread(
        USER, origin="steward_proposal", evidence_refs=[_ref("e1", LOCAL_STATE)]
    )
    reading = store.propose_reading(
        USER,
        thread.id,
        author="steward",
        reading={"summary": "s"},
        evidence_refs=[_ref("e1")],
    )
    conn = sqlite3.connect(str(store.db_path))
    for table in (
        "narrative_threads",
        "thread_evidence",
        "thread_readings",
    ):
        conn.execute(f"UPDATE {table} SET restrictions_json = NULL")
    conn.commit()
    conn.close()
    assert store.thread_restriction_state(USER, thread.id).provenance == "unknown"
    assert store.reading_restriction_state(USER, reading.id).provenance == "unknown"


def test_migration_adds_column_to_legacy_database(tmp_path):
    """A database written by the pre-carrier schema gains the
    column on open, and its rows read unknown."""
    db = tmp_path / "legacy.db"
    conn = sqlite3.connect(str(db))
    conn.execute(
        "CREATE TABLE narrative_threads ("
        "id TEXT PRIMARY KEY, user_id TEXT NOT NULL, "
        "title TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'nascent', "
        "retirement_reason TEXT, successor_thread_id TEXT, scope TEXT, "
        "progression_json TEXT, strand_weights_json TEXT NOT NULL DEFAULT '{}', "
        "cast_json TEXT NOT NULL DEFAULT '[]', "
        "aspiration_refs_json TEXT NOT NULL DEFAULT '[]', "
        "standing_reading_id TEXT, lens_fitting_id TEXT, "
        "origin TEXT NOT NULL DEFAULT 'user_declared', "
        "created_at TEXT NOT NULL, updated_at TEXT NOT NULL, last_change_at TEXT)"
    )
    conn.execute(
        "INSERT INTO narrative_threads (id, user_id, created_at, updated_at) "
        "VALUES ('thr-legacy', ?, '2026-01-01T00:00:00+00:00', "
        "'2026-01-01T00:00:00+00:00')",
        (USER,),
    )
    conn.commit()
    conn.close()
    legacy = NarrativeStore(db)
    state = legacy.thread_restriction_state(USER, "thr-legacy")
    assert state.provenance == "unknown"
    assert state != RestrictionState.unrestricted()


# ------------------------------------------------------------- entry (D1)


def test_capture_turn_local_only_lands_on_material(store):
    writer = NotingCaptureWriter(store=store)
    summary = writer.capture_turn(
        user_id=USER,
        conversation_id="conv-9",
        archetype_id="guardian",
        notes=[{"kind": "recognition", "statement": "a quiet point"}],
        user_message_id="m1",
        reply_message_id="m2",
        turn_event_id="evt-turn-1",
        privacy_mode="local_only",
    )
    thread_id = summary["encounter_thread_id"]
    assert thread_id
    assert store.encounter_scope_restriction_state(USER, thread_id) == LOCAL_STATE
    assert store.thread_restriction_state(USER, thread_id) == LOCAL_STATE
    assert summary["reading_ids"], "the capture should have proposed a reading"
    reading_state = store.reading_restriction_state(USER, summary["reading_ids"][0])
    assert reading_state == LOCAL_STATE
    assert summary["held_note_ids"]
    note_state = store.held_note_restriction_state(USER, summary["held_note_ids"][0])
    assert note_state == LOCAL_STATE


def test_capture_turn_without_mode_is_ordinary(store):
    writer = NotingCaptureWriter(store=store)
    summary = writer.capture_turn(
        user_id=USER,
        conversation_id="conv-10",
        archetype_id="guardian",
        notes=[{"kind": "recognition", "statement": "an ordinary point"}],
        user_message_id="m1",
        reply_message_id="m2",
        turn_event_id="evt-turn-2",
    )
    thread_id = summary["encounter_thread_id"]
    assert (
        store.encounter_scope_restriction_state(USER, thread_id)
        == RestrictionState.unrestricted()
    )


def test_capture_turn_later_local_only_tightens_open_scope(store):
    writer = NotingCaptureWriter(store=store)
    first = writer.capture_turn(
        user_id=USER,
        conversation_id="conv-11",
        archetype_id="guardian",
        notes=[{"kind": "recognition", "statement": "first"}],
        user_message_id="m1",
        reply_message_id="m2",
        turn_event_id="evt-turn-3",
    )
    second = writer.capture_turn(
        user_id=USER,
        conversation_id="conv-11",
        archetype_id="guardian",
        notes=[{"kind": "recognition", "statement": "second"}],
        user_message_id="m3",
        reply_message_id="m4",
        turn_event_id="evt-turn-4",
        privacy_mode="local_only",
    )
    assert second["encounter_thread_id"] == first["encounter_thread_id"]
    thread_id = first["encounter_thread_id"]
    assert store.encounter_scope_restriction_state(USER, thread_id) == LOCAL_STATE
    # And a subsequent permissive turn does not loosen it.
    writer.capture_turn(
        user_id=USER,
        conversation_id="conv-11",
        archetype_id="guardian",
        notes=[{"kind": "recognition", "statement": "third"}],
        user_message_id="m5",
        reply_message_id="m6",
        turn_event_id="evt-turn-5",
        privacy_mode="normal",
    )
    assert store.encounter_scope_restriction_state(USER, thread_id) == LOCAL_STATE


def test_derivation_event_payload_mode_attests(store):
    """The sweep path: a conversation_turn event whose payload
    carries the mode attests it to the evidence it becomes."""
    from local_ai.fellowship.events import FellowshipEvent
    from local_ai.narrative.derivation import event_to_item

    event = FellowshipEvent(
        id="evt-mode-1",
        kind="conversation_turn",
        user_id=USER,
        entity_type="conversation",
        entity_id="conv-9",
        evidence_text="the visitor's words",
        payload={"privacy_mode": "local_only"},
    )
    item = event_to_item(event)
    assert item.ref.restrictions == LOCAL_STATE
    plain = FellowshipEvent(
        id="evt-mode-2",
        kind="conversation_turn",
        user_id=USER,
        entity_type="conversation",
        entity_id="conv-9",
        evidence_text="ordinary words",
        payload={},
    )
    assert event_to_item(plain).ref.restrictions is None


# ------------------------------------------------------- preparation gates


def _permissions_conn(tmp_path, user=USER, flags=None, version="permissions-v3"):
    db = tmp_path / f"ve-{len(list(tmp_path.glob('ve-*.db')))}.db"
    conn = sqlite3.connect(str(db))
    conn.execute(
        "CREATE TABLE user_permissions_settings ("
        "user_id TEXT PRIMARY KEY, consent_given INTEGER, "
        "consent_version TEXT, consent_at TEXT, "
        "permissions_json TEXT, updated_at TEXT)"
    )
    conn.execute(
        "INSERT INTO user_permissions_settings VALUES "
        "(?, 1, ?, NULL, ?, '')",
        (user, version, json.dumps(flags or {"steward_derivation": True})),
    )
    conn.commit()
    return conn


def test_native_preparation_excludes_no_training_despite_general_grant(
    tmp_path, store
):
    signals = PresenceStore(db_path=tmp_path / "signals.db")
    open_thread = store.create_thread(
        USER,
        origin="steward_proposal",
        title="open",
        evidence_refs=[_ref("evt-open", RestrictionState.unrestricted())],
    )
    store.propose_reading(
        USER,
        open_thread.id,
        author="steward",
        reading={"tensions": ["t"]},
        evidence_refs=[_ref("evt-open")],
    )
    barred_thread = store.create_thread(
        USER,
        origin="steward_proposal",
        title="barred",
        evidence_refs=[_ref("evt-barred", NO_TRAIN_STATE)],
    )
    store.propose_reading(
        USER,
        barred_thread.id,
        author="steward",
        reading={"tensions": ["t"]},
        evidence_refs=[_ref("evt-barred")],
    )
    result = prepare_native_signals(
        USER,
        narrative_store=store,
        signals_store=signals,
        consent_connection=_permissions_conn(tmp_path),
    )
    # The general development authorization is held (the pass ran);
    # the barred thread's material is nevertheless excluded, and
    # the exclusion is counted.
    assert result.restricted_exclusions >= 1
    prepared = signals.list_signals(status="pending")
    assert prepared, "the open thread's signal should be prepared"
    for signal in prepared:
        assert str(signal.context_ref.get("thread_id")) != barred_thread.id
        # Prepared signals inherit their material's restriction state.
        assert signal.restrictions is not None
        assert signal.restrictions["provenance"] == "established"


def _stub_complete(prompt: str) -> str:
    assert "Excerpts" in prompt
    return json.dumps(
        [
            {
                "layer": "decision",
                "zone": "career",
                "valence": "endorsed",
                "summary": "Commits once tradeoffs are clear.",
                "detail": "Decided after weighing options.",
            }
        ]
    )


def test_distill_excludes_no_training_events_and_stamps_candidates(tmp_path):
    signals = PresenceStore(db_path=tmp_path / "signals.db")
    session = signals.create_session(
        ImportSession(
            session_id="imp-mr",
            source="chatgpt",
            file_name="export.json",
            status="parsed",
        )
    )
    barred = PresenceEvent(
        event_id="ev-barred",
        source="chatgpt",
        actor="user",
        kind="message",
        text="A private decision was made.",
        restrictions=NO_TRAIN_STATE.to_envelope(),
    )
    open_event = PresenceEvent(
        event_id="ev-open",
        source="chatgpt",
        actor="user",
        kind="message",
        text="An ordinary decision was made.",
        restrictions=RestrictionState.unrestricted().to_envelope(),
    )
    signals.save_events(session.session_id, [barred, open_event])
    n = run_distill(
        session.session_id,
        complete_fn=_stub_complete,
        store=signals,
        user_id=USER,
        consent_connection=_permissions_conn(tmp_path),
    )
    assert n >= 1
    candidates = signals.list_candidates(session.session_id)
    assert candidates
    for candidate in candidates:
        assert "ev-barred" not in (candidate.context_ref.get("source_events") or [])
        assert candidate.restrictions is not None
        assert candidate.restrictions["provenance"] == "established"
    refreshed = signals.get_session(session.session_id)
    assert refreshed.counts.get("events_excluded_restricted") == 1


# ------------------------------------------------------------- context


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


_FLAGS_ON = {"steward_derivation": True, "steward_coordination": True}


def _context_thread(store, title, ref_id, state):
    ref = SourceRef(
        kind="event", ref_id=ref_id, evidence_kind="entity_ref",
        restrictions=state,
    )
    thread = store.create_thread(
        USER, origin="steward_proposal", title=title, evidence_refs=(ref,)
    )
    store.annotate_evidence_entities(
        USER, thread.id, {("event", ref_id): "person:quinlin"}
    )
    store.propose_reading(
        USER,
        thread.id,
        author="steward",
        reading={"milestones": ["A milestone"], "tensions": []},
        evidence_refs=(ref,),
    )
    return store.get_thread(USER, thread.id)


def _prepare_context(store, destination=None):
    return narrative_context_for(
        store,
        USER,
        WEAVER_BRANCH_ID,
        attended_entity_refs=("person:quinlin",),
        connection=_perm_conn({USER: _FLAGS_ON}),
        aspiration_reader=lambda uid: None,
        aspiration_permission_check=lambda uid: False,
        destination=destination,
    )


def test_context_external_destination_withholds_restricted_material(store):
    open_thread = _context_thread(
        store, "Open thread", "evt-c1", RestrictionState.unrestricted()
    )
    barred_thread = _context_thread(store, "Barred thread", "evt-c2", LOCAL_STATE)
    # Undeclared destination: both threads compose, as before.
    prepared = _prepare_context(store)
    assert prepared.available
    shown = {t["thread_id"] for t in prepared.threads}
    assert open_thread.id in shown and barred_thread.id in shown
    assert prepared.restricted_exclusions == 0
    # External destination: only affirmatively cleared material.
    prepared = _prepare_context(store, destination="external")
    assert prepared.available
    shown = {t["thread_id"] for t in prepared.threads}
    assert open_thread.id in shown
    assert barred_thread.id not in shown
    assert prepared.restricted_exclusions == 1
    # Local destination: internal use undisturbed.
    prepared = _prepare_context(store, destination="local")
    shown = {t["thread_id"] for t in prepared.threads}
    assert barred_thread.id in shown


def test_context_external_destination_all_restricted_closes(store):
    _context_thread(store, "Barred thread", "evt-c3", LOCAL_STATE)
    prepared = _prepare_context(store, destination="external")
    assert not prepared.available
    assert prepared.reason == "material_restricted_for_destination"
    assert prepared.restricted_exclusions == 1
    assert prepared.block is None

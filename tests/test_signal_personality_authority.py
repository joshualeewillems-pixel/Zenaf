"""PR-4 — signal/personality authority reconciliation (founder
directions 2026-12-07 13:20 + 13:28 PT, autonomy-gates audit §6).

Pins the five INDEPENDENT properties, never collapsed:
(1) authorization to prepare/use material for personal development
    — the development authorization (steward_derivation flag AND
    consent version "permissions-v3", fail-closed);
(2) evidential support & provisional usefulness — the machinery's
    structural bars (derivation_block_reason, unchanged);
(3) explicit visitor confirmation — per-signal pending/approved/
    rejected, a RECORD, not a gate on (4);
(4) prompt-layer personalization eligibility = (1) + (2), NOT (3);
(5) model-weight-training eligibility — separately authorized;
    nothing in the reconciled paths confers or marks it, and
    train:self remains its standing authorization.

All fixtures are synthetic records in tmp stores — no real user data.
"""

from __future__ import annotations

import json
import sqlite3

import pytest

from local_ai.identity import ScopeDenied
from local_ai.identity import service as ident_service
from local_ai.identity.scopes import check_scope
from local_ai.identity.store import IdentityStore
from local_ai.narrative import consent as consent_mod
from local_ai.narrative.refs import SourceRef
from local_ai.narrative.store import NarrativeStore
from local_ai.personality.seed import seed_from_signals
from local_ai.personality.store import PersonalityStore
from local_ai.presence_ingest.native_signals import (
    NativePreparationRefused,
    prepare_native_signals,
)
from local_ai.presence_ingest.schema import TrainingSignal
from local_ai.presence_ingest.store import PresenceStore

USER = "u-pr4-authority"


# ---------------------------------------------------------------- helpers


def _consent_conn(
    tmp_path,
    *,
    flag=True,
    version="permissions-v3",
    account_state=None,
    name="ve",
):
    """A tmp permissions DB: permissions row (+ users row when an
    account state is given, for the closing/closed check)."""
    conn = sqlite3.connect(str(tmp_path / f"{name}.db"))
    conn.execute(
        "CREATE TABLE user_permissions_settings ("
        "user_id TEXT PRIMARY KEY, consent_given INTEGER, "
        "consent_version TEXT, consent_at TEXT, "
        "permissions_json TEXT, updated_at TEXT)"
    )
    conn.execute(
        "CREATE TABLE users (id TEXT PRIMARY KEY, account_state TEXT)"
    )
    conn.execute(
        "INSERT INTO user_permissions_settings VALUES "
        "(?, 1, ?, NULL, ?, '')",
        (USER, version, json.dumps({"steward_derivation": flag})),
    )
    if account_state is not None:
        conn.execute(
            "INSERT INTO users VALUES (?, ?)", (USER, account_state)
        )
    conn.commit()
    return conn


def _ref(ref_id: str) -> SourceRef:
    return SourceRef(kind="event", ref_id=ref_id, evidence_kind="quote")


def _native_env(tmp_path):
    narrative = NarrativeStore(tmp_path / "narrative.db")
    signals = PresenceStore(db_path=tmp_path / "signals.db")
    thread = narrative.create_thread(
        USER,
        origin="steward_proposal",
        evidence_refs=[_ref("evt-1")],
        title="The orchard decision",
    )
    narrative.propose_reading(
        USER,
        thread.id,
        author="mentor",
        reading={
            "tensions": ["whether to sell the orchard"],
            "open_questions": [],
            "milestones": [],
            "cast_notes": {},
        },
        evidence_refs=[_ref("evt-1")],
    )
    return narrative, signals


def _signal(signal_id, *, status="pending", **kw):
    base = dict(
        signal_id=signal_id,
        ts_ms=1,
        layer="decision",
        zone="strategy",
        actor=USER,
        summary=(
            "User killed the project early. Values revealed: "
            "reversibility over sunk cost."
        ),
        payload_redacted="Communication style: terse, direct.",
        valence="observed",
        session_id="",
        status=status,
    )
    base.update(kw)
    return TrainingSignal(**base)


# ------------------------------------------- (a) native preparation


def test_development_authorization_reader_matrix(tmp_path):
    assert consent_mod.DEVELOPMENT_CONSENT_VERSION == "permissions-v3"
    cases = [
        # (flag, version, account_state, expected)
        (True, "permissions-v3", None, True),
        (True, "permissions-v3", "active", True),
        (True, "permissions-v2", None, False),  # old grant never stretched
        (True, "permissions-v1", None, False),
        (False, "permissions-v3", None, False),
        (True, "permissions-v3", "closing", False),
        (True, "permissions-v3", "closed", False),
    ]
    for i, (flag, version, state, expected) in enumerate(cases):
        conn = _consent_conn(
            tmp_path, flag=flag, version=version, account_state=state,
            name=f"ve-{i}",
        )
        assert (
            consent_mod.development_authorization_allowed(USER, connection=conn)
            is expected
        ), (flag, version, state)
    assert consent_mod.development_authorization_allowed(None, connection=conn) is False
    assert consent_mod.development_authorization_allowed("nobody", connection=conn) is False


def test_native_preparation_authorization_matrix(tmp_path):
    narrative, signals = _native_env(tmp_path)
    identity = IdentityStore(db_path=tmp_path / "identity.db")
    try:
        # train:self is NEVER granted in this test.
        assert check_scope("train:self", store=identity, user_id=USER) is False

        refusals = [
            _consent_conn(tmp_path, version="permissions-v2", name="ve-v2"),
            _consent_conn(tmp_path, version="permissions-v1", name="ve-v1"),
            _consent_conn(tmp_path, flag=False, name="ve-off"),
            _consent_conn(tmp_path, account_state="closing", name="ve-closing"),
        ]
        for conn in refusals:
            with pytest.raises(NativePreparationRefused):
                prepare_native_signals(
                    USER,
                    narrative_store=narrative,
                    signals_store=signals,
                    identity_store=identity,
                    consent_connection=conn,
                )
            assert signals.count_signals("", status=None) == 0

        result = prepare_native_signals(
            USER,
            narrative_store=narrative,
            signals_store=signals,
            identity_store=identity,
            consent_connection=_consent_conn(tmp_path, name="ve-ok"),
        )
        assert len(result.prepared) == 1
        sig = signals.get_signal(result.prepared[0])
        assert sig.status == "pending"
        # Still no train:self grant was created or marked by preparation.
        assert check_scope("train:self", store=identity, user_id=USER) is False
        assert identity.list_scope_events() == []
    finally:
        identity.close()


# ------------------------------------------------- (b) seed eligibility


@pytest.fixture()
def seed_env(tmp_path):
    signals = PresenceStore(db_path=tmp_path / "signals.db")
    personality = PersonalityStore(db_path=tmp_path / "profiles.db", user_id=USER)
    yield signals, personality
    signals.close()
    personality.close()


def test_seed_proposes_from_pending_and_approved(seed_env):
    signals, personality = seed_env
    signals.save_candidate_signals(
        [
            _signal("sig-pending", status="pending"),
            _signal("sig-approved", status="approved"),
        ]
    )
    made = seed_from_signals(personality, signals, USER)
    sources = {c.source for c in made}
    assert sources == {"seed:signal:sig-pending", "seed:signal:sig-approved"}
    by_source = {c.source: c for c in made}
    # Provenance/rationale distinguishes confirmation states.
    assert "prepared-unconfirmed" in by_source["seed:signal:sig-pending"].rationale
    assert "visitor-confirmed" in by_source["seed:signal:sig-approved"].rationale
    # Property (3) is a record, never manufactured: pending stays pending.
    assert signals.get_signal("sig-pending").status == "pending"
    assert signals.get_signal("sig-approved").status == "approved"
    # Candidates only: nothing published.
    assert personality.version_count() == 0


def test_seed_never_from_rejected_or_barred(seed_env):
    signals, personality = seed_env
    signals.save_candidate_signals(
        [
            _signal("sig-rejected", status="rejected"),
            _signal(
                "sig-barred",
                status="pending",
                provenance={"source": "retrofit-manual", "approved_by": "joshua"},
            ),
            _signal(
                "sig-barred-approved",
                status="approved",
                provenance={"source": "retrofit-manual", "approved_by": "joshua"},
            ),
        ]
    )
    made = seed_from_signals(personality, signals, USER)
    assert made == []
    assert personality.list_candidates() == []
    # The barred/rejected rows are untouched.
    assert signals.get_signal("sig-rejected").status == "rejected"
    assert signals.get_signal("sig-barred").status == "pending"


# ------------------------------------- (c) prompt-layer write routes


@pytest.fixture()
def route_env(tmp_path, monkeypatch):
    from api.routes import personality_routes as pr
    from api.routes import personality_temporal_routes as ptr

    state = {"allowed": False}
    monkeypatch.setattr(
        consent_mod,
        "development_authorization_allowed",
        lambda user_id, **kw: state["allowed"],
    )
    monkeypatch.setattr(
        pr, "_store",
        lambda user_id: PersonalityStore(db_path=tmp_path / "p.db", user_id=user_id),
    )
    monkeypatch.setattr(
        ptr, "_store",
        lambda user_id: PersonalityStore(db_path=tmp_path / "p.db", user_id=user_id),
    )
    return pr, ptr, state


def test_prompt_layer_writes_gate_on_development_authorization(route_env):
    from fastapi import HTTPException

    from local_ai.personality.schema import CandidateOp

    pr, ptr, state = route_env
    user = {"id": USER}
    body = pr.ProposeBody(
        strand_key="self",
        ops=[CandidateOp(op="add", field="heuristics", value="x")],
        source="manual",
    )
    # Closed: every named write surface 403s, with the v3 refusal text,
    # while train:self is ungranted throughout (it is never consulted).
    for call in (
        lambda: pr.propose_candidate(body, user),
        lambda: pr.publish_profile(pr.PublishBody(candidate_ids=["pc_x"]), user),
        lambda: pr.reject_candidates(pr.IdsBody(candidate_ids=["pc_x"]), user),
        lambda: pr.set_seat_weights(pr.WeightsBody(weights={"self": 0.5}), user),
        lambda: ptr.create_snapshot(ptr.SnapshotBody(era_name="x"), user),
        lambda: ptr.check_snapshot_triggers(user),
    ):
        with pytest.raises(HTTPException) as ei:
            call()
        assert ei.value.status_code == 403
        assert ei.value.detail == (
            "Personality profile writes need your development "
            "authorization — grant it in Settings → Data permissions."
        )

    # Open: propose + publish succeed.
    state["allowed"] = True
    cand = pr.propose_candidate(body, user)
    assert cand.status == "proposed"
    pub = pr.publish_profile(
        pr.PublishBody(candidate_ids=[cand.candidate_id]), user
    )
    assert pub.version == 1
    snap = ptr.create_snapshot(ptr.SnapshotBody(era_name="era-1"), user)
    assert snap.era_name == "era-1"


# ------------------------------- (d) no training eligibility conferred


def test_full_flow_creates_no_train_self_grant_or_marking(tmp_path, monkeypatch):
    monkeypatch.setenv("ZENAF_DATA_DIR", str(tmp_path / "zenaf-data"))
    narrative, signals = _native_env(tmp_path)
    identity = IdentityStore(db_path=tmp_path / "identity.db")
    personality = PersonalityStore(db_path=tmp_path / "profiles.db", user_id=USER)
    try:
        result = prepare_native_signals(
            USER,
            narrative_store=narrative,
            signals_store=signals,
            identity_store=identity,
            consent_connection=_consent_conn(tmp_path, name="ve-flow"),
        )
        assert len(result.prepared) == 1
        # The native signal's text carries values/style cues via its
        # summary? Native summaries restate the reading; seed from a
        # directly prepared pending signal with cue text instead to
        # exercise derivation + publish on pending material.
        signals.save_candidate_signals([_signal("sig-flow", status="pending")])
        made = seed_from_signals(personality, signals, USER)
        assert made
        profile = personality.publish(
            [c.candidate_id for c in made], approved_by="user"
        )
        assert profile.version == 1
        assert signals.get_signal("sig-flow").status == "pending"

        # The identity scope ledger shows NO train:self grant was
        # created or marked anywhere in the flow.
        assert identity.list_scope_events() == []
        assert check_scope("train:self", store=identity, user_id=USER) is False
        assert check_scope("train:self", store=identity) is False
        # No record gains a training-eligibility marking.
        for sig in signals.list_signals(status="pending") + signals.list_signals(
            status="approved"
        ):
            prov = sig.provenance or {}
            assert not any("training" in str(k) for k in prov)
            assert not any("eligib" in str(k) for k in prov)
        for cand in personality.list_candidates():
            for op in cand.ops:
                assert "training" not in str(op.field)

        # Agent intake's train:self gate still refuses without the
        # scope (third-party provenance — out of scope, unchanged).
        from fastapi import HTTPException

        from api.routes import agent_routes

        with pytest.raises(HTTPException) as ei:
            agent_routes._require_train_self(USER)
        assert ei.value.status_code == 403
    finally:
        identity.close()
        personality.close()


# ------------------------------------------------- (e) import distill


def test_import_distill_per_user_development_authorization(tmp_path, monkeypatch):
    monkeypatch.setenv("ZENAF_DATA_DIR", str(tmp_path / "zenaf-data"))
    from local_ai.presence_ingest import service as ing

    identity = IdentityStore()
    try:
        ident_service.issue_license(store=identity)
        # The old weakness: a legacy GLOBAL train:self grant.
        ident_service.grant_scope("train:self", store=identity)
        assert check_scope("train:self", store=identity) is True

        export = tmp_path / "conversations.json"
        export.write_text(
            json.dumps(
                [
                    {
                        "id": "conv-1",
                        "title": "Test chat",
                        "mapping": {
                            "n1": {
                                "message": {
                                    "author": {"role": "user"},
                                    "content": {"parts": ["Should I take the offer?"]},
                                    "create_time": 1720000000.0,
                                }
                            },
                        },
                    }
                ]
            ),
            encoding="utf-8",
        )
        pstore = PresenceStore(db_path=tmp_path / "signals.db")
        try:
            session = ing.start_import(
                export, "conversations.json", store=pstore,
                upload_root=tmp_path / "uploads",
            )

            def _stub(prompt: str) -> str:
                return json.dumps(
                    [
                        {
                            "layer": "decision",
                            "zone": "career",
                            "valence": "endorsed",
                            "summary": "User seeks decisive career input.",
                            "detail": "Asked whether to take an offer.",
                        }
                    ]
                )

            # Legacy global train:self alone: refused for this user.
            with pytest.raises(ScopeDenied):
                ing.run_distill(
                    session.session_id,
                    complete_fn=_stub,
                    store=pstore,
                    user_id=USER,
                    consent_connection=_consent_conn(
                        tmp_path, version="permissions-v2", name="ve-distill-v2"
                    ),
                )
            # The user's own development authorization: succeeds.
            ok_conn = _consent_conn(tmp_path, name="ve-distill-ok")
            n = ing.run_distill(
                session.session_id,
                complete_fn=_stub,
                store=pstore,
                user_id=USER,
                consent_connection=ok_conn,
            )
            assert n == 1
            # Another user without the authorization: refused.
            with pytest.raises(ScopeDenied):
                ing.run_distill(
                    session.session_id,
                    complete_fn=_stub,
                    store=pstore,
                    user_id="someone-else",
                    consent_connection=ok_conn,
                )
        finally:
            pstore.close()
    finally:
        identity.close()

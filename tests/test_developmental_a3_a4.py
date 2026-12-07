"""Developmental A3 + A4 gates (2026-11-29).

A3 — the claim-verdict -> signal outflow, exercised through the REAL
verdict handlers in api/routes/agent_routes.py against real stores:
every verdict action must persist its claim_feedback signal with the
five states kept distinct (provenance action + valence + layer), an
unresolved verdict must not be promoted to a training valence, a
superseded claim must write nothing, a transient write failure must
be retried to success, a persistent one must raise (never silently
succeed), and parallel verdicts must all land.

A4 — the candidate-derivation sweep (local_ai/personality/sweep.py)
over real stores: eligible approved signals become reviewable
candidates (never published), the flagged manual-retrofit cohort
yields zero candidates even when force-approved, gates re-check
fail-closed, and a second pass proposes nothing new.
"""
from __future__ import annotations

import threading
from pathlib import Path

import pytest
from fastapi import HTTPException

import local_ai.agent_intake.store as agent_store_mod
import local_ai.presence_ingest.store as presence_store_mod
from api.routes import agent_routes
from local_ai.agent_intake import pipeline as intake_pipeline
from local_ai.agent_intake.pipeline import connect_agent, log_claim_feedback
from local_ai.agent_intake.review_claims import ReviewClaim
from local_ai.agent_intake.store import AgentStore
from local_ai.presence_ingest.schema import TrainingSignal
from local_ai.presence_ingest.store import PresenceStore

USER = "user-a3a4"


# ---------------------------------------------------------------------------
# A3 fixtures: route handlers against tmp stores
# ---------------------------------------------------------------------------


@pytest.fixture()
def route_env(tmp_path: Path, monkeypatch):
    """Point the route layer's stores at tmp files; seed one agent."""
    agents_db = tmp_path / "agents.db"
    signals_db = tmp_path / "signals.db"
    monkeypatch.setattr(agent_store_mod, "DEFAULT_DB_PATH", agents_db)
    monkeypatch.setattr(presence_store_mod, "DEFAULT_DB_PATH", signals_db)
    store = AgentStore(db_path=agents_db, user_id=USER)
    agent = connect_agent("A1", "chatgpt", "Helps me write essays.", store=store)
    yield agent
    store.close()


def _add_claim(agent_id: str, claim_id: str, status: str = "pending") -> None:
    store = AgentStore(user_id=USER)
    try:
        store.save_claims(
            agent_id,
            [
                ReviewClaim(
                    id=claim_id,
                    claim_type="strand",
                    title="Self strand",
                    evidence="a verbatim quote",
                    inference="an inference",
                    status=status,
                )
            ],
        )
    finally:
        store.close()


def _signals() -> list[TrainingSignal]:
    store = PresenceStore()
    try:
        return store.list_signals_by_kind("claim_feedback", status="approved")
    finally:
        store.close()


def _claim_status(agent_id: str, claim_id: str) -> str:
    store = AgentStore(user_id=USER)
    try:
        claims = {c.id: c for c in store.get_claims(agent_id)}
        return claims[claim_id].status
    finally:
        store.close()


# ---------------------------------------------------------------------------
# A3: verdict -> persisted signal, five-state fidelity
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "action,handler,valence,layer",
    [
        ("accepted", "accept", "endorsed", "behavior"),
        ("corrected", "correct", "corrected", "guidance"),
        ("explained", "explain", "corrected", "guidance"),
        ("rejected", "reject", "rejected", "behavior"),
        ("unresolved", "unresolve", "observed", "guidance"),
    ],
)
def test_verdict_persists_signal_with_state_intact(
    route_env, action, handler, valence, layer
):
    agent = route_env
    claim_id = f"{agent.id}:strand:self:m1"
    _add_claim(agent.id, claim_id)
    fn = getattr(agent_routes, f"{handler}_claim")
    if handler in ("correct", "explain"):
        fn(agent.id, claim_id, agent_routes.ClaimNoteBody(note="because reasons"),
           current_user={"id": USER})
    else:
        fn(agent.id, claim_id, current_user={"id": USER})

    assert _claim_status(agent.id, claim_id) == action
    signals = _signals()
    assert len(signals) == 1
    sig = signals[0]
    assert sig.signal_id == f"intake:{claim_id}:{action}"
    # The verdict state survives verbatim in the signal record...
    assert sig.provenance["action"] == action
    assert sig.valence == valence
    assert sig.layer == layer
    # ...and stays distinct from the signal's own admission status.
    assert sig.status == "approved"


def test_unresolved_is_not_promoted(route_env):
    """Unresolved is recorded with no training weight — never endorsed."""
    agent = route_env
    claim_id = f"{agent.id}:strand:self:m1"
    _add_claim(agent.id, claim_id)
    agent_routes.unresolve_claim(agent.id, claim_id, current_user={"id": USER})
    (sig,) = _signals()
    assert sig.provenance["action"] == "unresolved"
    assert sig.valence == "observed"
    assert sig.valence != "endorsed"


def test_superseded_claim_writes_no_signal(route_env):
    agent = route_env
    claim_id = f"{agent.id}:strand:self:m1"
    _add_claim(agent.id, claim_id, status="superseded")
    with pytest.raises(HTTPException) as excinfo:
        agent_routes.accept_claim(agent.id, claim_id, current_user={"id": USER})
    assert excinfo.value.status_code == 409
    assert _signals() == []


def test_parallel_verdicts_all_land(route_env):
    """Concurrent verdicts through the shared store: none lost."""
    agent = route_env
    claim_ids = [f"{agent.id}:strand:self:m{i}" for i in range(10)]
    for cid in claim_ids:
        _add_claim(agent.id, cid)
    errors: list[Exception] = []

    def verdict(cid: str) -> None:
        try:
            agent_routes.accept_claim(agent.id, cid, current_user={"id": USER})
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=verdict, args=(cid,)) for cid in claim_ids]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == []
    signals = _signals()
    assert {s.signal_id for s in signals} == {
        f"intake:{cid}:accepted" for cid in claim_ids
    }


# ---------------------------------------------------------------------------
# A3: the writer verifies — transient failure retried, persistent is loud
# ---------------------------------------------------------------------------


@pytest.fixture()
def writer_store(tmp_path: Path) -> PresenceStore:
    s = PresenceStore(tmp_path / "signals.db")
    yield s
    s.close()


def test_writer_retries_transient_failure(writer_store, monkeypatch):
    real_save = writer_store.save_candidate_signals
    calls = {"n": 0}

    def flaky(signals):
        calls["n"] += 1
        if calls["n"] == 1:
            raise OSError("database is locked")
        return real_save(signals)

    monkeypatch.setattr(writer_store, "save_candidate_signals", flaky)
    log_claim_feedback(
        "agent-1", "agent-1:strand:people", "strand", "accepted",
        evidence="a quote", inference="an inference",
        presence_store=writer_store, user_id=USER,
    )
    assert calls["n"] == 2
    sig = writer_store.get_signal("intake:agent-1:strand:people:accepted")
    assert sig is not None
    assert sig.provenance["action"] == "accepted"


def test_writer_raises_on_persistent_failure(writer_store, monkeypatch):
    def always_fail(signals):
        raise OSError("database is locked")

    monkeypatch.setattr(writer_store, "save_candidate_signals", always_fail)
    with pytest.raises(RuntimeError, match="did not persist"):
        log_claim_feedback(
            "agent-1", "agent-1:strand:people", "strand", "accepted",
            evidence="a quote", inference="an inference",
            presence_store=writer_store, user_id=USER,
        )
    assert writer_store.get_signal("intake:agent-1:strand:people:accepted") is None


# ---------------------------------------------------------------------------
# A4 fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def a4_env(tmp_path: Path):
    import json
    import sqlite3

    from local_ai.identity import service as ident
    from local_ai.identity.store import IdentityStore
    from local_ai.personality.store import PersonalityStore

    identity = IdentityStore(db_path=tmp_path / "identity.db")
    signals = PresenceStore(tmp_path / "signals.db")
    personality = PersonalityStore(db_path=tmp_path / "profiles.db", user_id=USER)
    # Development authorization fixture: steward_derivation flag +
    # consent version permissions-v3 on a tmp permissions row.
    consent_conn = sqlite3.connect(str(tmp_path / "ve.db"))
    consent_conn.execute(
        "CREATE TABLE user_permissions_settings ("
        "user_id TEXT PRIMARY KEY, consent_given INTEGER, "
        "consent_version TEXT, consent_at TEXT, "
        "permissions_json TEXT, updated_at TEXT)"
    )
    consent_conn.execute(
        "INSERT INTO user_permissions_settings VALUES "
        "(?, 1, 'permissions-v3', NULL, ?, '')",
        (USER, json.dumps({"steward_derivation": True})),
    )
    consent_conn.commit()
    yield {
        "ident": ident,
        "identity": identity,
        "signals": signals,
        "personality": personality,
        "consent_conn": consent_conn,
    }
    identity.close()
    signals.close()
    personality.close()
    consent_conn.close()


def _grant_all(env) -> str:
    """License + development authorization (the a4_env fixture's
    permissions row). train:self is deliberately NEVER granted:
    the sweep no longer consults it."""
    lic = env["ident"].issue_license("tester", store=env["identity"])
    return lic.license_id


def _sig(**kw) -> TrainingSignal:
    base = dict(
        signal_id="sig-x",
        ts_ms=1,
        layer="decision",
        zone="strategy",
        actor=USER,
        summary="User killed the project early. Values revealed: reversibility over sunk cost.",
        payload_redacted="Communication style: terse, direct.",
        valence="observed",
        session_id="",
        status="approved",
    )
    base.update(kw)
    return TrainingSignal(**base)


def _run_user_sweep(env):
    from local_ai.personality.sweep import run_sweep_for_user

    return run_sweep_for_user(
        USER,
        personality_store=env["personality"],
        signals_store=env["signals"],
        identity_store=env["identity"],
        consent_connection=env["consent_conn"],
    )


# ---------------------------------------------------------------------------
# A4: the sweep derives candidates — reviewable, unpublished, idempotent
# ---------------------------------------------------------------------------


def test_sweep_derives_reviewable_candidates(a4_env):
    _grant_all(a4_env)
    a4_env["signals"].save_candidate_signals([_sig(signal_id="sig-ok")])
    result = _run_user_sweep(a4_env)
    assert result.skipped_reason is None
    assert result.eligible_signal_ids == ["sig-ok"]
    assert result.proposed >= 1
    candidates = a4_env["personality"].list_candidates()
    assert candidates
    assert all(c.status == "proposed" for c in candidates)
    assert all(c.source == "seed:signal:sig-ok" for c in candidates)
    # Candidates only: nothing published, no profile version exists.
    assert a4_env["personality"].version_count() == 0
    assert a4_env["personality"].get_current() is None


def test_sweep_is_idempotent(a4_env):
    _grant_all(a4_env)
    a4_env["signals"].save_candidate_signals([_sig(signal_id="sig-ok")])
    first = _run_user_sweep(a4_env)
    count_after_first = len(a4_env["personality"].list_candidates())
    second = _run_user_sweep(a4_env)
    assert first.proposed >= 1
    assert second.proposed == 0
    assert len(a4_env["personality"].list_candidates()) == count_after_first


def test_sweep_excludes_retrofit_cohort(a4_env):
    """Flagged rows yield zero candidates — pending AND force-approved."""
    _grant_all(a4_env)
    retrofit_pending = _sig(
        signal_id="retrofit-1",
        status="pending",
        provenance={"source": "retrofit-manual", "approved_by": "joshua"},
    )
    retrofit_forced = _sig(
        signal_id="retrofit-2",
        status="approved",  # a bulk flip must not launder it into derivation
        provenance={"source": "retrofit-manual", "approved_by": "joshua"},
    )
    clean = _sig(signal_id="sig-ok")
    a4_env["signals"].save_candidate_signals(
        [retrofit_pending, retrofit_forced, clean]
    )
    result = _run_user_sweep(a4_env)
    assert result.flagged_excluded == 2
    assert result.eligible_signal_ids == ["sig-ok"]
    sources = {c.source for c in a4_env["personality"].list_candidates()}
    assert sources == {"seed:signal:sig-ok"}
    # The flagged rows themselves are byte-untouched.
    row = a4_env["signals"].get_signal("retrofit-1")
    assert row.status == "pending"
    assert row.provenance == {"source": "retrofit-manual", "approved_by": "joshua"}


def test_sweep_skips_rejected_claim_feedback(a4_env):
    """A rejected verdict's signal is a record, not training material."""
    _grant_all(a4_env)
    rejected_verdict = _sig(
        signal_id="intake:c1:rejected",
        kind="claim_feedback",
        layer="behavior",
        zone="chat",
        valence="rejected",
        provenance={"action": "rejected"},
    )
    accepted_verdict = _sig(
        signal_id="intake:c2:accepted",
        kind="claim_feedback",
        layer="behavior",
        zone="chat",
        valence="endorsed",
        provenance={"action": "accepted"},
    )
    a4_env["signals"].save_candidate_signals([rejected_verdict, accepted_verdict])
    result = _run_user_sweep(a4_env)
    assert result.eligible_signal_ids == ["intake:c2:accepted"]
    sources = {c.source for c in a4_env["personality"].list_candidates()}
    assert "seed:signal:intake:c1:rejected" not in sources


def test_sweep_requires_consent(a4_env):
    lic = a4_env["ident"].issue_license("tester", store=a4_env["identity"])
    assert lic.status == "active"
    # Close the development authorization: a v2 consent does not unlock it.
    a4_env["consent_conn"].execute(
        "UPDATE user_permissions_settings SET consent_version = 'permissions-v2'"
    )
    a4_env["consent_conn"].commit()
    a4_env["signals"].save_candidate_signals([_sig(signal_id="sig-ok")])
    result = _run_user_sweep(a4_env)
    assert result.skipped_reason == "development_authorization_not_granted"
    assert result.proposed == 0
    assert a4_env["personality"].list_candidates() == []


def test_sweep_requires_active_license(a4_env):
    # Development authorization is held (fixture) but no license exists.
    a4_env["signals"].save_candidate_signals([_sig(signal_id="sig-ok")])
    result = _run_user_sweep(a4_env)
    assert result.skipped_reason == "no_active_license"
    assert result.proposed == 0
    assert a4_env["personality"].list_candidates() == []


def test_full_pass_enumerates_users_with_material(a4_env):
    from local_ai.personality.sweep import run_candidate_derivation_sweep

    _grant_all(a4_env)
    a4_env["signals"].save_candidate_signals([_sig(signal_id="sig-ok")])
    results = run_candidate_derivation_sweep(
        signals_store=a4_env["signals"],
        identity_store=a4_env["identity"],
        personality_store_factory=lambda uid: a4_env["personality"],
        consent_connection=a4_env["consent_conn"],
    )
    assert [r.user_id for r in results] == [USER]
    assert results[0].proposed >= 1
    assert results[0].error is None

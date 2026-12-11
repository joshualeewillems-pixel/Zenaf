"""Closure adjustments — founder rulings 2026-12-07 (12:46 PT
residue/binding/anti-restoration; 14:25 PT binding design
approved; 14:40 PT initiation-vs-resumption requirement).

ALL fixtures are hermetic temp stores, exactly as in
test_account_closure.py. Closure and erasure are never executed
against any real or staging data in this file.

Pinned here:
- the generation binding is resolved at initiation through the
  erasure registry and recorded on the closure operation;
- a closure interrupted before its erasure phase and resumed
  after a newer generation lands still executes its erasure
  phase under the RECORDED binding (no widened coverage, and
  the flow demands no new authorization act on resume);
- residue minimization at completion: the stored record loses
  the full payload (including the email / display-name SHA-256
  fingerprints) and keeps the minimum residue, while an
  in-flight record keeps what resumption and verification need;
- anti-restoration hardening: licence issuance is refused on
  EACH independent artefact — the closure receipt row (valid
  or corrupted), the completed closure operation record, and
  the tombstoned license — so receipt destruction or corruption
  cannot read as eligibility;
- a genuinely new identity provisions cleanly and inherits
  nothing from the closed one.
"""

from __future__ import annotations

import pytest

from api.routes import auth_routes
from local_ai.fellowship.observations import ObservationStore
from local_ai.identity import erasure as erasure_mod
from local_ai.identity import service as identity_service
from local_ai.identity.closure import (
    ClosureInterrupted,
    run_account_closure,
)
from local_ai.identity.store import IdentityStore
from local_ai.narrative.eligibility import read_operation_records
from local_ai.narrative.store import NarrativeStore
from local_ai.presence_ingest.store import PresenceStore
from local_ai.provenance.store import ProvenanceStore
from local_ai.vision_execution import storage as S

USER = "adj-owner"
OTHER = "adj-other"
TS0 = "2026-11-01T00:00:00+00:00"
EMAIL = "owner@example.test"
DISPLAY = "Adjustment Owner"


def _ins(conn, table: str, **cols) -> None:
    names = ", ".join(cols)
    marks = ", ".join("?" for _ in cols)
    conn.execute(
        f"INSERT INTO {table} ({names}) VALUES ({marks})",
        tuple(cols.values()),
    )


class Env:
    """One hermetic installation (the test_account_closure Env
    shape, reduced to what these pins need)."""

    def __init__(self, tmp_path):
        self.dir = tmp_path
        tmp_path.mkdir(parents=True, exist_ok=True)
        self.istore = IdentityStore(db_path=tmp_path / "identity.db")
        identity_service.issue_license(owner_id=USER, store=self.istore)
        self.nstore = NarrativeStore(db_path=tmp_path / "narrative.db")
        self.ostore = ObservationStore(db_path=tmp_path / "observations.db")
        self.pdb = tmp_path / "signals.db"
        self.pstore = PresenceStore(db_path=self.pdb)
        self.uploads = tmp_path / "uploads"
        self.uploads.mkdir()
        self.log = tmp_path / "activity.log"
        self.log.write_text("", encoding="utf-8")
        self.prov = ProvenanceStore(tmp_path / "provenance.db")
        self.ve = S.open_sqlite_with_ve_pragmas(
            tmp_path / "vision_execution.db", check_same_thread=False
        )
        S.init_db(self.ve)
        conn = self.ve
        for uid, email, name in (
            (USER, EMAIL, DISPLAY),
            (OTHER, "other@example.test", "Other User"),
        ):
            _ins(conn, "users", id=uid, email=email, password_hash="x",
                 display_name=name, created_at=TS0, updated_at=TS0)
        _ins(conn, "user_permissions_settings", user_id=USER,
             consent_given=1, consent_version="permissions-v2",
             permissions_json='{"steward_derivation": true}',
             updated_at=TS0)
        _ins(conn, "initiatives", id="ini-own", user_id=USER,
             title="Own init", created_at=TS0, updated_at=TS0)
        conn.commit()
        self.invites = auth_routes.InviteStore(tmp_path / "invites.db")
        self.invites.issue("CODEOWN1", DISPLAY, 1000.0, 2000.0)
        self.invites.consume("CODEOWN1", EMAIL, now=1500.0)

    def close(self, **overrides):
        kwargs = dict(
            requesting_user_id=USER,
            identity_store=self.istore,
            narrative_store=self.nstore,
            observation_store=self.ostore,
            presence_store=self.pstore,
            presence_upload_root=self.uploads,
            presence_db_path=self.pdb,
            ve_connection=self.ve,
            provenance_store=self.prov,
            invite_store=self.invites,
            log_path=self.log,
            owner_resolver=lambda: USER,
        )
        kwargs.update(overrides)
        return run_account_closure(**kwargs)

    def payload(self):
        payload, verified = self.istore.latest_closure_operation(USER)
        assert verified
        return payload

    def tamper(self, sql, params=()):
        """Direct row surgery on the identity database (receipt
        destruction / corruption simulations)."""
        with self.istore._lock:
            self.istore._conn.execute(sql, params)
            self.istore._conn.commit()


@pytest.fixture()
def env(tmp_path):
    return Env(tmp_path)


# ---------------------------------------------------------------------
# Generation binding: recorded at initiation, honoured on resume
# ---------------------------------------------------------------------


def test_binding_recorded_at_initiation(env):
    with pytest.raises(ClosureInterrupted):
        env.close(_interrupt_after="initiated")
    payload = env.payload()
    assert payload["generation"] == {
        "generation_token": "delete:execute/1.10",
        "coverage_id": "coverage/10",
    }
    outcome = env.close()
    assert outcome["status"] == "completed"
    # The binding survives completion in the reduced residue.
    assert env.payload()["generation"] == {
        "generation_token": "delete:execute/1.10",
        "coverage_id": "coverage/10",
    }


def test_resume_after_newer_generation_keeps_recorded_binding(env, monkeypatch):
    # Initiate while the registry's current generation is /1.7:
    # the closure records THAT binding.
    monkeypatch.setattr(erasure_mod, "OPERATION_TOKEN", "delete:execute/1.7")
    monkeypatch.setattr(erasure_mod, "COVERAGE_ID", "coverage/7")
    with pytest.raises(ClosureInterrupted):
        env.close(_interrupt_after="initiated")
    assert env.payload()["generation"] == {
        "generation_token": "delete:execute/1.7",
        "coverage_id": "coverage/7",
    }
    # A newer generation lands (the current generation is
    # restored). Resume:
    # the erasure phase must execute under the recorded /1.7
    # binding — no widened coverage — and the flow demands no
    # new authorization act (no grant exists or is created; the
    # license is never re-issued). The binding evidence is read
    # after the erasure phase, before the residue phase destroys
    # the historical erasure records under (ii-b).
    monkeypatch.undo()
    with pytest.raises(ClosureInterrupted):
        env.close(_interrupt_after="erasure_done")
    records = read_operation_records(env.istore, USER)
    assert records.completed is not None
    assert records.completed.scope == "delete:execute/1.7"
    assert records.completed.coverage_id == "coverage/7"

    outcome = env.close()
    assert outcome["status"] == "completed"
    assert outcome["account_terminated"] is True
    assert outcome["erasure_complete"] is True
    assert env.payload()["generation"]["generation_token"] == (
        "delete:execute/1.7"
    )
    assert env.istore.get_license().status == "terminated"


# ---------------------------------------------------------------------
# Residue minimization at completion
# ---------------------------------------------------------------------


def test_residue_minimized_at_completion_only(env):
    with pytest.raises(ClosureInterrupted):
        env.close(_interrupt_after="teardown_done")
    # In flight, the record keeps what verification needs —
    # including the invite-recount fingerprints.
    inflight = env.payload()
    assert inflight["account_email_sha256"]
    assert inflight["account_display_name_sha256"]
    assert inflight["teardown_counts"]["users"] == 1

    outcome = env.close()
    assert outcome["status"] == "completed"
    # The completing invocation's outcome is computed from the
    # full record.
    assert outcome["teardown_counts"]["users"] == 1
    assert outcome["invites_deleted"] == 1

    # The STORED record is the minimum residue: no fingerprints,
    # no per-phase detail — and no hash survives to be mistaken
    # for an anonymized identifier.
    payload = env.payload()
    assert payload["status"] == "completed"
    for gone in (
        "account_email_sha256",
        "account_display_name_sha256",
        "teardown_counts",
        "destroyed_counts",
        "census",
        "invites_deleted",
    ):
        assert gone not in payload
    assert payload["erasure"] == {
        "complete": True,
        "incomplete_by_hold": False,
        "held_records": 0,
    }
    assert payload["closure_receipt_id"] == outcome["closure_receipt_id"]
    assert payload["generation"]["generation_token"] == "delete:execute/1.10"
    # A repeat invocation reports the standing completion from
    # the reduced record.
    again = env.close()
    assert again["status"] == "completed"
    assert again["account_terminated"] is True
    assert again["erasure_complete"] is True


# ---------------------------------------------------------------------
# Anti-restoration hardening: each artefact independently refuses
# ---------------------------------------------------------------------


def test_receipt_destroyed_still_refused(env):
    env.close()
    env.tamper("DELETE FROM closure_receipts WHERE user_id = ?", (USER,))
    assert env.istore.get_closure_receipt(USER) is None
    # The completed operation record (and the tombstone) still
    # refuse: destruction of the receipt is not eligibility.
    with pytest.raises(ValueError, match="was closed"):
        identity_service.issue_license(owner_id=USER, store=env.istore)


def test_receipt_corrupted_still_refused_and_distinguishable(env):
    env.close()
    env.tamper(
        "UPDATE closure_receipts SET signature = 'bogus' WHERE user_id = ?",
        (USER,),
    )
    # Corruption is distinguishable from absence in the record:
    # the row stands, unverified — while the verified read
    # reports absence, exactly the conflation the hardening
    # removes from the issuance path.
    assert env.istore.get_closure_receipt(USER) is None
    row, verified = env.istore.load_closure_receipt_row(USER)
    assert row is not None and verified is False
    with pytest.raises(ValueError, match="does not verify"):
        identity_service.issue_license(owner_id=USER, store=env.istore)


def test_tombstone_alone_refuses(env):
    env.close()
    env.tamper("DELETE FROM closure_receipts WHERE user_id = ?", (USER,))
    env.tamper(
        "DELETE FROM account_closure_operations WHERE user_id = ?", (USER,)
    )
    assert env.istore.get_license().status == "terminated"
    with pytest.raises(ValueError, match="terminated"):
        identity_service.issue_license(owner_id=USER, store=env.istore)


def test_new_identity_provisions_cleanly_and_inherits_nothing(tmp_path):
    fresh = IdentityStore(db_path=tmp_path / "fresh-identity.db")
    lic = identity_service.issue_license(owner_id="new-user", store=fresh)
    assert lic.owner_id == "new-user"
    assert lic.status == "active"
    assert fresh.list_receipts() == []
    assert fresh.list_scope_events() == []
    assert fresh.get_closure_receipt("new-user") is None
    payload, _ = fresh.latest_closure_operation("new-user")
    assert payload is None

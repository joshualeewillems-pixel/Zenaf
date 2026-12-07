"""Account closure — Governance Completion Step 6 (DEC-5 (i-a) +
(ii-b), founder-ruled 2026-12-07).

ALL fixtures are hermetic temp stores. Closure and erasure are
never executed against any real or staging data in this file.

Covered:
- the full happy-path closure (every G16 account-infrastructure
  table dispositioned, sessions dead, credentials gone, invites
  naming the user gone, the (ii-b) residue exactly as defined,
  historical receipts + consent history destroyed);
- the write freeze (an authenticated write refused and a
  derivation gate refused while 'closing' stands; abandonment
  lifts the freeze and leaves the account exactly determinable);
- interrupted-closure recovery (resume after the erasure phase
  and after teardown, no double-teardown errors);
- incomplete-by-hold reporting (A3 held cell: account terminated,
  erasure_complete False, held rows standing, disposition stated
  — never described as comprehensive deletion);
- closure vs selective erasure (the selective path tears down
  NOTHING of the account infrastructure and destroys no receipts);
- refusal paths (non-owner, wrong confirmation, and a non-hold
  erasure incompleteness refusing teardown fail-closed).
"""

from __future__ import annotations

import sqlite3
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from api.routes import auth_routes
from api.routes import identity_routes
from local_ai.fellowship.observations import ObservationStore
from local_ai.identity import closure as closure_mod
from local_ai.identity import service as identity_service
from local_ai.identity.closure import (
    ClosureInterrupted,
    ClosureRefused,
    abandon_account_closure,
    run_account_closure,
)
from local_ai.identity.erasure import ErasureRefused
from local_ai.identity.service import grant_scope
from local_ai.identity.store import IdentityStore
from local_ai.narrative.consent import steward_consent_allowed
from local_ai.narrative.store import NarrativeStore
from local_ai.presence_ingest.store import PresenceStore
from local_ai.provenance.store import ProvenanceStore
from local_ai.vision_execution import storage as S

USER = "cls-owner"
OTHER = "cls-other"
TS0 = "2026-11-01T00:00:00+00:00"
EMAIL = "owner@example.test"
DISPLAY = "Closure Owner"


def _ins(conn, table: str, **cols) -> None:
    names = ", ".join(cols)
    marks = ", ".join("?" for _ in cols)
    conn.execute(
        f"INSERT INTO {table} ({names}) VALUES ({marks})",
        tuple(cols.values()),
    )


class Env:
    """One hermetic installation: identity + narrative +
    observations + presence + provenance + VE + invites, all on
    temp files, owner resolution pinned."""

    def __init__(self, tmp_path):
        self.dir = tmp_path
        tmp_path.mkdir(parents=True, exist_ok=True)
        self.istore = IdentityStore(db_path=tmp_path / "identity.db")
        identity_service.issue_license(owner_id=USER, store=self.istore)
        grant_scope("delete:execute", store=self.istore)
        self.license_id = self.istore.get_license().license_id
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
        self._seed_ve()
        self.invites = auth_routes.InviteStore(tmp_path / "invites.db")
        self._seed_invites()

    def _seed_ve(self) -> None:
        conn = self.ve
        for uid, email, name in (
            (USER, EMAIL, DISPLAY),
            (OTHER, "other@example.test", "Other User"),
        ):
            _ins(conn, "users", id=uid, email=email, password_hash="x",
                 display_name=name, created_at=TS0, updated_at=TS0)
        _ins(conn, "sessions", id="ses-own", user_id=USER,
             token_hash="th-own", created_at=TS0,
             expires_at="2027-01-01T00:00:00+00:00")
        _ins(conn, "sessions", id="ses-oth", user_id=OTHER,
             token_hash="th-oth", created_at=TS0,
             expires_at="2027-01-01T00:00:00+00:00")
        _ins(conn, "user_llm_profile", user_id=USER,
             default_provider="meta", updated_at=TS0)
        _ins(conn, "user_llm_provider_credentials", id="cred-own",
             user_id=USER, provider="meta",
             api_key_ciphertext="ciphertext", updated_at=TS0)
        _ins(conn, "user_notification_settings", user_id=USER,
             prefs_json="{}", updated_at=TS0)
        # The consent row: derivation flag ON, so the freeze's
        # derivation refusal is observable against a live consent.
        _ins(conn, "user_permissions_settings", user_id=USER,
             consent_given=1, consent_version="permissions-v2",
             permissions_json='{"steward_derivation": true}',
             updated_at=TS0)
        # A covered VE record, so the erasure phase has VE work.
        _ins(conn, "initiatives", id="ini-own", user_id=USER,
             title="Own init", created_at=TS0, updated_at=TS0)
        conn.commit()

    def _seed_invites(self) -> None:
        # An invite minted for the closing user and consumed by
        # their email (names the user both ways), and one for
        # someone else (must survive).
        self.invites.issue("CODEOWN1", DISPLAY, 1000.0, 2000.0)
        self.invites.consume("CODEOWN1", EMAIL, now=1500.0)
        self.invites.issue("CODEOTH1", "Someone Else", 1000.0, 2000.0)

    def _kwargs(self, **overrides):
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
        return kwargs

    def close(self, **overrides):
        return run_account_closure(**self._kwargs(**overrides))

    def selective_delete(self):
        from local_ai.identity.erasure import run_erasure_flow

        return run_erasure_flow(
            requesting_user_id=USER,
            identity_store=self.istore,
            narrative_store=self.nstore,
            observation_store=self.ostore,
            presence_store=self.pstore,
            presence_upload_root=self.uploads,
            presence_db_path=self.pdb,
            ve_connection=self.ve,
            provenance_store=self.prov,
            log_path=self.log,
            owner_resolver=lambda: USER,
        )

    def ve_count(self, sql, params=(USER,)):
        return self.ve.execute(sql, params).fetchone()[0]


@pytest.fixture()
def env(tmp_path):
    return Env(tmp_path)


# ---------------------------------------------------------------------
# Happy path
# ---------------------------------------------------------------------


def test_happy_path_closure_dispositions_everything(env):
    # A determinate provenance record, erased by the erasure phase.
    env.prov.create_artifact(
        creator_user_id=USER, custodian_user_id=USER, title="alpha"
    )
    outcome = env.close()

    assert outcome["status"] == "completed"
    assert outcome["account_terminated"] is True
    assert outcome["erasure_complete"] is True
    assert outcome["incomplete_by_hold"] is False
    assert outcome["provenance_held_records"] == 0

    # Teardown counts: every G16 table dispositioned for the user.
    counts = outcome["teardown_counts"]
    assert counts["users"] == 1
    assert counts["sessions"] == 1
    assert counts["user_llm_profile"] == 1
    assert counts["user_llm_provider_credentials"] == 1
    assert counts["user_notification_settings"] == 1
    # user_permissions_settings: under the consent-preservation
    # amendment (the DEC-1 resolution, binding /1.8) the erasure
    # phase PRESERVES this row — selective erasure no longer
    # reaches it — so teardown finds it standing and destroys
    # it here: closure is the founder's named exception to the
    # preservation, and teardown is the disposition of record
    # for whatever the erasure phase leaves. The census below
    # proves the row is gone either way.
    assert counts["user_permissions_settings"] == 1
    # Post-closure census (re-read, recorded on the operation).
    assert S.ve_closure_census(env.ve, USER) == {
        t: 0 for t in S.CLOSURE_TEARDOWN_TABLES
    }
    # The other user's account infrastructure is untouched.
    assert env.ve_count("SELECT COUNT(*) FROM users WHERE id = ?", (OTHER,)) == 1
    assert env.ve_count("SELECT COUNT(*) FROM sessions WHERE user_id = ?", (OTHER,)) == 1
    # Sessions are dead: no session row for the user stands at all.
    assert env.ve_count("SELECT COUNT(*) FROM sessions WHERE user_id = ?") == 0

    # Invites naming the user are gone; the other invite survives.
    assert outcome["invites_deleted"] == 1
    assert env.invites.count_naming(email=EMAIL, display_name=DISPLAY) == 0
    assert env.invites.exists("CODEOTH1")

    # Residue (ii-b): historical receipts and the consent history
    # are destroyed; exactly the content-free closure receipt and
    # the tombstoned license survive in the identity store.
    assert env.istore.list_receipts() == []
    assert env.istore.list_scope_events() == []
    receipt = env.istore.get_closure_receipt(USER)
    assert receipt is not None
    assert set(receipt) == {"receipt_id", "user_id", "closed_at", "operation_id"}
    assert receipt["user_id"] == USER
    assert receipt["operation_id"] == outcome["operation_id"]
    assert receipt["receipt_id"] == outcome["closure_receipt_id"]
    lic = env.istore.get_license()
    assert lic is not None and lic.status == "terminated"

    # Anti-restoration: re-issuing a license over the closed
    # identity is refused, not a silent resurrection.
    with pytest.raises(ValueError, match="was closed"):
        identity_service.issue_license(owner_id=USER, store=env.istore)

    # A repeat invocation reports the standing completion.
    again = env.close()
    assert again["status"] == "completed"
    assert again["account_terminated"] is True
    assert again["operation_id"] == outcome["operation_id"]


# ---------------------------------------------------------------------
# Incomplete-by-hold (the November 15 held cells survive closure)
# ---------------------------------------------------------------------


def test_closure_with_held_provenance_is_incomplete_by_hold(env):
    held = env.prov.create_artifact(
        creator_user_id=USER, custodian_user_id=OTHER, title="held a3"
    )
    outcome = env.close()

    assert outcome["account_terminated"] is True
    assert outcome["erasure_complete"] is False
    assert outcome["incomplete_by_hold"] is True
    assert outcome["provenance_held_records"] == 1
    # The held row still stands, untouched by closure.
    assert env.prov.get_artifact(held["artifact_id"]) is not None
    # The disposition is stated, in the ruling's terms — and the
    # outcome never describes it as comprehensive deletion.
    assert "INCOMPLETE" in outcome["detail"]
    assert "not a comprehensive deletion" in outcome["detail"]
    # The account itself is terminated all the same.
    assert S.ve_closure_census(env.ve, USER)["users"] == 0
    assert env.istore.get_closure_receipt(USER) is not None


# ---------------------------------------------------------------------
# Write freeze
# ---------------------------------------------------------------------


def test_freeze_refuses_writes_and_derivations_then_abandon_lifts(env, monkeypatch):
    # Consent stands before closure: derivation is allowed.
    assert steward_consent_allowed(USER, connection=env.ve) is True

    with pytest.raises(ClosureInterrupted):
        env.close(_interrupt_after="initiated")

    # The freeze stands: account state is exactly determinable.
    assert S.account_state_on(env.ve, USER) == "closing"
    payload, verified = env.istore.latest_closure_operation(USER)
    assert verified and payload["status"] == "closing"
    assert payload["phase"] == "initiated"

    # A derivation entry point is refused: the steward consent
    # gate (the funnel for derivation + candidate capture)
    # resolves to False while closing, consent notwithstanding.
    assert steward_consent_allowed(USER, connection=env.ve) is False

    # An authenticated write is refused at the auth choke point:
    # every route except the closure resume path gets 403.
    monkeypatch.setattr(
        auth_routes.S, "get_session_user",
        lambda token: {
            "id": USER, "email": EMAIL, "display_name": DISPLAY,
            "is_admin": False, "avatar_data_url": None,
            "account_state": "closing",
        },
    )

    def _request(path):
        return SimpleNamespace(
            cookies={auth_routes.SESSION_COOKIE_NAME: "tok"},
            url=SimpleNamespace(path=path),
        )

    with pytest.raises(HTTPException) as excinfo:
        auth_routes.get_current_user(_request("/identity/scopes"))
    assert excinfo.value.status_code == 403
    # The closure resume path itself stays reachable.
    user = auth_routes.get_current_user(_request("/identity/close-account"))
    assert user["id"] == USER

    # Storage-layer writes are refused too: no new sessions, no
    # profile writes while closing.
    monkeypatch.setattr(S, "get_connection", lambda: env.ve)
    with pytest.raises(ValueError, match="account_closing"):
        S.create_session(USER)
    with pytest.raises(ValueError, match="account_closing"):
        S.patch_user_profile(USER, {"display_name": "New Name"})

    # Abandonment lifts the freeze; the account is exactly as it
    # was (infrastructure intact, consent readable again).
    outcome = abandon_account_closure(
        requesting_user_id=USER,
        identity_store=env.istore,
        ve_connection=env.ve,
        owner_resolver=lambda: USER,
    )
    assert outcome["status"] == "abandoned"
    assert outcome["account_terminated"] is False
    assert S.account_state_on(env.ve, USER) == "active"
    assert env.ve_count("SELECT COUNT(*) FROM users WHERE id = ?") == 1
    assert env.ve_count("SELECT COUNT(*) FROM sessions WHERE user_id = ?") == 1
    assert steward_consent_allowed(USER, connection=env.ve) is True
    payload, verified = env.istore.latest_closure_operation(USER)
    assert verified and payload["status"] == "abandoned"


# ---------------------------------------------------------------------
# Interrupted-closure recovery
# ---------------------------------------------------------------------


def test_resume_after_erasure_phase_completes_without_double_teardown(env):
    with pytest.raises(ClosureInterrupted):
        env.close(_interrupt_after="erasure_done")
    # Erasure ran (the covered initiative is gone) but the account
    # infrastructure still stands, frozen.
    assert env.ve_count(
        "SELECT COUNT(*) FROM initiatives WHERE user_id = ?"
    ) == 0
    assert env.ve_count("SELECT COUNT(*) FROM users WHERE id = ?") == 1
    assert S.account_state_on(env.ve, USER) == "closing"

    outcome = env.close()
    assert outcome["account_terminated"] is True
    assert outcome["teardown_counts"]["users"] == 1
    assert S.ve_closure_census(env.ve, USER) == {
        t: 0 for t in S.CLOSURE_TEARDOWN_TABLES
    }


def test_resume_after_teardown_completes(env):
    with pytest.raises(ClosureInterrupted):
        env.close(_interrupt_after="teardown_done")
    # Teardown already ran: the account row is gone, and the
    # residue phase has not. Resume must not fail on the
    # half-torn-down account (teardown is idempotent).
    assert env.ve_count("SELECT COUNT(*) FROM users WHERE id = ?") == 0
    assert env.istore.get_closure_receipt(USER) is None

    outcome = env.close()
    assert outcome["account_terminated"] is True
    assert outcome["erasure_complete"] is True
    assert env.istore.get_closure_receipt(USER) is not None
    assert env.istore.list_receipts() == []


# ---------------------------------------------------------------------
# Closure vs selective erasure: the two paths stay distinct
# ---------------------------------------------------------------------


def test_selective_erasure_does_not_tear_down_or_destroy_receipts(env):
    receipt = env.selective_delete()
    assert receipt.summary["stores"]["identity"] == "verified"

    # Account infrastructure survives selective erasure by name.
    census = S.ve_closure_census(env.ve, USER)
    assert census["users"] == 1
    assert census["sessions"] == 1
    assert census["user_llm_profile"] == 1
    assert census["user_llm_provider_credentials"] == 1
    assert census["user_notification_settings"] == 1
    # Receipts stand as audit residue; no closure exists.
    assert env.istore.list_receipts() != []
    assert env.istore.get_closure_receipt(USER) is None
    payload, _ = env.istore.latest_closure_operation(USER)
    assert payload is None


# ---------------------------------------------------------------------
# Refusals
# ---------------------------------------------------------------------


def test_refusals_leave_everything_intact(env):
    # Wrong typed confirmation (service level).
    with pytest.raises(ValueError, match="CLOSE ACCOUNT"):
        identity_service.close_account(
            "DELETE",
            store=env.istore,
            requesting_user_id=USER,
            ve_connection=env.ve,
            owner_resolver=lambda: USER,
        )
    # Non-owner (flow level): fail-closed, nothing changed.
    with pytest.raises(ClosureRefused):
        env.close(requesting_user_id=OTHER)
    # Non-owner (route dependency level): 403 before store access.
    with pytest.raises(HTTPException) as excinfo:
        _raise_owner_check(env)
    assert excinfo.value.status_code == 403
    # Wrong confirmation (route level): 422.
    with pytest.raises(HTTPException) as excinfo:
        identity_routes.close_account(
            identity_routes.CloseAccountBody(confirmation="DELETE"),
            current_user={"id": USER},
        )
    assert excinfo.value.status_code == 422

    # Everything intact: no closure operation, account active,
    # license active, infrastructure standing.
    payload, _ = env.istore.latest_closure_operation(USER)
    assert payload is None
    assert S.account_state_on(env.ve, USER) == "active"
    assert env.istore.get_license().status == "active"
    assert S.ve_closure_census(env.ve, USER)["users"] == 1
    assert env.istore.get_closure_receipt(USER) is None


def _raise_owner_check(env):
    """require_installation_owner with the route's resolver pinned
    to the fixture owner, called with a non-owner session user."""
    import api.routes.identity_routes as routes

    orig = routes._resolve_owner_id
    routes._resolve_owner_id = lambda: USER
    try:
        return routes.require_installation_owner(current_user={"id": OTHER})
    finally:
        routes._resolve_owner_id = orig


def test_non_hold_incomplete_erasure_refuses_teardown_then_resumes(env, monkeypatch):
    stores = {
        name: "verified"
        for name in (
            "presence", "narrative", "observations",
            "vision_execution", "activity", "development",
            "provenance", "identity",
        )
    }
    stores["narrative"] = "incomplete"
    fake = SimpleNamespace(
        summary={"stores": stores, "provenance_held_records": 0}
    )
    monkeypatch.setattr(closure_mod, "run_erasure_flow", lambda **kw: fake)
    with pytest.raises(ClosureRefused, match="incomplete for reasons other"):
        env.close()
    # Fail-closed: no teardown, account frozen and determinable.
    assert env.ve_count("SELECT COUNT(*) FROM users WHERE id = ?") == 1
    assert S.account_state_on(env.ve, USER) == "closing"
    payload, verified = env.istore.latest_closure_operation(USER)
    assert verified and payload["phase"] == "erasure"

    # Resume with the real flow: closure completes.
    monkeypatch.undo()
    outcome = env.close()
    assert outcome["account_terminated"] is True
    assert outcome["erasure_complete"] is True


def test_closure_refused_is_an_erasure_refusal(env):
    # The route's existing 403 mapping covers closure refusals.
    assert issubclass(ClosureRefused, ErasureRefused)
    with pytest.raises(ErasureRefused):
        env.close(requesting_user_id="nobody")

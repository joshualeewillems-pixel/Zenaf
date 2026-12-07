"""Identity license + consent scopes + takeout + deletion tests.

Hermetic: every test runs against a tmp ZENAF_DATA_DIR — no touching the
real data/, no network. Synthetic fixtures only.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from local_ai.identity import LicenseRequired, ScopeDenied, identity_data_dir
from local_ai.identity import service as ident
from local_ai.identity.scopes import check_scope, require_scope
from local_ai.identity.signing import get_key, sign_mapping, verify_mapping
from local_ai.identity.store import IdentityStore


@pytest.fixture()
def data_dir(tmp_path, monkeypatch):
    """Isolate ALL identity + presence data under a tmp dir."""
    d = tmp_path / "zenaf-data"
    monkeypatch.setenv("ZENAF_DATA_DIR", str(d))
    return d


@pytest.fixture()
def store(data_dir):
    s = IdentityStore()
    yield s
    s.close()


# ---------------------------------------------------------------- license


def test_issue_and_verify(store):
    lic = ident.issue_license("tester", store=store)
    assert lic.license_id
    assert lic.status == "active"
    assert lic.signature
    assert ident.verify_license(store=store) is True
    # Idempotent: second issue returns the existing license.
    again = ident.issue_license("someone-else", store=store)
    assert again.license_id == lic.license_id


def test_tampered_rights_fail_verification(store):
    lic = ident.issue_license(store=store)
    assert ident.verify_license(store=store) is True
    lic.rights = lic.rights + " (forged amendment)"
    store.save_license(lic)
    assert ident.verify_license(store=store) is False


def test_signing_roundtrip_and_key_perms(data_dir):
    key = get_key()
    assert len(key) == 32
    sig = sign_mapping({"a": 1})
    assert verify_mapping({"a": 1}, sig) is True
    assert verify_mapping({"a": 2}, sig) is False
    assert verify_mapping({"a": 1}, "bogus") is False
    key_path = identity_data_dir() / ".license_key"
    assert key_path.is_file()
    import os
    import stat

    assert stat.S_IMODE(os.stat(key_path).st_mode) == 0o600


# ---------------------------------------------------------------- scopes


def test_grant_revoke_and_default_deny(store):
    assert check_scope("train:self", store=store) is False  # default-deny
    ident.grant_scope("train:self", store=store)
    assert check_scope("train:self", store=store) is True
    ident.revoke_scope("train:self", store=store)
    assert check_scope("train:self", store=store) is False
    # Ledger keeps both events (audit trail).
    actions = [e.action for e in store.list_scope_events()]
    assert actions == ["grant", "revoke"]


def test_require_scope_raises_with_helpful_message(store):
    with pytest.raises(ScopeDenied) as ei:
        require_scope("train:self", store=store)
    assert ei.value.scope == "train:self"
    assert "grant" in str(ei.value)


def test_unknown_scope_rejected(store):
    with pytest.raises(ValueError):
        ident.grant_scope("fly:to-the-moon", store=store)
    with pytest.raises(ValueError):
        ident.grant_scope("", store=store)
    with pytest.raises(ValueError):
        ident.grant_scope("rent:zone:", store=store)


def test_zone_wildcard_matching(store):
    assert check_scope("rent:zone:strategy", store=store) is False
    ident.grant_scope("rent:zone:*", store=store)
    assert check_scope("rent:zone:strategy", store=store) is True
    assert check_scope("rent:zone:creative", store=store) is True
    ident.revoke_scope("rent:zone:*", store=store)
    assert check_scope("rent:zone:strategy", store=store) is False
    # Single-zone grant covers only that zone.
    ident.grant_scope("rent:zone:strategy", store=store)
    assert check_scope("rent:zone:strategy", store=store) is True
    assert check_scope("rent:zone:creative", store=store) is False


# ---------------------------------------------------------------- takeout


def test_takeout_includes_license_and_ledger(store):
    lic = ident.issue_license(store=store)
    ident.grant_scope("train:self", note="test", store=store)
    bundle = ident.build_takeout(store=store)
    # Takeout v3 (A2 durable transport): the v1 sections are
    # unchanged; the bundle additionally carries the owner's
    # vision_execution section (empty here — no VE database) and
    # activity section.
    assert bundle["takeout_version"] == 3
    assert "vision_execution" in bundle
    assert bundle["license"]["license_id"] == lic.license_id
    assert bundle["signature_valid"] is True
    assert len(bundle["scope_ledger"]) == 1
    assert bundle["scope_ledger"][0]["scope"] == "train:self"
    assert bundle["counts"]["scope_events"] == 1


def test_takeout_without_license_raises(store):
    with pytest.raises(LicenseRequired):
        ident.build_takeout(store=store)


def test_export_scope_removed_and_takeout_needs_no_export_grant(store):
    """PR-5 (founder ruling 2026-12-07): the dead `export` scope is
    removed — takeout is a right, not a privilege, and no code ever
    checked the scope. It must not be grantable or listed, and an
    owner who never held any export grant must still get takeout."""
    from local_ai.identity.scopes import KNOWN_SCOPES

    assert "export" not in KNOWN_SCOPES
    with pytest.raises(ValueError):
        ident.grant_scope("export", store=store)
    with pytest.raises(ValueError):
        ident.revoke_scope("export", store=store)
    # No scope of any kind granted: takeout succeeds on ownership /
    # license alone (re-pins the pre-existing no-scope behaviour).
    lic = ident.issue_license(store=store)
    assert store.active_scopes() == set()
    bundle = ident.build_takeout(store=store)
    assert bundle["license"]["license_id"] == lic.license_id
    assert bundle["scope_ledger"] == []


def test_historical_export_ledger_events_fold_and_takeout(store):
    """Historical `export` grant/revoke events (written while the
    scope existed) remain readable history: the append-only ledger
    folds them without validating against KNOWN_SCOPES, and the
    takeout bundle — which exports the full scope ledger — succeeds
    without error."""
    from datetime import datetime, timezone

    from local_ai.identity.models import ScopeEvent

    ident.issue_license(store=store)
    # Bypass grant_scope (which now rightly rejects `export`) and
    # write the historical events exactly as the old code did.
    store.append_scope_event(
        ScopeEvent(
            event_id="se-historical-export-grant",
            scope="export",
            action="grant",
            ts=datetime.now(timezone.utc),
            user_id="",
        )
    )
    assert store.active_scopes() == {"export"}
    store.append_scope_event(
        ScopeEvent(
            event_id="se-historical-export-revoke",
            scope="export",
            action="revoke",
            ts=datetime.now(timezone.utc),
            user_id="",
        )
    )
    assert store.active_scopes() == set()
    bundle = ident.build_takeout(store=store)
    assert [e["scope"] for e in bundle["scope_ledger"]] == ["export", "export"]
    assert [e["action"] for e in bundle["scope_ledger"]] == ["grant", "revoke"]
    assert bundle["counts"]["scope_events"] == 2


def test_historical_delete_execute_ledger_events_fold_and_takeout(store):
    """Historical `delete:execute` grant/revoke events (written
    while the standing pre-grant existed) remain readable history
    after its retirement (founder ruling 2026-12-07, Autonomy Q1):
    the append-only ledger folds them without validating against
    KNOWN_SCOPES, and the takeout bundle exports them. Retirement
    rewrites no historical receipt or ledger entry."""
    from datetime import datetime, timezone

    from local_ai.identity.models import ScopeEvent

    ident.issue_license(store=store)
    # Bypass grant_scope (which now rightly rejects the retired
    # scope) and write the historical events exactly as the old
    # code did.
    store.append_scope_event(
        ScopeEvent(
            event_id="se-historical-delete-grant",
            scope="delete:execute",
            action="grant",
            ts=datetime.now(timezone.utc),
            user_id="",
        )
    )
    assert store.active_scopes() == {"delete:execute"}
    store.append_scope_event(
        ScopeEvent(
            event_id="se-historical-delete-revoke",
            scope="delete:execute",
            action="revoke",
            ts=datetime.now(timezone.utc),
            user_id="",
        )
    )
    assert store.active_scopes() == set()
    bundle = ident.build_takeout(store=store)
    assert [e["scope"] for e in bundle["scope_ledger"]] == [
        "delete:execute",
        "delete:execute",
    ]
    assert [e["action"] for e in bundle["scope_ledger"]] == ["grant", "revoke"]
    assert bundle["counts"]["scope_events"] == 2


# ---------------------------------------------------------------- deletion


def test_delete_wrong_confirmation(store):
    ident.issue_license(store=store)
    with pytest.raises(ValueError, match="DELETE"):
        ident.delete_all("delete", store=store)


def test_delete_execute_scope_retired_act_alone_authorizes(store):
    """Autonomy Q1 (founder ruling 2026-12-07): the standing
    `delete:execute` pre-grant is retired — the visitor does not
    grant Zenaf standing permission to exercise the visitor's own
    authority. The scope must not be grantable or listed, and an
    owner who never held it erases on the typed act alone. The
    wired path is pinned across the steward erasure suites, whose
    setups no longer grant."""
    from local_ai.identity.scopes import KNOWN_SCOPES

    assert "delete:execute" not in KNOWN_SCOPES
    with pytest.raises(ValueError):
        ident.grant_scope("delete:execute", store=store)
    with pytest.raises(ValueError):
        ident.revoke_scope("delete:execute", store=store)
    lic = ident.issue_license(store=store)
    assert store.active_scopes() == set()
    receipt = ident.delete_all("DELETE", store=store)
    assert receipt.license_id == lic.license_id
    # The act created no standing authorization behind it: the
    # authorization was per-operation and expired with it.
    assert store.active_scopes() == set()
    assert store.list_scope_events() == []


def test_delete_full_flow(store, tmp_path):
    ident.issue_license(store=store)
    ident.grant_scope("train:self", store=store)

    # Seed some presence data to prove it gets wiped.
    from local_ai.presence_ingest.store import PresenceStore

    pdb = tmp_path / "signals.db"
    pstore = PresenceStore(db_path=pdb)
    from local_ai.presence_ingest.schema import ImportSession

    pstore.create_session(
        ImportSession(
            session_id="imp-x", source="chatgpt", file_name="f.json",
            status="parsed", counts={}, provenance={"license_id": "lic-x"},
        )
    )
    upload_root = tmp_path / "uploads"
    (upload_root / "imp-x").mkdir(parents=True)
    (upload_root / "imp-x" / "conversations.json").write_text("{}")
    pstore.close()

    receipt = ident.delete_all(
        "DELETE",
        store=store,
        presence_upload_root=upload_root,
        presence_db_path=pdb,
    )
    # Receipt is signed and verifies.
    from local_ai.identity.service import _receipt_payload

    assert verify_mapping(_receipt_payload(receipt), receipt.signature) is True
    assert receipt.summary["import_sessions"] == 1
    # One ledger event (the train:self grant) stood to be cleared;
    # the retired delete:execute pre-grant no longer adds one.
    assert receipt.summary["scope_events"] == 1
    # Data is gone...
    assert not pdb.exists()
    assert not upload_root.exists()
    assert store.list_scope_events() == []
    # ...but the tombstoned license and receipt persist.
    lic = store.get_license()
    assert lic is not None and lic.status == "terminated"
    assert len(store.list_receipts()) == 1


# ---------------------------------------------------------------- ingest integration


def _write_chatgpt_export(path: Path) -> Path:
    data = [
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
                "n2": {
                    "message": {
                        "author": {"role": "assistant"},
                        "content": {"parts": ["Consider the tradeoffs."]},
                        "create_time": 1720000060.0,
                    }
                },
            },
        }
    ]
    p = path / "conversations.json"
    p.write_text(json.dumps(data), encoding="utf-8")
    return p


def _stub_complete(prompt: str) -> str:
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


def _presence_parts(tmp_path):
    from local_ai.presence_ingest.store import PresenceStore

    pstore = PresenceStore(db_path=tmp_path / "signals.db")
    upload_root = tmp_path / "uploads"
    upload_root.mkdir(parents=True, exist_ok=True)
    return pstore, upload_root


def test_import_requires_license(data_dir, tmp_path):
    from local_ai.presence_ingest import service as ing

    pstore, upload_root = _presence_parts(tmp_path)
    try:
        export = _write_chatgpt_export(tmp_path)
        with pytest.raises(LicenseRequired):
            ing.start_import(export, "conversations.json",
                             store=pstore, upload_root=upload_root)
        assert pstore.list_sessions() == []
    finally:
        pstore.close()


def _dev_consent_conn(tmp_path, user_id, *, flag=True, version="permissions-v3"):
    """A tmp permissions row carrying (or not) the development authorization."""
    import sqlite3

    conn = sqlite3.connect(
        str(tmp_path / f"ve-{user_id}-{version}-{flag}.db")
    )
    conn.execute(
        "CREATE TABLE user_permissions_settings ("
        "user_id TEXT PRIMARY KEY, consent_given INTEGER, "
        "consent_version TEXT, consent_at TEXT, "
        "permissions_json TEXT, updated_at TEXT)"
    )
    conn.execute(
        "INSERT INTO user_permissions_settings VALUES "
        "(?, 1, ?, NULL, ?, '')",
        (user_id, version, json.dumps({"steward_derivation": flag})),
    )
    conn.commit()
    return conn


def test_import_distill_gated_by_scope(data_dir, tmp_path, store):
    from local_ai.presence_ingest import service as ing

    ident.issue_license(store=store)
    pstore, upload_root = _presence_parts(tmp_path)
    user_id = "distill-user"
    try:
        export = _write_chatgpt_export(tmp_path)
        session = ing.start_import(export, "conversations.json",
                                   store=pstore, upload_root=upload_root)
        # License re-anchored into provenance.
        assert session.provenance["license_id"].startswith("lic-")
        events = pstore.list_events(session.session_id)
        assert events and all(
            e.provenance.get("license_id") == session.provenance["license_id"]
            for e in events
        )
        # Distill without the development authorization -> denied,
        # even with a legacy GLOBAL train:self grant (the old
        # weakness: run_distill checked the scope without a user id).
        ident.grant_scope("train:self", store=store)
        no_auth = _dev_consent_conn(tmp_path, user_id, version="permissions-v2")
        with pytest.raises(ScopeDenied):
            ing.run_distill(session.session_id, complete_fn=_stub_complete,
                            store=pstore, user_id=user_id,
                            consent_connection=no_auth)
        # The user's own development authorization -> proceeds.
        auth = _dev_consent_conn(tmp_path, user_id)
        n = ing.run_distill(session.session_id, complete_fn=_stub_complete,
                            store=pstore, user_id=user_id,
                            consent_connection=auth)
        assert n == 1
        cands = pstore.list_candidates(session.session_id)
        assert len(cands) == 1 and cands[0].status == "pending"
        # Authorization closed (flag off) -> denied again.
        closed = _dev_consent_conn(tmp_path, user_id, flag=False)
        with pytest.raises(ScopeDenied):
            ing.run_distill(session.session_id, complete_fn=_stub_complete,
                            store=pstore, user_id=user_id,
                            consent_connection=closed)
    finally:
        pstore.close()


# ------------------------------------------------------- security correction


def test_global_tier_folds_only_for_resolved_owner(tmp_path, monkeypatch):
    """D-6 fold rule: legacy global events fold for the installation
    owner (preserved) and for the installation read — never for
    another account; owner-keyed events fold only for that owner."""
    from local_ai.identity import store as store_mod

    store = IdentityStore(db_path=tmp_path / "identity.db")
    try:
        ident.grant_scope("train:self", store=store)  # legacy global
        ident.grant_scope(
            "designate:native_development", store=store, user_id="owner-1"
        )
        monkeypatch.setattr(
            store_mod, "_resolve_installation_owner_id", lambda: "owner-1"
        )
        assert store.active_scopes(user_id="owner-1") == {
            "train:self",
            "designate:native_development",
        }
        assert store.active_scopes(user_id="someone-else") == set()
        assert store.active_scopes() == {
            "train:self",
            "designate:native_development",
        }
        assert store.legacy_global_scopes("owner-1") == {"train:self"}
        assert store.legacy_global_scopes("someone-else") == set()
        # An owner-keyed revoke of the legacy scope removes it for
        # the owner too (fold order is preserved across tiers).
        ident.revoke_scope("train:self", store=store, user_id="owner-1")
        assert store.active_scopes(user_id="owner-1") == {
            "designate:native_development"
        }
        assert store.legacy_global_scopes("owner-1") == set()
    finally:
        store.close()


def test_global_tier_fail_closed_without_owner(tmp_path, monkeypatch):
    """When no installation owner resolves, the legacy global tier
    folds for no specific account (fail closed), while the
    installation read is unchanged."""
    from local_ai.identity import store as store_mod

    store = IdentityStore(db_path=tmp_path / "identity.db")
    try:
        ident.grant_scope("train:self", store=store)
        monkeypatch.setattr(
            store_mod, "_resolve_installation_owner_id", lambda: None
        )
        assert store.active_scopes(user_id="anyone") == set()
        assert store.active_scopes() == {"train:self"}
        inv = ident.legacy_scope_inventory(store=store)
        assert inv["global_events"] == 1
        assert inv["global_effective_scopes"] == ["train:self"]
        assert inv["owner_id"] is None
        assert inv["owner_scopes_effective_only_via_global"] == []
    finally:
        store.close()

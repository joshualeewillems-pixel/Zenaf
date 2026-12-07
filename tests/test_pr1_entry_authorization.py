"""PR-1 entry authorization (founder ruling 2026-12-07).

Candidate capture disclosure versions: allowed under
permissions-v2 and permissions-v3 (v3 carries the v2 steward
sentences verbatim), refused under permissions-v1 and when the
derivation flag is off. Fixtures use a tmp vision-execution
database created by the real storage layer — no live records.
"""
from __future__ import annotations

import json

import pytest

from local_ai.narrative import consent as consent_mod
from local_ai.narrative.consent import (
    CANDIDATE_DISCLOSURE_VERSIONS,
    DISCLOSURE_CONSENT_VERSION,
    candidate_capture_disclosed,
)
from local_ai.permissions.diagnostics import permission_diagnostics
from local_ai.vision_execution import storage as ve_storage
from local_ai.vision_execution.storage import init_db, open_sqlite_with_ve_pragmas

USER = "pr1-user"


@pytest.fixture()
def ve_conn(tmp_path, monkeypatch):
    conn = open_sqlite_with_ve_pragmas(tmp_path / "ve.db")
    init_db(conn)
    monkeypatch.setattr(ve_storage, "get_connection", lambda: conn)
    yield conn
    conn.close()


def _set_consent(conn, user_id, *, on=True, version="permissions-v3"):
    conn.execute(
        "INSERT INTO user_permissions_settings "
        "(user_id, consent_given, consent_version, consent_at, "
        "permissions_json, updated_at) VALUES (?, 1, ?, NULL, ?, '') "
        "ON CONFLICT(user_id) DO UPDATE SET "
        "consent_version = excluded.consent_version, "
        "permissions_json = excluded.permissions_json",
        (user_id, version, json.dumps({"steward_derivation": on})),
    )
    conn.commit()


def test_disclosure_version_is_v3_and_candidate_versions_include_v2_v3():
    assert DISCLOSURE_CONSENT_VERSION == "permissions-v3"
    assert CANDIDATE_DISCLOSURE_VERSIONS == ("permissions-v2", "permissions-v3")
    assert consent_mod.CANDIDATE_DISCLOSURE_VERSIONS == CANDIDATE_DISCLOSURE_VERSIONS


@pytest.mark.parametrize("version", ["permissions-v2", "permissions-v3"])
def test_candidate_capture_allowed_under_v2_and_v3(ve_conn, version):
    _set_consent(ve_conn, USER, on=True, version=version)
    assert candidate_capture_disclosed(USER, connection=ve_conn) is True


def test_candidate_capture_refused_under_v1(ve_conn):
    _set_consent(ve_conn, USER, on=True, version="permissions-v1")
    assert candidate_capture_disclosed(USER, connection=ve_conn) is False


def test_candidate_capture_refused_when_flag_off(ve_conn):
    for version in ("permissions-v2", "permissions-v3"):
        _set_consent(ve_conn, USER, on=False, version=version)
        assert candidate_capture_disclosed(USER, connection=ve_conn) is False


def test_diagnostics_mirror_v2_and_v3_as_available(ve_conn):
    for version in ("permissions-v2", "permissions-v3"):
        _set_consent(ve_conn, USER, on=True, version=version)
        diag = permission_diagnostics(USER, connection=ve_conn)
        assert diag["candidate_capture"]["state"] == "available", version
    _set_consent(ve_conn, USER, on=True, version="permissions-v1")
    diag = permission_diagnostics(USER, connection=ve_conn)
    assert diag["candidate_capture"]["state"] == "scope_version_stale"

"""Consent-preservation erasure amendment — verification
(founder's ruling 2026-12-07).

The ruling: selective erasure of accumulated intelligence and
withdrawal of future derivation consent are DISTINCT acts. A
selective erasure preserves the minimum current permission
state and its applicable receipts; erasure must never
manufacture or restore consent; the preserved state is carried
exactly as found.

This suite proves the amended disposition end-to-end:

  1. **Classification** — ``user_permissions_settings`` (the
     current permission state) and
     ``user_permission_stance_history`` (its receipts) are the
     named ``preserved_permission`` class in the VE store, and
     neither is an erasure target.
  2. **VE primitives** — census and wipe never touch the
     permission rows; covered rows are still erased; another
     user's rows are untouched.
  3. **No manufacture** — a visitor with no permission row
     gains none from an erasure.
  4. **No resurrection** — a withdrawn consent survives a full
     wired erasure byte-identical, and the fail-closed capture
     gate stays closed.
  5. **D1 contract by design** — with consent standing
     (permissions-v2 + steward_derivation), the row survives a
     full wired erasure and the capture gate stays open: the
     contract ``test_steward_d1_candidates`` T9 pins, met by
     the disposition rather than by any test edit.
  6. **Generation binding** — a fresh operation seals under
     ``delete:execute/1.8`` / coverage/8; standing completed
     /1.5, /1.6 and /1.7 records still read back under
     coverage/5, coverage/6 and coverage/7 respectively, with
     no conflict (generations keep their own bindings).
  7. **Coverage/8 construction** — coverage/8 is coverage/7's
     text verbatim plus the amendment's one clause in the
     not-erased sentence; every earlier statement is preserved
     in the registry under its own id.

(The amendment was prepared against the eight-store lineage,
where it would have bound /1.6 under coverage/6; the
Governance Completion widening and derivative closure landed
first, so the held implementation now binds /1.8 under
coverage/8 over the fifteen-store manifest. The disposition
it proves is unchanged.)

Hermetic throughout: every store on a temp file, the VE step
addressed by explicit ``ve_db_path``.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3

import pytest

from local_ai.fellowship.observations import ObservationStore
from local_ai.identity import erasure as erasure_mod
from local_ai.identity import service as identity_service
from local_ai.identity.erasure import (
    COVERAGE_STATEMENT_V5,
    COVERAGE_STATEMENT_V6,
    COVERAGE_STATEMENT_V7,
    COVERAGE_STATEMENT_V8,
    COVERAGE_STATEMENTS,
    SCOPE_S_STORES_V5,
    SCOPE_S_STORES_V6,
    _save_operation_row,
)
from local_ai.identity.store import IdentityStore
from local_ai.narrative.consent import candidate_capture_disclosed
from local_ai.narrative.eligibility import read_operation_records
from local_ai.narrative.store import NarrativeStore
from local_ai.presence_ingest.store import PresenceStore
from local_ai.vision_execution import storage as S

USER = "amend-owner"
OTHER = "amend-other"
TS0 = "2026-11-01T00:00:00+00:00"
T_OLD = "2026-11-15T00:00:00+00:00"

PRESERVED = ("user_permissions_settings", "user_permission_stance_history")


def _ins(conn, table: str, **cols) -> None:
    names = ", ".join(cols)
    marks = ", ".join("?" for _ in cols)
    conn.execute(
        f"INSERT INTO {table} ({names}) VALUES ({marks})",
        tuple(cols.values()),
    )


def _ve_conn(path) -> sqlite3.Connection:
    conn = S.open_sqlite_with_ve_pragmas(path, check_same_thread=False)
    S.init_db(conn)
    return conn


def _rows(conn, table: str, user_id: str) -> list[tuple]:
    return sorted(
        conn.execute(
            f"SELECT * FROM {table} WHERE user_id = ?", (user_id,)
        ).fetchall(),
        key=repr,
    )


def _count(conn, sql: str, params: tuple = ()) -> int:
    return int(conn.execute(sql, params).fetchone()[0])


def _plant_permission_state(
    conn,
    user_id: str,
    *,
    consent_given: int,
    consent_version: str | None,
    permissions: dict,
    stances: dict | None = None,
) -> None:
    _ins(
        conn,
        "user_permissions_settings",
        user_id=user_id,
        consent_given=consent_given,
        consent_version=consent_version,
        consent_at=TS0 if consent_given else None,
        permissions_json=json.dumps(permissions),
        stances_json=json.dumps(stances or {}),
        updated_at=TS0,
    )


def _plant_receipt(conn, user_id: str, *, old: str, new: str) -> None:
    _ins(
        conn,
        "user_permission_stance_history",
        user_id=user_id,
        capability="steward_derivation",
        row_key="global",
        old_stance=old,
        new_stance=new,
        surface="settings",
        changed_at=TS0,
    )


class Env:
    """One hermetic installation wired for the full delete flow,
    VE addressed by explicit path (the governance-suite pattern)."""

    def __init__(self, tmp_path):
        tmp_path.mkdir(parents=True, exist_ok=True)
        self.istore = IdentityStore(db_path=tmp_path / "identity.db")
        identity_service.issue_license(owner_id=USER, store=self.istore)
        self.license_id = self.istore.get_license().license_id
        self.nstore = NarrativeStore(db_path=tmp_path / "narrative.db")
        self.ostore = ObservationStore(db_path=tmp_path / "observations.db")
        self.pdb = tmp_path / "signals.db"
        self.pstore = PresenceStore(db_path=self.pdb)
        self.uploads = tmp_path / "uploads"
        self.uploads.mkdir()
        self.log = tmp_path / "activity.log"
        self.log.write_text("", encoding="utf-8")
        self.ve_path = tmp_path / "vision_execution.db"
        self.ve = _ve_conn(self.ve_path)
        for uid in (USER, OTHER):
            _ins(
                self.ve, "users", id=uid, email=f"{uid}@example.test",
                password_hash="x", display_name=uid,
                created_at=TS0, updated_at=TS0,
            )
            _ins(
                self.ve, "projects", id=f"prj-{uid}", user_id=uid,
                title="P", created_at=TS0, updated_at=TS0,
            )
        self.ve.commit()

    def delete(self):
        return identity_service.delete_all(
            "DELETE",
            store=self.istore,
            requesting_user_id=USER,
            narrative_store=self.nstore,
            observation_store=self.ostore,
            presence_store=self.pstore,
            presence_upload_root=self.uploads,
            presence_db_path=self.pdb,
            ve_db_path=self.ve_path,
            log_path=self.log,
            owner_resolver=lambda: USER,
        )

    def reader(self, user_id=USER):
        return read_operation_records(self.istore, user_id)


@pytest.fixture()
def env(tmp_path):
    return Env(tmp_path)


# ---------------------------------------------------------------------------
# 1. Classification
# ---------------------------------------------------------------------------


def test_permission_tables_are_the_preserved_class(tmp_path):
    conn = _ve_conn(tmp_path / "fresh.db")
    classes = S.erasure_table_classification(conn)
    for table in PRESERVED:
        assert classes[table] == "preserved_permission"
        assert table in S.ERASURE_PRESERVED_PERMISSION_TABLES
        assert table not in S.ERASURE_COVERED_TABLES
    assert set(S.ERASURE_PRESERVED_PERMISSION_TABLES) == set(PRESERVED)
    assert "unclassified" not in classes.values()
    conn.close()


# ---------------------------------------------------------------------------
# 2. VE primitives never target the permission rows
# ---------------------------------------------------------------------------


def test_census_and_wipe_leave_permission_rows_byte_identical(env):
    ve = env.ve
    _plant_permission_state(
        ve, USER, consent_given=1, consent_version="permissions-v2",
        permissions={"steward_derivation": True},
    )
    _plant_receipt(ve, USER, old="unset", new="allow")
    _plant_permission_state(
        ve, OTHER, consent_given=1, consent_version="permissions-v2",
        permissions={"steward_derivation": True},
    )
    ve.commit()
    settings_before = _rows(ve, "user_permissions_settings", USER)
    history_before = _rows(ve, "user_permission_stance_history", USER)

    census = S.ve_erasure_census(ve, USER)
    for table in PRESERVED:
        assert table not in census
    assert census["projects"] == 1

    S.ve_erasure_wipe(ve, USER)
    assert _rows(ve, "user_permissions_settings", USER) == settings_before
    assert _rows(ve, "user_permission_stance_history", USER) == history_before
    # Covered rows are still erased; the other user is untouched.
    assert _count(ve, "SELECT COUNT(*) FROM projects WHERE user_id = ?", (USER,)) == 0
    assert _count(ve, "SELECT COUNT(*) FROM projects WHERE user_id = ?", (OTHER,)) == 1
    assert _count(ve, "SELECT COUNT(*) FROM user_permissions_settings WHERE user_id = ?", (OTHER,)) == 1


# ---------------------------------------------------------------------------
# 3. No manufacture
# ---------------------------------------------------------------------------


def test_erasure_creates_no_permission_state(env):
    # The fixture plants no permission rows for USER at all.
    assert _rows(env.ve, "user_permissions_settings", USER) == []
    receipt = env.delete()
    assert all(
        v == "verified" for v in receipt.summary["stores"].values()
    )
    assert _rows(env.ve, "user_permissions_settings", USER) == []
    assert _rows(env.ve, "user_permission_stance_history", USER) == []
    assert candidate_capture_disclosed(USER, connection=env.ve) is False


# ---------------------------------------------------------------------------
# 4. No resurrection — a withdrawn state survives as withdrawn
# ---------------------------------------------------------------------------


def test_withdrawn_consent_survives_erasure_byte_identical(env):
    ve = env.ve
    _plant_permission_state(
        ve, USER, consent_given=0, consent_version="permissions-v2",
        permissions={"steward_derivation": False},
        stances={"steward_derivation": {"stance": "never"}},
    )
    _plant_receipt(ve, USER, old="allow", new="never")
    ve.commit()
    settings_before = _rows(ve, "user_permissions_settings", USER)
    history_before = _rows(ve, "user_permission_stance_history", USER)
    assert candidate_capture_disclosed(USER, connection=ve) is False

    receipt = env.delete()
    assert all(
        v == "verified" for v in receipt.summary["stores"].values()
    )
    assert _rows(ve, "user_permissions_settings", USER) == settings_before
    assert _rows(ve, "user_permission_stance_history", USER) == history_before
    # Still withdrawn: the gate reads the carried row, not a
    # synthesized one, and stays closed.
    assert candidate_capture_disclosed(USER, connection=ve) is False


# ---------------------------------------------------------------------------
# 5. D1 contract by design — standing consent survives, gate stays open
# ---------------------------------------------------------------------------


def test_standing_consent_survives_and_capture_gate_stays_open(env):
    ve = env.ve
    _plant_permission_state(
        ve, USER, consent_given=1, consent_version="permissions-v2",
        permissions={"steward_derivation": True},
    )
    _plant_receipt(ve, USER, old="unset", new="allow")
    ve.commit()
    settings_before = _rows(ve, "user_permissions_settings", USER)
    assert candidate_capture_disclosed(USER, connection=ve) is True

    receipt = env.delete()
    assert all(
        v == "verified" for v in receipt.summary["stores"].values()
    )
    # The covered VE record is gone; the permission state is not.
    assert _count(ve, "SELECT COUNT(*) FROM projects WHERE user_id = ?", (USER,)) == 0
    assert _rows(ve, "user_permissions_settings", USER) == settings_before
    assert _count(ve, "SELECT COUNT(*) FROM user_permission_stance_history WHERE user_id = ?", (USER,)) == 1
    # Post-erasure capture remains lawful under the standing
    # consent — the D1 fresh-capture contract T9 pins.
    assert candidate_capture_disclosed(USER, connection=ve) is True


def test_v1_consent_preserved_but_still_not_disclosed(env):
    """Preservation carries the state as found: a pre-disclosure
    (v1) consent survives the erasure AND still does not
    authorize capture — preservation is not an upgrade."""
    ve = env.ve
    _plant_permission_state(
        ve, USER, consent_given=1, consent_version="permissions-v1",
        permissions={"steward_derivation": True},
    )
    ve.commit()
    assert candidate_capture_disclosed(USER, connection=ve) is False
    env.delete()
    assert _count(ve, "SELECT COUNT(*) FROM user_permissions_settings WHERE user_id = ?", (USER,)) == 1
    assert candidate_capture_disclosed(USER, connection=ve) is False


# ---------------------------------------------------------------------------
# 6. Generation binding
# ---------------------------------------------------------------------------


def test_fresh_operation_binds_the_current_generation(env):
    # Fresh operations bind the current generation — since the
    # /1.10 landing (consolidated erasure correction), the
    # twenty-one-store generation under coverage/10, which
    # carries this amendment's disposition (permission state
    # and receipts preserved through the erasure) forward
    # unchanged. The /1.8 binding itself is pinned by the
    # standing-record tests and the registry assertions below.
    receipt = env.delete()
    assert receipt.summary["coverage"] == erasure_mod.COVERAGE_STATEMENT_V10
    completed = env.reader().completed
    assert completed is not None
    assert completed.scope == "delete:execute/1.10"
    assert completed.scope_version == "1.10"
    assert completed.coverage_id == "coverage/10"


def _standing_record(env, *, operation_id, token, version, stores,
                     coverage_id, statement):
    verified = {name: "verified" for name in stores}
    sha = hashlib.sha256(statement.encode("utf-8")).hexdigest()
    _save_operation_row(
        env.istore, license_id=env.license_id, operation_id=operation_id,
        status="completed", covered_user=USER, erased_at=T_OLD,
        stores=verified, counts={},
        scope_token=token, scope_version=version,
        coverage_id=coverage_id, coverage_sha256=sha,
        source_fingerprint={n: "ab" * 32 for n in stores},
        classification_sha256="cd" * 32,
    )
    records = env.reader()
    assert records.conflict is None
    assert records.completed is not None
    assert records.completed.scope == token
    assert records.completed.coverage_id == coverage_id


def test_standing_v15_record_keeps_its_coverage5_binding(env):
    _standing_record(
        env, operation_id="op-15-done",
        token="delete:execute/1.5", version="1.5",
        stores=SCOPE_S_STORES_V5,
        coverage_id="coverage/5", statement=COVERAGE_STATEMENT_V5,
    )


def test_standing_v16_record_keeps_its_coverage6_binding(env):
    _standing_record(
        env, operation_id="op-16-done",
        token="delete:execute/1.6", version="1.6",
        stores=SCOPE_S_STORES_V6,
        coverage_id="coverage/6", statement=COVERAGE_STATEMENT_V6,
    )


def test_standing_v17_record_keeps_its_coverage7_binding(env):
    _standing_record(
        env, operation_id="op-17-done",
        token="delete:execute/1.7", version="1.7",
        stores=erasure_mod.SCOPE_S_STORES_V7,
        coverage_id="coverage/7", statement=COVERAGE_STATEMENT_V7,
    )


# ---------------------------------------------------------------------------
# 7. Coverage/8 construction — coverage/7 verbatim plus one clause
# ---------------------------------------------------------------------------

#: The amendment's clause, exactly as coverage/8 carries it
#: (the consent-preservation amendment document, §5).
_AMENDMENT_CLAUSE = (
    "your current permission state — the consents you have given "
    "and the standing permissions you have set, in the form you "
    "left them — and the history of your permission decisions, "
    "which is kept as your receipts and is not itself a "
    "permission; this action grants no permission and restores "
    "none, and a permission you have withdrawn stays withdrawn; "
)


def test_coverage8_is_coverage7_plus_the_amendment_clause():
    rebuilt = COVERAGE_STATEMENT_V7.replace(
        "account closure), registry",
        "account closure); " + _AMENDMENT_CLAUSE + "registry",
    )
    assert rebuilt != COVERAGE_STATEMENT_V7
    assert COVERAGE_STATEMENT_V8 == rebuilt
    assert COVERAGE_STATEMENTS["coverage/8"] == COVERAGE_STATEMENT_V8
    # Every earlier statement is preserved under its own id.
    assert COVERAGE_STATEMENTS["coverage/7"] == COVERAGE_STATEMENT_V7
    assert COVERAGE_STATEMENTS["coverage/6"] == COVERAGE_STATEMENT_V6
    assert COVERAGE_STATEMENTS["coverage/5"] == COVERAGE_STATEMENT_V5
    # Current-generation pointers advanced past this amendment
    # at the /1.9 landing (ISP workspace join) and again at the
    # /1.10 landing (consolidated erasure correction): the
    # amendment's own generation keeps its binding below.
    assert erasure_mod.COVERAGE_ID == "coverage/10"
    assert erasure_mod.OPERATION_TOKEN == "delete:execute/1.10"
    gen17 = erasure_mod._GENERATIONS["delete:execute/1.7"]
    assert gen17 == ("1.7", erasure_mod.SCOPE_S_STORES_V7, "coverage/7")
    gen18 = erasure_mod._GENERATIONS["delete:execute/1.8"]
    assert gen18 == ("1.8", erasure_mod.SCOPE_S_STORES_V7, "coverage/8")

"""Temporal Orchestration remediation S4 — governance registration.

The code-only half of S4 (founder's ruling 2026-11-28 §6: the
diagnosis proposal table may remain, with complete governance
registration — register, don't migrate). Pins:

  1. **Schema registration** — ``diagnosis_proposals`` is declared
     in schema.sql with DDL identical to the lazy CREATE in
     ``temporal_diagnosis._ensure_table`` (which remains as the
     safety net for pre-registration databases): the two produce
     the same column set and index, and a schema-built table
     accepts the module's full proposal lifecycle (create →
     compute → approve → supersede → establish, with reads).
  2. **The registration record** — ``GOVERNANCE_REGISTRATION``
     exists with the declared fields, and its erasure/export
     fields match reality: Scope S still covers exactly its
     four stores under coverage/1 with no diagnosis entry, and
     a real takeout bundle is still v1 with no diagnosis content.
     These tests FAIL if coverage is later extended without
     updating the registration — that is their purpose.
  3. **Provenance completeness** — every persisted proposal
     carries user_id and created_at (NOT NULL, written by the
     single insert path); basis is NULL only in the
     pre-computation pending state, approval refuses without
     one, and a decided/established proposal retains the full
     basis fingerprint. (Audit result: no write path can persist
     a decided proposal missing basis — approval is the gate —
     so no fix was needed; these tests pin the invariant.)

Erasure coverage extension and takeout extension are
founder-reserved (a new ruled coverage statement; a takeout
decision) and are deliberately NOT implemented here.

Conventions mirror test_temporal_diagnosis: ALICE = "u1",
kernel anchor 2026-11-02 (a Monday).
"""

from __future__ import annotations

import sqlite3

import pytest

from local_ai.identity import service as ident
from local_ai.identity import erasure
from local_ai.identity.store import IdentityStore
from local_ai.vision_execution import models as M
from local_ai.vision_execution import service as ve_service
from local_ai.vision_execution import storage as S
from local_ai.vision_execution import temporal_diagnosis as TD
from local_ai.vision_execution import temporal_kernel as K

ALICE = "u1"
ANCHOR = "2026-11-02"  # a Monday


@pytest.fixture()
def ve_conn(monkeypatch: pytest.MonkeyPatch):
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    conn.row_factory = sqlite3.Row
    S.init_db(conn)
    monkeypatch.setattr(S, "get_connection", lambda: conn)
    yield conn
    conn.close()


def _world() -> dict:
    """The Tier-shaped world from test_temporal_diagnosis,
    reduced to what the lifecycle needs."""
    person = ve_service.create_person(M.PersonCreate(name="Sam Reyes"), ALICE)
    S.upsert_capacity_profile(
        M.CapacityProfileUpsert(
            person_id=person["id"], weekly_capacity_hours=10.0
        ),
        ALICE,
    )
    tier1 = ve_service.create_project(
        M.ProjectCreate(
            title="Tier 1 — Foundation",
            status="Active",
            owner_id=person["id"],
            estimated_weekly_hours=5,
        ),
        ALICE,
    )
    t1 = ve_service.create_task(
        M.TaskCreate(
            title="Tier 1 core build",
            project_id=tier1["id"],
            estimated_hours=20,
            completion_criteria="core build merged",
        ),
        ALICE,
    )
    tier2 = ve_service.create_project(
        M.ProjectCreate(
            title="Tier 2 — Validation trials",
            status="Draft",
            owner_id=person["id"],
        ),
        ALICE,
    )
    t2a = ve_service.create_task(
        M.TaskCreate(
            title="Design the trials",
            project_id=tier2["id"],
            estimated_hours=10,
            completion_criteria="trial plan recorded",
            dependency_ids=[t1["id"]],
        ),
        ALICE,
    )
    ve_service.create_task(
        M.TaskCreate(
            title="Run the trials",
            project_id=tier2["id"],
            estimated_hours=15,
            completion_criteria="trial results recorded",
            dependency_ids=[t2a["id"]],
        ),
        ALICE,
    )
    return {"person": person, "tier2": tier2}


def _columns(conn) -> dict[str, tuple]:
    """PRAGMA table_info as {name: (type, notnull, dflt, pk)}."""
    return {
        r[1]: (r[2], r[3], r[4], r[5])
        for r in conn.execute("PRAGMA table_info(diagnosis_proposals)")
    }


def _indexes(conn) -> set[str]:
    return {
        r[1] for r in conn.execute("PRAGMA index_list(diagnosis_proposals)")
    }


# ---------------------------------------------------------------------------
# 1. Schema registration
# ---------------------------------------------------------------------------


def test_schema_registers_diagnosis_proposals(ve_conn):
    """A fresh schema-built database has the table before any
    diagnosis code runs — registration, not lazy creation."""
    row = ve_conn.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' "
        "AND name = 'diagnosis_proposals'"
    ).fetchone()
    assert row is not None


def test_schema_and_lazy_ddl_produce_the_same_table():
    """schema.sql's DDL and _ensure_table's lazy CREATE yield the
    same column set (names, types, nullability, defaults, PK) and
    the same index — the registration must not drift from the
    safety net."""
    schema_conn = sqlite3.connect(":memory:", check_same_thread=False)
    schema_conn.row_factory = sqlite3.Row
    S.init_db(schema_conn)

    lazy_conn = sqlite3.connect(":memory:", check_same_thread=False)
    lazy_conn.row_factory = sqlite3.Row
    TD._ensure_table(lazy_conn)

    try:
        assert _columns(schema_conn) == _columns(lazy_conn)
        assert "idx_diagnosis_proposals_user_project" in _indexes(schema_conn)
        assert _indexes(schema_conn) == _indexes(lazy_conn)
    finally:
        schema_conn.close()
        lazy_conn.close()


def test_full_lifecycle_on_schema_built_table(ve_conn):
    """Create → compute → approve → supersede → establish, plus
    the read paths, all against the schema-built table."""
    world = _world()
    project_id = world["tier2"]["id"]

    v1 = TD.assemble_diagnosis(ALICE, project_id)
    assert v1["version"] == 1 and v1["state"] == "pending"
    v1 = TD.compute_diagnosis_arrangement(ALICE, v1["id"], start_week=ANCHOR)
    TD.approve_diagnosis_proposal(ALICE, v1["id"])
    v1 = TD.get_diagnosis_proposal(ALICE, v1["id"])
    assert v1["state"] == "approved"

    # A fresh assembly supersedes the approved version.
    v2 = TD.assemble_diagnosis(ALICE, project_id)
    assert v2["version"] == 2 and v2["supersedes_id"] == v1["id"]
    v1_after = TD.get_diagnosis_proposal(ALICE, v1["id"])
    assert v1_after["state"] == "superseded"

    v2 = TD.compute_diagnosis_arrangement(ALICE, v2["id"], start_week=ANCHOR)
    TD.approve_diagnosis_proposal(ALICE, v2["id"])
    report = TD.establish_diagnosis_proposal(ALICE, v2["id"])
    assert report is not None
    v2_after = TD.get_diagnosis_proposal(ALICE, v2["id"])
    assert v2_after["state"] in ("established", "partially_established")
    assert v2_after["establishment"]

    versions = TD.list_diagnosis_proposals(ALICE, project_id)
    assert [p["version"] for p in versions] == [1, 2]
    latest = TD.latest_diagnosis_proposal(ALICE, project_id)
    assert latest["id"] == v2["id"]


# ---------------------------------------------------------------------------
# 2. The governance registration record — presence and honesty
# ---------------------------------------------------------------------------


def test_registration_record_is_complete():
    reg = TD.GOVERNANCE_REGISTRATION
    assert set(reg) == {
        "store",
        "database",
        "owner_module",
        "purpose",
        "provenance_fields",
        "retention",
        "training_eligibility",
        "erasure_coverage",
        "export_coverage",
    }
    assert reg["store"] == "diagnosis_proposals"
    assert reg["database"] == "vision_execution"
    assert reg["owner_module"] == "local_ai.vision_execution.temporal_diagnosis"
    assert reg["retention"] == "account lifetime; no independent TTL"
    assert reg["training_eligibility"].startswith("not_eligible")
    provenance = " ".join(reg["provenance_fields"])
    for field in (
        "user_id",
        "basis",
        "created_at",
        "updated_at",
        "decided_at",
        "approval_decision_id",
        "supersedes_id",
    ):
        assert field in provenance


def test_registration_erasure_claim_matches_reality():
    """The registration declares Scope S non-coverage. If Scope S
    is ever extended — a new store, a new coverage id, a diagnosis
    entry — this fails until the registration is updated to say
    so. (Extending coverage itself requires a new ruled coverage
    statement and is not done here.)"""
    reg = TD.GOVERNANCE_REGISTRATION
    assert "diagnosis_proposals" not in erasure.SCOPE_S_STORES
    assert set(erasure.SCOPE_S_STORES) == {
        "presence",
        "narrative",
        "observations",
        "identity",
    }
    assert erasure.COVERAGE_ID == "coverage/1"
    assert "coverage/1" in reg["erasure_coverage"]
    assert "not covered" in reg["erasure_coverage"]


class _EmptyPresenceStore:
    """build_takeout's presence seam, emptied."""

    def list_signals(self, status=None):
        return []

    def list_sessions(self):
        return []


def test_registration_export_claim_matches_reality(tmp_path, monkeypatch):
    """The registration declares takeout non-inclusion. A real
    takeout bundle is still v1 and carries no diagnosis content;
    if takeout is ever extended, this fails until the
    registration is updated."""
    monkeypatch.setenv("ZENAF_DATA_DIR", str(tmp_path / "zenaf-data"))
    store = IdentityStore()
    try:
        ident.issue_license("tester", store=store)
        bundle = ident.build_takeout(
            store=store, presence_store=_EmptyPresenceStore()
        )
    finally:
        store.close()
    assert bundle["takeout_version"] == 1
    assert not any("diagnosis" in key for key in bundle)
    assert not any("diagnosis" in key for key in bundle["counts"])
    reg = TD.GOVERNANCE_REGISTRATION
    assert reg["export_coverage"] == "not included in takeout v1"


# ---------------------------------------------------------------------------
# 3. Provenance completeness
# ---------------------------------------------------------------------------


def test_fresh_proposal_carries_identity_and_timestamps(ve_conn):
    world = _world()
    proposal = TD.assemble_diagnosis(ALICE, world["tier2"]["id"])
    assert proposal["user_id"] == ALICE
    assert proposal["created_at"]
    assert proposal["updated_at"] == proposal["created_at"]
    # Pre-computation pending state: no arrangement has run, so
    # there is legitimately no basis yet — the basis is the
    # computation's fingerprint, and it does not exist before the
    # computation. The gate is approval (next test).
    assert proposal["basis"] is None
    assert proposal["arrangement"] is None


def test_approval_refuses_without_basis(ve_conn):
    world = _world()
    proposal = TD.assemble_diagnosis(ALICE, world["tier2"]["id"])
    with pytest.raises(TD.DiagnosisConflict):
        TD.approve_diagnosis_proposal(ALICE, proposal["id"])


def test_computed_proposal_carries_full_basis(ve_conn):
    world = _world()
    proposal = TD.assemble_diagnosis(ALICE, world["tier2"]["id"])
    proposal = TD.compute_diagnosis_arrangement(
        ALICE, proposal["id"], start_week=ANCHOR
    )
    basis = proposal["basis"]
    assert basis is not None
    for key in (
        "fold_seq",
        "assumption_set_id",
        "kernel_version",
        "algo_settings_hash",
        "entity_version_vector",
        "temporal_snapshot",
    ):
        assert key in basis
    assert basis["kernel_version"] == K.KERNEL_VERSION


def test_decided_and_established_proposals_retain_basis(ve_conn):
    world = _world()
    proposal = TD.assemble_diagnosis(ALICE, world["tier2"]["id"])
    proposal = TD.compute_diagnosis_arrangement(
        ALICE, proposal["id"], start_week=ANCHOR
    )
    TD.approve_diagnosis_proposal(ALICE, proposal["id"])
    decided = TD.get_diagnosis_proposal(ALICE, proposal["id"])
    assert decided["state"] == "approved"
    assert decided["decided_at"]
    assert decided["approval_decision_id"]
    assert decided["basis"] == proposal["basis"]

    TD.establish_diagnosis_proposal(ALICE, proposal["id"])
    established = TD.get_diagnosis_proposal(ALICE, proposal["id"])
    assert established["state"] in ("established", "partially_established")
    assert established["basis"] == proposal["basis"]

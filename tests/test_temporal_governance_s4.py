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
     fields match reality. As landed with the code-only half,
     these tests pinned NON-coverage (four stores, coverage/1,
     takeout v1) and were designed to fail the moment coverage
     was extended; the S4 governance completion (founder's
     rulings 2026-11-28: whole-VE-store erasure coverage under
     coverage/2, takeout extended) has now landed, and the tests
     pin the NEW truth with the same tripwire character: they
     FAIL if coverage or export drifts again without the
     registration being updated to say so.
  3. **Provenance completeness** — every persisted proposal
     carries user_id and created_at (NOT NULL, written by the
     single insert path); basis is NULL only in the
     pre-computation pending state, approval refuses without
     one, and a decided/established proposal retains the full
     basis fingerprint. (Audit result: no write path can persist
     a decided proposal missing basis — approval is the gate —
     so no fix was needed; these tests pin the invariant.)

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
    """The registration declares Scope S coverage under the
    current generation. This test originally pinned
    NON-coverage and was designed to fail at exactly the moment
    coverage was extended; the S4 governance completion extended
    it (coverage/2, founder's ruling 2026-11-28) and the A2
    durable transport extended it again (coverage/3, six-store,
    founder's ruling 2026-11-29) and the character-development
    join extended it once more (coverage/4, seven-store,
    founder's ruling 2026-11-29) and Foundation A composed it
    again (coverage/5, eight-store, Gate B 2026-11-29) and
    Governance Completion Step 2 composed it again (coverage/6,
    twelve-store, 2026-12-07) and Step 2's derivative closure
    composed it once more (coverage/7, fifteen-store,
    2026-12-07) and the consent-preservation amendment bound
    the same manifest under coverage/8 (founder's ruling
    2026-12-07) and the ISP workspace join composed it once
    more (coverage/9, sixteen-store, founder's ruling
    2026-12-10) and the consolidated erasure correction
    composed it once more (coverage/10, twenty-one-store,
    founder's determinations 2026-12-10), the
    registration updated in the same stroke each time, and this
    test now pins the
    covered truth — it fails again if the store set, the
    coverage id, or the VE table classification drifts without
    the registration following."""
    reg = TD.GOVERNANCE_REGISTRATION
    assert set(erasure.SCOPE_S_STORES) == {
        "presence",
        "narrative",
        "observations",
        "conversations",
        "meetings",
        "chalk",
        "followthrough",
        "feedback",
        "vision_execution",
        "activity",
        "development",
        "personality",
        "agent_intake",
        "isp_docgen",
        "palace_layout",
        "twigs",
        "you_profile",
        "pipeline",
        "build_room",
        "provenance",
        "identity",
    }
    assert erasure.COVERAGE_ID == "coverage/10"
    assert "coverage/10" in reg["erasure_coverage"]
    assert "not covered" not in reg["erasure_coverage"]
    # The diagnosis table is a covered table of the VE store in
    # the store's own classification — the registration's claim
    # is the store's fact, not an aspiration.
    from local_ai.vision_execution import storage as ve_storage

    assert "diagnosis_proposals" in ve_storage.ERASURE_COVERED_TABLES


class _EmptyPresenceStore:
    """build_takeout's presence seam, emptied."""

    def list_signals(self, status=None):
        return []

    def list_sessions(self):
        return []


def test_registration_export_claim_matches_reality(
    tmp_path, monkeypatch, ve_conn
):
    """The registration declares takeout inclusion. This test
    originally pinned non-inclusion in v1 and was designed to
    fail when takeout was extended; the S4 governance completion
    extended it (takeout v2, founder's ruling 2026-11-28) and
    the A2 durable transport extended it again (takeout v3,
    2026-11-29), and the test now pins the included truth
    against a real bundle carrying a real diagnosis proposal —
    it fails again if the export drifts without the
    registration following."""
    monkeypatch.setenv("ZENAF_DATA_DIR", str(tmp_path / "zenaf-data"))
    world = _world()
    proposal = TD.assemble_diagnosis(ALICE, world["tier2"]["id"])
    store = IdentityStore()
    try:
        ident.issue_license("tester", store=store)
        bundle = ident.build_takeout(
            store=store,
            presence_store=_EmptyPresenceStore(),
            requesting_user_id=ALICE,
            owner_resolver=lambda: ALICE,
        )
    finally:
        store.close()
    assert bundle["takeout_version"] == 3
    section = bundle["vision_execution"]
    exported = {p["id"] for p in section["diagnosis_proposals"]}
    assert proposal["id"] in exported
    assert bundle["counts"]["vision_execution"]["diagnosis_proposals"] == 1
    reg = TD.GOVERNANCE_REGISTRATION
    assert "takeout v3" in reg["export_coverage"]
    assert "not included" not in reg["export_coverage"]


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

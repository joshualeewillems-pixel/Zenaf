"""Stage 2 PR 3c, commit 1 — prioritization composition.

Neither the diagnosis construction nor the conversational
standing reads composed over RECORDED DECISIONS: a diagnosis was
built from project + tasks + capacity + gap inventory, and the
standing surfaces read proposals and the fold, while the owner's
decisions log — the record of what was actually decided — reached
neither. This suite pins the one shared derivation that closes
the gap (``temporal_diagnosis.recorded_decision_summaries``):

  1. the derivation is project-scoped when a project is given
     (entity_type "project" + entity_id), portfolio-scoped (the
     owner's recent decisions across entities) when not, bounded
     by its limit, owner-scoped, and METADATA ONLY — no snapshot
     contents ride along;
  2. a diagnosis built from the record carries
     ``recorded_decisions`` when decisions exist for the project,
     and does not carry the key when none do;
  3. ``temporal.standing`` surfaces the decisions in BOTH project
     sub-branches (latest-proposal and fold-based) and in the
     portfolio branch — in the detail dict and as a bounded
     seat-text clause (type + date, max 5);
  4. HARD INVARIANT: with no decisions in scope, the seat text is
     byte-identical to the pre-composition text and the detail
     carries no ``recorded_decisions`` key.

Conventions mirror test_capability_access: ALICE = "u1" (owner);
the VE store is an in-memory connection. No real provider calls.
"""

from __future__ import annotations

import sqlite3

import pytest

from local_ai.conversation import capability_access as CA
from local_ai.vision_execution import models as M
from local_ai.vision_execution import service as ve_service
from local_ai.vision_execution import storage as S
from local_ai.vision_execution import temporal_diagnosis as TD
from local_ai.vision_execution import temporal_standing as T

ALICE = "u1"
BOB = "u2"

_SUMMARY_KEYS = {"id", "decision_type", "created_at", "entity_type", "entity_id"}


@pytest.fixture()
def ve_conn(monkeypatch: pytest.MonkeyPatch):
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    conn.row_factory = sqlite3.Row
    S.init_db(conn)
    monkeypatch.setattr(S, "get_connection", lambda: conn)
    yield conn
    conn.close()


def _world() -> dict:
    """One person with capacity and one Active project with a
    task (no diagnosis proposal until a test assembles one)."""
    person = ve_service.create_person(M.PersonCreate(name="Sam Reyes"), ALICE)
    S.upsert_capacity_profile(
        M.CapacityProfileUpsert(
            person_id=person["id"], weekly_capacity_hours=10
        ),
        ALICE,
    )
    project = ve_service.create_project(
        M.ProjectCreate(
            title="Composed undertaking",
            status="Active",
            owner_id=person["id"],
            estimated_weekly_hours=5,
        ),
        ALICE,
    )
    ve_service.create_task(
        M.TaskCreate(
            title="Core work",
            project_id=project["id"],
            estimated_hours=20,
            completion_criteria="core work merged",
        ),
        ALICE,
    )
    return {"person": person, "project": project}


def _decision(
    entity_id: str,
    decision_type: str,
    *,
    entity_type: str = "project",
    user_id: str = ALICE,
) -> dict:
    return S.create_decision(
        M.DecisionCreate(
            user_id=user_id,
            entity_type=entity_type,
            entity_id=entity_id,
            decision_type=decision_type,
            ai_proposal_snapshot={"proposal": "snapshot contents"},
            final_values_snapshot={"final": "snapshot contents"},
        )
    )


def _span(project_id: str) -> None:
    T.record_span(
        ALICE,
        project_id,
        {
            "start": "2026-10-20",
            "end": "2026-12-01",
            "origin": "evidence-recovered",
            "standing": "evidence-recovered envelope",
            "role": "window",
            "effort": {"kind": "exact", "hours": 12.0},
            "basis": ["recorded task due dates 2026-12-01"],
            "method": "evidence recovery over recorded task due dates",
        },
    )


# ---------------------------------------------------------------------------
# 1. the shared derivation
# ---------------------------------------------------------------------------


def test_summaries_project_scope_is_metadata_only(ve_conn):
    w = _world()
    pid = w["project"]["id"]
    other = ve_service.create_project(
        M.ProjectCreate(title="Other", status="Active"), ALICE
    )
    _decision(pid, "priority_change")
    _decision(pid, "initiative_approved")
    _decision(other["id"], "priority_change")
    _decision(pid, "priority_change", entity_type="task")
    _decision(pid, "priority_change", user_id=BOB)

    out = TD.recorded_decision_summaries(ALICE, pid)
    assert len(out) == 2
    assert {d["decision_type"] for d in out} == {
        "priority_change",
        "initiative_approved",
    }
    for d in out:
        # Bounded metadata shape — exactly the five keys, and no
        # snapshot contents under any name.
        assert set(d.keys()) == _SUMMARY_KEYS
        assert d["entity_type"] == "project"
        assert d["entity_id"] == pid
        assert "snapshot" not in str(d).lower()


def test_summaries_portfolio_scope_and_limit(ve_conn):
    w = _world()
    pid = w["project"]["id"]
    for i in range(4):
        _decision(pid, f"project_decision_{i}")
    for i in range(3):
        _decision(f"initiative-{i}", "initiative_approved",
                  entity_type="initiative")

    out = TD.recorded_decision_summaries(ALICE)
    assert len(out) == 5  # the derivation's default bound
    assert {d["entity_type"] for d in out} == {"project", "initiative"}
    assert len(TD.recorded_decision_summaries(ALICE, limit=2)) == 2
    assert TD.recorded_decision_summaries(BOB) == []


def test_summaries_empty_when_no_decisions(ve_conn):
    w = _world()
    assert TD.recorded_decision_summaries(ALICE, w["project"]["id"]) == []
    assert TD.recorded_decision_summaries(ALICE) == []


# ---------------------------------------------------------------------------
# 2. the built diagnosis composes over the decisions
# ---------------------------------------------------------------------------


def test_built_diagnosis_carries_recorded_decisions(ve_conn):
    w = _world()
    pid = w["project"]["id"]
    _decision(pid, "priority_change")

    diagnosis = TD.build_diagnosis_from_record(ALICE, pid)
    assert diagnosis["recorded_decisions"] == TD.recorded_decision_summaries(
        ALICE, pid
    )
    assert diagnosis["recorded_decisions"][0]["decision_type"] == (
        "priority_change"
    )
    # The persisted proposal carries the same composition.
    proposal = TD.assemble_diagnosis(ALICE, pid)
    assert proposal["diagnosis"]["recorded_decisions"] == (
        diagnosis["recorded_decisions"]
    )


def test_built_diagnosis_without_decisions_has_no_key(ve_conn):
    w = _world()
    diagnosis = TD.build_diagnosis_from_record(ALICE, w["project"]["id"])
    assert "recorded_decisions" not in diagnosis


# ---------------------------------------------------------------------------
# 3 + 4. the standing reads: composed when present, identical when absent
# ---------------------------------------------------------------------------


def test_standing_proposal_branch_includes_recorded_decisions(ve_conn):
    w = _world()
    pid = w["project"]["id"]
    _decision(pid, "priority_change")
    TD.assemble_diagnosis(ALICE, pid)

    out = CA.execute_capability(
        ALICE, "mentor", "temporal.standing", {"project_id": pid}
    )
    assert out["status"] == "ok"
    assert out["detail"]["source"] == "diagnosis_proposal"
    recorded = out["detail"]["recorded_decisions"]
    assert [d["decision_type"] for d in recorded] == ["priority_change"]
    assert "Recorded decisions in scope: priority_change" in (
        out["summary_text"]
    )


def test_standing_fold_branch_includes_recorded_decisions(ve_conn):
    w = _world()
    pid = w["project"]["id"]
    _span(pid)
    _decision(pid, "initiative_approved")

    out = CA.execute_capability(
        ALICE, "mentor", "temporal.standing", {"project_id": pid}
    )
    assert out["status"] == "ok"
    assert out["detail"]["source"] == "standing_fold"
    assert "No diagnosis is recorded" in out["summary_text"]
    recorded = out["detail"]["recorded_decisions"]
    # Recording the span itself wrote a temporal_span_recorded
    # decision against the project (the fold is decision-derived);
    # composition surfaces the whole in-scope log, unfiltered.
    assert {d["decision_type"] for d in recorded} == {
        "initiative_approved",
        "temporal_span_recorded",
    }
    assert "Recorded decisions in scope:" in out["summary_text"]
    assert "initiative_approved" in out["summary_text"]


def test_portfolio_standing_includes_recorded_decisions(ve_conn):
    w = _world()
    pid = w["project"]["id"]
    _span(pid)
    _decision(pid, "priority_change")

    out = CA.execute_capability(ALICE, "mentor", "temporal.standing", {})
    assert out["status"] == "ok"
    assert out["detail"]["source"] == "standing_fold_portfolio"
    recorded = out["detail"]["recorded_decisions"]
    assert {d["decision_type"] for d in recorded} == {
        "priority_change",
        "temporal_span_recorded",
    }
    assert "Recorded decisions in scope:" in out["summary_text"]
    assert "priority_change" in out["summary_text"]


def test_standing_text_unchanged_when_no_decisions(ve_conn):
    # NOTE: this world records no span — recording one writes a
    # temporal_span_recorded decision, which IS a recorded
    # decision in scope. Assembly alone writes no decision.
    w = _world()
    pid = w["project"]["id"]
    TD.assemble_diagnosis(ALICE, pid)
    assert S.list_decisions(ALICE) == []

    proposal_branch = CA.execute_capability(
        ALICE, "mentor", "temporal.standing", {"project_id": pid}
    )
    assert proposal_branch["detail"]["source"] == "diagnosis_proposal"
    assert "recorded_decisions" not in proposal_branch["detail"]
    assert "Recorded decisions" not in proposal_branch["summary_text"]

    bare = ve_service.create_project(
        M.ProjectCreate(title="Bare", status="Active"), ALICE
    )
    fold_branch = CA.execute_capability(
        ALICE, "mentor", "temporal.standing", {"project_id": bare["id"]}
    )
    assert fold_branch["detail"]["source"] == "standing_fold"
    assert "recorded_decisions" not in fold_branch["detail"]
    assert "Recorded decisions" not in fold_branch["summary_text"]

    portfolio = CA.execute_capability(ALICE, "mentor", "temporal.standing", {})
    assert "recorded_decisions" not in portfolio["detail"]
    assert "Recorded decisions" not in portfolio["summary_text"]


def test_empty_portfolio_text_is_byte_identical(ve_conn):
    """The empty-portfolio sentence is pinned byte-for-byte: with
    nothing recorded at all, composition changes nothing."""
    out = CA.execute_capability(ALICE, "mentor", "temporal.standing", {})
    assert out["status"] == "ok"
    assert out["summary_text"] == (
        f"Portfolio standing at fold {out['basis']['fold_seq']}: "
        "nothing is recorded yet — no spans, no allocations, "
        "no capacity profile."
    )
    assert "recorded_decisions" not in out["detail"]

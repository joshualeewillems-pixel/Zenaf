"""Remediation S7 — the uncertainty-inquiry loop.

Founder direction (2026-11-28 13:23 PT): a kernel unknown must
inform further inquiry rather than terminate it. The seat
investigates the uncertainty, develops supported provisional
estimates, identifies what remains genuinely unknown, and
recalculates — the visitor is not required to manually supply
intelligence the seat can reasonably develop.

Pinned here, over a fixture world whose target project has NO
recorded diagnosis (the production state the gap was found in)
and two tasks with unknown effort:

  a. temporal.hypothetical computes over a TRANSIENT in-memory
     assembly of the current record — status ok, source and
     basis marked transient_assembly, the summary plainly
     provisional — and persists NOTHING (proposal, decision,
     task, and project counts identical; no proposal exists
     afterwards);
  b. effort deltas bite on unknown-effort tasks: a recompute
     whose deltas resolve every unresolved task returns a
     bounded finish; the result detail flags exactly those
     estimates as provisional (delta-supplied), and the record
     itself still holds no estimates afterwards;
  c. unresolved identities ride both paths: the transient
     hypothetical and the recorded standing/hypothetical name
     the unresolved tasks ({id, title}, count field kept), and
     the recorded path's basis carries no transient marks;
  d. the accumulation gate still refuses diagnose/correct
     exactly as before — the transient path is not a way around
     it.

Conventions mirror test_capability_access: ALICE = "u1" (owner);
the VE store is an in-memory connection. No model calls.
"""

from __future__ import annotations

import sqlite3

import pytest

from local_ai.conversation import capability_access as CA
from local_ai.conversation import context_preparation as CP
from local_ai.vision_execution import models as M
from local_ai.vision_execution import service as ve_service
from local_ai.vision_execution import storage as S
from local_ai.vision_execution import temporal_diagnosis as TD

ALICE = "u1"


@pytest.fixture()
def ve_conn(monkeypatch: pytest.MonkeyPatch):
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    conn.row_factory = sqlite3.Row
    S.init_db(conn)
    monkeypatch.setattr(S, "get_connection", lambda: conn)
    yield conn
    conn.close()


def _world() -> dict:
    """One person (10 h/week recorded capacity) and one project
    with NO diagnosis: one estimated task and two tasks whose
    effort is unknown, the second gated behind the first."""
    person = ve_service.create_person(M.PersonCreate(name="Sam Reyes"), ALICE)
    S.upsert_capacity_profile(
        M.CapacityProfileUpsert(
            person_id=person["id"], weekly_capacity_hours=10.0
        ),
        ALICE,
    )
    project = ve_service.create_project(
        M.ProjectCreate(
            title="Tier 2 — Validation trials",
            status="Draft",
            owner_id=person["id"],
        ),
        ALICE,
    )
    plan = ve_service.create_task(
        M.TaskCreate(
            title="Design the trials",
            project_id=project["id"],
            estimated_hours=10,
            completion_criteria="trial plan recorded",
        ),
        ALICE,
    )
    probe = ve_service.create_task(
        M.TaskCreate(
            title="Probe the platform question",
            project_id=project["id"],
            estimated_hours=None,
            completion_criteria="platform position recorded",
        ),
        ALICE,
    )
    run = ve_service.create_task(
        M.TaskCreate(
            title="Run the trials",
            project_id=project["id"],
            estimated_hours=None,
            completion_criteria="trial results recorded",
            dependency_ids=[probe["id"]],
        ),
        ALICE,
    )
    return {"person": person, "project": project, "plan": plan,
            "probe": probe, "run": run}


def _counts(conn) -> dict[str, int]:
    return {
        table: conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        for table in ("diagnosis_proposals", "decisions", "tasks", "projects")
    }


# ---------------------------------------------------------------------------
# a. transient computation: computes, marks itself, persists nothing
# ---------------------------------------------------------------------------


def test_transient_hypothetical_computes_and_persists_nothing(ve_conn):
    w = _world()
    pid = w["project"]["id"]
    before = _counts(ve_conn)
    out = CA.execute_capability(
        ALICE, "champion", "temporal.hypothetical", {"project_id": pid}
    )
    assert out["status"] == "ok"
    assert out["detail"]["source"] == "transient_assembly"
    assert out["basis"]["source"] == "transient_assembly"
    # The summary states the standing plainly: transient,
    # provisional, nothing recorded — and the finish is still
    # honestly unknown (the inquiry loop starts from the truth).
    assert "transient assembly" in out["summary_text"]
    assert "nothing was recorded" in out["summary_text"]
    assert "finish unknown" in out["summary_text"]
    # Zero persistence, at count level across the store's
    # governed tables.
    assert _counts(ve_conn) == before
    assert TD.latest_diagnosis_proposal(ALICE, pid) is None
    # The context-preparation seam reports the same source.
    direct = CP.temporal_recompute(ALICE, pid)
    assert direct is not None
    assert direct["base"]["kind"] == "transient_assembly"
    assert _counts(ve_conn) == before


# ---------------------------------------------------------------------------
# b. provisional estimates bite: deltas resolve unknown-effort tasks
# ---------------------------------------------------------------------------


def test_provisional_effort_deltas_bound_the_finish(ve_conn):
    w = _world()
    pid = w["project"]["id"]
    baseline = CP.temporal_recompute(ALICE, pid)
    assert baseline is not None
    earliest = baseline["target"]["earliest_found"]
    assert earliest["elapsed_weeks"] is None
    assert set(earliest["unresolved_task_ids"]) == {
        w["probe"]["id"],
        w["run"]["id"],
    }

    deltas = {"effort": {w["probe"]["id"]: 20, w["run"]["id"]: 5}}
    out = CA.execute_capability(
        ALICE,
        "champion",
        "temporal.hypothetical",
        {"project_id": pid, "deltas": deltas},
    )
    assert out["status"] == "ok"
    # Every unresolved task resolved by the deltas: bounded finish.
    assert out["detail"]["elapsed_weeks"] is not None
    assert out["detail"]["finish_boundary"] is not None
    assert out["detail"]["unresolved_tasks"] == []
    # The delta-supplied estimates are flagged provisional, by
    # identity — distinct from the recorded figures.
    provisional = {
        p["id"]: p["title"] for p in out["detail"]["provisional_estimates"]
    }
    assert provisional == {
        w["probe"]["id"]: "Probe the platform question",
        w["run"]["id"]: "Run the trials",
    }
    assert "provisional estimates" in out["summary_text"]
    # The deltas were scenario state only: the record still holds
    # no estimates, and still no diagnosis exists.
    tasks = {t["id"]: t for t in S.list_tasks(ALICE, project_id=pid)}
    assert tasks[w["probe"]["id"]]["estimated_hours"] is None
    assert tasks[w["run"]["id"]]["estimated_hours"] is None
    assert TD.latest_diagnosis_proposal(ALICE, pid) is None


# ---------------------------------------------------------------------------
# c. unresolved identities on both paths
# ---------------------------------------------------------------------------


def test_unresolved_identities_on_transient_and_recorded_paths(ve_conn):
    w = _world()
    pid = w["project"]["id"]
    expected = {
        w["probe"]["id"]: "Probe the platform question",
        w["run"]["id"]: "Run the trials",
    }

    transient = CA.execute_capability(
        ALICE, "mentor", "temporal.hypothetical", {"project_id": pid}
    )
    assert transient["detail"]["unresolved_task_ids"] == 2
    assert {
        u["id"]: u["title"] for u in transient["detail"]["unresolved_tasks"]
    } == expected
    assert "Probe the platform question" in transient["summary_text"]

    # Record the diagnosis and compute it: standing names the
    # same unresolved tasks from the stored arrangement.
    proposal = TD.assemble_diagnosis(ALICE, pid)
    TD.compute_diagnosis_arrangement(ALICE, proposal["id"])
    standing = CA.execute_capability(
        ALICE, "mentor", "temporal.standing", {"project_id": pid}
    )
    assert standing["detail"]["source"] == "diagnosis_proposal"
    assert standing["detail"]["unresolved_task_ids"] == 2
    assert {
        u["id"]: u["title"] for u in standing["detail"]["unresolved_tasks"]
    } == expected
    assert "Run the trials" in standing["summary_text"]

    # The recorded hypothetical: identities ride it too, and its
    # basis carries no transient marks (recorded-path shape kept).
    recorded = CA.execute_capability(
        ALICE, "mentor", "temporal.hypothetical", {"project_id": pid}
    )
    assert recorded["detail"]["source"] == "temporal_recompute"
    assert "source" not in (recorded["basis"] or {})
    assert {
        u["id"]: u["title"] for u in recorded["detail"]["unresolved_tasks"]
    } == expected


# ---------------------------------------------------------------------------
# d. the gate is untouched: transient computation is not a way around it
# ---------------------------------------------------------------------------


def test_accumulation_gate_still_refuses_writes(ve_conn, monkeypatch):
    # Explicit "0": since the 2026-12-02 gate flip an unset env
    # defaults open, so the closed gate this test pins must be
    # requested explicitly.
    monkeypatch.setenv(CA.DIAGNOSIS_ACCUMULATION_ENV, "0")
    w = _world()
    before = _counts(ve_conn)
    diagnosed = CA.execute_capability(
        ALICE,
        "champion",
        "temporal.diagnose",
        {"project_id": w["project"]["id"]},
    )
    assert diagnosed["status"] == "refused"
    corrected = CA.execute_capability(
        ALICE,
        "champion",
        "temporal.correct",
        {
            "project_id": w["project"]["id"],
            "patch": {"goal": {"brief": "changed"}},
            "visitor_words": "the visitor's exact words",
        },
    )
    assert corrected["status"] == "refused"
    assert _counts(ve_conn) == before


# ---------------------------------------------------------------------------
# the advertisement carries the inquiry discipline
# ---------------------------------------------------------------------------


def test_advertisement_carries_the_inquiry_discipline():
    text = CA.CAPABILITY_ADVERTISEMENT
    # Computing needs no recorded diagnosis, and records nothing.
    assert "assembles one transiently" in text
    assert "computing records nothing" in text
    # An unknown is an inquiry target; provisional estimates are
    # developed from the undertaking's own evidence and passed
    # back as effort deltas; the genuinely unknown is reported.
    assert "not dead ends" in text
    assert "provisional estimates" in text
    assert '"effort"' in text
    assert "genuinely unknown" in text
    # The visitor is not made the estimation department.
    assert "do not ask the visitor to supply estimates" in text

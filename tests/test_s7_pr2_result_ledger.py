"""Result intelligibility + arrangement identity (remediation S7
PR2: K2 input ledger, K3 vocabulary, K6 pass separation).

Every computation summary states its input ledger in both
directions — what was applied AND what was not, what the seat
supplied AND that nothing was supplied — labels each figure with
the computational pass that produced it, and names displaced
projects instead of counting them. Arrangement identity is
stamped where approval and establishment record it, from fields
that already exist.

Gates pinned here:

  L1 Transient hypothetical, zero deltas: the summary carries the
     explicit no-deltas sentence, the capacity used, and settings
     named as the record's. With deltas: applied sections are
     enumerated and settings named as stated this turn.
  L2 An unknown delta key + an unknown task id + a rate for an
     unknown project are all named as not applied; the valid
     remainder still computes.
  L3 Displacement names the displaced projects; names and count
     agree with the detail's per-project entries.
  L4 The transient summary never calls the computation
     "provisional"; the word attaches only to supplied estimates.
  L5 When the advancing and sustainable finishes differ, the
     summary shows both, each with its pass label.
  L6 Approval stamps both labeled finishes + the sustainable
     status into the approval decision's final snapshot;
     establishment stamps every allocation snapshot with the
     report's pass_used.

Conventions mirror test_temporal_weekly_rate: ALICE = "u1";
kernel dates pinned via start_week 2026-11-02 (a Monday) where a
computation is driven directly.
"""

from __future__ import annotations

import sqlite3

import pytest

from local_ai.conversation import capability_access as CA
from local_ai.vision_execution import models as M
from local_ai.vision_execution import service as ve_service
from local_ai.vision_execution import storage as S
from local_ai.vision_execution import temporal_diagnosis as TD
from local_ai.vision_execution import temporal_scenario as TS
from local_ai.vision_execution import temporal_standing as T

ALICE = "u1"
ANCHOR = "2026-11-02"  # a Monday
TIER2_HOURS = [4, 4, 3, 3, 3, 3, 5]  # 25h over 7 tasks


@pytest.fixture()
def ve_conn(monkeypatch: pytest.MonkeyPatch):
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    conn.row_factory = sqlite3.Row
    S.init_db(conn)
    monkeypatch.setattr(S, "get_connection", lambda: conn)
    yield conn
    conn.close()


def _person(capacity: float = 25.0) -> dict:
    person = ve_service.create_person(M.PersonCreate(name="Sam Reyes"), ALICE)
    S.upsert_capacity_profile(
        M.CapacityProfileUpsert(
            person_id=person["id"], weekly_capacity_hours=capacity
        ),
        ALICE,
    )
    return person


def _project(person: dict, title: str, status: str = "Draft") -> dict:
    return ve_service.create_project(
        M.ProjectCreate(title=title, status=status, owner_id=person["id"]),
        ALICE,
    )


def _task(project: dict, title: str, hours: float | None) -> dict:
    return ve_service.create_task(
        M.TaskCreate(
            title=title,
            project_id=project["id"],
            estimated_hours=hours,
            completion_criteria="recorded",
        ),
        ALICE,
    )


def _tier2_world(capacity: float = 25.0) -> dict:
    """One person; one Draft project whose 7 tasks total 25h —
    the Tier 2 / U1 shape."""
    person = _person(capacity)
    project = _project(person, "Tier 2 — Validation trials")
    tasks = [
        _task(project, f"Trial task {i + 1}", hours)
        for i, hours in enumerate(TIER2_HOURS)
    ]
    return {"person": person, "project": project, "tasks": tasks}


def _hypothetical(project_id: str, args: dict | None = None) -> dict:
    out = CA.execute_capability(
        ALICE,
        "champion",
        "temporal.hypothetical",
        {"project_id": project_id, **(args or {})},
    )
    assert out["status"] == "ok", out
    return out


# ---------------------------------------------------------------------------
# L1 — the input ledger, in both directions
# ---------------------------------------------------------------------------


def test_l1_transient_zero_deltas_states_the_negative_ledger(ve_conn):
    world = _tier2_world()
    out = _hypothetical(world["project"]["id"])
    summary = out["summary_text"]
    assert "no deltas applied — every figure is the record's" in summary
    assert "capacity used: 25 h/week" in summary
    assert "under the record's settings" in summary
    assert "no provisional estimates supplied" in summary
    assert "recorded effort: 7 task(s) estimated, 25h total" in summary
    assert out["detail"]["capacity_hours_per_week"] == 25.0
    assert "deltas_not_applied" not in out["detail"]


def test_l1_with_deltas_enumerates_applied_and_names_settings_source(ve_conn):
    world = _tier2_world()
    task_id = world["tasks"][0]["id"]
    out = _hypothetical(
        world["project"]["id"], {"deltas": {"effort": {task_id: 2}}}
    )
    summary = out["summary_text"]
    assert "deltas applied: effort" in summary
    assert "under the settings stated this turn: effort" in summary
    assert "no deltas applied" not in summary
    assert "no provisional estimates supplied" not in summary


# ---------------------------------------------------------------------------
# L2 — not-applied material is named; the valid remainder computes
# ---------------------------------------------------------------------------


def test_l2_scenario_reports_every_not_applied_entry(ve_conn):
    world = _tier2_world()
    pid = world["project"]["id"]
    proposal = TD.assemble_diagnosis(ALICE, pid)
    real_task_id = world["tasks"][0]["id"]
    out = TS.recompute_arrangement(
        ALICE,
        base={"proposal_id": proposal["id"]},
        deltas={
            "bogus_key": 1,
            "effort": {"no-such-task": 5, real_task_id: 2},
            "project_weekly_rates": {"ghost-project": 3},
        },
        start_week=ANCHOR,
    )
    not_applied = out["deltas_not_applied"]
    assert not_applied["unknown_keys"] == ["bogus_key"]
    assert not_applied["unknown_task_ids"]["effort"] == ["no-such-task"]
    assert out["rates_not_applied"] == ["ghost-project"]
    # The valid remainder still computed, with the real delta in.
    assert out["target"]["earliest_found"]["elapsed_weeks"] is not None
    assert real_task_id in out["deltas_applied"]["effort"]


def test_l2_capability_summary_names_every_not_applied_entry(ve_conn):
    world = _tier2_world()
    pid = world["project"]["id"]
    real_task_id = world["tasks"][0]["id"]
    out = _hypothetical(
        pid,
        {
            "deltas": {
                "bogus_key": 1,
                "effort": {"no-such-task": 5, real_task_id: 2},
                "project_weekly_rates": {"ghost-project": 3},
            }
        },
    )
    summary = out["summary_text"]
    assert "not applied:" in summary
    assert "bogus_key" in summary
    assert "no-such-task" in summary
    assert "ghost-project" in summary
    detail_na = out["detail"]["deltas_not_applied"]
    assert detail_na["unknown_keys"] == ["bogus_key"]
    assert detail_na["unknown_task_ids"]["effort"] == ["no-such-task"]
    assert detail_na["rates_not_applied"] == ["ghost-project"]


# ---------------------------------------------------------------------------
# L3 — displacement is named, and names agree with the detail
# ---------------------------------------------------------------------------


def test_l3_displacement_names_projects_and_agrees_with_detail(ve_conn):
    world = _tier2_world()
    competitor = _project(world["person"], "Competing build", status="Active")
    _task(competitor, "Competing work", 20)
    out = _hypothetical(world["project"]["id"])
    detail = out["detail"]
    assert detail["displaced_projects"] >= 1
    assert len(detail["displaced"]) == detail["displaced_projects"]
    by_id = {entry["id"]: entry for entry in detail["displaced"]}
    assert competitor["id"] in by_id
    assert by_id[competitor["id"]]["title"] == "Competing build"
    assert by_id[competitor["id"]]["hours_shifted"] is not None
    assert "Competing build" in out["summary_text"]
    assert "displacement: 1 other project(s) move" in out["summary_text"]


# ---------------------------------------------------------------------------
# L4 — "provisional" belongs to supplied estimates only
# ---------------------------------------------------------------------------


def test_l4_transient_summary_never_calls_the_computation_provisional(ve_conn):
    world = _tier2_world()
    out = _hypothetical(world["project"]["id"])
    summary = out["summary_text"]
    assert "computation is provisional" not in summary
    # The only occurrence is the estimates clause (the negative
    # statement that none were supplied).
    assert summary.count("provisional") == 1
    assert "no provisional estimates supplied" in summary


def test_l4_provisional_attaches_to_supplied_estimates(ve_conn):
    person = _person()
    project = _project(person, "Tier 2 — Validation trials")
    _task(project, "Priced task", 10)
    unestimated = _task(project, "Unpriced task", None)
    out = _hypothetical(
        project["id"], {"deltas": {"effort": {unestimated["id"]: 6}}}
    )
    summary = out["summary_text"]
    assert "computation is provisional" not in summary
    assert summary.count("provisional") == 1
    assert (
        "provisional estimates (supplied this turn, not recorded) "
        "applied to 'Unpriced task'" in summary
    )


# ---------------------------------------------------------------------------
# L5 — two passes, two finishes, each labeled
# ---------------------------------------------------------------------------


def test_l5_advancing_and_sustainable_finishes_both_shown_labeled(ve_conn):
    person = _person(capacity=10.0)
    competitor = _project(person, "Foundation build", status="Active")
    _task(competitor, "Foundation work", 10)
    target = _project(person, "Tier 2 — Validation trials")
    _task(target, "Trial work", 10)
    out = _hypothetical(target["id"])
    detail = out["detail"]
    # Advancing: the target takes week 0 and finishes in 1 week.
    # Sustainable: the competitor's baseline placement is frozen
    # in week 0, so the target's own sustainable finish is 2.
    assert detail["elapsed_weeks"] == 1.0
    assert detail["sustainable_elapsed_weeks"] == 2.0
    summary = out["summary_text"]
    assert (
        "advancing arrangement: earliest found finish in 1 weeks"
        in summary
    )
    assert "sustainable arrangement: verdict" in summary
    assert "its own finish is 2 weeks" in summary


# ---------------------------------------------------------------------------
# L6 — arrangement identity stamps at approval and establishment
# ---------------------------------------------------------------------------


def test_l6_approval_and_establishment_carry_the_arrangement_identity(ve_conn):
    person = _person(capacity=10.0)
    tier1 = _project(person, "Tier 1 — Foundation", status="Active")
    t1 = _task(tier1, "Tier 1 core build", 20)
    tier2 = _project(person, "Tier 2 — Validation trials")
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

    proposal = TD.assemble_diagnosis(ALICE, tier2["id"])
    proposal = TD.compute_diagnosis_arrangement(
        ALICE, proposal["id"], start_week=ANCHOR
    )
    arrangement = proposal["arrangement"]
    TD.approve_diagnosis_proposal(ALICE, proposal["id"])
    approved = TD.get_diagnosis_proposal(ALICE, proposal["id"])

    decision = S.get_decision(approved["approval_decision_id"], ALICE)
    identity = decision["final_values_snapshot"]["arrangement_identity"]
    assert identity["advancing_finish"]["elapsed_weeks"] == arrangement[
        "target"
    ]["earliest_found"]["elapsed_weeks"]
    assert identity["advancing_finish"]["finish_boundary"] == arrangement[
        "target"
    ]["earliest_found"]["finish_boundary"]
    assert identity["sustainable_finish"]["elapsed_weeks"] == arrangement[
        "sustainable"
    ]["target_finish"]["elapsed_weeks"]
    assert identity["sustainable_finish"]["finish_boundary"] == arrangement[
        "sustainable"
    ]["target_finish"]["finish_boundary"]
    assert (
        identity["sustainable_status"]
        == arrangement["target"]["sustainable_status"]
    )

    report = TD.establish_diagnosis_proposal(ALICE, approved["id"])
    assert report["status"] == "established", report
    allocations = [
        d
        for d in S.list_decisions(
            ALICE, entity_type="person", entity_id=person["id"]
        )
        if d["decision_type"] == T.ALLOCATION_RECORDED
    ]
    assert allocations, "establishment wrote no allocation decisions"
    for alloc in allocations:
        assert alloc["final_values_snapshot"]["pass"] == report["pass_used"]

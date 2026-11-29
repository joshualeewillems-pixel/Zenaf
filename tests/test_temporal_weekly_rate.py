"""Weekly draw rate extension (remediation S7, founder-authorized
2026-11-29) — the bounded ``project_weekly_rates`` scenario delta.

The rate is a MAXIMUM weekly draw for the named project within
one arrangement computation: not a guaranteed allocation, not an
established commitment, not a reservation, and never derived from
recorded estimated weekly demand. It reconciles against actual
capacity, dependencies, competing work, and existing allocations
(the cap is one more min() term on the scheduling take), and the
result keeps the rate REQUESTED distinct from the effort actually
ACCOMMODATED. Scenario state only: no schema, no fold change, no
persistent allocation mechanism — a recompute writes nothing.

Gates pinned here:

  R1 Tier 2-shaped world (25h over 7 tasks, 25 h/week capacity):
     uncapped earliest finish 1.0 week; capped at 3 h/week the
     finish lands at boundary 9, no pass ever draws more than
     3h in a week for the target, and the accommodated evidence
     reports requested 3 / accommodated 25 / max draw <= 3.
  R2 The cap is not a reservation: a competing project draws the
     pool the cap leaves behind in week 0.
  R3 A rate the horizon cannot honor reports an incomplete
     finish (never a complete one) with partial accommodation
     stated as partial.
  R4 A capped recompute persists nothing and leaves the fold
     untouched.
  R5 No rates delta -> kernel and recompute outputs carry none
     of the new fields (back-compat), and a rate naming a project
     outside the assembled world is reported not applied.

Conventions mirror test_temporal_scenario: ALICE = "u1" (owner);
kernel dates pinned via start_week 2026-11-02 (a Monday).
"""

from __future__ import annotations

import sqlite3

import pytest

from local_ai.conversation import capability_access as CA
from local_ai.vision_execution import models as M
from local_ai.vision_execution import service as ve_service
from local_ai.vision_execution import storage as S
from local_ai.vision_execution import temporal_diagnosis as TD
from local_ai.vision_execution import temporal_kernel as K
from local_ai.vision_execution import temporal_scenario as TS
from local_ai.vision_execution import temporal_standing as T

ALICE = "u1"
ANCHOR = "2026-11-02"  # a Monday
TIER2_HOURS = [4, 4, 3, 3, 3, 3, 5]  # 25h over 7 tasks


def _task(tid: str, project: str, hours: float) -> dict:
    return {"id": tid, "project_id": project, "effort": {"kind": "exact", "hours": hours}}


def _tier2_tasks(project: str = "t2") -> list[dict]:
    return [_task(f"t{i}", project, h) for i, h in enumerate(TIER2_HOURS)]


def _weekly_draws(task_weeks: dict, task_ids: set[str]) -> dict[int, float]:
    draws: dict[int, float] = {}
    for tid, info in task_weeks.items():
        if tid not in task_ids:
            continue
        for week, hours in info["hours_by_week"].items():
            draws[int(week)] = draws.get(int(week), 0.0) + hours
    return draws


# ---------------------------------------------------------------------------
# R1 — the cap binds the draw, in every pass, and the evidence
# distinguishes requested from accommodated
# ---------------------------------------------------------------------------


def test_r1_kernel_cap_bounds_draw_and_reports_accommodation():
    tasks = _tier2_tasks()
    uncapped = K.compute_arrangement(
        tasks=tasks, capacity_hours_per_week=25, target_project_id="t2"
    )
    assert uncapped["target"]["earliest_found"]["elapsed_weeks"] == 1.0

    capped = K.compute_arrangement(
        tasks=tasks,
        capacity_hours_per_week=25,
        target_project_id="t2",
        project_weekly_caps={"t2": 3},
    )
    earliest = capped["target"]["earliest_found"]
    # 25h at a maximum draw of 3h/week cannot finish before the
    # boundary that closes week 8 (the 9th week).
    assert earliest["elapsed_weeks"] == 9.0
    assert earliest["finish_boundary"] == 9
    assert earliest["complete"] is True
    assert capped["inputs_summary"]["project_weekly_caps"] == {"t2": 3.0}

    tids = {t["id"] for t in tasks}
    for run_name in ("baseline", "earliest_found"):
        draws = _weekly_draws(capped[run_name]["task_weeks"], tids)
        assert all(h <= 3.0 + 1e-9 for h in draws.values()), run_name
    sustainable_draws = _weekly_draws(
        capped["sustainable"]["target_placement"], tids
    )
    assert all(h <= 3.0 + 1e-9 for h in sustainable_draws.values())

    for block in (
        capped["target"]["weekly_rate"],
        capped["sustainable"]["weekly_rate"],
        capped["weekly_rates"]["t2"],
    ):
        assert block["requested_hours_per_week"] == 3.0
        assert block["accommodated_hours_total"] == 25.0
        assert block["max_weekly_draw_observed"] <= 3.0
        assert block["weeks_used"] == 9


def test_r1_scenario_recompute_tier2_shaped(ve_conn):
    world = _tier2_world(ve_conn)
    pid = world["project"]["id"]
    proposal = TD.assemble_diagnosis(ALICE, pid)

    base = TS.recompute_arrangement(
        ALICE, base={"proposal_id": proposal["id"]}, start_week=ANCHOR
    )
    assert base["target"]["earliest_found"]["elapsed_weeks"] == 1.0
    assert "project_weekly_rates" not in base["deltas_applied"]

    capped = TS.recompute_arrangement(
        ALICE,
        base={"proposal_id": proposal["id"]},
        deltas={"project_weekly_rates": {pid: 3}},
        start_week=ANCHOR,
    )
    assert capped["target"]["earliest_found"]["elapsed_weeks"] == 9.0
    assert capped["deltas_applied"]["project_weekly_rates"] == {pid: 3.0}
    assert capped["rates_not_applied"] == []
    arrangement = capped["arrangement"]
    assert arrangement["inputs_summary"]["project_weekly_caps"] == {pid: 3.0}
    assert arrangement["target"]["weekly_rate"] == {
        "requested_hours_per_week": 3.0,
        "accommodated_hours_total": 25.0,
        "max_weekly_draw_observed": 3.0,
        "weeks_used": 9,
    }
    assert arrangement["sustainable"]["weekly_rate"]["accommodated_hours_total"] == 25.0
    task_ids = {t["id"] for t in world["tasks"]}
    draws = _weekly_draws(arrangement["earliest_found"]["task_weeks"], task_ids)
    assert draws and all(h <= 3.0 + 1e-9 for h in draws.values())


# ---------------------------------------------------------------------------
# R2 — a cap is not a reservation
# ---------------------------------------------------------------------------


def test_r2_cap_does_not_hold_pool_capacity_aside():
    tasks = _tier2_tasks() + [_task("c1", "comp", 20)]
    result = K.compute_arrangement(
        tasks=tasks,
        capacity_hours_per_week=25,
        target_project_id="t2",
        project_weekly_caps={"t2": 3},
    )
    weeks = result["earliest_found"]["task_weeks"]
    # The competitor draws in week 0 — the 22h the target's cap
    # left in the pool was NOT held aside for the target.
    assert weeks["c1"]["hours_by_week"]["0"] == 20.0
    assert weeks["c1"]["finish_week"] == 0
    target_draws = _weekly_draws(weeks, {t["id"] for t in _tier2_tasks()})
    assert target_draws[0] == 3.0


def test_r2_cap_applies_to_non_target_projects_in_baseline():
    tasks = _tier2_tasks() + [_task("c1", "comp", 20)]
    result = K.compute_arrangement(
        tasks=tasks,
        capacity_hours_per_week=25,
        target_project_id="t2",
        project_weekly_caps={"comp": 5},
    )
    baseline_draws = _weekly_draws(result["baseline"]["task_weeks"], {"c1"})
    assert baseline_draws
    assert all(h <= 5.0 + 1e-9 for h in baseline_draws.values())
    assert result["weekly_rates"]["comp"]["accommodated_hours_total"] == 20.0
    assert result["weekly_rates"]["comp"]["max_weekly_draw_observed"] <= 5.0


# ---------------------------------------------------------------------------
# R3 — a rate the horizon cannot honor stays honestly incomplete
# ---------------------------------------------------------------------------


def test_r3_cap_binds_against_horizon():
    result = K.compute_arrangement(
        tasks=_tier2_tasks(),
        capacity_hours_per_week=25,
        target_project_id="t2",
        project_weekly_caps={"t2": 1},
        horizon_weeks=10,
    )
    earliest = result["target"]["earliest_found"]
    assert earliest["complete"] is False
    assert earliest["elapsed_weeks"] is None
    finish = result["earliest_found"]["project_finish"]["t2"]
    assert finish["complete"] is False
    assert finish["beyond_horizon_task_ids"]
    # Partial accommodation is reported as partial: 10 weeks at
    # 1h/week placed 10 of the 25 hours — never the full effort,
    # and never a finished arrangement.
    block = result["target"]["weekly_rate"]
    assert block["requested_hours_per_week"] == 1.0
    assert block["accommodated_hours_total"] == 10.0
    assert block["weeks_used"] == 10
    assert result["target"]["feasibility_class"] == "horizon_exhaustion"


# ---------------------------------------------------------------------------
# R4 — scenario state only: a capped recompute persists nothing
# ---------------------------------------------------------------------------


@pytest.fixture()
def ve_conn(monkeypatch: pytest.MonkeyPatch):
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    conn.row_factory = sqlite3.Row
    S.init_db(conn)
    monkeypatch.setattr(S, "get_connection", lambda: conn)
    yield conn
    conn.close()


def _tier2_world(conn) -> dict:
    """One person at 25 h/week; one Draft project whose 7 tasks
    total 25h, no dependencies — the Tier 2 shape."""
    person = ve_service.create_person(M.PersonCreate(name="Sam Reyes"), ALICE)
    S.upsert_capacity_profile(
        M.CapacityProfileUpsert(
            person_id=person["id"], weekly_capacity_hours=25.0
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
    tasks = [
        ve_service.create_task(
            M.TaskCreate(
                title=f"Trial task {i + 1}",
                project_id=project["id"],
                estimated_hours=hours,
                completion_criteria="recorded",
            ),
            ALICE,
        )
        for i, hours in enumerate(TIER2_HOURS)
    ]
    return {"person": person, "project": project, "tasks": tasks}


def _counts(conn) -> dict[str, int]:
    out = {}
    for table in ("decisions", "diagnosis_proposals", "projects", "tasks"):
        try:
            out[table] = conn.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0]
        except sqlite3.OperationalError:
            out[table] = 0
    return out


def test_r4_capped_recompute_persists_nothing(ve_conn):
    world = _tier2_world(ve_conn)
    pid = world["project"]["id"]
    proposal = TD.assemble_diagnosis(ALICE, pid)
    before = _counts(ve_conn)
    fold_before = T.current_fold_seq(ALICE)
    TS.recompute_arrangement(
        ALICE,
        base={"proposal_id": proposal["id"]},
        deltas={"project_weekly_rates": {pid: 3}},
        start_week=ANCHOR,
    )
    assert _counts(ve_conn) == before
    assert T.current_fold_seq(ALICE) == fold_before


# ---------------------------------------------------------------------------
# R5 — back-compat, not-applied reporting, validation
# ---------------------------------------------------------------------------


def test_r5_no_rates_no_new_fields():
    result = K.compute_arrangement(
        tasks=_tier2_tasks(), capacity_hours_per_week=25, target_project_id="t2"
    )
    assert "project_weekly_caps" not in result["inputs_summary"]
    assert "weekly_rates" not in result
    assert "weekly_rate" not in result["target"]
    assert "weekly_rate" not in result["sustainable"]
    assert "weekly_rate_placement" not in result["earliest_found"]


def test_r5_rate_for_unknown_project_reported_not_applied(ve_conn):
    world = _tier2_world(ve_conn)
    pid = world["project"]["id"]
    proposal = TD.assemble_diagnosis(ALICE, pid)
    out = TS.recompute_arrangement(
        ALICE,
        base={"proposal_id": proposal["id"]},
        deltas={"project_weekly_rates": {"no-such-project": 3}},
        start_week=ANCHOR,
    )
    assert out["rates_not_applied"] == ["no-such-project"]
    assert out["deltas_applied"]["project_weekly_rates"] == {}
    # Nothing bound: the finish is the uncapped one.
    assert out["target"]["earliest_found"]["elapsed_weeks"] == 1.0
    assert "weekly_rates" not in out["arrangement"]


def test_r5_malformed_rates_refused():
    with pytest.raises(ValueError):
        K.compute_arrangement(
            tasks=_tier2_tasks(),
            capacity_hours_per_week=25,
            target_project_id="t2",
            project_weekly_caps={"t2": 0},
        )
    with pytest.raises(ValueError):
        K.compute_arrangement(
            tasks=_tier2_tasks(),
            capacity_hours_per_week=25,
            target_project_id="t2",
            project_weekly_caps={"t2": -3},
        )


def test_r5_scenario_malformed_rates_raise(ve_conn):
    world = _tier2_world(ve_conn)
    pid = world["project"]["id"]
    proposal = TD.assemble_diagnosis(ALICE, pid)
    with pytest.raises(ValueError):
        TS.recompute_arrangement(
            ALICE,
            base={"proposal_id": proposal["id"]},
            deltas={"project_weekly_rates": {pid: -1}},
            start_week=ANCHOR,
        )
    with pytest.raises(ValueError):
        TS.recompute_arrangement(
            ALICE,
            base={"proposal_id": proposal["id"]},
            deltas={"project_weekly_rates": "3"},
            start_week=ANCHOR,
        )


# ---------------------------------------------------------------------------
# Capability surface — the rates ride the existing deltas arg and
# land in the detail (requested as applied + accommodated blocks)
# ---------------------------------------------------------------------------


def test_capability_detail_carries_rates_and_accommodation(ve_conn):
    world = _tier2_world(ve_conn)
    pid = world["project"]["id"]
    out = CA.execute_capability(
        ALICE,
        "champion",
        "temporal.hypothetical",
        {"project_id": pid, "deltas": {"project_weekly_rates": {pid: 3}}},
    )
    assert out["status"] == "ok"
    detail = out["detail"]
    assert detail["project_weekly_rates"] == {pid: 3.0}
    assert detail["weekly_rate"]["requested_hours_per_week"] == 3.0
    assert detail["weekly_rate"]["accommodated_hours_total"] == 25.0
    assert detail["weekly_rate"]["max_weekly_draw_observed"] <= 3.0
    assert detail["weekly_rate_sustainable"]["accommodated_hours_total"] == 25.0
    assert detail["elapsed_weeks"] == 9.0


def test_capability_malformed_rates_refused(ve_conn):
    world = _tier2_world(ve_conn)
    pid = world["project"]["id"]
    out = CA.execute_capability(
        ALICE,
        "champion",
        "temporal.hypothetical",
        {"project_id": pid, "deltas": {"project_weekly_rates": {pid: 0}}},
    )
    assert out["status"] == "refused"
    assert "project_weekly_rates" in out["summary_text"]

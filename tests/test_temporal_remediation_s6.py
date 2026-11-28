"""Temporal Orchestration remediation S6 — establishment completeness.

Pins the three S6 remedies against the verification report
(2026-11-28, §3 items 5–6) and S1's allocation-stamp flag:

  - atomic dependent groups: a failing middle element rolls its
    whole dependency group back (nothing of the group is written)
    while an independent element in the same subset establishes;
    the establishment record names the groups, their roots, and
    which rolled back;
  - dependents of a failed existing-task update are refused
    (dependency_failed), symmetric with proposed prerequisites;
  - named colliders: competing work added after the basis that
    moves the finish aborts establishment with the competing
    entity NAMED as an offender; competing work absorbed by
    slack is named in the record's absorbed_competing_changes;
  - drift aborts remain fully atomic (existing behavior pinned);
  - per-task allocation stamps: establishment records carry
    task_hours keyed to canonical tasks, and allocation-coverage
    derivation attributes stamped hours exactly — never by
    record order.

Conventions mirror tests/test_temporal_diagnosis.py:
ALICE = "u1" (owner); kernel anchor start_week 2026-11-02.
"""

from __future__ import annotations

import sqlite3

import pytest

from local_ai.vision_execution import models as M
from local_ai.vision_execution import service as ve_service
from local_ai.vision_execution import storage as S
from local_ai.vision_execution import temporal_diagnosis as TD
from local_ai.vision_execution import temporal_standing as T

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


def _world(capacity: float = 10.0) -> dict:
    """One person; Tier 1 Active (20 h task); Tier 2 Draft with a
    two-task dependency chain (10 h → 15 h)."""
    person = ve_service.create_person(M.PersonCreate(name="Sam Reyes"), ALICE)
    S.upsert_capacity_profile(
        M.CapacityProfileUpsert(
            person_id=person["id"], weekly_capacity_hours=capacity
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
    t2b = ve_service.create_task(
        M.TaskCreate(
            title="Run the trials",
            project_id=tier2["id"],
            estimated_hours=15,
            completion_criteria="trial results recorded",
            dependency_ids=[t2a["id"]],
        ),
        ALICE,
    )
    return {
        "person": person,
        "tier1": tier1,
        "tier2": tier2,
        "t1": t1,
        "t2a": t2a,
        "t2b": t2b,
    }


def _approved(world: dict, proposal: dict | None = None) -> dict:
    """Assemble (or take the given edited proposal) → compute →
    approve. Returns the approved proposal."""
    if proposal is None:
        proposal = TD.assemble_diagnosis(ALICE, world["tier2"]["id"])
    proposal = TD.compute_diagnosis_arrangement(
        ALICE, proposal["id"], start_week=ANCHOR
    )
    TD.approve_diagnosis_proposal(ALICE, proposal["id"])
    return TD.get_diagnosis_proposal(ALICE, proposal["id"])


def _group_with(report: dict, members: set[str]) -> dict:
    for group in report["groups"]:
        if set(group["members"]) == members:
            return group
    raise AssertionError(f"no group with members {members}: {report['groups']}")


# ---------------------------------------------------------------------------
# (1) atomic dependent groups
# ---------------------------------------------------------------------------


def test_dependent_group_rolls_back_whole_independent_element_establishes(
    ve_conn,
):
    w = _world()
    # A prerequisite in a Parked project: canonical, so approval
    # treats it as satisfied, but outside the arranged world and
    # the basis vector — deleting it is caught only when the
    # middle element is attempted (the existing failure idiom).
    parked = ve_service.create_project(
        M.ProjectCreate(
            title="Parked — Later", status="Parked", owner_id=w["person"]["id"]
        ),
        ALICE,
    )
    external = ve_service.create_task(
        M.TaskCreate(
            title="External prerequisite",
            project_id=parked["id"],
            estimated_hours=3,
            completion_criteria="done",
        ),
        ALICE,
    )
    proposal = TD.assemble_diagnosis(ALICE, w["tier2"]["id"])
    proposal = TD.edit_diagnosis_proposal(
        ALICE,
        proposal["id"],
        {
            "add_tasks": [
                {
                    "id": "task:prop:foundation",
                    "title": "Lay the foundation",
                    "effort": {"kind": "exact", "hours": 4.0},
                },
                {
                    "id": "task:prop:middle",
                    "title": "Middle storey",
                    "effort": {"kind": "exact", "hours": 4.0},
                    "dependencies": [
                        "task:prop:foundation",
                        external["id"],
                    ],
                },
                {
                    "id": "task:prop:top",
                    "title": "Top storey",
                    "effort": {"kind": "exact", "hours": 4.0},
                    "dependencies": ["task:prop:middle"],
                },
                {
                    "id": "task:prop:solo",
                    "title": "Solo outbuilding",
                    "effort": {"kind": "exact", "hours": 4.0},
                },
            ]
        },
    )
    approved = _approved(w, proposal)
    assert S.delete_task(external["id"], ALICE)

    report = TD.establish_diagnosis_proposal(ALICE, approved["id"])
    assert report["status"] == "partially_established", report

    chain = {"task:prop:foundation", "task:prop:middle", "task:prop:top"}
    group = _group_with(report, chain)
    assert group["status"] == "rolled_back", group
    assert group["root"] == "task:prop:foundation", group
    assert group["failure"]["element_id"] == "task:prop:middle", group
    assert group["failure"]["failure_class"] == "validation_failed", group

    solo = _group_with(report, {"task:prop:solo"})
    assert solo["status"] == "established", solo
    recorded = _group_with(
        report, {f"task:{w['t2a']['id']}", f"task:{w['t2b']['id']}"}
    )
    assert recorded["status"] == "established", recorded
    assert recorded["root"] == f"task:{w['t2a']['id']}", recorded

    outcomes = {e["element_id"]: e for e in report["elements"]}
    foundation = outcomes["task:prop:foundation"]
    assert foundation["status"] == "rolled_back", foundation
    assert foundation["failure_class"] == "group_rolled_back", foundation
    assert foundation["created_task_id"] is None, foundation
    middle = outcomes["task:prop:middle"]
    assert middle["status"] == "failed", middle
    assert middle["failure_class"] == "validation_failed", middle
    top = outcomes["task:prop:top"]
    assert top["status"] == "failed", top
    assert top["failure_class"] == "dependency_failed", top
    solo_outcome = outcomes["task:prop:solo"]
    assert solo_outcome["status"] == "established", solo_outcome
    assert solo_outcome["created_task_id"], solo_outcome

    # The rollback is real in the record: none of the chain's
    # tasks exist; the independent element's task does.
    tier2_titles = {
        t["title"] for t in S.list_tasks(ALICE, project_id=w["tier2"]["id"])
    }
    assert tier2_titles == {
        "Design the trials",
        "Run the trials",
        "Solo outbuilding",
    }, tier2_titles
    # No competing work appeared in this scenario.
    assert report["absorbed_competing_changes"] == []


# ---------------------------------------------------------------------------
# (2) dependents of a failed existing-task update
# ---------------------------------------------------------------------------


def test_failed_existing_task_update_refuses_its_dependents(ve_conn):
    w = _world()
    x_node = f"task:{w['t2a']['id']}"
    y_node = f"task:{w['t2b']['id']}"
    proposal = TD.assemble_diagnosis(ALICE, w["tier2"]["id"])
    # X's approved update carries a timeframe value the canonical
    # store refuses (its value set is closed: null or "tentative"),
    # so the update itself fails at establishment. Y carries a
    # title change that must NOT land once X has failed.
    proposal = TD.edit_diagnosis_proposal(
        ALICE,
        proposal["id"],
        {
            "tasks": {
                x_node: {"timeframe_commitment": "bogus"},
                y_node: {"title": "Run the trials — revised"},
            }
        },
    )
    approved = _approved(w, proposal)

    report = TD.establish_diagnosis_proposal(ALICE, approved["id"])
    assert report["status"] == "partially_established", report

    outcomes = {e["element_id"]: e for e in report["elements"]}
    x = outcomes[x_node]
    assert x["status"] == "failed", x
    assert x["failure_class"] == "validation_failed", x
    y = outcomes[y_node]
    assert y["status"] == "failed", y
    assert y["failure_class"] == "dependency_failed", y

    group = _group_with(report, {x_node, y_node})
    assert group["status"] == "rolled_back", group
    assert group["root"] == x_node, group
    assert group["failure"]["element_id"] == x_node, group

    # Neither record moved: X kept its stored values, and Y's
    # approved title change was refused with its prerequisite.
    assert S.get_task(w["t2a"]["id"], ALICE)["timeframe_commitment"] is None
    assert S.get_task(w["t2b"]["id"], ALICE)["title"] == "Run the trials"


# ---------------------------------------------------------------------------
# (3) drift aborts remain fully atomic
# ---------------------------------------------------------------------------


def test_drift_abort_still_writes_nothing(ve_conn):
    w = _world()
    approved = _approved(w)
    # Capacity drift: a basis-referenced record changed.
    S.upsert_capacity_profile(
        M.CapacityProfileUpsert(
            person_id=w["person"]["id"], weekly_capacity_hours=11
        ),
        ALICE,
    )
    decisions_before = len(S.list_decisions(ALICE))

    report = TD.establish_diagnosis_proposal(ALICE, approved["id"])
    assert report["status"] == "aborted", report
    assert report["offenders"], report
    classes = {o["failure_class"] for o in report["offenders"]}
    assert "stale_record" in classes, report["offenders"]

    # Nothing established: no new tasks, the proposal keeps its
    # approved state, and the only new decision is the abort's
    # own outcome record.
    assert len(S.list_tasks(ALICE, project_id=w["tier2"]["id"])) == 2
    assert (
        TD.get_diagnosis_proposal(ALICE, approved["id"])["state"]
        == "approved"
    )
    assert len(S.list_decisions(ALICE)) == decisions_before + 1


# ---------------------------------------------------------------------------
# (4) named colliders — competing work that moves the finish
# ---------------------------------------------------------------------------


def test_competing_work_that_moves_finish_aborts_and_is_named(ve_conn):
    w = _world()
    approved = _approved(w)
    # A large new task on the competing Active project, added
    # after the basis froze: in neither the version vector nor
    # the temporal snapshot, so only the recomputation sees it.
    surprise = ve_service.create_task(
        M.TaskCreate(
            title="Surprise expansion",
            project_id=w["tier1"]["id"],
            estimated_hours=1000,
            completion_criteria="expanded",
        ),
        ALICE,
    )

    report = TD.establish_diagnosis_proposal(ALICE, approved["id"])
    assert report["status"] == "aborted", report
    classes = {o["failure_class"] for o in report["offenders"]}
    assert "feasibility_changed" in classes, report["offenders"]
    colliders = [
        o
        for o in report["offenders"]
        if o["failure_class"] == "competing_change"
    ]
    assert colliders, report["offenders"]
    named = [o for o in colliders if o["entity_id"] == surprise["id"]]
    assert named, colliders
    assert named[0]["entity_type"] == "task"
    assert "Surprise expansion" in named[0]["detail"]
    # The abort wrote nothing.
    assert (
        TD.get_diagnosis_proposal(ALICE, approved["id"])["state"]
        == "approved"
    )
    assert len(S.list_tasks(ALICE, project_id=w["tier2"]["id"])) == 2


# ---------------------------------------------------------------------------
# (5) absorbed competing changes are recorded, never silent
# ---------------------------------------------------------------------------


def test_competing_work_absorbed_by_slack_is_named_in_the_record(ve_conn):
    w = _world(capacity=40.0)
    approved = _approved(w)
    # A small task on the competing project, added after the
    # basis: the week's slack absorbs it — the arrangement still
    # reproduces — but the establishment record must name it.
    extra = ve_service.create_task(
        M.TaskCreate(
            title="Small side quest",
            project_id=w["tier1"]["id"],
            estimated_hours=4,
            completion_criteria="done",
        ),
        ALICE,
    )

    report = TD.establish_diagnosis_proposal(ALICE, approved["id"])
    assert report["status"] == "established", report
    absorbed = report["absorbed_competing_changes"]
    named = [c for c in absorbed if c["entity_id"] == extra["id"]]
    assert named, absorbed
    assert named[0]["entity_type"] == "task"
    assert named[0]["project_id"] == w["tier1"]["id"]
    assert named[0]["change"] == "added_since_basis"
    assert "Small side quest" in named[0]["detail"]


# ---------------------------------------------------------------------------
# (6) per-task allocation stamps
# ---------------------------------------------------------------------------


def test_establishment_allocation_records_carry_per_task_stamps(ve_conn):
    w = _world()
    approved = _approved(w)
    report = TD.establish_diagnosis_proposal(ALICE, approved["id"])
    assert report["status"] == "established", report

    standing = T.derive_temporal_standing(ALICE)
    series = standing["allocations"][w["person"]["id"]]
    entries = [
        entry
        for bucket in series["weeks"].values()
        for entry in bucket["entries"]
    ]
    assert entries, standing["allocations"]
    stamped = [e for e in entries if e.get("task_hours")]
    assert stamped, entries
    target_ids = {w["t2a"]["id"], w["t2b"]["id"]}
    stamped_ids: set[str] = set()
    for entry in stamped:
        assert set(entry["task_hours"]) <= target_ids, entry
        # The stamps account for the whole bucket: every placed
        # hour in this world belongs to a target task.
        assert sum(entry["task_hours"].values()) == pytest.approx(
            entry["hours"]
        ), entry
        stamped_ids |= set(entry["task_hours"])
    assert stamped_ids == target_ids, stamped


def test_stamped_coverage_attributes_exactly_not_by_order(ve_conn):
    person = ve_service.create_person(M.PersonCreate(name="Sam Reyes"), ALICE)
    S.upsert_capacity_profile(
        M.CapacityProfileUpsert(
            person_id=person["id"], weekly_capacity_hours=10
        ),
        ALICE,
    )
    project = ve_service.create_project(
        M.ProjectCreate(
            title="Stamped coverage",
            status="Draft",
            owner_id=person["id"],
        ),
        ALICE,
    )
    task_a = ve_service.create_task(
        M.TaskCreate(
            title="Task A",
            project_id=project["id"],
            estimated_hours=10,
            completion_criteria="a done",
        ),
        ALICE,
    )
    task_b = ve_service.create_task(
        M.TaskCreate(
            title="Task B",
            project_id=project["id"],
            estimated_hours=10,
            completion_criteria="b done",
        ),
        ALICE,
    )
    proposal = TD.assemble_diagnosis(ALICE, project["id"])
    # An allocation record whose hours are stamped to task B
    # alone. Under the legacy per-project pool, the same 10 hours
    # would be spent in record order on whichever task the world
    # lists first; the stamp must attribute them to B exactly,
    # leaving A uncovered.
    S.create_decision(
        M.DecisionCreate(
            user_id=ALICE,
            entity_type="person",
            entity_id=person["id"],
            decision_type=T.ALLOCATION_RECORDED,
            final_values_snapshot={
                "week_start": ANCHOR,
                "hours": 10.0,
                "project_id": project["id"],
                "task_hours": {task_b["id"]: 10.0},
            },
        )
    )
    world = TD._assemble_world(ALICE, proposal["diagnosis"])
    tasks = {t["id"]: t for t in world["kernel_kwargs"]["tasks"]}
    assert tasks[task_b["id"]].get("established") is True, tasks
    assert tasks[task_a["id"]].get("established") is not True, tasks

"""Temporal Orchestration remediation S1 — the correctness core.

Gate tests for the eight S1 changes, against the founder's ruling
on the addendum reconciliation (2026-11-28) and verification items
3–4:

  1. person resolution — an owner_id-NULL project in a one-person
     account resolves the account's person; a zero-person account
     still gets a persisted diagnosis naming the missing capacity
     person, and only the computation refuses. The competing-work
     filter admits unowned and supported projects.
  2. deadline standing — only an "established commitment" deadline
     span binds as a kernel deadline; a "visitor target" does not.
  3. allocation coverage — tasks covered by their project's
     recorded allocations are pre-completed and demand no second
     charge, while the allocations still pre-consume capacity.
  4. deficit preservation — over-allocation appears in the
     sustainable verdict's constraint set, not clamped away.
  5. feasibility classification — feasible / unknown /
     horizon_exhaustion / heuristic_failure /
     demonstrated_infeasible, carried into the target summary and
     rendered semantically in seat context.
  6. evidential confidence — a diagnosis carries its own
     "unassessed" standing, independent of effort precision, and
     it survives a correction.
  7. committed vs demand — seat context labels the derived sum
     "estimated demand", renders the fold's established
     allocations separately, and never calls the demand sum
     "committed".

Conventions: ALICE = "u1". Kernel anchor 2026-11-02 (a Monday).
"""

from __future__ import annotations

import sqlite3
from datetime import date, timedelta
from pathlib import Path

import pytest

from local_ai.conversation import context_preparation as CP
from local_ai.conversation.store import ConversationStore
from local_ai.vision_execution import models as M
from local_ai.vision_execution import service as ve_service
from local_ai.vision_execution import storage as S
from local_ai.vision_execution import temporal_diagnosis as TD
from local_ai.vision_execution import temporal_kernel as K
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


@pytest.fixture()
def conv_store(tmp_path: Path):
    store = ConversationStore(db_path=tmp_path / "conv.db")
    yield store
    store.close()


def _person(capacity: float = 10.0, name: str = "Sam Reyes") -> dict:
    person = ve_service.create_person(M.PersonCreate(name=name), ALICE)
    S.upsert_capacity_profile(
        M.CapacityProfileUpsert(
            person_id=person["id"], weekly_capacity_hours=capacity
        ),
        ALICE,
    )
    return person


def _task(tid, project, effort, **kw):
    base = {"id": tid, "project_id": project, "effort": effort}
    base.update(kw)
    return base


# ---------------------------------------------------------------------------
# 4. deficit preservation (kernel)
# ---------------------------------------------------------------------------


def test_over_allocation_deficit_preserved():
    """Allocations of 14h against 10h capacity: base_free clamps
    for scheduling, but the verdict's constraint set preserves
    the 4h deficit per week instead of erasing it."""
    result = K.compute_arrangement(
        tasks=[_task("t1", "tgt", {"kind": "exact", "hours": 5})],
        capacity_hours_per_week=10,
        established_allocations=[{"weekly_hours": 14}],
        target_project_id="tgt",
        start_week=ANCHOR,
        horizon_weeks=4,
    )
    deficit = result["sustainable"]["constraint_set"][
        "over_allocation_deficit_hours_by_week"
    ]
    assert deficit == {"0": 4.0, "1": 4.0, "2": 4.0, "3": 4.0}


def test_deficit_combines_allocations_and_protected_time():
    """The deficit is established allocations + protected
    reductions over capacity: 8 + 5 against 10 is a 3h deficit."""
    result = K.compute_arrangement(
        tasks=[_task("t1", "tgt", {"kind": "exact", "hours": 5})],
        capacity_hours_per_week=10,
        established_allocations=[{"weekly_hours": 8}],
        protected_time=[{"weekly_hours": 5}],
        target_project_id="tgt",
        start_week=ANCHOR,
        horizon_weeks=2,
    )
    deficit = result["sustainable"]["constraint_set"][
        "over_allocation_deficit_hours_by_week"
    ]
    assert deficit == {"0": 3.0, "1": 3.0}


def test_no_deficit_reported_when_within_capacity():
    result = K.compute_arrangement(
        tasks=[_task("t1", "tgt", {"kind": "exact", "hours": 5})],
        capacity_hours_per_week=10,
        established_allocations=[{"weekly_hours": 6}],
        target_project_id="tgt",
        start_week=ANCHOR,
        horizon_weeks=2,
    )
    assert (
        result["sustainable"]["constraint_set"][
            "over_allocation_deficit_hours_by_week"
        ]
        == {}
    )


# ---------------------------------------------------------------------------
# 5. feasibility classification (kernel)
# ---------------------------------------------------------------------------


def test_feasibility_class_feasible():
    result = K.compute_arrangement(
        tasks=[_task("t1", "tgt", {"kind": "exact", "hours": 55})],
        capacity_hours_per_week=31,
        established_allocations=[{"weekly_hours": 26}],
        target_project_id="tgt",
    )
    assert result["sustainable"]["status"] == "sustainable"
    assert result["sustainable"]["feasibility_class"] == "feasible"
    assert result["target"]["feasibility_class"] == "feasible"
    assert result["target"]["sustainable_status"] == "sustainable"


def test_feasibility_class_unknown():
    result = K.compute_arrangement(
        tasks=[
            _task("x", "tgt", {"kind": "exact", "hours": 10}),
            _task("y", "tgt", {"kind": "unknown"}),
        ],
        capacity_hours_per_week=10,
        target_project_id="tgt",
    )
    assert result["sustainable"]["status"] == "unknown"
    assert result["sustainable"]["feasibility_class"] == "unknown"
    assert result["target"]["feasibility_class"] == "unknown"


def test_feasibility_class_horizon_exhaustion():
    """100h of target work against 10h/week over a 4-week horizon:
    the only blocker is the horizon itself."""
    result = K.compute_arrangement(
        tasks=[_task("big", "tgt", {"kind": "exact", "hours": 100})],
        capacity_hours_per_week=10,
        target_project_id="tgt",
        start_week=ANCHOR,
        horizon_weeks=4,
    )
    sustainable = result["sustainable"]
    assert sustainable["status"] == "no sustainable arrangement"
    assert sustainable["blocking_constraints"]
    assert all(
        b["constraint"] == "horizon" for b in sustainable["blocking_constraints"]
    )
    assert sustainable["feasibility_class"] == "horizon_exhaustion"
    assert result["target"]["feasibility_class"] == "horizon_exhaustion"


def test_feasibility_class_heuristic_failure():
    """The conflicting-firm-commitments shape: the greedy misses
    the target's firm deadline because the baseline is frozen.
    That is a search failure — both firm tasks individually fit
    their windows, so nothing is provably infeasible."""
    result = K.compute_arrangement(
        tasks=[
            _task(
                "firm-task", "existing", 20,
                timeframe_commitment="firm", due_week=1,
            ),
            _task("loose-task", "existing", 10, priority="Low"),
            _task(
                "target-task", "tgt", 10,
                timeframe_commitment="firm", due_week=1,
            ),
        ],
        capacity_hours_per_week=10,
        target_project_id="tgt",
    )
    sustainable = result["sustainable"]
    assert sustainable["status"] == "no sustainable arrangement"
    assert sustainable["feasibility_class"] == "heuristic_failure"
    assert result["target"]["feasibility_class"] == "heuristic_failure"


def test_feasibility_class_demonstrated_infeasible():
    """A single firm task whose own exact effort (25h) exceeds the
    total capacity in its release→due window (2 weeks × 10h):
    provably infeasible, not a heuristic miss."""
    result = K.compute_arrangement(
        tasks=[
            _task(
                "impossible", "tgt", {"kind": "exact", "hours": 25},
                timeframe_commitment="firm", due_week=1,
            )
        ],
        capacity_hours_per_week=10,
        target_project_id="tgt",
        start_week=ANCHOR,
    )
    sustainable = result["sustainable"]
    assert sustainable["status"] == "no sustainable arrangement"
    assert sustainable["feasibility_class"] == "demonstrated_infeasible"
    assert result["target"]["feasibility_class"] == "demonstrated_infeasible"


# ---------------------------------------------------------------------------
# 1. person resolution + competing-work filter
# ---------------------------------------------------------------------------


def test_person_resolution_owner_null_project(ve_conn):
    """The decisive real-data break, fixed: a project with
    owner_id NULL in a one-person account resolves the account's
    person at assembly, and the arrangement computes."""
    person = _person()
    project = ve_service.create_project(
        M.ProjectCreate(title="Unowned build", status="Active"), ALICE
    )
    assert project["owner_id"] is None
    ve_service.create_task(
        M.TaskCreate(
            title="Frame the build",
            project_id=project["id"],
            estimated_hours=10,
            completion_criteria="framing done",
        ),
        ALICE,
    )
    proposal = TD.assemble_diagnosis(ALICE, project["id"])
    diagnosis = proposal["diagnosis"]
    assert diagnosis["person_id"] == person["id"]
    qids = {q["id"] for q in diagnosis["unresolved_questions"]}
    assert "q:capacity" not in qids
    proposal = TD.compute_diagnosis_arrangement(
        ALICE, proposal["id"], start_week=ANCHOR
    )
    assert proposal["arrangement"]["status"] == "ok"
    assert proposal["basis"]["person_id"] == person["id"]


def test_competing_filter_includes_unowned_and_supported(ve_conn):
    """The world includes Ready/Active projects the person owns,
    supports, or that have no recorded owner — and excludes
    another person's owned project."""
    person = _person()
    other = _person(name="Other Person")
    target = ve_service.create_project(
        M.ProjectCreate(
            title="Target", status="Draft", owner_id=person["id"]
        ),
        ALICE,
    )
    ve_service.create_task(
        M.TaskCreate(
            title="Target work",
            project_id=target["id"],
            estimated_hours=5,
            completion_criteria="done",
        ),
        ALICE,
    )

    def _competing(title, **kw):
        p = ve_service.create_project(M.ProjectCreate(title=title, **kw), ALICE)
        ve_service.create_task(
            M.TaskCreate(
                title=f"{title} work",
                project_id=p["id"],
                estimated_hours=3,
                completion_criteria="done",
            ),
            ALICE,
        )
        return p

    _competing("Unowned competitor", status="Active")
    _competing(
        "Supported competitor",
        status="Active",
        owner_id=other["id"],
        supporting_owner_ids=[person["id"]],
    )
    _competing("Foreign competitor", status="Active", owner_id=other["id"])
    _competing("Draft competitor", status="Draft")  # not Ready/Active

    proposal = TD.assemble_diagnosis(ALICE, target["id"])
    world = TD._assemble_world(ALICE, proposal["diagnosis"])
    # Exactly the unowned + supported competitors' tasks are in
    # the world; the foreign and the Draft projects are not.
    titles = {p["id"]: p["title"] for p in S.list_projects(ALICE)}
    world_titles = {
        titles[e["project_id"]]
        for e in world["kernel_kwargs"]["tasks"]
        if e["project_id"] != target["id"]
    }
    assert world_titles == {"Unowned competitor", "Supported competitor"}


def test_zero_person_diagnosis_persists_and_computation_refuses(ve_conn):
    """No person in the account at all: the diagnosis still
    assembles and persists with person_id None and the named
    capacity question; only the arrangement computation refuses,
    saying the diagnosis stands."""
    project = ve_service.create_project(
        M.ProjectCreate(title="Orphan undertaking", status="Active"), ALICE
    )
    ve_service.create_task(
        M.TaskCreate(
            title="Some work",
            project_id=project["id"],
            estimated_hours=5,
            completion_criteria="done",
        ),
        ALICE,
    )
    proposal = TD.assemble_diagnosis(ALICE, project["id"])
    assert proposal["state"] == "pending"
    diagnosis = proposal["diagnosis"]
    assert diagnosis["person_id"] is None
    questions = {q["id"]: q for q in diagnosis["unresolved_questions"]}
    assert "q:capacity" in questions
    assert "capacity person" in questions["q:capacity"]["question"]
    assert "Name the person whose capacity" in questions["q:capacity"]["discovery"]
    with pytest.raises(ValueError) as excinfo:
        TD.compute_diagnosis_arrangement(ALICE, proposal["id"], start_week=ANCHOR)
    message = str(excinfo.value)
    assert "Capacity computation is unavailable" in message
    assert "diagnosis itself stands" in message
    # The diagnosis is still there, untouched by the refusal.
    assert TD.get_diagnosis_proposal(ALICE, proposal["id"]) is not None


# ---------------------------------------------------------------------------
# 2. deadline standing
# ---------------------------------------------------------------------------


def _deadline_span(standing: str) -> dict:
    return {
        "start": "2026-11-13",
        "end": "2026-11-13",
        "origin": "visitor-recorded",
        "standing": standing,
        "role": "deadline",
        "effort": {"kind": "unknown"},
        "basis": ["founder-declared date"],
        "method": "visitor declaration",
    }


def _deadline_world() -> dict:
    person = _person()
    project = ve_service.create_project(
        M.ProjectCreate(
            title="Deadline project", status="Active", owner_id=person["id"]
        ),
        ALICE,
    )
    # 30h at 10h/week finishes in week 2 — past a week-1 deadline
    # IF the deadline binds.
    ve_service.create_task(
        M.TaskCreate(
            title="Long build",
            project_id=project["id"],
            estimated_hours=30,
            completion_criteria="built",
        ),
        ALICE,
    )
    return {"person": person, "project": project}


def test_deadline_span_binds_only_as_established_commitment(ve_conn):
    w = _deadline_world()
    # A visitor-target deadline does not bind.
    recorded = T.record_span(ALICE, w["project"]["id"], _deadline_span("visitor target"))
    proposal = TD.assemble_diagnosis(ALICE, w["project"]["id"])
    proposal = TD.compute_diagnosis_arrangement(
        ALICE, proposal["id"], start_week=ANCHOR
    )
    violations = proposal["arrangement"]["earliest_found"]["firm_violations"]
    assert not any(v["kind"] == "project_deadline" for v in violations)

    # The same date as an established commitment binds.
    T.withdraw_span(ALICE, w["project"]["id"], recorded["id"])
    T.record_span(
        ALICE, w["project"]["id"], _deadline_span("established commitment")
    )
    proposal = TD.assemble_diagnosis(ALICE, w["project"]["id"])
    proposal = TD.compute_diagnosis_arrangement(
        ALICE, proposal["id"], start_week=ANCHOR
    )
    violations = proposal["arrangement"]["earliest_found"]["firm_violations"]
    assert any(v["kind"] == "project_deadline" for v in violations)


# ---------------------------------------------------------------------------
# 3. allocation coverage — the double-count fix
# ---------------------------------------------------------------------------


def test_allocation_coverage_prevents_double_count(ve_conn):
    """Two target tasks (6h + 4h exact) are fully covered by 10h
    of recorded allocations for their project: they come out
    pre-completed demanding no free capacity, the allocations
    still pre-consume week 0, and one uncovered 5h task still
    demands capacity (in week 1, week 0 being fully allocated)."""
    person = _person()
    project = ve_service.create_project(
        M.ProjectCreate(
            title="Covered project", status="Active", owner_id=person["id"]
        ),
        ALICE,
    )
    # Creation order matters: coverage pools are spent in record
    # order, and the record's order is most-recently-touched first
    # (storage.list_tasks). The uncovered task is created FIRST so
    # it stands last in record order, behind the covered pair.
    extra = ve_service.create_task(
        M.TaskCreate(
            title="Uncovered extra", project_id=project["id"],
            estimated_hours=5, completion_criteria="done",
        ),
        ALICE,
    )
    cov_a = ve_service.create_task(
        M.TaskCreate(
            title="Covered A", project_id=project["id"],
            estimated_hours=6, completion_criteria="done",
        ),
        ALICE,
    )
    cov_b = ve_service.create_task(
        M.TaskCreate(
            title="Covered B", project_id=project["id"],
            estimated_hours=4, completion_criteria="done",
        ),
        ALICE,
    )
    T.record_allocation(ALICE, person["id"], ANCHOR, 6, project_id=project["id"])
    T.record_allocation(ALICE, person["id"], ANCHOR, 4, project_id=project["id"])

    proposal = TD.assemble_diagnosis(ALICE, project["id"])
    proposal = TD.compute_diagnosis_arrangement(
        ALICE, proposal["id"], start_week=ANCHOR
    )
    arrangement = proposal["arrangement"]
    task_weeks = arrangement["earliest_found"]["task_weeks"]
    # Covered tasks: pre-completed at boundary 0, no hours drawn.
    for covered in (cov_a, cov_b):
        entry = task_weeks[covered["id"]]
        assert entry["hours_by_week"] == {}
        assert entry["finish_boundary"] == 0
    # The uncovered task still demands capacity — week 1, since
    # week 0's 10h are fully consumed by the established hours.
    assert task_weeks[extra["id"]]["hours_by_week"] == {"1": 5.0}
    assert task_weeks[extra["id"]]["finish_boundary"] == 2
    finish = arrangement["earliest_found"]["project_finish"][project["id"]]
    assert finish["complete"] is True
    assert finish["elapsed_weeks"] == 2.0
    # The allocations still pre-consume, exactly once.
    sustainable = arrangement["sustainable"]
    assert sustainable["status"] == "sustainable"
    assert sustainable["constraint_set"]["established_hours_by_week"] == {
        "0": 10.0
    }


def test_coverage_never_marks_non_exact_or_done(ve_conn):
    """Coverage is provable-only: an interval-effort node is never
    auto-marked even with a deep pool, and a Done task does not
    spend the pool."""
    person = _person()
    project = ve_service.create_project(
        M.ProjectCreate(
            title="Mixed project", status="Active", owner_id=person["id"]
        ),
        ALICE,
    )
    ve_service.create_task(
        M.TaskCreate(
            title="Already done", project_id=project["id"],
            estimated_hours=10, completion_criteria="done", status="Done",
        ),
        ALICE,
    )
    open_task = ve_service.create_task(
        M.TaskCreate(
            title="Open exact", project_id=project["id"],
            estimated_hours=10, completion_criteria="done",
        ),
        ALICE,
    )
    T.record_allocation(ALICE, person["id"], ANCHOR, 10, project_id=project["id"])
    proposal = TD.assemble_diagnosis(ALICE, project["id"])
    # Give the open task an interval effort through a correction:
    # with a 10h pool it must NOT be marked (not exact), while if
    # it were exact the Done task must not have spent the pool.
    node_id = f"task:{open_task['id']}"
    proposal = TD.edit_diagnosis_proposal(
        ALICE,
        proposal["id"],
        {"tasks": {node_id: {"effort": {"kind": "interval", "low_hours": 8, "high_hours": 12}}}},
    )
    world = TD._assemble_world(ALICE, proposal["diagnosis"])
    entries = {e["id"]: e for e in world["kernel_kwargs"]["tasks"]}
    assert "established" not in entries[open_task["id"]]


# ---------------------------------------------------------------------------
# 6. evidential confidence independence
# ---------------------------------------------------------------------------


def test_evidential_confidence_independent_and_preserved(ve_conn):
    person = _person()
    project = ve_service.create_project(
        M.ProjectCreate(
            title="Evidence project", status="Active", owner_id=person["id"]
        ),
        ALICE,
    )
    task = ve_service.create_task(
        M.TaskCreate(
            title="Measured work", project_id=project["id"],
            estimated_hours=10, completion_criteria="done",
        ),
        ALICE,
    )
    proposal = TD.assemble_diagnosis(ALICE, project["id"])
    diagnosis = proposal["diagnosis"]
    # The node's effort-precision label is "exact"; the diagnosis's
    # evidential confidence is its own, unassessed, standing.
    node = {n["id"]: n for n in diagnosis["tasks"]}[f"task:{task['id']}"]
    assert node["confidence_label"] == "exact"
    assert diagnosis["evidential_confidence"] == "unassessed"
    assert diagnosis["evidential_basis"] == ""
    # A correction (new version) preserves both, distinctly.
    edited = TD.edit_diagnosis_proposal(
        ALICE,
        proposal["id"],
        {"tasks": {node["id"]: {"title": "Measured work, renamed"}}},
    )
    assert edited["version"] == proposal["version"] + 1
    assert edited["diagnosis"]["evidential_confidence"] == "unassessed"
    assert edited["diagnosis"]["evidential_basis"] == ""


# ---------------------------------------------------------------------------
# 5. feasibility rendering in seat context (semantic, not verbal)
# ---------------------------------------------------------------------------


def _fake_proposal(status: str, feasibility_class) -> dict:
    target = {
        "earliest_found": {
            "elapsed_weeks": 3,
            "finish_boundary": 3,
            "unresolved_task_ids": [],
        },
        "sustainable_status": status,
    }
    if feasibility_class is not None:
        target["feasibility_class"] = feasibility_class
    return {
        "version": 1,
        "state": "pending",
        "diagnosis": {"requirements": [], "tasks": [], "unresolved_questions": []},
        "arrangement": {"target": target, "labels": {}, "displacement": {}},
        "basis": {},
    }


@pytest.mark.parametrize(
    "status,feasibility_class,fragment",
    [
        ("no sustainable arrangement", "heuristic_failure", "not a proof that none exists"),
        ("no sustainable arrangement", "horizon_exhaustion", "planning horizon"),
        ("no sustainable arrangement", "demonstrated_infeasible", "demonstrably cannot be met"),
    ],
)
def test_verdict_line_semantic_rendering(
    ve_conn, monkeypatch, status, feasibility_class, fragment
):
    monkeypatch.setattr(
        TD,
        "latest_diagnosis_proposal",
        lambda user_id, project_id: _fake_proposal(status, feasibility_class),
    )
    lines = CP._temporal_lines(ALICE, {"id": "p1"})
    verdict = [l for l in lines if l.startswith("- Sustainable verdict:")]
    assert len(verdict) == 1
    assert fragment in verdict[0]


def test_verdict_line_plain_for_feasible_and_legacy(ve_conn, monkeypatch):
    monkeypatch.setattr(
        TD,
        "latest_diagnosis_proposal",
        lambda user_id, project_id: _fake_proposal("sustainable", "feasible"),
    )
    lines = CP._temporal_lines(ALICE, {"id": "p1"})
    assert "- Sustainable verdict: sustainable." in lines
    # An arrangement stored before the classification existed
    # renders the plain line too.
    monkeypatch.setattr(
        TD,
        "latest_diagnosis_proposal",
        lambda user_id, project_id: _fake_proposal("unknown", None),
    )
    lines = CP._temporal_lines(ALICE, {"id": "p1"})
    assert "- Sustainable verdict: unknown." in lines


# ---------------------------------------------------------------------------
# 7. committed vs demand in seat context
# ---------------------------------------------------------------------------


def test_capacity_lines_demand_established_and_never_committed(
    ve_conn, conv_store
):
    person = ve_service.create_person(M.PersonCreate(name="Sam Reyes"), ALICE)
    ve_service.upsert_capacity_profile(
        M.CapacityProfileUpsert(person_id=person["id"], weekly_capacity_hours=20),
        ALICE,
    )
    project = ve_service.create_project(
        M.ProjectCreate(
            title="Winter client season",
            status="Active",
            owner_id=person["id"],
            estimated_weekly_hours=25,
        ),
        ALICE,
    )
    monday = (date.today() - timedelta(days=date.today().weekday())).isoformat()
    T.record_allocation(ALICE, person["id"], monday, 6, project_id=project["id"])
    block = CP.build_context_preparation(
        ALICE,
        {"sheet_type": "bench", "entity_type": "project", "entity_id": project["id"]},
        conversation_store=conv_store,
        conversation_id="live",
    )
    assert block is not None
    assert "estimated demand 25" in block
    assert "established allocations 6h this week" in block
    assert "estimated demand exceeds recorded capacity by 5" in block
    assert "committed" not in block
    assert "This project is estimated at 25h/week." in block


# ---------------------------------------------------------------------------
# 3b. S1 follow-up — pre-completed but unresolved tasks must not crash
# ---------------------------------------------------------------------------


def test_precompleted_unresolved_task_does_not_crash():
    """Regression (found by the S1 real-data proof on staging,
    2026-11-28): a Done task with unknown effort is pre-completed
    AND unresolved — excluded from the pass's resolvable set. S1's
    seeding put it in `completed` anyway and the results builder
    crashed on its missing hours_by_week entry (KeyError). The
    arrangement must complete; the Done task still counts toward
    its project through the pre-completed path and demands no
    capacity."""
    result = K.compute_arrangement(
        tasks=[
            _task("done_unknown", "other", {"kind": "unknown"}, status="Done"),
            _task("t1", "tgt", {"kind": "exact", "hours": 10}),
        ],
        capacity_hours_per_week=10,
        target_project_id="tgt",
        start_week=ANCHOR,
    )
    assert result["target"]["sustainable_status"] == "sustainable"
    # The target's own work scheduled normally in the sustainable pass.
    assert result["sustainable"]["target_finish"]["complete"] is True
    assert "t1" in result["sustainable"]["target_placement"]
    # The Done/unknown task is reported unresolved and never
    # scheduled (pre-S1 semantics for unresolved work, unchanged:
    # its project's completeness stays uncertified because the
    # effort is unknown — the regression is the crash, not this).
    assert "done_unknown" in result["baseline"]["unresolved_task_ids"]
    assert "done_unknown" not in result["sustainable"]["target_placement"]

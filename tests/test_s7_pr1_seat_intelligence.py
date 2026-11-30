"""Remediation S7 PR1 — seat-facing intelligence parity (K1/K4/K5).

The forensic finding this pins: the kernel computed from estimates
and capacity the seat could not see — no rendered surface stated a
task's recorded estimate, and an owner-less project's capacity line
was suppressed because ``project.owner_id`` was NULL, so seats
inferred "no diagnosis ⇒ no estimates" from an invisible record.

Pinned here:

  G1. the capability advertisement states the division of labour —
      standing replays what is recorded and computes nothing;
      hypothetical is the only capability that derives a finish
      or feasibility;
  G2. for a Tier 2-shaped fixture (owner_id NULL, one capacity
      person, mixed estimated/unestimated tasks) the rendered
      subject context carries each task's estimate or its recorded
      absence, the task ids, and the capacity line at the same
      weekly figure the temporal assembler resolves;
  G3. the standing executor's summary (fold path AND diagnosis
      path) carries the recorded-effort line with totals matching
      the fixture's task records, and the figures ride the detail.

Conventions mirror test_capability_access: ALICE = "u1"; the VE
store is an in-memory connection. No real provider calls.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from local_ai.conversation import capability_access as CA
from local_ai.conversation import context_preparation as CP
from local_ai.conversation import subject_context as SC
from local_ai.conversation.store import ConversationStore
from local_ai.vision_execution import models as M
from local_ai.vision_execution import service as ve_service
from local_ai.vision_execution import storage as S
from local_ai.vision_execution import temporal_diagnosis as TD

ALICE = "u1"
CAPACITY = 25.0
ESTIMATES = [4, 4, 3, 3, 3, 5, 3]  # Tier 2's recorded shape: 25h total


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


def _tier2_shaped() -> dict:
    """One person with a capacity profile; one Draft project with
    owner_id NULL (the live Tier 2 shape); seven estimated tasks
    plus one with no estimate recorded."""
    person = ve_service.create_person(M.PersonCreate(name="Sam Reyes"), ALICE)
    S.upsert_capacity_profile(
        M.CapacityProfileUpsert(
            person_id=person["id"], weekly_capacity_hours=CAPACITY
        ),
        ALICE,
    )
    project = ve_service.create_project(
        M.ProjectCreate(
            title="Tier 2 — Validation trials",
            status="Draft",
            estimated_weekly_hours=3,
        ),
        ALICE,
    )
    assert project.get("owner_id") is None  # the fixture's premise
    titles = [
        "Stage 0 smoke",
        "N1 demo",
        "Write up findings",
        "S1 trial",
        "S2 trial",
        "Firebrand validation",
        "Bear validation",
        "Raven validation",
    ]
    hours = [4, 4, None, 3, 3, 3, 5, 3]
    tasks = []
    for title, estimate in zip(titles, hours):
        kw: dict = {"title": title, "project_id": project["id"], "status": "Todo"}
        if estimate is not None:
            kw["estimated_hours"] = estimate
        tasks.append(ve_service.create_task(M.TaskCreate(**kw), ALICE))
    return {"person": person, "project": project, "tasks": tasks}


# ---------------------------------------------------------------------------
# G1 — the advertisement states the division of labour
# ---------------------------------------------------------------------------


def test_advertisement_states_the_division_of_labour():
    text = CA.CAPABILITY_ADVERTISEMENT
    # Standing: a replay of the recorded, computing nothing, and
    # explicitly not a feasibility answer without a diagnosis.
    assert "a stored arrangement replayed if a diagnosis is recorded" in text
    assert "it computes nothing" in text
    assert (
        "cannot answer feasibility for an undertaking with no "
        "recorded diagnosis" in text
    )
    # Hypothetical: the only deriving capability, and the word
    # feasibility belongs to its gloss.
    assert "the only capability that derives a finish or feasibility" in text
    # The syntax examples and the rest of the advertisement stand.
    assert '[[invoke: temporal.standing {"project_id": "<id or name>"}]]' in text
    assert "[[invoke: temporal.standing {}]]" in text
    assert "provisional estimates" in text


# ---------------------------------------------------------------------------
# G2 — the rendered context carries estimates, ids, and the
# assembler's own capacity figure for an owner-less project
# ---------------------------------------------------------------------------


def test_subject_context_renders_estimates_ids_and_capacity(ve_conn, conv_store):
    world = _tier2_shaped()
    project = world["project"]
    ctx = {
        "sheet_type": "bench",
        "entity_type": "project",
        "entity_id": project["id"],
    }
    # The seat-facing context as the turn assembles it: the
    # selected-subject block (task lines) plus the preparation
    # block (recorded surroundings, incl. capacity).
    subject_block = SC.build_subject_context(ALICE, ctx)
    prep_block = CP.build_context_preparation(
        ALICE, ctx, conversation_store=conv_store
    )
    assert subject_block is not None and prep_block is not None
    block = subject_block + "\n" + prep_block
    # Each task line: estimate or its recorded absence, plus the id.
    for task in world["tasks"]:
        estimate = task.get("estimated_hours")
        if estimate is not None:
            rendered = f"{estimate:g}h estimated"
        else:
            rendered = "no estimate recorded"
        assert f"- [Todo] {task['title']}; {rendered} (id: {task['id']})" in block
    # Capacity parity: the figure is the assembler's own resolution
    # for this project — owner_id (None) else the account's single
    # person — read through storage exactly as the assembler reads.
    person_id = TD.single_person_id(ALICE)
    assert person_id == world["person"]["id"]
    profile = S.get_capacity_profile(person_id, ALICE)
    assembler_figure = float(profile["weekly_capacity_hours"])
    assert assembler_figure == CAPACITY
    assert "Capacity — Sam Reyes:" in block
    assert f"recorded capacity {assembler_figure:g}h/week" in block


# ---------------------------------------------------------------------------
# G3 — the standing result carries the recorded-effort line
# ---------------------------------------------------------------------------


def test_standing_fold_path_reports_recorded_effort(ve_conn):
    world = _tier2_shaped()
    out = CA.execute_capability(
        ALICE,
        "champion",
        "temporal.standing",
        {"project_id": world["project"]["id"]},
    )
    assert out["status"] == "ok"
    assert out["detail"]["source"] == "standing_fold"
    expected_total = sum(ESTIMATES)
    assert (
        f"recorded effort: 7 task(s) estimated, {expected_total:g}h total; "
        "1 without estimates" in out["summary_text"]
    )
    effort = out["detail"]["recorded_effort"]
    assert effort == {
        "estimated_tasks": 7,
        "total_hours": float(expected_total),
        "unestimated_tasks": 1,
    }


def test_standing_diagnosis_path_reports_recorded_effort(ve_conn):
    world = _tier2_shaped()
    TD.assemble_diagnosis(ALICE, world["project"]["id"])
    out = CA.execute_capability(
        ALICE,
        "champion",
        "temporal.standing",
        {"project_id": world["project"]["id"]},
    )
    assert out["status"] == "ok"
    assert out["detail"]["source"] == "diagnosis_proposal"
    expected_total = sum(ESTIMATES)
    assert (
        f"recorded effort: 7 task(s) estimated, {expected_total:g}h total; "
        "1 without estimates" in out["summary_text"]
    )
    assert out["detail"]["recorded_effort"]["total_hours"] == float(expected_total)

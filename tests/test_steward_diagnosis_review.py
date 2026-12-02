"""Stage 2 PR 3a — diagnosis proposals in the steward review queue.

Temporal diagnosis proposals (Vision Execution) join the existing
/steward/review surface as a ninth item kind, ``diagnosis``:

- GET /steward/review lists the latest proposal per project in a
  verdict-actionable state (pending / approved only —
  ``partially_established`` is excluded because it has no withdraw
  path, so a reject verdict could not be honoured).
- accept dispatches to the diagnosis lifecycle: pending →
  approve, approved → establish.
- reject withdraws; unresolve records without transitioning.
- Unknown and foreign proposal ids are the route's
  indistinguishable 404, exactly like narrative items.
- Every verdict lands in the steward verdict log with kind
  ``diagnosis``; the narrative rejection-dismissal write does not
  apply (it targets narrative thread proposals).

Fixtures follow tests/test_steward_phase1.py (route client +
tmp narrative store) and tests/test_temporal_diagnosis.py
(in-memory VE connection, assemble → compute arrangement so
approve/establish can succeed).
"""

from __future__ import annotations

import sqlite3

import pytest

from local_ai.narrative import NarrativeStore
from local_ai.vision_execution import models as M
from local_ai.vision_execution import service as ve_service
from local_ai.vision_execution import storage as S
from local_ai.vision_execution import temporal_diagnosis as TD

USER = "user-1"
OTHER = "user-2"
ANCHOR = "2026-11-02"  # a Monday


@pytest.fixture()
def ve_conn(monkeypatch: pytest.MonkeyPatch):
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    conn.row_factory = sqlite3.Row
    S.init_db(conn)
    monkeypatch.setattr(S, "get_connection", lambda: conn)
    yield conn
    conn.close()


def _seed_proposal(user=USER, title="Diagnosis target", compute=True):
    """One project with one estimated task, diagnosed. Returns
    (project, proposal) with the proposal pending — and with an
    arrangement attached when ``compute`` is true, so approval
    (and then establishment) can succeed."""
    person = ve_service.create_person(M.PersonCreate(name="Sam Reyes"), user)
    S.upsert_capacity_profile(
        M.CapacityProfileUpsert(
            person_id=person["id"], weekly_capacity_hours=10
        ),
        user,
    )
    project = ve_service.create_project(
        M.ProjectCreate(
            title=title, status="Draft", owner_id=person["id"]
        ),
        user,
    )
    ve_service.create_task(
        M.TaskCreate(
            title="Do the work",
            project_id=project["id"],
            estimated_hours=10,
            completion_criteria="work recorded",
        ),
        user,
    )
    proposal = TD.assemble_diagnosis(user, project["id"])
    if compute:
        proposal = TD.compute_diagnosis_arrangement(
            user, proposal["id"], start_week=ANCHOR
        )
    return project, proposal


def _route_client(tmp_path, monkeypatch, user=USER):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    import api.routes.steward_review_routes as review_routes
    from api.routes.auth_routes import get_current_user

    app = FastAPI()
    app.include_router(review_routes.router)
    app.dependency_overrides[get_current_user] = lambda: {"id": user}
    monkeypatch.setattr(
        review_routes,
        "get_narrative_store",
        lambda: NarrativeStore(db_path=tmp_path / "narrative.db"),
    )
    return TestClient(app, raise_server_exceptions=False)


def _diagnosis_items(client):
    resp = client.get("/steward/review")
    assert resp.status_code == 200
    return [
        item
        for item in resp.json()["items"]
        if item["item_kind"] == "diagnosis"
    ]


# -- list_reviewable_diagnosis_proposals ------------------------------------


def test_reviewable_latest_per_project_pending_and_approved(ve_conn):
    project, proposal = _seed_proposal()
    # A second version supersedes the first: only the latest is
    # reviewable.
    newer = TD.assemble_diagnosis(USER, project["id"])
    reviewable = TD.list_reviewable_diagnosis_proposals(USER)
    assert [p["id"] for p in reviewable] == [newer["id"]]
    assert reviewable[0]["state"] == "pending"
    # Approved stays reviewable (accept can still establish it).
    _, second = _seed_proposal(title="Second target")
    TD.approve_diagnosis_proposal(USER, second["id"])
    by_id = {
        p["id"]: p for p in TD.list_reviewable_diagnosis_proposals(USER)
    }
    assert by_id[second["id"]]["state"] == "approved"
    # The superseded first version never reappears.
    assert proposal["id"] not in by_id


def test_reviewable_excludes_withdrawn_and_other_users(ve_conn):
    _, proposal = _seed_proposal()
    TD.withdraw_diagnosis_proposal(USER, proposal["id"])
    assert TD.list_reviewable_diagnosis_proposals(USER) == []
    _seed_proposal(user=OTHER, title="Someone else's target")
    assert TD.list_reviewable_diagnosis_proposals(USER) == []
    assert len(TD.list_reviewable_diagnosis_proposals(OTHER)) == 1


# -- Routes -------------------------------------------------------------------


def test_route_lists_seeded_diagnosis_item(ve_conn, tmp_path, monkeypatch):
    project, proposal = _seed_proposal()
    client = _route_client(tmp_path, monkeypatch)
    items = _diagnosis_items(client)
    assert len(items) == 1
    item = items[0]
    assert item["item_id"] == f"diagnosis:{proposal['id']}"
    assert item["surface"] == "queue_card"
    assert item["status"] == "pending"
    assert item["thread_id"] == project["id"]
    assert "Diagnosis target" in item["title"]
    payload = item["payload"]
    assert payload["project_id"] == project["id"]
    assert payload["project_title"] == "Diagnosis target"
    assert payload["version"] == proposal["version"]
    assert payload["state"] == "pending"
    assert payload["diagnosis_kind"] == "temporal_diagnosis"
    assert payload["has_arrangement"] is True


def test_route_accept_approves_then_establishes(
    ve_conn, tmp_path, monkeypatch
):
    _, proposal = _seed_proposal()
    client = _route_client(tmp_path, monkeypatch)
    resp = client.post(f"/steward/review/diagnosis/{proposal['id']}/accept")
    assert resp.status_code == 200
    assert resp.json()["status"] == "approved"
    assert (
        TD.get_diagnosis_proposal(USER, proposal["id"])["state"]
        == "approved"
    )
    # Still listed — an approved diagnosis can still be verdicted.
    items = _diagnosis_items(client)
    assert [i["status"] for i in items] == ["approved"]
    resp = client.post(f"/steward/review/diagnosis/{proposal['id']}/accept")
    assert resp.status_code == 200
    assert resp.json()["status"] == "established"
    assert (
        TD.get_diagnosis_proposal(USER, proposal["id"])["state"]
        == "established"
    )
    # Decided items leave the queue.
    assert _diagnosis_items(client) == []


def test_route_reject_withdraws(ve_conn, tmp_path, monkeypatch):
    _, first = _seed_proposal()
    _, second = _seed_proposal(title="Second target")
    client = _route_client(tmp_path, monkeypatch)
    resp = client.post(f"/steward/review/diagnosis/{second['id']}/reject")
    assert resp.status_code == 200
    assert resp.json()["status"] == "withdrawn"
    assert (
        TD.get_diagnosis_proposal(USER, second["id"])["state"]
        == "withdrawn"
    )
    remaining = _diagnosis_items(client)
    assert [i["item_id"] for i in remaining] == [
        f"diagnosis:{first['id']}"
    ]


def test_route_unresolve_records_without_transition(
    ve_conn, tmp_path, monkeypatch
):
    _, proposal = _seed_proposal()
    client = _route_client(tmp_path, monkeypatch)
    resp = client.post(
        f"/steward/review/diagnosis/{proposal['id']}/unresolve"
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "pending"
    assert (
        TD.get_diagnosis_proposal(USER, proposal["id"])["state"]
        == "pending"
    )
    assert len(_diagnosis_items(client)) == 1


def test_route_unknown_and_foreign_diagnosis_ids_are_404(
    ve_conn, tmp_path, monkeypatch
):
    _, proposal = _seed_proposal()
    client = _route_client(tmp_path, monkeypatch)
    unknown = client.post("/steward/review/diagnosis/nope/accept")
    assert unknown.status_code == 404
    # Foreign id: another user's client sees the identical 404.
    foreign_client = _route_client(tmp_path, monkeypatch, user=OTHER)
    foreign = foreign_client.post(
        f"/steward/review/diagnosis/{proposal['id']}/accept"
    )
    assert foreign.status_code == 404
    assert foreign.json() == unknown.json()
    # And the proposal is untouched.
    assert (
        TD.get_diagnosis_proposal(USER, proposal["id"])["state"]
        == "pending"
    )


def test_route_accept_without_arrangement_is_400(
    ve_conn, tmp_path, monkeypatch
):
    # A pending diagnosis with no arrangement computed: approval
    # refuses (DiagnosisConflict), which the route's existing
    # ValueError mapping renders as a 400 carrying the message.
    _, proposal = _seed_proposal(compute=False)
    client = _route_client(tmp_path, monkeypatch)
    resp = client.post(f"/steward/review/diagnosis/{proposal['id']}/accept")
    assert resp.status_code == 400
    assert "arrangement" in resp.json()["detail"]


def test_verdict_log_records_diagnosis_verdicts(
    ve_conn, tmp_path, monkeypatch
):
    _, first = _seed_proposal()
    _, second = _seed_proposal(title="Second target")
    client = _route_client(tmp_path, monkeypatch)
    assert (
        client.post(
            f"/steward/review/diagnosis/{first['id']}/accept"
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/steward/review/diagnosis/{second['id']}/reject"
        ).status_code
        == 200
    )
    store = NarrativeStore(db_path=tmp_path / "narrative.db")
    try:
        verdicts = store.verdicts_for(USER, item_kind="diagnosis")
    finally:
        store.close()
    by_item = {v.item_id: v.verdict for v in verdicts}
    assert by_item == {
        first["id"]: "accepted",
        second["id"]: "rejected",
    }
    assert all(v.item_kind == "diagnosis" for v in verdicts)


# -- §5 registry ---------------------------------------------------------------


def test_capability_registry_steward_review_entry():
    from local_ai.council.capabilities import (
        EXECUTOR_CLASSES,
        executor_classes,
        get_capability,
    )

    assert EXECUTOR_CLASSES == (
        "system",
        "seat-executable",
        "visitor-operated",
        "planned",
    )
    entry = get_capability("steward_review")
    assert entry is not None
    assert entry.primary_seat is None
    assert entry.implementation == "available"
    assert entry.verification == "unverified"
    assert executor_classes(entry) == ("visitor-operated",)
    # Derivation: planned capabilities derive ("planned",);
    # available-but-unclassified entries derive ().
    assert executor_classes(get_capability("convened_council")) == (
        "planned",
    )
    assert executor_classes(get_capability("seat_chat")) == ()

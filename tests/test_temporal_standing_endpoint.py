"""GET /vision-execution/temporal/standing (Temporal Remediation S2).

The server fold is the single temporal authority; this endpoint serves
it directly. These tests pin:

  (a) the endpoint's projects / allocations / fold_seq EQUAL
      ``derive_temporal_standing``'s output for the same fixture DB
      state — the endpoint is the fold, not a re-derivation;
  (b) the persons capacity picture: reserved hours from the current
      week's allocation bucket against the capacity profile, with an
      over-reserved person showing a NEGATIVE free figure and an
      explicit deficit (deficits are preserved, never clamped);
  (c) isolation in the sibling routes' conventions: unauthenticated
      requests are 401, and another owner's standing contains none of
      the first owner's projects or persons;
  (d) ``?project_id=`` narrows the projects map only.

Fixture style follows tests/test_decisions_security_remediation.py
(tmp-path VE database, ASGI-driven requests, session user overridden).
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from fastapi import FastAPI

from api.routes.auth_routes import get_current_user
from api.routes import vision_execution as ve_routes
from local_ai.vision_execution import models as ve_models
from local_ai.vision_execution import storage as ve_storage
from local_ai.vision_execution import temporal_standing as T


@pytest.fixture()
def ve_ctx(tmp_path, monkeypatch):
    db_path = tmp_path / "ve.db"
    conn = ve_storage.open_sqlite_with_ve_pragmas(db_path)
    monkeypatch.setattr(ve_storage, "get_connection", lambda: conn)
    ve_storage.init_db(conn)
    yield conn
    conn.close()


def _run_asgi(app, method: str, path: str):
    """Drive one request through the app's ASGI interface (no httpx here)."""
    import asyncio
    import json

    path_only, _, query = path.partition("?")
    scope = {
        "type": "http",
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": path_only,
        "raw_path": path_only.encode(),
        "query_string": query.encode(),
        "headers": [],
        "client": ("testclient", 50000),
        "server": ("testserver", 80),
    }
    messages: list[dict] = []
    sent = False

    async def receive():
        nonlocal sent
        if not sent:
            sent = True
            return {"type": "http.request", "body": b"", "more_body": False}
        return {"type": "http.disconnect"}

    async def send(message: dict) -> None:
        messages.append(message)

    asyncio.run(app(scope, receive, send))
    start = next(m for m in messages if m["type"] == "http.response.start")
    raw = b"".join(m.get("body", b"") for m in messages if m["type"] == "http.response.body")
    return start["status"], json.loads(raw.decode() or "{}")


def _app_for(uid: str | None) -> FastAPI:
    app = FastAPI()
    app.include_router(ve_routes.router)
    if uid is not None:
        app.dependency_overrides[get_current_user] = lambda: {"id": uid}
    return app


def _make_user(email: str) -> str:
    return str(ve_storage.create_user_account(email, "pw", "Test")["id"])


def _make_project(uid: str, title: str) -> str:
    ini = ve_storage.create_initiative(
        ve_models.InitiativeCreate(title=f"{title} initiative", brief="b"), uid
    )
    proj = ve_storage.create_project(
        ve_models.ProjectCreate(initiative_id=str(ini["id"]), title=title), uid
    )
    return str(proj["id"])


def _make_person(uid: str, name: str) -> str:
    return str(ve_storage.create_person(ve_models.PersonCreate(name=name), uid)["id"])


def _set_capacity(uid: str, person_id: str, hours: float) -> None:
    ve_storage.upsert_capacity_profile(
        ve_models.CapacityProfileUpsert(person_id=person_id, weekly_capacity_hours=hours),
        uid,
    )


def _current_monday() -> str:
    today = date.today()
    return (today - timedelta(days=today.weekday())).isoformat()


ENVELOPE = {
    "start": "2026-10-20",
    "end": "2026-12-01",
    "origin": "evidence-recovered",
    "standing": "evidence-recovered envelope",
    "role": "window",
    "effort": {"kind": "exact", "hours": 12.0},
    "basis": ["recorded task due dates 2026-12-01"],
    "method": "evidence recovery over recorded task due dates",
}


@pytest.fixture()
def world(ve_ctx):
    """User A: one project with a span, three persons — one
    over-reserved this week (deficit), one with capacity and no
    allocations, one allocated with NO capacity profile."""
    uid = _make_user("a@example.com")
    pid = _make_project(uid, "Flagship")
    T.record_span(uid, pid, ENVELOPE)
    over = _make_person(uid, "Over Reserved")
    _set_capacity(uid, over, 10.0)
    T.record_allocation(uid, over, _current_monday(), 14.0, project_id=pid)
    idle = _make_person(uid, "Idle Capacity")
    _set_capacity(uid, idle, 30.0)
    noprofile = _make_person(uid, "No Profile")
    T.record_allocation(uid, noprofile, _current_monday(), 5.0, project_id=pid)
    return {"uid": uid, "pid": pid, "over": over, "idle": idle, "noprofile": noprofile}


def test_endpoint_equals_the_server_fold(ve_ctx, world):
    status, body = _run_asgi(_app_for(world["uid"]), "GET", "/vision-execution/temporal/standing")
    assert status == 200, body
    fold = T.derive_temporal_standing(world["uid"])
    assert body["fold_seq"] == fold["fold_seq"]
    assert body["allocation_series_version"] == fold["allocation_series_version"]
    assert body["projects"] == fold["projects"]
    assert body["allocations"] == fold["allocations"]


def test_persons_math_including_deficit(ve_ctx, world):
    status, body = _run_asgi(_app_for(world["uid"]), "GET", "/vision-execution/temporal/standing")
    assert status == 200, body
    persons = body["persons"]
    # Over-reserved: free goes negative AND the deficit is explicit.
    assert persons[world["over"]] == {
        "capacity_hours": 10.0,
        "reserved_hours_current_week": 14.0,
        "free_hours_current_week": -4.0,
        "deficit_hours_current_week": 4.0,
    }
    # Capacity, nothing reserved.
    assert persons[world["idle"]] == {
        "capacity_hours": 30.0,
        "reserved_hours_current_week": 0.0,
        "free_hours_current_week": 30.0,
        "deficit_hours_current_week": 0,
    }
    # Allocated but no profile: capacity unknown — free is null,
    # deficit is 0 (nothing to measure a deficit against).
    assert persons[world["noprofile"]] == {
        "capacity_hours": None,
        "reserved_hours_current_week": 5.0,
        "free_hours_current_week": None,
        "deficit_hours_current_week": 0,
    }


def test_project_id_filters_projects_only(ve_ctx, world):
    uid = world["uid"]
    other_pid = _make_project(uid, "Second")
    T.record_span(uid, other_pid, {**ENVELOPE, "start": "2026-11-02", "end": "2026-11-20"})
    status, body = _run_asgi(
        _app_for(uid), "GET", f"/vision-execution/temporal/standing?project_id={world['pid']}"
    )
    assert status == 200, body
    assert set(body["projects"]) == {world["pid"]}
    # Allocations and persons are NOT narrowed by the project filter.
    assert set(body["allocations"]) == {world["over"], world["noprofile"]}
    assert set(body["persons"]) == {world["over"], world["idle"], world["noprofile"]}
    # An unknown project id narrows to nothing, not to everything.
    status, body = _run_asgi(
        _app_for(uid), "GET", "/vision-execution/temporal/standing?project_id=nope"
    )
    assert status == 200, body
    assert body["projects"] == {}


def test_unauthenticated_is_401(ve_ctx, world):
    status, _body = _run_asgi(_app_for(None), "GET", "/vision-execution/temporal/standing")
    assert status == 401


def test_other_owner_sees_none_of_it(ve_ctx, world):
    uid_b = _make_user("b@example.com")
    status, body = _run_asgi(_app_for(uid_b), "GET", "/vision-execution/temporal/standing")
    assert status == 200, body
    assert body["projects"] == {}
    assert body["allocations"] == {}
    assert body["persons"] == {}
    assert body["fold_seq"] == 0

"""Keystone waiver through the client path (gate W3).

The frontend waiver affordance (TaskDetailPanel, PR for
feat/waiver-affordance) completes a keystone-1 task with one PATCH to
/vision-execution/tasks/{id} carrying the JSON body
{"status": "Done", "waiver": true} — the `waiver` field of the route's
own request model, TaskUpdate. These tests drive THAT body through
the real route (ASGI, same technique as
tests/test_archetype_status_routes.py — this environment has no
httpx/TestClient) and pin the end-to-end behavior the affordance
relies on:

- the marker-carrying PATCH records `keystone_waived` BEFORE
  `task_completed` in the VE entity-activity log;
- waiving the ENTRY seat (guardian) also records the six sticky
  unlock rows and satisfies the entry gate;
- waiving a later seat records no unlocks and satisfies no gate;
- a plain completion PATCH from the same surface (no marker) records
  NO waiver event.

Storage-level waiver semantics are pinned separately by
tests/test_keystone_waiver.py; this file pins that the HTTP route —
the path the client actually takes — carries the marker through.
"""
from __future__ import annotations

import asyncio
import json
import threading

import pytest
from fastapi import FastAPI

import local_ai.activity as activity_mod
from api.routes import vision_execution as ve_routes
from local_ai.conversation.meeting import MeetingService, MeetingStore
from local_ai.conversation.store import ConversationStore
from local_ai.vision_execution import keystone_seeding
from local_ai.vision_execution import service as ve

SIX = [
    "conductor", "champion", "mentor", "ambassador", "maverick", "skeptic",
]


@pytest.fixture()
def ve_ctx(tmp_path, monkeypatch):
    """Isolate the vision-execution SQLite DB per test (as #520's)."""
    import local_ai.vision_execution.storage as ve_store

    monkeypatch.setattr(ve_store, "_DB_PATH", tmp_path / "ve.db")
    monkeypatch.setattr(ve_store, "_DB_DIR", tmp_path)
    monkeypatch.setattr(ve_store, "_init_done_paths", set())
    monkeypatch.setattr(ve_store, "_thread_local", threading.local())
    return {}


@pytest.fixture()
def activity_records(monkeypatch):
    records: list[dict] = []

    def _fake_log(**kwargs):
        records.append(kwargs)
        return f"evt-{len(records)}"

    monkeypatch.setattr(activity_mod, "log_activity_simple", _fake_log)
    return records


class _Client:
    """Minimal ASGI driver for the VE router with a fixed caller."""

    def __init__(self, user_id: str):
        self.app = FastAPI()
        self.app.include_router(ve_routes.router)
        self.app.dependency_overrides[ve_routes.get_current_user] = (
            lambda: {"id": user_id}
        )

    def patch(self, path: str, payload: dict) -> tuple[int, dict]:
        body = json.dumps(payload).encode()
        scope = {
            "type": "http",
            "http_version": "1.1",
            "method": "PATCH",
            "scheme": "http",
            "path": path,
            "raw_path": path.encode(),
            "query_string": b"",
            "headers": [(b"content-type", b"application/json")],
            "client": ("testclient", 50000),
            "server": ("testserver", 80),
        }
        messages: list[dict] = []
        sent_request = False

        async def receive():
            nonlocal sent_request
            if not sent_request:
                sent_request = True
                return {"type": "http.request", "body": body, "more_body": False}
            return {"type": "http.disconnect"}

        async def send(message: dict) -> None:
            messages.append(message)

        asyncio.run(self.app(scope, receive, send))
        start = next(m for m in messages if m["type"] == "http.response.start")
        raw = b"".join(
            m.get("body", b"") for m in messages if m["type"] == "http.response.body"
        )
        return start["status"], json.loads(raw.decode() or "{}")


def _seeded_user(email="waiver-route@example.com"):
    user = ve.create_user_account(email, "pw", "Waive")
    keystone_seeding.seed_meet_your_council(user["id"])
    return user["id"]


def _k1(user_id, seat_ref):
    tasks = [t for t in ve.list_tasks(user_id) if t.get("seat_ref") == seat_ref]
    return keystone_seeding._chain_order(tasks)[0]


def _types_for(records, task_id):
    return [r["type"] for r in records if r.get("entity_id") == task_id]


def test_waiver_patch_through_route_entry_seat(ve_ctx, activity_records, tmp_path):
    """The affordance's exact body, on Maeve's K1: waiver event first,
    then completion; six unlocks recorded; the gate is satisfied."""
    uid = _seeded_user()
    k1 = _k1(uid, "guardian")
    client = _Client(uid)

    status, out = client.patch(
        f"/vision-execution/tasks/{k1['id']}",
        {"status": "Done", "waiver": True},
    )
    assert status == 200
    assert out["status"] == "Done"

    types = _types_for(activity_records, k1["id"])
    assert "keystone_waived" in types
    assert "task_completed" in types
    assert types.index("keystone_waived") < types.index("task_completed")
    assert sorted(ve.get_seat_unlocks(uid)) == sorted(SIX)

    svc = MeetingService(
        ConversationStore(tmp_path / "conv.db"),
        MeetingStore(tmp_path / "meetings.db"),
        generate_fn=lambda prompt, **kwargs: "A plain reply.",
    )
    assert svc._check_beginnable(uid, "mentor", 1) is not None


def test_waiver_patch_through_route_later_seat(ve_ctx, activity_records):
    """A later seat's waiver (Valen) records the event only: no
    unlocks, nothing else waived, the entry gate untouched."""
    uid = _seeded_user("waiver-route-2@example.com")
    k1 = _k1(uid, "champion")
    client = _Client(uid)

    status, out = client.patch(
        f"/vision-execution/tasks/{k1['id']}",
        {"status": "Done", "waiver": True},
    )
    assert status == 200
    assert out["status"] == "Done"

    types = _types_for(activity_records, k1["id"])
    assert types.index("keystone_waived") < types.index("task_completed")
    assert ve.get_seat_unlocks(uid) == set()
    assert _k1(uid, "guardian")["status"] == "Todo"


def test_plain_completion_patch_through_route_records_no_waiver(
    ve_ctx, activity_records
):
    """The same surface's ordinary Done PATCH — the body the panel
    sends without the marker — records completion only."""
    uid = _seeded_user("waiver-route-3@example.com")
    k1 = _k1(uid, "guardian")
    client = _Client(uid)

    status, out = client.patch(
        f"/vision-execution/tasks/{k1['id']}",
        {"status": "Done"},
    )
    assert status == 200
    assert out["status"] == "Done"

    types = _types_for(activity_records, k1["id"])
    assert "task_completed" in types
    assert "keystone_waived" not in types

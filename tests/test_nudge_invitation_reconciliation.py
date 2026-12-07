"""Nudge→invitation joint — the closing half (subordination).

The joint (#571) ripens live nudges into invitations. These tests
pin the property that keeps the joint subordinate to the visitor's
own resolution: when a nudge leaves the live feed — acked (the
visitor closed the matter), snoozed (the visitor set it aside), or
auto-resolved (its condition cleared) — the invitation it ripened
must not stay standing. A closed matter presenting itself as an
open invitation for up to its 7-day TTL would manufacture exactly
the repeated obligation the joint is forbidden from creating.

The reconciliation reuses the conversation store's existing
``invalidate_invitation`` (the evidence-addressed expiry hook) and
only ever touches invitations whose evidence names this joint as
their source; a seat with any surviving live nudge keeps its
invitation, and invitations from other flows are never touched.

Fixture pattern follows tests/test_nudge_invitation_joint.py.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from local_ai.conversation.store import ConversationStore
from local_ai.followthrough.service import (
    NUDGE_INVITATION_CONVERSATION_ID,
    FollowthroughService,
)
from local_ai.followthrough.store import FollowthroughStore


def _iso_days_ago(n: float) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=n)).isoformat()


def _iso_days_ahead(n: float) -> str:
    return (datetime.now(timezone.utc) + timedelta(days=n)).isoformat()


class FakeVE:
    def __init__(self, tasks=(), projects=()):
        self._tasks = {t["id"]: t for t in tasks}
        self._projects = {p["id"]: p for p in projects}

    def list_tasks(self, user_id):
        return [t for t in self._tasks.values() if t.get("user_id") == user_id]

    def list_projects(self, user_id):
        return [p for p in self._projects.values() if p.get("user_id") == user_id]

    def get_task(self, task_id, user_id=None):
        t = self._tasks.get(task_id)
        if t is None:
            return None
        if user_id is not None and t.get("user_id") != user_id:
            return None
        return t

    def get_project(self, project_id, user_id=None):
        p = self._projects.get(project_id)
        if p is None:
            return None
        if user_id is not None and p.get("user_id") != user_id:
            return None
        return p


def _task(tid="t1", **kw):
    base = {
        "id": tid, "user_id": "u1", "title": "Write the report",
        "status": "Todo", "due_date": None,
        "created_at": _iso_days_ago(10), "updated_at": _iso_days_ago(10),
    }
    base.update(kw)
    return base


def _svc(tmp_path, tasks=(), projects=()):
    store = FollowthroughStore(db_path=tmp_path / "ft.db")
    return FollowthroughService(store=store, ve=FakeVE(tasks, projects)), store


def _conv_store(tmp_path):
    return ConversationStore(db_path=tmp_path / "conv.db")


@pytest.fixture(autouse=True)
def _r6_opted_in(tmp_path, monkeypatch):
    import sqlite3

    import local_ai.vision_execution.storage as ve_storage
    from local_ai.permissions.store import set_stance

    conn = sqlite3.connect(tmp_path / "perm.db", check_same_thread=False)
    conn.execute(
        "CREATE TABLE user_permissions_settings ("
        "user_id TEXT, permissions_json TEXT, updated_at TEXT)"
    )
    conn.commit()
    monkeypatch.setattr(ve_storage, "get_connection", lambda: conn)
    set_stance("u1", "R6", "all", "just_do_it", surface="test", connection=conn)
    yield conn
    conn.close()


def _overdue_svc(tmp_path):
    return _svc(tmp_path, tasks=[_task(due_date=_iso_days_ago(2)[:10],
                                       updated_at=_iso_days_ago(1))])


# -- the closing half ----------------------------------------------------------


def test_ack_closes_the_invitation(tmp_path):
    svc, _ = _overdue_svc(tmp_path)
    conv = _conv_store(tmp_path)
    (inv,) = svc.ripen_nudge_invitations("u1", conv)
    feed = svc.compute_nudges("u1")
    svc.ack_nudge("u1", feed[0]["id"])
    expired = svc.reconcile_nudge_invitations("u1", conv)
    assert [row["id"] for row in expired] == [inv["id"]]
    assert conv.list_pending_invitations("u1", "skeleton") == []
    assert conv.get_invitation("u1", inv["id"])["status"] == "expired"


def test_feed_fetch_after_ack_closes_the_invitation(tmp_path):
    # Even without the ack route's own reconciliation, the next
    # ripen (every feed fetch ripens) reconciles against the
    # now-empty feed: a closed nudge cannot leave its invitation
    # standing behind it.
    svc, _ = _overdue_svc(tmp_path)
    conv = _conv_store(tmp_path)
    svc.ripen_nudge_invitations("u1", conv)
    feed = svc.compute_nudges("u1")
    svc.ack_nudge("u1", feed[0]["id"])
    assert svc.ripen_nudge_invitations("u1", conv) == []
    assert conv.list_pending_invitations("u1", "skeleton") == []


def test_snooze_closes_the_invitation_for_its_window(tmp_path):
    svc, _ = _overdue_svc(tmp_path)
    conv = _conv_store(tmp_path)
    svc.ripen_nudge_invitations("u1", conv)
    feed = svc.compute_nudges("u1")
    svc.snooze_nudge("u1", feed[0]["id"], _iso_days_ahead(3))
    expired = svc.reconcile_nudge_invitations("u1", conv)
    assert len(expired) == 1
    assert conv.list_pending_invitations("u1", "skeleton") == []


def test_cleared_condition_closes_the_invitation(tmp_path):
    # The visitor deals with the task itself (marks it Done): the
    # engine auto-resolves the nudge on the next compute, and the
    # invitation closes with it — resolution by action, not by ack.
    ve_tasks = [_task(due_date=_iso_days_ago(2)[:10],
                      updated_at=_iso_days_ago(1))]
    svc, _ = _svc(tmp_path, tasks=ve_tasks)
    conv = _conv_store(tmp_path)
    svc.ripen_nudge_invitations("u1", conv)
    assert len(conv.list_pending_invitations("u1", "skeleton")) == 1
    ve_tasks[0]["status"] = "Done"
    expired = svc.reconcile_nudge_invitations("u1", conv)
    assert len(expired) == 1
    assert conv.list_pending_invitations("u1", "skeleton") == []


def test_surviving_nudge_for_the_seat_keeps_the_invitation(tmp_path):
    tasks = [
        _task("t1", due_date=_iso_days_ago(2)[:10],
              updated_at=_iso_days_ago(1)),
        _task("t2", title="Book the venue",
              due_date=_iso_days_ahead(2)[:10],
              updated_at=_iso_days_ago(1)),
    ]
    svc, _ = _svc(tmp_path, tasks=tasks)
    conv = _conv_store(tmp_path)
    (inv,) = svc.ripen_nudge_invitations("u1", conv)
    feed = svc.compute_nudges("u1")
    overdue = next(n for n in feed if n["kind"] == "date_overdue")
    svc.ack_nudge("u1", overdue["id"])
    # The approaching-deadline nudge for the same seat is still
    # live, so the seat's one invitation stands.
    assert svc.reconcile_nudge_invitations("u1", conv) == []
    pending = conv.list_pending_invitations("u1", "skeleton")
    assert [p["id"] for p in pending] == [inv["id"]]


def test_other_seats_invitation_is_untouched(tmp_path):
    svc, _ = _overdue_svc(tmp_path)
    svc.create_commitment("u1", "Send the deposit")
    conv = _conv_store(tmp_path)
    invitations = svc.ripen_nudge_invitations("u1", conv)
    by_seat = {inv["seat"]: inv for inv in invitations}
    assert set(by_seat) == {"champion", "guardian"}
    feed = svc.compute_nudges("u1")
    overdue = next(n for n in feed if n["kind"] == "date_overdue")
    svc.ack_nudge("u1", overdue["id"])
    expired = svc.reconcile_nudge_invitations("u1", conv)
    assert [row["id"] for row in expired] == [by_seat["champion"]["id"]]
    pending = conv.list_pending_invitations("u1", "skeleton")
    assert [p["id"] for p in pending] == [by_seat["guardian"]["id"]]


def test_foreign_flow_invitation_is_never_reconciled(tmp_path):
    # An upload-flow invitation in the same conversation carries no
    # followthrough_nudge source: reconciliation must not touch it
    # even with a completely empty feed.
    svc, _ = _svc(tmp_path)
    conv = _conv_store(tmp_path)
    foreign = conv.create_or_refresh_invitation(
        "u1", NUDGE_INVITATION_CONVERSATION_ID, "ambassador",
        "An upload suggested Crane join.",
        evidence={"source": "upload_interpretation"},
    )
    assert svc.reconcile_nudge_invitations("u1", conv, nudges=[]) == []
    pending = conv.list_pending_invitations("u1", "skeleton")
    assert [p["id"] for p in pending] == [foreign["id"]]


def test_ack_route_closes_the_invitation(tmp_path, monkeypatch):
    import api.routes.followthrough_routes as ft_routes

    svc, _ = _overdue_svc(tmp_path)
    conv = _conv_store(tmp_path)
    monkeypatch.setattr(ft_routes, "_svc", lambda: svc)
    monkeypatch.setattr(ft_routes, "_conversation_store", lambda: conv)
    out = ft_routes.get_nudges(user={"id": "u1"})
    assert len(conv.list_pending_invitations("u1", "skeleton")) == 1
    ft_routes.ack_nudge(out["nudges"][0]["id"], user={"id": "u1"})
    assert conv.list_pending_invitations("u1", "skeleton") == []

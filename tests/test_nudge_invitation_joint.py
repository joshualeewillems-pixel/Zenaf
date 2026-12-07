"""Stage 2 §2 nudge→invitation joint (Tranche 2, audit Domain 1 D6).

PR #554 built two of the three §2 follow-through joints (attention,
subject context) and left this one out. These tests pin the built
joint: a qualifying (live) nudge ripens into an invitation through
the conversation store's EXISTING ``create_or_refresh_invitation``
— the same function the upload-interpretation flow calls — with the
seat derived from the nudge kind via the shared
``seat_role_for_kind``, in the skeleton conversation (the system's
one persistent conversation per user, and the invitation list
route's default).

The VE service is faked and both stores use tmp SQLite files, on the
test_followthrough.py fixture pattern. No real database is touched.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from local_ai.conversation.service import build_invitation_context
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
    """Same R6 opt-in fixture as test_followthrough.py: the nudge
    feed (and therefore this joint, which consumes through it) is
    R6-gated; opt u1 in on an isolated permissions connection."""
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


# -- the joint ---------------------------------------------------------------


def test_overdue_nudge_ripens_into_invitation(tmp_path):
    svc, _ = _svc(tmp_path, tasks=[_task(due_date=_iso_days_ago(2)[:10],
                                        updated_at=_iso_days_ago(1))])
    conv = _conv_store(tmp_path)
    invitations = svc.ripen_nudge_invitations("u1", conv)
    assert len(invitations) == 1
    inv = invitations[0]
    # Seat from kind via the shared derivation: date_overdue → champion.
    assert inv["seat"] == "champion"
    # The skeleton conversation — the existing default home.
    assert inv["conversation_id"] == NUDGE_INVITATION_CONVERSATION_ID == "skeleton"
    assert inv["status"] == "pending"
    # Reason is the nudge's recomputed why, naming the entity.
    assert "Overdue" in inv["reason"] and "Write the report" in inv["reason"]
    # Evidence carries the nudge's provenance, not an invented exchange.
    ev = inv["evidence"]
    assert ev["source"] == "followthrough_nudge"
    assert ev["kind"] == "date_overdue"
    assert ev["entity_type"] == "task" and ev["entity_id"] == "t1"
    assert ev["severity"] == "must"
    # And it is the store's one pending invitation for the triple.
    pending = conv.list_pending_invitations("u1", "skeleton")
    assert [p["id"] for p in pending] == [inv["id"]]


def test_join_context_renders_the_nudge(tmp_path):
    svc, _ = _svc(tmp_path, tasks=[_task(due_date=_iso_days_ago(2)[:10],
                                        updated_at=_iso_days_ago(1))])
    conv = _conv_store(tmp_path)
    (inv,) = svc.ripen_nudge_invitations("u1", conv)
    block = build_invitation_context(inv)
    assert block is not None
    # Reason labelled as the inviting selection's reading, and the
    # stored context line hands the seat the nudge verbatim.
    assert "interpretation, not an" in block
    assert "Follow-through nudge (date_overdue" in block
    assert "Write the report" in block


def test_one_invitation_per_seat_refresh_not_stack(tmp_path):
    tasks = [
        _task("t1", due_date=_iso_days_ago(2)[:10],
              updated_at=_iso_days_ago(1)),
        _task("t2", title="Book the venue",
              due_date=_iso_days_ahead(2)[:10],
              updated_at=_iso_days_ago(1)),
    ]
    svc, _ = _svc(tmp_path, tasks=tasks)
    conv = _conv_store(tmp_path)
    first = svc.ripen_nudge_invitations("u1", conv)
    # Two champion nudges (overdue + approaching) → ONE invitation;
    # the first in feed order (must severity first) supplies the reason.
    assert len(first) == 1
    assert "Overdue" in first[0]["reason"]
    # Ripening again refreshes the same row — never a second one.
    second = svc.ripen_nudge_invitations("u1", conv)
    assert len(second) == 1 and second[0]["id"] == first[0]["id"]
    assert len(conv.list_pending_invitations("u1", "skeleton")) == 1


def test_distinct_kinds_invite_distinct_seats(tmp_path):
    svc, _ = _svc(tmp_path, tasks=[_task(due_date=_iso_days_ago(2)[:10],
                                        updated_at=_iso_days_ago(1))])
    svc.create_commitment("u1", "Send the deposit")
    conv = _conv_store(tmp_path)
    invitations = svc.ripen_nudge_invitations("u1", conv)
    by_seat = {inv["seat"]: inv for inv in invitations}
    # date_overdue → champion; commitment_open → guardian.
    assert set(by_seat) == {"champion", "guardian"}
    assert by_seat["guardian"]["evidence"]["kind"] == "commitment_open"


def test_provenance_task_still_invites_via_kind(tmp_path):
    # W3 §7: a deliberation-born task renders suggested_seat = None,
    # but the joint derives the seat from the KIND (the attention /
    # subject-context precedent), so the invitation still lands.
    task = _task(due_date=_iso_days_ago(2)[:10],
                 updated_at=_iso_days_ago(1),
                 origin_conversation_id="talk-9", origin_seat="champion",
                 created_at=_iso_days_ago(3))
    svc, _ = _svc(tmp_path, tasks=[task])
    feed = svc.compute_nudges("u1")
    assert len(feed) == 1 and feed[0]["suggested_seat"] is None
    conv = _conv_store(tmp_path)
    invitations = svc.ripen_nudge_invitations("u1", conv, nudges=feed)
    assert len(invitations) == 1
    assert invitations[0]["seat"] == "champion"


def test_no_live_nudges_no_invitations(tmp_path):
    svc, _ = _svc(tmp_path, tasks=[_task(due_date=_iso_days_ahead(30)[:10],
                                        updated_at=_iso_days_ago(1))])
    conv = _conv_store(tmp_path)
    assert svc.ripen_nudge_invitations("u1", conv) == []
    assert conv.list_pending_invitations("u1") == []


def test_r6_gate_inherited_no_invitation_without_feed(tmp_path):
    # u2 has a qualifying task but no R6 opt-in: compute_nudges
    # returns [] at its choke point, so nothing ripens.
    svc, _ = _svc(tmp_path, tasks=[_task(user_id="u2",
                                        due_date=_iso_days_ago(2)[:10],
                                        updated_at=_iso_days_ago(1))])
    conv = _conv_store(tmp_path)
    assert svc.ripen_nudge_invitations("u2", conv) == []
    assert conv.list_pending_invitations("u2") == []


def test_unknown_kind_is_skipped_fail_closed(tmp_path):
    svc, _ = _svc(tmp_path)
    conv = _conv_store(tmp_path)
    bogus = [{
        "id": "n-bogus", "kind": "not_a_kind", "entity_type": "task",
        "entity_id": "tx", "entity_title": "Mystery", "severity": "must",
        "why": "Something happened.",
    }]
    assert svc.ripen_nudge_invitations("u1", conv, nudges=bogus) == []
    assert conv.list_pending_invitations("u1") == []


def test_feed_route_ripens_invitations(tmp_path, monkeypatch):
    import api.routes.followthrough_routes as ft_routes

    svc, _ = _svc(tmp_path, tasks=[_task(due_date=_iso_days_ago(2)[:10],
                                        updated_at=_iso_days_ago(1))])
    conv = _conv_store(tmp_path)
    monkeypatch.setattr(ft_routes, "_svc", lambda: svc)
    monkeypatch.setattr(ft_routes, "_conversation_store", lambda: conv)
    out = ft_routes.get_nudges(user={"id": "u1"})
    assert len(out["nudges"]) == 1
    pending = conv.list_pending_invitations("u1", "skeleton")
    assert len(pending) == 1 and pending[0]["seat"] == "champion"

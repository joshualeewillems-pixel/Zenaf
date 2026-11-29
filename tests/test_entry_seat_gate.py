"""Entry-seat gate (O-I-5, brief §8.2 / gate E2).

Fresh-user fixture, Guardian-first:
- Maeve's (the Guardian's) first meeting is beginnable immediately.
- Every other seat's first meeting is refused with the corrected
  copy naming the Guardian.
- Ordinary conversation with any seat is NOT refused — the gate
  governs first meetings only; the ordinary-conversation boundary
  is untouched.
"""
from __future__ import annotations

import threading

import pytest

from local_ai.conversation.meeting import MeetingError, MeetingService, MeetingStore
from local_ai.conversation.service import ConversationService
from local_ai.conversation.store import ConversationStore
from local_ai.vision_execution import keystone_seeding
from local_ai.vision_execution import service as ve

REFUSAL = (
    "The Guardian opens the council — meet her first. "
    "The others will introduce themselves in their own time."
)

NON_ENTRY = [
    "conductor", "champion", "mentor", "ambassador", "maverick", "skeptic",
]


@pytest.fixture()
def ve_ctx(tmp_path, monkeypatch):
    """Isolate the vision-execution SQLite DB per test."""
    import local_ai.vision_execution.storage as ve_store

    monkeypatch.setattr(ve_store, "_DB_PATH", tmp_path / "ve.db")
    monkeypatch.setattr(ve_store, "_DB_DIR", tmp_path)
    monkeypatch.setattr(ve_store, "_init_done_paths", set())
    monkeypatch.setattr(ve_store, "_thread_local", threading.local())
    return {}


def _seeded_user(email="fresh@example.com"):
    user = ve.create_user_account(email, "pw", "Fresh")
    keystone_seeding.seed_meet_your_council(user["id"])
    return user["id"]


def _svc(tmp_path):
    return MeetingService(
        ConversationStore(tmp_path / "conv.db"),
        MeetingStore(tmp_path / "meetings.db"),
        generate_fn=lambda prompt, **kwargs: "A plain reply.",
    )


def test_guardian_begins_immediately_for_fresh_user(ve_ctx, tmp_path):
    uid = _seeded_user()
    svc = _svc(tmp_path)
    state = svc.start(uid, "guardian")
    assert state["status"] == "active"
    assert svc.meetings.get(uid, "guardian", 1) is not None


def test_every_other_seat_refused_with_guardian_copy(ve_ctx, tmp_path):
    uid = _seeded_user()
    svc = _svc(tmp_path)
    for ref in NON_ENTRY:
        with pytest.raises(MeetingError) as exc:
            svc.start(uid, ref)
        assert str(exc.value) == REFUSAL, ref
        # No meeting row was created by the refusal.
        assert svc.meetings.get(uid, ref, 1) is None, ref


def test_ordinary_conversation_is_not_refused(ve_ctx, tmp_path):
    """The gate governs first meetings only: an ordinary conversation
    turn with a non-entry seat answers normally for a fresh user."""
    uid = _seeded_user()
    store = ConversationStore(tmp_path / "conv.db")
    svc = ConversationService(
        store, generate_fn=lambda prompt, **kwargs: "A plain reply."
    )
    for ref in ("mentor", "conductor", "skeptic"):
        result = svc.turn(uid, ref, "Hello — just talking, no meeting.")
        assert result.reply.reply == "A plain reply.", ref
    store.close()

"""Remediation S7 PR3 — bounded grouped invocation (K8).

The founder's grouping terms (2026-11-29): grouped invocation is
approved within explicit bounds — at most three invocations, at
most one proposal-writing operation, one combined follow-up
generation. Grouped independent operations are not successive
dependent inquiry: for mixed read/write groups the bases and
ordering must be unambiguous — reads execute first, against the
record as of the turn's start; the single write executes last.
No loop, no new spend: total generations per turn stay initial +
at most one follow-up, and invocations in the follow-up remain
refused.

Pinned here, at the service level with an injected generate_fn
(the test_capability_access harness shape):

  G1. standing + hypothetical in one reply → both execute, two
      records, exactly ONE follow-up generation, both labeled
      result blocks in the follow-up's context;
  G2. diagnose (write) + standing → the standing result is
      computed against the turn-start world (it still reports no
      diagnosis recorded, though the group's diagnose then
      writes one); execution order recorded reads-first; the
      read's record and summary carry the turn-start basis;
  G3. diagnose + correct → exactly one write executes; the
      other is refused with the one-write bound reason, in its
      record and in the follow-up's refused-members note;
  G4. four read invocations → three execute; the fourth is
      refused with the count-bound reason;
  G5. one malformed member → refused individually; the valid
      members execute;
  G6. an invocation trailer in the follow-up generation →
      refused, no third generation;
  G7. single-invocation turns keep the pre-grouping record shape
      (no group fields) and the singular result block.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from local_ai.conversation import capability_access as CA
from local_ai.conversation.service import ConversationService
from local_ai.conversation.store import ConversationStore
from local_ai.vision_execution import models as M
from local_ai.vision_execution import service as ve_service
from local_ai.vision_execution import storage as S
from local_ai.vision_execution import temporal_diagnosis as TD

ALICE = "u1"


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


@pytest.fixture()
def gate_open(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv(CA.DIAGNOSIS_ACCUMULATION_ENV, "1")


def _world(*, with_diagnosis: bool = False) -> dict:
    """One person with capacity, one Active project, and a Draft
    target project with a two-task chain. Optionally the target's
    record-assembled diagnosis."""
    person = ve_service.create_person(M.PersonCreate(name="Sam Reyes"), ALICE)
    S.upsert_capacity_profile(
        M.CapacityProfileUpsert(
            person_id=person["id"], weekly_capacity_hours=10
        ),
        ALICE,
    )
    active = ve_service.create_project(
        M.ProjectCreate(
            title="Existing build",
            status="Active",
            owner_id=person["id"],
            estimated_weekly_hours=5,
        ),
        ALICE,
    )
    ve_service.create_task(
        M.TaskCreate(
            title="Existing core work",
            project_id=active["id"],
            estimated_hours=20,
            completion_criteria="core work merged",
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
        ),
        ALICE,
    )
    ve_service.create_task(
        M.TaskCreate(
            title="Run the trials",
            project_id=tier2["id"],
            estimated_hours=15,
            completion_criteria="trial results recorded",
            dependency_ids=[t2a["id"]],
        ),
        ALICE,
    )
    world = {"person": person, "active": active, "tier2": tier2}
    if with_diagnosis:
        world["proposal"] = TD.assemble_diagnosis(ALICE, tier2["id"])
    return world


def _ctx(project_id: str) -> dict:
    return {
        "sheet_type": "bench",
        "entity_type": "project",
        "entity_id": project_id,
    }


class _Scripted:
    """An injectable generate_fn: replies are produced by a
    handler(prompt, call_number); every prompt is recorded."""

    def __init__(self, handler):
        self.handler = handler
        self.prompts: list[str] = []

    def __call__(self, prompt: str, **kwargs) -> str:
        self.prompts.append(prompt)
        return self.handler(prompt, len(self.prompts))


def _svc(store: ConversationStore, gen: _Scripted) -> ConversationService:
    return ConversationService(store, generate_fn=gen)


def _records(result) -> list[dict]:
    return (result.assistant_message.get("context") or {}).get(
        "capability_invocations"
    ) or []


def _turn(svc, gen, conversation_id: str, project_id: str):
    return svc.turn(
        ALICE,
        "champion",
        "Run the numbers for me.",
        conversation_id=conversation_id,
        context=_ctx(project_id),
    )


# ---------------------------------------------------------------------------
# planner unit: execution order is reads-first regardless of
# reply order; a non-trailer span is never a group member
# ---------------------------------------------------------------------------


def test_planner_orders_reads_before_the_write():
    text = (
        "Working.\n"
        '[[invoke: temporal.diagnose {"project_id": "p"}]]\n'
        '[[invoke: temporal.standing {"project_id": "p"}]]\n'
        '[[invoke: temporal.hypothetical {"project_id": "p"}]]'
    )
    parsed = CA.parse_capability_invocations(text)
    members = CA.plan_invocation_group(parsed.invocations)
    by_capability = {m.invocation.capability: m for m in members}
    assert by_capability["temporal.standing"].execution_order == 1
    assert by_capability["temporal.hypothetical"].execution_order == 2
    assert by_capability["temporal.diagnose"].execution_order == 3
    assert by_capability["temporal.standing"].turn_start_basis is True
    assert by_capability["temporal.hypothetical"].turn_start_basis is True
    assert by_capability["temporal.diagnose"].turn_start_basis is False


# ---------------------------------------------------------------------------
# G1 — two reads, one group, one follow-up
# ---------------------------------------------------------------------------


def test_g1_two_reads_execute_with_one_combined_followup(
    ve_conn, conv_store
):
    w = _world(with_diagnosis=True)
    tier2_id = w["tier2"]["id"]
    first = (
        "Let me pull both views.\n"
        f'[[invoke: temporal.standing {{"project_id": "{tier2_id}"}}]]\n'
        f'[[invoke: temporal.hypothetical {{"project_id": "{tier2_id}"}}]]'
    )

    def handler(prompt: str, call: int) -> str:
        if call == 1:
            return first
        assert "Computed capability results" in prompt
        assert "[Result 1 of 2 — temporal.standing]" in prompt
        assert "[Result 2 of 2 — temporal.hypothetical]" in prompt
        return "Both views are in my answer."

    gen = _Scripted(handler)
    svc = _svc(conv_store, gen)
    result = _turn(svc, gen, "pr3-g1", tier2_id)
    # Exactly one follow-up generation for the whole group.
    assert len(gen.prompts) == 2
    assert result.reply.reply == "Both views are in my answer."
    assert "[[invoke:" not in result.reply.reply
    records = _records(result)
    assert [r["capability"] for r in records] == [
        "temporal.standing",
        "temporal.hypothetical",
    ]
    assert [r["status"] for r in records] == ["ok", "ok"]
    assert records[0]["group"] == {"index": 1, "size": 2, "execution_order": 1}
    assert records[1]["group"] == {"index": 2, "size": 2, "execution_order": 2}
    # No write in the group: no turn-start basis marker.
    assert all("basis_note" not in r for r in records)


# ---------------------------------------------------------------------------
# G2 — mixed group: the read sees the turn-start record
# ---------------------------------------------------------------------------


def test_g2_read_executes_against_turn_start_write_last(
    ve_conn, conv_store, gate_open
):
    w = _world()  # no diagnosis recorded for the target
    tier2_id = w["tier2"]["id"]
    # The write comes FIRST in the reply; the read must still run
    # first, against the world as it stood before the write.
    first = (
        "Diagnosing, and checking the standing as it stands.\n"
        f'[[invoke: temporal.diagnose {{"project_id": "{tier2_id}"}}]]\n'
        f'[[invoke: temporal.standing {{"project_id": "{tier2_id}"}}]]'
    )

    def handler(prompt: str, call: int) -> str:
        if call == 1:
            return first
        # The standing block leads (execution order), and it was
        # computed before the diagnose wrote anything.
        assert "[Result 1 of 2 — temporal.standing]" in prompt
        assert "[Result 2 of 2 — temporal.diagnose]" in prompt
        assert "No diagnosis is recorded" in prompt
        assert "record as of this turn's start" in prompt
        return "The scaffold is created; the standing was as recorded."

    gen = _Scripted(handler)
    svc = _svc(conv_store, gen)
    result = _turn(svc, gen, "pr3-g2", tier2_id)
    assert len(gen.prompts) == 2
    # The write did run — afterwards.
    assert len(TD.list_diagnosis_proposals(ALICE, tier2_id)) == 1
    records = _records(result)
    # Records ride in reply order: diagnose first, standing second.
    assert [r["capability"] for r in records] == [
        "temporal.diagnose",
        "temporal.standing",
    ]
    diagnose_rec, standing_rec = records
    assert diagnose_rec["status"] == "ok"
    assert diagnose_rec["group"] == {
        "index": 1,
        "size": 2,
        "execution_order": 2,
    }
    assert standing_rec["status"] == "ok"
    assert standing_rec["group"] == {
        "index": 2,
        "size": 2,
        "execution_order": 1,
    }
    # The read's record + summary carry the turn-start basis.
    assert standing_rec["basis_note"] == "record as of this turn's start"
    assert "No diagnosis is recorded" in standing_rec["result_summary"]
    assert "record as of this turn's start" in standing_rec["result_summary"]
    assert "basis_note" not in diagnose_rec


# ---------------------------------------------------------------------------
# G3 — two writes: one executes, one refused with the bound
# ---------------------------------------------------------------------------


def test_g3_second_write_refused_with_one_write_bound(
    ve_conn, conv_store, gate_open
):
    w = _world()
    tier2_id = w["tier2"]["id"]
    patch = '{"goal": {"brief": "Corrected brief."}}'
    first = (
        "Diagnosing and correcting in one pass.\n"
        f'[[invoke: temporal.diagnose {{"project_id": "{tier2_id}"}}]]\n'
        f'[[invoke: temporal.correct {{"project_id": "{tier2_id}", '
        f'"patch": {patch}, "visitor_words": "the brief is wrong"}}]]'
    )

    def handler(prompt: str, call: int) -> str:
        if call == 1:
            return first
        assert "NOT executed" in prompt
        assert (
            "group bound: at most one proposal-writing invocation "
            "per group" in prompt
        )
        return "The diagnosis is scaffolded; the correction did not run."

    gen = _Scripted(handler)
    svc = _svc(conv_store, gen)
    result = _turn(svc, gen, "pr3-g3", tier2_id)
    assert len(gen.prompts) == 2
    records = _records(result)
    assert [r["capability"] for r in records] == [
        "temporal.diagnose",
        "temporal.correct",
    ]
    assert records[0]["status"] == "ok"
    assert records[1]["status"] == "refused"
    assert (
        "group bound: at most one proposal-writing invocation per group"
        in records[1]["result_summary"]
    )
    assert records[1]["group"] == {
        "index": 2,
        "size": 2,
        "execution_order": None,
    }
    # Exactly one write landed: the diagnose scaffold, nothing else.
    assert len(TD.list_diagnosis_proposals(ALICE, tier2_id)) == 1


# ---------------------------------------------------------------------------
# G4 — four reads: the count bound refuses the fourth
# ---------------------------------------------------------------------------


def test_g4_fourth_invocation_refused_with_count_bound(
    ve_conn, conv_store
):
    w = _world(with_diagnosis=True)
    tier2_id = w["tier2"]["id"]
    first = (
        "Pulling everything.\n"
        f'[[invoke: temporal.standing {{"project_id": "{tier2_id}"}}]]\n'
        f'[[invoke: temporal.hypothetical {{"project_id": "{tier2_id}"}}]]\n'
        "[[invoke: temporal.standing {}]]\n"
        f'[[invoke: temporal.hypothetical {{"project_id": "{tier2_id}", '
        '"deltas": {"capacity_hours_per_week": 20}}]]'
    )

    def handler(prompt: str, call: int) -> str:
        if call == 1:
            return first
        assert "[Result 3 of 3" in prompt
        assert "NOT executed" in prompt
        assert "group bound: at most three invocations per reply" in prompt
        return "Three views computed; the fourth did not run."

    gen = _Scripted(handler)
    svc = _svc(conv_store, gen)
    result = _turn(svc, gen, "pr3-g4", tier2_id)
    assert len(gen.prompts) == 2
    records = _records(result)
    assert [r["status"] for r in records] == ["ok", "ok", "ok", "refused"]
    assert (
        "group bound: at most three invocations per reply"
        in records[3]["result_summary"]
    )
    assert records[3]["group"] == {
        "index": 4,
        "size": 4,
        "execution_order": None,
    }
    assert records[0]["group"]["size"] == 4


# ---------------------------------------------------------------------------
# G5 — a malformed member does not poison the group
# ---------------------------------------------------------------------------


def test_g5_malformed_member_refused_others_execute(ve_conn, conv_store):
    w = _world(with_diagnosis=True)
    tier2_id = w["tier2"]["id"]
    first = (
        "Checking.\n"
        f'[[invoke: temporal.standing {{"project_id": "{tier2_id}"}}]]\n'
        "[[invoke: temporal.hypothetical {not json]]\n"
        "[[invoke: temporal.standing {}]]"
    )

    def handler(prompt: str, call: int) -> str:
        if call == 1:
            return first
        assert "[Result 1 of 2 — temporal.standing]" in prompt
        assert "[Result 2 of 2 — temporal.standing]" in prompt
        assert "NOT executed" in prompt
        assert "malformed" in prompt
        return "The standing is as computed."

    gen = _Scripted(handler)
    svc = _svc(conv_store, gen)
    result = _turn(svc, gen, "pr3-g5", tier2_id)
    assert len(gen.prompts) == 2
    assert "[[invoke:" not in result.reply.reply
    records = _records(result)
    assert [r["status"] for r in records] == ["ok", "refused", "ok"]
    assert records[1]["capability"] == "temporal.hypothetical"
    assert "malformed" in records[1]["result_summary"]


# ---------------------------------------------------------------------------
# G6 — an invocation in the follow-up is refused; no third call
# ---------------------------------------------------------------------------


def test_g6_followup_invocation_refused_no_third_generation(
    ve_conn, conv_store
):
    w = _world(with_diagnosis=True)
    tier2_id = w["tier2"]["id"]
    first = (
        "Computing both.\n"
        f'[[invoke: temporal.standing {{"project_id": "{tier2_id}"}}]]\n'
        f'[[invoke: temporal.hypothetical {{"project_id": "{tier2_id}"}}]]'
    )
    followup = (
        "Both views are in.\n"
        f'[[invoke: temporal.standing {{"project_id": "{tier2_id}"}}]]'
    )
    replies = iter([first, followup])
    gen = _Scripted(lambda prompt, call: next(replies))
    svc = _svc(conv_store, gen)
    result = _turn(svc, gen, "pr3-g6", tier2_id)
    assert len(gen.prompts) == 2
    assert result.reply.reply == "Both views are in."
    assert "[[invoke:" not in result.reply.reply
    records = _records(result)
    assert [r["status"] for r in records] == ["ok", "ok", "refused"]
    assert "follow-up" in records[2]["result_summary"]


# ---------------------------------------------------------------------------
# G7 — a single invocation keeps the pre-grouping shape
# ---------------------------------------------------------------------------


def test_g7_single_invocation_record_shape_unchanged(ve_conn, conv_store):
    w = _world(with_diagnosis=True)
    tier2_id = w["tier2"]["id"]
    first = (
        "Checking the standing.\n"
        f'[[invoke: temporal.standing {{"project_id": "{tier2_id}"}}]]'
    )

    def handler(prompt: str, call: int) -> str:
        if call == 1:
            return first
        # The singular block, exactly as before grouping.
        assert "Computed capability result — you invoked " in prompt
        assert "Computed capability results" not in prompt
        return "The standing is as recorded."

    gen = _Scripted(handler)
    svc = _svc(conv_store, gen)
    result = _turn(svc, gen, "pr3-g7", tier2_id)
    assert len(gen.prompts) == 2
    records = _records(result)
    assert len(records) == 1
    assert records[0]["status"] == "ok"
    assert "group" not in records[0]
    assert "basis_note" not in records[0]

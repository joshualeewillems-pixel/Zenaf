"""Remediation S3 — read-only capability access in the production
conversation path.

The mechanism (founder's ruling 2026-11-28, proposal decision
rule): the conversation provider path has no structured tool
channel, so access rides the noting trailer's discipline — a
structured invoke block at the end of the seat's reply, parsed at
the ConversationService seam, stripped before delivery, executed
at most once per turn, with the result returning through a
follow-up generation. The registry is read-only (temporal.standing
+ temporal.hypothetical) and seat-general (shared faculties).

Pinned here, at the service level with an injected generate_fn:

  1. an invocation turn executes against a fixture diagnosis; the
     stored/delivered reply is the follow-up's text carrying the
     computed figure; no invoke markup reaches the stored reply;
     the invocation record rides the assistant message with status
     ok + basis stamps;
  2. a no-invocation turn generates exactly once, unchanged, with
     no invocation record;
  3. malformed blocks and unknown capabilities are stripped,
     recorded refused, and never trigger a follow-up generation;
  4. an execution failure (a project whose capacity cannot be
     read) still runs the follow-up with a failed result the seat
     can report honestly;
  5. invocation turns persist nothing: decision counts and
     diagnosis proposal counts are identical before and after;
  6. a second block in one reply executes as a group member
     (remediation S7 PR3 grouped invocation; it was refused
     over-limit before PR3), and a block in the follow-up reply
     is refused and stripped;
  7. a later turn's preparation rehydrates the earlier invocation
     (capability, basis fold, headline) for the same conversation
     and project;
  8. the advertisement rides project-subject context for different
     seats (shared faculties) and names the syntax.

Conventions mirror test_temporal_scenario: ALICE = "u1" (owner);
the VE store is an in-memory connection; the conversation store
is a tmp file. No real provider calls.
"""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path

import pytest

from local_ai.conversation import capability_access as CA
from local_ai.conversation import context_preparation as CP
from local_ai.conversation.service import ConversationService
from local_ai.conversation.store import ConversationStore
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


@pytest.fixture()
def conv_store(tmp_path: Path):
    store = ConversationStore(db_path=tmp_path / "conv.db")
    yield store
    store.close()


def _world(capacity: float = 10.0) -> dict:
    """One person, one Active project with work, one Draft target
    project with a two-task chain, and the target's diagnosis."""
    person = ve_service.create_person(M.PersonCreate(name="Sam Reyes"), ALICE)
    S.upsert_capacity_profile(
        M.CapacityProfileUpsert(
            person_id=person["id"], weekly_capacity_hours=capacity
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
    a1 = ve_service.create_task(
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
            dependency_ids=[a1["id"]],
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
    proposal = TD.assemble_diagnosis(ALICE, tier2["id"])
    return {
        "person": person,
        "active": active,
        "tier2": tier2,
        "proposal": proposal,
    }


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


# ---------------------------------------------------------------------------
# parser + executor units
# ---------------------------------------------------------------------------


def test_parser_trailer_only_and_strip_total():
    text = (
        'Prose with a block [[invoke: temporal.standing {"project_id": "p"}]] '
        "inside it.\n"
        '[[invoke: temporal.hypothetical {"project_id": "p"}]]'
    )
    parsed = CA.parse_capability_invocations(text)
    assert "[[invoke:" not in parsed.body
    assert [i.in_trailer for i in parsed.invocations] == [False, True]
    # No marker at all: byte-identical, absent.
    plain = "Nothing here.\nReally."
    parsed = CA.parse_capability_invocations(plain)
    assert parsed.status == "absent" and parsed.body == plain


def test_execute_refusals_are_plain(ve_conn):
    unknown = CA.execute_capability(ALICE, "champion", "temporal.bogus", {})
    assert unknown["status"] == "refused"
    # temporal.hypothetical stays project-scoped: no project_id
    # is a plain refusal. (temporal.standing with no project_id
    # is no longer refused — remediation F1 made it the portfolio
    # form; test_temporal_portfolio_standing.py pins that.)
    missing = CA.execute_capability(
        ALICE, "champion", "temporal.hypothetical", {}
    )
    assert missing["status"] == "refused"
    assert "project_id" in missing["summary_text"]


def test_execute_standing_without_diagnosis_reads_the_fold(ve_conn):
    w = _world()
    project = ve_service.create_project(
        M.ProjectCreate(title="Undiagnosed", status="Active",
                        owner_id=w["person"]["id"]),
        ALICE,
    )
    T.record_span(
        ALICE,
        project["id"],
        {
            "start": "2026-10-20",
            "end": "2026-12-01",
            "origin": "evidence-recovered",
            "standing": "evidence-recovered envelope",
            "role": "window",
            "effort": {"kind": "exact", "hours": 12.0},
            "basis": ["recorded task due dates 2026-12-01"],
            "method": "evidence recovery over recorded task due dates",
        },
    )
    out = CA.execute_capability(
        ALICE, "mentor", "temporal.standing", {"project_id": project["id"]}
    )
    assert out["status"] == "ok"
    assert "No diagnosis is recorded" in out["summary_text"]
    assert out["detail"]["span_count"] == 1
    assert out["basis"]["fold_seq"] is not None


# ---------------------------------------------------------------------------
# 1. the invocation turn
# ---------------------------------------------------------------------------


def test_invocation_turn_executes_and_followup_reply_is_stored(
    ve_conn, conv_store
):
    w = _world()
    tier2_id = w["tier2"]["id"]
    expected = CP.temporal_recompute(
        ALICE, tier2_id, deltas={"capacity_hours_per_week": 20}
    )
    assert expected is not None
    expected_elapsed = expected["target"]["earliest_found"]["elapsed_weeks"]
    expected_fold = expected["fold_seq"]
    invoke = (
        "Let me compute that against the record.\n"
        f'[[invoke: temporal.hypothetical {{"project_id": "{tier2_id}", '
        '"deltas": {"capacity_hours_per_week": 20}}]]'
    )

    def handler(prompt: str, call: int) -> str:
        if call == 1:
            return invoke
        assert "Computed capability result" in prompt
        match = re.search(r"earliest found finish in ([0-9.]+) weeks", prompt)
        assert match, "the computed figure must ride the follow-up prompt"
        return f"With doubled capacity, the trials finish in {match.group(1)} weeks."

    gen = _Scripted(handler)
    svc = _svc(conv_store, gen)
    result = svc.turn(
        ALICE,
        "champion",
        "What if I double my weekly hours?",
        conversation_id="cap-1",
        context=_ctx(tier2_id),
    )
    assert len(gen.prompts) == 2
    # The delivered + stored reply is the follow-up's text, carrying
    # the figure the deterministic machinery computed.
    assert result.reply.reply == (
        f"With doubled capacity, the trials finish in "
        f"{expected_elapsed:g} weeks."
    )
    stored = conv_store.history(ALICE, "cap-1")
    assert stored[-1]["body"] == result.reply.reply
    assert "[[invoke:" not in stored[-1]["body"]
    # The invocation record: ok, attributed, stamped, args hashed.
    records = _records(result)
    assert len(records) == 1
    record = records[0]
    assert record["capability"] == "temporal.hypothetical"
    assert record["status"] == "ok"
    assert record["seat_id"] == "champion"
    assert record["basis"]["fold_seq"] == expected_fold
    assert record["basis"]["kernel_version"] == "1.0.0"
    assert record["args_hash"] == CA.args_hash(
        {"project_id": tier2_id, "deltas": {"capacity_hours_per_week": 20}}
    )
    assert record["id"] and isinstance(record["duration_ms"], int)


# ---------------------------------------------------------------------------
# 2. no invocation: behavior unchanged
# ---------------------------------------------------------------------------


def test_no_invocation_turn_generates_once_unchanged(ve_conn, conv_store):
    w = _world()
    gen = _Scripted(lambda prompt, call: "A plain answer, no computation.")
    svc = _svc(conv_store, gen)
    result = svc.turn(
        ALICE,
        "mentor",
        "How are the trials looking?",
        conversation_id="cap-2",
        context=_ctx(w["tier2"]["id"]),
    )
    assert len(gen.prompts) == 1
    assert result.reply.reply == "A plain answer, no computation."
    assert "capability_invocations" not in (
        result.assistant_message.get("context") or {}
    )


# ---------------------------------------------------------------------------
# 3. malformed + unknown: stripped, recorded, no follow-up
# ---------------------------------------------------------------------------


def test_malformed_block_stripped_recorded_no_followup(ve_conn, conv_store):
    w = _world()
    gen = _Scripted(
        lambda prompt, call: "Here is my answer.\n"
        "[[invoke: temporal.hypothetical {not json]]"
    )
    svc = _svc(conv_store, gen)
    result = svc.turn(
        ALICE,
        "champion",
        "Any news?",
        conversation_id="cap-3a",
        context=_ctx(w["tier2"]["id"]),
    )
    assert len(gen.prompts) == 1
    assert result.reply.reply == "Here is my answer."
    records = _records(result)
    assert len(records) == 1
    assert records[0]["status"] == "refused"
    assert records[0]["capability"] == "temporal.hypothetical"
    assert "malformed" in records[0]["result_summary"]


def test_unknown_capability_stripped_recorded_no_followup(ve_conn, conv_store):
    w = _world()
    gen = _Scripted(
        lambda prompt, call: "Here is my answer.\n"
        '[[invoke: temporal.bogus {"project_id": "x"}]]'
    )
    svc = _svc(conv_store, gen)
    result = svc.turn(
        ALICE,
        "champion",
        "Any news?",
        conversation_id="cap-3b",
        context=_ctx(w["tier2"]["id"]),
    )
    assert len(gen.prompts) == 1
    assert result.reply.reply == "Here is my answer."
    records = _records(result)
    assert len(records) == 1
    assert records[0]["status"] == "refused"
    assert "unknown capability" in records[0]["result_summary"]


# ---------------------------------------------------------------------------
# 4. execution failure: the follow-up carries the failed result
# ---------------------------------------------------------------------------


def test_execution_failure_followup_reports_honestly(ve_conn, conv_store):
    w = _world()
    # A project whose capacity cannot be read — its person has no
    # capacity profile — is the genuine failure case (remediation
    # S7): an undiagnosed project no longer fails, it computes
    # over a transient assembly.
    no_capacity = ve_service.create_person(
        M.PersonCreate(name="No Capacity"), ALICE
    )
    uncomputable = ve_service.create_project(
        M.ProjectCreate(
            title="Uncomputable",
            status="Active",
            owner_id=no_capacity["id"],
        ),
        ALICE,
    )
    undiagnosed_id = uncomputable["id"]
    invoke = (
        "Let me check.\n"
        f'[[invoke: temporal.hypothetical {{"project_id": "{undiagnosed_id}"}}]]'
    )

    def handler(prompt: str, call: int) -> str:
        if call == 1:
            return invoke
        assert "Status: failed" in prompt
        return "I could not compute that — no capacity can be read for it."

    gen = _Scripted(handler)
    svc = _svc(conv_store, gen)
    result = svc.turn(
        ALICE,
        "conductor",
        "What if the build slips a week?",
        conversation_id="cap-4",
        context=_ctx(undiagnosed_id),
    )
    assert len(gen.prompts) == 2
    assert result.reply.reply == (
        "I could not compute that — no capacity can be read for it."
    )
    records = _records(result)
    assert len(records) == 1
    assert records[0]["status"] == "failed"
    assert records[0]["capability"] == "temporal.hypothetical"


# ---------------------------------------------------------------------------
# 5. invocation turns persist nothing
# ---------------------------------------------------------------------------


def test_invocation_turn_persists_nothing(ve_conn, conv_store):
    w = _world()
    tier2_id = w["tier2"]["id"]
    TD.compute_diagnosis_arrangement(ALICE, w["proposal"]["id"], start_week=ANCHOR)

    def counts() -> tuple[int, int]:
        fold = T.derive_temporal_standing(ALICE)
        return fold["folded_decisions"], len(
            TD.list_diagnosis_proposals(ALICE, tier2_id)
        )

    before = counts()
    invoke = (
        "Computing.\n"
        f'[[invoke: temporal.hypothetical {{"project_id": "{tier2_id}", '
        '"deltas": {"capacity_hours_per_week": 5}}]]'
    )
    replies = iter([invoke, "The recomputation is in my answer above."])
    gen = _Scripted(lambda prompt, call: next(replies))
    svc = _svc(conv_store, gen)
    svc.turn(
        ALICE,
        "champion",
        "What if I halve my hours?",
        conversation_id="cap-5",
        context=_ctx(tier2_id),
    )
    assert counts() == before


# ---------------------------------------------------------------------------
# 6. grouped blocks: a second block in the reply executes in the
# group (S7 PR3); a block in the follow-up is refused + stripped
# ---------------------------------------------------------------------------


def test_second_block_executes_in_group_followup_block_refused(
    ve_conn, conv_store
):
    w = _world()
    tier2_id = w["tier2"]["id"]
    first = (
        "Working on it.\n"
        f'[[invoke: temporal.standing {{"project_id": "{tier2_id}"}}]]\n'
        f'[[invoke: temporal.hypothetical {{"project_id": "{tier2_id}"}}]]'
    )
    followup = (
        "The standing is as computed.\n"
        f'[[invoke: temporal.hypothetical {{"project_id": "{tier2_id}"}}]]'
    )
    replies = iter([first, followup])
    gen = _Scripted(lambda prompt, call: next(replies))
    svc = _svc(conv_store, gen)
    result = svc.turn(
        ALICE,
        "champion",
        "Where does the undertaking stand?",
        conversation_id="cap-6",
        context=_ctx(tier2_id),
    )
    assert len(gen.prompts) == 2
    assert result.reply.reply == "The standing is as computed."
    assert "[[invoke:" not in result.reply.reply
    records = _records(result)
    # Both reply blocks executed as one group (S7 PR3); only the
    # follow-up's block is refused.
    assert [r["status"] for r in records] == ["ok", "ok", "refused"]
    assert records[0]["capability"] == "temporal.standing"
    assert records[1]["capability"] == "temporal.hypothetical"
    assert records[0]["group"] == {
        "index": 1,
        "size": 2,
        "execution_order": 1,
    }
    assert records[1]["group"] == {
        "index": 2,
        "size": 2,
        "execution_order": 2,
    }
    assert "follow-up" in records[2]["result_summary"]


# ---------------------------------------------------------------------------
# 7. rehydration in a later turn's preparation
# ---------------------------------------------------------------------------


def test_rehydration_line_in_later_preparation(
    ve_conn, conv_store, monkeypatch: pytest.MonkeyPatch
):
    # Ambient gate state pinned closed (explicit "0"): this test's
    # subject is S3 rehydration, and it was written when an unset
    # env meant a closed gate. Since the 2026-12-02 flip the gate
    # defaults open, the preparation also carries the diagnosis-
    # write advertisement, and this world's block then exceeds
    # PREPARATION_CHAR_CAP — the total cap truncates from the end,
    # cutting the capability section (rehydration line last)
    # before it can appear. That interaction is named in PR 3c's
    # body; here the original ambient condition is restored so
    # the rehydration pin tests rehydration.
    monkeypatch.setenv(CA.DIAGNOSIS_ACCUMULATION_ENV, "0")
    w = _world()
    tier2_id = w["tier2"]["id"]
    expected = CP.temporal_recompute(ALICE, tier2_id, deltas=None)
    assert expected is not None
    invoke = (
        "Computing.\n"
        f'[[invoke: temporal.hypothetical {{"project_id": "{tier2_id}"}}]]'
    )
    replies = iter([invoke, "Computed and answered."])
    gen = _Scripted(lambda prompt, call: next(replies))
    svc = _svc(conv_store, gen)
    svc.turn(
        ALICE,
        "champion",
        "Run the numbers as they stand.",
        conversation_id="cap-7",
        context=_ctx(tier2_id),
    )
    block = CP.build_context_preparation(
        ALICE,
        _ctx(tier2_id),
        conversation_id="cap-7",
        conversation_store=conv_store,
    )
    assert block is not None
    lines = [
        line
        for line in block.split("\n")
        if line.startswith("- Earlier in this conversation")
    ]
    assert len(lines) == 1
    assert "temporal.hypothetical" in lines[0]
    assert f"fold {expected['fold_seq']}" in lines[0]
    # A different conversation has computed nothing: no line.
    other = CP.build_context_preparation(
        ALICE,
        _ctx(tier2_id),
        conversation_id="cap-7-other",
        conversation_store=conv_store,
    )
    assert other is not None
    assert "Earlier in this conversation" not in other


# ---------------------------------------------------------------------------
# 8. the advertisement: project subjects, every seat
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("arch_id", ["champion", "conductor", "mentor"])
def test_advertisement_rides_for_project_subjects_all_seats(
    ve_conn, conv_store, arch_id
):
    w = _world()
    gen = _Scripted(lambda prompt, call: "A plain answer.")
    svc = _svc(conv_store, gen)
    svc.turn(
        ALICE,
        arch_id,
        "How does it look?",
        conversation_id=f"cap-8-{arch_id}",
        context=_ctx(w["tier2"]["id"]),
    )
    prompt = gen.prompts[0]
    assert "[[invoke: temporal.standing" in prompt
    assert "temporal.hypothetical" in prompt
    assert "Never present a figure as computed" in prompt

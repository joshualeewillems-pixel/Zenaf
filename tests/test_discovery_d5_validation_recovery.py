"""Shared Faculty of Discovery, PR-D5 (= remediation PR6) —
bounded validation recovery for correction vocabulary.

The founder's accepted provision (2026-11-29): "Validation
errors return mid-conversation; the model self-corrects (one
retry, then it admits failure and offers a handoff)." The S7
battery's D2 arm is the failure this closes: a natural
correction was refused whole because the seat used the op
``answers`` instead of the sanctioned ``questions_resolved``,
and the refusal gave the seat nothing it could act on.

Pinned here:

  R-1. the D2 shape — a ``[[diagnosis-patch:]]`` with op
      ``answers`` is refused whole (scaffold unchanged); the
      refusal returns to the seat mid-conversation (the retry
      generation's prompt) naming ``questions_resolved``, its
      expected shape, and the diagnosis's real open question
      ids; the refusal record carries refusal_kind +
      refusal_schema (PR-D4's family);
  R-2. the same-turn retry lands exactly once: the corrected
      patch (``questions_resolved`` with a real id) becomes
      exactly one new version, its narrative the retry reply's
      text; both attempts are preserved, linked
      (retry_of / retried_as). Exercised on BOTH write
      surfaces: the diagnosis-patch trailer and the
      ``temporal.correct`` invocation;
  R-3. a second validation refusal ends the matter: no further
      generation is run, a further patch trailer in the retry
      reply is not executed, and (invocation surface) the final
      generation carries the admission instruction while its
      own invoke trailer is stripped and refused, unexecuted;
  R-4. gate refusals do not retry: with the accumulation gate
      closed, a write refusal produces no retry generation and
      no refusal_kind;
  R-5. the write advertisement carries the compact op schema
      (every sanctioned op, the editable fields, incl.
      ``questions_resolved``), cross-checked against the
      grammar's own constants; the assembled preparation block
      stays within the 4000 bound, untruncated, both
      advertisements intact;
  R-6. no retry machinery anywhere else: read invocations,
      first-try successful writes/patches, a no-diagnosis
      failure, and a NON-validation refusal (unknown task id —
      DiagnosisNotFound) all behave exactly as before (two
      generations, no refusal_kind, a re-issue in the follow-up
      refused unexecuted).

Conventions mirror test_discovery_d4: ALICE = "u1"; the VE
store is an in-memory connection; the conversation store is a
tmp file. No real provider calls.
"""

from __future__ import annotations

import json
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


@pytest.fixture()
def gate_closed(monkeypatch: pytest.MonkeyPatch):
    # Explicit "0", not an unset env: since the 2026-12-02 gate
    # flip an unset env defaults OPEN, so a closed gate must be
    # requested explicitly.
    monkeypatch.setenv(CA.DIAGNOSIS_ACCUMULATION_ENV, "0")


def _world(*, with_diagnosis: bool = False) -> dict:
    """ALICE's person at 25 h/week; "Tier 2 — Validation trials"
    whose tasks carry estimates but NO completion criteria (so
    the assembled diagnosis holds real open questions —
    ``q:criteria:<task id>``); Tier 3 and Tier 4 alongside."""
    person = ve_service.create_person(M.PersonCreate(name="Sam Reyes"), ALICE)
    S.upsert_capacity_profile(
        M.CapacityProfileUpsert(
            person_id=person["id"], weekly_capacity_hours=25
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
    for i, hours in enumerate([4, 4, 3, 3, 3, 3, 5]):
        ve_service.create_task(
            M.TaskCreate(
                title=f"Validation task {i + 1}",
                project_id=tier2["id"],
                estimated_hours=hours,
            ),
            ALICE,
        )
    tier3 = ve_service.create_project(
        M.ProjectCreate(
            title="Tier 3 — The unlock",
            status="Draft",
            owner_id=person["id"],
        ),
        ALICE,
    )
    tier4 = ve_service.create_project(
        M.ProjectCreate(
            title="Tier 4 — Downstream builds",
            status="Draft",
            owner_id=person["id"],
        ),
        ALICE,
    )
    world = {"person": person, "tier2": tier2, "tier3": tier3, "tier4": tier4}
    if with_diagnosis:
        world["proposal"] = TD.assemble_diagnosis(ALICE, tier2["id"])
    return world


def _open_question_ids(proposal: dict) -> list[str]:
    return [
        q["id"] for q in proposal["diagnosis"].get("unresolved_questions") or []
    ]


class _Scripted:
    def __init__(self, handler):
        self.handler = handler
        self.prompts: list[str] = []

    def __call__(self, prompt: str, **kwargs) -> str:
        self.prompts.append(prompt)
        return self.handler(prompt, len(self.prompts))


def _turn(conv_store, replies, text, conversation_id, context=None):
    """Drive one service turn whose generations come from
    ``replies`` (a list consumed in order; the last repeats) —
    or from a callable handler(prompt, call) for replies that
    must read the prompt (e.g. extract a real question id)."""
    if callable(replies):
        handler = replies
    else:
        queue = list(replies)

        def handler(prompt: str, call: int) -> str:
            return queue.pop(0) if len(queue) > 1 else queue[0]

    gen = _Scripted(handler)
    svc = ConversationService(conv_store, generate_fn=gen)
    result = svc.turn(
        ALICE,
        "champion",
        text,
        conversation_id=conversation_id,
        context=context or {"sheet_type": "campaign_board"},
    )
    return result, gen


def _records(result) -> list[dict]:
    return (result.assistant_message.get("context") or {}).get(
        "capability_invocations"
    ) or []


def _diagnose_invoke(tier2_id: str) -> str:
    return f'[[invoke: temporal.diagnose {{"project_id": "{tier2_id}"}}]]'


# ---------------------------------------------------------------------------
# R-1 — the D2 shape: refused whole; the schema returns to the seat
# ---------------------------------------------------------------------------


def test_r1_patch_refusal_returns_schema_and_question_ids(
    ve_conn, conv_store, gate_open
):
    w = _world()
    tier2_id = w["tier2"]["id"]
    bad_patch = {"answers": ["q1"]}
    followup = (
        "My reading of the trials.\n"
        f"[[diagnosis-patch: {json.dumps(bad_patch)}]]"
    )
    result, gen = _turn(
        conv_store,
        [_diagnose_invoke(tier2_id), followup, "My reading, as prose."],
        "Diagnose the trials.",
        "d5-r1",
    )
    # The refusal returned mid-conversation: a retry generation
    # ran, and its prompt carries the refusal + the real schema.
    assert len(gen.prompts) == 3
    retry_prompt = gen.prompts[2]
    assert "unknown patch operation 'answers'" in retry_prompt
    assert "questions_resolved" in retry_prompt
    assert '"<question id>"' in retry_prompt
    # The diagnosis's REAL open question ids are named in it —
    # the ids questions_resolved takes.
    proposal = TD.latest_diagnosis_proposal(ALICE, tier2_id)
    open_ids = _open_question_ids(proposal)
    assert open_ids  # the fixture's scaffold holds open questions
    assert any(qid in retry_prompt for qid in open_ids)
    # Refused whole: the scaffold stands, exactly one proposal.
    assert len(TD.list_diagnosis_proposals(ALICE, tier2_id)) == 1
    assert proposal["version"] == 1
    # The refusal record carries its kind + the returned schema.
    records = _records(result)
    assert [r["status"] for r in records] == ["ok", "refused"]
    patch_record = records[1]
    assert patch_record["args"] == bad_patch
    assert patch_record["refusal_kind"] == "validation"
    assert "questions_resolved" in patch_record["refusal_schema"]
    assert '"<question id>"' in patch_record["refusal_schema"]
    # The retry reply (no patch re-issued) is the delivered one.
    assert result.assistant_message["body"] == "My reading, as prose."


def test_r1_schema_unit_shapes():
    # Unknown op → the FULL sanctioned grammar comes back, with
    # the sanctioned answers op and the open ids named.
    schema = TD.patch_refusal_schema({"answers": ["q1"]}, ["q:criteria:t1"])
    assert "questions_resolved" in schema
    assert '"<question id>"' in schema
    assert "q:criteria:t1" in schema
    for op in TD._PATCH_OPS:
        assert op in schema
    # A known op with a bad shape → only the attempted ops'
    # shapes (the seat needs the correction, not the grammar).
    schema = TD.patch_refusal_schema({"questions_resolved": "q1"})
    assert "questions_resolved" in schema
    assert "add_requirements" not in schema
    # No readable patch at all → the full grammar.
    schema = TD.patch_refusal_schema(None)
    for op in TD._PATCH_OPS:
        assert op in schema
    # The per-op schema table covers exactly the sanctioned ops.
    assert set(TD._PATCH_OP_SCHEMAS) == set(TD._PATCH_OPS)


# ---------------------------------------------------------------------------
# R-2 — the retry lands exactly once; both attempts preserved, linked
# ---------------------------------------------------------------------------


def test_r2_patch_retry_lands_once_and_attempts_link(
    ve_conn, conv_store, gate_open
):
    w = _world()
    tier2_id = w["tier2"]["id"]
    bad_patch = {"answers": ["q1"]}
    followup = (
        "My reading of the trials.\n"
        f"[[diagnosis-patch: {json.dumps(bad_patch)}]]"
    )

    def handler(prompt: str, call: int) -> str:
        if call == 1:
            return _diagnose_invoke(tier2_id)
        if call == 2:
            return followup
        # The retry generation: take a REAL open question id
        # from the retry prompt itself — the refusal named them.
        match = re.search(r"q:criteria:[0-9a-f-]+", prompt)
        assert match, "the retry prompt names no open question id"
        patch = {"questions_resolved": [match.group(0)]}
        return (
            "My first patch was refused — wrong operation. "
            "Here is my authored diagnosis, and I am recording "
            "the correction with this reply.\n"
            f"[[diagnosis-patch: {json.dumps(patch)}]]"
        )

    result, gen = _turn(conv_store, handler, "Diagnose the trials.", "d5-r2")
    assert len(gen.prompts) == 3
    proposals = TD.list_diagnosis_proposals(ALICE, tier2_id)
    # Exactly one new version landed — no double-apply.
    assert len(proposals) == 2
    latest = TD.latest_diagnosis_proposal(ALICE, tier2_id)
    assert latest["version"] == 2
    # The resolved question is gone from the new version, and
    # the retry reply's text is its authored narrative.
    assert len(_open_question_ids(latest)) == len(
        _open_question_ids(proposals[0])
    ) - 1
    narrative = latest["diagnosis"].get("authored_narrative") or ""
    assert "My first patch was refused" in narrative
    # Both attempts preserved, linked in both directions.
    records = _records(result)
    assert [r["status"] for r in records] == ["ok", "refused", "ok"]
    refused, landed = records[1], records[2]
    assert refused["refusal_kind"] == "validation"
    assert refused["retried_as"] == landed["id"]
    assert landed["retry_of"] == refused["id"]
    landed_ids = landed["args"]["questions_resolved"]
    assert len(landed_ids) == 1
    assert landed_ids[0] in _open_question_ids(proposals[0])
    assert landed_ids[0] not in _open_question_ids(latest)


def test_r2_correct_retry_lands_once_and_attempts_link(
    ve_conn, conv_store, gate_open
):
    w = _world(with_diagnosis=True)
    tier2_id = w["tier2"]["id"]
    qid = _open_question_ids(w["proposal"])[0]
    words = "That question is settled — Friday is confirmed."
    bad_args = {
        "project_id": tier2_id,
        "patch": {"answers": [qid]},
        "visitor_words": words,
    }
    good_args = {
        "project_id": tier2_id,
        "patch": {"questions_resolved": [qid]},
        "visitor_words": words,
    }
    gen1 = f"[[invoke: temporal.correct {json.dumps(bad_args)}]]"
    gen2 = (
        "Correcting the correction.\n"
        f"[[invoke: temporal.correct {json.dumps(good_args)}]]"
    )
    result, gen = _turn(
        conv_store,
        [gen1, gen2, "It is recorded now."],
        "Settle the Friday question.",
        "d5-r2b",
    )
    assert len(gen.prompts) == 3
    # The follow-up carried the refusal WITH the schema and the
    # one-retry invitation.
    assert "questions_resolved" in gen.prompts[1]
    assert '"<question id>"' in gen.prompts[1]
    assert "ONE retry" in gen.prompts[1]
    assert qid in gen.prompts[1]
    # Exactly one new version — the corrected correction.
    proposals = TD.list_diagnosis_proposals(ALICE, tier2_id)
    assert len(proposals) == 2
    latest = TD.latest_diagnosis_proposal(ALICE, tier2_id)
    assert latest["version"] == 2
    assert qid not in _open_question_ids(latest)
    # Both attempts preserved and linked; the refused attempt
    # keeps its patch (visitor_words hash-only, per K9).
    records = _records(result)
    assert [r["status"] for r in records] == ["refused", "ok"]
    refused, landed = records
    assert refused["refusal_kind"] == "validation"
    assert refused["args"]["patch"] == {"answers": [qid]}
    assert refused["retried_as"] == landed["id"]
    assert landed["retry_of"] == refused["id"]
    assert landed["args"]["patch"] == {"questions_resolved": [qid]}
    assert result.assistant_message["body"] == "It is recorded now."


# ---------------------------------------------------------------------------
# R-3 — a second refusal ends the matter; no third attempt
# ---------------------------------------------------------------------------


def test_r3_patch_second_refusal_ends_the_matter(
    ve_conn, conv_store, gate_open
):
    w = _world()
    tier2_id = w["tier2"]["id"]
    followup = (
        "My reading.\n"
        f"[[diagnosis-patch: {json.dumps({'answers': ['q1']})}]]"
    )

    def handler(prompt: str, call: int) -> str:
        if call == 1:
            return _diagnose_invoke(tier2_id)
        if call == 2:
            return followup
        # The retry reply: a first span with a bad shape (a
        # string, not a list) and a FURTHER span that would be
        # valid — the further span must not execute.
        match = re.search(r"q:criteria:[0-9a-f-]+", prompt)
        assert match
        bad = {"questions_resolved": "not-a-list"}
        good = {"questions_resolved": [match.group(0)]}
        return (
            "Retrying with the correction.\n"
            f"[[diagnosis-patch: {json.dumps(bad)}]]\n"
            f"[[diagnosis-patch: {json.dumps(good)}]]"
        )

    result, gen = _turn(conv_store, handler, "Diagnose the trials.", "d5-r3")
    # No third generation was offered: initial + follow-up +
    # the one retry generation, and the turn is over.
    assert len(gen.prompts) == 3
    # Nothing landed on either attempt; the further span in the
    # retry reply never executed (the question is still open).
    proposals = TD.list_diagnosis_proposals(ALICE, tier2_id)
    assert len(proposals) == 1
    assert _open_question_ids(proposals[0])
    records = _records(result)
    patch_records = records[1:]
    assert [r["status"] for r in patch_records] == ["refused", "refused"]
    assert all(
        r.get("refusal_kind") == "validation" for r in patch_records
    )
    assert patch_records[1]["retry_of"] == patch_records[0]["id"]
    assert patch_records[0]["retried_as"] == patch_records[1]["id"]


def test_r3_correct_second_refusal_admits_and_stops(
    ve_conn, conv_store, gate_open
):
    w = _world(with_diagnosis=True)
    tier2_id = w["tier2"]["id"]
    qid = _open_question_ids(w["proposal"])[0]
    words = "Settled."
    bad1 = {
        "project_id": tier2_id,
        "patch": {"answers": [qid]},
        "visitor_words": words,
    }
    bad2 = {
        "project_id": tier2_id,
        "patch": {"teleport": {}},
        "visitor_words": words,
    }
    good = {
        "project_id": tier2_id,
        "patch": {"questions_resolved": [qid]},
        "visitor_words": words,
    }
    gen1 = f"[[invoke: temporal.correct {json.dumps(bad1)}]]"
    gen2 = f"Again.\n[[invoke: temporal.correct {json.dumps(bad2)}]]"
    gen3 = (
        "I could not record it.\n"
        f"[[invoke: temporal.correct {json.dumps(good)}]]"
    )
    result, gen = _turn(
        conv_store, [gen1, gen2, gen3], "Settle it.", "d5-r3b"
    )
    assert len(gen.prompts) == 3
    # The final generation was instructed to admit the failure
    # plainly and offer a handoff.
    assert "Admit plainly" in gen.prompts[2]
    assert "one permitted retry" in gen.prompts[2]
    # Its own invoke trailer was stripped and refused, NOT
    # executed: still exactly one proposal (the pre-assembled
    # scaffold), the question still open.
    assert len(TD.list_diagnosis_proposals(ALICE, tier2_id)) == 1
    latest = TD.latest_diagnosis_proposal(ALICE, tier2_id)
    assert qid in _open_question_ids(latest)
    records = _records(result)
    assert [r["status"] for r in records] == [
        "refused",
        "refused",
        "refused",
    ]
    assert records[0]["retried_as"] == records[1]["id"]
    assert records[1]["retry_of"] == records[0]["id"]
    assert "not executed from a follow-up" in records[2]["result_summary"]
    assert result.assistant_message["body"] == "I could not record it."


# ---------------------------------------------------------------------------
# R-4 — gate refusals do not retry
# ---------------------------------------------------------------------------


def test_r4_gate_refusal_produces_no_retry(
    ve_conn, conv_store, gate_closed
):
    w = _world()
    tier2_id = w["tier2"]["id"]
    args = {
        "project_id": tier2_id,
        "patch": {"answers": ["q1"]},
        "visitor_words": "Settled.",
    }
    invoke = f"[[invoke: temporal.correct {json.dumps(args)}]]"
    result, gen = _turn(
        conv_store, [invoke, "Closed."], "Correct it.", "d5-r4"
    )
    # The standard two generations only — no retry generation.
    assert len(gen.prompts) == 2
    records = _records(result)
    assert len(records) == 1
    record = records[0]
    assert record["status"] == "refused"
    assert "diagnosis writing is closed" in record["result_summary"]
    assert "refusal_kind" not in record
    assert "retried_as" not in record
    assert len(TD.list_diagnosis_proposals(ALICE, tier2_id)) == 0


# ---------------------------------------------------------------------------
# R-5 — the write advertisement carries the schema; the block fits
# ---------------------------------------------------------------------------


def test_r5_write_advertisement_carries_the_op_schema():
    ad = CA.DIAGNOSIS_WRITE_ADVERTISEMENT
    assert "questions_resolved[<question id>]" in ad
    assert "re-issue once, corrected" in ad
    # Every sanctioned op is named in the advertisement's
    # schema segment.
    schema_segment = ad.split("Shapes: ", 1)[1].split(". ", 1)[0]
    for op in TD._PATCH_OPS:
        assert op in schema_segment, op
    # The editable fields ride along — cross-checked against
    # the grammar's own constants, so the two renderings of the
    # schema cannot drift apart silently.
    for field_name in TD._EDITABLE_NODE_FIELDS:
        assert field_name in schema_segment, field_name
    for field_name in TD._EDITABLE_REQUIREMENT_FIELDS:
        assert field_name in schema_segment, field_name
    for field_name in TD._EDITABLE_ASSUMPTION_FIELDS:
        assert field_name in schema_segment, field_name
    for field_name in TD._EDITABLE_GOAL_FIELDS:
        assert field_name in schema_segment, field_name


def test_r5_preparation_block_fits_with_schema_intact(
    ve_conn, conv_store, gate_open
):
    w = _world()
    block = CP.build_context_preparation(
        ALICE,
        {
            "sheet_type": "bench",
            "entity_type": "project",
            "entity_id": w["tier2"]["id"],
        },
        conversation_store=conv_store,
    )
    assert block is not None
    assert len(block) <= CP.PREPARATION_CHAR_CAP, len(block)
    assert "[…truncated]" not in block
    # Both advertisements intact, tails included, schema riding.
    assert "questions_resolved[<question id>]" in block
    assert "establishment is the visitor's act" in block
    assert "never as a schedule, a finish, or a verdict" in block
    assert "<id or name>" in block
    subjectless = CP._subjectless_preparation()
    assert subjectless is not None
    assert len(subjectless) <= CP.PREPARATION_CHAR_CAP
    assert "[…truncated]" not in subjectless


# ---------------------------------------------------------------------------
# R-6 — no retry machinery anywhere else
# ---------------------------------------------------------------------------


def test_r6_read_turn_is_unchanged(ve_conn, conv_store, gate_open):
    w = _world()
    invoke = f'[[invoke: temporal.standing {{"project_id": "{w["tier2"]["id"]}"}}]]'
    result, gen = _turn(
        conv_store, [invoke, "Standing."], "Where does it stand?", "d5-r6a"
    )
    assert len(gen.prompts) == 2
    records = _records(result)
    assert len(records) == 1
    assert records[0]["status"] == "ok"
    assert "refusal_kind" not in records[0]
    assert "retry_of" not in records[0]
    assert "retried_as" not in records[0]


def test_r6_successful_correct_first_try_no_retry(
    ve_conn, conv_store, gate_open
):
    w = _world(with_diagnosis=True)
    tier2_id = w["tier2"]["id"]
    qid = _open_question_ids(w["proposal"])[0]
    args = {
        "project_id": tier2_id,
        "patch": {"questions_resolved": [qid]},
        "visitor_words": "Settled.",
    }
    invoke = f"[[invoke: temporal.correct {json.dumps(args)}]]"
    result, gen = _turn(
        conv_store, [invoke, "Recorded."], "Settle it.", "d5-r6b"
    )
    assert len(gen.prompts) == 2
    assert len(TD.list_diagnosis_proposals(ALICE, tier2_id)) == 2
    records = _records(result)
    assert len(records) == 1
    assert records[0]["status"] == "ok"
    assert "retry_of" not in records[0]


def test_r6_successful_patch_first_try_no_retry(
    ve_conn, conv_store, gate_open
):
    w = _world()
    tier2_id = w["tier2"]["id"]
    patch = {"goal": {"brief": "Validate the trials in two sites."}}
    followup = (
        "My authored diagnosis.\n"
        f"[[diagnosis-patch: {json.dumps(patch)}]]"
    )
    result, gen = _turn(
        conv_store,
        [_diagnose_invoke(tier2_id), followup],
        "Diagnose the trials.",
        "d5-r6c",
    )
    assert len(gen.prompts) == 2
    assert len(TD.list_diagnosis_proposals(ALICE, tier2_id)) == 2
    records = _records(result)
    assert [r["status"] for r in records] == ["ok", "ok"]
    assert all("refusal_kind" not in r for r in records)
    assert all("retry_of" not in r for r in records)


def test_r6_non_validation_refusal_does_not_retry(
    ve_conn, conv_store, gate_open
):
    # A patch naming an unknown task node is refused on STATE
    # (DiagnosisNotFound), not on validation: no schema, no
    # retry — and a re-issue attempted in the follow-up is
    # refused unexecuted, exactly as before PR-D5.
    w = _world(with_diagnosis=True)
    tier2_id = w["tier2"]["id"]
    qid = _open_question_ids(w["proposal"])[0]
    bad = {
        "project_id": tier2_id,
        "patch": {"tasks": {"task:bogus": {"title": "Nope"}}},
        "visitor_words": "Rename it.",
    }
    good = {
        "project_id": tier2_id,
        "patch": {"questions_resolved": [qid]},
        "visitor_words": "Settled.",
    }
    gen1 = f"[[invoke: temporal.correct {json.dumps(bad)}]]"
    gen2 = f"Trying again.\n[[invoke: temporal.correct {json.dumps(good)}]]"
    result, gen = _turn(
        conv_store, [gen1, gen2], "Fix it.", "d5-r6d"
    )
    assert len(gen.prompts) == 2
    # The re-issue never executed: no new version.
    assert len(TD.list_diagnosis_proposals(ALICE, tier2_id)) == 1
    records = _records(result)
    assert [r["status"] for r in records] == ["refused", "refused"]
    assert "not in diagnosis" in records[0]["result_summary"]
    assert "refusal_kind" not in records[0]
    assert "not executed from a follow-up" in records[1]["result_summary"]


def test_r6_correct_without_diagnosis_fails_without_retry(
    ve_conn, conv_store, gate_open
):
    w = _world()
    tier2_id = w["tier2"]["id"]
    args = {
        "project_id": tier2_id,
        "patch": {"questions_resolved": ["q:criteria:x"]},
        "visitor_words": "Settled.",
    }
    invoke = f"[[invoke: temporal.correct {json.dumps(args)}]]"
    result, gen = _turn(
        conv_store, [invoke, "Nothing to correct."], "Correct it.", "d5-r6e"
    )
    assert len(gen.prompts) == 2
    records = _records(result)
    assert len(records) == 1
    assert records[0]["status"] == "failed"
    assert "No diagnosis is recorded" in records[0]["result_summary"]
    assert "refusal_kind" not in records[0]

"""Shared Faculty of Discovery, PR-D2 — the ``records.discover``
capability: active discovery on the shared resolver's semantics.

PR-D1 gave seats deterministic direct addressing beneath the
invocation seam (a name resolves, ambiguously returns candidates,
or is not found). D2 adds the investigation step in front of it:
one seat-general READ capability returning the candidate SET a
query matches in the caller's own Vision Execution records —
title, kind, id, and for projects the status and recorded
effort — so a seat can investigate a reference it cannot yet
address, then address a computation at what it found. Discovery
shares the resolver's matching (discovery.py's
``discover_records`` on the same normalization / tokenization /
similarity helpers); it is not a second matcher. It reads only
and writes nothing — in particular it never changes the
conversation's selected subject or any subject state.

Pinned here:

  V1. discover {"query": "Tier"} returns all three Tiers as
      matches — ids, status, task counts and recorded effort —
      deterministically ordered; a wider match set is bounded
      at 12 with the total counted, never silently dropped;
  V2. discover {"query": "validation"} returns Tier 2 as the
      containment match;
  V3. discover {"query": "Validation trial"} binds nothing:
      Tier 2 appears only under suggestions, marked as such;
  V4. a query naming another account's project returns zero
      candidates from that account, in summary and detail;
  V5. service-level: in a subject-less conversation a discover
      turn followed by a standing turn addressed with the
      discovered id returns that project's standing, and the
      conversation's subject state is byte-identical to an
      identical control conversation whose replies invoked
      nothing — with an interface-selected subject, discovery
      leaves the selection exactly as the interface set it;
  V6. read-only proof: project/task counts and the temporal
      fold_seq are identical before and after discovery;
  V7. a grouped reply (records.discover + temporal.standing by
      reference) executes both within the group bounds, in one
      combined follow-up;
  V8. the advertisement carries the discovery clause, and both
      advertisements ride intact inside the preparation block's
      cap (subject and subject-less blocks alike).

Conventions mirror test_discovery_d1_resolver_addressing:
ALICE = "u1" (owner), BOB = "u2"; the VE store is an in-memory
connection; the conversation store is a tmp file. No real
provider calls.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from local_ai.conversation import capability_access as CA
from local_ai.conversation import context_preparation as CP
from local_ai.conversation import discovery as D
from local_ai.conversation.service import ConversationService
from local_ai.conversation.store import ConversationStore
from local_ai.vision_execution import models as M
from local_ai.vision_execution import service as ve_service
from local_ai.vision_execution import storage as S
from local_ai.vision_execution import temporal_standing as TS

ALICE = "u1"
BOB = "u2"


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


def _world() -> dict:
    """The live record's shape, as in the D1 gates: ALICE's
    person at 25 h/week; "Tier 2 — Validation trials" with 7
    tasks estimated 4,4,3,3,3,3,5 = 25h; "Tier 3 — The unlock";
    "Tier 4 — Downstream builds" with 2 tasks estimated 3,2.
    BOB owns a distinctively titled project."""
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
                completion_criteria="recorded",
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
    for title, hours in [("Downstream one", 3), ("Downstream two", 2)]:
        ve_service.create_task(
            M.TaskCreate(
                title=title,
                project_id=tier4["id"],
                estimated_hours=hours,
                completion_criteria="recorded",
            ),
            ALICE,
        )
    bob_person = ve_service.create_person(M.PersonCreate(name="Bob Other"), BOB)
    zebra = ve_service.create_project(
        M.ProjectCreate(
            title="Zebra Horizon",
            status="Draft",
            owner_id=bob_person["id"],
        ),
        BOB,
    )
    return {
        "person": person,
        "tier2": tier2,
        "tier3": tier3,
        "tier4": tier4,
        "zebra": zebra,
    }


def _discover(args: dict, seat: str = "conductor") -> dict:
    return CA.execute_capability(
        ALICE, seat, "records.discover", args, conversation_id="d2-test"
    )


class _Scripted:
    def __init__(self, handler):
        self.handler = handler
        self.prompts: list[str] = []

    def __call__(self, prompt: str, **kwargs) -> str:
        self.prompts.append(prompt)
        return self.handler(prompt, len(self.prompts))


def _subject_json(db_path: Path, conversation_id: str) -> str | None:
    conn = sqlite3.connect(db_path)
    try:
        row = conn.execute(
            "SELECT subject_json FROM conversation_subjects "
            "WHERE user_id = ? AND conversation_id = ?",
            (ALICE, conversation_id),
        ).fetchone()
    finally:
        conn.close()
    return row[0] if row else None


# ---------------------------------------------------------------------------
# V1 — the candidate set: all matches, with facts, deterministically
# ---------------------------------------------------------------------------


def test_v1_discover_returns_all_matches_with_facts(ve_conn):
    w = _world()
    out = _discover({"query": "Tier"})
    assert out["status"] == "ok"
    detail = out["detail"]
    assert detail["source"] == "records_discovery"
    assert detail["matches_total"] == 3
    matches = detail["matches"]
    # Deterministic order: by title, then id.
    assert [m["title"] for m in matches] == [
        "Tier 2 — Validation trials",
        "Tier 3 — The unlock",
        "Tier 4 — Downstream builds",
    ]
    assert {m["id"] for m in matches} == {
        w["tier2"]["id"],
        w["tier3"]["id"],
        w["tier4"]["id"],
    }
    for m in matches:
        assert m["kind"] == "project"
        assert m["status"] == "Draft"
    by_title = {m["title"]: m for m in matches}
    assert by_title["Tier 2 — Validation trials"]["recorded_effort"] == {
        "estimated_tasks": 7,
        "total_hours": 25.0,
        "unestimated_tasks": 0,
    }
    assert by_title["Tier 4 — Downstream builds"]["recorded_effort"] == {
        "estimated_tasks": 2,
        "total_hours": 5.0,
        "unestimated_tasks": 0,
    }
    # The summary names the matches with their facts.
    assert "3 project(s) match 'Tier'" in out["summary_text"]
    assert "recorded effort: 7 task(s) estimated, 25h total" in (
        out["summary_text"]
    )
    # The set discovery returns is the set the resolver addresses:
    # every match is the record its exact title resolves to.
    for m in matches:
        resolved = D.resolve_reference(ALICE, m["title"])
        assert resolved.status == "resolved"
        assert resolved.record_id == m["id"]


def test_v1_discover_match_set_is_bounded_with_the_total_counted(ve_conn):
    w = _world()
    for i in range(13):
        ve_service.create_project(
            M.ProjectCreate(
                title=f"Bound {i:02d} — holding",
                status="Draft",
                owner_id=w["person"]["id"],
            ),
            ALICE,
        )
    out = D.discover_records(ALICE, "Bound")
    assert out.matches_total == 13
    assert len(out.matches) == D.MAX_CANDIDATES == 12
    seam = _discover({"query": "Bound"})
    assert seam["detail"]["matches_total"] == 13
    assert len(seam["detail"]["matches"]) == 12
    assert "13 project(s) match 'Bound'" in seam["summary_text"]
    assert "showing the first 12" in seam["summary_text"]


# ---------------------------------------------------------------------------
# V2 — containment: the query's tokens inside one title
# ---------------------------------------------------------------------------


def test_v2_discover_containment_match(ve_conn):
    w = _world()
    out = _discover({"query": "validation"})
    assert out["status"] == "ok"
    matches = out["detail"]["matches"]
    assert [m["id"] for m in matches] == [w["tier2"]["id"]]
    assert out["detail"]["matches_total"] == 1


# ---------------------------------------------------------------------------
# V3 — no bound matches: near titles are suggestions, marked as such
# ---------------------------------------------------------------------------


def test_v3_discover_suggestions_are_marked_and_unbound(ve_conn):
    w = _world()
    out = _discover({"query": "Validation trial"})
    assert out["status"] == "ok"
    assert out["detail"]["matches"] == []
    assert out["detail"]["matches_total"] == 0
    suggestion_ids = {s["id"] for s in out["detail"]["suggestions"]}
    assert suggestion_ids == {w["tier2"]["id"]}
    assert "the search found no project records matching 'Validation trial'" in (
        out["summary_text"]
    )
    assert "Suggestions — not matched" in out["summary_text"]
    assert "a suggestion is not a match" in out["summary_text"]


# ---------------------------------------------------------------------------
# V4 — ownership: the corpus is the caller's records only
# ---------------------------------------------------------------------------


def test_v4_discover_never_surfaces_another_accounts_records(ve_conn):
    w = _world()
    out = _discover({"query": "Zebra Horizon"})
    assert out["status"] == "ok"
    assert out["detail"]["matches"] == []
    assert out["detail"]["suggestions"] == []
    # The summary echoes the query the seat itself supplied —
    # and nothing else: BOB's title is never offered back.
    assert out["summary_text"].count("Zebra") == 1
    # The same query discovers the record for its owner.
    own = D.discover_records(BOB, "Zebra Horizon")
    assert [m["id"] for m in own.matches] == [w["zebra"]["id"]]


# ---------------------------------------------------------------------------
# args discipline — clean refusals, nothing retrieved
# ---------------------------------------------------------------------------


def test_discover_refuses_missing_or_empty_query(ve_conn):
    _world()
    for args in ({}, {"query": ""}, {"query": "   "}, {"query": 7}):
        out = _discover(args)
        assert out["status"] == "refused"
        assert "nothing was retrieved" in out["summary_text"]


def test_discover_refuses_unregistered_kind_naming_supported(ve_conn):
    _world()
    out = _discover({"query": "Tier", "kind": "task"})
    assert out["status"] == "refused"
    assert "kind 'task' is not supported" in out["summary_text"]
    assert "supported kinds: decision, development, project" in out["summary_text"]
    assert D.supported_kinds() == ["decision", "development", "project"]


# ---------------------------------------------------------------------------
# V5 — service-level: discovery investigates; the subject never moves
# ---------------------------------------------------------------------------


def test_v5_subjectless_discover_then_standing_by_discovered_id(
    ve_conn, conv_store, tmp_path
):
    w = _world()
    tier2_id = w["tier2"]["id"]
    replies = {
        1: (
            "Let me look.\n"
            '[[invoke: records.discover {"query": "Tier"}]]'
        ),
        2: "Here is what I found.",
        3: (
            "Pulling its standing.\n"
            f'[[invoke: temporal.standing {{"project_id": "{tier2_id}"}}]]'
        ),
        4: "That is where it stands.",
    }
    gen = _Scripted(lambda prompt, call: replies[call])
    svc = ConversationService(conv_store, generate_fn=gen)
    ctx = {"sheet_type": "campaign_board"}
    first = svc.turn(
        ALICE,
        "conductor",
        "What tier projects do I have?",
        conversation_id="d2-v5-free",
        context=ctx,
    )
    records = (first.assistant_message.get("context") or {}).get(
        "capability_invocations"
    ) or []
    assert len(records) == 1
    assert records[0]["capability"] == "records.discover"
    assert records[0]["status"] == "ok"
    assert "3 project(s) match 'Tier'" in records[0]["result_summary"]
    second = svc.turn(
        ALICE,
        "conductor",
        "Where does Tier 2 stand?",
        conversation_id="d2-v5-free",
        context=ctx,
    )
    records = (second.assistant_message.get("context") or {}).get(
        "capability_invocations"
    ) or []
    assert len(records) == 1
    assert records[0]["capability"] == "temporal.standing"
    assert records[0]["status"] == "ok"
    assert "recorded effort: 7 task(s) estimated, 25h total" in (
        records[0]["result_summary"]
    )

    # The identical conversation, replies invoking nothing: the
    # subject state must be byte-identical — discovery changed
    # no subject state of its own.
    plain = _Scripted(lambda prompt, call: "A plain answer.")
    control = ConversationService(conv_store, generate_fn=plain)
    for message in ("What tier projects do I have?", "Where does Tier 2 stand?"):
        control.turn(
            ALICE,
            "conductor",
            message,
            conversation_id="d2-v5-free-control",
            context=ctx,
        )
    db_path = tmp_path / "conv.db"
    assert _subject_json(db_path, "d2-v5-free") == _subject_json(
        db_path, "d2-v5-free-control"
    )
    # And the store's own getter agrees there is no anchored
    # subject the discovery could have installed.
    assert conv_store.get_conversation_subject(
        ALICE, "d2-v5-free"
    ) == conv_store.get_conversation_subject(ALICE, "d2-v5-free-control")


def test_v5_interface_selected_subject_is_unchanged_by_discovery(
    ve_conn, conv_store, tmp_path
):
    w = _world()
    tier3_id = w["tier3"]["id"]
    ctx = {
        "sheet_type": "bench",
        "entity_type": "project",
        "entity_id": tier3_id,
    }
    gen = _Scripted(
        lambda prompt, call: (
            "Looking across them.\n"
            '[[invoke: records.discover {"query": "Tier"}]]'
            if call == 1
            else "Here is what I found."
        )
    )
    svc = ConversationService(conv_store, generate_fn=gen)
    result = svc.turn(
        ALICE,
        "conductor",
        "What tier projects do I have?",
        conversation_id="d2-v5-selected",
        context=ctx,
    )
    records = (result.assistant_message.get("context") or {}).get(
        "capability_invocations"
    ) or []
    assert records[0]["capability"] == "records.discover"
    assert records[0]["status"] == "ok"

    plain = _Scripted(lambda prompt, call: "A plain answer.")
    control = ConversationService(conv_store, generate_fn=plain)
    control.turn(
        ALICE,
        "conductor",
        "What tier projects do I have?",
        conversation_id="d2-v5-selected-control",
        context=ctx,
    )
    db_path = tmp_path / "conv.db"
    discovered = _subject_json(db_path, "d2-v5-selected")
    controlled = _subject_json(db_path, "d2-v5-selected-control")
    assert discovered == controlled
    # Where the interface's selection is carried, it still
    # anchors the selected project — discovery did not move it
    # to a discovered one.
    if discovered is not None:
        assert tier3_id in discovered
        assert w["tier2"]["id"] not in discovered


# ---------------------------------------------------------------------------
# V6 — read-only: discovery writes nothing anywhere
# ---------------------------------------------------------------------------


def test_v6_discovery_is_read_only(ve_conn):
    _world()

    def snapshot():
        projects = S.list_projects(ALICE)
        tasks = sum(
            len(S.list_tasks(ALICE, project_id=p["id"])) for p in projects
        )
        return (
            len(projects),
            tasks,
            TS.derive_temporal_standing(ALICE)["fold_seq"],
        )

    before = snapshot()
    for args in (
        {"query": "Tier"},
        {"query": "validation"},
        {"query": "Validation trial"},
        {"query": "nothing by this name"},
    ):
        _discover(args)
    D.discover_records(ALICE, "Tier")
    D.resolve_reference(ALICE, "Tier 2")
    assert snapshot() == before


# ---------------------------------------------------------------------------
# V7 — grouped: discovery + a computation in one reply, one follow-up
# ---------------------------------------------------------------------------


def test_v7_grouped_discover_and_standing_by_reference(
    ve_conn, conv_store
):
    w = _world()
    first = (
        "Investigating and computing.\n"
        '[[invoke: records.discover {"query": "Tier"}]]\n'
        '[[invoke: temporal.standing {"project_id": "Tier 2"}]]'
    )

    def handler(prompt: str, call: int) -> str:
        if call == 1:
            return first
        assert "[Result 1 of 2 — records.discover]" in prompt
        assert "[Result 2 of 2 — temporal.standing]" in prompt
        return "Both are in my answer."

    gen = _Scripted(handler)
    svc = ConversationService(conv_store, generate_fn=gen)
    result = svc.turn(
        ALICE,
        "conductor",
        "What tier projects are there, and where does Tier 2 stand?",
        conversation_id="d2-v7",
        context={"sheet_type": "campaign_board"},
    )
    # One combined follow-up for the group, as with any group.
    assert len(gen.prompts) == 2
    records = (result.assistant_message.get("context") or {}).get(
        "capability_invocations"
    ) or []
    assert len(records) == 2
    by_capability = {r["capability"]: r for r in records}
    discovered = by_capability["records.discover"]
    assert discovered["status"] == "ok"
    assert discovered["group"]["size"] == 2
    standing = by_capability["temporal.standing"]
    assert standing["status"] == "ok"
    assert standing["resolved_project_id"] == w["tier2"]["id"]
    assert standing["group"]["size"] == 2


# ---------------------------------------------------------------------------
# V8 — the advertisement: discovery clause, both ads intact in the block
# ---------------------------------------------------------------------------


def test_v8_advertisement_carries_the_discovery_clause(ve_conn):
    ad = CA.CAPABILITY_ADVERTISEMENT
    assert '[[invoke: records.discover {"query": "<words>"}]]' in ad
    assert "To investigate a reference you cannot yet address" in ad
    assert "matching records from the visitor's own record" in ad


def test_v8_both_advertisements_intact_in_the_preparation_block(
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
    assert "[…truncated]" not in block
    # The read advertisement's discovery clause and tail, and the
    # write advertisement's tail (it rides last), all survive.
    assert '[[invoke: records.discover {"query": "<words>"}]]' in block
    assert "never as a schedule, a finish, or a verdict" in block
    assert "establishment is the visitor's act" in block
    # The subject-less block carries the clause too — discovery
    # is reachable exactly where the forensic found it missing.
    subjectless = CP._subjectless_preparation()
    assert subjectless is not None
    assert "[…truncated]" not in subjectless
    assert '[[invoke: records.discover {"query": "<words>"}]]' in subjectless

"""Remediation S5 — model-authored diagnosis for all seats; full
correction reach; templates as scaffolds only.

What is pinned here:

  1. the conversational diagnose flow: a seat invokes
     temporal.diagnose, a scaffold proposal is created
     (authorship template_scaffold), and the seat's follow-up
     reply — carrying a [[diagnosis-patch: ...]] trailer —
     authors a new seat_authored version: the patch applied
     (a requirement the template/record never had), the reply
     text stored verbatim as the version's narrative, the
     trailer never in the stored reply;
  2. diagnose without a patch: the scaffold stands, honestly
     labeled template_scaffold in the record and in seat context;
  3. full correction reach at the library level: patches adding
     a requirement, changing the goal, and replacing assumptions
     each yield a new version, and a computational patch returns
     a recomputed arrangement with a fresh basis (a prose-only
     patch does not recompute);
  4. temporal.correct: the new version is visitor_corrected,
     with the visitor's verbatim words kept as evidence, distinct
     from the patch;
  5. malformed patches are refused whole — unknown op and bad
     shape at the library level (DiagnosisPatchRefused, version
     count unchanged) and through temporal.correct (the seat
     receives the refusal in its result);
  6. diagnose/correct never establish: VE decision counts are
     unchanged, the project is untouched, no approval decision
     is created;
  7. the advertisement names diagnose/correct (gate open) for
     different seats, and does not name them with the gate
     closed;
  8. THE ACCUMULATION GATE (founder's ruling 2026-11-28 10:55
     PT; flip 2026-12-02): with the gate explicitly closed
     (ZENAF_DIAGNOSIS_ACCUMULATION=0), the write capabilities
     are refused with a plain recorded reason and persist
     nothing. Since the flip — the S4 governance precondition
     (erasure coverage + takeout export) implemented on main,
     per the Stage 0(a) reconciliation and the founder
     Seat-Function Direction 2026-12-02 §3 — an UNSET env
     defaults the gate OPEN; that default is pinned below.

Conventions mirror test_capability_access: ALICE = "u1" (owner);
the VE store is an in-memory connection; the conversation store
is a tmp file; the generate_fn is scripted. No real provider
calls.
"""

from __future__ import annotations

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
    world = {"person": person, "active": active, "tier2": tier2, "t2a": t2a}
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


# ---------------------------------------------------------------------------
# 1. the diagnose flow: scaffold, then seat authorship
# ---------------------------------------------------------------------------


def test_diagnose_flow_scaffold_then_seat_authored_version(
    ve_conn, conv_store, gate_open
):
    w = _world()
    tier2_id = w["tier2"]["id"]
    narrative = (
        "Here is my reading of the trials: the design work is "
        "sound, but nobody has named who supplies the field kit, "
        "so I am adding that requirement to the diagnosis."
    )
    patch = (
        '{"add_requirements": [{"id": "req:prop:field-kit", '
        '"title": "Field kit readiness", '
        '"acceptance_criteria": "The field kit is assembled and '
        'checked before the trials run.", '
        '"effort": {"kind": "exact", "hours": 3}}]}'
    )
    invoke = (
        "Let me diagnose this properly.\n"
        f'[[invoke: temporal.diagnose {{"project_id": "{tier2_id}"}}]]'
    )

    def handler(prompt: str, call: int) -> str:
        if call == 1:
            return invoke
        assert "Computed capability result" in prompt
        assert "Diagnosis scaffold v1" in prompt
        assert "req:prop:" in prompt  # the authorship invitation rides
        return f"{narrative}\n[[diagnosis-patch: {patch}]]"

    gen = _Scripted(handler)
    svc = _svc(conv_store, gen)
    result = svc.turn(
        ALICE,
        "champion",
        "Diagnose the validation trials for me.",
        conversation_id="s5-1",
        context=_ctx(tier2_id),
    )
    assert len(gen.prompts) == 2
    # The delivered + stored reply is the follow-up's narrative —
    # the patch trailer never reaches it.
    assert result.reply.reply == narrative
    stored = conv_store.history(ALICE, "s5-1")
    assert stored[-1]["body"] == narrative
    assert "[[diagnosis-patch:" not in stored[-1]["body"]

    proposals = TD.list_diagnosis_proposals(ALICE, tier2_id)
    assert [p["version"] for p in proposals] == [1, 2]
    scaffold, authored = proposals
    # The scaffold stands as what it is.
    assert scaffold["state"] == "superseded"
    assert scaffold["diagnosis"]["authorship"] == {"kind": "template_scaffold"}
    # The authored version: seat, conversation, narrative, patch.
    assert authored["state"] == "pending"
    authorship = authored["diagnosis"]["authorship"]
    assert authorship["kind"] == "seat_authored"
    assert authorship["seat_id"] == "champion"
    assert authorship["conversation_id"] == "s5-1"
    assert authored["diagnosis"]["authored_narrative"] == narrative
    req_ids = {r["id"] for r in authored["diagnosis"]["requirements"]}
    assert "req:prop:field-kit" in req_ids
    assert "req:prop:field-kit" not in {
        r["id"] for r in scaffold["diagnosis"]["requirements"]
    }
    # The records: the execution, then the patch application.
    records = _records(result)
    assert [r["status"] for r in records] == ["ok", "ok"]
    assert records[0]["capability"] == "temporal.diagnose"
    assert "Diagnosis patch applied" in records[1]["result_summary"]


# ---------------------------------------------------------------------------
# 2. diagnose without a patch: the scaffold stands, honestly labeled
# ---------------------------------------------------------------------------


def test_diagnose_without_patch_scaffold_stands_labeled(
    ve_conn, conv_store, gate_open
):
    w = _world()
    tier2_id = w["tier2"]["id"]
    invoke = (
        "Diagnosing.\n"
        f'[[invoke: temporal.diagnose {{"project_id": "{tier2_id}"}}]]'
    )
    replies = iter([invoke, "The scaffold is a reasonable start; here it is."])
    gen = _Scripted(lambda prompt, call: next(replies))
    svc = _svc(conv_store, gen)
    svc.turn(
        ALICE,
        "mentor",
        "Diagnose the trials.",
        conversation_id="s5-2",
        context=_ctx(tier2_id),
    )
    proposals = TD.list_diagnosis_proposals(ALICE, tier2_id)
    assert len(proposals) == 1
    assert proposals[0]["diagnosis"]["authorship"]["kind"] == (
        "template_scaffold"
    )
    assert "authored_narrative" not in proposals[0]["diagnosis"]
    # Seat context renders the honest label, never seat authorship.
    block = CP.build_context_preparation(
        ALICE, _ctx(tier2_id), conversation_store=conv_store
    )
    assert block is not None
    assert "Authorship: template scaffold" in block


# ---------------------------------------------------------------------------
# 3. full correction reach at the library level
# ---------------------------------------------------------------------------


def test_correction_reach_requirements_goal_assumptions(ve_conn):
    w = _world(with_diagnosis=True)
    v1 = w["proposal"]
    assert v1["diagnosis"]["authorship"]["kind"] == "template_scaffold"

    # Add a requirement the record never had.
    v2 = TD.edit_diagnosis_proposal(
        ALICE,
        v1["id"],
        {
            "add_requirements": [
                {
                    "id": "req:prop:signage",
                    "title": "Trial signage",
                    "acceptance_criteria": "Signage posted at the site.",
                    "effort": {"kind": "exact", "hours": 2},
                }
            ]
        },
    )
    assert v2["version"] == 2
    assert "req:prop:signage" in {
        r["id"] for r in v2["diagnosis"]["requirements"]
    }

    # Change the goal — prose-only: no recomputation is claimed.
    v3 = TD.edit_diagnosis_proposal(
        ALICE, v2["id"], {"goal": {"title": "Trials, reframed"}}
    )
    assert v3["version"] == 3
    assert v3["diagnosis"]["goal"]["title"] == "Trials, reframed"
    assert v3["arrangement"] is None

    # Replace the assumptions wholesale.
    v4 = TD.edit_diagnosis_proposal(
        ALICE,
        v3["id"],
        {
            "set_assumptions": [
                {"id": "site-access", "statement": "The site is open weekdays."},
                {
                    "id": "kit-loan",
                    "type": "resource",
                    "statement": "The field kit is on loan until March.",
                },
            ]
        },
    )
    assert v4["version"] == 4
    assert [
        (a["id"], a["statement"]) for a in v4["diagnosis"]["assumptions"]
    ] == [
        ("site-access", "The site is open weekdays."),
        ("kit-loan", "The field kit is on loan until March."),
    ]
    # Stored versions are immutable: v1 kept its own assumptions.
    stored_v1 = TD.get_diagnosis_proposal(ALICE, v1["id"])
    assert [a["id"] for a in stored_v1["diagnosis"]["assumptions"]] == [
        "recorded-capacity-holds"
    ]


def test_computational_patch_recomputes_with_fresh_basis(ve_conn):
    w = _world(with_diagnosis=True)
    v1 = TD.compute_diagnosis_arrangement(ALICE, w["proposal"]["id"],
                                          start_week=ANCHOR)
    baseline_elapsed = v1["arrangement"]["target"]["earliest_found"][
        "elapsed_weeks"
    ]
    node_id = f"task:{w['t2a']['id']}"
    v2 = TD.edit_diagnosis_proposal(
        ALICE,
        v1["id"],
        {"tasks": {node_id: {"effort": {"kind": "exact", "hours": 40.0}}}},
    )
    assert v2["version"] == 2
    # The computational patch recomputed: arrangement + basis ride
    # the new version, and the heavier effort lengthens the finish.
    assert v2["arrangement"] is not None
    assert v2["basis"] is not None
    assert v2["basis"]["kernel_version"] == v1["basis"]["kernel_version"]
    assert v2["basis"]["assumption_set_id"]
    new_elapsed = v2["arrangement"]["target"]["earliest_found"][
        "elapsed_weeks"
    ]
    assert new_elapsed > baseline_elapsed


# ---------------------------------------------------------------------------
# 4. temporal.correct: visitor-corrected, evidence verbatim + distinct
# ---------------------------------------------------------------------------


def test_temporal_correct_records_visitor_correction_with_evidence(
    ve_conn, gate_open
):
    w = _world(with_diagnosis=True)
    tier2_id = w["tier2"]["id"]
    words = "No — the trials brief is wrong, we validate in two sites, not one."
    out = CA.execute_capability(
        ALICE,
        "mentor",
        "temporal.correct",
        {
            "project_id": tier2_id,
            "patch": {"goal": {"brief": "Validate in two sites."}},
            "visitor_words": words,
        },
        conversation_id="s5-4",
    )
    assert out["status"] == "ok"
    latest = TD.latest_diagnosis_proposal(ALICE, tier2_id)
    assert latest["version"] == 2
    authorship = latest["diagnosis"]["authorship"]
    assert authorship["kind"] == "visitor_corrected"
    assert authorship["seat_id"] == "mentor"
    assert authorship["conversation_id"] == "s5-4"
    # The evidence is the visitor's words, verbatim — and it lives
    # in the authorship record, not inside the patch's own fields.
    assert authorship["evidence"] == words
    assert latest["diagnosis"]["goal"]["brief"] == "Validate in two sites."
    assert words not in str(latest["diagnosis"]["goal"])


# ---------------------------------------------------------------------------
# 5. malformed patches are refused whole
# ---------------------------------------------------------------------------


def test_malformed_patch_refused_whole_library(ve_conn):
    w = _world(with_diagnosis=True)
    v1 = w["proposal"]
    with pytest.raises(TD.DiagnosisPatchRefused):
        TD.edit_diagnosis_proposal(ALICE, v1["id"], {"teleport": {}})
    with pytest.raises(TD.DiagnosisPatchRefused):
        TD.edit_diagnosis_proposal(
            ALICE,
            v1["id"],
            {"add_requirements": [{"id": "no-namespace", "title": "X"}]},
        )
    with pytest.raises(TD.DiagnosisPatchRefused):
        TD.edit_diagnosis_proposal(
            ALICE, v1["id"], {"goal": {"deadline": "Friday"}}
        )
    assert len(TD.list_diagnosis_proposals(ALICE, w["tier2"]["id"])) == 1
    assert (
        TD.latest_diagnosis_proposal(ALICE, w["tier2"]["id"])["state"]
        == "pending"
    )


def test_malformed_patch_refusal_reaches_the_seat(ve_conn, gate_open):
    w = _world(with_diagnosis=True)
    out = CA.execute_capability(
        ALICE,
        "champion",
        "temporal.correct",
        {
            "project_id": w["tier2"]["id"],
            "patch": {"teleport": {}},
            "visitor_words": "Move everything to Friday.",
        },
    )
    assert out["status"] == "refused"
    assert "unknown patch operation" in out["summary_text"]
    assert len(TD.list_diagnosis_proposals(ALICE, w["tier2"]["id"])) == 1


# ---------------------------------------------------------------------------
# 6. diagnose/correct never establish
# ---------------------------------------------------------------------------


def test_diagnose_and_correct_never_establish(ve_conn, conv_store, gate_open):
    w = _world()
    tier2_id = w["tier2"]["id"]

    def decision_count() -> int:
        return len(S.list_decisions(ALICE))

    before = decision_count()
    invoke = (
        "Diagnosing.\n"
        f'[[invoke: temporal.diagnose {{"project_id": "{tier2_id}"}}]]'
    )
    replies = iter([invoke, "Diagnosis noted."])
    gen = _Scripted(lambda prompt, call: next(replies))
    svc = _svc(conv_store, gen)
    svc.turn(
        ALICE,
        "champion",
        "Diagnose the trials.",
        conversation_id="s5-6",
        context=_ctx(tier2_id),
    )
    out = CA.execute_capability(
        ALICE,
        "champion",
        "temporal.correct",
        {
            "project_id": tier2_id,
            "patch": {"goal": {"brief": "A corrected brief."}},
            "visitor_words": "The brief should say this instead.",
        },
    )
    assert out["status"] == "ok"
    # Proposal material was written; nothing else was.
    assert len(TD.list_diagnosis_proposals(ALICE, tier2_id)) == 2
    assert decision_count() == before
    assert all(
        d["decision_type"] != TD.APPROVAL for d in S.list_decisions(ALICE)
    )
    project = S.get_project(tier2_id, ALICE)
    assert project["status"] == "Draft"
    assert len(S.list_tasks(ALICE, project_id=tier2_id)) == 2
    latest = TD.latest_diagnosis_proposal(ALICE, tier2_id)
    assert latest["state"] == "pending"
    assert latest["establishment"] is None


# ---------------------------------------------------------------------------
# 7. the advertisement names the write faculties — gate open, all seats
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("arch_id", ["champion", "guardian"])
def test_advertisement_names_diagnose_and_correct_all_seats(
    ve_conn, conv_store, gate_open, arch_id
):
    w = _world()
    gen = _Scripted(lambda prompt, call: "A plain answer.")
    svc = _svc(conv_store, gen)
    svc.turn(
        ALICE,
        arch_id,
        "How does it look?",
        conversation_id=f"s5-7-{arch_id}",
        context=_ctx(w["tier2"]["id"]),
    )
    prompt = gen.prompts[0]
    assert "temporal.diagnose" in prompt
    assert "temporal.correct" in prompt
    assert "[[diagnosis-patch:" in prompt
    assert "never claim authorship" in prompt


def test_advertisement_omits_write_faculties_when_gate_closed(
    ve_conn, conv_store, gate_closed
):
    w = _world()
    gen = _Scripted(lambda prompt, call: "A plain answer.")
    svc = _svc(conv_store, gen)
    svc.turn(
        ALICE,
        "champion",
        "How does it look?",
        conversation_id="s5-7-closed",
        context=_ctx(w["tier2"]["id"]),
    )
    prompt = gen.prompts[0]
    assert "temporal.standing" in prompt  # the read faculties remain
    assert "temporal.diagnose" not in prompt
    assert "temporal.correct" not in prompt


# ---------------------------------------------------------------------------
# 8. the accumulation gate: closed means refused, and nothing persists
# ---------------------------------------------------------------------------


def test_gate_defaults_open_and_explicit_values_win(monkeypatch):
    """The flipped default (Stage 2 PR 3c, 2026-12-02): the S4
    governance precondition this gate waited on is implemented
    on main — diagnosis_proposals in ERASURE_COVERED_TABLES and
    diagnosis exported in takeout v3 — so an unset env now means
    ENABLED. Explicit values still win in both directions."""
    monkeypatch.delenv(CA.DIAGNOSIS_ACCUMULATION_ENV, raising=False)
    assert CA.diagnosis_accumulation_enabled() is True
    monkeypatch.setenv(CA.DIAGNOSIS_ACCUMULATION_ENV, "0")
    assert CA.diagnosis_accumulation_enabled() is False
    monkeypatch.setenv(CA.DIAGNOSIS_ACCUMULATION_ENV, "false")
    assert CA.diagnosis_accumulation_enabled() is False
    monkeypatch.setenv(CA.DIAGNOSIS_ACCUMULATION_ENV, "1")
    assert CA.diagnosis_accumulation_enabled() is True
    monkeypatch.setenv(CA.DIAGNOSIS_ACCUMULATION_ENV, "true")
    assert CA.diagnosis_accumulation_enabled() is True


def test_closed_gate_refuses_diagnose_and_persists_nothing(
    ve_conn, conv_store, gate_closed
):
    w = _world()
    tier2_id = w["tier2"]["id"]
    # Closed here by the fixture's explicit "0" — no longer by an
    # unset env, which defaults open since the 2026-12-02 flip
    # (pinned in test_gate_defaults_open_and_explicit_values_win).
    assert CA.diagnosis_accumulation_enabled() is False
    invoke = (
        "Diagnosing.\n"
        f'[[invoke: temporal.diagnose {{"project_id": "{tier2_id}"}}]]'
    )

    def handler(prompt: str, call: int) -> str:
        if call == 1:
            return invoke
        assert "Status: refused" in prompt
        assert "diagnosis writing is closed" in prompt
        return "I cannot record a diagnosis yet — here is my reading in prose."

    gen = _Scripted(handler)
    svc = _svc(conv_store, gen)
    result = svc.turn(
        ALICE,
        "champion",
        "Diagnose the trials.",
        conversation_id="s5-8",
        context=_ctx(tier2_id),
    )
    assert len(gen.prompts) == 2
    assert result.reply.reply == (
        "I cannot record a diagnosis yet — here is my reading in prose."
    )
    records = _records(result)
    assert len(records) == 1
    assert records[0]["capability"] == "temporal.diagnose"
    assert records[0]["status"] == "refused"
    assert "gated" in records[0]["result_summary"]
    # Nothing persisted: no proposal, no decisions.
    assert TD.list_diagnosis_proposals(ALICE, tier2_id) == []
    assert S.list_decisions(ALICE) == []


def test_closed_gate_refuses_correct_at_the_executor(ve_conn, gate_closed):
    w = _world(with_diagnosis=True)
    out = CA.execute_capability(
        ALICE,
        "champion",
        "temporal.correct",
        {
            "project_id": w["tier2"]["id"],
            "patch": {"goal": {"brief": "Changed."}},
            "visitor_words": "Change the brief.",
        },
    )
    assert out["status"] == "refused"
    assert "diagnosis writing is closed" in out["summary_text"]
    assert len(TD.list_diagnosis_proposals(ALICE, w["tier2"]["id"])) == 1

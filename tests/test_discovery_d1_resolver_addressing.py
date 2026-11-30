"""Shared Faculty of Discovery, PR-D1 — the shared deterministic
resolver + direct addressing beneath the invocation seam.

The failure this corrects (live-encounter forensic, 2026-11-29):
in an ordinary, subject-less conversation a seat could address a
temporal capability only by a record's machine id, and ids reach
seat-readable context only inside subject-gated blocks — so the
project-scoped calls were unformable, the seat fell back to the
portfolio form, and Tier 2's recorded effort (7 tasks, 25h) never
reached the conversation.

Pinned here:

  R1. standing {"project_id": "Tier 2"} resolves by unique token
      containment and returns Tier 2's own standing, recorded
      effort included; the result (and its record) carries the
      reference as given, the resolved id, and the via;
  R2. an exact id dispatches exactly as before (no reference
      fields); an exact full title resolves via "title"; the
      empty-args portfolio form is untouched;
  R3. "Tier" is ambiguous across Tier 2/3/4: a distinct
      "ambiguous" result naming the candidates, no computation;
  R4. "Validation trial" (singular) matches nothing: a not-found
      refusal whose near titles are suggestions only;
  R5. another account's project title resolves to nothing and is
      never named — the corpus is the caller's records only;
  R6. token boundaries are real: "Tier 2" never binds "Tier 20";
      token traps fail closed;
  R7. hypothetical and the gated writes (diagnose, correct)
      address by reference too; diagnose keeps its prospective
      pass-through for names not on record;
  R8. a grouped turn resolves each member through the same seam;
  R9. the advertisements carry the new placeholder and clause
      with both advertisements intact inside the preparation
      block's cap.

Conventions mirror test_capability_access: ALICE = "u1" (owner),
BOB = "u2"; the VE store is an in-memory connection; the
conversation store is a tmp file. No real provider calls.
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
from local_ai.vision_execution import temporal_diagnosis as TD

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
    """The live record's shape: ALICE's person at 25 h/week;
    "Tier 2 — Validation trials" with 7 tasks estimated
    4,4,3,3,3,3,5 = 25h; "Tier 3 — The unlock"; "Tier 4 —
    Downstream builds". BOB owns a distinctively titled project
    and a project whose title collides with ALICE's Tier 2."""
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
    bob_tier2 = ve_service.create_project(
        M.ProjectCreate(
            title="Tier 2 — Validation trials",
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
        "bob_tier2": bob_tier2,
    }


def _execute(capability: str, args: dict, seat: str = "champion") -> dict:
    return CA.execute_capability(
        ALICE, seat, capability, args, conversation_id="d1-test"
    )


# ---------------------------------------------------------------------------
# R1 — containment resolution returns the undertaking's own standing
# ---------------------------------------------------------------------------


def test_r1_resolver_unit_containment(ve_conn):
    w = _world()
    out = D.resolve_reference(ALICE, "Tier 2")
    assert out.status == "resolved"
    assert out.via == "containment"
    assert out.record_id == w["tier2"]["id"]
    assert out.title == "Tier 2 — Validation trials"


def test_r1_standing_by_reference_returns_recorded_effort(ve_conn):
    w = _world()
    out = _execute("temporal.standing", {"project_id": "Tier 2"})
    assert out["status"] == "ok"
    # Tier 2's own standing — not the portfolio's: its recorded
    # effort line, the figure the forensic found unreachable.
    assert "recorded effort: 7 task(s) estimated, 25h total" in (
        out["summary_text"]
    )
    assert "Portfolio standing" not in out["summary_text"]
    assert out["reference"] == "Tier 2"
    assert out["resolved_project_id"] == w["tier2"]["id"]
    assert out["resolution"] == "containment"


def test_r1_record_carries_the_resolution(ve_conn):
    w = _world()
    parsed = CA.parse_capability_invocations(
        'Working.\n[[invoke: temporal.standing {"project_id": "Tier 2"}]]'
    )
    inv = parsed.invocations[0]
    out = _execute("temporal.standing", {"project_id": "Tier 2"})
    record = CA.result_record(out, inv, "champion")
    assert record["status"] == "ok"
    assert record["reference"] == "Tier 2"
    assert record["resolved_project_id"] == w["tier2"]["id"]
    assert record["resolution"] == "containment"


# ---------------------------------------------------------------------------
# R2 — ids and exact titles; the portfolio form untouched
# ---------------------------------------------------------------------------


def test_r2_exact_id_dispatches_as_before(ve_conn):
    w = _world()
    out = _execute("temporal.standing", {"project_id": w["tier2"]["id"]})
    assert out["status"] == "ok"
    assert "recorded effort: 7 task(s) estimated, 25h total" in (
        out["summary_text"]
    )
    # Id addressing needs no resolution fields anywhere.
    assert "reference" not in out
    assert "resolved_project_id" not in out
    assert "resolution" not in out


def test_r2_exact_title_resolves_via_title(ve_conn):
    w = _world()
    out = D.resolve_reference(ALICE, "Tier 2 — Validation trials")
    assert out.status == "resolved"
    assert out.via == "title"
    # ALICE's own record — never BOB's colliding title.
    assert out.record_id == w["tier2"]["id"]
    assert out.record_id != w["bob_tier2"]["id"]
    seam = _execute(
        "temporal.standing", {"project_id": "Tier 2 — Validation trials"}
    )
    assert seam["status"] == "ok"
    assert seam["resolution"] == "title"
    assert seam["resolved_project_id"] == w["tier2"]["id"]


def test_r2_portfolio_form_untouched(ve_conn):
    _world()
    out = _execute("temporal.standing", {})
    assert out["status"] == "ok"
    assert "Portfolio standing" in out["summary_text"]
    assert "reference" not in out


# ---------------------------------------------------------------------------
# R3 — ambiguity is an outcome, not a binding
# ---------------------------------------------------------------------------


def test_r3_ambiguous_reference_names_candidates_and_computes_nothing(
    ve_conn,
):
    w = _world()
    out = _execute("temporal.standing", {"project_id": "Tier"})
    assert out["status"] == "ambiguous"
    for title in (
        "Tier 2 — Validation trials",
        "Tier 3 — The unlock",
        "Tier 4 — Downstream builds",
    ):
        assert title in out["summary_text"]
    assert "Ask the visitor which" in out["summary_text"]
    # No computation ran: the detail carries the resolution
    # outcome only — no standing figures of any kind.
    assert "recorded effort" not in out["summary_text"]
    assert set(out["detail"]) == {"resolution", "reference", "candidates"}
    candidate_ids = {c["id"] for c in out["candidates"]}
    assert candidate_ids == {
        w["tier2"]["id"],
        w["tier3"]["id"],
        w["tier4"]["id"],
    }
    record = CA.result_record(
        out,
        CA.parse_capability_invocations(
            'W.\n[[invoke: temporal.standing {"project_id": "Tier"}]]'
        ).invocations[0],
        "champion",
    )
    assert record["status"] == "ambiguous"
    assert record["reference"] == "Tier"
    assert {c["id"] for c in record["candidates"]} == candidate_ids


def test_r3_duplicate_normalized_titles_are_ambiguous(ve_conn):
    ve_service.create_project(
        M.ProjectCreate(title="Harbor Lights", status="Draft"), ALICE
    )
    ve_service.create_project(
        M.ProjectCreate(title="HARBOR  LIGHTS!", status="Draft"), ALICE
    )
    out = D.resolve_reference(ALICE, "harbor lights")
    assert out.status == "ambiguous"
    assert len(out.candidates) == 2


# ---------------------------------------------------------------------------
# R4 — not found, with suggestions marked as suggestions
# ---------------------------------------------------------------------------


def test_r4_not_found_with_suggestions_only(ve_conn):
    w = _world()
    out = _execute("temporal.standing", {"project_id": "Validation trial"})
    assert out["status"] == "refused"
    assert out["resolution"] == "not_found"
    assert out["reference"] == "Validation trial"
    assert "the search found no undertaking matching 'Validation trial'" in (
        out["summary_text"]
    )
    # The near title is offered as a question, never bound.
    assert "Tier 2 — Validation trials" in out["summary_text"]
    assert "ask the visitor whether one of these is meant" in (
        out["summary_text"]
    )
    suggestion_ids = {s["id"] for s in out["suggestions"]}
    assert w["tier2"]["id"] in suggestion_ids
    assert "resolved_project_id" not in out


# ---------------------------------------------------------------------------
# R5 — ownership: the corpus is the caller's records only
# ---------------------------------------------------------------------------


def test_r5_other_accounts_records_never_resolve_or_leak(ve_conn):
    w = _world()
    out = D.resolve_reference(ALICE, "Zebra Horizon")
    assert out.status == "not_found"
    assert all("Zebra" not in s["title"] for s in out.suggestions)
    assert all("Zebra" not in c["title"] for c in out.candidates)
    seam = _execute("temporal.standing", {"project_id": "Zebra Horizon"})
    assert seam["status"] == "refused"
    assert seam["resolution"] == "not_found"
    # The summary may echo the reference the visitor themselves
    # supplied ("the search found no undertaking matching 'Zebra
    # Horizon'") — and nothing else: BOB's title is never offered
    # back as a candidate or a near title.
    assert seam["summary_text"].count("Zebra") == 1
    assert all("Zebra" not in s["title"] for s in seam["suggestions"])
    # The same title resolves fine for its owner — the boundary
    # is the corpus, not the title.
    own = D.resolve_reference(BOB, "Zebra Horizon")
    assert own.status == "resolved"
    assert own.record_id == w["zebra"]["id"]


# ---------------------------------------------------------------------------
# R6 — token boundaries are real
# ---------------------------------------------------------------------------


def test_r6_token_boundaries(ve_conn):
    w = _world()
    ve_service.create_project(
        M.ProjectCreate(
            title="Tier 20 — Later",
            status="Draft",
            owner_id=w["person"]["id"],
        ),
        ALICE,
    )
    out = D.resolve_reference(ALICE, "Tier 2")
    assert out.status == "resolved"
    assert out.record_id == w["tier2"]["id"]
    seam = _execute("temporal.standing", {"project_id": "Tier 2"})
    assert seam["status"] == "ok"
    assert seam["resolved_project_id"] == w["tier2"]["id"]
    # Token traps fail closed: "0" is a token of nothing on record.
    trap = D.resolve_reference(ALICE, "Tier 2 0")
    assert trap.status == "not_found"
    trap_seam = _execute("temporal.standing", {"project_id": "Tier 2 0"})
    assert trap_seam["status"] == "refused"
    assert "resolved_project_id" not in trap_seam


# ---------------------------------------------------------------------------
# R7 — hypothetical + the gated writes address by reference
# ---------------------------------------------------------------------------


def test_r7_hypothetical_by_reference_computes_against_tier2(ve_conn):
    w = _world()
    out = _execute(
        "temporal.hypothetical",
        {
            "project_id": "Tier 2",
            "deltas": {"capacity_hours_per_week": 15},
        },
    )
    assert out["status"] == "ok"
    assert out["resolved_project_id"] == w["tier2"]["id"]
    assert out["resolution"] == "containment"
    # The tighter-week shape: the computation ran over Tier 2's
    # transient assembly against the stated 15 h/week.
    assert out["detail"]["source"] == "transient_assembly"
    assert "15 h/week" in out["summary_text"]


def test_r7_diagnose_and_correct_by_reference(ve_conn, gate_open):
    w = _world()
    tier2_id = w["tier2"]["id"]
    diag = _execute("temporal.diagnose", {"project_id": "Tier 2"}, seat="mentor")
    assert diag["status"] == "ok"
    assert diag["resolved_project_id"] == tier2_id
    proposals = TD.list_diagnosis_proposals(ALICE, tier2_id)
    assert len(proposals) == 1
    words = "No — the trials validate in two sites, not one."
    corr = CA.execute_capability(
        ALICE,
        "mentor",
        "temporal.correct",
        {
            "project_id": "Tier 2",
            "patch": {"goal": {"brief": "Validate in two sites."}},
            "visitor_words": words,
        },
        conversation_id="d1-r7",
    )
    assert corr["status"] == "ok"
    assert corr["resolved_project_id"] == tier2_id
    latest = TD.latest_diagnosis_proposal(ALICE, tier2_id)
    assert latest["version"] == 2
    assert latest["diagnosis"]["authorship"]["kind"] == "visitor_corrected"


def test_r7_diagnose_prospective_passthrough(ve_conn, gate_open):
    _world()
    # A name not on record passes through to diagnose unchanged:
    # with a title, the prospective path authors a scaffold for
    # the new undertaking, and the result notes the not-found
    # resolution outcome.
    out = _execute(
        "temporal.diagnose",
        {
            "project_id": "Harbor Expansion",
            "title": "Harbor Expansion",
            "goal_text": "Widen the harbor program.",
        },
        seat="mentor",
    )
    assert out["status"] == "ok"
    assert out["reference"] == "Harbor Expansion"
    assert out["resolution"] == "not_found"
    # Without a title, diagnose's own existence refusal answers.
    refused = _execute(
        "temporal.diagnose", {"project_id": "Harbor Expansion"}, seat="mentor"
    )
    assert refused["status"] == "refused"
    assert "name it with a 'title'" in refused["summary_text"]


# ---------------------------------------------------------------------------
# R8 — grouped members resolve through the same seam
# ---------------------------------------------------------------------------


class _Scripted:
    def __init__(self, handler):
        self.handler = handler
        self.prompts: list[str] = []

    def __call__(self, prompt: str, **kwargs) -> str:
        self.prompts.append(prompt)
        return self.handler(prompt, len(self.prompts))


def test_r8_grouped_turn_resolves_each_member(ve_conn, conv_store):
    w = _world()
    first = (
        "Pulling both.\n"
        '[[invoke: temporal.standing {"project_id": "Tier 2"}]]\n'
        '[[invoke: temporal.hypothetical {"project_id": "Tier 4", '
        '"deltas": {"capacity_hours_per_week": 15}}]]'
    )

    def handler(prompt: str, call: int) -> str:
        if call == 1:
            return first
        assert "[Result 1 of 2 — temporal.standing]" in prompt
        assert "[Result 2 of 2 — temporal.hypothetical]" in prompt
        return "Both are in my answer."

    gen = _Scripted(handler)
    svc = ConversationService(conv_store, generate_fn=gen)
    result = svc.turn(
        ALICE,
        "champion",
        "Where does Tier 2 stand, and what if Tier 4 had a tighter week?",
        conversation_id="d1-r8",
        context={"sheet_type": "campaign_board"},
    )
    # One combined follow-up for the group, as before.
    assert len(gen.prompts) == 2
    records = (result.assistant_message.get("context") or {}).get(
        "capability_invocations"
    ) or []
    assert len(records) == 2
    by_capability = {r["capability"]: r for r in records}
    standing = by_capability["temporal.standing"]
    assert standing["status"] == "ok"
    assert standing["reference"] == "Tier 2"
    assert standing["resolved_project_id"] == w["tier2"]["id"]
    assert standing["resolution"] == "containment"
    hypothetical = by_capability["temporal.hypothetical"]
    assert hypothetical["status"] == "ok"
    assert hypothetical["reference"] == "Tier 4"
    assert hypothetical["resolved_project_id"] == w["tier4"]["id"]
    assert hypothetical["group"]["size"] == 2


# ---------------------------------------------------------------------------
# R9 — the advertisements: new placeholder + clause, both intact
# ---------------------------------------------------------------------------


def test_r9_advertisements_carry_direct_addressing(ve_conn):
    read_ad = CA.CAPABILITY_ADVERTISEMENT
    assert '[[invoke: temporal.standing {"project_id": "<id or name>"}]]' in read_ad
    assert '"project_id": "<id or name>"' in read_ad
    assert "its name as the visitor calls it" in read_ad
    assert "an ambiguous name returns its candidates" in read_ad
    write_ad = CA.DIAGNOSIS_WRITE_ADVERTISEMENT
    assert 'temporal.diagnose {"project_id": "<id or name>"' in write_ad
    assert 'temporal.correct {"project_id": "<id or name>"' in write_ad


def test_r9_both_advertisements_intact_in_the_preparation_block(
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
    # The cap did not cut: no truncation note, and BOTH
    # advertisements survive whole — the read advertisement's
    # tail and the write advertisement's tail (it rides last).
    assert "[…truncated]" not in block
    assert "never as a schedule, a finish, or a verdict" in block
    assert "establishment is the visitor's act" in block
    assert "<id or name>" in block

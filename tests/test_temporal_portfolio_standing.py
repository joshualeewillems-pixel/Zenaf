"""Remediation F1 — conversational all-project standing.

The S7 battery's carried-forward obligation (all-project
read-only computation) found the gap on the production path:
``temporal.standing`` refused without a project_id, and the
capability advertisement rendered only in project-subject
contexts, so a portfolio-level question ("how does everything
I'm working on stand, time-wise?") could invoke no computation
at all. F1 wires the SAME fold the ``/temporal/standing``
endpoint already serves into the existing capability — no new
capability name, no new computation:

  1. ``temporal.standing`` with no project_id returns the
     portfolio form: per-project span standing from the fold,
     plus the capacity headline from the ONE persons summary
     (``temporal_standing.persons_capacity_summary``) the
     endpoint also serves — figures equal by construction,
     deficit preserved unclamped;
  2. the advertisement gains the portfolio clause and renders
     in a subject-less interface context (an interface sheet
     with no selection), where portfolio questions are asked;
  3. the project-scoped path is untouched.

Conventions mirror test_capability_access: ALICE = "u1" (owner);
the VE store is an in-memory connection; the conversation store
is a tmp file. No real provider calls.
"""

from __future__ import annotations

import sqlite3
from datetime import date, timedelta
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


def _span(standing: str, role: str, start: str, end: str) -> dict:
    return {
        "start": start,
        "end": end,
        "origin": "visitor-recorded",
        "standing": standing,
        "role": role,
        "effort": {"kind": "exact", "hours": 6.0},
        "basis": ["recorded in the plan"],
        "method": "visitor recording",
    }


def _world(capacity: float = 10.0, allocation_hours: float = 14.0) -> dict:
    """One person (capacity 10 h/week, 14 h established in the
    current week — over-allocated on purpose) and two projects
    carrying spans of different standings."""
    person = ve_service.create_person(M.PersonCreate(name="Sam Reyes"), ALICE)
    S.upsert_capacity_profile(
        M.CapacityProfileUpsert(
            person_id=person["id"], weekly_capacity_hours=capacity
        ),
        ALICE,
    )
    alpha = ve_service.create_project(
        M.ProjectCreate(
            title="Alpha build", status="Active", owner_id=person["id"]
        ),
        ALICE,
    )
    beta = ve_service.create_project(
        M.ProjectCreate(
            title="Beta trials", status="Draft", owner_id=person["id"]
        ),
        ALICE,
    )
    T.record_span(
        ALICE, alpha["id"],
        _span("established commitment", "deadline", "2026-11-02", "2026-12-01"),
    )
    T.record_span(
        ALICE, alpha["id"],
        _span("derived forecast", "window", "2026-11-02", "2027-01-15"),
    )
    T.record_span(
        ALICE, beta["id"],
        _span("provisional", "milestone", "2026-11-20", "2026-12-20"),
    )
    monday = (date.today() - timedelta(days=date.today().weekday())).isoformat()
    T.record_allocation(
        ALICE, person["id"], monday, allocation_hours, project_id=alpha["id"]
    )
    return {"person": person, "alpha": alpha, "beta": beta}


def _fold_grouping(fold: dict, project_id: str) -> dict[str, int]:
    by_standing: dict[str, int] = {}
    for span in fold["projects"][project_id]["spans"]:
        by_standing[str(span["standing"])] = (
            by_standing.get(str(span["standing"]), 0) + 1
        )
    return by_standing


# ---------------------------------------------------------------------------
# 1. the portfolio invocation: coverage + figures from the fold
# ---------------------------------------------------------------------------


def test_portfolio_invocation_covers_the_seeded_fold(ve_conn):
    w = _world()
    out = CA.execute_capability(ALICE, "champion", "temporal.standing", {})
    assert out["status"] == "ok"
    detail = out["detail"]
    assert detail["source"] == "standing_fold_portfolio"
    fold = T.derive_temporal_standing(ALICE)
    assert detail["project_count"] == len(fold["projects"]) == 2
    by_id = {p["project_id"]: p for p in detail["projects"]}
    for project in (w["alpha"], w["beta"]):
        entry = by_id[project["id"]]
        assert entry["title"] == project["title"]
        assert entry["span_count"] == len(fold["projects"][project["id"]]["spans"])
        assert entry["spans_by_standing"] == _fold_grouping(fold, project["id"])
    assert by_id[w["alpha"]["id"]]["spans_by_standing"] == {
        "established commitment": 1,
        "derived forecast": 1,
    }
    assert by_id[w["beta"]["id"]]["spans_by_standing"] == {"provisional": 1}
    # The basis carries the fold stamp, exactly as the
    # project-scoped fold path stamps it.
    assert out["basis"] == {
        "fold_seq": fold["fold_seq"],
        "kernel_version": None,
    }
    assert "Alpha build" in out["summary_text"]
    assert "Beta trials" in out["summary_text"]
    assert "not a computed arrangement" in out["summary_text"]


def test_portfolio_capacity_headline_matches_the_fold_unclamped(ve_conn):
    w = _world()
    out = CA.execute_capability(ALICE, "mentor", "temporal.standing", {})
    assert out["status"] == "ok"
    fold = T.derive_temporal_standing(ALICE)
    # The persons block IS the shared summary the endpoint
    # serves — equal by construction, asserted exactly.
    assert out["detail"]["persons"] == T.persons_capacity_summary(ALICE, fold)
    entry = out["detail"]["persons"][w["person"]["id"]]
    assert entry["capacity_hours"] == 10.0
    assert entry["reserved_hours_current_week"] == 14.0
    # S1's rule: the deficit is preserved, never clamped — the
    # free figure goes negative AND the deficit is named.
    assert entry["free_hours_current_week"] == -4.0
    assert entry["deficit_hours_current_week"] == 4.0
    assert "over-allocated by 4" in out["summary_text"]
    assert "Sam Reyes" in out["summary_text"]


def test_portfolio_empty_record_is_ok_and_honest(ve_conn):
    out = CA.execute_capability("u-empty", "mentor", "temporal.standing", {})
    assert out["status"] == "ok"
    assert out["detail"]["project_count"] == 0
    assert out["detail"]["projects"] == []
    assert out["detail"]["persons"] == {}
    assert "nothing is recorded yet" in out["summary_text"]


# ---------------------------------------------------------------------------
# 2. the advertisement: portfolio clause + subject-less rendering
# ---------------------------------------------------------------------------


def test_advertisement_offers_the_portfolio_form():
    text = CA.CAPABILITY_ADVERTISEMENT
    assert "[[invoke: temporal.standing {}]]" in text
    # Honest about what the portfolio form IS: the fold's
    # recorded standing, not a kernel arrangement.
    assert "not a computed arrangement" in text
    assert "recorded standing" in text


def test_subjectless_interface_context_renders_the_advertisement(
    ve_conn, conv_store
):
    _world()
    block = CP.build_context_preparation(
        ALICE, {"sheet_type": "bench"}, conversation_store=conv_store
    )
    assert block is not None
    assert "[[invoke: temporal.standing {}]]" in block
    assert '[[invoke: temporal.standing {"project_id": "<id or name>"}]]' in block
    # A non-interface sheet with no selection still prepares
    # nothing, and a selection that does not resolve keeps its
    # silence.
    assert (
        CP.build_context_preparation(
            ALICE, {"sheet_type": "today"}, conversation_store=conv_store
        )
        is None
    )
    assert (
        CP.build_context_preparation(
            ALICE,
            {
                "sheet_type": "bench",
                "entity_type": "task",
                "entity_id": "missing",
            },
            conversation_store=conv_store,
        )
        is None
    )


class _Scripted:
    """An injectable generate_fn (mirrors test_capability_access):
    replies are produced by a handler(prompt, call_number); every
    prompt is recorded."""

    def __init__(self, handler):
        self.handler = handler
        self.prompts: list[str] = []

    def __call__(self, prompt: str, **kwargs) -> str:
        self.prompts.append(prompt)
        return self.handler(prompt, len(self.prompts))


def test_subjectless_turn_reaches_the_portfolio_invocation(
    ve_conn, conv_store
):
    """The conversational gap itself, closed end to end: in a
    subject-less interface conversation the seat SEES the
    portfolio clause, invokes it, and the stored reply is the
    follow-up carrying the computed portfolio standing."""
    _world()
    fold = T.derive_temporal_standing(ALICE)

    def handler(prompt: str, call: int) -> str:
        if call == 1:
            return (
                "Let me look at the whole portfolio.\n"
                "[[invoke: temporal.standing {}]]"
            )
        assert "Computed capability result" in prompt
        assert "Portfolio standing" in prompt
        return "Across everything: two undertakings stand on record."

    gen = _Scripted(handler)
    svc = ConversationService(conv_store, generate_fn=gen)
    result = svc.turn(
        ALICE,
        "conductor",
        "How does everything I'm working on stand, time-wise?",
        conversation_id="f1-portfolio",
        context={"sheet_type": "aria_atelier"},
    )
    # The first prompt carried the advertisement — portfolio
    # clause included — with no subject selected.
    assert "[[invoke: temporal.standing {}]]" in gen.prompts[0]
    assert len(gen.prompts) == 2
    assert result.reply.reply == (
        "Across everything: two undertakings stand on record."
    )
    stored = conv_store.history(ALICE, "f1-portfolio")
    assert "[[invoke:" not in stored[-1]["body"]
    records = (result.assistant_message.get("context") or {}).get(
        "capability_invocations"
    ) or []
    assert len(records) == 1
    assert records[0]["capability"] == "temporal.standing"
    assert records[0]["status"] == "ok"
    assert records[0]["basis"]["fold_seq"] == fold["fold_seq"]


# ---------------------------------------------------------------------------
# 3. the project-scoped path is untouched
# ---------------------------------------------------------------------------


def test_project_scoped_standing_path_untouched(ve_conn):
    w = _world()
    # No diagnosis recorded for Beta: the fold-spans source,
    # exactly as before F1.
    out = CA.execute_capability(
        ALICE, "mentor", "temporal.standing", {"project_id": w["beta"]["id"]}
    )
    assert out["status"] == "ok"
    assert out["detail"]["source"] == "standing_fold"
    assert out["detail"]["span_count"] == 1
    # A recorded diagnosis still leads with the proposal source.
    ve_service.create_task(
        M.TaskCreate(
            title="Design the trials",
            project_id=w["beta"]["id"],
            estimated_hours=10,
            completion_criteria="trial plan recorded",
        ),
        ALICE,
    )
    TD.assemble_diagnosis(ALICE, w["beta"]["id"])
    out = CA.execute_capability(
        ALICE, "mentor", "temporal.standing", {"project_id": w["beta"]["id"]}
    )
    assert out["status"] == "ok"
    assert out["detail"]["source"] == "diagnosis_proposal"

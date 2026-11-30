"""Founder-authorized surface corrections (2026-11-29) — three
corrections to the temporal/discovery capability surfaces,
completing already-authorized work. No correction is tuned to
any conversational prompt: each is a general wording /
composition rule, pinned here at the seam.

  C-1. Portfolio gloss. ``temporal.portfolio`` under-elected
      against recorded standing across whole-portfolio samples
      (one election in three). The two advertisement glosses
      now mirror each other on the deciding distinction —
      portfolio COMPUTES all undertakings' arrangement
      together; standing READS recorded standing — and the
      assembled preparation block keeps real headroom under
      PREPARATION_CHAR_CAP (the sharper gloss was paid for by
      tightening the standing gloss's redundancy, never by
      letting pinned content truncate).

  C-2. Candidate presentation + the epistemic rule. Ambiguous
      candidates and not-found suggestions reach the seat in
      one presentable, candidate-offering form shared by the
      seam and records.discover — titles the seat can put to
      the visitor, marked as unbound suggestions, never
      silently bound. And a search outcome is reported as the
      SEARCH's outcome: the text says the search found no
      match and carries the clause that a failed search does
      not show the thing does not exist — it never asserts
      nonexistence.

  C-3. Capacity visibility. A single undertaking's fold
      standing carried no capacity context (capacity lived
      only on portfolio surfaces). It now carries the recorded
      capacity line — the figure, whose it is, labelled
      recorded — when a capacity profile exists for the
      capacity person (resolved as the assembler resolves
      them: the project's owner, else the account's single
      person), and no line when none does. The diagnosis path
      is untouched: its standing already carries the capacity
      its computation ran against, from its frozen basis.

Conventions mirror test_discovery_d5: ALICE = "u1"; the VE
store is an in-memory connection; the conversation store is a
tmp file. No real provider calls.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from local_ai.conversation import capability_access as CA
from local_ai.conversation import context_preparation as CP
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
    """ALICE's person "Sam Reyes" at 25 h/week; "Validation
    trials" (7 tasks, 25h, owned); a consolidation pair (an
    ambiguous fragment between them); "Downstream builds"."""
    person = ve_service.create_person(M.PersonCreate(name="Sam Reyes"), ALICE)
    S.upsert_capacity_profile(
        M.CapacityProfileUpsert(
            person_id=person["id"], weekly_capacity_hours=25
        ),
        ALICE,
    )
    trials = ve_service.create_project(
        M.ProjectCreate(
            title="Validation trials",
            status="Draft",
            owner_id=person["id"],
        ),
        ALICE,
    )
    for i, hours in enumerate([4, 4, 3, 3, 3, 3, 5]):
        ve_service.create_task(
            M.TaskCreate(
                title=f"Validation task {i + 1}",
                project_id=trials["id"],
                estimated_hours=hours,
            ),
            ALICE,
        )
    chat = ve_service.create_project(
        M.ProjectCreate(
            title="Chat consolidation",
            status="Draft",
            owner_id=person["id"],
        ),
        ALICE,
    )
    signal = ve_service.create_project(
        M.ProjectCreate(
            title="Signal consolidation",
            status="Draft",
            owner_id=person["id"],
        ),
        ALICE,
    )
    downstream = ve_service.create_project(
        M.ProjectCreate(
            title="Downstream builds",
            status="Draft",
            owner_id=person["id"],
        ),
        ALICE,
    )
    return {
        "person": person,
        "trials": trials,
        "chat": chat,
        "signal": signal,
        "downstream": downstream,
    }


def _execute(capability: str, args: dict, user: str = ALICE) -> dict:
    return CA.execute_capability(user, "champion", capability, args)


# ---------------------------------------------------------------------------
# C-1 — the gloss distinction, and the preparation bound with margin
# ---------------------------------------------------------------------------


def test_c1_glosses_mirror_the_compute_record_distinction():
    ad = CA.CAPABILITY_ADVERTISEMENT
    # Portfolio: a computation over all undertakings, together.
    assert "[[invoke: temporal.portfolio {}]]" in ad
    assert "computes ALL undertakings' arrangement together" in ad
    assert "computed, not recorded standing" in ad
    # Standing: recorded, not computed — the mirror image.
    assert "[[invoke: temporal.standing {}]]" in ad
    assert "recorded, not computed" in ad
    assert "never as a schedule, a finish, or a verdict" in ad
    # The under-electing gloss is gone.
    assert "the whole portfolio's computed baseline arrangement" not in ad
    assert "the fold's recorded standing, not a computed arrangement" not in ad


def test_c1_preparation_block_fits_with_margin(
    ve_conn, conv_store, gate_open
):
    w = _world()
    block = CP.build_context_preparation(
        ALICE,
        {
            "sheet_type": "bench",
            "entity_type": "project",
            "entity_id": w["trials"]["id"],
        },
        conversation_store=conv_store,
    )
    assert block is not None
    assert "[…truncated]" not in block
    # The bound, with the margin this correction was required
    # to preserve: the assembled block (both advertisements,
    # gate open) leaves at least 40 characters of headroom —
    # measured 3945/4000 in this fixture shape at build time.
    assert len(block) <= CP.PREPARATION_CHAR_CAP - 40, len(block)
    assert "computes ALL undertakings' arrangement together" in block
    assert "establishment is the visitor's act" in block
    subjectless = CP._subjectless_preparation()
    assert subjectless is not None
    assert len(subjectless) <= CP.PREPARATION_CHAR_CAP
    assert "[…truncated]" not in subjectless
    assert "computes ALL undertakings' arrangement together" in subjectless


# ---------------------------------------------------------------------------
# C-2 — candidate presentation and the not-existence rule
# ---------------------------------------------------------------------------


def test_c2_ambiguous_candidates_reach_the_seat_as_candidates(ve_conn):
    _world()
    out = _execute("temporal.standing", {"project_id": "Consolidation"})
    assert out["status"] == "ambiguous"
    summary = out["summary_text"]
    assert "matches more than one undertaking — candidates:" in summary
    assert "'Chat consolidation'" in summary
    assert "'Signal consolidation'" in summary
    assert "Ask the visitor which candidate they mean" in summary
    # What the seat actually receives (the follow-up result
    # block) carries the same offerable titles.
    block = CA.result_block(out)
    assert "'Chat consolidation'" in block
    assert "'Signal consolidation'" in block
    # Nothing was bound.
    assert "resolved_project_id" not in out


def test_c2_not_found_is_a_search_outcome_with_offerable_suggestions(
    ve_conn,
):
    w = _world()
    out = _execute("temporal.standing", {"project_id": "Validation trial"})
    assert out["status"] == "refused"
    assert out["resolution"] == "not_found"
    summary = out["summary_text"]
    # The search is the subject of the sentence — never the
    # record's contents, never existence.
    assert "the search found no undertaking matching 'Validation trial'" in (
        summary
    )
    assert "is on record" not in summary
    assert CA._NO_MATCH_CLAUSE in summary
    assert "does not show that the thing does not exist" in summary
    # The suggestions the resolver produced reach the seat as
    # candidates it can offer — marked, unbound.
    assert out["suggestions"]
    assert "Suggestions — not matched, offered as candidates" in summary
    assert "'Validation trials'" in summary
    assert "ask the visitor whether one of these is meant" in summary
    assert "a suggestion is not a match and is never bound" in summary
    assert "resolved_project_id" not in out
    assert w["trials"]["id"] in {s["id"] for s in out["suggestions"]}


def test_c2_not_found_without_suggestions_asserts_no_nonexistence(ve_conn):
    _world()
    out = _execute("temporal.standing", {"project_id": "zqx jkv"})
    assert out["status"] == "refused"
    assert out["resolution"] == "not_found"
    assert out["suggestions"] == []
    summary = out["summary_text"]
    assert "the search found no undertaking matching 'zqx jkv'" in summary
    assert "Suggestions" not in summary
    # The only nonexistence-shaped words in the text are the
    # epistemic clause's own — the denial of the inference,
    # never the assertion.
    assert summary.count("does not exist") == 1
    assert "does not show that the thing does not exist" in summary


def test_c2_discover_no_match_speaks_the_same_words(ve_conn):
    _world()
    out = _execute("records.discover", {"query": "Validation trial"})
    assert out["status"] == "ok"
    assert out["detail"]["matches"] == []
    summary = out["summary_text"]
    assert "the search found no project records matching" in summary
    assert "'Validation trial'" in summary
    assert "are on record" not in summary
    assert CA._NO_MATCH_CLAUSE in summary
    # The same candidate-offering suffix as the seam's.
    assert "Suggestions — not matched, offered as candidates" in summary
    assert "'Validation trials'" in summary
    assert "a suggestion is not a match and is never bound" in summary
    bare = _execute("records.discover", {"query": "zqx jkv"})
    assert "the search found no project records matching" in (
        bare["summary_text"]
    )
    assert "Suggestions" not in bare["summary_text"]
    assert bare["summary_text"].count("does not exist") == 1


# ---------------------------------------------------------------------------
# C-3 — recorded capacity on targeted (fold-path) standing
# ---------------------------------------------------------------------------


def test_c3_fold_standing_carries_the_recorded_capacity_line(ve_conn):
    w = _world()
    out = _execute(
        "temporal.standing", {"project_id": w["trials"]["id"]}
    )
    assert out["status"] == "ok"
    assert out["detail"]["source"] == "standing_fold"
    # The portfolio surface's own form: the figure, whose it
    # is, labelled recorded.
    assert "Capacity — Sam Reyes: 25 h/week recorded" in (
        out["summary_text"]
    )
    assert out["detail"]["recorded_capacity"] == {
        "person_id": w["person"]["id"],
        "person_name": "Sam Reyes",
        "hours_per_week": 25.0,
    }


def test_c3_no_profile_no_capacity_line(ve_conn):
    person = ve_service.create_person(M.PersonCreate(name="No Profile"), BOB)
    project = ve_service.create_project(
        M.ProjectCreate(
            title="Quiet work", status="Draft", owner_id=person["id"]
        ),
        BOB,
    )
    out = _execute(
        "temporal.standing", {"project_id": project["id"]}, user=BOB
    )
    assert out["status"] == "ok"
    assert out["detail"]["source"] == "standing_fold"
    assert "Capacity —" not in out["summary_text"]
    assert "recorded_capacity" not in out["detail"]


def test_c3_ownerless_project_resolves_the_single_person(ve_conn):
    w = _world()
    ownerless = ve_service.create_project(
        M.ProjectCreate(title="Ownerless work", status="Draft"), ALICE
    )
    out = _execute(
        "temporal.standing", {"project_id": ownerless["id"]}
    )
    assert out["status"] == "ok"
    # The assembler's own resolution (owner, else the account's
    # single person) — the same figure the computation uses.
    assert "Capacity — Sam Reyes: 25 h/week recorded" in (
        out["summary_text"]
    )
    assert out["detail"]["recorded_capacity"]["person_id"] == (
        w["person"]["id"]
    )


def test_c3_diagnosis_path_untouched_by_the_fold_line(ve_conn):
    w = _world()
    TD.assemble_diagnosis(ALICE, w["trials"]["id"])
    out = _execute(
        "temporal.standing", {"project_id": w["trials"]["id"]}
    )
    assert out["status"] == "ok"
    assert out["detail"]["source"] == "diagnosis_proposal"
    # The correction's scope boundary: the fold path's recorded
    # capacity line does NOT ride the diagnosis path. That path
    # already carries its own capacity context — the figure its
    # stored arrangement was computed against, read from its
    # frozen basis when the basis carries one (the
    # _capacity_from_basis discipline) — and this correction
    # neither adds to nor alters it.
    assert "Capacity —" not in out["summary_text"]
    assert "recorded_capacity" not in out["detail"]

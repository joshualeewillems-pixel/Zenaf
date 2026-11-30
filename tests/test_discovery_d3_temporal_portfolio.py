"""Shared Faculty of Discovery, PR-D3 — the ``temporal.portfolio``
capability and honest omission accounting in portfolio standing.

The audit (zenaf-shared-discovery-audit-2026-11-29, sections B/C
and step D4) found the kernel's target-less baseline arrangement
unreachable from conversation: the only portfolio-shaped surface
was ``temporal.standing {}`` — recorded standing, spans only, no
computation. PR-D3 exposes the computation as a DISTINCT
capability and makes the standing summary account for what its
bound leaves out.

Gates:

- P1: the portfolio's per-project finishes EQUAL a direct
  ``compute_arrangement(target=None)`` run over the same
  assembled world; the summary carries the baseline label, the
  capacity figure, the included count, and the lower-bound basis.
- P2: a project with unestimated tasks is presented incomplete,
  its unresolved tasks named in the detail; no finish figure is
  attached to it anywhere in the summary.
- P3: a project outside the committed set (the assembler's own
  inclusion rule) is absent from the finishes; the excluded
  count/status appears in the assumptions.
- P4: >12 projects — the named set leads with incomplete
  projects, then the latest finishes; the omission count is
  true; the detail is complete for all.
- P5: standing ``{}`` over a 30-project fixture ends with the
  explicit omission line and the true count; over a 3-project
  fixture there is no omission line.
- P6: read-only (VE counts + fold_seq unchanged); two-user
  isolation; a grouped reply (portfolio + standing by reference)
  executes both within the grouping bounds.
- P7: the advertisement carries the portfolio capability and the
  preparation blocks stay within the 4000 bound, untruncated.
"""

from __future__ import annotations

import json
import sqlite3

import pytest

from local_ai.conversation import capability_access as CA
from local_ai.conversation import context_preparation as CP
from local_ai.conversation.service import ConversationService
from local_ai.conversation.store import ConversationStore
from local_ai.vision_execution import models as M
from local_ai.vision_execution import service as ve_service
from local_ai.vision_execution import storage as S
from local_ai.vision_execution import temporal_diagnosis as TD
from local_ai.vision_execution import temporal_kernel as K
from local_ai.vision_execution import temporal_standing as TS

ALICE = "u1"
BOB = "u2"


@pytest.fixture()
def ve_conn(monkeypatch):
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    conn.row_factory = sqlite3.Row
    S.init_db(conn)
    monkeypatch.setattr(S, "get_connection", lambda: conn)
    return conn


@pytest.fixture()
def conv_store(tmp_path):
    store = ConversationStore(db_path=tmp_path / "conv.db")
    yield store
    store.close()


@pytest.fixture()
def gate_open(monkeypatch):
    monkeypatch.setenv(CA.DIAGNOSIS_ACCUMULATION_ENV, "1")


def _person(user: str, name: str, hours: float = 25):
    person = ve_service.create_person(M.PersonCreate(name=name), user)
    S.upsert_capacity_profile(
        M.CapacityProfileUpsert(
            person_id=person["id"], weekly_capacity_hours=hours
        ),
        user,
    )
    return person


def _project(user: str, title: str, status: str, owner_id: str | None):
    return ve_service.create_project(
        M.ProjectCreate(title=title, status=status, owner_id=owner_id),
        user,
    )


def _task(user: str, project_id: str, title: str, hours=None):
    return ve_service.create_task(
        M.TaskCreate(
            title=title,
            project_id=project_id,
            estimated_hours=hours,
            completion_criteria="recorded",
        ),
        user,
    )


def _world():
    """ALICE: capacity person 25 h/week; Tier 2 (Active, 7 tasks /
    25h), Tier 3 (Ready, 1 task / 10h), Tier 4 (Active, one 50h
    task + one unestimated), a Draft project outside the committed
    set. BOB: his own person, capacity, and Active project."""
    person = _person(ALICE, "Sam Reyes")
    tier2 = _project(ALICE, "Tier 2 — Validation trials", "Active", person["id"])
    for i, h in enumerate([4, 4, 3, 3, 3, 3, 5]):
        _task(ALICE, tier2["id"], f"Validation task {i + 1}", h)
    tier3 = _project(ALICE, "Tier 3 — The unlock", "Ready", person["id"])
    _task(ALICE, tier3["id"], "Unlock task", 10)
    tier4 = _project(ALICE, "Tier 4 — Downstream builds", "Active", person["id"])
    _task(ALICE, tier4["id"], "Build task", 50)
    _task(ALICE, tier4["id"], "Mystery task", None)
    draft = _project(ALICE, "Parked idea", "Draft", person["id"])

    bob_person = _person(BOB, "Bob Other")
    bob_project = _project(BOB, "Bob's venture", "Active", bob_person["id"])
    _task(BOB, bob_project["id"], "Bob task", 8)
    return {
        "person": person,
        "tier2": tier2,
        "tier3": tier3,
        "tier4": tier4,
        "draft": draft,
        "bob_project": bob_project,
    }


def _portfolio(user: str = ALICE) -> dict:
    return CA.execute_capability(user, "conductor", "temporal.portfolio", {})


# ---------------------------------------------------------------------------
# P1 — finishes equal the direct target-less kernel run
# ---------------------------------------------------------------------------


def test_p1_finishes_equal_direct_baseline_run(ve_conn):
    w = _world()
    out = _portfolio()
    assert out["status"] == "ok", out["summary_text"]

    world = TD.assemble_portfolio_world(ALICE)
    kwargs = dict(world["kernel_kwargs"])
    kwargs["target_project_id"] = None
    direct = K.compute_arrangement(
        start_week=out["detail"]["start_week"],
        horizon_weeks=out["detail"]["horizon_weeks"],
        **kwargs,
    )
    assert direct["status"] == "ok"
    finishes = direct["baseline"]["project_finish"]
    by_id = {p["project_id"]: p for p in out["detail"]["projects"]}
    assert set(by_id) == {w["tier2"]["id"], w["tier3"]["id"], w["tier4"]["id"]}
    for pid, entry in by_id.items():
        assert finishes[pid]["complete"] == entry["complete"], pid
        assert finishes[pid]["elapsed_weeks"] == entry["elapsed_weeks"], pid
        assert finishes[pid]["finish_boundary"] == entry["finish_boundary"], pid

    summary = out["summary_text"]
    assert "baseline arrangement" in summary
    assert "if nothing changes" in summary
    assert "not recorded standing" in summary
    assert "forecast" not in summary.lower()
    assert "25 h/week" in summary
    assert "Sam Reyes" in summary
    assert "Ready/Active set, 3 undertaking(s)" in summary
    assert "lower-bound recorded efforts" in summary
    assert "horizon 104 weeks" in summary
    assert out["basis"]["kernel_version"] == K.KERNEL_VERSION
    assert out["basis"]["fold_seq"] == TS.derive_temporal_standing(ALICE)[
        "fold_seq"
    ]


def test_p1_no_capacity_person_fails_clean(ve_conn):
    # A user with work but no person (hence no capacity profile):
    # the baseline cannot be computed and says so — recorded
    # standing remains the available surface; nothing is guessed.
    orphan = _project("u3", "Orphan undertaking", "Active", None)
    _task("u3", orphan["id"], "Orphan task", 5)
    out = _portfolio("u3")
    assert out["status"] == "failed"
    assert "was not computed" in out["summary_text"]
    assert "No single capacity person" in out["summary_text"]
    assert "Recorded standing" in out["summary_text"]


# ---------------------------------------------------------------------------
# P2 — unestimated tasks: incomplete, named, never a finish
# ---------------------------------------------------------------------------


def test_p2_unestimated_project_is_incomplete_never_finished(ve_conn):
    _world()
    out = _portfolio()
    assert out["status"] == "ok", out["summary_text"]
    by_title = {p["title"]: p for p in out["detail"]["projects"]}
    tier4 = by_title["Tier 4 — Downstream builds"]
    assert tier4["standing"] == "incomplete"
    assert tier4["complete"] is False
    assert tier4["elapsed_weeks"] is None
    assert tier4["finish_boundary"] is None
    assert [t["title"] for t in tier4["unresolved_tasks"]] == ["Mystery task"]
    assert out["detail"]["assumptions"]["unestimated_task_count"] == 1
    assert out["detail"]["assumptions"]["unestimated_tasks"][0]["title"] == (
        "Mystery task"
    )

    summary = out["summary_text"]
    segment = summary.split("'Tier 4 — Downstream builds'")[1].split("'Tier")[0]
    assert "incomplete" in segment
    assert "finishes in" not in segment
    assert "boundary" not in segment


# ---------------------------------------------------------------------------
# P3 — outside the committed set: absent, and counted as excluded
# ---------------------------------------------------------------------------


def test_p3_excluded_project_absent_and_counted(ve_conn):
    w = _world()
    out = _portfolio()
    assert out["status"] == "ok", out["summary_text"]
    ids = {p["project_id"] for p in out["detail"]["projects"]}
    assert w["draft"]["id"] not in ids
    assumptions = out["detail"]["assumptions"]
    assert assumptions["excluded_by_status"] == {"Draft": 1}
    excluded = assumptions["excluded_projects"]
    assert [e["id"] for e in excluded] == [w["draft"]["id"]]
    assert excluded[0]["reason"] == "status"
    assert "excluded: 1 undertaking(s) (Draft 1)" in out["summary_text"]
    assert "Parked idea" not in out["summary_text"]


# ---------------------------------------------------------------------------
# P4 — significance selection over more than twelve projects
# ---------------------------------------------------------------------------


def test_p4_selection_significance_and_omission(ve_conn):
    person = _person(ALICE, "Sam Reyes")
    incomplete_ids = set()
    for label in ("Alpha incomplete", "Beta incomplete"):
        p = _project(ALICE, label, "Active", person["id"])
        _task(ALICE, p["id"], f"{label} known", 5)
        _task(ALICE, p["id"], f"{label} unknown", None)
        incomplete_ids.add(p["id"])
    for i in range(12):
        p = _project(ALICE, f"Complete {i:02d}", "Active", person["id"])
        _task(ALICE, p["id"], f"Complete {i:02d} task", 5 + 5 * i)

    out = _portfolio()
    assert out["status"] == "ok", out["summary_text"]
    detail = out["detail"]
    projects = detail["projects"]
    assert len(projects) == 14  # the detail is complete for all
    # Incomplete first (by title), then complete by latest finish.
    assert {projects[0]["project_id"], projects[1]["project_id"]} == incomplete_ids
    assert all(p["standing"] == "incomplete" for p in projects[:2])
    finishes = [p["elapsed_weeks"] for p in projects[2:]]
    assert finishes == sorted(finishes, reverse=True)
    assert all(p["standing"] == "complete" for p in projects[2:])

    named = detail["projects_named"]
    omitted = detail["projects_omitted"]
    assert named <= CA.MAX_IDENTITIES
    assert named + omitted == 14
    assert omitted > 0
    assert f"…and {omitted} more not shown here" in out["summary_text"]
    assert "records.discover" in out["summary_text"]
    assert len(out["summary_text"]) <= CA.MAX_SUMMARY_CHARS
    assert " […]" not in out["summary_text"]  # composed, not blind-cut


# ---------------------------------------------------------------------------
# P5 — standing's omission accounting
# ---------------------------------------------------------------------------


def _standing_world(count: int):
    person = _person(ALICE, "Sam Reyes")
    ids = []
    for i in range(count):
        p = _project(
            ALICE,
            f"Undertaking {i:02d} — a longer descriptive title",
            "Active",
            person["id"],
        )
        TS.record_span(
            ALICE,
            p["id"],
            {
                "start": "2026-11-02",
                "end": "2026-11-06",
                "origin": "evidence-recovered",
                "standing": "evidence-recovered envelope",
                "role": "window",
                "effort": {"kind": "exact", "hours": 5.0},
                "basis": ["recorded task due dates 2026-11-06"],
                "method": "evidence recovery over recorded task due dates",
            },
        )
        ids.append(p["id"])
    return ids


def test_p5_standing_omission_line_true_count(ve_conn):
    _standing_world(30)
    out = CA.execute_capability(ALICE, "conductor", "temporal.standing", {})
    assert out["status"] == "ok", out["summary_text"]
    detail = out["detail"]
    assert detail["project_count"] == 30
    shown, omitted = detail["projects_shown"], detail["projects_omitted"]
    assert shown + omitted == 30
    assert omitted > 0
    assert out["summary_text"].endswith(
        f"…and {omitted} more undertaking(s) not shown here — "
        "ask by name or discover for any of them."
    )
    assert len(out["summary_text"]) <= CA.MAX_SUMMARY_CHARS
    assert " […]" not in out["summary_text"]  # composed, not blind-cut


def test_p5_standing_no_omission_line_when_all_fit(ve_conn):
    _standing_world(3)
    out = CA.execute_capability(ALICE, "conductor", "temporal.standing", {})
    assert out["status"] == "ok", out["summary_text"]
    assert out["detail"]["projects_shown"] == 3
    assert out["detail"]["projects_omitted"] == 0
    assert "not shown here" not in out["summary_text"]
    assert "Undertaking 00" in out["summary_text"]
    assert "Undertaking 02" in out["summary_text"]


# ---------------------------------------------------------------------------
# P6 — read-only, isolation, grouped execution
# ---------------------------------------------------------------------------


def test_p6_portfolio_is_read_only(ve_conn):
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
    _portfolio()
    CA.execute_capability(ALICE, "conductor", "temporal.standing", {})
    assert snapshot() == before


def test_p6_two_user_isolation(ve_conn):
    w = _world()
    out = _portfolio()
    assert out["status"] == "ok"
    assert "Bob's venture" not in out["summary_text"]
    assert "Bob's venture" not in json.dumps(out["detail"])
    bob = _portfolio(BOB)
    assert bob["status"] == "ok", bob["summary_text"]
    titles = {p["title"] for p in bob["detail"]["projects"]}
    assert titles == {"Bob's venture"}


class _Scripted:
    def __init__(self, handler):
        self.handler = handler
        self.prompts: list[str] = []

    def __call__(self, prompt: str, **kwargs) -> str:
        self.prompts.append(prompt)
        return self.handler(prompt, len(self.prompts))


def test_p6_grouped_portfolio_and_standing_by_reference(ve_conn, conv_store):
    _world()
    first = (
        "Let me compute the portfolio and check Tier 2.\n"
        "[[invoke: temporal.portfolio {}]]\n"
        '[[invoke: temporal.standing {"project_id": "Tier 2"}]]'
    )

    def handler(prompt: str, call: int) -> str:
        if call == 1:
            return first
        assert "[Result 1 of 2 — temporal.portfolio]" in prompt
        assert "[Result 2 of 2 — temporal.standing]" in prompt
        assert "baseline arrangement" in prompt
        return "Here is the combined picture."

    gen = _Scripted(handler)
    svc = ConversationService(conv_store, generate_fn=gen)
    result = svc.turn(
        ALICE,
        "conductor",
        "How does the whole portfolio land, and where does Tier 2 stand?",
    )
    records = (result.assistant_message.get("context") or {}).get(
        "capability_invocations"
    ) or []
    assert [r["capability"] for r in records] == [
        "temporal.portfolio",
        "temporal.standing",
    ]
    assert all(r["status"] == "ok" for r in records)
    # The standing call was addressed by name and resolved at the
    # seam; the portfolio call took no reference at all.
    assert records[1]["reference"] == "Tier 2"
    assert records[1]["resolution"] == "containment"
    assert "reference" not in records[0]
    assert len(gen.prompts) == 2  # exactly one grouped follow-up


# ---------------------------------------------------------------------------
# P7 — advertisement carries the capability; preparation fits
# ---------------------------------------------------------------------------


def test_p7_advertisement_and_preparation_bounds(ve_conn, conv_store, gate_open):
    w = _world()
    ad = CA.CAPABILITY_ADVERTISEMENT
    assert "[[invoke: temporal.portfolio {}]]" in ad
    assert "computes ALL undertakings' arrangement together" in ad
    assert "not recorded standing" in ad
    # The standing advertisement (recorded, not computed) is intact.
    assert "[[invoke: temporal.standing {}]]" in ad
    assert "recorded standing" in ad

    subjectless = CP._subjectless_preparation()
    assert subjectless is not None
    assert len(subjectless) <= CP.PREPARATION_CHAR_CAP
    assert "[…truncated]" not in subjectless
    assert "[[invoke: temporal.portfolio {}]]" in subjectless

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
    assert "[[invoke: temporal.portfolio {}]]" in block
    assert "computes ALL undertakings' arrangement together" in block
    assert "[[invoke: temporal.standing {}]]" in block
    assert "never as a schedule, a finish, or a verdict" in block
    assert "establishment is the visitor's act" in block

"""Context organization pass (founder-accepted audit, 2026-11-29) — gates.

Per-tier fixture captures in the audit's T0–T4 shape (one seat —
the guardian — at every tier, against a record mirroring the
audit's: Validation trials, 7 tasks, 25h of estimates, 3h/week,
inside an initiative, capacity 25h/week), pinning:

  (a) the capability advertisement rides at EVERY level — a task
      subject inside a room keeps its advertised shared faculties
      (before the pass its preparation carried none);
  (b) surroundings: siblings (state-first) and the parent chain
      WITH standing reach the subject block;
  (c) dependency lines reach the subject block, rendered with
      the Bear evidence block's own dependency rendering;
  (d) the growth-stage line rides from the followthrough read
      API;
  (e) the weighing apparatus is gated on its occasion: the
      scales staged as palace_focus. No focus (or another focus)
      → the instruction is not carried; the verdict instruction
      keeps the room gate;
  (f) title-vs-state fidelity: related records render state
      BEFORE title, and a record with no recorded status says so;
  (g) malformed invocation arguments degrade observably — a
      validation refusal in the PR-D5 shape naming the problem
      and the sanctioned shape — never a silent scope change;
  (h) the fed middles: when the stores hold the material, the
      steward section fires for a VE-named thread (both naming
      channels) and a stored thread summary rides labelled.

Volume discipline is asserted, not eyeballed: every tier's
preparation body stays within PREPARATION_CHAR_CAP, the subject
block within its cap, and the T3−T1 prompt delta is the weighing
apparatus + the focus line and nothing else structural.

Conventions: ALICE = "u1". No real model generation anywhere:
service turns use a capturing fake generate_fn.
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from pathlib import Path

import pytest

from local_ai.conversation import capability_access as CA
from local_ai.conversation import context_preparation as CP
from local_ai.conversation import palace_room as PR
from local_ai.conversation import subject_context as SC
from local_ai.conversation.service import ConversationService
from local_ai.conversation.store import ConversationStore
from local_ai.followthrough.service import FollowthroughService
from local_ai.followthrough.store import FollowthroughStore
from local_ai.narrative import NarrativeStore
from local_ai.narrative.refs import SourceRef
from local_ai.vision_execution import models as M
from local_ai.vision_execution import service as ve_service
from local_ai.vision_execution import storage as S

ALICE = "u1"

FLAGS_ON = {"steward_derivation": True, "steward_coordination": True}
TENSION = "progress that does not feel like freedom"
QUESTION = "what would count as closer?"


# ---------------------------------------------------------------------------
# fixtures + the audit-shaped world
# ---------------------------------------------------------------------------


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
def narrative_store(tmp_path: Path):
    return NarrativeStore(db_path=tmp_path / "narrative.db")


@pytest.fixture()
def ft_service(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """A followthrough service on a tmp store, installed where
    the lazy readers construct one — growth reads in these tests
    never touch the default store."""
    service = FollowthroughService(store=FollowthroughStore(tmp_path / "ft.db"))
    monkeypatch.setattr(
        "local_ai.followthrough.service.FollowthroughService",
        lambda *a, **kw: service,
    )
    return service


@pytest.fixture()
def world(ve_conn, ft_service):
    person = ve_service.create_person(M.PersonCreate(name="Joshua Willems"), ALICE)
    ve_service.upsert_capacity_profile(
        M.CapacityProfileUpsert(person_id=person["id"], weekly_capacity_hours=25),
        ALICE,
    )
    initiative = ve_service.create_initiative(
        M.InitiativeCreate(title="Zenaf build directions", status="Active"), ALICE
    )
    vt = ve_service.create_project(
        M.ProjectCreate(
            title="Validation trials",
            status="Draft",
            owner_id=person["id"],
            initiative_id=initiative["id"],
            estimated_weekly_hours=3,
        ),
        ALICE,
    )
    firebrand = ve_service.create_project(
        M.ProjectCreate(
            title="Meet the Firebrand",
            status="Active",
            owner_id=person["id"],
            initiative_id=initiative["id"],
        ),
        ALICE,
    )
    tasks = {}
    for title, hours in [
        ("Design the trials", 3),
        ("Run NR S1 behavioral trial", 3),
        ("Run NR S2 behavioral trial", 3),
        ("Collect the verdicts", 3),
        ("Stage the sittings", 4),
        ("Book the rooms", 4),
        ("Write the findings", 5),
    ]:
        tasks[title] = ve_service.create_task(
            M.TaskCreate(
                title=title, project_id=vt["id"], status="Todo",
                estimated_hours=hours,
            ),
            ALICE,
        )
    smoke = ve_service.create_task(
        M.TaskCreate(
            title="Staged evaluation — Stage 0 smoke run",
            project_id=vt["id"],
            status="Todo",
            estimated_hours=5,
            dependency_ids=[tasks["Design the trials"]["id"]],
        ),
        ALICE,
    )
    ft_service.set_growth_state(ALICE, "project", vt["id"], "sprout")
    ft_service.set_growth_state(ALICE, "task", smoke["id"], "seed")
    return {
        "person": person,
        "initiative": initiative,
        "vt": vt,
        "firebrand": firebrand,
        "tasks": tasks,
        "smoke": smoke,
    }


def _capture(conv_store, context, *, arch="guardian", message="Where does this stand?"):
    seen: dict[str, str] = {}

    def _gen(prompt, **kw):
        seen["prompt"] = prompt
        return "A grounded reply."

    svc = ConversationService(conv_store, generate_fn=_gen)
    result = svc.turn(
        ALICE, arch, message,
        conversation_id=f"tier-{arch}-{uuid.uuid4().hex[:8]}",
        context=context,
    )
    return seen["prompt"], result


def _block(prompt: str, begin: str, end: str) -> str | None:
    start = prompt.find(begin)
    if start == -1:
        return None
    stop = prompt.find(end, start)
    if stop == -1:
        return None
    return prompt[start : stop + len(end)]


def _subject_block(prompt: str) -> str | None:
    return _block(prompt, SC.BEGIN_FENCE, SC.END_FENCE)


def _preparation_block(prompt: str) -> str | None:
    return _block(prompt, CP.BEGIN_FENCE, CP.END_FENCE)


def _room_block(prompt: str) -> str | None:
    return _block(prompt, PR.BEGIN_FENCE, PR.END_FENCE)


def _palace(entity_type: str, entity_id: str, **extra) -> dict:
    return {
        "sheet_type": "living_palace",
        "entity_type": entity_type,
        "entity_id": entity_id,
        **extra,
    }


# ---------------------------------------------------------------------------
# the tiers
# ---------------------------------------------------------------------------


def test_t0_bench_no_selection(ve_conn, conv_store, world):
    prompt, _ = _capture(conv_store, {"sheet_type": "bench"})
    # No subject, no room: apparatus + character only, plus the
    # subject-less advertisement (remediation F1).
    assert _subject_block(prompt) is None
    assert _room_block(prompt) is None
    preparation = _preparation_block(prompt)
    assert preparation is not None
    assert "[[invoke: temporal.standing" in preparation


def test_t1_project_selected(ve_conn, conv_store, world):
    prompt, _ = _capture(conv_store, _palace("project", world["vt"]["id"]))
    subject = _subject_block(prompt)
    assert subject is not None
    # (f) the fidelity case: a task named for work it describes
    # renders its state BEFORE its title — it cannot read as an
    # outcome.
    assert "- [Todo] Run NR S1 behavioral trial" in subject
    assert "Run NR S1 behavioral trial — Todo" not in subject
    # (b) the parent chain carries standing, not the title alone.
    assert "Initiative: Zenaf build directions — Active" in subject
    # (b) siblings: the other project under the same initiative.
    assert "Siblings (the others at its level):" in subject
    assert "- [Active] Meet the Firebrand" in subject
    # (d) growth standing, one line.
    assert "Growth: sprout" in subject
    # (a) the faculty rides for the project (as before) and the
    # recorded surroundings keep their capacity picture.
    preparation = _preparation_block(prompt)
    assert preparation is not None
    assert "[[invoke: temporal.standing" in preparation
    assert "Capacity — Joshua Willems:" in preparation
    assert "recorded capacity 25h/week" in preparation
    # The room block rides (guardian, Palace, resolved subject).
    assert _room_block(prompt) is not None
    # (e) no scales staged: the weighing apparatus is NOT carried;
    # the verdict apparatus keeps its room gate.
    assert "[[weighing]]" not in prompt
    assert "[[verdict]]" in prompt


def test_t2_task_nested_in_room(ve_conn, conv_store, world):
    prompt, _ = _capture(conv_store, _palace("task", world["smoke"]["id"]))
    subject = _subject_block(prompt)
    assert subject is not None
    # (b) parent chain with standing.
    assert "Project: Validation trials — Draft" in subject
    assert "Initiative: Zenaf build directions — Active" in subject
    # (b) siblings: the other tasks of the floor, state-first,
    # self excluded (the subject's own title appears in the
    # block's header lines, never among its siblings).
    assert "Siblings (the others at its level):" in subject
    assert "- [Todo] Run NR S1 behavioral trial" in subject
    siblings_section = subject.split("Siblings (the others at its level):")[1]
    assert "Staged evaluation" not in siblings_section.split("Dependencies")[0]
    # (c) dependencies, in the Bear evidence block's own rendering.
    assert "Dependencies — what this task waits on:" in subject
    assert "• DEPENDENCY: Design the trials — Todo" in subject
    # (d) growth standing for the task itself.
    assert "Growth: seed" in subject
    # (a) THE pass's headline: the capability advertisement rides
    # for a task subject — before the pass this preparation
    # carried no advertisement at all.
    preparation = _preparation_block(prompt)
    assert preparation is not None
    assert "[[invoke: temporal.standing" in preparation
    assert "[[invoke: temporal.hypothetical" in preparation
    # (e) no focus staged in the room: no weighing apparatus.
    assert _room_block(prompt) is not None
    assert "[[weighing]]" not in prompt


def test_t3_scales_focus_is_the_weighing_occasion(ve_conn, conv_store, world):
    prompt_t1, _ = _capture(conv_store, _palace("project", world["vt"]["id"]))
    prompt_t3, _ = _capture(
        conv_store, _palace("project", world["vt"]["id"], palace_focus="scales")
    )
    room = _room_block(prompt_t3)
    assert room is not None and "tapped the scales" in room
    # (e) the affordance changes the apparatus: the weighing
    # instruction is present exactly on the scales occasion.
    assert "[[weighing]]" in prompt_t3
    assert "[[verdict]]" in prompt_t3
    # Volume: T3 − T1 is the weighing instruction + the focus
    # line (+ separators) — nothing else structural appears.
    delta = len(prompt_t3) - len(prompt_t1)
    assert 0 < delta <= len(PR.WEIGHING_INSTRUCTION) + 400
    # Another staged focus is not the weighing occasion.
    prompt_hearth, _ = _capture(
        conv_store, _palace("project", world["vt"]["id"], palace_focus="hearth")
    )
    assert _room_block(prompt_hearth) is not None
    assert "[[weighing]]" not in prompt_hearth


def test_t4_accumulated_cross_seat_context(ve_conn, conv_store, world):
    # Material accumulated under Aria (conductor) about the
    # Firebrand floor: the visitor's own words, and a stored
    # summary of that conversation.
    firebrand_ctx = _palace("project", world["firebrand"]["id"])
    with conv_store._lock:
        for arch, role, body, ts in [
            ("conductor", "user", "This floor is where I keep losing the thread.", "2026-11-26T10:00:00+00:00"),
            ("conductor", "assistant", "Noted — let us lay it out.", "2026-11-26T10:01:00+00:00"),
        ]:
            conv_store._conn.execute(
                "INSERT INTO messages (id, user_id, conversation_id, archetype_id, "
                "role, body, mode, context_json, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, 'trained', ?, ?)",
                (uuid.uuid4().hex[:16], ALICE, "aria-talk", arch, role, body,
                 json.dumps(firebrand_ctx), ts),
            )
        conv_store._conn.commit()
    conv_store.update_thread_state(
        ALICE, "aria-talk", "conductor",
        summary="The visitor named the Firebrand floor as the place threads get lost.",
    )
    prompt, _ = _capture(conv_store, _palace("project", world["firebrand"]["id"]))
    preparation = _preparation_block(prompt)
    assert preparation is not None
    # The visitor's own words, verbatim, across seats.
    assert "This floor is where I keep losing the thread." in preparation
    # (h) the summary middle, fed: the stored summary rides,
    # labelled as a summary.
    assert "Summary of that conversation (Conductor, system-written):" in preparation
    assert "the place threads get lost" in preparation
    # (a) + surroundings at this tier too.
    assert "[[invoke: temporal.standing" in preparation


def test_tier_volume_caps_hold(ve_conn, conv_store, world):
    tiers = [
        {"sheet_type": "bench"},
        _palace("project", world["vt"]["id"]),
        _palace("task", world["smoke"]["id"]),
        _palace("project", world["vt"]["id"], palace_focus="scales"),
        _palace("project", world["firebrand"]["id"]),
    ]
    for context in tiers:
        prompt, _ = _capture(conv_store, context)
        preparation = _preparation_block(prompt)
        if preparation is not None:
            body = preparation[len(CP.BEGIN_FENCE) + 1 : -len(CP.END_FENCE) - 1]
            assert len(body) <= CP.PREPARATION_CHAR_CAP
        subject = _subject_block(prompt)
        if subject is not None:
            body = subject[len(SC.BEGIN_FENCE) + 1 : -len(SC.END_FENCE) - 1]
            assert len(body) <= SC.BLOCK_CHAR_CAP


# ---------------------------------------------------------------------------
# (f) fidelity — a record with no recorded status says so
# ---------------------------------------------------------------------------


def test_record_line_states_absence_of_status(ve_conn):
    project = ve_service.create_project(M.ProjectCreate(title="Statusless parent"), ALICE)
    child = ve_service.create_task(
        M.TaskCreate(title="Child of none", project_id=project["id"]), ALICE
    )
    # A directly-inserted legacy child row with an empty status.
    ve_conn.execute(
        "INSERT INTO tasks (id, user_id, project_id, title, status, created_at, updated_at) "
        "VALUES ('legacy-no-status', ?, ?, 'Legacy child', '', '2026-01-01', '2026-01-01')",
        (ALICE, project["id"]),
    )
    ve_conn.commit()
    block = SC.build_subject_context(
        ALICE, {"sheet_type": "bench", "entity_type": "project", "entity_id": project["id"]}
    )
    assert block is not None
    assert "- [no status recorded] Legacy child" in block
    assert child["id"]  # the created child exists alongside


# ---------------------------------------------------------------------------
# (g) malformed invocation arguments degrade observably
# ---------------------------------------------------------------------------


def test_malformed_args_wrong_key_never_degrades_scope(ve_conn, world):
    # The audit's own case: a standing reference written under
    # the wrong key silently ran the PORTFOLIO form and recorded
    # ok. Now it refuses, observably, and computes nothing.
    result = CA.execute_capability(
        ALICE, "guardian", "temporal.standing", {"project": "Validation trials"}
    )
    assert result["status"] == "refused"
    assert "unrecognized argument(s): project" in result["summary_text"]
    assert "Portfolio standing" not in result["summary_text"]
    assert result["detail"]["refusal_kind"] == "validation"
    assert "project_id" in result["detail"]["refusal_schema"]


def test_malformed_args_non_string_project_id(ve_conn, world):
    result = CA.execute_capability(
        ALICE, "guardian", "temporal.standing", {"project_id": 42}
    )
    assert result["status"] == "refused"
    assert result["detail"]["refusal_kind"] == "validation"
    assert "'project_id' must be a string" in result["summary_text"]


def test_malformed_args_extra_key_on_hypothetical(ve_conn, world):
    result = CA.execute_capability(
        ALICE, "guardian", "temporal.hypothetical",
        {"project_id": world["vt"]["id"], "bogus": 1},
    )
    assert result["status"] == "refused"
    assert "unrecognized argument(s): bogus" in result["summary_text"]
    assert result["detail"]["unknown_args"] == ["bogus"]


def test_malformed_args_portfolio_takes_none(ve_conn, world):
    result = CA.execute_capability(
        ALICE, "guardian", "temporal.portfolio", {"project_id": world["vt"]["id"]}
    )
    assert result["status"] == "refused"
    assert "unrecognized argument(s): project_id" in result["summary_text"]


def test_malformed_args_discover_extra_key(ve_conn, world):
    result = CA.execute_capability(
        ALICE, "guardian", "records.discover", {"query": "Validation", "extra": 1}
    )
    assert result["status"] == "refused"
    assert result["detail"]["refusal_kind"] == "validation"


def test_malformed_args_service_turn_records_and_shows_the_refusal(
    ve_conn, conv_store, world
):
    replies = [
        'Checking.\n[[invoke: temporal.standing {"project": "Validation trials"}]]',
        "Plain answer, no figures claimed.",
    ]
    seen: list[str] = []

    def _gen(prompt, **kw):
        seen.append(prompt)
        return replies.pop(0) if replies else "Plain answer."

    svc = ConversationService(conv_store, generate_fn=_gen)
    result = svc.turn(
        ALICE, "guardian", "Where does Validation trials stand?",
        conversation_id="malformed-args-turn",
        context=_palace("project", world["vt"]["id"]),
    )
    # The follow-up generation saw the refusal and its schema —
    # the degradation is visible mid-conversation, not silent.
    assert len(seen) == 2
    assert "Status: refused" in seen[1]
    assert "unrecognized argument(s): project" in seen[1]
    # The record carries the validation kind (the retry class).
    records = (result.assistant_message.get("context") or {}).get(
        "capability_invocations"
    ) or []
    assert len(records) == 1
    assert records[0]["status"] == "refused"
    assert records[0]["refusal_kind"] == "validation"
    assert result.reply.reply == "Plain answer, no figures claimed."


# ---------------------------------------------------------------------------
# (h) the steward middle, fed — both naming channels, project tier
# ---------------------------------------------------------------------------


def _perm_conn(flags_by_user: dict) -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.execute(
        "CREATE TABLE user_permissions_settings ("
        "user_id TEXT, permissions_json TEXT, updated_at TEXT)"
    )
    for user_id, flags in flags_by_user.items():
        conn.execute(
            "INSERT INTO user_permissions_settings VALUES (?, ?, ?)",
            (user_id, json.dumps(flags), "2026-11-24T00:00:00Z"),
        )
    conn.commit()
    return conn


@pytest.mark.parametrize("via", ["entity_ref", "ve_entity"])
def test_steward_middle_fires_for_a_project_subject_when_fed(
    ve_conn, conv_store, narrative_store, world, via, monkeypatch
):
    monkeypatch.setenv("ZENAF_STEWARD_PENCIL", "1")
    project_id = world["vt"]["id"]
    if via == "entity_ref":
        thread = narrative_store.create_thread(
            ALICE, origin="user_declared", title="The trials thread",
            evidence_refs=(SourceRef(kind="event", ref_id="evt-1", evidence_kind="entity_ref"),),
        )
        narrative_store.annotate_evidence_entities(
            ALICE, thread.id, {("event", "evt-1"): f"project:{project_id}"}
        )
    else:
        thread = narrative_store.create_thread(
            ALICE, origin="user_declared", title="The trials thread",
            evidence_refs=(SourceRef(kind="ve_entity", ref_id=project_id, evidence_kind="entity_ref"),),
        )
    narrative_store.set_thread_status(ALICE, thread.id, "active")
    narrative_store.propose_reading(
        ALICE, thread.id, author="steward",
        reading={"tensions": [TENSION], "open_questions": [QUESTION]},
        evidence_refs=(SourceRef(kind="event", ref_id="evt-1", evidence_kind="entity_ref"),),
    )
    block = CP.build_context_preparation(
        ALICE, _palace("project", project_id),
        conversation_id="live", conversation_store=conv_store,
        narrative_store=narrative_store,
        consent_connection=_perm_conn({ALICE: FLAGS_ON}),
    )
    assert block is not None
    assert "Steward interpretations touching this" in block
    assert TENSION in block and QUESTION in block

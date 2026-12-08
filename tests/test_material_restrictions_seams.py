"""Material-carried confidentiality — production seam completion
(2026-12-08).

Pins the seams PR #628 left unwired:

- SEAM 2 (storage): VE ideas/initiatives carry ``restrictions_json``;
  origination through the system's own flows stamps the state the
  flow knows (attested state, source-idea descent, or established
  unrestricted); pre-carrier rows (NULL) read UNKNOWN.
- SEAM 2 (readers): the production initiative_evaluate route and
  the /run next_step routing derivation present a recorded state to
  the execution-policy funnel — restricted material localizes even
  when a later request is looser; unrestricted material routes
  exactly as before; a never-recorded state presents nothing.
- SEAM 3 (talk): a POST /conversation/turn whose client-shaped body
  carries ``context.privacy_mode`` originates material stamped with
  that mode's restriction state, and a later looser turn never
  relaxes it.

All fixtures are synthetic records in tmp stores; every generation
is stubbed — no real model is called.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from local_ai.execution_policy.types import PolicyConfig
from local_ai.policy.material_restrictions import (
    LOCAL_ONLY,
    NO_EXTERNAL,
    RestrictionState,
)
from local_ai.vision_execution import models as M
from local_ai.vision_execution import storage as S
from local_ai.vision_execution.storage import init_db, open_sqlite_with_ve_pragmas

USER = "u-material-seams"
LOCAL_STATE = RestrictionState.established({LOCAL_ONLY, NO_EXTERNAL})


# --------------------------------------------------------------------- policy


def _policy() -> PolicyConfig:
    """OpenAI-primary policy for both intents under test, with a
    local fallback chain — the #628 funnel-test policy shape."""
    return PolicyConfig.from_dict(
        {
            "schema_version": 1,
            "global_priority": "balanced",
            "defaults": {
                "local": {"provider": "ollama", "model": None},
                "cloud": {"provider": "openai", "model": "gpt-4.1-mini"},
                "allow_cloud_fallback": True,
                "max_fallback_steps": 3,
            },
            "priority_profiles": {"balanced": {}},
            "overrides_by_action_kind": {},
            "overrides_by_action_intent": {
                "workspace_next_step": {
                    "primary": {"provider": "openai", "model": "gpt-4.1-mini"},
                    "fallback_chain": [{"provider": "ollama", "model": None}],
                },
                "initiative_evaluate": {
                    "primary": {"provider": "openai", "model": "gpt-4.1-mini"},
                    "fallback_chain": [{"provider": "ollama", "model": None}],
                },
            },
        }
    )


@pytest.fixture()
def ve_conn(tmp_path, monkeypatch):
    conn = open_sqlite_with_ve_pragmas(tmp_path / "ve.db")
    init_db(conn)
    monkeypatch.setattr(S, "get_connection", lambda: conn)
    yield conn
    conn.close()


@pytest.fixture()
def cloud_policy(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-env")
    monkeypatch.setattr(
        "local_ai.execution_policy.resolve.load_execution_policy_config",
        lambda policy_path=None: _policy(),
    )


# ------------------------------------------------------------- seam 2: store


def test_store_create_idea_stamps_established_unrestricted(ve_conn):
    idea = S.create_idea(M.IdeaCreate(title="Ordinary"), USER)
    assert S.idea_restriction_state(USER, idea["id"]) == RestrictionState.unrestricted()


def test_store_create_idea_with_attested_restrictions(ve_conn):
    idea = S.create_idea(M.IdeaCreate(title="Quiet"), USER, restrictions=LOCAL_STATE)
    assert S.idea_restriction_state(USER, idea["id"]) == LOCAL_STATE


def test_store_initiative_inherits_source_idea_at_origination_and_read(ve_conn):
    idea = S.create_idea(M.IdeaCreate(title="Quiet"), USER, restrictions=LOCAL_STATE)
    init = S.create_initiative(
        M.InitiativeCreate(title="Derived", source_idea_id=idea["id"]), USER
    )
    state = S.initiative_restriction_state(USER, init["id"])
    assert LOCAL_ONLY in state.constraints
    assert state == LOCAL_STATE


def test_store_initiative_without_source_is_established_unrestricted(ve_conn):
    init = S.create_initiative(M.InitiativeCreate(title="Fresh"), USER)
    assert (
        S.initiative_restriction_state(USER, init["id"])
        == RestrictionState.unrestricted()
    )


def test_store_missing_rows_read_unknown(ve_conn):
    assert S.idea_restriction_state(USER, "nope").provenance == "unknown"
    assert S.initiative_restriction_state(USER, "nope").provenance == "unknown"


def test_store_legacy_db_gains_column_and_rows_read_unknown(tmp_path, monkeypatch):
    """A legacy-shaped DB (tables without the column, rows already
    present) gains the column through the migration path, and its
    rows read UNKNOWN — never unrestricted."""
    conn = open_sqlite_with_ve_pragmas(tmp_path / "legacy.db")
    conn.execute(
        "CREATE TABLE ideas (id TEXT PRIMARY KEY, user_id TEXT, "
        "title TEXT NOT NULL DEFAULT '')"
    )
    conn.execute(
        "CREATE TABLE initiatives (id TEXT PRIMARY KEY, user_id TEXT, "
        "source_idea_id TEXT, title TEXT NOT NULL DEFAULT '')"
    )
    conn.execute(
        "INSERT INTO ideas (id, user_id, title) VALUES ('idea-legacy', ?, 'old')",
        (USER,),
    )
    conn.execute(
        "INSERT INTO initiatives (id, user_id, source_idea_id, title) "
        "VALUES ('init-legacy', ?, NULL, 'old')",
        (USER,),
    )
    conn.commit()
    S._migrate_material_restriction_columns(conn)
    for table in ("ideas", "initiatives"):
        cols = {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}
        assert "restrictions_json" in cols
    monkeypatch.setattr(S, "get_connection", lambda: conn)
    assert S.idea_restriction_state(USER, "idea-legacy").provenance == "unknown"
    assert S.initiative_restriction_state(USER, "init-legacy").provenance == "unknown"
    assert S.idea_restriction_state(USER, "idea-legacy") != (
        RestrictionState.unrestricted()
    )
    conn.close()


# ------------------------------------------- seam 2: production evaluate route


def _valid_payload() -> dict:
    return {
        "estimated_cost_ai": "Low",
        "estimated_timeframe_ai": "2 weeks",
        "philosophical_alignment_ai": "Fits the focus.",
        "recommendation": "Approve — clear scope.",
        "next_steps": ["Step one", "Step two", "Step three"],
        "evaluation_priority": 3,
        "strategic_value": 4,
        "energy_impact": 2,
    }


class _StubProvider:
    def __init__(self):
        self.prompts: list[str] = []

    def generate(self, prompt: str, *, timeout: int | None = 60) -> str:
        self.prompts.append(prompt)
        return json.dumps(_valid_payload())


@pytest.fixture()
def stub_provider(monkeypatch):
    provider = _StubProvider()
    monkeypatch.setattr(
        "local_ai.vision_execution.llm_seam.ve_eval_provider_shim",
        lambda user_id, *, use_execution_seam=False: provider,
    )
    return provider


def _ve_client(user_id: str):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from api.routes import vision_execution as ve_routes
    from api.routes.auth_routes import get_current_user

    app = FastAPI()
    app.include_router(ve_routes.router)
    app.dependency_overrides[get_current_user] = lambda: {"id": user_id}
    return TestClient(app)


def _evaluate(client, initiative_id: str, privacy_mode: str | None = None):
    rc = {
        "surface": "vision_execution",
        "action_kind": "structured_evaluation",
        "action_intent": "initiative_evaluate",
        "streaming": False,
    }
    if privacy_mode is not None:
        rc["privacy_mode"] = privacy_mode
    res = client.post(
        f"/vision-execution/initiatives/{initiative_id}/evaluate",
        json={"routing_context": rc},
    )
    assert res.status_code == 200, res.text
    return res.json()


def _restricted_initiative() -> str:
    idea = S.create_idea(M.IdeaCreate(title="Quiet idea"), USER, restrictions=LOCAL_STATE)
    init = S.create_initiative(
        M.InitiativeCreate(
            title="Quiet initiative", brief="A brief with no identifiers.",
            source_idea_id=idea["id"],
        ),
        USER,
    )
    return init["id"]


def test_evaluate_route_restricted_initiative_resolves_local(
    ve_conn, cloud_policy, stub_provider
):
    iid = _restricted_initiative()
    client = _ve_client(USER)
    out = _evaluate(client, iid)
    # The seam localized: no structured cloud delegation happened.
    assert out.get("provider_used") == "ollama"
    assert out.get("delegation_path") is None
    assert "error" not in out


def test_evaluate_route_restricted_still_localizes_under_looser_request(
    ve_conn, cloud_policy, stub_provider
):
    iid = _restricted_initiative()
    client = _ve_client(USER)
    out = _evaluate(client, iid, privacy_mode="normal")
    assert out.get("provider_used") == "ollama"
    assert out.get("delegation_path") is None


def test_evaluate_route_unrestricted_initiative_externalizes_as_before(
    ve_conn, cloud_policy, stub_provider
):
    init = S.create_initiative(
        M.InitiativeCreate(title="Open initiative", brief="An ordinary brief."), USER
    )
    client = _ve_client(USER)
    out = _evaluate(client, init["id"], privacy_mode="normal")
    assert out.get("provider_used") == "openai"
    assert out.get("delegation_path") == "structured_cloud_v1"
    assert "error" not in out
    # The structured delegation prompt is the compiled contract.
    assert stub_provider.prompts
    assert "OUTPUT CONTRACT" in stub_provider.prompts[0]


# ------------------------------------------------- seam 2: /run next_step seam


def _run_routing(subject_ref=None, context=None):
    from api.main import RunRequest, RunRoutingContext, _begin_run_routing, _end_run_routing
    from local_ai.llm.execution_principal import authenticated_account_principal

    req = RunRequest(
        mode="next_step",
        params={"subject_ref": subject_ref} if subject_ref else {},
        context=context,
        routing_context=RunRoutingContext(
            surface="workspace_organizer",
            action_kind="structured_evaluation",
            action_intent="workspace_next_step",
            streaming=False,
            privacy_mode="normal",
        ),
    )
    teardown, meta = _begin_run_routing(
        req, execution_principal=authenticated_account_principal(USER)
    )
    try:
        return meta
    finally:
        _end_run_routing(teardown)


def test_run_next_step_restricted_subject_resolves_local(
    ve_conn, cloud_policy, stub_provider
):
    iid = _restricted_initiative()
    meta = _run_routing(subject_ref={"id": iid})
    assert meta.get("provider_used") == "ollama"


def test_run_next_step_restricted_subject_via_context_and_entity_id(
    ve_conn, cloud_policy, stub_provider
):
    iid = _restricted_initiative()
    meta = _run_routing(subject_ref={"entity_id": iid})
    assert meta.get("provider_used") == "ollama"
    meta = _run_routing(context={"subject_id": iid})
    assert meta.get("provider_used") == "ollama"


def test_run_next_step_unrestricted_subject_uses_openai(
    ve_conn, cloud_policy, stub_provider
):
    init = S.create_initiative(M.InitiativeCreate(title="Open", brief="b"), USER)
    meta = _run_routing(subject_ref={"id": init["id"]})
    assert meta.get("provider_used") == "openai"


def test_run_next_step_no_subject_unchanged(ve_conn, cloud_policy, stub_provider):
    meta = _run_routing()
    assert meta.get("provider_used") == "openai"


def test_run_next_step_idea_subject_fallback(ve_conn, cloud_policy, stub_provider):
    idea = S.create_idea(M.IdeaCreate(title="Quiet idea"), USER, restrictions=LOCAL_STATE)
    meta = _run_routing(subject_ref={"id": idea["id"]})
    assert meta.get("provider_used") == "ollama"


# ------------------------------------------------------------ seam 3: talk path


class _RecordedGen:
    def __init__(self, outputs):
        self.outputs = list(outputs)

    def __call__(self, prompt, **kw):
        if kw.get("operation") == "conversation-thread-summary":
            return "Rolling summary of the thread."
        if self.outputs:
            return self.outputs.pop(0)
        return "Recorded reply."


class _FakeSink:
    def __init__(self):
        self.event_ids: dict[str, str] = {}

    def __call__(self, **kw):
        message_id = kw["payload"]["message_id"]
        event_id = f"evt-{message_id}"
        self.event_ids[message_id] = event_id
        return SimpleNamespace(id=event_id)


@pytest.fixture()
def talk_client(tmp_path, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    import api.routes.conversation_routes as conv_routes
    from api.routes.auth_routes import get_current_user
    from local_ai.conversation.service import ConversationService
    from local_ai.conversation.store import ConversationStore
    from local_ai.narrative.noting import NotingCaptureWriter
    from local_ai.narrative.store import NarrativeStore

    conv_store = ConversationStore(db_path=tmp_path / "conv.db")
    narrative = NarrativeStore(tmp_path / "narrative.db")
    sink = _FakeSink()
    writer = NotingCaptureWriter(
        narrative, event_resolver=lambda u, c, m: sink.event_ids.get(m)
    )
    gen = _RecordedGen(
        [
            "A reply.\n\n[[note:recognition|a quiet point]]",
            "Another reply.\n\n[[note:recognition|a second point]]",
        ]
    )
    svc = ConversationService(
        conv_store,
        generate_fn=gen,
        event_sink=sink,
        noting_writer=writer,
        noting_consent_reader=lambda uid: True,
    )
    monkeypatch.setattr(conv_routes, "_service", lambda: svc)
    monkeypatch.setattr(conv_routes, "_store", lambda: conv_store)
    monkeypatch.setenv("ZENAF_NOTING_CAPTURE_SEATS", "champion")
    app = FastAPI()
    app.include_router(conv_routes.router)
    app.dependency_overrides[get_current_user] = lambda: {"id": USER}
    client = TestClient(app)
    yield client, narrative
    conv_store.close()


def _talk_turn(client, message: str, privacy_mode: str):
    res = client.post(
        "/conversation/turn",
        json={
            "conversation_id": "seam-talk",
            "archetype_id": "champion",
            "message": message,
            "context": {"privacy_mode": privacy_mode},
        },
    )
    assert res.status_code == 200, res.text
    return res.json()


def test_talk_turn_local_only_stamps_material_and_never_relaxes(talk_client):
    client, narrative = talk_client
    _talk_turn(client, "a private thought", "local_only")
    threads = narrative.threads_for(USER, limit=None)
    assert threads, "the capture should have opened an encounter thread"
    thread_id = threads[0].id
    assert narrative.encounter_scope_restriction_state(USER, thread_id) == LOCAL_STATE
    assert narrative.thread_restriction_state(USER, thread_id) == LOCAL_STATE
    # A later looser turn in the same conversation does not relax it.
    _talk_turn(client, "a follow-up", "normal")
    assert narrative.encounter_scope_restriction_state(USER, thread_id) == LOCAL_STATE
    assert narrative.thread_restriction_state(USER, thread_id) == LOCAL_STATE

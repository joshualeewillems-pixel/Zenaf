"""Governance Completion Step 2 — generation delete:execute/1.6
acceptance tests (founder rulings DEC-2, DEC-3, DEC-4, 2026-12-07).

The twelve-store generation widening of Scope S: conversations,
meetings, personality and agent_intake join the manifest under
coverage/6, in the lineage's established pattern. Hermetic: temp
stores only, no live record is touched, no model calls.

Pins:

- prior generations byte-preserved: coverage/1–/5 texts (by
  digest), every earlier manifest, and a standing /1.5 operation
  still binds its own token/manifest/coverage and executes over
  its eight stores;
- a fresh operation binds delete:execute/1.6 + coverage/6 and
  the twelve-store manifest, identity last (the current-
  generation pointer assertions below were advanced openly at
  the /1.7 landing — fresh operations now bind /1.7 +
  coverage/7; the /1.6 standing shape is pinned in
  tests/test_erasure_generation_1_7.py);
- full /1.6 end-to-end over populated temp stores: receipt binds
  the generation, recounts zero, every store verified;
- DEC-2 flow-level: conversations (with in-store derivatives)
  and meeting archives erased; narrative derivatives erased
  under their own step;
- DEC-3 flow-level: personality erased for the owner, another
  visitor's rows untouched, canonical-definition digests
  untouched;
- DEC-4 flow-level: the imported conversational record erased,
  NOT held; a cross-owner claim detached/redacted with the other
  user's own fields standing; sidecar lines of others preserved
  byte-for-byte;
- the meeting-rows read happens BEFORE the meetings step erases
  them (ordering pin), and an operation whose narrative material
  traces to a meeting still verifies;
- DEC-1 untouched: the vision-execution erasure classification
  in this build is exactly the landed one (no VE classification
  change rides this generation).
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pytest

from local_ai.agent_intake import erasure as ai_erasure
from local_ai.agent_intake.render_jobs import RenderJobStore
from local_ai.agent_intake.review_claims import ReviewClaim
from local_ai.agent_intake.schema import ConnectedAgent
from local_ai.agent_intake.store import AgentStore
from local_ai.conversation.meeting import MeetingStore
from local_ai.conversation.store import ConversationStore
from local_ai.development.store import DevelopmentStore
from local_ai.fellowship.observations import ObservationStore
from local_ai.identity import erasure as erasure_mod
from local_ai.identity import service as identity_service
from local_ai.identity.erasure import (
    COVERAGE_STATEMENT,
    COVERAGE_STATEMENT_V2,
    COVERAGE_STATEMENT_V3,
    COVERAGE_STATEMENT_V4,
    COVERAGE_STATEMENT_V5,
    COVERAGE_STATEMENT_V6,
    run_erasure_flow,
)
from local_ai.identity.store import IdentityStore
from local_ai.narrative.eligibility import read_operation_records
from local_ai.narrative.refs import SourceRef
from local_ai.narrative.store import NarrativeStore
from local_ai.personality.schema import CandidateOp, ProfileCandidate
from local_ai.personality.store import PersonalityStore
from local_ai.presence_ingest.schema import ImportSession
from local_ai.presence_ingest.store import PresenceStore
from local_ai.provenance.store import ProvenanceStore
from local_ai.vision_execution import storage as ve_storage

USER = "gen16-owner"
OTHER = "gen16-other"
NOW = "2026-12-07T00:00:00+00:00"

TWELVE_STORES = (
    "presence",
    "narrative",
    "observations",
    "conversations",
    "meetings",
    "vision_execution",
    "activity",
    "development",
    "personality",
    "agent_intake",
    "provenance",
    "identity",
)

# Digests of the preserved coverage texts (coverage/1–/5),
# computed from the landed statements: a wording change to any
# earlier statement breaks these pins, as the registry's
# append-only rule requires.
_PRESERVED_COVERAGE_SHA256 = {
    "coverage/1": "6952dc368ec7928e76e2d30603f93c673d4d3e8ea20f573d1267dc3baaf94648",
    "coverage/2": "43c2e0bdc56e839a573c6debb5ed75ef7cafe13e4c1f44217cafed771d2d07c2",
    "coverage/3": "80e528f260d72e79d7f6f6c7fb1caeb8fbc1995fc3546547874ee0a85ed8ead1",
    "coverage/4": "4f10e550fc845234739cac6530df38b9e58a0f60e6bc0ce5863401514b283850",
    "coverage/5": "c4eb1726684750ae82b07d7351b309a56ab3782ec47eef10c6933dfad586a22e",
}


# ---------------------------------------------------------------------
# Seeding helpers
# ---------------------------------------------------------------------


def _seed_narrative(env, user=USER):
    thread = env.nstore.create_thread(
        user,
        title="seed thread",
        evidence_refs=[SourceRef(kind="event", ref_id="ev-seed")],
    )
    env.nstore.propose_reading(
        user,
        thread.id,
        author="steward",
        reading={"tensions": ["roots vs. road"]},
        evidence_refs=[SourceRef(kind="event", ref_id="ev-seed")],
    )
    env.ostore.add(
        user_id=user,
        seat="conductor",
        event_ref="ev-seed",
        event_kind="conversation_turn",
        evidence="verbatim words",
        evidence_kind="quote",
        interpretation="A reading.",
    )
    return thread


def _seed_conversations(store: ConversationStore, user: str, tag: str) -> None:
    store.ensure_conversation(user, f"conv-{tag}", kind="skeleton")
    store.append_message(
        user, f"conv-{tag}", "mentor", "user", f"{tag} message body"
    )
    # In-store derivatives (DEC-2: in the erase set, never
    # survivors): a rolling summary and an upload interpretation.
    with store._lock:
        store._conn.execute(
            "INSERT INTO thread_state (user_id, conversation_id, "
            "archetype_id, summary, last_active) VALUES (?, ?, ?, ?, ?)",
            (user, f"conv-{tag}", "mentor", f"{tag} rolling summary", NOW),
        )
        store._conn.execute(
            "INSERT INTO upload_interpretations (interpretation_id, "
            "user_id, document_id, document_version, lens, lens_kind, "
            "text, origin, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (f"interp-{tag}", user, f"doc-{tag}", 1, "garden", "seat",
             f"{tag} interpretation text", "upload", NOW),
        )
        store._conn.commit()


def _seed_meetings(store: MeetingStore, user: str, tag: str) -> None:
    row = store.create(user, "mentor", 1)
    store.archive_run(
        user, "mentor", 1, row, [{"role": "user", "body": f"{tag} words"}]
    )


def _candidate(candidate_id: str, user: str, tag: str) -> ProfileCandidate:
    return ProfileCandidate(
        candidate_id=candidate_id,
        user_id=user,
        strand_key="self",
        ops=[CandidateOp(op="add", field="heuristics", value=f"{tag} heuristic")],
        source="manual",
        confidence=0.8,
        rationale=f"{tag} rationale",
        created_at=datetime.now(timezone.utc),
    )


def _seed_personality(db_path: Path, user: str, tag: str) -> None:
    store = PersonalityStore(db_path=db_path, user_id=user)
    try:
        published = _candidate(f"pc_{tag}_published", user, tag)
        store.propose(published)
        store.publish([published.candidate_id], source_summary=f"{tag} v1")
        store.propose(_candidate(f"pc_{tag}_pending", user, tag))
        store.create_snapshot(
            trigger="manual", era_name=f"{tag} era", note=f"{tag} note"
        )
        store.set_weight_overrides({"self": 0.7, "word": 0.25})
        store.set_council_mode("mirror")
        store.set_archetype_name("guardian", f"{tag} Guardian")
    finally:
        store.close()


def _canonical_digest() -> str:
    """Byte-level digest of the Fellowship's canonical character
    definitions (the #595 pin approach): code constants outside
    profiles.db, hashed over their canonical serialization."""
    from local_ai.council.archetypes import STOCK_ARCHETYPES
    from local_ai.zenaf_tools import BUILT_IN_PERSONA_DEFINITIONS

    blob = json.dumps(
        {
            "personas": BUILT_IN_PERSONA_DEFINITIONS,
            "archetypes": [
                a.model_dump() if hasattr(a, "model_dump") else str(a)
                for a in STOCK_ARCHETYPES
            ],
        },
        sort_keys=True,
        default=str,
    )
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def _agent(agent_id: str, user_id: str, name: str) -> ConnectedAgent:
    return ConnectedAgent(
        id=agent_id,
        name=name,
        source_platform="chatgpt",
        description=f"{name} description written by the external agent",
        instructions="external agent system prompt text",
        examples=["visitor: hello", "external agent: long answer"],
        sort=None,
        status="active",
        created_at="2026-12-01T00:00:00+00:00",
        user_id=user_id,
        mining_state="mined",
        mined_payload={"initiatives": [{"title": "mined thing"}]},
    )


def _seed_intake(env) -> dict:
    """The DEC-4 footprint (mirrors the #590 fixture): the
    owner's imported record, another user's own record, a
    cross-owner claim standing on the owner's agent quoting the
    owner's transcript, render jobs, and both sidecars."""
    agents_db = env.dir / "agents.db"
    root = env.dir / "zenaf_home"
    root.mkdir(exist_ok=True)

    store1 = AgentStore(db_path=agents_db, user_id=USER)
    store1.save(_agent("agent-u1", USER, "Visitor Agent"))
    store1.save_claims(
        "agent-u1",
        [
            ReviewClaim(
                id="agent-u1:insight:0",
                claim_type="value_inference",
                title="A value",
                evidence="visitor: hello",
                inference="the visitor values candor",
                user_note="visitor's own note",
                readback_visitor_response="affirmed",
                readback_seat_outcome="retained",
                readback_original_claim="first impression text",
            )
        ],
    )
    store1.close()

    store2 = AgentStore(db_path=agents_db, user_id=OTHER)
    store2.save(_agent("agent-u2", OTHER, "Other Agent"))
    store2.save_claims(
        "agent-u2",
        [ReviewClaim(id="agent-u2:insight:0", claim_type="value_inference",
                     title="Other", evidence="other evidence",
                     inference="other")],
    )
    store2.save_claims(
        "agent-u1",
        [ReviewClaim(id="agent-u1:cross:0", claim_type="value_inference",
                     title="Cross", evidence="visitor: hello",
                     inference="derived from visitor transcript",
                     user_note="U2's own note")],
    )
    store2.close()

    jobs = RenderJobStore(db_path=root / "agent_intake_render_jobs.db")
    j1 = jobs.create("https://example.com/share/1", agent_id="agent-u1",
                     user_id=USER)
    jobs.complete(j1.id, "visitor: hello\nexternal agent: long answer",
                  user_id=USER)
    jobs.set_result(j1.id, "agent-u1", json.dumps({"initiatives": []}))
    j2 = jobs.create("https://example.com/share/2", agent_id="agent-u1",
                     user_id=OTHER)
    jobs.set_result(j2.id, "agent-u1",
                    json.dumps({"initiatives": [{"title": "x"}]}))

    corr_lines = [
        json.dumps({"agent_id": "agent-u1", "original": {"kind": "skill"},
                    "correction": {"kind": "talent"}, "ts": 1}),
        json.dumps({"agent_id": "agent-u2", "original": {"kind": "skill"},
                    "correction": {"kind": "project"}, "ts": 2}),
        json.dumps({"note": "unattributed legacy line", "ts": 3}),
    ]
    (root / "agent_intake_corrections.jsonl").write_text(
        "\n".join(corr_lines) + "\n", encoding="utf-8"
    )
    usage_lines = [
        json.dumps({"ts": 1, "user_id": USER, "provider": "meta",
                    "key_source": "server_env", "operation": "intake"}),
        json.dumps({"ts": 2, "user_id": OTHER, "provider": "meta",
                    "key_source": "server_env", "operation": "intake"}),
    ]
    (root / "agent_intake_usage.jsonl").write_text(
        "\n".join(usage_lines) + "\n", encoding="utf-8"
    )
    return {
        "agents_db": agents_db,
        "root": root,
        "corr_lines": corr_lines,
        "usage_lines": usage_lines,
        "job_other": j2.id,
    }


def _seed_development(store: DevelopmentStore, user: str, tag: str) -> None:
    store.register_authorship("mentor", user)
    state = store.mint_character_state(
        character_id="mentor",
        author_id=user,
        content={"material": [f"{tag} state material"]},
    )
    store.add_perspective_material(
        character_id="mentor",
        author_id=user,
        body=f"{tag} perspective body",
        character_state_id=state["id"],
    )


# ---------------------------------------------------------------------
# Fixture environment: all twelve stores on temp files.
# ---------------------------------------------------------------------


class Env:
    def __init__(self, tmp_path):
        self.dir = Path(tmp_path)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.istore = IdentityStore(db_path=self.dir / "identity.db")
        identity_service.issue_license(owner_id=USER, store=self.istore)
        self.license_id = self.istore.get_license().license_id
        self.nstore = NarrativeStore(db_path=self.dir / "narrative.db")
        self.ostore = ObservationStore(db_path=self.dir / "observations.db")
        self.pdb = self.dir / "signals.db"
        self.pstore = PresenceStore(db_path=self.pdb)
        self.uploads = self.dir / "uploads"
        self.uploads.mkdir()
        self.log = self.dir / "activity.log"
        self.log.write_text("", encoding="utf-8")
        self.cstore = ConversationStore(db_path=self.dir / "conversations.db")
        self.mstore = MeetingStore(db_path=self.dir / "meetings.db")
        self.ve = ve_storage.open_sqlite_with_ve_pragmas(
            self.dir / "vision_execution.db", check_same_thread=False
        )
        ve_storage.init_db(self.ve)
        self.dev = DevelopmentStore(self.dir / "development.db")
        self.pers_path = self.dir / "profiles.db"
        self.pers = PersonalityStore(db_path=self.pers_path)
        self.prov = ProvenanceStore(self.dir / "provenance.db")
        self.intake = _seed_intake(self)

    def flow(self, **overrides):
        kwargs = dict(
            requesting_user_id=USER,
            identity_store=self.istore,
            narrative_store=self.nstore,
            observation_store=self.ostore,
            presence_store=self.pstore,
            presence_upload_root=self.uploads,
            presence_db_path=self.pdb,
            ve_connection=self.ve,
            development_store=self.dev,
            provenance_store=self.prov,
            conversation_store=self.cstore,
            meeting_store=self.mstore,
            personality_store=self.pers,
            intake_agents_db_path=self.intake["agents_db"],
            intake_zenaf_root=self.intake["root"],
            log_path=self.log,
            owner_resolver=lambda: USER,
        )
        kwargs.update(overrides)
        return run_erasure_flow(**kwargs)

    def populate_all(self):
        """Material for the owner in every one of the twelve
        stores (identity's material is the license + scope grant
        itself, issued at construction)."""
        self.pstore.create_session(
            ImportSession(session_id="s1", source="chatgpt",
                          file_name="c.json")
        )
        _seed_narrative(self)
        _seed_conversations(self.cstore, USER, "owner")
        _seed_meetings(self.mstore, USER, "owner")
        self.ve.execute(
            "INSERT INTO initiatives (id, user_id, title, created_at, "
            "updated_at) VALUES (?, ?, ?, ?, ?)",
            ("ini-owner", USER, "Own initiative", NOW, NOW),
        )
        self.ve.commit()
        self.log.write_text(
            json.dumps({
                "id": "ev-owner-1", "type": "task_created",
                "entity_type": "task", "entity_id": "task-1",
                "related_entity_id": None, "actor": USER,
                "source": "test", "detail": "owner event",
                "created_at": NOW,
            }) + "\n",
            encoding="utf-8",
        )
        _seed_development(self.dev, USER, "owner")
        _seed_personality(self.pers_path, USER, "owner")
        self.prov.create_artifact(
            creator_user_id=USER, custodian_user_id=USER, title="alpha"
        )


@pytest.fixture()
def env(tmp_path):
    return Env(tmp_path)


# ---------------------------------------------------------------------
# Prior generations byte-preserved
# ---------------------------------------------------------------------


def test_prior_coverage_texts_byte_preserved():
    texts = {
        "coverage/1": COVERAGE_STATEMENT,
        "coverage/2": COVERAGE_STATEMENT_V2,
        "coverage/3": COVERAGE_STATEMENT_V3,
        "coverage/4": COVERAGE_STATEMENT_V4,
        "coverage/5": COVERAGE_STATEMENT_V5,
    }
    for cid, expected_sha in _PRESERVED_COVERAGE_SHA256.items():
        digest = hashlib.sha256(texts[cid].encode("utf-8")).hexdigest()
        assert digest == expected_sha, cid
        assert erasure_mod.COVERAGE_STATEMENTS[cid] == texts[cid]
    assert erasure_mod.COVERAGE_STATEMENTS["coverage/6"] == COVERAGE_STATEMENT_V6


def test_earlier_manifests_preserved():
    assert erasure_mod.SCOPE_S_STORES_V1 == (
        "presence", "narrative", "observations", "identity",
    )
    assert erasure_mod.SCOPE_S_STORES_V2 == (
        "presence", "narrative", "observations", "vision_execution",
        "identity",
    )
    assert erasure_mod.SCOPE_S_STORES_V3 == (
        "presence", "narrative", "observations", "vision_execution",
        "activity", "identity",
    )
    assert erasure_mod.SCOPE_S_STORES_V4 == (
        "presence", "narrative", "observations", "vision_execution",
        "activity", "development", "identity",
    )
    assert erasure_mod.SCOPE_S_STORES_V5 == (
        "presence", "narrative", "observations", "vision_execution",
        "activity", "development", "provenance", "identity",
    )
    assert erasure_mod.SCOPE_S_STORES_V6 == TWELVE_STORES
    assert erasure_mod.SCOPE_S_STORES[-1] == "identity"
    gens = erasure_mod._GENERATIONS
    assert gens["delete:execute/1.5"] == (
        "1.5", erasure_mod.SCOPE_S_STORES_V5, "coverage/5",
    )
    assert gens["delete:execute/1.6"] == (
        "1.6", erasure_mod.SCOPE_S_STORES_V6, "coverage/6",
    )
    # Current-generation pointers, advanced at the /1.7 landing
    # (DEC-2 derivative closure), again at the /1.8 landing
    # (consent-preservation amendment), again at the /1.9
    # landing (ISP workspace join), and again at the /1.10
    # landing (consolidated erasure correction): fresh
    # operations bind the twenty-one-store generation under
    # coverage/10.
    assert erasure_mod.OPERATION_TOKEN == "delete:execute/1.10"
    assert erasure_mod.COVERAGE_ID == "coverage/10"


def test_coverage6_dispositions():
    text = COVERAGE_STATEMENT_V6
    # The claims sentence is gone: it is no longer true.
    assert "conversations, meetings, and claims" not in text
    # Erased side names the new stores and their derivatives.
    for phrase in (
        "your conversations",
        "uploaded-document record",
        "your meetings (meeting state, encounter records, and meeting "
        "archives)",
        "your personality record (profile versions, candidates, "
        "snapshots, seat weights, and settings)",
        "your agent-intake record",
    ):
        assert phrase in text, phrase
    # The intake field-grain truth, in the held sentence's register.
    assert "never silently deleted and never silently kept" in text
    assert "cannot be attributed" in text
    # Kept sentences: account infrastructure, journal split,
    # exported material, backups.
    assert "account infrastructure (sessions, credentials" in text
    assert "journal" in text and "separate store" in text
    assert "already" in text and "exported by you" in text
    assert "backups or snapshots" in text
    # Honesty rule: no derivative completeness beyond /1.6.
    assert "chalk" not in text.lower()


def test_standing_1_5_operation_keeps_its_own_binding(env):
    """A standing /1.5 operation resumes under /1.5: its own
    token, eight-store manifest and coverage/5 — never widened
    to /1.6 mid-life."""
    _seed_narrative(env)
    env.prov.create_artifact(
        creator_user_id=USER, custodian_user_id=USER, title="alpha"
    )
    readset = dict(
        identity_store=env.istore,
        narrative_store=env.nstore,
        observation_store=env.ostore,
        presence_store=env.pstore,
        presence_upload_root=env.uploads,
        presence_db_path=env.pdb,
        ve_connection=env.ve,
        activity_log_path=env.log,
        development_store=env.dev,
        provenance_store=env.prov,
    )
    stores_v5 = erasure_mod.SCOPE_S_STORES_V5
    fingerprint = erasure_mod._compute_fingerprint(USER, stores_v5, **readset)
    cov_sha = hashlib.sha256(COVERAGE_STATEMENT_V5.encode("utf-8")).hexdigest()
    binding = dict(
        scope_token=erasure_mod.OPERATION_TOKEN_V1_5,
        scope_version="1.5",
        coverage_id="coverage/5",
        coverage_sha256=cov_sha,
        source_fingerprint=fingerprint,
    )
    operation_id = "op-standing15"
    boundary = "2026-12-07T00:00:00+00:00"
    erasure_mod._save_operation_row(
        env.istore,
        license_id=env.license_id,
        operation_id=operation_id,
        status="opened",
        covered_user=USER,
        erased_at=boundary,
        stores={name: "not-attempted" for name in stores_v5},
        counts={},
        **binding,
    )
    erasure_mod._run_classification_phase(
        identity_store=env.istore,
        license_id=env.license_id,
        operation_id=operation_id,
        covered_user=USER,
        erased_at=boundary,
        stores_status={name: "not-attempted" for name in stores_v5},
        bound_fingerprint=fingerprint,
        binding=binding,
        readset=readset,
        stores=stores_v5,
    )
    receipt = env.flow()
    assert set(receipt.summary["stores"]) == set(stores_v5)
    assert all(
        s == "verified" for s in receipt.summary["stores"].values()
    )
    assert receipt.summary["coverage"] == COVERAGE_STATEMENT_V5
    records = read_operation_records(env.istore, USER)
    assert records.completed is not None
    assert records.completed.scope == "delete:execute/1.5"
    assert records.completed.coverage_id == "coverage/5"


# ---------------------------------------------------------------------
# Full /1.6 end-to-end
# ---------------------------------------------------------------------


def test_full_1_6_end_to_end(env):
    # Fresh operations bind the CURRENT generation: since the
    # /1.10 consolidated erasure correction landed, that is
    # the twenty-one-store generation under coverage/10 (the
    # binding assertions below were advanced openly at each
    # landing; the /1.6 standing shape is pinned in
    # test_erasure_generation_1_7.py). The recount assertions
    # still pin the four Step-2 stores this file exists for,
    # under the current generation.
    env.populate_all()
    receipt = env.flow()
    stores = receipt.summary["stores"]
    assert tuple(stores) == (
        "presence", "narrative", "observations", "conversations",
        "meetings", "chalk", "followthrough", "feedback",
        "vision_execution", "activity", "development",
        "personality", "agent_intake", "isp_docgen",
        "palace_layout", "twigs", "you_profile", "pipeline",
        "build_room", "provenance",
        "identity",
    )
    assert all(status == "verified" for status in stores.values()), stores
    assert receipt.summary["coverage"] == erasure_mod.COVERAGE_STATEMENT_V10
    records = read_operation_records(env.istore, USER)
    assert records.completed is not None
    assert records.completed.scope == "delete:execute/1.10"
    assert records.completed.scope_version == "1.10"
    assert records.completed.coverage_id == "coverage/10"
    # Recounts zero in every newly covered store.
    assert env.cstore.erasure_recount(USER)["total"] == 0
    assert env.mstore.erasure_recount(USER)["total"] == 0
    assert env.pers.erasure_recount(USER)["total"] == 0
    intake_recount = ai_erasure.erasure_recount(
        USER,
        agents_db_path=env.intake["agents_db"],
        zenaf_root=env.intake["root"],
    )
    assert intake_recount["determinate_entries"] == 0
    assert env.nstore.erasure_recount(USER)["total"] == 0


# ---------------------------------------------------------------------
# DEC-2 flow-level
# ---------------------------------------------------------------------


def test_dec2_conversations_and_meetings_erased(env):
    _seed_conversations(env.cstore, USER, "owner")
    _seed_conversations(env.cstore, OTHER, "other")
    _seed_meetings(env.mstore, USER, "owner")
    _seed_meetings(env.mstore, OTHER, "other")
    _seed_narrative(env)
    other_conv_before = env.cstore.erasure_census(OTHER)
    other_meet_before = env.mstore.erasure_census(OTHER)

    receipt = env.flow()
    assert receipt.summary["stores"]["conversations"] == "verified"
    assert receipt.summary["stores"]["meetings"] == "verified"
    # Conversation + in-store derivatives (summary, upload
    # interpretation) + meeting archives: all erased.
    conv_recount = env.cstore.erasure_recount(USER)
    assert conv_recount["total"] == 0
    assert conv_recount["thread_state"] == 0
    assert conv_recount["upload_interpretations"] == 0
    meet_recount = env.mstore.erasure_recount(USER)
    assert meet_recount["total"] == 0
    assert meet_recount["meeting_archives"] == 0
    # Narrative derivatives erased under their own step.
    assert env.nstore.erasure_recount(USER)["total"] == 0
    # The other user's rows stand.
    assert env.cstore.erasure_census(OTHER) == other_conv_before
    assert env.mstore.erasure_census(OTHER) == other_meet_before


def test_meeting_rows_read_before_meetings_step(env):
    """Ordering pin for the survivor audit: the flow reads the
    meeting rows before the step phase erases them, and an
    operation whose narrative material traces to a meeting
    still verifies end-to-end."""
    calls: list[str] = []

    class RecordingMeetingStore(MeetingStore):
        def meetings_for(self, user_id):
            calls.append("meetings_for")
            return super().meetings_for(user_id)

        def erase_user_material(self, user_id):
            calls.append("erase_user_material")
            return super().erase_user_material(user_id)

    mstore = RecordingMeetingStore(db_path=env.dir / "meetings2.db")
    _seed_meetings(mstore, USER, "owner")
    # Narrative material tracing to the meeting: a thread plus a
    # meeting-scoped observable whose meeting_key resolves
    # through the meeting row in the survivor audit.
    thread = env.nstore.create_thread(
        USER,
        title="meeting thread",
        evidence_refs=[SourceRef(kind="event", ref_id="ev-seed")],
    )
    env.nstore.propose_reading(
        USER,
        thread.id,
        author="steward",
        reading={"tensions": ["from the meeting"]},
        evidence_refs=[SourceRef(kind="event", ref_id="ev-seed")],
    )
    env.nstore.sync_meeting_observables(
        USER,
        [
            {
                "kind": "impression_unanswered",
                "signal_key": "meeting-mentor-1",
                "evidence_refs": [thread.id],
                "detail": {"meeting_key": "meeting-mentor-1"},
            }
        ],
    )
    receipt = env.flow(meeting_store=mstore)
    assert calls.index("meetings_for") < calls.index("erase_user_material")
    assert receipt.summary["stores"]["meetings"] == "verified"
    assert receipt.summary["stores"]["narrative"] == "verified"
    assert mstore.erasure_recount(USER)["total"] == 0


# ---------------------------------------------------------------------
# DEC-3 flow-level
# ---------------------------------------------------------------------


def test_dec3_personality_erased_canonical_untouched(env):
    _seed_personality(env.pers_path, USER, "owner")
    _seed_personality(env.pers_path, OTHER, "other")
    other_before = env.pers.export_user_material(OTHER)
    canonical_before = _canonical_digest()

    receipt = env.flow()
    assert receipt.summary["stores"]["personality"] == "verified"
    recount = env.pers.erasure_recount(USER)
    assert recount["total"] == 0
    for table in (
        "profile_versions", "profile_candidates", "seat_weights",
        "personality_settings", "profile_snapshots",
    ):
        assert recount[table] == 0, table
    # Another visitor's material untouched; canonical definitions
    # (code constants outside the DB) byte-identical.
    assert env.pers.export_user_material(OTHER) == other_before
    assert _canonical_digest() == canonical_before


# ---------------------------------------------------------------------
# DEC-4 flow-level
# ---------------------------------------------------------------------


def test_dec4_intake_field_grain(env):
    receipt = env.flow()
    assert receipt.summary["stores"]["agent_intake"] == "verified"
    kwargs = {
        "agents_db_path": env.intake["agents_db"],
        "zenaf_root": env.intake["root"],
    }
    # The imported conversational record erased, NOT held: no
    # determinate disposition remains, and the owner's agents,
    # claims and render jobs are gone outright.
    recount = ai_erasure.erasure_recount(USER, **kwargs)
    assert recount["determinate_entries"] == 0
    export = ai_erasure.export_user_material(USER, **kwargs)
    assert export["connected_agents"] == []
    assert export["render_jobs"] == []

    conn = sqlite3.connect(str(env.intake["agents_db"]))
    conn.row_factory = sqlite3.Row
    try:
        # The cross-owner claim stands, detached and redacted:
        # the other user's own fields (title, user_note) stand;
        # the visitor-derived fields are cleared.
        row = conn.execute(
            "SELECT * FROM review_claims WHERE claim_id = ?",
            ("agent-u1:cross:0",),
        ).fetchone()
        assert row is not None
        assert row["agent_id"] == ""
        assert row["evidence"] == ""
        assert row["inference"] == ""
        assert row["user_note"] == "U2's own note"
        assert row["title"] == "Cross"
        # The other user's own agent + claim untouched.
        assert conn.execute(
            "SELECT COUNT(*) FROM connected_agents WHERE agent_id = ?",
            ("agent-u2",),
        ).fetchone()[0] == 1
        assert conn.execute(
            "SELECT COUNT(*) FROM review_claims WHERE claim_id = ?",
            ("agent-u2:insight:0",),
        ).fetchone()[0] == 1
    finally:
        conn.close()

    # The other user's render job stands, detached from the
    # erased agent (its mined result cleared with the reference).
    jobs = RenderJobStore(
        db_path=env.intake["root"] / "agent_intake_render_jobs.db"
    )
    other_job = jobs.get(env.intake["job_other"])
    assert other_job is not None
    assert other_job.agent_id is None
    assert other_job.result_mined is None

    # Sidecars: the owner's lines gone; the other user's and the
    # unattributed lines preserved byte-for-byte, in order.
    corr_after = (
        env.intake["root"] / "agent_intake_corrections.jsonl"
    ).read_text(encoding="utf-8").splitlines()
    assert corr_after == env.intake["corr_lines"][1:]
    usage_after = (
        env.intake["root"] / "agent_intake_usage.jsonl"
    ).read_text(encoding="utf-8").splitlines()
    assert usage_after == env.intake["usage_lines"][1:]


# ---------------------------------------------------------------------
# DEC-1 untouched
# ---------------------------------------------------------------------


def test_dec1_ve_classification_as_amended():
    """DEC-1 stood open at the /1.6 landing, and this pin
    recorded the landed covered-table tuple exactly, so no VE
    classification change could ever ride along silently. The
    consent-preservation amendment (founder's ruling
    2026-12-07) is the ruled DEC-1 change: the two permission
    tables leave the covered tuple for the preserved class.
    The pin now records the amended tuple, on the same
    discipline — any further silent change breaks it."""
    import subprocess
    import sys

    out = subprocess.run(
        [sys.executable, "-c",
         "from local_ai.vision_execution.storage import "
         "ERASURE_COVERED_TABLES; print(len(ERASURE_COVERED_TABLES))"],
        capture_output=True, text=True,
        cwd=str(Path(__file__).resolve().parent.parent),
    )
    assert out.returncode == 0
    # The tuple's size as amended (the pre-amendment landed
    # tuple had 45 entries; the amendment removes exactly the
    # two permission tables) — if a VE classification change
    # ever rides along, this pin fails.
    assert int(out.stdout.strip()) == VE_COVERED_TABLES_AMENDED_COUNT
    digest = hashlib.sha256(
        json.dumps(list(ve_storage.ERASURE_COVERED_TABLES)).encode("utf-8")
    ).hexdigest()
    assert digest == VE_COVERED_TABLES_AMENDED_SHA256


VE_COVERED_TABLES_AMENDED_COUNT = 43
VE_COVERED_TABLES_AMENDED_SHA256 = "70ad7e27f10126bcaa1686f2f339abdc46508e7236ab30470c4b201f42bce2f0"

"""Governance Completion Step 2 derivative closure — generation
delete:execute/1.7 acceptance tests (founder ruling DEC-2's
derivative clause, 2026-12-07: "erasure must not silently leave
erased personal intelligence active through surviving
derivatives").

The fifteen-store generation: chalk, followthrough and feedback
— the three conversation-derivative stores coverage/6 honestly
did not claim — join the manifest under coverage/7, in the
lineage's established pattern. Hermetic: temp stores only, no
live record is touched, no model calls.

Pins:

- prior generations byte-preserved: coverage/1–/6 texts (by
  digest), every earlier manifest, and a standing /1.6 operation
  still binds its own token/manifest/coverage, executes over
  its twelve stores, and does NOT touch the three derivative
  stores (no silent widening of a standing operation);
- a fresh operation binds delete:execute/1.7 + coverage/7 and
  the fifteen-store manifest, identity last;
- full /1.7 end-to-end over populated temp stores: receipt binds
  the generation, recounts zero in the three derivative stores,
  every store verified, another user's rows in the three stores
  untouched, and the verbatim derivative content (commitment
  source quotes, feedback notes, chalk marks) gone from the
  files;
- store-level: each derivative store's schema is fully
  classified (the governance test fails on any unclassified
  table), boundary participation is exposed, erase is
  all-and-only the owner's, and takeout export keys equal the
  erasure classification (export/erasure parity).
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pytest

from local_ai.conversation.chalk_store import (
    CHALK_ERASURE_RETAINED_GLOBAL_TABLES,
    CHALK_ERASURE_USER_TABLES,
    ChalkStore,
)
from local_ai.conversation.meeting import MeetingStore
from local_ai.conversation.store import ConversationStore
from local_ai.development.store import DevelopmentStore
from local_ai.feedback.store import (
    FEEDBACK_ERASURE_RETAINED_GLOBAL_TABLES,
    FEEDBACK_ERASURE_USER_TABLES,
    FeedbackStore,
)
from local_ai.fellowship.observations import ObservationStore
from local_ai.followthrough.store import (
    FOLLOWTHROUGH_ERASURE_RETAINED_GLOBAL_TABLES,
    FOLLOWTHROUGH_ERASURE_USER_TABLES,
    FollowthroughStore,
)
from local_ai.identity import erasure as erasure_mod
from local_ai.identity import service as identity_service
from local_ai.identity.erasure import (
    COVERAGE_STATEMENT,
    COVERAGE_STATEMENT_V2,
    COVERAGE_STATEMENT_V3,
    COVERAGE_STATEMENT_V4,
    COVERAGE_STATEMENT_V5,
    COVERAGE_STATEMENT_V6,
    COVERAGE_STATEMENT_V7,
    COVERAGE_STATEMENT_V8,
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

USER = "gen17-owner"
OTHER = "gen17-other"
NOW = "2026-12-07T00:00:00+00:00"

FIFTEEN_STORES = (
    "presence",
    "narrative",
    "observations",
    "conversations",
    "meetings",
    "chalk",
    "followthrough",
    "feedback",
    "vision_execution",
    "activity",
    "development",
    "personality",
    "agent_intake",
    "provenance",
    "identity",
)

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

# Digests of the preserved coverage texts (coverage/1–/7),
# computed from the landed statements: a wording change to any
# earlier statement breaks these pins, as the registry's
# append-only rule requires.
_PRESERVED_COVERAGE_SHA256 = {
    "coverage/1": "6952dc368ec7928e76e2d30603f93c673d4d3e8ea20f573d1267dc3baaf94648",
    "coverage/2": "43c2e0bdc56e839a573c6debb5ed75ef7cafe13e4c1f44217cafed771d2d07c2",
    "coverage/3": "80e528f260d72e79d7f6f6c7fb1caeb8fbc1995fc3546547874ee0a85ed8ead1",
    "coverage/4": "4f10e550fc845234739cac6530df38b9e58a0f60e6bc0ce5863401514b283850",
    "coverage/5": "c4eb1726684750ae82b07d7351b309a56ab3782ec47eef10c6933dfad586a22e",
    "coverage/6": "c1d1d6fc1a11c8b35a083e2756d6a364c415be7d38741f3184ce93fcf7f7d4be",
    "coverage/7": "3ab7cf13f9ab654560e0f7d205a0d0b59991230eae1414d286268b6bbb74a7a1",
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


def _seed_meetings(store: MeetingStore, user: str, tag: str) -> None:
    row = store.create(user, "mentor", 1)
    store.archive_run(
        user, "mentor", 1, row, [{"role": "user", "body": f"{tag} words"}]
    )


def _seed_personality(db_path: Path, user: str, tag: str) -> None:
    store = PersonalityStore(db_path=db_path, user_id=user)
    try:
        candidate = ProfileCandidate(
            candidate_id=f"pc_{tag}_pending",
            user_id=user,
            strand_key="self",
            ops=[
                CandidateOp(
                    op="add", field="heuristics", value=f"{tag} heuristic"
                )
            ],
            source="manual",
            confidence=0.8,
            rationale=f"{tag} rationale",
            created_at=datetime.now(timezone.utc),
        )
        store.propose(candidate)
        store.set_weight_overrides({"self": 0.7})
    finally:
        store.close()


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


def _seed_chalk(store: ChalkStore, user: str, tag: str) -> None:
    store.record_drawing(
        user_id=user,
        conversation_id=f"conv-{tag}",
        title=f"{tag} drawing",
        space={"w": 100, "h": 80},
        marks=[{"kind": "sigil", "glyph": f"{tag}GLYPH"}],
    )


def _seed_followthrough(store: FollowthroughStore, user: str, tag: str) -> None:
    store.create_commitment(
        user,
        f"{tag} commitment text",
        source_quote=f"{tag} verbatim words",
    )
    store.create_nudge(
        user, "stale_task", "task", f"task-{tag}", "low", f"{tag} why text"
    )
    store.set_growth("task", f"task-{tag}", user, "growing")
    store.log_event(user, "nudge_created", detail=f"{tag} detail")


def _seed_feedback(store: FeedbackStore, user: str, tag: str) -> None:
    store.add_feedback(
        user,
        f"resp-{tag}",
        f"conv-{tag}",
        "weaver",
        5,
        ["clear"],
        f"{tag} private note",
    )


# ---------------------------------------------------------------------
# Fixture environment: all fifteen stores on temp files.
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
        self.chalk = ChalkStore(self.dir / "chalk.db")
        self.ft = FollowthroughStore(self.dir / "followthrough.db")
        self.fb = FeedbackStore(self.dir / "feedback.db")
        self.ve = ve_storage.open_sqlite_with_ve_pragmas(
            self.dir / "vision_execution.db", check_same_thread=False
        )
        ve_storage.init_db(self.ve)
        self.dev = DevelopmentStore(self.dir / "development.db")
        self.pers_path = self.dir / "profiles.db"
        self.pers = PersonalityStore(db_path=self.pers_path)
        self.prov = ProvenanceStore(self.dir / "provenance.db")
        self.intake_agents_db = self.dir / "agents.db"
        self.intake_root = self.dir / "zenaf_home"
        self.intake_root.mkdir(exist_ok=True)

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
            chalk_store=self.chalk,
            followthrough_store=self.ft,
            feedback_store=self.fb,
            intake_agents_db_path=self.intake_agents_db,
            intake_zenaf_root=self.intake_root,
            log_path=self.log,
            owner_resolver=lambda: USER,
        )
        kwargs.update(overrides)
        return run_erasure_flow(**kwargs)

    def populate_all(self):
        """Material for the owner in the covered stores (identity's
        material is the license + scope grant itself, issued at
        construction; agent intake stands empty in this fixture —
        its DEC-4 behaviour is pinned by the /1.6 suite)."""
        self.pstore.create_session(
            ImportSession(session_id="s1", source="chatgpt",
                          file_name="c.json")
        )
        _seed_narrative(self)
        _seed_conversations(self.cstore, USER, "owner")
        _seed_meetings(self.mstore, USER, "owner")
        _seed_chalk(self.chalk, USER, "owner")
        _seed_chalk(self.chalk, OTHER, "other")
        _seed_followthrough(self.ft, USER, "owner")
        _seed_followthrough(self.ft, OTHER, "other")
        _seed_feedback(self.fb, USER, "owner")
        _seed_feedback(self.fb, OTHER, "other")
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
        "coverage/6": COVERAGE_STATEMENT_V6,
        "coverage/7": COVERAGE_STATEMENT_V7,
    }
    for cid, expected_sha in _PRESERVED_COVERAGE_SHA256.items():
        digest = hashlib.sha256(texts[cid].encode("utf-8")).hexdigest()
        assert digest == expected_sha, cid
        assert erasure_mod.COVERAGE_STATEMENTS[cid] == texts[cid]
    assert erasure_mod.COVERAGE_STATEMENTS["coverage/8"] == COVERAGE_STATEMENT_V8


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
    assert erasure_mod.SCOPE_S_STORES_V7 == FIFTEEN_STORES
    assert erasure_mod.SCOPE_S_STORES[-1] == "identity"
    gens = erasure_mod._GENERATIONS
    assert gens["delete:execute/1.5"] == (
        "1.5", erasure_mod.SCOPE_S_STORES_V5, "coverage/5",
    )
    assert gens["delete:execute/1.6"] == (
        "1.6", erasure_mod.SCOPE_S_STORES_V6, "coverage/6",
    )
    assert gens["delete:execute/1.7"] == (
        "1.7", erasure_mod.SCOPE_S_STORES_V7, "coverage/7",
    )
    assert gens["delete:execute/1.8"] == (
        "1.8", erasure_mod.SCOPE_S_STORES_V7, "coverage/8",
    )
    # Current-generation pointers, advanced at the /1.8 landing
    # (consent-preservation amendment), again at the /1.9
    # landing (ISP workspace join), and again at the /1.10
    # landing (consolidated erasure correction): fresh
    # operations bind the twenty-one-store generation under
    # coverage/10.
    assert erasure_mod.OPERATION_TOKEN == "delete:execute/1.10"
    assert erasure_mod.COVERAGE_ID == "coverage/10"


def test_coverage7_dispositions():
    text = COVERAGE_STATEMENT_V7
    # Erased side names the three derivative stores and the
    # verbatim content the follow-through record carries.
    for phrase in (
        "your chalk drawings (the marks made in your conversations)",
        "your follow-through record (your commitments "
        "— including the words of yours they quote — nudges, growth "
        "states, and engine events)",
        "your response feedback (the ratings, checks, and notes "
        "you left on responses)",
    ):
        assert phrase in text, phrase
    # Kept sentences: account infrastructure, the held sentence,
    # the journal split, exported material, backups.
    assert "account infrastructure (sessions, credentials" in text
    assert "never silently deleted and never silently kept" in text
    assert "journal" in text and "separate store" in text
    assert "already" in text and "exported by you" in text
    assert "backups or snapshots" in text
    # Structural pin: coverage/7 is coverage/6 plus exactly the
    # three erased-side insertions — no earlier sentence moved.
    insertion = (
        "your chalk drawings (the marks made in your "
        "conversations), your follow-through record (your commitments "
        "— including the words of yours they quote — nudges, growth "
        "states, and engine events), your response feedback (the "
        "ratings, checks, and notes you left on responses), "
    )
    assert text.replace(insertion, "") == COVERAGE_STATEMENT_V6


def test_standing_1_6_operation_keeps_its_own_binding(env):
    """A standing /1.6 operation resumes under /1.6: its own
    token, twelve-store manifest and coverage/6 — never widened
    to /1.7 mid-life, and the three derivative stores are NOT
    touched by it (their material stands, exactly as coverage/6
    honestly did not claim them)."""
    _seed_narrative(env)
    _seed_chalk(env.chalk, USER, "owner")
    _seed_followthrough(env.ft, USER, "owner")
    _seed_feedback(env.fb, USER, "owner")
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
        conversation_store=env.cstore,
        meeting_store=env.mstore,
        personality_store=env.pers,
        agent_intake_kwargs=dict(
            agents_db_path=env.intake_agents_db,
            zenaf_root=env.intake_root,
        ),
    )
    stores_v6 = erasure_mod.SCOPE_S_STORES_V6
    fingerprint = erasure_mod._compute_fingerprint(USER, stores_v6, **readset)
    cov_sha = hashlib.sha256(COVERAGE_STATEMENT_V6.encode("utf-8")).hexdigest()
    binding = dict(
        scope_token=erasure_mod.OPERATION_TOKEN_V1_6,
        scope_version="1.6",
        coverage_id="coverage/6",
        coverage_sha256=cov_sha,
        source_fingerprint=fingerprint,
    )
    operation_id = "op-standing16"
    boundary = "2026-12-07T00:00:00+00:00"
    erasure_mod._save_operation_row(
        env.istore,
        license_id=env.license_id,
        operation_id=operation_id,
        status="opened",
        covered_user=USER,
        erased_at=boundary,
        stores={name: "not-attempted" for name in stores_v6},
        counts={},
        **binding,
    )
    erasure_mod._run_classification_phase(
        identity_store=env.istore,
        license_id=env.license_id,
        operation_id=operation_id,
        covered_user=USER,
        erased_at=boundary,
        stores_status={name: "not-attempted" for name in stores_v6},
        bound_fingerprint=fingerprint,
        binding=binding,
        readset=readset,
        stores=stores_v6,
    )
    receipt = env.flow()
    assert set(receipt.summary["stores"]) == set(stores_v6)
    assert all(
        s == "verified" for s in receipt.summary["stores"].values()
    )
    assert receipt.summary["coverage"] == COVERAGE_STATEMENT_V6
    records = read_operation_records(env.istore, USER)
    assert records.completed is not None
    assert records.completed.scope == "delete:execute/1.6"
    assert records.completed.coverage_id == "coverage/6"
    # The derivative stores stand untouched under /1.6.
    assert env.chalk.erasure_recount(USER)["total"] == 1
    assert env.ft.erasure_recount(USER)["total"] == 4
    assert env.fb.erasure_recount(USER)["total"] == 1


# ---------------------------------------------------------------------
# Full /1.7 end-to-end
# ---------------------------------------------------------------------


def _file_contains(db_path: Path, needle: str) -> bool:
    conn = sqlite3.connect(str(db_path))
    try:
        tables = [
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' "
                "AND name NOT LIKE 'sqlite_%'"
            ).fetchall()
        ]
        for table in tables:
            for row in conn.execute(f"SELECT * FROM {table}").fetchall():
                if needle in repr(row):
                    return True
        return False
    finally:
        conn.close()


def test_full_1_7_end_to_end(env):
    # Fresh operations bind the CURRENT generation: since the
    # /1.10 consolidated erasure correction landed, that is
    # the twenty-one-store generation under coverage/10 (the
    # binding assertions below were advanced openly at each
    # landing; the /1.7 standing shape is pinned in
    # test_erasure_generation_1_9.py). The recount assertions
    # still pin the three derivative stores this file exists
    # for, under the current generation.
    env.populate_all()
    receipt = env.flow()
    stores = receipt.summary["stores"]
    assert tuple(stores) == FIFTEEN_STORES[:13] + (
        "isp_docgen", "palace_layout", "twigs", "you_profile",
        "pipeline", "build_room",
    ) + FIFTEEN_STORES[13:]
    assert all(status == "verified" for status in stores.values()), stores
    assert receipt.summary["coverage"] == erasure_mod.COVERAGE_STATEMENT_V10
    records = read_operation_records(env.istore, USER)
    assert records.completed is not None
    assert records.completed.scope == "delete:execute/1.10"
    assert records.completed.scope_version == "1.10"
    assert records.completed.coverage_id == "coverage/10"
    # Recounts zero in the three derivative stores for the owner;
    # the other user's rows stand untouched.
    assert env.chalk.erasure_recount(USER)["total"] == 0
    assert env.ft.erasure_recount(USER)["total"] == 0
    assert env.fb.erasure_recount(USER)["total"] == 0
    assert env.chalk.erasure_recount(OTHER)["total"] == 1
    assert env.ft.erasure_recount(OTHER)["total"] == 4
    assert env.fb.erasure_recount(OTHER)["total"] == 1
    # Receipt counts name the erased derivative rows.
    assert receipt.summary["chalk_rows"] == 1
    assert receipt.summary["followthrough_rows"] == 4
    assert receipt.summary["feedback_rows"] == 1
    # The verbatim derivative content is gone from the files;
    # the other user's content remains.
    assert not _file_contains(env.dir / "chalk.db", "ownerGLYPH")
    assert _file_contains(env.dir / "chalk.db", "otherGLYPH")
    assert not _file_contains(env.dir / "followthrough.db", "owner verbatim words")
    assert _file_contains(env.dir / "followthrough.db", "other verbatim words")
    assert not _file_contains(env.dir / "feedback.db", "owner private note")
    assert _file_contains(env.dir / "feedback.db", "other private note")


# ---------------------------------------------------------------------
# Store-level governance: classification completeness, boundary
# participation, erase all-and-only the owner, export parity.
# ---------------------------------------------------------------------


def _schema_tables(store) -> set[str]:
    with store._lock:
        rows = store._conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' "
            "AND name NOT LIKE 'sqlite_%'"
        ).fetchall()
    return {r[0] for r in rows}


def _snapshot(store, user: str) -> dict[str, list]:
    out: dict[str, list] = {}
    tables = list(store.erasure_census(user)["tables"])
    with store._lock:
        for table in tables:
            rows = store._conn.execute(
                f"SELECT * FROM {table} WHERE user_id = ? ORDER BY rowid",
                (user,),
            ).fetchall()
            out[table] = [tuple(r) for r in rows]
    return out


_DERIVATIVE_STORES = (
    (ChalkStore, CHALK_ERASURE_USER_TABLES,
     CHALK_ERASURE_RETAINED_GLOBAL_TABLES, _seed_chalk, "chalk.db"),
    (FollowthroughStore, FOLLOWTHROUGH_ERASURE_USER_TABLES,
     FOLLOWTHROUGH_ERASURE_RETAINED_GLOBAL_TABLES, _seed_followthrough,
     "followthrough.db"),
    (FeedbackStore, FEEDBACK_ERASURE_USER_TABLES,
     FEEDBACK_ERASURE_RETAINED_GLOBAL_TABLES, _seed_feedback, "feedback.db"),
)


@pytest.mark.parametrize(
    "store_cls,tables,retained,seed,filename", _DERIVATIVE_STORES
)
def test_derivative_schema_fully_classified(
    tmp_path, store_cls, tables, retained, seed, filename
):
    store = store_cls(tmp_path / filename)
    classified = set(tables) | set(retained)
    assert _schema_tables(store) == classified
    # Every classified table is actually in the schema (no stale names).
    assert set(tables) <= _schema_tables(store)
    store.close()


@pytest.mark.parametrize(
    "store_cls,tables,retained,seed,filename", _DERIVATIVE_STORES
)
def test_derivative_boundary_participation_exposed(
    tmp_path, store_cls, tables, retained, seed, filename
):
    store = store_cls(tmp_path / filename)
    assert store.boundary_state is not None
    assert isinstance(store._conn, sqlite3.Connection)
    store.close()


@pytest.mark.parametrize(
    "store_cls,tables,retained,seed,filename", _DERIVATIVE_STORES
)
def test_derivative_erase_all_and_only_owner(
    tmp_path, store_cls, tables, retained, seed, filename
):
    store = store_cls(tmp_path / filename)
    seed(store, USER, "owner")
    seed(store, OTHER, "other")
    other_before = _snapshot(store, OTHER)

    census = store.erasure_census(USER)
    assert census["actionable"] == sum(census["tables"].values())
    assert all(n >= 1 for n in census["tables"].values())

    counts = store.erase_user_material(USER)
    assert set(counts) == set(tables)
    assert counts == census["tables"]

    recount = store.erasure_recount(USER)
    assert recount["total"] == 0
    assert all(recount[t] == 0 for t in tables)
    # The other user is byte-identical, and a second erase is a
    # clean no-op.
    assert _snapshot(store, OTHER) == other_before
    assert all(n == 0 for n in store.erase_user_material(USER).values())
    store.close()


@pytest.mark.parametrize(
    "store_cls,tables,retained,seed,filename", _DERIVATIVE_STORES
)
def test_derivative_export_erasure_parity(
    tmp_path, store_cls, tables, retained, seed, filename
):
    """Takeout/erasure parity (Step 1 sections ↔ /1.7
    enumeration): the export's families are exactly the erasure
    classification's tables, for a populated and an empty user
    alike."""
    store = store_cls(tmp_path / filename)
    seed(store, USER, "owner")
    seed(store, OTHER, "other")
    export = store.export_user_material(USER)
    assert set(export) == set(tables)
    assert all(len(rows) >= 1 for rows in export.values())
    assert "other" not in repr(export)
    empty = store.export_user_material("nobody")
    assert set(empty) == set(tables)
    assert all(rows == [] for rows in empty.values())
    store.close()


@pytest.mark.parametrize(
    "store_cls,tables,retained,seed,filename", _DERIVATIVE_STORES
)
def test_derivative_empty_store_clean_noop(
    tmp_path, store_cls, tables, retained, seed, filename
):
    store = store_cls(tmp_path / filename)
    census = store.erasure_census("nobody")
    assert census["actionable"] == 0
    assert all(n == 0 for n in census["tables"].values())
    assert all(n == 0 for n in store.erase_user_material("nobody").values())
    assert store.erasure_recount("nobody")["total"] == 0
    store.vacuum()
    store.close()

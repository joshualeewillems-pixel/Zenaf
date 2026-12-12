"""ISP workspace join — generation delete:execute/1.9 acceptance
tests (founder ruling 2026-12-10 §VII: the ISP document
workspace store's omission from the erasure manifest "is an
independent integrity and confidentiality defect; its
correction is authorized and proceeds independently of Council
integration... do not establish a parallel erasure subsystem").

The sixteen-store generation: the docgen workspace store
(projects, uploaded source material and its washed text, the
restoration token maps, drafts including archived drafts,
workspace discussion history, dispatch resolutions and proposal
records) joins the manifest under coverage/9, in the lineage's
established pattern — a new protocol generation, the store's
own classification at table grain, its own census/erase/recount
primitives under the flow's caller-owned boundary. Hermetic:
temp stores only, no live record is touched, no model calls.

Pins:

- prior generations byte-preserved: coverage/1–/8 texts (by
  digest), every earlier manifest (the fifteen-store manifest
  preserved as SCOPE_S_STORES_V7), and a standing /1.8
  operation still binds its own token/manifest/coverage,
  executes over its fifteen stores, and does NOT touch the
  workspace store (no silent widening of a standing operation);
- a fresh operation binds delete:execute/1.9 + coverage/9 and
  the sixteen-store manifest — isp_docgen after agent_intake
  and before provenance, identity last — and the eligibility
  registry binds the same generation;
- coverage/9 is coverage/8's text with exactly one erased-side
  insertion naming the workspace record; nothing on the
  not-erased side moved;
- full /1.9 end-to-end over populated temp stores with the
  workspace holding EVERY record class (project, washed input,
  refused input, token map, draft, discussion messages,
  dispatch resolution): receipt binds the generation, the
  workspace recounts zero, every store verified, another
  user's workspace rows untouched, and the erased content is
  gone from the workspace file's bytes;
- store-level: the docgen schema is fully classified (the
  governance test fails on any unclassified table), boundary
  participation is exposed, erase is all-and-only the owner's,
  idempotent, and ordered token-maps-first; the census never
  decodes a token map; an erase inside a boundary that rolls
  back leaves every row standing (atomic, resumable);
- a missing workspace database completes the flow and is
  never created by it;
- recurrence guard: every durable store module in local_ai is
  accounted for in the contract's durable-storage register —
  the guard reads the register (no parallel accounting list
  lives in this suite) — so the next store cannot be silently
  missed the way this one was.

Landing note (the lineage's discipline, applied at the /1.10
landing): this suite's pins for the CURRENT generation —
the fresh-operation binding, the current manifest and
coverage pointers — track the current generation
(delete:execute/1.10, coverage/10, twenty-one stores), while
its /1.9 pins (the sixteen-store manifest preserved as
SCOPE_S_STORES_V8, the /1.9 generation entry, coverage/9's
text and dispositions, the standing-operation disciplines)
are preserved exactly.
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pytest

from local_ai.conversation.chalk_store import ChalkStore
from local_ai.conversation.meeting import MeetingStore
from local_ai.conversation.store import ConversationStore
from local_ai.development.store import DevelopmentStore
from local_ai.feedback.store import FeedbackStore
from local_ai.fellowship.observations import ObservationStore
from local_ai.followthrough.store import FollowthroughStore
from local_ai.identity import erasure as erasure_mod
from local_ai.identity import service as identity_service
from local_ai.identity.boundary import StoreBoundary
from local_ai.identity.erasure import (
    COVERAGE_STATEMENT,
    COVERAGE_STATEMENT_V2,
    COVERAGE_STATEMENT_V3,
    COVERAGE_STATEMENT_V4,
    COVERAGE_STATEMENT_V5,
    COVERAGE_STATEMENT_V6,
    COVERAGE_STATEMENT_V7,
    COVERAGE_STATEMENT_V8,
    COVERAGE_STATEMENT_V9,
    COVERAGE_STATEMENT_V10,
    run_erasure_flow,
)
from local_ai.identity.store import IdentityStore
from local_ai.isp_docgen.store import (
    DOCGEN_ERASURE_RETAINED_GLOBAL_TABLES,
    DOCGEN_ERASURE_USER_TABLES,
    DOCGEN_USER_KEY_COLUMNS,
    DocGenStore,
)
from local_ai.narrative.eligibility import (
    _GENERATION_TOKENS,
    read_operation_records,
)
from local_ai.narrative.refs import SourceRef
from local_ai.narrative.store import NarrativeStore
from local_ai.personality.schema import CandidateOp, ProfileCandidate
from local_ai.personality.store import PersonalityStore
from local_ai.presence_ingest.schema import ImportSession
from local_ai.presence_ingest.store import PresenceStore
from local_ai.provenance.store import ProvenanceStore
from local_ai.vision_execution import storage as ve_storage

USER = "gen19-owner"
OTHER = "gen19-other"
NOW = "2026-12-10T00:00:00+00:00"

SIXTEEN_STORES = (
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
    "isp_docgen",
    "provenance",
    "identity",
)

FIFTEEN_STORES = SIXTEEN_STORES[:13] + SIXTEEN_STORES[14:]

#: The current (twenty-one-store) manifest: the sixteen above
#: with the /1.10 correction stores inserted after isp_docgen
#: and before provenance.
TWENTY_ONE_STORES = (
    SIXTEEN_STORES[:14]
    + ("palace_layout", "twigs", "you_profile", "pipeline", "build_room")
    + SIXTEEN_STORES[14:]
)

# Digests of the preserved coverage texts (coverage/1–/8),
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
    "coverage/8": "3deeab8b1e80be2971022281129796916e242279386695a85ee4c3dea10a272d",
}


def _install_fake_fernet(monkeypatch):
    """Reversible, key-bound stand-in for cryptography.fernet,
    for environments where the real package (a production
    dependency) is not installed — the test_isp_docgen.py
    pattern, copied so this file stands alone."""
    import base64
    import sys
    import types

    class InvalidToken(Exception):
        pass

    class _FakeFernet:
        def __init__(self, key):
            raw = base64.urlsafe_b64decode(key)
            if len(raw) != 32:
                raise ValueError(
                    "Fernet key must be 32 url-safe base64 bytes"
                )
            self._raw = raw

        @classmethod
        def generate_key(cls):
            return base64.urlsafe_b64encode(
                hashlib.sha256(b"docgen-test-fernet-key").digest()
            )

        def _stream(self, n):
            out, counter = b"", 0
            while len(out) < n:
                out += hashlib.sha256(
                    self._raw + counter.to_bytes(4, "big")
                ).digest()
                counter += 1
            return out

        def encrypt(self, data):
            stream = self._stream(len(data))
            body = bytes(b ^ s for b, s in zip(data, stream))
            return (
                b"FAKEFERNET1"
                + hashlib.sha256(self._raw).digest()[:8]
                + body
            )

        def decrypt(self, token):
            head = b"FAKEFERNET1"
            fingerprint = hashlib.sha256(self._raw).digest()[:8]
            if not token.startswith(head) or (
                token[len(head):len(head) + 8] != fingerprint
            ):
                raise InvalidToken("bad token")
            body = token[len(head) + 8:]
            stream = self._stream(len(body))
            return bytes(b ^ s for b, s in zip(body, stream))

    pkg = types.ModuleType("cryptography")
    pkg.__path__ = []
    sub = types.ModuleType("cryptography.fernet")
    sub.Fernet = _FakeFernet
    sub.InvalidToken = InvalidToken
    monkeypatch.setitem(sys.modules, "cryptography", pkg)
    monkeypatch.setitem(sys.modules, "cryptography.fernet", sub)


@pytest.fixture(autouse=True)
def _docgen_settings_key(monkeypatch):
    """Token maps are stored encrypted at rest via the app's
    settings-encryption helper (Fernet). Pin a test-only key
    through the env var the helper honours so store writes can
    encrypt (the test_isp_docgen.py pattern)."""
    try:
        from cryptography.fernet import Fernet
    except ImportError:
        _install_fake_fernet(monkeypatch)
        from cryptography.fernet import Fernet
    monkeypatch.setenv(
        "ZENAF_SETTINGS_ENCRYPTION_KEY", Fernet.generate_key().decode()
    )
    monkeypatch.setattr(ve_storage, "_settings_key_cache", None)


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


#: Rows one seeded docgen project holds, per classified table.
#: ``docgen_settings`` is account-level configuration, not project
#: material — a seeded project holds no settings row (0).
DOCGEN_SEED_ROWS = {
    "projects": 1,
    "token_maps": 1,
    "inputs": 2,
    "drafts": 1,
    "messages": 2,
    "dispatch_resolutions": 1,
    "identity_links": 0,
    "docgen_settings": 0,
}
DOCGEN_SEED_TOTAL = sum(DOCGEN_SEED_ROWS.values())


def _seed_docgen(store: DocGenStore, user: str, tag: str) -> dict:
    """One project holding EVERY record class the workspace
    keeps: the project row, a washed input and a refused input,
    a restoration token map, a draft, founder + system
    discussion messages, and a dispatch resolution. The
    returned dict carries the generated ``map_id`` alongside
    the project row."""
    project = store.create_project(user, f"{tag} person", ["ILS", "TDS"])
    pid = project["id"]
    map_id = store.add_token_map(pid, {"PERSON_1": f"{tag} Real Name"})
    store.add_input(
        pid,
        filename=f"{tag}.txt",
        input_type="prev-isp",
        period="current",
        source="upload",
        historical=False,
        status="washed",
        refusal_reasons=[],
        washed_text=f"{tag} washed body [[PERSON_1]] marker",
        map_id=map_id,
        trace={},
    )
    store.add_input(
        pid,
        filename=f"{tag}-refused.txt",
        input_type="other",
        period="current",
        source="upload",
        historical=False,
        status="refused",
        refusal_reasons=[f"{tag} refusal reason"],
        washed_text=None,
        map_id=None,
        trace={},
    )
    store.save_draft(
        pid,
        "ILS",
        sections=[
            {
                "key": "intro",
                "title": "Introduction",
                "body": f"{tag} draft body",
                "status": "complete",
            }
        ],
        questions={},
        origin="manual",
    )
    store.add_message(
        pid, role="founder", washed_text=f"{tag} founder words"
    )
    store.add_message(
        pid, role="system", washed_text=f"{tag} assistant words"
    )
    store.add_dispatch_resolution(
        pid,
        kind="generation",
        service="ILS",
        record={"outcome": "refused", "refusal_reasons": [f"{tag} reason"]},
    )
    project["map_id"] = map_id
    return project


# ---------------------------------------------------------------------
# Fixture environment: all sixteen stores on temp files.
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
        self.docgen = DocGenStore(self.dir / "isp_docgen.db")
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
            docgen_store=self.docgen,
            intake_agents_db_path=self.intake_agents_db,
            intake_zenaf_root=self.intake_root,
            log_path=self.log,
            owner_resolver=lambda: USER,
        )
        kwargs.update(overrides)
        return run_erasure_flow(**kwargs)

    def populate_all(self):
        self.pstore.create_session(
            ImportSession(
                session_id="s1", source="chatgpt", file_name="c.json"
            )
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
            json.dumps(
                {
                    "id": "ev-owner-1",
                    "type": "task_created",
                    "entity_type": "task",
                    "entity_id": "task-1",
                    "related_entity_id": None,
                    "actor": USER,
                    "source": "test",
                    "detail": "owner event",
                    "created_at": NOW,
                }
            )
            + "\n",
            encoding="utf-8",
        )
        _seed_development(self.dev, USER, "owner")
        _seed_personality(self.pers_path, USER, "owner")
        self.prov.create_artifact(
            creator_user_id=USER, custodian_user_id=USER, title="alpha"
        )
        _seed_docgen(self.docgen, USER, "owner")
        _seed_docgen(self.docgen, OTHER, "other")


@pytest.fixture()
def env(tmp_path):
    return Env(tmp_path)


# ---------------------------------------------------------------------
# Prior generations byte-preserved; the new generation's binding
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
        "coverage/8": COVERAGE_STATEMENT_V8,
    }
    for cid, expected_sha in _PRESERVED_COVERAGE_SHA256.items():
        digest = hashlib.sha256(texts[cid].encode("utf-8")).hexdigest()
        assert digest == expected_sha, cid
        assert erasure_mod.COVERAGE_STATEMENTS[cid] == texts[cid]
    assert erasure_mod.COVERAGE_STATEMENTS["coverage/9"] == COVERAGE_STATEMENT_V9


def test_earlier_manifests_preserved():
    assert erasure_mod.SCOPE_S_STORES_V7 == FIFTEEN_STORES
    # The sixteen-store manifest is preserved exactly as the
    # /1.9 generation's binding (SCOPE_S_STORES_V8).
    assert erasure_mod.SCOPE_S_STORES_V8 == SIXTEEN_STORES
    gens = erasure_mod._GENERATIONS
    assert gens["delete:execute/1.7"] == (
        "1.7",
        erasure_mod.SCOPE_S_STORES_V7,
        "coverage/7",
    )
    assert gens["delete:execute/1.8"] == (
        "1.8",
        erasure_mod.SCOPE_S_STORES_V7,
        "coverage/8",
    )
    assert gens["delete:execute/1.9"] == (
        "1.9",
        erasure_mod.SCOPE_S_STORES_V8,
        "coverage/9",
    )
    assert gens["delete:execute/1.10"] == (
        "1.10",
        erasure_mod.SCOPE_S_STORES,
        "coverage/10",
    )
    # The current manifest: twenty-one stores, the workspace
    # after agent_intake, the five correction stores after the
    # workspace and before provenance, identity last.
    assert erasure_mod.SCOPE_S_STORES == TWENTY_ONE_STORES
    names = list(erasure_mod.SCOPE_S_STORES)
    assert names.index("isp_docgen") == names.index("agent_intake") + 1
    assert names.index("palace_layout") == names.index("isp_docgen") + 1
    assert names.index("build_room") == names.index("provenance") - 1
    assert names[-1] == "identity"
    # Current-generation pointers: fresh operations bind /1.10
    # under coverage/10.
    assert erasure_mod.OPERATION_TOKEN == "delete:execute/1.10"
    assert erasure_mod.OPERATION_SCOPE_VERSION == "1.10"
    assert erasure_mod.COVERAGE_ID == "coverage/10"
    # The eligibility registry binds the same generations.
    assert _GENERATION_TOKENS["delete:execute/1.10"] == {
        "scope_version": "1.10",
        "stores": frozenset(TWENTY_ONE_STORES),
    }
    assert _GENERATION_TOKENS["delete:execute/1.9"] == {
        "scope_version": "1.9",
        "stores": frozenset(SIXTEEN_STORES),
    }
    assert _GENERATION_TOKENS["delete:execute/1.8"]["stores"] == frozenset(
        FIFTEEN_STORES
    )


def test_coverage9_dispositions():
    text = COVERAGE_STATEMENT_V9
    # Erased side names the workspace record and every class in
    # it, including the token maps and the archived drafts.
    for phrase in (
        "your ISP document workspace "
        "record (your document projects, the source material you "
        "uploaded and the washed text held from it, the restoration "
        "token maps, your drafts — including archived drafts — the "
        "discussion history held in the workspace, and the workspace's "
        "dispatch resolutions and proposal records)",
    ):
        assert phrase in text, phrase
    # Structural pin: coverage/9 is coverage/8 plus exactly the
    # one erased-side insertion — no earlier sentence moved, and
    # nothing on the not-erased side changed (the workspace
    # store holds no account infrastructure, no permission
    # state, and no other user's records, so no new held-rows
    # sentence was needed).
    insertion = (
        "your ISP document workspace record (your document "
        "projects, the source material you uploaded and the washed "
        "text held from it, the restoration token maps, your "
        "drafts — including archived drafts — the discussion "
        "history held in the workspace, and the workspace's "
        "dispatch resolutions and proposal records), "
    )
    assert text.replace(insertion, "") == COVERAGE_STATEMENT_V8
    assert "journal" in text and "separate store" in text
    assert "backups or snapshots" in text


def test_standing_1_8_operation_does_not_touch_docgen(env):
    """A standing /1.8 operation resumes under /1.8: its own
    token, fifteen-store manifest and coverage/8 — never
    widened to /1.9 mid-life, and the workspace store is NOT
    touched by it (its material stands, exactly as coverage/8
    honestly did not claim it)."""
    _seed_narrative(env)
    _seed_docgen(env.docgen, USER, "owner")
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
    stores_v7 = erasure_mod.SCOPE_S_STORES_V7
    fingerprint = erasure_mod._compute_fingerprint(USER, stores_v7, **readset)
    cov_sha = hashlib.sha256(
        COVERAGE_STATEMENT_V8.encode("utf-8")
    ).hexdigest()
    binding = dict(
        scope_token=erasure_mod.OPERATION_TOKEN_V1_8,
        scope_version="1.8",
        coverage_id="coverage/8",
        coverage_sha256=cov_sha,
        source_fingerprint=fingerprint,
    )
    operation_id = "op-standing18"
    boundary = "2026-12-10T00:00:00+00:00"
    erasure_mod._save_operation_row(
        env.istore,
        license_id=env.license_id,
        operation_id=operation_id,
        status="opened",
        covered_user=USER,
        erased_at=boundary,
        stores={name: "not-attempted" for name in stores_v7},
        counts={},
        **binding,
    )
    erasure_mod._run_classification_phase(
        identity_store=env.istore,
        license_id=env.license_id,
        operation_id=operation_id,
        covered_user=USER,
        erased_at=boundary,
        stores_status={name: "not-attempted" for name in stores_v7},
        bound_fingerprint=fingerprint,
        binding=binding,
        readset=readset,
        stores=stores_v7,
    )
    receipt = env.flow()
    assert set(receipt.summary["stores"]) == set(stores_v7)
    assert "isp_docgen" not in receipt.summary["stores"]
    assert all(
        s == "verified" for s in receipt.summary["stores"].values()
    )
    assert receipt.summary["coverage"] == COVERAGE_STATEMENT_V8
    records = read_operation_records(env.istore, USER)
    assert records.completed is not None
    assert records.completed.scope == "delete:execute/1.8"
    assert records.completed.coverage_id == "coverage/8"
    # The workspace store stands untouched under /1.8.
    assert env.docgen.erasure_recount(USER)["total"] == DOCGEN_SEED_TOTAL


# ---------------------------------------------------------------------
# Full /1.9 end-to-end
# ---------------------------------------------------------------------


def test_full_1_9_end_to_end(env):
    env.populate_all()
    # The token map's plaintext never reaches the file (it is
    # encrypted at rest); the washed content does.
    raw_before = (env.dir / "isp_docgen.db").read_bytes()
    assert b"owner Real Name" not in raw_before
    assert b"owner washed body" in raw_before

    receipt = env.flow()
    stores = receipt.summary["stores"]
    # A fresh operation binds the CURRENT generation (the
    # lineage's landing discipline: /1.10, twenty-one stores,
    # coverage/10 since the consolidated correction landed);
    # the workspace assertions below are this suite's own.
    assert tuple(stores) == TWENTY_ONE_STORES
    assert all(status == "verified" for status in stores.values()), stores
    assert receipt.summary["coverage"] == COVERAGE_STATEMENT_V10
    records = read_operation_records(env.istore, USER)
    assert records.completed is not None
    assert records.completed.scope == "delete:execute/1.10"
    assert records.completed.scope_version == "1.10"
    assert records.completed.coverage_id == "coverage/10"
    # The workspace recounts zero for the owner — every record
    # class — and the receipt names the erased row count.
    recount = env.docgen.erasure_recount(USER)
    assert recount["total"] == 0
    assert all(recount[t] == 0 for t in DOCGEN_ERASURE_USER_TABLES)
    assert receipt.summary["isp_docgen_rows"] == DOCGEN_SEED_TOTAL
    assert receipt.summary["isp_docgen_remaining"] == 0
    # The other user's workspace stands untouched, in full.
    other = env.docgen.erasure_recount(OTHER)
    assert other["total"] == DOCGEN_SEED_TOTAL
    assert other == {**DOCGEN_SEED_ROWS, "total": DOCGEN_SEED_TOTAL}
    # The restoration capability is gone with the maps.
    assert env.docgen.list_projects(USER) == []
    # The erased content is gone from the file's bytes (the
    # flow's VACUUM reclaimed the pages); the other user's
    # content remains.
    raw_after = (env.dir / "isp_docgen.db").read_bytes()
    for marker in (
        b"owner washed body",
        b"owner draft body",
        b"owner founder words",
        b"owner assistant words",
        b"owner refusal reason",
    ):
        assert marker not in raw_after, marker
    assert b"other washed body" in raw_after
    # A second invocation is the standing completion: nothing
    # re-executes, the workspace stays at zero.
    second = env.flow()
    assert second.summary["stores"]["isp_docgen"] == "verified"
    assert env.docgen.erasure_recount(USER)["total"] == 0


def test_missing_docgen_database_creates_nothing(env, tmp_path):
    missing = Path(tmp_path) / "no-such-dir" / "isp_docgen.db"
    receipt = env.flow(docgen_store=None, docgen_db_path=missing)
    assert receipt.summary["stores"]["isp_docgen"] == "verified"
    assert receipt.summary["isp_docgen_rows"] == 0
    assert not missing.exists()


# ---------------------------------------------------------------------
# Store-level governance: classification completeness, boundary
# participation, erase all-and-only the owner, ordering,
# idempotence, census purity, boundary atomicity.
# ---------------------------------------------------------------------


def _schema_tables(store) -> set[str]:
    with store._lock:
        rows = store._conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' "
            "AND name NOT LIKE 'sqlite_%'"
        ).fetchall()
    return {r[0] for r in rows}


def _docgen_snapshot(store: DocGenStore, user: str) -> dict[str, list]:
    """Every row belonging to one user, per classified table,
    scoped by the store's own key-column mapping (user-keyed
    tables directly, project-keyed tables through the owner's
    projects)."""
    out: dict[str, list] = {}
    project_ids = [p["id"] for p in store.list_projects(user)]
    with store._lock:
        for table in DOCGEN_ERASURE_USER_TABLES:
            if DOCGEN_USER_KEY_COLUMNS[table] == "user_id":
                rows = store._conn.execute(
                    f"SELECT * FROM {table} WHERE user_id = ? "
                    "ORDER BY rowid",
                    (user,),
                ).fetchall()
            else:
                marks = ",".join("?" for _ in project_ids) or "NULL"
                rows = store._conn.execute(
                    f"SELECT * FROM {table} WHERE project_id IN "
                    f"({marks}) ORDER BY rowid",
                    tuple(project_ids),
                ).fetchall()
            out[table] = [tuple(r) for r in rows]
    return out


def test_docgen_schema_fully_classified(tmp_path):
    store = DocGenStore(tmp_path / "isp_docgen.db")
    classified = set(DOCGEN_ERASURE_USER_TABLES) | set(
        DOCGEN_ERASURE_RETAINED_GLOBAL_TABLES
    )
    assert _schema_tables(store) == classified
    assert set(DOCGEN_ERASURE_USER_TABLES) <= _schema_tables(store)
    # The retained-global set is empty by classification: every
    # table in this store is the covered user's own material.
    assert DOCGEN_ERASURE_RETAINED_GLOBAL_TABLES == {}
    store.close()


def test_docgen_boundary_participation_exposed(tmp_path):
    store = DocGenStore(tmp_path / "isp_docgen.db")
    assert store.boundary_state is not None
    assert isinstance(store._conn, sqlite3.Connection)
    store.close()


def test_docgen_erase_all_and_only_owner(tmp_path):
    store = DocGenStore(tmp_path / "isp_docgen.db")
    seeded = _seed_docgen(store, USER, "owner")
    _seed_docgen(store, OTHER, "other")
    other_before = _docgen_snapshot(store, OTHER)
    # The seeded map restores before the erase (the capability
    # whose destruction the erase must prove).
    assert store.get_token_map_json(seeded["map_id"]) == {
        "PERSON_1": "owner Real Name"
    }

    census = store.erasure_census(USER)
    assert census["tables"] == DOCGEN_SEED_ROWS
    assert census["content"] == DOCGEN_SEED_ROWS
    assert census["actionable"] == DOCGEN_SEED_TOTAL
    assert all(
        len(ids) == DOCGEN_SEED_ROWS[t]
        for t, ids in census["ids"].items()
    )

    counts = store.erase_user_material(USER)
    assert counts == DOCGEN_SEED_ROWS

    recount = store.erasure_recount(USER)
    assert recount["total"] == 0
    assert all(recount[t] == 0 for t in DOCGEN_ERASURE_USER_TABLES)
    # The restoration capability is gone with the map row.
    assert store.get_token_map_json(seeded["map_id"]) is None
    # The other user is byte-identical, and a second erase is a
    # clean no-op (idempotent).
    assert _docgen_snapshot(store, OTHER) == other_before
    assert all(n == 0 for n in store.erase_user_material(USER).values())
    store.close()


def test_docgen_erase_deletes_token_maps_first(tmp_path):
    """Ordering (review trap): the token maps — the restoration
    capability itself, the most sensitive artifact in the
    store — are deleted before any other table."""
    store = DocGenStore(tmp_path / "isp_docgen.db")
    _seed_docgen(store, USER, "owner")
    statements: list[str] = []
    store._conn.set_trace_callback(statements.append)
    try:
        store.erase_user_material(USER)
    finally:
        store._conn.set_trace_callback(None)
    deletes = [
        s for s in statements if s.lstrip().upper().startswith("DELETE")
    ]
    tables_in_order = [
        re.search(r"FROM\s+(\w+)", s, re.IGNORECASE).group(1)
        for s in deletes
    ]
    assert tables_in_order[0] == "token_maps"
    assert tables_in_order[-1] == "projects"
    assert set(tables_in_order) == set(DOCGEN_ERASURE_USER_TABLES)
    store.close()


def test_docgen_census_never_decodes_token_maps(tmp_path):
    """The census counts rows only: a token map whose payload
    cannot be decoded (corrupt, or a key that no longer opens
    it) still counts — classification and the gate never need
    the plaintext."""
    store = DocGenStore(tmp_path / "isp_docgen.db")
    project = _seed_docgen(store, USER, "owner")
    with store._lock:
        store._conn.execute(
            "UPDATE token_maps SET map_json = ? WHERE project_id = ?",
            ("not-json-not-an-envelope", project["id"]),
        )
        store._conn.commit()
    census = store.erasure_census(USER)
    assert census["tables"]["token_maps"] == 1
    assert store.erasure_recount(USER)["token_maps"] == 1
    # And the erase still destroys the undecodable row.
    counts = store.erase_user_material(USER)
    assert counts["token_maps"] == 1
    store.close()


def test_docgen_erase_inside_rolled_back_boundary_leaves_everything(tmp_path):
    """Atomicity (review trap): an erase executed inside the
    flow's caller-owned boundary that is marked rollback-only
    leaves every row standing — a mid-run failure cannot leave
    a partial erasure behind, and a resume re-runs the step
    against the intact store."""
    store = DocGenStore(tmp_path / "isp_docgen.db")
    _seed_docgen(store, USER, "owner")
    from local_ai.identity.boundary import BoundaryRefused

    with pytest.raises(BoundaryRefused):
        with StoreBoundary(store.boundary_state, store._conn) as boundary:
            store.erase_user_material(USER)
            boundary.mark_rollback_only("simulated mid-run failure")
    # The rollback completed before the refusal was raised:
    # every row stands, exactly as before the step.
    assert store.erasure_recount(USER)["total"] == DOCGEN_SEED_TOTAL
    # The re-run erases cleanly.
    assert store.erase_user_material(USER) == DOCGEN_SEED_ROWS
    assert store.erasure_recount(USER)["total"] == 0
    store.close()


def test_docgen_empty_store_clean_noop(tmp_path):
    store = DocGenStore(tmp_path / "isp_docgen.db")
    census = store.erasure_census("nobody")
    assert census["actionable"] == 0
    assert all(n == 0 for n in census["tables"].values())
    assert all(n == 0 for n in store.erase_user_material("nobody").values())
    assert store.erasure_recount("nobody")["total"] == 0
    store.vacuum()
    store.close()


# ---------------------------------------------------------------------
# Recurrence guard: every durable store module is accounted for
# in the contract's durable-storage register
# ---------------------------------------------------------------------

#: The guard reads the contract (founder's consolidated
#: determinations 2026-12-10 §§VI–VII): store classifications
#: live in ``erasure.DURABLE_STORAGE_REGISTER`` — this suite
#: keeps NO parallel accounting list (the /1.9 landing kept
#: one here; the /1.10 register reform moved the accounting
#: into the contract, where the guard now reads it). Discovery
#: is by module shape (a *Store class or a DEFAULT_DB_PATH);
#: every discovered module must be claimed by a register entry,
#: and the register itself must validate — classifications in
#: the four classes, covered stores exactly the manifest,
#: retention exceptions carrying basis/scope/citation, gaps
#: carrying the §VII fields and none expired. Persistence the
#: shape cannot see (vision_execution's function-based store,
#: the activity JSONL, the build-room file store) is claimed
#: in the register by name, with its shape recorded there.

_STORE_CLASS_RE = re.compile(r"^class\s+(\w+Store)\s*[:(]", re.MULTILINE)
_DEFAULT_PATH_RE = re.compile(r"^DEFAULT_DB_PATH\s*[:=]", re.MULTILINE)


def _discover_store_modules() -> set[str]:
    root = Path(__file__).resolve().parent.parent / "local_ai"
    found: set[str] = set()
    for path in root.rglob("*.py"):
        if "__pycache__" in path.parts:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        classes = [
            name
            for name in _STORE_CLASS_RE.findall(text)
            if not name.startswith("_")
        ]
        if classes or _DEFAULT_PATH_RE.search(text):
            found.add(path.relative_to(root.parent).as_posix())
    return found


def test_every_durable_store_module_is_accounted():
    discovered = _discover_store_modules()
    register = erasure_mod.DURABLE_STORAGE_REGISTER
    claimed_modules = {
        module
        for entry in register.values()
        for module in entry["modules"]
    }
    # No store module drifts unaccounted (the isp_docgen miss,
    # mechanized): an unclassified discovery fails the guard.
    assert discovered <= claimed_modules, (
        f"unaccounted store modules: "
        f"{sorted(discovered - claimed_modules)}"
    )
    # The register itself stands under its own rules (§§VI–VII).
    assert erasure_mod.validate_durable_storage_register() == []
    # Every manifest store is claimed by a covered entry.
    covered = {
        entry["store"]
        for entry in register.values()
        if entry["classification"] == "erasure-covered"
    }
    assert covered == set(erasure_mod.SCOPE_S_STORES)
    # The workspace store specifically is covered, not named
    # as a gap — and so are the /1.10 correction stores and the
    # build room.
    for store_name in (
        "isp_docgen",
        "palace_layout",
        "twigs",
        "you_profile",
        "pipeline",
        "build_room",
    ):
        assert register[store_name]["classification"] == "erasure-covered"

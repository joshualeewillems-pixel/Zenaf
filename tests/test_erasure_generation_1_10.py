"""Consolidated erasure correction — generation
delete:execute/1.10 acceptance tests (founder's consolidated
erasure determinations 2026-12-10 §§I, II, VI, VII, with the
Build Room inclusion directed by §§IV–VI of the founder's
determinations on its classification).

The twenty-one-store generation: the four stores the
consolidated omissions examination found outside every
manifest — palace_layout (derived layout geometry keyed to
vision execution projects), twigs (council specialization
offshoots derived from approved presence signals), you_profile
(the per-seat echo records: private names, avatar references,
snapshot pointers), and pipeline (the journal store: the
visitor's own primary words, their derived taste profile, and
the retained-global marker aggregates) — join the manifest
after isp_docgen and before provenance, and the build room
file store joins beside them under its owner-conditional
mechanism. Coverage/10 extends coverage/9's erased side by one
clause per store and REPLACES the journal sentence with the
record of its supersession. The durable-storage register lives
in the contract; the recurrence guard reads it from there.
Hermetic: temp stores and synthetic store directories only, no
live record is touched, no model calls.

Pins:

- prior generations byte-preserved: coverage/1–/9 texts (by
  digest), every earlier manifest (the sixteen-store manifest
  preserved as SCOPE_S_STORES_V8), and a standing /1.9
  operation still binds its own token/manifest/coverage,
  executes over its sixteen stores, and does NOT touch the
  five new stores (no silent widening of a standing operation);
- a fresh operation binds delete:execute/1.10 + coverage/10
  and the twenty-one-store manifest — the five new stores
  after isp_docgen and before provenance, identity last — and
  the eligibility registry binds the same generation;
- coverage/10 is coverage/9's text with exactly the five
  erased-side insertions and the journal-sentence replacement
  recording the supersession; nothing else moved;
- full /1.10 end-to-end over populated temp stores with every
  record class in the new stores: receipt binds the
  generation, every store verified, the journal text gone and
  its provenance-registry twin gone in the same operation,
  marker_stats standing exactly as seeded (the §II governed
  exception), another user's rows untouched everywhere, and a
  second run a no-op;
- store-level for each new SQLite store: schema fully
  classified, boundary participation exposed, erase all-and-
  only the owner's, idempotent, census counts-only (the
  pipeline census never reads journal text; the palace census
  never parses geometry), an erase inside a rolled-back
  boundary leaves every row standing;
- the pipeline store's defensive classification: a legacy
  taste_observations table, where one exists, erases with the
  account;
- build room: the primitives' census is counts-only and
  creation-free; the erase is derivative-first and strictly
  scoped to the enumerated record classes (unrelated files,
  symlinks out of the directory, and files outside the
  directory are unreachable); a non-owner erasure leaves a
  seeded directory byte-identical with a recorded
  not-applicable outcome; an owner erasure ends at recount
  zero with the survivor audit clean; an interrupted erase
  (a per-file failure injected mid-erase) reports incomplete
  and a re-run completes it;
- the register and the guard: the live register validates;
  the four classes are distinguished with their required
  fields; an expired acknowledged gap fails validation, an
  unclassified entry fails, an incomplete exception fails;
  every discovered store module is claimed by the register.
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pytest

from local_ai.build_room import export as br_export
from local_ai.conversation.chalk_store import ChalkStore
from local_ai.conversation.meeting import MeetingStore
from local_ai.conversation.palace_layout_store import (
    PALACE_LAYOUT_ERASURE_RETAINED_GLOBAL_TABLES,
    PALACE_LAYOUT_ERASURE_USER_TABLES,
    PalaceLayoutStore,
)
from local_ai.conversation.store import ConversationStore
from local_ai.council.twigs import (
    TWIG_ERASURE_RETAINED_GLOBAL_TABLES,
    TWIG_ERASURE_USER_TABLES,
    TwigRecord,
    TwigStore,
)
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
from local_ai.isp_docgen.store import DocGenStore
from local_ai.narrative.eligibility import (
    _GENERATION_TOKENS,
    read_operation_records,
)
from local_ai.narrative.refs import SourceRef
from local_ai.narrative.store import NarrativeStore
from local_ai.personality.schema import CandidateOp, ProfileCandidate
from local_ai.personality.store import PersonalityStore
from local_ai.pipeline.store import (
    PIPELINE_ERASURE_RETAINED_GLOBAL_TABLES,
    PIPELINE_ERASURE_USER_TABLES,
    PipelineStore,
)
from local_ai.presence_ingest.schema import ImportSession
from local_ai.presence_ingest.store import PresenceStore
from local_ai.provenance.store import ProvenanceStore
from local_ai.vision_execution import storage as ve_storage
from local_ai.you_profile.store import (
    YOU_PROFILE_ERASURE_RETAINED_GLOBAL_TABLES,
    YOU_PROFILE_ERASURE_USER_TABLES,
    YouProfileStore,
)

USER = "gen110-owner"
OTHER = "gen110-other"
NOW = "2026-12-10T00:00:00+00:00"

TWENTY_ONE_STORES = (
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
    "palace_layout",
    "twigs",
    "you_profile",
    "pipeline",
    "build_room",
    "provenance",
    "identity",
)

SIXTEEN_STORES = (
    TWENTY_ONE_STORES[:14] + TWENTY_ONE_STORES[19:]
)

# Digests of the preserved coverage texts (coverage/1–/9),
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
    "coverage/9": "fa8488a0e6794b228d4e870b0e969fc94a6679726b8163188a851a07210865e8",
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


def _seed_docgen(store: DocGenStore, user: str, tag: str) -> dict:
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
    project["map_id"] = map_id
    return project


def _layout_record(tag: str) -> dict:
    return {
        "version": 1,
        "scale": 1.5,
        "positions": {f"task-{tag}": [10.0, 20.0]},
        "weights": {f"task-{tag}": 424242.5},
        "lastTransition": {
            "reflow": False,
            "steppedDown": 0,
            "movedRooms": 0,
        },
        "unplaced": [],
    }


def _seed_palace(store: PalaceLayoutStore, user: str, tag: str) -> None:
    store.put_layout(
        user_id=user, project_id=f"proj-{tag}-a", record=_layout_record(tag)
    )
    store.put_layout(
        user_id=user, project_id=f"proj-{tag}-b", record=_layout_record(tag)
    )


def _seed_twigs(store: TwigStore, user: str, tag: str) -> None:
    for suffix, status in (("one", "proposed"), ("two", "approved")):
        store.save(
            TwigRecord(
                twig_id=f"twig-{tag}-{suffix}",
                user_id=user,
                parent_id="guardian",
                domain=f"domain-{tag}-{suffix}",
                domain_label=f"Domain {tag} {suffix}",
                display_name=f"Guardian of {tag} {suffix}",
                strand_weights={"care": 0.9},
                prompt_frame=f"{tag} frame",
                status=status,
                signal_count=25,
                created_at=NOW,
            )
        )


def _seed_you_profile(store: YouProfileStore, user: str, tag: str) -> None:
    store.upsert(
        user,
        "guardian",
        personal_name=f"{tag} Private Name",
        avatar_ref=f"avatar-{tag}",
        current_snapshot_id=f"snap-{tag}",
    )
    store.upsert(user, "weaver", personal_name=f"{tag} Second Name")


def _seed_pipeline(
    store: PipelineStore, user: str, tag: str, artifact_id: str | None = None
) -> None:
    store.create_entry(
        user, f"{tag} journal words the census must never read",
        f"hash-{tag}-1", artifact_id=artifact_id,
    )
    store.create_entry(
        user, f"{tag} second journal entry", f"hash-{tag}-2"
    )
    store.save_taste_profile(user, summary=f"{tag} taste summary")


#: The seeded build-room census, per class (two transcripts,
#: one artifact, one capture, two backup files, two usage
#: lines, the ledger): the directory holds every record class
#: the classification names, including a migration backup set.
BUILD_ROOM_SEED_COUNTS = {
    "transcripts": 2,
    "artifacts": 1,
    "captures": 1,
    "backups": 2,
    "usage_lines": 2,
    "ledger": 1,
}
BUILD_ROOM_SEED_TOTAL = sum(BUILD_ROOM_SEED_COUNTS.values())


def _seed_build_room(store_dir: Path) -> None:
    store_dir.mkdir(parents=True, exist_ok=True)
    (store_dir / "backups" / "20261201-run1").mkdir(
        parents=True, exist_ok=True
    )
    (store_dir / "meeting_aaa111.transcript.json").write_text(
        json.dumps(
            {
                "meeting_id": "aaa111",
                "entries": [
                    {"kind": "convene", "text": "seeded deliberation"}
                ],
            }
        ),
        encoding="utf-8",
    )
    (store_dir / "meeting_aaa111.draft_artifact.json").write_text(
        json.dumps({"meeting_id": "aaa111", "status": "DRAFT_EXPERIMENTAL"}),
        encoding="utf-8",
    )
    (store_dir / "meeting_aaa111.comparison_capture.json").write_text(
        json.dumps({"meeting_id": "aaa111"}), encoding="utf-8"
    )
    (store_dir / "meeting_bbb222.transcript.json").write_text(
        json.dumps({"meeting_id": "bbb222", "entries": []}),
        encoding="utf-8",
    )
    (store_dir / "usage.jsonl").write_text(
        '{"meeting_id": "aaa111", "operation": "generate"}\n'
        '{"meeting_id": "bbb222", "operation": "generate"}\n',
        encoding="utf-8",
    )
    (store_dir / "moneyball_program_ledger.json").write_text(
        json.dumps({"meetings": ["aaa111"]}), encoding="utf-8"
    )
    backup = store_dir / "backups" / "20261201-run1"
    (backup / "meeting_aaa111.draft_artifact.json").write_text(
        json.dumps({"meeting_id": "aaa111", "status": "DRAFT_EXPERIMENTAL"}),
        encoding="utf-8",
    )
    (backup / "manifest.json").write_text(
        json.dumps({"files": ["meeting_aaa111.draft_artifact.json"]}),
        encoding="utf-8",
    )
    # Not records: the transient migration lock, and an
    # unrelated operator file the erase must never reach.
    (store_dir / ".migration.lock").mkdir(exist_ok=True)
    (store_dir / ".migration.lock" / "lock.json").write_text(
        json.dumps({"run_id": "run1", "started_at": NOW}), encoding="utf-8"
    )
    (store_dir / "operator-notes.txt").write_text(
        "unrelated operator notes", encoding="utf-8"
    )


def _dir_snapshot(store_dir: Path) -> dict[str, bytes]:
    """Every file under a directory, bytes keyed by relative
    path — the byte-identity comparison for untouched stores."""
    if not store_dir.is_dir():
        return {}
    return {
        p.relative_to(store_dir).as_posix(): p.read_bytes()
        for p in sorted(store_dir.rglob("*"))
        if p.is_file()
    }


# ---------------------------------------------------------------------
# Fixture environment: all twenty-one stores on temp files.
# ---------------------------------------------------------------------


class Env:
    """``build_room_owner`` is the account id the VE owner row
    carries: USER makes the build-room step applicable to the
    erased account; any other id makes it not applicable."""

    def __init__(self, tmp_path, build_room_owner: str = USER):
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
        self.ve_path = self.dir / "vision_execution.db"
        self.ve = ve_storage.open_sqlite_with_ve_pragmas(
            self.ve_path, check_same_thread=False
        )
        ve_storage.init_db(self.ve)
        # The bootstrapped owner row (init_db backfilled it with
        # a generated id): establish the account the build room
        # operates under, so get_owner_user_id() — resolved by
        # the flow through the module's own connection — returns
        # it. The users row is account infrastructure
        # (ERASURE_EXCLUDED_ACCOUNT_TABLES): the VE step never
        # erases it, so the owner stays resolvable all run long.
        self.ve.execute(
            "UPDATE users SET id = ? WHERE email = ?",
            (build_room_owner, "owner@local.zenaf"),
        )
        self.ve.commit()
        self.dev = DevelopmentStore(self.dir / "development.db")
        self.pers_path = self.dir / "profiles.db"
        self.pers = PersonalityStore(db_path=self.pers_path)
        self.prov = ProvenanceStore(self.dir / "provenance.db")
        self.docgen = DocGenStore(self.dir / "isp_docgen.db")
        self.palace = PalaceLayoutStore(self.dir / "palace_layout.db")
        self.twigs = TwigStore(self.dir / "twigs.db")
        self.youprofile = YouProfileStore(self.dir / "you_profiles.db")
        self.pipeline = PipelineStore(self.dir / "pipeline.db")
        self.brdir = self.dir / "build_room"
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
            palace_layout_store=self.palace,
            twigs_store=self.twigs,
            you_profile_store=self.youprofile,
            pipeline_store=self.pipeline,
            build_room_store_dir=self.brdir,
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
        _seed_palace(self.palace, USER, "owner")
        _seed_palace(self.palace, OTHER, "other")
        _seed_twigs(self.twigs, USER, "owner")
        _seed_twigs(self.twigs, OTHER, "other")
        _seed_you_profile(self.youprofile, USER, "owner")
        _seed_you_profile(self.youprofile, OTHER, "other")
        # The journal's registry twins: one artifact per user,
        # each journal entry pointing at its own twin.
        twin_owner = self.prov.create_artifact(
            creator_user_id=USER, custodian_user_id=USER,
            title="journal-twin-owner",
        )
        twin_other = self.prov.create_artifact(
            creator_user_id=OTHER, custodian_user_id=OTHER,
            title="journal-twin-other",
        )
        self.journal_twin_owner = twin_owner["artifact_id"]
        self.journal_twin_other = twin_other["artifact_id"]
        _seed_pipeline(
            self.pipeline, USER, "owner",
            artifact_id=self.journal_twin_owner,
        )
        _seed_pipeline(
            self.pipeline, OTHER, "other",
            artifact_id=self.journal_twin_other,
        )
        # The retained-global aggregates, as the detector's use
        # leaves them: global counters over the fixed vocabulary.
        self.pipeline.record_suggestion("punchline", accepted=True)
        self.pipeline.record_suggestion("punchline", accepted=False)
        self.pipeline.record_suggestion("heros_journey", accepted=True)
        _seed_build_room(self.brdir)


@pytest.fixture()
def env(tmp_path, monkeypatch):
    """The owner-applicable environment: the erased account IS
    the build room's owner account. The VE module's own
    connection is pointed at the temp database (the codebase's
    fixture discipline for get_owner_user_id)."""
    instance = Env(tmp_path)
    monkeypatch.setattr(ve_storage, "_DB_PATH", instance.ve_path)
    return instance


@pytest.fixture()
def env_nonowner(tmp_path, monkeypatch):
    """The non-owner environment: the build room operates under
    a different account than the one being erased."""
    instance = Env(tmp_path, build_room_owner="build-room-owner")
    monkeypatch.setattr(ve_storage, "_DB_PATH", instance.ve_path)
    return instance


def _marker_stats(store: PipelineStore) -> list[tuple]:
    with store._lock:
        rows = store._conn.execute(
            "SELECT marker, suggestions, accepts FROM marker_stats "
            "ORDER BY marker"
        ).fetchall()
    return [tuple(r) for r in rows]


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
        "coverage/9": COVERAGE_STATEMENT_V9,
    }
    for cid, expected_sha in _PRESERVED_COVERAGE_SHA256.items():
        digest = hashlib.sha256(texts[cid].encode("utf-8")).hexdigest()
        assert digest == expected_sha, cid
        assert erasure_mod.COVERAGE_STATEMENTS[cid] == texts[cid]
    assert erasure_mod.COVERAGE_STATEMENTS["coverage/10"] == (
        COVERAGE_STATEMENT_V10
    )


def test_earlier_manifests_preserved():
    assert erasure_mod.SCOPE_S_STORES_V8 == SIXTEEN_STORES
    gens = erasure_mod._GENERATIONS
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
    # The current manifest: twenty-one stores, the five new
    # stores after isp_docgen and before provenance, identity
    # last.
    assert erasure_mod.SCOPE_S_STORES == TWENTY_ONE_STORES
    names = list(erasure_mod.SCOPE_S_STORES)
    assert names.index("palace_layout") == names.index("isp_docgen") + 1
    assert names.index("twigs") == names.index("palace_layout") + 1
    assert names.index("you_profile") == names.index("twigs") + 1
    assert names.index("pipeline") == names.index("you_profile") + 1
    assert names.index("build_room") == names.index("pipeline") + 1
    assert names.index("build_room") == names.index("provenance") - 1
    assert names[-1] == "identity"
    # Current-generation pointers.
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


#: The five erased-side insertions coverage/10 makes, in order.
_COVERAGE10_INSERTIONS = (
    "your palace layout record (the overhead plan geometry "
    "held for your vision execution projects), ",
    "your council specialization twigs (the proposed and "
    "approved offshoots derived from your approved signals, "
    "and the domain clustering they record), ",
    "your per-seat echo records (the private names you "
    "co-gave your seats' echoes, their avatar references, and "
    "the snapshot each echo anchors to), ",
    "your journal (your journal entries themselves — your "
    "own words, with the suggestions recorded on them — and "
    "the taste profile derived from them), ",
    "your build room record (the build-council meeting "
    "transcripts, draft artifacts, and comparison captures, "
    "the usage records, the program ledger, and the migration "
    "backups — reached by this action because the account "
    "being erased is the owner account the room operates "
    "under; the room is that account's material alone, and "
    "another account's erasure does not reach it), ",
)

_COVERAGE9_JOURNAL_SENTENCE = (
    "your journal entries themselves, which live in a separate "
    "store — a separate action for the journal store itself is "
    "being prepared; until it exists, this action does not reach "
    "journal text (their registry records are erased); "
)

_COVERAGE10_JOURNAL_SENTENCE = (
    "for the journal store, the separate action that earlier "
    "coverage statements recorded as being prepared is "
    "superseded — the journal is erased by this action itself, "
    "as stated above, and no separate journal action remains "
    "outstanding; "
)


def test_coverage10_dispositions():
    text = COVERAGE_STATEMENT_V10
    # The erased side names every added record, in step order.
    positions = [text.index(clause) for clause in _COVERAGE10_INSERTIONS]
    assert positions == sorted(positions)
    # The build-room clause states the owner condition in words.
    build_room_clause = _COVERAGE10_INSERTIONS[-1]
    assert "owner account the room operates under" in build_room_clause
    assert "another account's erasure does not reach it" in build_room_clause
    # The journal supersession is RECORDED, not silently
    # removed: the replacement sentence stands where the old
    # commitment stood, and the old commitment is gone.
    assert _COVERAGE10_JOURNAL_SENTENCE in text
    assert "superseded" in _COVERAGE10_JOURNAL_SENTENCE
    assert _COVERAGE9_JOURNAL_SENTENCE not in text
    assert "a separate action for the journal store itself is being" not in text
    # Structural pin: coverage/10 is coverage/9 plus exactly the
    # five insertions and the one sentence replacement — no
    # other sentence moved, on either side.
    reduced = text
    for clause in _COVERAGE10_INSERTIONS:
        assert clause in reduced
        reduced = reduced.replace(clause, "", 1)
    reduced = reduced.replace(
        _COVERAGE10_JOURNAL_SENTENCE, _COVERAGE9_JOURNAL_SENTENCE, 1
    )
    assert reduced == COVERAGE_STATEMENT_V9


def test_standing_1_9_operation_does_not_touch_new_stores(env):
    """A standing /1.9 operation resumes under /1.9: its own
    token, sixteen-store manifest and coverage/9 — never
    widened to /1.10 mid-life, and the five new stores are NOT
    touched by it (their material stands, exactly as
    coverage/9 honestly did not claim it)."""
    env.populate_all()
    br_before = _dir_snapshot(env.brdir)
    stats_before = _marker_stats(env.pipeline)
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
        chalk_store=env.chalk,
        followthrough_store=env.ft,
        feedback_store=env.fb,
        docgen_store=env.docgen,
        palace_layout_store=env.palace,
        twigs_store=env.twigs,
        you_profile_store=env.youprofile,
        pipeline_store=env.pipeline,
        build_room_store_dir=env.brdir,
    )
    stores_v8 = erasure_mod.SCOPE_S_STORES_V8
    fingerprint = erasure_mod._compute_fingerprint(USER, stores_v8, **readset)
    cov_sha = hashlib.sha256(
        COVERAGE_STATEMENT_V9.encode("utf-8")
    ).hexdigest()
    binding = dict(
        scope_token=erasure_mod.OPERATION_TOKEN_V1_9,
        scope_version="1.9",
        coverage_id="coverage/9",
        coverage_sha256=cov_sha,
        source_fingerprint=fingerprint,
    )
    operation_id = "op-standing19"
    boundary = "2026-12-10T00:00:00+00:00"
    erasure_mod._save_operation_row(
        env.istore,
        license_id=env.license_id,
        operation_id=operation_id,
        status="opened",
        covered_user=USER,
        erased_at=boundary,
        stores={name: "not-attempted" for name in stores_v8},
        counts={},
        **binding,
    )
    erasure_mod._run_classification_phase(
        identity_store=env.istore,
        license_id=env.license_id,
        operation_id=operation_id,
        covered_user=USER,
        erased_at=boundary,
        stores_status={name: "not-attempted" for name in stores_v8},
        bound_fingerprint=fingerprint,
        binding=binding,
        readset=readset,
        stores=stores_v8,
    )
    receipt = env.flow()
    assert set(receipt.summary["stores"]) == set(stores_v8)
    for name in ("palace_layout", "twigs", "you_profile", "pipeline", "build_room"):
        assert name not in receipt.summary["stores"]
    assert all(
        s == "verified" for s in receipt.summary["stores"].values()
    )
    assert receipt.summary["coverage"] == COVERAGE_STATEMENT_V9
    records = read_operation_records(env.istore, USER)
    assert records.completed is not None
    assert records.completed.scope == "delete:execute/1.9"
    assert records.completed.coverage_id == "coverage/9"
    # The five new stores stand untouched under /1.9.
    assert env.palace.erasure_recount(USER)["total"] == 2
    assert env.twigs.erasure_recount(USER)["total"] == 2
    assert env.youprofile.erasure_recount(USER)["total"] == 2
    assert env.pipeline.erasure_recount(USER)["total"] == 3
    assert env.pipeline.list_entries(USER) != []
    assert _marker_stats(env.pipeline) == stats_before
    assert _dir_snapshot(env.brdir) == br_before


# ---------------------------------------------------------------------
# Full /1.10 end-to-end
# ---------------------------------------------------------------------


def test_full_1_10_end_to_end(env):
    env.populate_all()
    stats_before = _marker_stats(env.pipeline)
    assert stats_before == [
        ("heros_journey", 1, 1),
        ("punchline", 2, 1),
    ]
    raw_before = (env.dir / "pipeline.db").read_bytes()
    assert b"owner journal words" in raw_before

    receipt = env.flow()
    stores = receipt.summary["stores"]
    assert tuple(stores) == TWENTY_ONE_STORES
    assert all(status == "verified" for status in stores.values()), stores
    assert receipt.summary["coverage"] == COVERAGE_STATEMENT_V10
    records = read_operation_records(env.istore, USER)
    assert records.completed is not None
    assert records.completed.scope == "delete:execute/1.10"
    assert records.completed.scope_version == "1.10"
    assert records.completed.coverage_id == "coverage/10"

    # The four SQLite stores recount zero for the owner, with
    # the erased row counts on the receipt.
    assert env.palace.erasure_recount(USER)["total"] == 0
    assert receipt.summary["palace_layout_rows"] == 2
    assert env.twigs.erasure_recount(USER)["total"] == 0
    assert receipt.summary["twigs_rows"] == 2
    assert env.youprofile.erasure_recount(USER)["total"] == 0
    assert receipt.summary["you_profile_rows"] == 2
    assert env.pipeline.erasure_recount(USER)["total"] == 0
    assert receipt.summary["pipeline_rows"] == 3
    # The journal text is gone from the file's bytes (the
    # flow's VACUUM reclaimed the pages); the other user's
    # journal words remain.
    raw_after = (env.dir / "pipeline.db").read_bytes()
    assert b"owner journal words" not in raw_after
    assert b"other journal words" in raw_after
    # The registry twin consistency, over the consistent
    # post-operation state: the owner's journal entry AND its
    # provenance artifact are both gone; the other user's pair
    # both stand.
    assert env.pipeline.list_entries(USER) == []
    assert env.prov.get_artifact(env.journal_twin_owner) is None
    other_entries = env.pipeline.list_entries(OTHER)
    assert len(other_entries) == 2
    assert env.prov.get_artifact(env.journal_twin_other) is not None
    # The §II governed exception: the global aggregates stand
    # exactly as seeded — erasure never touched them.
    assert _marker_stats(env.pipeline) == stats_before
    # The build room (owner-applicable): every record class
    # erased, the receipt counts them, the recount is zero, and
    # the non-record files stand.
    assert receipt.summary["build_room_applicable"] is True
    assert receipt.summary["build_room_files"] == BUILD_ROOM_SEED_TOTAL
    assert receipt.summary["build_room_remaining"] == 0
    assert br_export.build_room_erasure_recount(env.brdir)["total"] == 0
    remaining = _dir_snapshot(env.brdir)
    assert set(remaining) == {
        ".migration.lock/lock.json",
        "operator-notes.txt",
    }
    # The other user's rows in the new stores are untouched.
    assert env.palace.erasure_recount(OTHER)["total"] == 2
    assert env.twigs.erasure_recount(OTHER)["total"] == 2
    assert env.youprofile.erasure_recount(OTHER)["total"] == 2
    assert env.pipeline.erasure_recount(OTHER)["total"] == 3
    assert env.youprofile.get(OTHER, "guardian")["personal_name"] == (
        "other Private Name"
    )
    # A second invocation is the standing completion: nothing
    # re-executes, everything stays at zero.
    second = env.flow()
    assert all(
        s == "verified" for s in second.summary["stores"].values()
    )
    assert env.pipeline.erasure_recount(USER)["total"] == 0
    assert br_export.build_room_erasure_recount(env.brdir)["total"] == 0


def test_missing_new_stores_create_nothing(env, tmp_path):
    missing_dir = Path(tmp_path) / "no-such-dir"
    receipt = env.flow(
        palace_layout_store=None,
        palace_layout_db_path=missing_dir / "palace.db",
        twigs_store=None,
        twigs_db_path=missing_dir / "twigs.db",
        you_profile_store=None,
        you_profile_db_path=missing_dir / "you.db",
        pipeline_store=None,
        pipeline_db_path=missing_dir / "pipeline.db",
        build_room_store_dir=missing_dir / "build_room",
    )
    for name in ("palace_layout", "twigs", "you_profile", "pipeline", "build_room"):
        assert receipt.summary["stores"][name] == "verified", name
    assert receipt.summary["palace_layout_rows"] == 0
    assert receipt.summary["twigs_rows"] == 0
    assert receipt.summary["you_profile_rows"] == 0
    assert receipt.summary["pipeline_rows"] == 0
    assert receipt.summary["build_room_files"] == 0
    # Resolution and the build-room census created nothing.
    assert not missing_dir.exists()


# ---------------------------------------------------------------------
# Store-level governance for the four SQLite stores:
# classification completeness, boundary participation, erase
# all-and-only the owner, idempotence, census purity, boundary
# atomicity.
# ---------------------------------------------------------------------


def _schema_tables(store) -> set[str]:
    with store._lock:
        rows = store._conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' "
            "AND name NOT LIKE 'sqlite_%'"
        ).fetchall()
    return {r[0] for r in rows}


def _boundary_atomicity(store, user: str, seed_total: int) -> None:
    """An erase executed inside the flow's caller-owned
    boundary that is marked rollback-only leaves every row
    standing; a re-run outside the boundary erases cleanly."""
    from local_ai.identity.boundary import BoundaryRefused

    with pytest.raises(BoundaryRefused):
        with StoreBoundary(store.boundary_state, store._conn) as boundary:
            store.erase_user_material(user)
            boundary.mark_rollback_only("simulated mid-run failure")
    assert store.erasure_recount(user)["total"] == seed_total
    store.erase_user_material(user)
    assert store.erasure_recount(user)["total"] == 0


def test_palace_schema_fully_classified(tmp_path):
    store = PalaceLayoutStore(tmp_path / "palace.db")
    classified = set(PALACE_LAYOUT_ERASURE_USER_TABLES) | set(
        PALACE_LAYOUT_ERASURE_RETAINED_GLOBAL_TABLES
    )
    assert _schema_tables(store) == classified
    assert PALACE_LAYOUT_ERASURE_RETAINED_GLOBAL_TABLES == {}
    store.close()


def test_palace_erase_all_and_only_owner(tmp_path):
    store = PalaceLayoutStore(tmp_path / "palace.db")
    _seed_palace(store, USER, "owner")
    _seed_palace(store, OTHER, "other")
    census = store.erasure_census(USER)
    assert census["tables"] == {"palace_layouts": 2}
    assert census["actionable"] == 2
    # Census purity: counts and rowids only — the geometry (a
    # distinctive weight) is never read into the census.
    assert "424242.5" not in repr(census)
    assert store.erase_user_material(USER) == {"palace_layouts": 2}
    assert store.erasure_recount(USER)["total"] == 0
    assert store.erasure_recount(OTHER)["total"] == 2
    assert store.get_layout(OTHER, "proj-other-a") is not None
    assert all(n == 0 for n in store.erase_user_material(USER).values())
    store.close()


def test_palace_boundary_participation_and_atomicity(tmp_path):
    store = PalaceLayoutStore(tmp_path / "palace.db")
    assert store.boundary_state is not None
    assert isinstance(store._conn, sqlite3.Connection)
    _seed_palace(store, USER, "owner")
    _boundary_atomicity(store, USER, 2)
    store.vacuum()
    store.close()


def test_twigs_schema_fully_classified(tmp_path):
    store = TwigStore(tmp_path / "twigs.db")
    classified = set(TWIG_ERASURE_USER_TABLES) | set(
        TWIG_ERASURE_RETAINED_GLOBAL_TABLES
    )
    assert _schema_tables(store) == classified
    assert TWIG_ERASURE_RETAINED_GLOBAL_TABLES == {}
    store.close()


def test_twigs_erase_all_and_only_owner(tmp_path):
    store = TwigStore(tmp_path / "twigs.db")
    _seed_twigs(store, USER, "owner")
    _seed_twigs(store, OTHER, "other")
    census = store.erasure_census(USER)
    assert census["tables"] == {"twigs": 2}
    assert census["actionable"] == 2
    # Proposed and approved alike erase: the derivative record
    # is the clustering itself, whatever its standing.
    assert store.erase_user_material(USER) == {"twigs": 2}
    assert store.erasure_recount(USER)["total"] == 0
    assert store.erasure_recount(OTHER)["total"] == 2
    assert store.get(OTHER, "twig-other-one") is not None
    assert all(n == 0 for n in store.erase_user_material(USER).values())
    store.close()


def test_twigs_boundary_participation_and_atomicity(tmp_path):
    store = TwigStore(tmp_path / "twigs.db")
    assert store.boundary_state is not None
    assert isinstance(store._conn, sqlite3.Connection)
    _seed_twigs(store, USER, "owner")
    _boundary_atomicity(store, USER, 2)
    store.vacuum()
    store.close()


def test_you_profile_schema_fully_classified(tmp_path):
    store = YouProfileStore(tmp_path / "you.db")
    classified = set(YOU_PROFILE_ERASURE_USER_TABLES) | set(
        YOU_PROFILE_ERASURE_RETAINED_GLOBAL_TABLES
    )
    assert _schema_tables(store) == classified
    assert YOU_PROFILE_ERASURE_RETAINED_GLOBAL_TABLES == {}
    store.close()


def test_you_profile_erase_all_and_only_owner(tmp_path):
    store = YouProfileStore(tmp_path / "you.db")
    _seed_you_profile(store, USER, "owner")
    _seed_you_profile(store, OTHER, "other")
    census = store.erasure_census(USER)
    assert census["tables"] == {"you_profiles": 2}
    # Census purity: the private name is never read into it.
    assert "owner Private Name" not in repr(census)
    assert store.erase_user_material(USER) == {"you_profiles": 2}
    assert store.erasure_recount(USER)["total"] == 0
    # The other user's echo record stands in full — name,
    # avatar, and snapshot pointer.
    other = store.get(OTHER, "guardian")
    assert other["personal_name"] == "other Private Name"
    assert other["current_snapshot_id"] == "snap-other"
    assert all(n == 0 for n in store.erase_user_material(USER).values())
    store.close()


def test_you_profile_boundary_participation_and_atomicity(tmp_path):
    store = YouProfileStore(tmp_path / "you.db")
    assert store.boundary_state is not None
    assert isinstance(store._conn, sqlite3.Connection)
    _seed_you_profile(store, USER, "owner")
    _boundary_atomicity(store, USER, 2)
    store.vacuum()
    store.close()


def test_pipeline_schema_fully_classified(tmp_path):
    store = PipelineStore(tmp_path / "pipeline.db")
    classified = set(PIPELINE_ERASURE_USER_TABLES) | set(
        PIPELINE_ERASURE_RETAINED_GLOBAL_TABLES
    )
    # Every table a current database holds is classified; the
    # one classified table it does not hold is the legacy
    # taste_observations, classified defensively for
    # pre-consolidation databases.
    assert _schema_tables(store) <= classified
    assert classified - _schema_tables(store) == {"taste_observations"}
    # The retained-global set carries exactly marker_stats,
    # with its §II basis recorded in the classification.
    assert set(PIPELINE_ERASURE_RETAINED_GLOBAL_TABLES) == {"marker_stats"}
    basis = PIPELINE_ERASURE_RETAINED_GLOBAL_TABLES["marker_stats"]
    assert "§II" in basis and "marker" in basis
    store.close()


def test_pipeline_erase_all_and_only_owner_marker_stats_retained(tmp_path):
    store = PipelineStore(tmp_path / "pipeline.db")
    _seed_pipeline(store, USER, "owner")
    _seed_pipeline(store, OTHER, "other")
    store.record_suggestion("punchline", accepted=True)
    store.record_suggestion("emotional_charge", accepted=False)
    stats_before = _marker_stats(store)
    census = store.erasure_census(USER)
    assert census["tables"] == {
        "journal_entries": 2,
        "taste_profiles": 1,
        "taste_observations": 0,
    }
    assert census["actionable"] == 3
    # Census purity: the journal text itself is never read
    # into the census.
    assert "journal words" not in repr(census)
    counts = store.erase_user_material(USER)
    assert counts == {
        "journal_entries": 2,
        "taste_profiles": 1,
        "taste_observations": 0,
    }
    assert store.erasure_recount(USER)["total"] == 0
    assert store.list_entries(USER) == []
    # The other user's journal stands in full.
    assert len(store.list_entries(OTHER)) == 2
    assert store.erasure_recount(OTHER)["total"] == 3
    # The §II governed exception: the aggregates are untouched
    # by the erase, and the detector still reads them.
    assert _marker_stats(store) == stats_before
    assert store.marker_precision("punchline") is None  # < 5 suggestions
    assert all(n == 0 for n in store.erase_user_material(USER).values())
    store.close()


def test_pipeline_legacy_taste_observations_erased_when_present(tmp_path):
    """The defensive classification: a pre-consolidation
    database still holding taste_observations rows — the
    user's own words, read today only by the migration —
    erases them with the account; another user's rows stand."""
    store = PipelineStore(tmp_path / "pipeline.db")
    with store._lock:
        store._conn.execute(
            "CREATE TABLE taste_observations ("
            "obs_id TEXT, user_id TEXT, question TEXT, "
            "answer TEXT, created_at TEXT)"
        )
        store._conn.execute(
            "INSERT INTO taste_observations VALUES "
            "('o1', ?, 'q', 'owner answer', ?)",
            (USER, NOW),
        )
        store._conn.execute(
            "INSERT INTO taste_observations VALUES "
            "('o2', ?, 'q', 'other answer', ?)",
            (OTHER, NOW),
        )
        store._conn.commit()
    census = store.erasure_census(USER)
    assert census["tables"]["taste_observations"] == 1
    counts = store.erase_user_material(USER)
    assert counts["taste_observations"] == 1
    assert store.erasure_recount(USER)["total"] == 0
    assert store.erasure_recount(OTHER)["total"] == 1
    store.close()


def test_pipeline_boundary_participation_and_atomicity(tmp_path):
    store = PipelineStore(tmp_path / "pipeline.db")
    assert store.boundary_state is not None
    assert isinstance(store._conn, sqlite3.Connection)
    _seed_pipeline(store, USER, "owner")
    _boundary_atomicity(store, USER, 3)
    store.vacuum()
    store.close()


def test_new_stores_empty_clean_noop(tmp_path):
    for store in (
        PalaceLayoutStore(tmp_path / "p.db"),
        TwigStore(tmp_path / "t.db"),
        YouProfileStore(tmp_path / "y.db"),
        PipelineStore(tmp_path / "j.db"),
    ):
        census = store.erasure_census("nobody")
        assert census["actionable"] == 0
        assert all(n == 0 for n in census["tables"].values())
        assert all(
            n == 0 for n in store.erase_user_material("nobody").values()
        )
        assert store.erasure_recount("nobody")["total"] == 0
        store.vacuum()
        store.close()


# ---------------------------------------------------------------------
# Build Room: primitives, path safety, owner conditionality
# ---------------------------------------------------------------------


def test_build_room_census_counts_only_and_never_creates(tmp_path):
    missing = tmp_path / "absent" / "build_room"
    census = br_export.build_room_erasure_census(missing)
    assert census["total"] == 0
    assert census["files"] == []
    assert not missing.exists(), "census must never create the store dir"

    root = tmp_path / "build_room"
    _seed_build_room(root)
    census = br_export.build_room_erasure_census(root)
    assert census["total"] == BUILD_ROOM_SEED_TOTAL
    assert {
        key: census[key]
        for key in (
            "transcripts",
            "artifacts",
            "captures",
            "backups",
            "usage_lines",
            "ledger",
        )
    } == BUILD_ROOM_SEED_COUNTS
    assert census["meeting_ids"] == ["aaa111", "bbb222"]
    # Counts, relative paths, and meeting ids only — record
    # content is never read into the census.
    assert "seeded deliberation" not in repr(census)


def test_build_room_erase_derivative_first_and_audit(tmp_path):
    root = tmp_path / "build_room"
    _seed_build_room(root)
    counts = br_export.build_room_erase(root)
    assert counts["total"] == BUILD_ROOM_SEED_TOTAL
    assert counts["failures"] == []
    assert counts["transcripts"] == 2
    assert counts["backups"] == 2
    assert counts["usage_lines"] == 2
    assert br_export.build_room_erasure_recount(root)["total"] == 0
    audit = br_export.build_room_audit_survivors(root, ["aaa111", "bbb222"])
    assert audit["failures"] == []
    # Non-record files stand; the emptied backups/ directory
    # itself is gone (rmdir-only-if-empty).
    assert (root / "operator-notes.txt").read_text() == (
        "unrelated operator notes"
    )
    assert (root / ".migration.lock" / "lock.json").exists()
    assert not (root / "backups").exists()
    # Erase is idempotent over the emptied store.
    again = br_export.build_room_erase(root)
    assert again["total"] == 0 and again["failures"] == []


def test_build_room_audit_catches_reference_survivors(tmp_path):
    root = tmp_path / "build_room"
    root.mkdir()
    (root / "stray-notes.txt").write_text(
        "notes referencing zzz999 in passing"
    )
    findings = br_export.build_room_audit_survivors(root, ["zzz999"])
    assert findings["failures"], (
        "a surviving reference to an erased meeting must fail the audit"
    )
    clean = br_export.build_room_audit_survivors(root, ["other-id"])
    assert clean["failures"] == []


def test_build_room_path_safety_symlink_and_scope(tmp_path):
    """The erase primitive cannot reach outside the store
    directory: a symlinked file matching a class pattern is
    unlinked (the link), never followed to its target; files
    outside the class patterns are never touched; and nothing
    outside the directory is reachable at all."""
    outside = tmp_path / "outside-secret.txt"
    outside.write_text("must survive")
    root = tmp_path / "build_room"
    root.mkdir()
    (root / "meeting_link1.transcript.json").symlink_to(outside)
    (root / "meeting_real1.transcript.json").write_text("real transcript")
    (root / "unrelated.md").write_text("not a record class")
    counts = br_export.build_room_erase(root)
    assert counts["failures"] == []
    assert counts["transcripts"] == 2  # the link AND the real file
    assert outside.read_text() == "must survive"
    assert not (root / "meeting_link1.transcript.json").exists()
    assert (root / "unrelated.md").read_text() == "not a record class"


def test_build_room_symlinked_backup_subdir_never_entered(tmp_path):
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (elsewhere / "meeting_aaa111.draft_artifact.json").write_text(
        "elsewhere words"
    )
    root = tmp_path / "build_room"
    (root / "backups").mkdir(parents=True)
    (root / "backups" / "linked-run").symlink_to(
        elsewhere, target_is_directory=True
    )
    census = br_export.build_room_erasure_census(root)
    assert census["total"] == 0, "symlinked backup subdirs are never entered"
    counts = br_export.build_room_erase(root)
    assert counts["total"] == 0
    assert (elsewhere / "meeting_aaa111.draft_artifact.json").read_text() == (
        "elsewhere words"
    )


def test_nonowner_erasure_leaves_build_room_byte_identical(env_nonowner):
    env = env_nonowner
    env.populate_all()
    before = _dir_snapshot(env.brdir)
    receipt = env.flow()
    assert all(
        s == "verified" for s in receipt.summary["stores"].values()
    ), receipt.summary["stores"]
    # The owner condition, recorded: the step ran, found itself
    # not applicable, and the directory is byte-identical.
    assert receipt.summary["build_room_applicable"] is False
    assert receipt.summary["build_room_files"] == 0
    assert _dir_snapshot(env.brdir) == before
    # The non-owner's own material in every other store IS
    # erased — the owner condition scopes the room only.
    assert env.pipeline.erasure_recount(USER)["total"] == 0
    assert env.palace.erasure_recount(USER)["total"] == 0


def test_build_room_interrupted_erase_resumes_and_completes(env, monkeypatch):
    """A per-file failure mid-erase leaves the step incomplete
    in the flow's vocabulary; the standing operation's re-run
    resumes over the partial state (sub-state gate) and
    completes — the interrupted work is neither lost nor
    double-counted."""
    env.populate_all()
    real_delete = br_export._delete_file
    state = {"failed": False}

    def flaky_delete(path):
        if path.name == "meeting_bbb222.transcript.json" and not state["failed"]:
            state["failed"] = True
            raise OSError("injected per-file failure")
        return real_delete(path)

    monkeypatch.setattr(br_export, "_delete_file", flaky_delete)
    first = env.flow()
    assert first.summary["stores"]["build_room"] == "incomplete"
    # The derivative-first order did its partial work: backups
    # and captures are gone; the failed transcript and the
    # not-yet-reached classes stand.
    assert not (env.brdir / "backups").exists()
    assert (env.brdir / "meeting_bbb222.transcript.json").exists()
    monkeypatch.setattr(br_export, "_delete_file", real_delete)
    second = env.flow()
    assert second.summary["stores"]["build_room"] == "verified"
    assert br_export.build_room_erasure_recount(env.brdir)["total"] == 0
    assert set(_dir_snapshot(env.brdir)) == {
        ".migration.lock/lock.json",
        "operator-notes.txt",
    }


def test_build_room_takeout_unchanged(tmp_path):
    """The takeout path (export_user_material) is untouched by
    the erasure primitives: it still shapes the owner's
    material on request, and a missing directory still returns
    the stable empty shape without being created."""
    root = tmp_path / "build_room"
    _seed_build_room(root)
    out = br_export.export_user_material(store_dir=root)
    assert [m["meeting_id"] for m in out["meetings"]] == ["aaa111", "bbb222"]
    assert "seeded deliberation" in repr(out["meetings"])
    assert len(out["usage"]) == 2
    missing = tmp_path / "absent"
    empty = br_export.export_user_material(store_dir=missing)
    assert empty["meetings"] == [] and empty["usage"] == []
    assert not missing.exists()


# ---------------------------------------------------------------------
# The durable-storage register and the reformed guard (§§VI–VII)
# ---------------------------------------------------------------------


def test_register_validates_and_covers_the_manifest():
    assert erasure_mod.validate_durable_storage_register() == []
    register = erasure_mod.DURABLE_STORAGE_REGISTER
    covered = {
        entry["store"]
        for entry in register.values()
        if entry["classification"] == erasure_mod.REGISTER_COVERED
    }
    assert covered == set(TWENTY_ONE_STORES)
    exceptions = {
        key: entry
        for key, entry in register.items()
        if entry["classification"]
        == erasure_mod.REGISTER_RETENTION_EXCEPTION
    }
    assert set(exceptions) == {
        "pipeline.marker_stats",
        "provenance.held_records",
        "vision_execution.permission_state",
        "identity.tombstone_and_receipts",
        "agent_intake.unattributed_sidecars",
    }
    for entry in exceptions.values():
        assert entry["basis"] and entry["scope"] and entry["citation"]
    # No standing acknowledged gaps: the build-room gap closed
    # on this generation's verified coverage.
    assert [
        key
        for key, entry in register.items()
        if entry["classification"] == erasure_mod.REGISTER_ACKNOWLEDGED_GAP
    ] == []
    # The build-room entry records the two negative findings
    # as examined determinations (§IV/§VI of the amendment).
    br = register["build_room"]
    assert br["classification"] == erasure_mod.REGISTER_COVERED
    assert "derived learning" in br["examined_determinations"]
    assert "canonical artifacts" in br["examined_determinations"]
    # The honest limitation stands in the register's own text.
    import inspect

    assert "cannot prove the absence of every novel" in inspect.getsource(
        erasure_mod
    )


def _register_candidate(**overrides):
    entry = {
        "classification": erasure_mod.REGISTER_COVERED,
        "store": "presence",
        "shape": "SQLite store",
        "modules": ["local_ai/identity/erasure.py"],
    }
    entry.update(overrides)
    return {"synthetic": entry}


def test_guard_rejects_unclassified_and_unknown_classes():
    bad = _register_candidate(classification="mystery")
    failures = erasure_mod.validate_durable_storage_register(bad)
    assert any("unclassified" in f or "unknown" in f for f in failures)
    bad2 = _register_candidate(classification=None)
    failures2 = erasure_mod.validate_durable_storage_register(bad2)
    assert failures2


def test_guard_rejects_exception_without_citation():
    bad = _register_candidate(
        classification=erasure_mod.REGISTER_RETENTION_EXCEPTION,
        store=None,
        basis="a basis",
        scope="a scope",
        citation="",
    )
    failures = erasure_mod.validate_durable_storage_register(bad)
    assert any("citation" in f for f in failures)


def test_guard_rejects_expired_unrenewed_gap():
    gap = _register_candidate(
        name="synthetic.gap",
        classification="acknowledged-gap",
        store=None,
        material="some material",
        risk="some risk",
        reason="some reason",
        workstream="some workstream",
        review_point="a review point",
        review_by="2000-01-01",
    )
    failures = erasure_mod.validate_durable_storage_register(gap)
    assert any("expired" in f for f in failures)
    live = _register_candidate(
        name="synthetic.gap",
        classification="acknowledged-gap",
        store=None,
        material="some material",
        risk="some risk",
        reason="some reason",
        workstream="some workstream",
        review_point="a review point",
        review_by="2999-01-01",
    )
    failures = erasure_mod.validate_durable_storage_register(live)
    assert not any("expired" in f for f in failures)
    assert not any("gap" in f for f in failures)


def test_guard_rejects_covered_set_diverging_from_manifest():
    bad = _register_candidate()  # covers only 'presence'
    failures = erasure_mod.validate_durable_storage_register(bad)
    assert any("manifest" in f or "covered" in f for f in failures)


def test_guard_rejects_entry_with_missing_module():
    bad = _register_candidate(modules=["local_ai/no_such_module_xyz.py"])
    failures = erasure_mod.validate_durable_storage_register(bad)
    assert any("module" in f for f in failures)

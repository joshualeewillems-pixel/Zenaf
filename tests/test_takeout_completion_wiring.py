"""Takeout completion wiring (Governance Completion Plan Step 1).

``build_takeout`` now composes every remaining store's owner
material into the v3 bundle, each section from the store's own
``export_user_material`` under the development section's
discipline: owner only, an export never creates a database, a
missing store yields the stable empty shape, and every new
section carries a ``counts`` entry. The pre-existing v1/v2/v3
sections are unchanged and ``takeout_version`` stays 3.

Hermetic: every store is a temp file; VE is monkeypatched to a
temp connection (the landed takeout-v2 test pattern).
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from local_ai.identity import service as identity_service
from local_ai.identity.store import IdentityStore

USER = "takeout-owner"
OTHER = "takeout-other"
TS0 = "2026-12-01T00:00:00+00:00"

NEW_SECTIONS = (
    "narrative",
    "observations",
    "provenance",
    "followthrough",
    "feedback",
    "you_profile",
    "chalk",
    "palace_layout",
    "twigs",
    "personality",
    "conversations",
    "meetings",
    "build_room",
    "agent_intake",
)


def _identity(tmp_path: Path) -> IdentityStore:
    store = IdentityStore(db_path=tmp_path / "identity.db")
    identity_service.issue_license(owner_id=USER, store=store)
    return store


def _build(store, presence_store, tmp_path, **kw):
    kw.setdefault("requesting_user_id", USER)
    kw.setdefault("owner_resolver", lambda: USER)
    kw.setdefault("log_path", tmp_path / "activity.jsonl")
    return identity_service.build_takeout(
        store=store, presence_store=presence_store, **kw
    )


def _seed_presence(tmp_path: Path):
    from local_ai.presence_ingest.schema import (
        ContributionClaim,
        ImportSession,
        PresenceEvent,
    )
    from local_ai.presence_ingest.store import PresenceStore

    store = PresenceStore(tmp_path / "signals.db")
    store.create_session(
        ImportSession(session_id="imp-1", source="chatgpt", file_name="c.json")
    )
    store.save_events(
        "imp-1",
        [
            PresenceEvent(
                event_id="e1", source="chatgpt", actor="user",
                kind="message", text="owner event text",
            )
        ],
    )
    store.save_claim(
        ContributionClaim(
            claim_id="clm-1", session_id="imp-1", event_ids=["e1"],
            work_title="Midnight Run", role="guitar",
            parts="lead guitar",
        )
    )
    return store


def _seed_all(tmp_path: Path) -> dict:
    """One owner's material (and another user's, where the store
    is user-keyed) in every newly wired store. Returns the open
    stores / params to pass to build_takeout."""
    params: dict = {}

    from local_ai.narrative.store import NarrativeStore

    narrative = NarrativeStore(tmp_path / "narrative.db")
    thread = narrative.create_thread(USER, title="owner thread")
    narrative.create_thread(OTHER, title="other thread")
    params["narrative_store"] = narrative
    params["_thread_id"] = thread.id

    from local_ai.fellowship.observations import ObservationStore

    observations = ObservationStore(tmp_path / "observations.db")
    observations.add(
        user_id=USER, seat="rumi", event_ref="evt-own",
        event_kind="message", evidence="entity:event-own",
        evidence_kind="entity_ref", interpretation="owner interp",
        derivation={"source": "own"},
    )
    observations.add(
        user_id=OTHER, seat="rumi", event_ref="evt-other",
        event_kind="message", evidence="entity:event-other",
        evidence_kind="entity_ref", interpretation="other interp",
        derivation={"source": "other"},
    )
    params["observation_store"] = observations

    from local_ai.provenance.store import ProvenanceStore

    provenance = ProvenanceStore(tmp_path / "provenance.db")
    own = provenance.create_artifact(
        creator_user_id=USER, custodian_user_id=USER, title="own work"
    )
    held = provenance.create_artifact(
        creator_user_id=USER, custodian_user_id=OTHER,
        title="jointly held secret title",
    )
    provenance.log_event(held["artifact_id"], "saved", actor_user_id=USER)
    params["provenance_store"] = provenance
    params["_own_artifact"] = own["artifact_id"]
    params["_held_artifact"] = held["artifact_id"]

    from local_ai.followthrough.store import FollowthroughStore

    ft = FollowthroughStore(tmp_path / "ft.db")
    ft.create_commitment(USER, "Owner promise", source_quote="I will")
    ft.create_commitment(OTHER, "Other promise", source_quote="they will")
    params["followthrough_store"] = ft

    from local_ai.feedback.store import FeedbackStore

    fb = FeedbackStore(tmp_path / "fb.db")
    fb.add_feedback(USER, "resp-1", "conv-1", "guardian", 4, ["clear"], "owner note")
    fb.add_feedback(OTHER, "resp-2", "conv-1", "guardian", 1, [], "other note")
    params["feedback_store"] = fb

    from local_ai.you_profile.store import YouProfileStore

    yp = YouProfileStore(tmp_path / "you.db")
    yp.upsert(USER, "guardian", personal_name="My Anchor")
    yp.upsert(OTHER, "guardian", personal_name="Not Yours")
    params["you_profile_store"] = yp

    from local_ai.conversation.chalk_store import ChalkStore

    chalk = ChalkStore(tmp_path / "chalk.db")
    chalk.record_drawing(
        user_id=USER, conversation_id="conv-1", title="Owner Map",
        space={"w": 10, "h": 10}, marks=[],
    )
    chalk.record_drawing(
        user_id=OTHER, conversation_id="conv-9", title="Their Map",
        space={"w": 10, "h": 10}, marks=[],
    )
    params["chalk_store"] = chalk

    from local_ai.conversation.palace_layout_store import PalaceLayoutStore

    palace = PalaceLayoutStore(tmp_path / "palace.db")
    record = {
        "version": 1, "scale": 2.5,
        "positions": {"task-1": [10.0, 20.0]}, "weights": {"task-1": 1.5},
        "lastTransition": {"reflow": True, "steppedDown": 1, "movedRooms": 2},
        "unplaced": [],
    }
    palace.put_layout(user_id=USER, project_id="proj-1", record=record)
    palace.put_layout(user_id=OTHER, project_id="proj-1", record=record)
    params["palace_layout_store"] = palace

    from local_ai.council.twigs import TwigRecord, TwigStore

    twigs = TwigStore(tmp_path / "twigs.db")
    twigs.save(
        TwigRecord(
            twig_id="guardian-cooking", user_id=USER, parent_id="guardian",
            domain="cooking", domain_label="Cooking",
            display_name="Guardian of Cooking",
            strand_weights={"voice": 1.0}, prompt_frame="owner frame",
            status="approved", signal_count=3, created_at=TS0,
        )
    )
    twigs.save(
        TwigRecord(
            twig_id="weaver-cooking", user_id=OTHER, parent_id="weaver",
            domain="cooking", domain_label="Cooking",
            display_name="Weaver of Cooking",
            strand_weights={"voice": 1.0}, prompt_frame="other frame",
            status="proposed", signal_count=3, created_at=TS0,
        )
    )
    params["twig_store"] = twigs

    from datetime import datetime, timezone

    from local_ai.personality.schema import CandidateOp, ProfileCandidate
    from local_ai.personality.store import PersonalityStore

    pers_path = tmp_path / "profiles.db"
    for user, tag in ((USER, "own"), (OTHER, "other")):
        pstore = PersonalityStore(db_path=pers_path, user_id=user)
        try:
            cand = ProfileCandidate(
                candidate_id=f"pc-{tag}", user_id=user, strand_key="self",
                ops=[CandidateOp(op="add", field="heuristics", value=f"{tag} h")],
                source="manual", confidence=0.8, rationale=f"{tag} r",
                created_at=datetime.now(timezone.utc),
            )
            pstore.propose(cand)
            pstore.publish([cand.candidate_id], source_summary=f"{tag} v1")
        finally:
            pstore.close()
    params["personality_db_path"] = pers_path

    from local_ai.conversation.store import ConversationStore

    conv = ConversationStore(tmp_path / "conversations.db")
    with conv._lock:
        for user, cid in ((USER, "conv-own"), (OTHER, "conv-other")):
            conv._conn.execute(
                "INSERT INTO conversations (user_id, conversation_id, kind,"
                " created_at, updated_at) VALUES (?, ?, 'skeleton', ?, ?)",
                (user, cid, TS0, TS0),
            )
        conv._conn.commit()
    params["conversation_store"] = conv

    from local_ai.conversation.meeting import MeetingStore

    meetings = MeetingStore(tmp_path / "meetings.db")
    with meetings._lock:
        for user in (USER, OTHER):
            meetings._conn.execute(
                "INSERT INTO meetings (user_id, archetype_id,"
                " keystone_index, created_at, updated_at)"
                " VALUES (?, 'rumi', 0, ?, ?)",
                (user, TS0, TS0),
            )
        meetings._conn.commit()
    params["meeting_store"] = meetings

    # Build room: a file store directory.
    br = tmp_path / "build_room"
    br.mkdir()
    transcript = {"meeting_id": "m1", "entries": [{"kind": "convene", "text": "hi"}]}
    (br / "meeting_m1.transcript.json").write_text(
        json.dumps(transcript), encoding="utf-8"
    )
    (br / "usage.jsonl").write_text(
        json.dumps({"ts": 1.0, "meeting_id": "m1", "outcome": "generated"}) + "\n",
        encoding="utf-8",
    )
    params["build_room_store_dir"] = br

    # Agent intake: the DEC-4 fixture shape, minimal.
    from local_ai.agent_intake.schema import ConnectedAgent
    from local_ai.agent_intake.store import AgentStore

    agents_db = tmp_path / "agents.db"
    for user, aid, name in ((USER, "agent-own", "Owner Agent"), (OTHER, "agent-other", "Other Agent")):
        astore = AgentStore(db_path=agents_db, user_id=user)
        try:
            astore.save(
                ConnectedAgent(
                    id=aid, name=name, source_platform="chatgpt",
                    description=f"{name} description", instructions="inst",
                    examples=[], sort=None, status="active",
                    created_at=TS0, user_id=user,
                )
            )
        finally:
            astore.close()
    root = tmp_path / "zenaf_home"
    root.mkdir()
    (root / "agent_intake_usage.jsonl").write_text(
        json.dumps({"ts": 1, "user_id": USER, "operation": "intake"}) + "\n"
        + json.dumps({"ts": 2, "user_id": OTHER, "operation": "intake"}) + "\n",
        encoding="utf-8",
    )
    params["agent_intake_agents_db_path"] = agents_db
    params["agent_intake_zenaf_root"] = root

    return params


def _close_all(params: dict) -> None:
    for key, value in params.items():
        close = getattr(value, "close", None)
        if callable(close):
            try:
                close()
            except Exception:
                pass


def test_bundle_contains_every_new_section_seeded(tmp_path, monkeypatch):
    from local_ai.vision_execution import storage as ve_storage

    conn = ve_storage.open_sqlite_with_ve_pragmas(
        tmp_path / "ve.db", check_same_thread=False
    )
    ve_storage.init_db(conn)
    conn.execute(
        "INSERT INTO signals (id, kind, title, user_id, created_at, updated_at)"
        " VALUES ('sig-own', 'note', 'Owner signal', ?, ?, ?)",
        (USER, TS0, TS0),
    )
    conn.execute(
        "INSERT INTO signals (id, kind, title, user_id, created_at, updated_at)"
        " VALUES ('sig-other', 'note', 'Other signal', ?, ?, ?)",
        (OTHER, TS0, TS0),
    )
    conn.execute(
        "INSERT INTO user_permissions_settings (user_id, updated_at)"
        " VALUES (?, ?)",
        (USER, TS0),
    )
    conn.commit()
    monkeypatch.setattr(ve_storage, "get_connection", lambda: conn)

    istore = _identity(tmp_path)
    presence = _seed_presence(tmp_path)
    params = _seed_all(tmp_path)
    thread_id = params.pop("_thread_id")
    own_artifact = params.pop("_own_artifact")
    held_artifact = params.pop("_held_artifact")
    try:
        bundle = _build(istore, presence, tmp_path, **params)
    finally:
        presence.close()
        _close_all(params)
        conn.close()
        istore.close()

    assert bundle["takeout_version"] == 3
    for name in NEW_SECTIONS:
        assert name in bundle, name
        assert bundle[name]["owner_id"] == USER, name
        assert name in bundle["counts"], name

    # Presence completion: flat keys alongside the v1 keys.
    assert [e["event_id"] for e in bundle["presence_events"]] == ["e1"]
    assert bundle["presence_events"][0]["text"] == "owner event text"
    assert [c["claim_id"] for c in bundle["contribution_claims"]] == ["clm-1"]
    assert bundle["counts"]["presence_events"] == 1
    assert bundle["counts"]["contribution_claims"] == 1
    assert "training_signals" in bundle and "import_sessions" in bundle

    # Seeded content, shaped, owner only.
    assert [t["id"] for t in bundle["narrative"]["narrative_threads"]] == [thread_id]
    assert len(bundle["observations"]["observations"]) == 1
    assert bundle["observations"]["observations"][0]["interpretation"] == "owner interp"
    assert [c["text"] for c in bundle["followthrough"]["commitments"]] == ["Owner promise"]
    assert len(bundle["feedback"]["response_feedback"]) == 1
    assert bundle["feedback"]["response_feedback"][0]["note"] == "owner note"
    assert [r["personal_name"] for r in bundle["you_profile"]["you_profiles"]] == ["My Anchor"]
    assert [d["title"] for d in bundle["chalk"]["chalk_drawings"]] == ["Owner Map"]
    assert len(bundle["palace_layout"]["palace_layouts"]) == 1
    assert [t["twig_id"] for t in bundle["twigs"]["twigs"]] == ["guardian-cooking"]
    assert bundle["counts"]["personality"]["profile_versions"] == 1
    assert [c["conversation_id"] for c in bundle["conversations"]["conversations"]] == ["conv-own"]
    assert len(bundle["meetings"]["meetings"]) == 1
    assert bundle["meetings"]["meetings"][0]["user_id"] == USER
    assert [m["meeting_id"] for m in bundle["build_room"]["meetings"]] == ["m1"]
    assert [a["agent_id"] for a in bundle["agent_intake"]["connected_agents"]] == ["agent-own"]
    assert len(bundle["agent_intake"]["usage"]) == 1

    # Counts agree with the sections.
    for name in NEW_SECTIONS:
        for family, count in bundle["counts"][name].items():
            if isinstance(count, int):
                assert count == len(bundle[name][family]), (name, family)

    # The other user's material appears in no new section.
    for name in NEW_SECTIONS:
        blob = json.dumps(bundle[name])
        assert OTHER not in blob, name
        assert "Other signal" not in blob

    # Provenance: determinate rows export; held rows counts only.
    prov = bundle["provenance"]
    assert [a["artifact_id"] for a in prov["artifacts"]] == [own_artifact]
    assert prov["held_counts"]["artifacts"] == 1
    assert prov["held_counts"]["events"] == 1
    blob = json.dumps(prov)
    assert held_artifact not in blob
    assert "jointly held secret title" not in blob

    # VE completion: the 26 families ride along; exclusions stand.
    # (27 before the consent-preservation amendment: the
    # stance-history receipts rode along as an ordinary covered
    # family. The amendment — DEC-1's resolution — moves both
    # permission tables into the preserved class, outside the
    # covered set this export composes from; the settings row
    # itself was already held out by name. Neither permission
    # family is exported.)
    from local_ai.vision_execution.storage import (
        ERASURE_EXCLUDED_ACCOUNT_TABLES,
        ERASURE_EXCLUDED_GLOBAL_TABLES,
        VE_TAKEOUT_EXPORT_TABLES,
    )

    assert len(VE_TAKEOUT_EXPORT_TABLES) == 26
    ve = bundle["vision_execution"]
    for family in VE_TAKEOUT_EXPORT_TABLES:
        assert family in ve, family
    assert [r["id"] for r in ve["signals"]] == ["sig-own"]
    assert "user_permissions_settings" not in ve
    assert "user_permission_stance_history" not in ve
    for excluded in (*ERASURE_EXCLUDED_ACCOUNT_TABLES, *ERASURE_EXCLUDED_GLOBAL_TABLES):
        assert excluded not in ve


def test_missing_everything_bundle_is_stable_and_creates_nothing(
    tmp_path, monkeypatch
):
    from local_ai.vision_execution import storage as ve_storage

    conn = ve_storage.open_sqlite_with_ve_pragmas(
        tmp_path / "ve.db", check_same_thread=False
    )
    ve_storage.init_db(conn)
    monkeypatch.setattr(ve_storage, "get_connection", lambda: conn)

    istore = _identity(tmp_path)
    presence_path = tmp_path / "signals.db"
    from local_ai.presence_ingest.store import PresenceStore

    presence = PresenceStore(presence_path)

    missing = tmp_path / "missing"
    params = {
        "narrative_db_path": missing / "narrative.db",
        "observation_db_path": missing / "observations.db",
        "provenance_db_path": missing / "provenance.db",
        "followthrough_db_path": missing / "ft.db",
        "feedback_db_path": missing / "fb.db",
        "you_profile_db_path": missing / "you.db",
        "chalk_db_path": missing / "chalk.db",
        "palace_layout_db_path": missing / "palace.db",
        "twig_db_path": missing / "twigs.db",
        "personality_db_path": missing / "profiles.db",
        "conversation_db_path": missing / "conversations.db",
        "meeting_db_path": missing / "meetings.db",
        "development_db_path": missing / "development.db",
        "build_room_store_dir": missing / "build_room",
        "agent_intake_agents_db_path": missing / "agents.db",
        "agent_intake_zenaf_root": missing / "zenaf_home",
    }
    before = {str(p) for p in tmp_path.rglob("*")}
    try:
        bundle = _build(istore, presence, tmp_path, **params)
    finally:
        presence.close()
        conn.close()
        istore.close()
    after = {str(p) for p in tmp_path.rglob("*")}
    assert after - before == set()  # the export created no file
    assert not missing.exists()

    assert bundle["takeout_version"] == 3
    assert bundle["presence_events"] == []
    assert bundle["contribution_claims"] == []
    for name in NEW_SECTIONS:
        section = bundle[name]
        assert section["owner_id"] == USER, name
        for key, value in section.items():
            if key in ("owner_id", "store_dir", "held_counts"):
                continue
            assert value == [], (name, key)
        assert bundle["counts"][name], name
    assert bundle["provenance"]["held_counts"] == {
        "artifacts": 0, "disputes": 0, "events": 0, "links": 0,
    }
    assert bundle["development"]["owner_id"] == USER


def test_owner_check_is_first_and_unchanged(tmp_path):
    istore = _identity(tmp_path)

    class _Presence:
        def list_signals(self, status=None):
            return []

        def list_sessions(self):
            return []

    from local_ai.identity.erasure import ErasureRefused

    with pytest.raises(ErasureRefused):
        identity_service.build_takeout(
            store=istore,
            presence_store=_Presence(),
            requesting_user_id=OTHER,
            owner_resolver=lambda: USER,
        )
    istore.close()


def test_preexisting_sections_unchanged_shape(tmp_path):
    istore = _identity(tmp_path)
    identity_service.grant_scope("train:self", note="test", store=istore)

    class _Presence:
        def list_signals(self, status=None):
            return []

        def list_sessions(self):
            return []

        def close(self):
            pass

    bundle = identity_service.build_takeout(
        store=istore, presence_store=_Presence()
    )
    istore.close()
    assert bundle["takeout_version"] == 3
    assert set(bundle) >= {
        "takeout_version", "exported_at", "license", "signature_valid",
        "scope_ledger", "training_signals", "import_sessions",
        "vision_execution", "activity", "development", "counts",
    }
    assert bundle["signature_valid"] is True
    assert bundle["training_signals"] == []
    assert bundle["import_sessions"] == []
    assert bundle["activity"] == [] or isinstance(bundle["activity"], list)
    assert bundle["counts"]["scope_events"] == 1
    assert bundle["counts"]["approved_signals"] == 0
    # v2 VE empty shape: the original families, plus the completion
    # families as empty lists, and no held-out family.
    ve = bundle["vision_execution"]
    for family in (
        "initiatives", "projects", "tasks", "decisions",
        "diagnosis_proposals", "user_council_workspace",
    ):
        assert ve[family] == []
    assert ve["temporal_standing"]["fold_seq"] == 0
    assert "user_permissions_settings" not in ve

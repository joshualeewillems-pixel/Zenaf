"""Store-side takeout exports (Governance Completion Plan Step 1).

Each store that holds owner material gains ``export_user_material``
— every record family the store holds for the user, in the store's
own shaped form, owner only — mirroring
``DevelopmentStore.export_user_material``. Verified per store:

- shape and completeness against what the store holds;
- owner scoping: a second user's material never appears;
- empty store -> the stable empty shape;
- an export never creates a database file where none existed;
- the build-room (file) export leaves every file byte-identical.

The VE primitives cover only the covered families the takeout v2
section misses; excluded_account / excluded_global families stay
out, and ``user_permissions_settings`` is held out (DEC-1).
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path

import pytest

USER = "export-owner"
OTHER = "export-other"
TS0 = "2026-12-01T00:00:00+00:00"


def _assert_no_create(store, path: Path, empty: dict) -> None:
    """Close the store, remove its database, and prove the export
    returns the stable empty shape without recreating the file."""
    store.close()
    path.unlink()
    assert not path.exists()
    assert store.export_user_material(USER) == empty
    assert not path.exists()


# ---------------------------------------------------------------------------
# 1. Follow-through
# ---------------------------------------------------------------------------


def test_followthrough_export_shape_completeness_and_scoping(tmp_path):
    from local_ai.followthrough.store import FollowthroughStore

    store = FollowthroughStore(tmp_path / "ft.db")
    try:
        commitment = store.create_commitment(
            USER, "Ship the export slice", source_quote="I will ship it Friday"
        )
        store.create_commitment(OTHER, "Someone else's promise", source_quote="not yours")
        nudge = store.create_nudge(
            USER, "stale_task", "task", "task-1", "high",
            "No movement in a week", entity_title="Task One",
        )
        store.create_nudge(OTHER, "stale_task", "task", "task-2", "low", "theirs")
        store.set_growth("task", "task-1", USER, "growing")
        store.set_growth("task", "task-2", OTHER, "growing")
        store.log_event(USER, "nudge_created", nudge_id=nudge["id"], detail="stale_task")
        store.log_event(OTHER, "nudge_created", detail="theirs")

        out = store.export_user_material(USER)
        assert set(out) == {
            "commitments",
            "followthrough_nudges",
            "entity_growth",
            "engine_events",
        }
        assert [c["id"] for c in out["commitments"]] == [commitment["id"]]
        assert out["commitments"][0]["text"] == "Ship the export slice"
        assert out["commitments"][0]["source_quote"] == "I will ship it Friday"
        assert [n["id"] for n in out["followthrough_nudges"]] == [nudge["id"]]
        assert out["followthrough_nudges"][0]["why_text"] == "No movement in a week"
        assert len(out["entity_growth"]) == 1
        assert out["entity_growth"][0]["entity_id"] == "task-1"
        assert out["entity_growth"][0]["state"] == "growing"
        assert len(out["engine_events"]) == 1
        assert out["engine_events"][0]["event"] == "nudge_created"
        # Nothing of the second user's, anywhere.
        blob = json.dumps(out)
        assert OTHER not in blob
        assert "Someone else's promise" not in blob
    finally:
        store.close()


def test_followthrough_export_empty_and_no_create(tmp_path):
    from local_ai.followthrough.store import FollowthroughStore

    path = tmp_path / "ft.db"
    store = FollowthroughStore(path)
    empty = {
        "commitments": [],
        "followthrough_nudges": [],
        "entity_growth": [],
        "engine_events": [],
    }
    assert store.export_user_material(USER) == empty
    _assert_no_create(store, path, empty)


# ---------------------------------------------------------------------------
# 2. Feedback
# ---------------------------------------------------------------------------


def test_feedback_export_shape_completeness_and_scoping(tmp_path):
    from local_ai.feedback.store import FeedbackStore

    store = FeedbackStore(tmp_path / "fb.db")
    try:
        mine = store.add_feedback(
            USER, "resp-1", "conv-1", "guardian", 4,
            ["clear", "warm"], "Loved the framing here",
        )
        store.add_feedback(OTHER, "resp-2", "conv-1", "guardian", 1, [], "not yours")
        out = store.export_user_material(USER)
        assert set(out) == {"response_feedback"}
        assert len(out["response_feedback"]) == 1
        row = out["response_feedback"][0]
        assert row["id"] == mine["id"]
        assert row["checks"] == ["clear", "warm"]
        assert row["note"] == "Loved the framing here"
        assert row["slider"] == 4
        assert OTHER not in json.dumps(out)
    finally:
        store.close()


def test_feedback_export_empty_and_no_create(tmp_path):
    from local_ai.feedback.store import FeedbackStore

    path = tmp_path / "fb.db"
    store = FeedbackStore(path)
    empty = {"response_feedback": []}
    assert store.export_user_material(USER) == empty
    _assert_no_create(store, path, empty)


# ---------------------------------------------------------------------------
# 3. You profiles
# ---------------------------------------------------------------------------


def test_you_profile_export_shape_completeness_and_scoping(tmp_path):
    from local_ai.you_profile.store import YouProfileStore

    store = YouProfileStore(tmp_path / "you.db")
    try:
        store.upsert(
            USER, "guardian", personal_name="My Anchor",
            avatar_ref="asset://echo/guardian.png",
            current_snapshot_id="snap-42",
        )
        store.upsert(USER, "weaver", personal_name="Threadkeeper")
        store.upsert(OTHER, "guardian", personal_name="Not Yours")
        out = store.export_user_material(USER)
        assert set(out) == {"you_profiles"}
        assert [r["archetype_id"] for r in out["you_profiles"]] == [
            "guardian",
            "weaver",
        ]
        guardian = out["you_profiles"][0]
        assert guardian["personal_name"] == "My Anchor"
        assert guardian["avatar_ref"] == "asset://echo/guardian.png"
        assert guardian["current_snapshot_id"] == "snap-42"
        assert "Not Yours" not in json.dumps(out)
    finally:
        store.close()


def test_you_profile_export_empty_and_no_create(tmp_path):
    from local_ai.you_profile.store import YouProfileStore

    path = tmp_path / "you.db"
    store = YouProfileStore(path)
    empty = {"you_profiles": []}
    assert store.export_user_material(USER) == empty
    _assert_no_create(store, path, empty)


# ---------------------------------------------------------------------------
# 4. Chalk drawings
# ---------------------------------------------------------------------------


def test_chalk_export_shape_completeness_and_scoping(tmp_path):
    from local_ai.conversation.chalk_store import ChalkStore

    store = ChalkStore(tmp_path / "chalk.db")
    try:
        marks = [{"kind": "stamp", "glyph": "star", "x": 3, "y": 4}]
        mine = store.record_drawing(
            user_id=USER, conversation_id="conv-1", title="A Map",
            space={"w": 40, "h": 30}, marks=marks,
            subject_type="task", subject_id="task-1",
        )
        store.record_drawing(
            user_id=OTHER, conversation_id="conv-9", title="Theirs",
            space={"w": 10, "h": 10}, marks=[],
        )
        out = store.export_user_material(USER)
        assert set(out) == {"chalk_drawings"}
        assert len(out["chalk_drawings"]) == 1
        drawing = out["chalk_drawings"][0]
        assert drawing["id"] == mine["id"]
        assert drawing["title"] == "A Map"
        assert drawing["marks"] == marks
        assert drawing["space"] == {"w": 40, "h": 30}
        assert drawing["user_id"] == USER
        assert "Theirs" not in json.dumps(out)
    finally:
        store.close()


def test_chalk_export_empty_and_no_create(tmp_path):
    from local_ai.conversation.chalk_store import ChalkStore

    path = tmp_path / "chalk.db"
    store = ChalkStore(path)
    empty = {"chalk_drawings": []}
    assert store.export_user_material(USER) == empty
    _assert_no_create(store, path, empty)


# ---------------------------------------------------------------------------
# 5. Palace layouts
# ---------------------------------------------------------------------------


def _layout_record() -> dict:
    return {
        "version": 1,
        "scale": 2.5,
        "positions": {"task-1": [10.0, 20.0], "task-2": [30.0, 40.0]},
        "weights": {"task-1": 1.5, "task-2": 0.75},
        "lastTransition": {"reflow": True, "steppedDown": 1, "movedRooms": 2},
        "unplaced": [
            {"id": "task-3", "radius": 4.0, "cause": "PROVEN_INFEASIBLE"}
        ],
    }


def test_palace_layout_export_shape_completeness_and_scoping(tmp_path):
    from local_ai.conversation.palace_layout_store import PalaceLayoutStore

    store = PalaceLayoutStore(tmp_path / "palace.db")
    try:
        store.put_layout(user_id=USER, project_id="proj-1", record=_layout_record())
        store.put_layout(user_id=USER, project_id="proj-2", record=_layout_record())
        store.put_layout(user_id=OTHER, project_id="proj-1", record=_layout_record())
        out = store.export_user_material(USER)
        assert set(out) == {"palace_layouts"}
        assert [r["project_id"] for r in out["palace_layouts"]] == [
            "proj-1",
            "proj-2",
        ]
        first = out["palace_layouts"][0]
        assert first["user_id"] == USER
        assert first["record"] == _layout_record()
        assert first["record"]["positions"]["task-2"] == [30.0, 40.0]
        assert OTHER not in json.dumps(out)
    finally:
        store.close()


def test_palace_layout_export_empty_and_no_create(tmp_path):
    from local_ai.conversation.palace_layout_store import PalaceLayoutStore

    path = tmp_path / "palace.db"
    store = PalaceLayoutStore(path)
    empty = {"palace_layouts": []}
    assert store.export_user_material(USER) == empty
    _assert_no_create(store, path, empty)


# ---------------------------------------------------------------------------
# 6. Twigs
# ---------------------------------------------------------------------------


def test_twig_export_shape_completeness_and_scoping(tmp_path):
    from local_ai.council.twigs import TwigRecord, TwigStore

    store = TwigStore(tmp_path / "twigs.db")
    try:
        store.save(
            TwigRecord(
                twig_id="guardian-cooking", user_id=USER, parent_id="guardian",
                domain="cooking", domain_label="Cooking",
                display_name="Guardian of Cooking",
                strand_weights={"voice": 0.6, "logic": 0.4},
                prompt_frame="When the conversation turns to cooking…",
                status="approved", signal_count=27, created_at=TS0,
            )
        )
        store.save(
            TwigRecord(
                twig_id="weaver-cooking", user_id=OTHER, parent_id="weaver",
                domain="cooking", domain_label="Cooking",
                display_name="Weaver of Cooking",
                strand_weights={"voice": 1.0}, prompt_frame="theirs",
                status="proposed", signal_count=21, created_at=TS0,
            )
        )
        out = store.export_user_material(USER)
        assert set(out) == {"twigs"}
        assert len(out["twigs"]) == 1
        twig = out["twigs"][0]
        assert twig["twig_id"] == "guardian-cooking"
        assert twig["domain"] == "cooking"
        assert twig["strand_weights"] == {"voice": 0.6, "logic": 0.4}
        assert twig["prompt_frame"] == "When the conversation turns to cooking…"
        assert twig["status"] == "approved"
        assert twig["signal_count"] == 27
        assert OTHER not in json.dumps(out)
    finally:
        store.close()


def test_twig_export_empty_and_no_create(tmp_path):
    from local_ai.council.twigs import TwigStore

    path = tmp_path / "twigs.db"
    store = TwigStore(path)
    empty = {"twigs": []}
    assert store.export_user_material(USER) == empty
    # TwigStore keeps its path privately; _assert_no_create's unlink
    # target is the same file.
    _assert_no_create(store, path, empty)


# ---------------------------------------------------------------------------
# 7. Build room (file store)
# ---------------------------------------------------------------------------


def _hash_tree(root: Path) -> dict[str, str]:
    return {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(root.iterdir())
        if p.is_file()
    }


def test_build_room_export_contents_and_byte_identical(tmp_path):
    from local_ai.build_room.export import export_user_material

    store = tmp_path / "build_room"
    store.mkdir()
    transcript = {
        "meeting_id": "m1",
        "entries": [
            {"kind": "convene", "participant": "Reynard (convener)",
             "text": "Work item: exports", "ts": 1.0},
            {"kind": "contribution", "participant": "GPT",
             "text": "Verbatim words stay verbatim.", "ts": 2.0},
        ],
    }
    artifact = {"meeting_id": "m1", "status": "draft", "claims": []}
    (store / "meeting_m1.transcript.json").write_text(
        json.dumps(transcript), encoding="utf-8"
    )
    (store / "meeting_m1.draft_artifact.json").write_text(
        json.dumps(artifact), encoding="utf-8"
    )
    (store / "usage.jsonl").write_text(
        json.dumps({"ts": 1.0, "meeting_id": "m1", "outcome": "generated"})
        + "\n"
        + json.dumps({"ts": 2.0, "meeting_id": "m1", "outcome": "settled"})
        + "\n",
        encoding="utf-8",
    )
    before = _hash_tree(store)

    out = export_user_material(store)

    assert out["store_dir"] == str(store)
    assert [m["meeting_id"] for m in out["meetings"]] == ["m1"]
    meeting = out["meetings"][0]
    assert meeting["transcript"] == transcript
    assert meeting["draft_artifact"] == artifact
    assert meeting["comparison_capture"] is None
    assert [u["outcome"] for u in out["usage"]] == ["generated", "settled"]
    assert {f["file"] for f in out["files"]} == {
        "meeting_m1.transcript.json",
        "meeting_m1.draft_artifact.json",
        "usage.jsonl",
    }
    for meta in out["files"]:
        assert meta["sha256"] == before[meta["file"]]
        assert meta["size_bytes"] == (store / meta["file"]).stat().st_size
    # The export is a pure read: every file byte-identical afterwards.
    assert _hash_tree(store) == before


def test_build_room_export_missing_dir_is_empty_and_not_created(tmp_path):
    from local_ai.build_room.export import export_user_material

    missing = tmp_path / "no_such_dir"
    out = export_user_material(missing)
    assert out == {
        "store_dir": str(missing),
        "meetings": [],
        "usage": [],
        "files": [],
    }
    assert not missing.exists()


def test_build_room_export_empty_dir(tmp_path):
    from local_ai.build_room.export import export_user_material

    out = export_user_material(tmp_path)
    assert out["meetings"] == []
    assert out["usage"] == []
    assert out["files"] == []


# ---------------------------------------------------------------------------
# 8. Vision Execution — the families the takeout section misses
# ---------------------------------------------------------------------------


def _ins(conn: sqlite3.Connection, table: str, **cols) -> None:
    names = ", ".join(cols)
    marks = ", ".join("?" for _ in cols)
    conn.execute(
        f"INSERT INTO {table} ({names}) VALUES ({marks})", tuple(cols.values())
    )


def _ve_conn(path: Path) -> sqlite3.Connection:
    from local_ai.vision_execution import storage as S

    conn = S.open_sqlite_with_ve_pragmas(path, check_same_thread=False)
    S.init_db(conn)
    return conn


def _seed_ve(conn: sqlite3.Connection) -> None:
    for uid in (USER, OTHER):
        _ins(conn, "users", id=uid, email=f"{uid}@example.test",
             password_hash="x", display_name=uid, created_at=TS0, updated_at=TS0)
    # The named missing families, for both users.
    _ins(conn, "signals", id="sig-own", kind="note", title="Owner signal",
         user_id=USER, created_at=TS0, updated_at=TS0)
    _ins(conn, "signals", id="sig-other", kind="note", title="Other signal",
         user_id=OTHER, created_at=TS0, updated_at=TS0)
    _ins(conn, "execution_steps", id="step-own", user_id=USER,
         scope_type="project", scope_id="proj-1", title="Owner step",
         created_at=TS0, updated_at=TS0)
    _ins(conn, "execution_steps", id="step-other", user_id=OTHER,
         scope_type="project", scope_id="proj-1", title="Other step",
         created_at=TS0, updated_at=TS0)
    # Workspace messages are scoped by authorship (the erasure rule):
    # a message TO the owner FROM the other user is the sender's record.
    _ins(conn, "workspace_messages", id="msg-own", from_user_id=USER,
         to_user_id=OTHER, title="Owner wrote this", body_json="{}",
         created_at=TS0)
    _ins(conn, "workspace_messages", id="msg-other", from_user_id=OTHER,
         to_user_id=USER, title="Other wrote this", body_json="{}",
         created_at=TS0)
    _ins(conn, "task_proposals", id="prop-own", user_id=USER,
         conversation_id="conv-1", source_message_id="m-1", block_index=0,
         proposal_index=0, seat="guardian", title="Owner proposal",
         created_at=TS0, updated_at=TS0)
    _ins(conn, "task_proposals", id="prop-other", user_id=OTHER,
         conversation_id="conv-1", source_message_id="m-2", block_index=0,
         proposal_index=0, seat="guardian", title="Other proposal",
         created_at=TS0, updated_at=TS0)
    for table, prefix in (
        ("capability_offers", "cap"),
        ("material_requests", "mrq"),
        ("material_offers", "mof"),
        ("seat_requests", "srq"),
    ):
        _ins(conn, table, id=f"{prefix}-own", user_id=USER,
             title=f"Owner {table}", state_changed_at=TS0,
             created_at=TS0, updated_at=TS0)
        _ins(conn, table, id=f"{prefix}-other", user_id=OTHER,
             title=f"Other {table}", state_changed_at=TS0,
             created_at=TS0, updated_at=TS0)
    _ins(conn, "aspiration_profile", user_id=USER,
         core_aim="Owner aim", updated_at=TS0)
    _ins(conn, "aspiration_profile", user_id=OTHER,
         core_aim="Other aim", updated_at=TS0)
    _ins(conn, "aspiration_inference_log", id="ail-own", user_id=USER,
         snapshot_json="{}", created_at=TS0)
    _ins(conn, "aspiration_inference_log", id="ail-other", user_id=OTHER,
         snapshot_json="{}", created_at=TS0)
    _ins(conn, "aspiration_proposals", id="apr-own", user_id=USER,
         theme="Owner theme", created_at=TS0, updated_at=TS0)
    _ins(conn, "aspiration_proposals", id="apr-other", user_id=OTHER,
         theme="Other theme", created_at=TS0, updated_at=TS0)
    # Already exported by the takeout section: must NOT ride here.
    _ins(conn, "initiatives", id="init-own", user_id=USER, title="Owner init",
         created_at=TS0, updated_at=TS0)
    # Excluded by classification: account + global families.
    _ins(conn, "sessions", id="ses-own", user_id=USER, token_hash="th",
         created_at=TS0, expires_at="2027-01-01T00:00:00+00:00")
    _ins(conn, "studio_system_settings", key="k", value_json="{}",
         updated_at=TS0)
    # Held out pending DEC-1 (classified covered; routed around).
    _ins(conn, "user_permissions_settings", user_id=USER, updated_at=TS0)
    conn.commit()


def test_ve_export_missing_families_scoping_and_exclusions(tmp_path):
    from local_ai.vision_execution import storage as S

    conn = _ve_conn(tmp_path / "ve.db")
    try:
        _seed_ve(conn)
        out = S.export_user_material(USER, conn)

        # Exactly the covered families the takeout section misses,
        # minus the DEC-1 hold-out.
        assert set(out) == set(S.VE_TAKEOUT_EXPORT_TABLES)
        assert "user_permissions_settings" not in out
        for already in S.TAKEOUT_SECTION_EXPORTED_TABLES:
            assert already not in out
        for excluded in (
            *S.ERASURE_EXCLUDED_ACCOUNT_TABLES,
            *S.ERASURE_EXCLUDED_GLOBAL_TABLES,
        ):
            assert excluded not in out

        assert [r["id"] for r in out["signals"]] == ["sig-own"]
        assert [r["id"] for r in out["execution_steps"]] == ["step-own"]
        assert [r["id"] for r in out["workspace_messages"]] == ["msg-own"]
        assert [r["id"] for r in out["task_proposals"]] == ["prop-own"]
        assert [r["id"] for r in out["capability_offers"]] == ["cap-own"]
        assert [r["id"] for r in out["material_requests"]] == ["mrq-own"]
        assert [r["id"] for r in out["material_offers"]] == ["mof-own"]
        assert [r["id"] for r in out["seat_requests"]] == ["srq-own"]
        assert [r["user_id"] for r in out["aspiration_profile"]] == [USER]
        assert out["aspiration_profile"][0]["core_aim"] == "Owner aim"
        assert [r["id"] for r in out["aspiration_inference_log"]] == ["ail-own"]
        assert [r["id"] for r in out["aspiration_proposals"]] == ["apr-own"]

        # The other user's export is the mirror image, and the
        # message the owner received is the OTHER user's record.
        other_out = S.export_user_material(OTHER, conn)
        assert [r["id"] for r in other_out["signals"]] == ["sig-other"]
        assert [r["id"] for r in other_out["workspace_messages"]] == ["msg-other"]
        # No OTHER-owned row appears in the owner's export. (The
        # owner's own workspace message legitimately names OTHER in
        # its to_user_id recipient field — that is the owner's row.)
        blob = json.dumps(out)
        for marker in (
            "sig-other", "step-other", "msg-other", "prop-other",
            "cap-other", "mrq-other", "mof-other", "srq-other",
            "ail-other", "apr-other", "Other signal", "Other step",
            "Other wrote this", "Other proposal", "Other aim",
            "Other theme",
        ):
            assert marker not in blob
    finally:
        conn.close()


def test_ve_export_empty_store_shape(tmp_path):
    from local_ai.vision_execution import storage as S

    conn = _ve_conn(tmp_path / "ve.db")
    try:
        out = S.export_user_material(USER, conn)
        assert set(out) == set(S.VE_TAKEOUT_EXPORT_TABLES)
        assert all(rows == [] for rows in out.values())
    finally:
        conn.close()


def test_ve_export_no_database_no_create(tmp_path, monkeypatch):
    from local_ai.vision_execution import storage as S

    missing = tmp_path / "vision_execution.db"
    monkeypatch.setattr(S, "_DB_PATH", missing)
    out = S.export_user_material(USER)
    assert set(out) == set(S.VE_TAKEOUT_EXPORT_TABLES)
    assert all(rows == [] for rows in out.values())
    assert not missing.exists()

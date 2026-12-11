"""S4 governance completion — end-to-end verification (founder's
rulings 2026-11-28).

The code-only registration (PR #506) declared diagnosis_proposals
ungoverned and pinned that declaration with honesty tests. This
file verifies the completion that retired the declaration:

  1. **Classification completeness** — every table in a fresh VE
     database is classified covered / account-exclusion /
     global-exclusion; nothing is unclassified, so no future
     table can silently become an ungoverned copy.
  2. **Complete erasure** — the wired delete flow, run over a
     fixture installation whose VE database holds the owner's
     record architecture AND a second user's, erases the owner's
     covered rows to a zero recount, leaves the second user's
     rows byte-identical, leaves the account-infrastructure
     tables intact (the owner row included), and seals a receipt
     bound to the current coverage statement (coverage/8 since
     the consent-preservation amendment, founder's ruling
     2026-12-07 — coverage/7 before it) with a
     vision_execution status line. Under the amendment the
     owner's permission state and permission receipts survive
     the erasure: they are the visitor's own grants and denials,
     not accumulated intelligence.
  3. **Legacy generations** — a legacy four-store record and a
     /1.1 four-store record still verify and replay under their
     own bindings; a /1.1 standing operation resumes and
     completes over its OWN four-store manifest (it does not
     widen to VE); a store set that disagrees with its token's
     generation fails closed in the reader.
  4. **Takeout v2** — the bundle carries the owner's VE material
     (entities, the full decisions log in seq order, diagnosis
     version history with authorship and basis, a temporal
     standing snapshot whose fold_seq matches an independently
     computed fold, developmental trajectories, council material)
     and NONE of the second user's; the v1 sections are stable.
  5. **No VE database** — the flow completes with the VE step
     verified-empty and does not create the file.

Fixtures mirror test_steward_d2_erasure's Env, extended with a
temp-file VE database populated by fixture-level inserts.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3

import pytest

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
    COVERAGE_STATEMENT_V8,
    LEGACY_REPLAY_LABEL,
    _save_operation_row,
)
from local_ai.identity.store import IdentityStore
from local_ai.narrative.eligibility import read_operation_records
from local_ai.narrative.store import NarrativeStore
from local_ai.presence_ingest.store import PresenceStore
from local_ai.vision_execution import storage as S
from local_ai.vision_execution import temporal_standing as TS

USER = "ve-owner"
OTHER = "ve-other"
TS0 = "2026-11-01T00:00:00+00:00"
T_OLD = "2026-11-15T00:00:00+00:00"

SEVEN_STORES = {
    "presence",
    "narrative",
    "observations",
    "vision_execution",
    "activity",
    "development",
    "identity",
}
TWELVE_STORES = {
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
}
FIFTEEN_STORES = TWELVE_STORES | {"chalk", "followthrough", "feedback"}
SIXTEEN_STORES = FIFTEEN_STORES | {"isp_docgen"}
TWENTY_ONE_STORES = SIXTEEN_STORES | {
    "palace_layout", "twigs", "you_profile", "pipeline", "build_room",
}
SIX_STORES = {
    "presence",
    "narrative",
    "observations",
    "vision_execution",
    "activity",
    "identity",
}
FIVE_STORES = {
    "presence",
    "narrative",
    "observations",
    "vision_execution",
    "provenance",
    "identity",
}
FOUR_STORES = {"presence", "narrative", "observations", "identity"}


def _ins(conn, table: str, **cols) -> None:
    names = ", ".join(cols)
    marks = ", ".join("?" for _ in cols)
    conn.execute(
        f"INSERT INTO {table} ({names}) VALUES ({marks})",
        tuple(cols.values()),
    )


def _ve_conn(path) -> sqlite3.Connection:
    conn = S.open_sqlite_with_ve_pragmas(path, check_same_thread=False)
    S.init_db(conn)
    return conn


def _seed_ve(conn) -> None:
    """The owner's record architecture + a second user's, across
    covered and excluded tables (fixture-level inserts)."""
    # Account infrastructure (excluded): both users' rows, plus
    # the owner's session / credentials / settings.
    for uid, email in ((USER, "owner@example.test"), (OTHER, "other@example.test")):
        _ins(conn, "users", id=uid, email=email, password_hash="x",
             display_name=uid, created_at=TS0, updated_at=TS0)
    _ins(conn, "sessions", id="ses-own", user_id=USER, token_hash="th-own",
         created_at=TS0, expires_at="2027-01-01T00:00:00+00:00")
    _ins(conn, "user_llm_profile", user_id=USER, default_provider="meta",
         updated_at=TS0)
    _ins(conn, "user_llm_provider_credentials", id="cred-own", user_id=USER,
         provider="meta", api_key_ciphertext="ciphertext", updated_at=TS0)
    _ins(conn, "user_notification_settings", user_id=USER, prefs_json="{}",
         updated_at=TS0)

    # Persons + capacity.
    _ins(conn, "persons", id="per-own", name="Owner Person", user_id=USER,
         created_at=TS0, updated_at=TS0)
    _ins(conn, "persons", id="per-oth", name="Other Person", user_id=OTHER,
         created_at=TS0, updated_at=TS0)
    _ins(conn, "capacity_profiles", person_id="per-own",
         weekly_capacity_hours=10.0, user_id=USER,
         created_at=TS0, updated_at=TS0)
    _ins(conn, "capacity_profiles", person_id="per-oth",
         weekly_capacity_hours=8.0, user_id=OTHER,
         created_at=TS0, updated_at=TS0)

    # Initiatives / projects / tasks for both users.
    _ins(conn, "initiatives", id="ini-own", user_id=USER, title="Own init",
         owner_id="per-own", created_at=TS0, updated_at=TS0)
    _ins(conn, "initiatives", id="ini-oth", user_id=OTHER, title="Other init",
         created_at=TS0, updated_at=TS0)
    _ins(conn, "initiative_seats", id="seat-own", initiative_id="ini-own",
         role="lead", assigned_person_id="per-own",
         created_at=TS0, updated_at=TS0)
    _ins(conn, "projects", id="prj-own", user_id=USER, initiative_id="ini-own",
         title="Own project", owner_id="per-own",
         created_at=TS0, updated_at=TS0)
    _ins(conn, "projects", id="prj-oth", user_id=OTHER, title="Other project",
         created_at=TS0, updated_at=TS0)
    _ins(conn, "tasks", id="tsk-own-1", user_id=USER, project_id="prj-own",
         title="Own task 1", created_at=TS0, updated_at=TS0)
    _ins(conn, "tasks", id="tsk-own-2", user_id=USER, project_id="prj-own",
         parent_task_id="tsk-own-1", title="Own task 2",
         created_at=TS0, updated_at=TS0)
    _ins(conn, "tasks", id="tsk-oth", user_id=OTHER, project_id="prj-oth",
         title="Other task", created_at=TS0, updated_at=TS0)
    _ins(conn, "execution_steps", id="step-own", user_id=USER,
         scope_type="project", scope_id="prj-own", title="Step",
         created_at=TS0, updated_at=TS0)

    # Ideas + checklists. One checklist item is NULL-scoped (a
    # legacy unscoped row) on the owner's idea: the closure must
    # take it. One NULL-scoped signal points at the OTHER user's
    # project: the closure must leave it.
    _ins(conn, "ideas", id="idea-own", user_id=USER, title="Own idea",
         created_at=TS0, updated_at=TS0)
    _ins(conn, "ideas", id="idea-oth", user_id=OTHER, title="Other idea",
         created_at=TS0, updated_at=TS0)
    _ins(conn, "checklist_items", id="chk-own", user_id=USER,
         idea_id="idea-own", title="Own check", created_at=TS0, updated_at=TS0)
    _ins(conn, "checklist_items", id="chk-own-2", user_id=None,
         idea_id="idea-own", parent_id="chk-own", title="Legacy check",
         created_at=TS0, updated_at=TS0)
    _ins(conn, "checklist_item_dependencies", item_id="chk-own-2",
         depends_on_item_id="chk-own", created_at=TS0)

    # Assets, core profile, briefs, shareables.
    _ins(conn, "assets", id="ast-own", user_id=USER, name="Own asset",
         owner_id="per-own", created_at=TS0, updated_at=TS0)
    _ins(conn, "core_profiles", id="core-own", user_id=USER, name="Own core",
         created_at=TS0, updated_at=TS0)
    _ins(conn, "content_briefs", id="brief-own", user_id=USER, title="Brief",
         created_at=TS0, updated_at=TS0)
    _ins(conn, "seat_requests", id="sr-own", user_id=USER, title="Seat req",
         state_changed_at=TS0, created_at=TS0, updated_at=TS0)

    # Decisions (the lineage spine).
    _ins(conn, "decisions", id="dec-own-1", user_id=USER,
         entity_type="project", entity_id="prj-own",
         decision_type="project_created", created_at=TS0)
    _ins(conn, "decisions", id="dec-own-2", user_id=USER,
         entity_type="task", entity_id="tsk-own-1",
         decision_type="task_created", created_at=TS0)
    _ins(conn, "decisions", id="dec-oth-1", user_id=OTHER,
         entity_type="project", entity_id="prj-oth",
         decision_type="project_created", created_at=TS0)

    # Signals: the owner's, and the NULL-scoped one pointing at
    # the other user's project (must survive).
    _ins(conn, "signals", id="sig-own", user_id=USER, kind="note",
         title="Own signal", linked_project_id="prj-own",
         created_at=TS0, updated_at=TS0)
    _ins(conn, "signals", id="sig-null-oth", user_id=None, kind="note",
         title="Unscoped signal", linked_project_id="prj-oth",
         created_at=TS0, updated_at=TS0)
    _ins(conn, "prompt_signals", id="ps-own", user_id=USER,
         prompt_id="prompt-1", action="engaged", entity_type="project",
         entity_id="prj-own", created_at=TS0)

    # Council material.
    _ins(conn, "council_stream_runs", id="csr-own", user_id=USER,
         artifact_json="{}", created_at=TS0)
    _ins(conn, "council_stream_runs", id="csr-oth", user_id=OTHER,
         artifact_json="{}", created_at=TS0)
    _ins(conn, "user_council_workspace", user_id=USER,
         perspectives_json="{}", updated_at=TS0)
    _ins(conn, "user_council_workspace", user_id=OTHER,
         perspectives_json="{}", updated_at=TS0)

    # Developmental trajectories.
    _ins(conn, "node_vitality", id="nv-own", user_id=USER,
         entity_type="project", entity_id="prj-own",
         last_assessed_at=TS0)
    _ins(conn, "node_vitality", id="nv-oth", user_id=OTHER,
         entity_type="project", entity_id="prj-oth",
         last_assessed_at=TS0)
    _ins(conn, "node_judgment_history", id="njh-own", user_id=USER,
         entity_type="project", entity_id="prj-own", verdict_kind="keep",
         effect="none", state="standing", mechanism_mode="direct",
         decision_id="dec-own-1", trunk_json="{}", created_at=TS0)
    _ins(conn, "arc_detection_candidates", id="arc-own", user_id=USER,
         source_entity_type="project", source_entity_id="prj-own",
         heuristic_version="v1", t_avoid_reading_id="r1",
         t_eng_reading_id="r2", t_complete_at=TS0,
         detector_confidence=0.5, created_at=TS0)

    # Aspiration family.
    _ins(conn, "aspiration_profile", user_id=USER, core_aim="Aim",
         updated_at=TS0)
    _ins(conn, "aspiration_proposals", id="aspp-own", user_id=USER,
         theme="Theme", created_at=TS0, updated_at=TS0)
    _ins(conn, "aspiration_inference_log", id="ail-own", user_id=USER,
         snapshot_json="{}", created_at=TS0)

    # Remaining covered families.
    _ins(conn, "seat_unlocks", user_id=USER, seat_ref="mentor",
         unlocked_at=TS0)
    _ins(conn, "upload_outcome_creations", outcome_id="uoc-own",
         user_id=USER, ve_kind="task", ve_id="tsk-own-1", created_at=TS0)
    _ins(conn, "task_proposals", id="tp-own", user_id=USER,
         conversation_id="conv-1", source_message_id="msg-1",
         block_index=0, proposal_index=0, seat="champion",
         title="Proposed task", created_at=TS0, updated_at=TS0)
    _ins(conn, "strand_weightings", user_id=USER, entity_type="project",
         entity_id="prj-own", weights_json="{}", updated_at=TS0)
    _ins(conn, "user_permissions_settings", user_id=USER,
         permissions_json="{}", updated_at=TS0)
    _ins(conn, "user_permission_stance_history", user_id=USER,
         capability="cap", row_key="k", new_stance="allow",
         changed_at=TS0)
    # Workspace messages: the owner's own sent message is the
    # owner's record; the message addressed TO the owner is the
    # sender's record and survives.
    _ins(conn, "workspace_messages", id="wm-own", from_user_id=USER,
         to_user_id=OTHER, title="From owner", body_json="{}",
         created_at=TS0)
    _ins(conn, "workspace_messages", id="wm-to-own", from_user_id=OTHER,
         to_user_id=USER, title="To owner", body_json="{}",
         created_at=TS0)

    # Diagnosis proposals: two versions for the owner's project
    # (authorship + basis in the stored payloads), one of the
    # other user's.
    diagnosis_v1 = json.dumps({
        "narrative": "First reading.",
        "authorship": {"kind": "template_scaffold"},
    })
    diagnosis_v2 = json.dumps({
        "narrative": "Authored reading.",
        "authorship": {
            "kind": "seat_authored",
            "seat_id": "champion",
            "conversation_id": "conv-9",
        },
    })
    basis = json.dumps({
        "fold_seq": 2,
        "kernel_version": "1.0.0",
        "assumption_set_id": "as-1",
    })
    _ins(conn, "diagnosis_proposals", id="diag-own-1", user_id=USER,
         project_id="prj-own", version=1, state="superseded",
         diagnosis=diagnosis_v1, basis=basis,
         created_at=TS0, updated_at=TS0)
    _ins(conn, "diagnosis_proposals", id="diag-own-2", user_id=USER,
         project_id="prj-own", version=2, supersedes_id="diag-own-1",
         state="pending", diagnosis=diagnosis_v2, basis=basis,
         created_at=TS0, updated_at=TS0)
    _ins(conn, "diagnosis_proposals", id="diag-oth-1", user_id=OTHER,
         project_id="prj-oth", version=1, state="pending",
         diagnosis=diagnosis_v1, basis=basis,
         created_at=TS0, updated_at=TS0)
    conn.commit()


class Env:
    """One hermetic installation: identity + narrative +
    observations + presence on temp files, VE on a temp file."""

    def __init__(self, tmp_path, *, with_ve: bool = True):
        self.dir = tmp_path
        tmp_path.mkdir(parents=True, exist_ok=True)
        self.istore = IdentityStore(db_path=tmp_path / "identity.db")
        identity_service.issue_license(owner_id=USER, store=self.istore)
        self.license_id = self.istore.get_license().license_id
        self.nstore = NarrativeStore(db_path=tmp_path / "narrative.db")
        self.ostore = ObservationStore(db_path=tmp_path / "observations.db")
        self.pdb = tmp_path / "signals.db"
        self.pstore = PresenceStore(db_path=self.pdb)
        self.uploads = tmp_path / "uploads"
        self.uploads.mkdir()
        self.log = tmp_path / "activity.log"
        self.log.write_text("", encoding="utf-8")
        self.ve_path = tmp_path / "vision_execution.db"
        self.ve = None
        if with_ve:
            self.ve = _ve_conn(self.ve_path)
            _seed_ve(self.ve)

    def delete(self, **overrides):
        kwargs = dict(
            store=self.istore,
            requesting_user_id=USER,
            narrative_store=self.nstore,
            observation_store=self.ostore,
            presence_store=self.pstore,
            presence_upload_root=self.uploads,
            presence_db_path=self.pdb,
            ve_db_path=self.ve_path,
            log_path=self.log,
            owner_resolver=lambda: USER,
        )
        kwargs.update(overrides)
        return identity_service.delete_all("DELETE", **kwargs)

    def reader(self, user_id=USER):
        return read_operation_records(self.istore, user_id)


@pytest.fixture()
def env(tmp_path):
    return Env(tmp_path)


def _count(conn, sql: str, params: tuple = ()) -> int:
    return int(conn.execute(sql, params).fetchone()[0])


def _other_rows(conn, table: str) -> list[tuple]:
    """The second user's rows in a covered table, byte-compared
    across the erasure (sorted full-row tuples)."""
    cols = [r[1] for r in conn.execute(f"PRAGMA table_info({table})")]
    rows = conn.execute(f"SELECT * FROM {table}").fetchall()
    out = []
    for row in rows:
        d = dict(zip(cols, row))
        if d.get("user_id") == OTHER or d.get("from_user_id") == OTHER:
            out.append(tuple(row))
    return sorted(out, key=repr)


# ---------------------------------------------------------------------------
# 1. Classification completeness
# ---------------------------------------------------------------------------


def test_classification_is_complete_over_live_schema(tmp_path):
    conn = _ve_conn(tmp_path / "fresh.db")
    classification = S.erasure_table_classification(conn)
    assert "unclassified" not in classification.values()
    covered = {t for t, v in classification.items() if v == "covered"}
    account = {t for t, v in classification.items() if v == "excluded_account"}
    global_ = {t for t, v in classification.items() if v == "excluded_global"}
    preserved = {
        t for t, v in classification.items() if v == "preserved_permission"
    }
    assert account == {
        "users",
        "sessions",
        "user_llm_profile",
        "user_llm_provider_credentials",
        "user_notification_settings",
    }
    assert global_ == {"migration_pause", "studio_system_settings"}
    # The consent-preservation amendment (founder's ruling
    # 2026-12-07): the current permission state and its receipts
    # are a named preserved class — exactly these two tables.
    assert preserved == {
        "user_permissions_settings",
        "user_permission_stance_history",
    }
    # Every table schema.sql declares is classified, and every
    # schema-declared table outside the account five and the
    # preserved pair is covered.
    import re
    from pathlib import Path

    schema_text = (
        Path(S.__file__).parent / "schema.sql"
    ).read_text(encoding="utf-8")
    schema_tables = set(re.findall(r"CREATE TABLE IF NOT EXISTS (\w+)", schema_text))
    assert schema_tables <= set(classification)
    assert schema_tables - account - preserved <= covered
    # The analytic/derivative tables Gemini's review named are
    # covered, not left as ungoverned copies.
    for table in (
        "arc_detection_candidates",
        "node_vitality",
        "node_judgment_history",
        "prompt_signals",
        "council_stream_runs",
        "user_council_workspace",
        "diagnosis_proposals",
        "decisions",
    ):
        assert classification[table] == "covered"
    conn.close()


# ---------------------------------------------------------------------------
# 2. Complete erasure over the VE store
# ---------------------------------------------------------------------------


def test_complete_erasure_covers_ve_store(env):
    ve = env.ve
    other_before = {
        t: _other_rows(ve, t) for t in S.ERASURE_COVERED_TABLES
    }
    census_before = S.ve_erasure_census(ve, USER)
    assert census_before["projects"] == 1
    assert census_before["diagnosis_proposals"] == 2
    # The NULL-scoped checklist item on the owner's idea is in
    # the closure; the NULL-scoped signal on the other user's
    # project is not.
    assert census_before["checklist_items"] == 2
    assert census_before["signals"] == 1

    receipt = env.delete()

    assert set(receipt.summary["stores"]) == TWENTY_ONE_STORES
    assert all(
        v == "verified" for v in receipt.summary["stores"].values()
    )
    assert receipt.summary["coverage"] == erasure_mod.COVERAGE_STATEMENT_V10
    assert receipt.summary["vision_execution_rows"] >= 30

    # The owner's covered rows are gone — recount zero everywhere.
    recount = S.ve_erasure_recount(ve, USER)
    assert all(v == 0 for v in recount.values()), recount
    assert _count(ve, "SELECT COUNT(*) FROM projects WHERE user_id = ?", (USER,)) == 0
    assert _count(ve, "SELECT COUNT(*) FROM decisions WHERE user_id = ?", (USER,)) == 0
    assert _count(ve, "SELECT COUNT(*) FROM diagnosis_proposals WHERE user_id = ?", (USER,)) == 0
    # The closure took the NULL-scoped checklist item too.
    assert _count(ve, "SELECT COUNT(*) FROM checklist_items WHERE id = 'chk-own-2'") == 0

    # The second user's rows are byte-identical in every covered
    # table, and the NULL-scoped signal on their project survives.
    other_after = {t: _other_rows(ve, t) for t in S.ERASURE_COVERED_TABLES}
    assert other_after == other_before
    assert _count(ve, "SELECT COUNT(*) FROM signals WHERE id = 'sig-null-oth'") == 1
    assert _count(ve, "SELECT COUNT(*) FROM workspace_messages WHERE id = 'wm-to-own'") == 1
    assert _count(ve, "SELECT COUNT(*) FROM workspace_messages WHERE id = 'wm-own'") == 0

    # Account infrastructure is intact — the owner row included:
    # account closure is a different act from this erasure.
    assert _count(ve, "SELECT COUNT(*) FROM users WHERE id = ?", (USER,)) == 1
    assert _count(ve, "SELECT COUNT(*) FROM sessions WHERE id = 'ses-own'") == 1
    assert _count(ve, "SELECT COUNT(*) FROM user_llm_provider_credentials WHERE id = 'cred-own'") == 1
    assert _count(ve, "SELECT COUNT(*) FROM user_llm_profile WHERE user_id = ?", (USER,)) == 1
    assert _count(ve, "SELECT COUNT(*) FROM user_notification_settings WHERE user_id = ?", (USER,)) == 1

    # The consent-preservation amendment (founder's ruling
    # 2026-12-07): the owner's current permission state and its
    # receipts survive the selective erasure, exactly as planted
    # — carried, never synthesized, never wiped.
    assert _count(ve, "SELECT COUNT(*) FROM user_permissions_settings WHERE user_id = ?", (USER,)) == 1
    assert _count(ve, "SELECT COUNT(*) FROM user_permission_stance_history WHERE user_id = ?", (USER,)) == 1

    # The sealed record binds the current twenty-one-store
    # generation (the /1.9 generation's successor).
    completed = env.reader().completed
    assert completed is not None
    assert completed.scope == erasure_mod.OPERATION_TOKEN
    assert completed.scope_version == "1.10"
    assert completed.coverage_id == "coverage/10"
    assert set(completed.stores) == TWENTY_ONE_STORES


def test_erasure_without_ve_database_creates_nothing(tmp_path):
    env = Env(tmp_path, with_ve=False)
    assert not env.ve_path.exists()
    receipt = env.delete()
    assert receipt.summary["stores"]["vision_execution"] == "verified"
    assert receipt.summary["vision_execution_rows"] == 0
    # Counting and stepping did not resurrect the database.
    assert not env.ve_path.exists()


# ---------------------------------------------------------------------------
# 3. Legacy generations keep their own bindings
# ---------------------------------------------------------------------------


def test_reader_binds_legacy_and_11_and_rejects_mismatched_sets(tmp_path):
    istore = IdentityStore(db_path=tmp_path / "identity.db")
    identity_service.issue_license(owner_id=USER, store=istore)
    license_id = istore.get_license().license_id
    four = {name: "verified" for name in erasure_mod.SCOPE_S_STORES_V1}
    _save_operation_row(
        istore, license_id=license_id, operation_id="op-legacy",
        status="completed", covered_user=USER, erased_at=T_OLD,
        stores=four, counts={},
    )
    cov1_sha = hashlib.sha256(COVERAGE_STATEMENT.encode("utf-8")).hexdigest()
    _save_operation_row(
        istore, license_id=license_id, operation_id="op-11",
        status="completed", covered_user=OTHER, erased_at=T_OLD,
        stores=four, counts={},
        scope_token="delete:execute/1.1", scope_version="1.1",
        coverage_id="coverage/1", coverage_sha256=cov1_sha,
        source_fingerprint={n: "ab" * 32 for n in four},
        classification_sha256="cd" * 32,
    )
    legacy = read_operation_records(istore, USER)
    assert legacy.conflict is None
    assert legacy.completed.scope == erasure_mod.LEGACY_OPERATION_TOKEN
    assert legacy.completed.scope_version is None
    new11 = read_operation_records(istore, OTHER)
    assert new11.conflict is None
    assert new11.completed.scope == "delete:execute/1.1"
    assert new11.completed.coverage_id == "coverage/1"

    # A store set that disagrees with its token's generation
    # fails closed — in both directions.
    five = {name: "verified" for name in erasure_mod.SCOPE_S_STORES}
    for op_id, token, version, stores in (
        ("op-mismatch-a", "delete:execute/1.2", "1.2", four),
        ("op-mismatch-b", "delete:execute/1.1", "1.1", five),
    ):
        store2 = IdentityStore(db_path=tmp_path / f"{op_id}.db")
        identity_service.issue_license(owner_id=USER, store=store2)
        _save_operation_row(
            store2, license_id=store2.get_license().license_id,
            operation_id=op_id, status="completed", covered_user=USER,
            erased_at=T_OLD, stores=stores, counts={},
            scope_token=token, scope_version=version,
        )
        records = read_operation_records(store2, USER)
        assert records.conflict is not None, op_id
        store2.close()
    istore.close()


def test_legacy_completion_replays_labelled_with_four_stores(env):
    four_open = {n: "not-attempted" for n in erasure_mod.SCOPE_S_STORES_V1}
    four_done = {n: "verified" for n in erasure_mod.SCOPE_S_STORES_V1}
    _save_operation_row(
        env.istore, license_id=env.license_id, operation_id="op-legacy-done",
        status="opened", covered_user=USER, erased_at=T_OLD,
        stores=four_open, counts={},
    )
    _save_operation_row(
        env.istore, license_id=env.license_id, operation_id="op-legacy-done",
        status="completed", covered_user=USER, erased_at=T_OLD,
        stores=four_done, counts={"narrative_threads": 1},
    )
    env.istore.terminate_license()
    receipt = env.delete()
    assert receipt.summary["coverage"] == COVERAGE_STATEMENT
    assert receipt.summary["coverage_note"] == LEGACY_REPLAY_LABEL
    assert set(receipt.summary["stores"]) == FOUR_STORES


def test_11_operation_resumes_and_completes_without_widening(env):
    """A standing /1.1 operation resumes under its own binding:
    it classifies and completes over the four-store manifest,
    speaks coverage/1, and does NOT touch the VE store — a
    generation never widens mid-life."""
    readset = dict(
        identity_store=env.istore,
        narrative_store=env.nstore,
        observation_store=env.ostore,
        presence_store=env.pstore,
        presence_upload_root=env.uploads,
        presence_db_path=env.pdb,
        ve_connection=None,
    )
    fingerprint = erasure_mod._compute_fingerprint(
        USER, erasure_mod.SCOPE_S_STORES_V1, **readset
    )
    cov1_sha = hashlib.sha256(COVERAGE_STATEMENT.encode("utf-8")).hexdigest()
    _save_operation_row(
        env.istore, license_id=env.license_id, operation_id="op-11-open",
        status="opened", covered_user=USER, erased_at=T_OLD,
        stores={n: "not-attempted" for n in erasure_mod.SCOPE_S_STORES_V1},
        counts={},
        scope_token="delete:execute/1.1", scope_version="1.1",
        coverage_id="coverage/1", coverage_sha256=cov1_sha,
        source_fingerprint=fingerprint,
    )
    receipt = env.delete()
    assert receipt.summary["coverage"] == COVERAGE_STATEMENT
    assert set(receipt.summary["stores"]) == FOUR_STORES
    completed = env.reader().completed
    assert completed is not None
    assert completed.scope == "delete:execute/1.1"
    # The VE store was never the operation's business.
    assert S.ve_erasure_recount(env.ve, USER)["projects"] == 1
    assert S.ve_erasure_recount(env.ve, USER)["diagnosis_proposals"] == 2


# ---------------------------------------------------------------------------
# 4. Takeout v2
# ---------------------------------------------------------------------------


class _EmptyPresenceStore:
    def list_signals(self, status=None):
        return []

    def list_sessions(self):
        return []


def test_takeout_v2_carries_ve_material(env, monkeypatch):
    ve = env.ve
    # Real temporal records so the standing snapshot is a real
    # fold: a span + an allocation over the owner's decisions.
    monkeypatch.setattr(S, "get_connection", lambda: ve)
    TS.record_span(USER, "prj-own", {
        "start": "2026-10-20",
        "end": "2026-12-01",
        "origin": "evidence-recovered",
        "standing": "evidence-recovered envelope",
        "role": "window",
        "effort": {"kind": "exact", "hours": 12.0},
        "basis": ["recorded task due dates 2026-12-01"],
        "method": "evidence recovery over recorded task due dates",
    })
    TS.record_allocation(USER, "per-own", "2026-11-02", 6.0,
                         project_id="prj-own")

    istore = IdentityStore(db_path=env.dir / "identity2.db")
    identity_service.issue_license(owner_id=USER, store=istore)
    bundle = identity_service.build_takeout(
        store=istore,
        presence_store=_EmptyPresenceStore(),
        requesting_user_id=USER,
        owner_resolver=lambda: USER,
    )
    istore.close()

    assert bundle["takeout_version"] == 3
    # v1 sections stable.
    assert bundle["license"]["owner_id"] == USER
    assert bundle["signature_valid"] is True
    assert "scope_ledger" in bundle and "training_signals" in bundle
    assert "import_sessions" in bundle

    section = bundle["vision_execution"]
    assert section["owner_id"] == USER
    assert [p["id"] for p in section["projects"]] == ["prj-own"]
    assert {t["id"] for t in section["tasks"]} == {"tsk-own-1", "tsk-own-2"}
    assert {c["id"] for c in section["checklist_items"]} == {
        "chk-own", "chk-own-2",
    }
    assert section["checklist_item_dependencies"] == [
        {"item_id": "chk-own-2", "depends_on_item_id": "chk-own",
         "created_at": TS0}
    ]
    assert [p["id"] for p in section["persons"]] == ["per-own"]
    assert section["capacity_profiles"][0]["person_id"] == "per-own"

    # The decisions log in full, in seq order.
    seqs = [d["seq"] for d in section["decisions"]]
    assert seqs == sorted(seqs)
    assert len(section["decisions"]) == bundle["counts"]["vision_execution"]["decisions"]
    assert all(d["user_id"] == USER for d in section["decisions"])

    # Diagnosis proposals: complete version history, authorship
    # and basis as structures.
    proposals = section["diagnosis_proposals"]
    assert [p["version"] for p in proposals] == [1, 2]
    assert proposals[0]["diagnosis"]["authorship"] == {
        "kind": "template_scaffold"
    }
    assert proposals[1]["diagnosis"]["authorship"]["kind"] == "seat_authored"
    assert proposals[1]["diagnosis"]["authorship"]["seat_id"] == "champion"
    assert proposals[1]["basis"]["kernel_version"] == "1.0.0"
    assert proposals[1]["supersedes_id"] == "diag-own-1"

    # The standing snapshot's fold_seq matches a fold computed
    # independently here.
    independent = TS.derive_temporal_standing(USER)
    assert section["temporal_standing"]["fold_seq"] == independent["fold_seq"]
    assert section["temporal_standing"]["fold_seq"] == TS.current_fold_seq(USER)
    assert section["temporal_standing"]["fold_seq"] > 0
    spans = section["temporal_standing"]["standing"]["projects"]["prj-own"]["spans"]
    assert len(spans) == 1

    # Developmental trajectories + council material ride along.
    assert [r["id"] for r in section["node_vitality"]] == ["nv-own"]
    assert [r["id"] for r in section["node_judgment_history"]] == ["njh-own"]
    assert [r["id"] for r in section["arc_detection_candidates"]] == ["arc-own"]
    assert [r["id"] for r in section["council_stream_runs"]] == ["csr-own"]
    assert len(section["user_council_workspace"]) == 1

    # None of the second user's material is anywhere in the
    # section, and the whole bundle is JSON-serializable.
    blob = json.dumps(section)
    for sentinel in (
        "prj-oth", "tsk-oth", "per-oth", "diag-oth-1", "dec-oth-1",
        "csr-oth", "nv-oth", "idea-oth", "ini-oth",
    ):
        assert sentinel not in blob, sentinel
    json.dumps(bundle)

"""A2 durable activity transport — the founder's cutover gates
(2026-11-29 ruling: COVER, coverage/3).

The activity record moved from the machine-local repo root to the
data volume, and coverage/3 brought it under Scope S erasure and
takeout governance. These tests pin the ruling's verification
conditions:

- the durable home is the data-volume architecture, and the
  single write path is redirected (never duplicated);
- restart survival: a fresh process on the same volume reads back
  exactly what a previous process wrote;
- replay integrity: an identical event sequence replays through
  the readers identically from the durable home;
- ownership isolation: one account's erasure/export never touches
  another account's events — their lines survive byte-for-byte;
- erasure: a Scope S run under coverage/3 removes the subject's
  events AND their derivatives (surviving unscoped events that
  reference erased entities are mopped up; another user's event
  referencing an erased entity fails closed, never deleted);
- recount: the generation's classification and recounts include
  the activity records and agree;
- export coverage: takeout carries the owner's activity section,
  in chronology, and no one else's.

Nothing here reconstructs lost events: every fixture writes its
events after the cutover, through the live write path.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from dataclasses import asdict
from pathlib import Path

import pytest

from local_ai import activity as activity_mod
from local_ai.fellowship.observations import ObservationStore
from local_ai.identity import erasure as erasure_mod
from local_ai.identity import service as identity_service
from local_ai.identity.store import IdentityStore
from local_ai.narrative.store import NarrativeStore
from local_ai.presence_ingest.store import PresenceStore
from local_ai.vision_execution import storage as S

USER = "act-owner"
OTHER = "act-other"
TS0 = "2026-11-01T00:00:00+00:00"

REPO_ROOT = Path(__file__).resolve().parent.parent


def _line(event_id, actor, entity_id="ent-1", related=None, type="task_created"):
    return json.dumps(
        {
            "id": event_id,
            "type": type,
            "entity_type": "task",
            "entity_id": entity_id,
            "related_entity_id": related,
            "actor": actor,
            "source": "fixture",
            "detail": f"detail for {event_id}",
            "created_at": TS0,
        },
        ensure_ascii=False,
    )


class Env:
    """One hermetic installation with a VE store and a seeded
    durable activity record (written as raw lines so byte-level
    survival can be asserted)."""

    def __init__(self, tmp_path):
        self.dir = tmp_path
        tmp_path.mkdir(parents=True, exist_ok=True)
        self.istore = IdentityStore(db_path=tmp_path / "identity.db")
        identity_service.issue_license(owner_id=USER, store=self.istore)
        self.nstore = NarrativeStore(db_path=tmp_path / "narrative.db")
        self.ostore = ObservationStore(db_path=tmp_path / "observations.db")
        self.pdb = tmp_path / "signals.db"
        self.pstore = PresenceStore(db_path=self.pdb)
        self.uploads = tmp_path / "uploads"
        self.uploads.mkdir()
        self.ve_path = tmp_path / "vision_execution.db"
        self.ve = S.open_sqlite_with_ve_pragmas(
            self.ve_path, check_same_thread=False
        )
        S.init_db(self.ve)
        self.ve.execute(
            "INSERT INTO projects (id, user_id, title, created_at,"
            " updated_at) VALUES (?, ?, ?, ?, ?)",
            ("prj-own", USER, "Own project", TS0, TS0),
        )
        self.ve.execute(
            "INSERT INTO projects (id, user_id, title, created_at,"
            " updated_at) VALUES (?, ?, ?, ?, ?)",
            ("prj-oth", OTHER, "Other project", TS0, TS0),
        )
        self.ve.commit()
        self.log = tmp_path / "activity" / "activity.log"
        self.log.parent.mkdir(parents=True)
        self.lines = [
            _line("ev-u1", USER, entity_id="prj-own"),
            _line("ev-o1", OTHER, entity_id="prj-oth"),
            _line("ev-s1", "system", entity_id="meeting-1",
                  type="meeting_processed"),
            _line("ev-u2", USER, entity_id="tsk-own"),
            # An unscoped (system) derivative: references the
            # owner's project the VE step will erase.
            _line("ev-s2", "system", entity_id="prj-own",
                  type="ve_evaluate_applied"),
            _line("ev-o2", OTHER, entity_id="prj-oth"),
            "this line is not json",
            _line("ev-u3", USER, entity_id="tsk-own",
                  related="ev-u2"),
        ]
        self.log.write_text(
            "".join(line + "\n" for line in self.lines),
            encoding="utf-8",
        )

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

    def takeout(self, user=USER):
        return identity_service.build_takeout(
            store=self.istore,
            presence_store=_EmptyPresenceStore(),
            requesting_user_id=user,
            owner_resolver=lambda: USER,
            log_path=self.log,
        )


class _EmptyPresenceStore:
    def list_signals(self, status=None):
        return []

    def list_sessions(self):
        return []


@pytest.fixture()
def env(tmp_path):
    return Env(tmp_path)


# ---------------------------------------------------------------------------
# The durable home + the single redirected write path
# ---------------------------------------------------------------------------


def test_durable_home_is_the_data_volume(tmp_path, monkeypatch):
    monkeypatch.setenv("ZENAF_DATA_DIR", str(tmp_path / "data"))
    path = activity_mod._activity_log_path()
    assert path == tmp_path / "data" / "activity" / "activity.log"

    event_id = activity_mod.log_activity_simple(
        type="task_created",
        entity_type="task",
        entity_id="tsk-1",
        actor=USER,
        source="fixture",
        detail="first durable event",
    )
    # Written once, in the durable home — and NOT at the old
    # machine-local repo-root path (no parallel archive).
    assert path.exists()
    assert not (REPO_ROOT / "activity.log").exists()
    events = activity_mod.get_recent_activity()
    assert [e.id for e in events] == [event_id]
    assert events[0].actor == USER


def test_restart_survival_across_processes(tmp_path):
    """Records written by one process are read back, identical and
    in order, by a fresh process pointed at the same volume — the
    simulated machine replacement."""
    data_dir = tmp_path / "data"
    write_src = (
        "from local_ai import activity as a\n"
        "for i in range(3):\n"
        "    a.log_activity_simple(type='task_created',"
        " entity_type='task', entity_id=f'tsk-{i}', actor='act-owner',"
        " source='fixture', detail=f'event {i}')\n"
    )
    read_src = (
        "import json\n"
        "from local_ai import activity as a\n"
        "print(json.dumps([e.id for e in a.read_activity_events()]))\n"
        "print(json.dumps([e.detail for e in a.read_activity_events()]))\n"
    )
    environ = dict(
        os.environ,
        ZENAF_DATA_DIR=str(data_dir),
        PYTHONPATH=str(REPO_ROOT)
        + os.pathsep
        + os.environ.get("PYTHONPATH", ""),
    )
    subprocess.run(
        [sys.executable, "-c", write_src],
        check=True, env=environ, cwd=str(REPO_ROOT),
        capture_output=True, text=True,
    )
    out = subprocess.run(
        [sys.executable, "-c", read_src],
        check=True, env=environ, cwd=str(REPO_ROOT),
        capture_output=True, text=True,
    )
    ids, details = out.stdout.strip().splitlines()
    assert len(json.loads(ids)) == 3
    assert json.loads(details) == ["event 0", "event 1", "event 2"]
    assert (data_dir / "activity" / "activity.log").exists()


def test_replay_integrity_identical_sequence(tmp_path, monkeypatch):
    """The same event sequence replays identically from the
    durable home as from an explicit path: the readers' order and
    results are unchanged by the transport."""
    sequence = [
        activity_mod.ActivityEvent(
            id=f"ev-seq-{i}",
            type="task_created",
            entity_type="task",
            entity_id=f"tsk-{i}",
            related_entity_id=None,
            actor=USER if i % 2 == 0 else OTHER,
            source="fixture",
            detail=f"event {i}",
            created_at=TS0,
        )
        for i in range(6)
    ]
    volatile = tmp_path / "volatile" / "activity.log"
    volatile.parent.mkdir(parents=True)
    with monkeypatch.context() as m:
        m.setattr(activity_mod, "_activity_log_path", lambda: volatile)
        for event in sequence:
            activity_mod.log_activity(event)
    volatile_events = activity_mod.read_activity_events(volatile)

    monkeypatch.setenv("ZENAF_DATA_DIR", str(tmp_path / "data"))
    for event in sequence:
        activity_mod.log_activity(event)
    durable_events = activity_mod.read_activity_events()

    assert [asdict(e) for e in durable_events] == [
        asdict(e) for e in volatile_events
    ]
    # Newest-first reader agrees, and origin resolution finds the
    # same line in the durable record.
    assert activity_mod.get_recent_activity(limit=2)[0].id == (
        durable_events[-1].id
    )
    from local_ai.narrative.eligibility import ProvenanceResolver

    resolver = ProvenanceResolver(USER, "2999-01-01T00:00:00+00:00")
    line = resolver._log_line(durable_events[0].id)
    assert line is not None
    assert line["id"] == durable_events[0].id


# ---------------------------------------------------------------------------
# Coverage/3 + the six-store generation
# ---------------------------------------------------------------------------


def test_coverage3_registered_and_earlier_statements_untouched():
    registry = erasure_mod.COVERAGE_STATEMENTS
    assert registry["coverage/1"] == erasure_mod.COVERAGE_STATEMENT
    assert registry["coverage/2"] == erasure_mod.COVERAGE_STATEMENT_V2
    assert registry["coverage/3"] == erasure_mod.COVERAGE_STATEMENT_V3
    # The earlier statements keep their historical truth: under
    # them the log was excluded. coverage/3 removes the exclusion
    # and names the activity record as erased.
    assert (
        "the activity log's contents (under separate review)"
        in registry["coverage/2"]
    )
    assert "under separate review" not in registry["coverage/3"]
    assert "your activity record" in registry["coverage/3"]
    # The /1.3 generation keeps its own six-store binding
    # (SCOPE_S_STORES_V3); the /1.4 generation (the
    # character-development join, coverage/4) keeps its own
    # seven-store binding (SCOPE_S_STORES_V4); the /1.5
    # generation (Foundation A, coverage/5, eight-store) keeps
    # its own binding (SCOPE_S_STORES_V5); the current
    # generation is /1.6 (Governance Completion Step 2 composed
    # conversations, meetings, personality and agent intake in,
    # coverage/6, twelve-store); the current generation is /1.7
    # (Step 2's derivative closure composed chalk, followthrough
    # and feedback in, coverage/7, fifteen-store); the
    # consent-preservation amendment bound the same fifteen-store
    # manifest under coverage/8 as /1.8; the current generation
    # is /1.9 (the ISP workspace join bound the sixteen-store
    # manifest under coverage/9); the current generation is
    # /1.10 (the consolidated erasure correction bound the
    # twenty-one-store manifest under coverage/10).

    assert erasure_mod._generation_stores("delete:execute/1.3") == (
        erasure_mod.SCOPE_S_STORES_V3
    )
    assert erasure_mod._generation_stores("delete:execute/1.4") == (
        erasure_mod.SCOPE_S_STORES_V4
    )
    assert erasure_mod.COVERAGE_ID == "coverage/10"
    assert erasure_mod.OPERATION_TOKEN == "delete:execute/1.10"

    assert erasure_mod._generation_stores("delete:execute/1.5") == (
        erasure_mod.SCOPE_S_STORES_V5
    )
    assert erasure_mod._generation_stores("delete:execute/1.6") == (
        erasure_mod.SCOPE_S_STORES_V6
    )
    assert erasure_mod._generation_stores("delete:execute/1.7") == (
        erasure_mod.SCOPE_S_STORES_V7
    )
    assert erasure_mod._generation_stores("delete:execute/1.8") == (
        erasure_mod.SCOPE_S_STORES_V7
    )
    assert erasure_mod._generation_stores("delete:execute/1.9") == (
        erasure_mod.SCOPE_S_STORES_V8
    )
    assert erasure_mod._generation_stores("delete:execute/1.10") == (
        erasure_mod.SCOPE_S_STORES
    )
    assert "activity" in erasure_mod.SCOPE_S_STORES
    # The /1.2 generation keeps its own five-store binding.
    assert erasure_mod._generation_stores("delete:execute/1.2") == (
        erasure_mod.SCOPE_S_STORES_V2
    )
    assert "activity" not in erasure_mod.SCOPE_S_STORES_V2


def test_classification_and_recount_include_activity(env):
    readset = dict(
        identity_store=env.istore,
        narrative_store=env.nstore,
        observation_store=env.ostore,
        presence_store=env.pstore,
        presence_upload_root=env.uploads,
        presence_db_path=env.pdb,
        ve_connection=env.ve,
        activity_log_path=env.log,
    )
    entries, counts, payload = erasure_mod._store_readset(
        "activity", USER, **readset
    )
    assert counts == {"activity_events": 3}
    assert sorted(e["id"] for e in entries) == ["ev-u1", "ev-u2", "ev-u3"]
    assert payload == {"activity_events": ["ev-u1", "ev-u2", "ev-u3"]}
    # The other account's census is independent and agrees with
    # the same record.
    _e, counts_other, _p = erasure_mod._store_readset(
        "activity", OTHER, **readset
    )
    assert counts_other == {"activity_events": 2}


# ---------------------------------------------------------------------------
# Erasure + ownership isolation + export (the full wired flow)
# ---------------------------------------------------------------------------


def test_erasure_removes_owner_events_and_derivatives_only(env):
    # Export BEFORE erasure: the owner's section carries exactly
    # their events, in chronology; no one else's.
    bundle = env.takeout()
    assert bundle["takeout_version"] == 3
    assert [e["id"] for e in bundle["activity"]] == [
        "ev-u1", "ev-u2", "ev-u3",
    ]
    assert bundle["counts"]["activity_events"] == 3

    receipt = env.delete()
    assert receipt.summary["stores"]["activity"] == "verified"
    assert receipt.summary["coverage"] == erasure_mod.COVERAGE_STATEMENT_V10

    assert receipt.summary["activity_events"] == 3

    # The owner's events are gone — recount zero through the
    # store's own primitive and through the readers.
    assert activity_mod.activity_event_count_for_actor(USER, env.log) == 0
    remaining = activity_mod.read_activity_events(env.log)
    assert [e.id for e in remaining] == ["ev-o1", "ev-s1", "ev-o2"]

    # The unscoped derivative (ev-s2, referencing the erased
    # project) was mopped up by the survivor audit; the neutral
    # system event stands.
    assert "ev-s2" not in [e.id for e in remaining]
    assert "ev-s1" in [e.id for e in remaining]

    # Ownership isolation at the byte level: the other user's
    # lines and the unparseable line survive byte-for-byte, in
    # their original relative order.
    surviving_raw = env.log.read_text(encoding="utf-8").splitlines()
    assert surviving_raw == [
        env.lines[1],  # ev-o1
        env.lines[2],  # ev-s1
        env.lines[5],  # ev-o2
        env.lines[6],  # unparseable
    ]
    assert activity_mod.activity_event_count_for_actor(OTHER, env.log) == 2

    # Export AFTER erasure: the activity section is empty — the
    # export and the erasure agree.
    bundle_after = env.takeout()
    assert bundle_after["activity"] == []
    assert bundle_after["counts"]["activity_events"] == 0


def test_audit_fails_closed_on_other_users_derivative(tmp_path):
    """A surviving event scoped to ANOTHER user that references an
    erased entity is a failure, never a deletion: owner scoping
    is absolute."""
    log = tmp_path / "activity.log"
    lines = [
        _line("ev-o9", OTHER, entity_id="prj-own"),
        _line("ev-s9", "system", entity_id="prj-own"),
    ]
    log.write_text("".join(l + "\n" for l in lines), encoding="utf-8")
    audit = activity_mod.activity_audit_survivors(
        USER, {"prj-own"}, log
    )
    assert audit["failures"], "the cross-user reference must fail"
    assert audit["removed"] == 1  # only the unscoped derivative
    remaining = activity_mod.read_activity_events(log)
    assert [e.id for e in remaining] == ["ev-o9"]


def test_wipe_of_missing_record_is_zero_and_creates_nothing(tmp_path):
    missing = tmp_path / "nope" / "activity.log"
    assert activity_mod.activity_erase_for_actor(USER, missing) == 0
    assert activity_mod.activity_event_count_for_actor(USER, missing) == 0
    assert not missing.exists()

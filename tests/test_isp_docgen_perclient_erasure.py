"""Per-client residual erasure — behaviour verification.

Founder determinations 2026-12-10 §IV: the per-project delete path
(the ordinary workspace operation, distinct from the account
erasure flow) gains the residual-erasure correction:

- ``PRAGMA secure_delete=ON`` on the docgen connection at store
  init, so freed content is zeroed at write time from
  installation forward;
- token-maps-first ordering inside delete_project;
- a VACUUM composed after each successful per-project deletion,
  so pages freed BEFORE the pragma existed are reclaimed too —
  with the downgrade shape: a failed VACUUM never undoes the
  deletion, the outcome records ``vacuum: failed``;
- a signed deletion receipt (identity-store machinery) carrying
  counts and classes only.

These tests verify the ACTUAL behaviour against the database
file's bytes, with synthetic material only: deleted marker strings
absent from the file after deletion (including content freed
before the pragma existed), what a rollback journal holds across
a delete transaction, what a crash-orphaned hot journal leaves,
interrupted-VACUUM safety, the failed-VACUUM downgrade on the
receipt, and the second-delete no-op.

ALL material here is SYNTHETIC (invented markers, invented
people). No real client material appears in these tests.
"""
from __future__ import annotations

import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from local_ai.identity.service import _receipt_payload
from local_ai.identity.signing import verify_mapping
from local_ai.identity.store import IdentityStore
from local_ai.isp_docgen.service import DocGenService, NotFoundError
from local_ai.isp_docgen.store import DocGenStore


def _install_fake_fernet(monkeypatch):
    """Reversible, key-bound stand-in for cryptography.fernet, for
    environments where the real package (a production dependency)
    is not installed — the test_isp_docgen.py pattern."""
    import base64
    import hashlib
    import sys as _sys
    import types

    class InvalidToken(Exception):
        pass

    class _FakeFernet:
        def __init__(self, key):
            raw = base64.urlsafe_b64decode(key)
            if len(raw) != 32:
                raise ValueError(
                    "Fernet key must be 32 url-safe base64 bytes")
            self._raw = raw

        @classmethod
        def generate_key(cls):
            return base64.urlsafe_b64encode(
                hashlib.sha256(b"docgen-test-fernet-key").digest())

        def _stream(self, n):
            out, counter = b"", 0
            while len(out) < n:
                out += hashlib.sha256(
                    self._raw + counter.to_bytes(4, "big")).digest()
                counter += 1
            return out

        def encrypt(self, data):
            stream = self._stream(len(data))
            body = bytes(b ^ s for b, s in zip(data, stream))
            return (b"FAKEFERNET1"
                    + hashlib.sha256(self._raw).digest()[:8] + body)

        def decrypt(self, token):
            head = b"FAKEFERNET1"
            fingerprint = hashlib.sha256(self._raw).digest()[:8]
            if not token.startswith(head) or \
                    token[len(head):len(head) + 8] != fingerprint:
                raise InvalidToken("bad token")
            body = token[len(head) + 8:]
            stream = self._stream(len(body))
            return bytes(b ^ s for b, s in zip(body, stream))

    pkg = types.ModuleType("cryptography")
    pkg.__path__ = []
    sub = types.ModuleType("cryptography.fernet")
    sub.Fernet = _FakeFernet
    sub.InvalidToken = InvalidToken
    monkeypatch.setitem(_sys.modules, "cryptography", pkg)
    monkeypatch.setitem(_sys.modules, "cryptography.fernet", sub)


@pytest.fixture(autouse=True)
def _docgen_settings_key(monkeypatch):
    """Token maps are stored encrypted at rest via the app's
    settings-encryption helper (Fernet). Pin a test-only key
    through the env var the helper honours."""
    try:
        from cryptography.fernet import Fernet
    except ImportError:
        _install_fake_fernet(monkeypatch)
        from cryptography.fernet import Fernet
    monkeypatch.setenv("ZENAF_SETTINGS_ENCRYPTION_KEY",
                       Fernet.generate_key().decode())
    from local_ai.vision_execution import storage as _ve_storage
    monkeypatch.setattr(_ve_storage, "_settings_key_cache", None)


USER_A = "user-a"
USER_B = "user-b"
LABEL = "Synthetic Marker Person — ILS renewal"

MARK_INPUT = "ZXQMARKERINPUT7f3d9c1e"
MARK_INPUT_2 = "ZXQMARKERINPUT2b8e4a05"
MARK_MESSAGE = "ZXQMARKERMESSAGE51c7d2aa"
MARK_DRAFT = "ZXQMARKERDRAFT90be61f3"
MARK_RESOLUTION = "ZXQMARKERRESOLUTIONe41a77c9"
MARK_ORIGINAL = "ZXQMARKERORIGINALNAME3d5f88b1"
ALL_MARKS = (MARK_INPUT, MARK_INPUT_2, MARK_MESSAGE, MARK_DRAFT,
             MARK_RESOLUTION)


def _seed_project(store: DocGenStore, user_id: str = USER_A) -> dict:
    """One project carrying marker strings in every plaintext
    column class, plus a token map whose (encrypted) payload holds
    an original-value marker. Returns the ids/counts facts."""
    project = store.create_project(user_id, LABEL, ["ILS"])
    pid = project["id"]
    map_id = store.add_token_map(
        pid, {"[[WASH_REF:person_name:0123456789abcdef]]": MARK_ORIGINAL})
    store.add_token_map(
        pid, {"[[WASH_REF:place_name:0123456789abcdef]]": "Somewhere"})
    store.add_input(
        pid, filename="prev.txt", input_type="prev-isp", period="2025",
        source="synthetic", historical=True, status="washed",
        refusal_reasons=[], washed_text=f"Washed text {MARK_INPUT} end.",
        map_id=map_id, trace={})
    store.add_input(
        pid, filename="obs.txt", input_type="observations", period="2026",
        source="synthetic", historical=False, status="washed",
        refusal_reasons=[], washed_text=f"Notes {MARK_INPUT_2} end.",
        map_id=None, trace={})
    store.save_draft(
        pid, "ILS",
        sections=[{"title": "Introduction",
                   "text": f"Draft body {MARK_DRAFT} here."}],
        questions={}, origin="synthetic")
    store.add_message(pid, role="founder",
                      washed_text=f"Founder message {MARK_MESSAGE}.")
    store.add_message(pid, role="system", washed_text="A reply.")
    store.add_dispatch_resolution(
        pid, kind="generation", service="ILS",
        record={"note": f"resolution {MARK_RESOLUTION}"})
    return {"id": pid, "map_id": map_id}


def _file_bytes(store: DocGenStore) -> bytes:
    return Path(store.db_path).read_bytes()


@pytest.fixture()
def store(tmp_path):
    s = DocGenStore(tmp_path / "isp_docgen.db")
    yield s
    s.close()


@pytest.fixture()
def identity_store(tmp_path):
    return IdentityStore(tmp_path / "identity.db")


@pytest.fixture()
def service(store, identity_store):
    return DocGenService(store=store, identity_store=identity_store)


# --- the pragma -------------------------------------------------------------

def test_secure_delete_pragma_on_at_store_init(store):
    value = store._conn.execute("PRAGMA secure_delete").fetchone()[0]
    assert value == 1


# --- ordering -----------------------------------------------------------------

def test_delete_project_deletes_token_maps_first(store):
    project = _seed_project(store)
    statements: list[str] = []
    store._conn.set_trace_callback(statements.append)
    try:
        assert store.delete_project(USER_A, project["id"]) is True
    finally:
        store._conn.set_trace_callback(None)
    deletes = [s for s in statements if s.startswith("DELETE FROM")]
    assert deletes, "no DELETE statements traced"
    assert deletes[0].startswith("DELETE FROM token_maps")
    assert deletes[-1].startswith("DELETE FROM projects")


# --- byte-level absence after deletion -----------------------------------------

def test_deleted_markers_absent_from_file_bytes(store):
    project = _seed_project(store)
    # Sanity: the plaintext markers ARE in the file before deletion,
    # and so is the token map's stored ciphertext.
    before = _file_bytes(store)
    for mark in ALL_MARKS:
        assert mark.encode() in before
    stored_map = store._conn.execute(
        "SELECT map_json FROM token_maps WHERE id = ?",
        (project["map_id"],)).fetchone()[0]
    ciphertext = stored_map.encode()
    assert ciphertext in before

    outcome = store.delete_project_with_outcome(USER_A, project["id"])
    assert outcome is not None
    assert outcome["vacuum"] == "completed"
    assert outcome["counts"] == {
        "token_maps": 2, "inputs": 2, "drafts": 1, "messages": 2,
        "dispatch_resolutions": 1, "identity_links": 0, "projects": 1,
    }

    after = _file_bytes(store)
    for mark in ALL_MARKS:
        assert mark.encode() not in after
    assert ciphertext not in after
    # The original value inside the token map never appears either
    # (it was only ever present encrypted; belt and braces).
    assert MARK_ORIGINAL.encode() not in after


def test_preexisting_free_pages_reclaimed_by_composed_vacuum(tmp_path):
    """Content deleted BEFORE secure_delete existed leaves its
    bytes on free pages; the VACUUM composed into a later,
    unrelated project deletion reclaims those pages."""
    db_path = tmp_path / "isp_docgen.db"
    store = DocGenStore(db_path)
    project_a = _seed_project(store)
    project_b = store.create_project(USER_A, "Other synthetic", ["ILS"])
    store.close()

    # The pre-correction world: a raw connection with secure_delete
    # explicitly OFF deletes project A's inputs; the bytes stay.
    raw = sqlite3.connect(str(db_path))
    raw.execute("PRAGMA secure_delete=OFF")
    raw.execute("DELETE FROM inputs WHERE project_id = ?",
                (project_a["id"],))
    raw.commit()
    raw.close()
    assert MARK_INPUT.encode() in db_path.read_bytes()

    # A later per-project deletion (of B) composes the VACUUM that
    # rewrites the file — A's long-freed marker pages are reclaimed.
    store2 = DocGenStore(db_path)
    try:
        outcome = store2.delete_project_with_outcome(USER_A, project_b["id"])
        assert outcome is not None and outcome["vacuum"] == "completed"
    finally:
        store2.close()
    assert MARK_INPUT.encode() not in db_path.read_bytes()
    assert MARK_INPUT_2.encode() not in db_path.read_bytes()


# --- transaction-journal residuals ----------------------------------------------

def test_rollback_journal_holds_predelete_pages_until_commit(store):
    """Across a delete transaction, the rollback journal contains
    the original page images (the marker bytes) — that is what a
    rollback journal IS. On commit the journal is removed."""
    project = _seed_project(store)
    db_path = Path(store.db_path)
    store.close()

    raw = sqlite3.connect(str(db_path))
    raw.isolation_level = None  # explicit transaction control
    try:
        assert raw.execute("PRAGMA journal_mode").fetchone()[0] == "delete"
        raw.execute("BEGIN IMMEDIATE")
        raw.execute("DELETE FROM inputs WHERE project_id = ?",
                    (project["id"],))
        journal = Path(str(db_path) + "-journal")
        assert journal.exists()
        assert MARK_INPUT.encode() in journal.read_bytes()
        raw.execute("COMMIT")
        assert not journal.exists()
    finally:
        raw.close()


_CRASH_CHILD = (
    "import os, sqlite3, sys\n"
    "conn = sqlite3.connect(sys.argv[1])\n"
    "conn.isolation_level = None\n"
    "conn.execute('PRAGMA cache_size=' + sys.argv[3])\n"
    "conn.execute('BEGIN IMMEDIATE')\n"
    "conn.execute('DELETE FROM inputs WHERE project_id = ?',"
    " (sys.argv[2],))\n"
    "os._exit(42)\n"
)


def _crash_mid_delete(db_path: Path, pid: str, cache_size: str) -> Path:
    proc = subprocess.run(
        [sys.executable, "-c", _CRASH_CHILD, str(db_path), pid, cache_size],
        capture_output=True, timeout=60)
    assert proc.returncode == 42
    return Path(str(db_path) + "-journal")


def test_crash_orphaned_journal_small_transaction(tmp_path):
    """A process killed mid-delete-transaction (os._exit, no
    cleanup) leaves the rollback journal on disk holding the
    pre-delete page image — marker bytes included. When the
    transaction was small enough that no dirty page ever reached
    the database file, the journal is not hot: the next open
    ignores it (the rows were never actually deleted from the
    file), the orphaned journal REMAINS on disk still holding
    the bytes, and it is removed when the next write transaction
    commits. Reproduced end-to-end with a real subprocess kill."""
    db_path = tmp_path / "isp_docgen.db"
    store = DocGenStore(db_path)
    project = _seed_project(store)
    pid = project["id"]
    store.close()

    journal = _crash_mid_delete(db_path, pid, "2000")
    assert journal.exists()
    assert MARK_INPUT.encode() in journal.read_bytes()

    store2 = DocGenStore(db_path)
    try:
        # Nothing was erased — the delete never committed and the
        # file was never modified.
        assert len(store2.list_inputs(pid)) == 2
        # The cold orphaned journal is still there, bytes and all.
        assert journal.exists()
        # The next committed write removes it.
        store2.touch_project(pid)
        assert not journal.exists()
    finally:
        store2.close()


def test_crash_orphaned_hot_journal_rolls_back_on_next_open(tmp_path):
    """When the killed transaction had spilled dirty pages into
    the database file (forced here with a tiny page cache), the
    journal IS hot: the next open rolls the transaction back —
    the rows are restored, because the deletion never committed —
    and consumes the journal in the process."""
    db_path = tmp_path / "isp_docgen.db"
    store = DocGenStore(db_path)
    project = store.create_project(USER_A, LABEL, ["ILS"])
    pid = project["id"]
    for i in range(80):
        store.add_input(
            pid, filename=f"pad-{i}.txt", input_type="prev-isp",
            period="", source="synthetic", historical=True,
            status="washed", refusal_reasons=[],
            washed_text=f"{MARK_INPUT} " + "x" * 1000,
            map_id=None, trace={})
    store.close()

    journal = _crash_mid_delete(db_path, pid, "5")
    assert journal.exists()
    assert MARK_INPUT.encode() in journal.read_bytes()

    store2 = DocGenStore(db_path)
    try:
        assert len(store2.list_inputs(pid)) == 80
    finally:
        store2.close()
    assert not journal.exists()


# --- interrupted / failed VACUUM -----------------------------------------------

def test_interrupted_vacuum_leaves_original_file_intact(store):
    """Aborting a VACUUM mid-run (progress-handler interrupt, the
    deterministic stand-in for a kill) leaves the original file
    intact: integrity check passes and the surviving project's
    rows are all still there."""
    project = _seed_project(store)
    # Pad the file so the VACUUM has real pages to copy.
    for i in range(60):
        store.add_input(
            project["id"], filename=f"pad-{i}.txt", input_type="other",
            period="", source="synthetic", historical=False,
            status="washed", refusal_reasons=[],
            washed_text="padding " * 500, map_id=None, trace={})
    store._conn.set_progress_handler(lambda: 1, 1)
    try:
        with pytest.raises(sqlite3.OperationalError):
            store.vacuum()
    finally:
        store._conn.set_progress_handler(None, 0)
    integrity = store._conn.execute("PRAGMA integrity_check").fetchone()[0]
    assert integrity == "ok"
    assert len(store.list_inputs(project["id"])) == 62
    assert store.get_project(USER_A, project["id"]) is not None


def test_failed_vacuum_downgrade_recorded_on_receipt(
        store, identity_store, monkeypatch):
    project = _seed_project(store)

    def _boom():
        raise RuntimeError("synthetic vacuum failure")

    monkeypatch.setattr(store, "vacuum", _boom)
    svc = DocGenService(store=store, identity_store=identity_store)
    result = svc.delete_project(USER_A, project["id"])
    # The deletion stands; the receipt records the downgrade.
    assert result["deleted"] is True
    assert result["receipt"]["summary"]["vacuum"] == "failed"
    with pytest.raises(NotFoundError):
        svc.get_project(USER_A, project["id"])
    receipts = identity_store.list_receipts()
    assert len(receipts) == 1
    assert receipts[0].summary["vacuum"] == "failed"


# --- the receipt -----------------------------------------------------------------

def test_receipt_contents_counts_and_classes_only(service, identity_store):
    project = _seed_project(service.store)
    result = service.delete_project(USER_A, project["id"])
    receipt = result["receipt"]
    assert receipt["receipt_id"].startswith("del-")
    assert receipt["summary"] == {
        "store": "isp_docgen",
        "act": "project_delete",
        "projects": 1,
        "tables": {
            "projects": 1,
            "token_maps": 2,
            "inputs": 2,
            "drafts": 1,
            "messages": 2,
            "dispatch_resolutions": 1,
            "identity_links": 0,
        },
        "vacuum": "completed",
    }
    # Persisted, signed, and verifiable through the identity
    # store's own machinery.
    persisted = identity_store.list_receipts()
    assert len(persisted) == 1
    assert persisted[0].receipt_id == receipt["receipt_id"]
    assert verify_mapping(_receipt_payload(persisted[0]),
                          persisted[0].signature)
    # Nothing from which a client association can be reconstructed:
    # neither the project id nor its label appears anywhere in the
    # identity store's file.
    identity_bytes = Path(identity_store.db_path).read_bytes()
    assert project["id"].encode() not in identity_bytes
    assert LABEL.encode() not in identity_bytes
    for mark in ALL_MARKS + (MARK_ORIGINAL,):
        assert mark.encode() not in identity_bytes


def test_receipt_carries_the_license_id_when_one_exists(
        store, identity_store):
    from local_ai.identity.service import issue_license

    lic = issue_license("local-owner", store=identity_store)
    svc = DocGenService(store=store, identity_store=identity_store)
    project = _seed_project(store)
    result = svc.delete_project(USER_A, project["id"])
    persisted = identity_store.list_receipts()
    assert persisted[0].license_id == lic.license_id
    assert result["receipt"]["summary"]["projects"] == 1


def test_receipt_failure_surfaces_and_deletion_stands(
        store, tmp_path):
    class _FailingIdentityStore(IdentityStore):
        def save_receipt(self, receipt):  # noqa: ANN001 — test double
            raise RuntimeError("synthetic receipt-store failure")

    failing = _FailingIdentityStore(tmp_path / "identity.db")
    svc = DocGenService(store=store, identity_store=failing)
    project = _seed_project(store)
    with pytest.raises(Exception) as excinfo:
        svc.delete_project(USER_A, project["id"])
    assert "was deleted" in str(excinfo.value)
    assert "receipt could not be recorded" in str(excinfo.value)
    # The deletion itself stands.
    assert store.get_project(USER_A, project["id"]) is None


# --- no-op shapes ------------------------------------------------------------------

def test_second_delete_is_noop_with_no_second_receipt(
        service, identity_store, store):
    project = _seed_project(store)
    assert store.delete_project(USER_A, project["id"]) is True
    assert store.delete_project(USER_A, project["id"]) is False
    assert store.delete_project_with_outcome(USER_A, project["id"]) is None

    project2 = _seed_project(store)
    service.delete_project(USER_A, project2["id"])
    assert len(identity_store.list_receipts()) == 1
    with pytest.raises(NotFoundError):
        service.delete_project(USER_A, project2["id"])
    assert len(identity_store.list_receipts()) == 1


def test_foreign_delete_raises_and_issues_no_receipt(
        service, identity_store, store):
    project = _seed_project(store)
    with pytest.raises(NotFoundError):
        service.delete_project(USER_B, project["id"])
    assert identity_store.list_receipts() == []
    assert store.get_project(USER_A, project["id"]) is not None

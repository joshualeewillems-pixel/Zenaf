"""ISP Document Generator — token maps encrypted at rest.

ALL material here is SYNTHETIC (invented people, invented details).

Semantics under test:
- Token maps (token -> original/class/occurrences — the restoration
  key for a washed document) are written to the store ENCRYPTED with
  the app's existing settings-encryption helper (Fernet, the
  ``cryptography`` path used for BYOK credentials; key from
  ``ZENAF_SETTINGS_ENCRYPTION_KEY`` or the settings key file). This is
  server-held-key encryption at rest, NOT visitor-controlled
  decryption.
- The stored bytes contain no original identifier strings.
- Legacy rows written as plaintext JSON before this change remain
  readable (migration) and are rewritten encrypted when read.
- With no encryption key available, a write refuses (fail closed) —
  a token map is never written as plaintext.

Environment note: ``cryptography`` is a production dependency
(api/requirements.txt) but is not installed in every dev/test env.
When it cannot be imported, these tests install a faithful stand-in
for ``cryptography.fernet`` (reversible, key-bound, wrong-key
refuses) — the same stubbing pattern as
tests/test_settings_key_persistence.py. When the real library is
importable, it is used instead.
"""
from __future__ import annotations

import base64
import hashlib
import json
import sqlite3
import sys
import types

import pytest

from local_ai.isp_docgen.store import DocGenStore
from local_ai.isp_docgen.washing_glue import deserialize_map, serialize_map
from local_ai.vision_execution import storage as _settings_storage
from local_ai.washing.tokens import OpaqueTokenMap

PERSON = "Zzq Synthetic Person"
EMAIL = "zzq.person@example.invalid"
WASHED = "Notes: {person} can be reached at {email}."


def _install_fake_fernet(monkeypatch: pytest.MonkeyPatch) -> None:
    """Stand-in for cryptography.fernet: XOR keystream keyed by the
    key bytes, with a key fingerprint so a wrong key refuses."""

    class InvalidToken(Exception):
        pass

    class _FakeFernet:
        def __init__(self, key: bytes) -> None:
            raw = base64.urlsafe_b64decode(key)
            if len(raw) != 32:
                raise ValueError("Fernet key must be 32 url-safe base64 bytes")
            self._raw = raw

        @classmethod
        def generate_key(cls) -> bytes:
            return base64.urlsafe_b64encode(hashlib.sha256(
                base64.urlsafe_b64encode(b"docgen-test-seed")).digest())

        def _fingerprint(self) -> bytes:
            return hashlib.sha256(self._raw).digest()[:8]

        def _apply(self, data: bytes) -> bytes:
            stream = b""
            counter = 0
            while len(stream) < len(data):
                stream += hashlib.sha256(
                    self._raw + counter.to_bytes(4, "big")).digest()
                counter += 1
            return bytes(b ^ s for b, s in zip(data, stream))

        def encrypt(self, data: bytes) -> bytes:
            return (b"FAKEFERNET1" + self._fingerprint()
                    + self._apply(data))

        def decrypt(self, token: bytes) -> bytes:
            prefix = b"FAKEFERNET1"
            if not token.startswith(prefix):
                raise InvalidToken("bad token")
            fingerprint, body = token[len(prefix):len(prefix) + 8], \
                token[len(prefix) + 8:]
            if fingerprint != self._fingerprint():
                raise InvalidToken("wrong key")
            return self._apply(body)

    pkg = types.ModuleType("cryptography")
    pkg.__path__ = []  # type: ignore[attr-defined]
    sub = types.ModuleType("cryptography.fernet")
    sub.Fernet = _FakeFernet  # type: ignore[attr-defined]
    sub.InvalidToken = InvalidToken  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "cryptography", pkg)
    monkeypatch.setitem(sys.modules, "cryptography.fernet", sub)


@pytest.fixture(autouse=True)
def _settings_key(monkeypatch):
    """Pin a fresh, test-only settings encryption key via the env var
    the helper already honours, so tests never touch the real key
    file. Falls back to the fake Fernet stand-in when the real
    library is absent from this environment."""
    try:
        from cryptography.fernet import Fernet
    except ImportError:
        _install_fake_fernet(monkeypatch)
        from cryptography.fernet import Fernet
    monkeypatch.setenv("ZENAF_SETTINGS_ENCRYPTION_KEY",
                       Fernet.generate_key().decode())
    monkeypatch.setattr(_settings_storage, "_settings_key_cache", None)
    yield


def _synthetic_map() -> tuple[OpaqueTokenMap, str]:
    token_map = OpaqueTokenMap()
    person_token = token_map.add(PERSON, "person_name", surface=PERSON)
    email_token = token_map.add(EMAIL, "email", surface=EMAIL)
    washed = WASHED.format(person=person_token, email=email_token)
    return token_map, washed


def _raw_payload(db_path, map_id: str) -> str:
    conn = sqlite3.connect(str(db_path))
    try:
        row = conn.execute(
            "SELECT map_json FROM token_maps WHERE id = ?",
            (map_id,)).fetchone()
    finally:
        conn.close()
    assert row is not None
    return row[0]


def test_round_trip_restore_through_encryption(tmp_path):
    db = tmp_path / "docgen.db"
    store = DocGenStore(db)
    token_map, washed = _synthetic_map()

    map_id = store.add_token_map("proj-1", serialize_map(token_map))
    loaded = deserialize_map(store.get_token_map_json(map_id))

    result = loaded.restore(washed)
    assert result.integrity_ok
    assert PERSON in result.text
    assert EMAIL in result.text
    store.close()


def test_stored_bytes_contain_no_original_identifiers(tmp_path):
    db = tmp_path / "docgen.db"
    store = DocGenStore(db)
    token_map, _ = _synthetic_map()

    map_id = store.add_token_map("proj-1", serialize_map(token_map))
    raw = _raw_payload(db, map_id)

    assert PERSON not in raw
    assert EMAIL not in raw
    envelope = json.loads(raw)
    assert envelope["format"] == "fernet-settings-v1"
    assert envelope["ciphertext"]

    # The project listing path decrypts identically.
    assert store.list_project_map_jsons("proj-1") == [
        serialize_map(token_map)]
    store.close()


def test_legacy_plaintext_row_still_restores_and_upgrades(tmp_path):
    db = tmp_path / "docgen.db"
    store = DocGenStore(db)
    token_map, washed = _synthetic_map()
    legacy = serialize_map(token_map)

    # Write a row exactly as the pre-encryption code did.
    conn = sqlite3.connect(str(db))
    conn.execute(
        "INSERT INTO token_maps (id, project_id, map_json, created_at)"
        " VALUES (?, ?, ?, ?)",
        ("legacy-map-1", "proj-1", json.dumps(legacy),
         "2026-12-09T00:00:00+00:00"))
    conn.commit()
    conn.close()

    loaded = deserialize_map(store.get_token_map_json("legacy-map-1"))
    result = loaded.restore(washed)
    assert result.integrity_ok
    assert PERSON in result.text

    # The read migrated the row: now an encrypted envelope.
    raw = _raw_payload(db, "legacy-map-1")
    assert PERSON not in raw
    assert json.loads(raw)["format"] == "fernet-settings-v1"
    assert store.list_project_map_jsons("proj-1") == [legacy]
    store.close()


def test_missing_key_write_refuses_and_writes_nothing(tmp_path, monkeypatch):
    db = tmp_path / "docgen.db"
    store = DocGenStore(db)
    token_map, _ = _synthetic_map()

    # No env key, no key file: the helper reports no key available.
    monkeypatch.delenv("ZENAF_SETTINGS_ENCRYPTION_KEY", raising=False)
    monkeypatch.setattr(_settings_storage,
                        "_get_settings_encryption_key_raw", lambda: None)

    with pytest.raises(ValueError):
        store.add_token_map("proj-1", serialize_map(token_map))

    conn = sqlite3.connect(str(db))
    count = conn.execute("SELECT COUNT(*) FROM token_maps").fetchone()[0]
    conn.close()
    assert count == 0
    store.close()

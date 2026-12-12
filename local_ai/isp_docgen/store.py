"""Durable store for the ISP Document Generator workspace.

SQLite, following the YouProfileStore conventions (one shared DB file
under ``data/isp_docgen/``, rows owner-scoped by user_id, thread-locked
connection).

What belongs here (and ONLY here):
- projects — the founder's roster: one row per person-document in
  progress (his own label for the person + the services in play).
- inputs — uploaded material AFTER the capture wash: the washed text,
  the wash trace (counts/classes only), a pointer to its token map,
  and its recorded material-restriction state (the C3+C4 carrier's
  envelope; absent = unknown provenance, never unrestricted).
  Refused inputs keep only their refusal reasons + trace — no payload.
  ORIGINALS ARE NEVER STORED (see the package docstring).
- token_maps — the opaque-token maps, one per washed piece of material
  (document-scoped, the washing capability's discipline). Server-side
  only: routes never serialize a map to a client. A map is the
  restoration key for its document (token -> original), so map payloads
  are stored ENCRYPTED at rest with the app's settings-encryption
  helper (Fernet, the established ``cryptography`` path already used
  for BYOK credentials — see ``_encrypt_map_payload``). Honest scope:
  this is server-held-key encryption at rest — it protects the
  database/volume file; the server process holds the key and decrypts
  in-process only. It is NOT visitor-controlled decryption.
- drafts — the generated documents, stored WASHED (structured sections
  + questions, the prototype's sidecar shape). Restoration happens at
  read/export time, server-side.
- messages — the discussion thread, stored WASHED (founder messages are
  washed at capture like any other material; system replies are
  generated from washed context and stored as generated).
- docgen_settings — the account's DOCGEN-SCOPED provider
  configuration (founder ruling 2026-12-11, "Precedent"): the
  drafting provider/model this workspace — and only this workspace —
  dispatches to, the founder's API key for it (stored ENCRYPTED via
  the same settings-encryption helper as the token maps), and the
  recorded founder clearance under which washed material in his
  workspaces is cleared for that dispatch. Account-keyed, not
  project material: a project deletion never touches it; account
  erasure does.
- identity_links — the founder-confirmed identity links inside one
  project (founder direction 2026-12-11): one row per confirmation
  or dismissal, holding ONLY the input-scoped token references it
  joins (or the candidate it dismisses), the candidate key, and the
  provenance of the founder's act. No name is stored here — the
  canonical name is derived from the joined tokens' own map
  originals at read time, so this table carries no identifier the
  token maps do not already hold (encrypted).

What NEVER belongs here: original uploaded text, original discussion
text, anything from another account.
"""
from __future__ import annotations

import json
import logging
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from local_ai.identity.boundary import BoundaryState

logger = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = REPO_ROOT / "data" / "isp_docgen"
DEFAULT_DB_PATH = DATA_DIR / "isp_docgen.db"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    label TEXT NOT NULL,
    services_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS token_maps (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    map_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS inputs (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    filename TEXT NOT NULL,
    input_type TEXT NOT NULL,
    period TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL DEFAULT '',
    historical INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL,               -- 'washed' | 'refused'
    refusal_reasons_json TEXT NOT NULL DEFAULT '[]',
    washed_text TEXT,
    map_id TEXT,
    trace_json TEXT NOT NULL DEFAULT '{}',
    restrictions_json TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS drafts (
    project_id TEXT NOT NULL,
    service TEXT NOT NULL,
    sections_json TEXT NOT NULL DEFAULT '[]',
    questions_json TEXT NOT NULL DEFAULT '{}',
    origin TEXT NOT NULL DEFAULT '',
    restrictions_json TEXT NOT NULL DEFAULT '',
    resolution_json TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL,
    PRIMARY KEY (project_id, service)
);
CREATE TABLE IF NOT EXISTS messages (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    role TEXT NOT NULL,                 -- 'founder' | 'system'
    washed_text TEXT NOT NULL,
    map_id TEXT,
    restrictions_json TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS dispatch_resolutions (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    kind TEXT NOT NULL,                 -- 'discussion' | 'generation'
    service TEXT NOT NULL DEFAULT '',
    record_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS docgen_settings (
    user_id TEXT PRIMARY KEY,
    provider TEXT NOT NULL DEFAULT '',
    model TEXT NOT NULL DEFAULT '',
    api_key_ciphertext TEXT NOT NULL DEFAULT '',
    clearance_json TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS identity_links (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    kind TEXT NOT NULL,               -- 'link' | 'dismissal'
    candidate_key TEXT NOT NULL DEFAULT '',
    refs_json TEXT NOT NULL DEFAULT '[]',
    provenance_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);
"""

# Columns added after the first ship (strict dispatch composition,
# 2026-12-09): recorded material restrictions per record, and the
# governing dispatch resolution on drafts. Existing databases gain
# them by migration; an empty restrictions value parses as UNKNOWN
# provenance downstream — never as unrestricted.
_COLUMN_MIGRATIONS = (
    ("inputs", "restrictions_json", "TEXT NOT NULL DEFAULT ''"),
    ("messages", "restrictions_json", "TEXT NOT NULL DEFAULT ''"),
    ("drafts", "restrictions_json", "TEXT NOT NULL DEFAULT ''"),
    ("drafts", "resolution_json", "TEXT NOT NULL DEFAULT ''"),
    # Completed professional review is an ATTESTED fact about a draft
    # (founder direction 2026-12-10 §II): recorded only by the
    # founder's explicit mark-reviewed action, never derived from
    # section completeness (readiness is derivable; review is not).
    ("drafts", "reviewed_at", "TEXT NOT NULL DEFAULT ''"),
    ("drafts", "reviewed_by", "TEXT NOT NULL DEFAULT ''"),
    # Review STANDING (founder determination 2026-12-10 §I): the
    # substantive-content fingerprint captured at attestation time,
    # written ONLY by mark_draft_reviewed alongside the attestation.
    # Standing (whether the attestation covers the CURRENT document)
    # is derived by comparing it against the fingerprint of the
    # document as it now stands — never stored as a state.
    ("drafts", "reviewed_content_sha256", "TEXT NOT NULL DEFAULT ''"),
    # Archive-and-supersede (founder determination 2026-12-10 §II):
    # when a legacy draft is superseded by the canonical document on
    # the founder's explicit action, its sections/questions/origin are
    # preserved here on the same row — viewable and exportable
    # through the legacy renderer, never overwritten once set.
    ("drafts", "archived_sections_json", "TEXT NOT NULL DEFAULT ''"),
)

INPUT_TYPES = ("prev-isp", "observations", "coach-note", "client-info", "other")

#: Erasure classification (founder's ruling 2026-12-10 §VII — the
#: ISP workspace store joins the Scope S manifest under generation
#: delete:execute/1.9): every table in this store's schema,
#: classified for selective erasure through the generation-manifest
#: mechanism. Every table is ERASE — a project's rows are the
#: covered user's own working papers (the projects themselves, the
#: uploaded source material and its washed text, the restoration
#: token maps, the drafts including archived drafts, the
#: discussion history, and the dispatch-resolution audit), so
#: they erase under the same Scope S act. No row class in this
#: store is jointly held or a third party's: rows are
#: owner-scoped through ``projects`` (a user-keyed table);
#: every other project table is project-keyed through the owner's
#: own projects. ``docgen_settings`` is the second user-keyed
#: table: the account's own docgen-scoped provider configuration
#: (provider/model, the founder's encrypted API key, and the
#: recorded founder clearance) — the account holder's own
#: credential material, erased with the account like everything
#: else here. New columns on these tables (the canonical build's
#: ``reviewed_content_sha256`` / ``archived_sections_json`` on
#: drafts, and proposal records carried in the existing tables)
#: are covered by the table classification — erasure here is at
#: table grain, never column grain. The identity_links table
#: (founder direction 2026-12-11) is covered the same way: a
#: project's identity-link records are the project's own working
#: papers (token references + the provenance of the founder's
#: confirmation or dismissal — no identifier beyond what the
#: encrypted token maps already hold), project-keyed through the
#: owner's projects like every other project table here.
DOCGEN_ERASURE_USER_TABLES: tuple[str, ...] = (
    "projects",
    "token_maps",
    "inputs",
    "drafts",
    "messages",
    "dispatch_resolutions",
    "identity_links",
    "docgen_settings",
)

#: Tables retained as global (non-user) material, with the reason
#: recorded per table. NONE in this store: every schema table is
#: the covered user's own workspace material, so the
#: retained-global set is empty by classification, not by
#: omission. The governance test
#: (tests/test_erasure_generation_1_9.py) fails on any schema
#: table named in neither this mapping nor
#: ``DOCGEN_ERASURE_USER_TABLES``.
DOCGEN_ERASURE_RETAINED_GLOBAL_TABLES: dict[str, str] = {}

#: The scoping key per ERASE table — one mapping for the census,
#: the erase primitive, and the recount alike, so the three can
#: never drift apart. ``projects`` is keyed by its owner column;
#: every other table is keyed by ``project_id`` and scoped
#: through the owner's projects.
DOCGEN_USER_KEY_COLUMNS: dict[str, str] = {
    "projects": "user_id",
    "token_maps": "project_id",
    "inputs": "project_id",
    "drafts": "project_id",
    "messages": "project_id",
    "dispatch_resolutions": "project_id",
    "identity_links": "project_id",
    "docgen_settings": "user_id",
}


def _iso_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _new_id() -> str:
    return uuid.uuid4().hex


# --- token map encryption at rest -------------------------------------------
# Envelope marker stored in the map_json column. New writes are always
# the envelope; rows written before this change hold the bare map dict
# as plaintext JSON and are detected by the ABSENCE of the marker.
_TOKEN_MAP_ENVELOPE_FORMAT = "fernet-settings-v1"


def _encrypt_map_payload(map_json: dict) -> str:
    """Encrypt a serialized token map for storage, via the app's
    existing settings-encryption helper (Fernet from the established
    ``cryptography`` library — the same helper and key source that
    protect BYOK credentials in Settings: env
    ``ZENAF_SETTINGS_ENCRYPTION_KEY`` or the settings key file).

    Fail-closed: when no encryption key is available the helper raises
    and so do we — a token map is never written as plaintext.
    """
    from local_ai.vision_execution import storage as _settings_storage

    try:
        ciphertext = _settings_storage.encrypt_credential_secret(
            json.dumps(map_json))
    except ValueError as exc:
        raise ValueError(
            "Cannot store a token map: the settings encryption key is "
            "unavailable, and token maps are never written unencrypted. "
            f"({exc})"
        ) from exc
    return json.dumps({"format": _TOKEN_MAP_ENVELOPE_FORMAT,
                       "ciphertext": ciphertext})


def _decrypt_map_payload(stored: str) -> dict:
    """Decrypt an envelope payload written by ``_encrypt_map_payload``.
    Raises when the key is unavailable or the ciphertext does not
    verify — an encrypted map that cannot be decrypted cannot restore,
    and there is no plaintext fallback."""
    from local_ai.vision_execution import storage as _settings_storage

    envelope = json.loads(stored)
    plaintext = _settings_storage.decrypt_credential_secret(
        envelope["ciphertext"])
    return json.loads(plaintext)


def _is_encrypted_map_payload(parsed: Any) -> bool:
    return (isinstance(parsed, dict)
            and parsed.get("format") == _TOKEN_MAP_ENVELOPE_FORMAT)


class DocGenStore:
    """Owner-scoped durable store for docgen working papers."""

    def __init__(self, db_path: Path | str | None = None) -> None:
        self.db_path = Path(db_path) if db_path else DEFAULT_DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        # Per-client residual erasure (founder determinations
        # 2026-12-10 §IV): freed content is zeroed at write time,
        # from this connection forward. secure_delete alone cannot
        # reach pages freed before it was set — those are reclaimed
        # by the VACUUM delete_project composes after each deletion
        # (and by the account erasure flow's vacuum).
        self._conn.execute("PRAGMA secure_delete=ON")
        #: Boundary participation for the Scope S erasure flow:
        #: the flow stands a caller-owned boundary on this state
        #: for the erasure step; with no boundary standing, the
        #: state's commit passes through untouched (mirrors the
        #: chalk, development and personality stores).
        self.boundary_state = BoundaryState("isp_docgen")
        with self._lock:
            self._conn.executescript(_SCHEMA)
            for table, column, ddl in _COLUMN_MIGRATIONS:
                cols = {r[1] for r in self._conn.execute(
                    f"PRAGMA table_info({table})")}
                if column not in cols:
                    self._conn.execute(
                        f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # -- projects ------------------------------------------------------
    def create_project(self, user_id: str, label: str, services: list[str]) -> dict:
        pid = _new_id()
        now = _iso_now()
        with self._lock:
            self._conn.execute(
                "INSERT INTO projects (id, user_id, label, services_json,"
                " created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
                (pid, user_id, label, json.dumps(services), now, now),
            )
            self._conn.commit()
        return self.get_project(user_id, pid)

    def get_project(self, user_id: str, project_id: str) -> Optional[dict]:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM projects WHERE id = ? AND user_id = ?",
                (project_id, user_id),
            ).fetchone()
        return _project_row(row) if row else None

    def list_projects(self, user_id: str) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM projects WHERE user_id = ? ORDER BY updated_at DESC",
                (user_id,),
            ).fetchall()
        return [_project_row(r) for r in rows]

    def delete_project_with_outcome(
        self, user_id: str, project_id: str
    ) -> Optional[dict]:
        """Delete one project and report the erasure outcome:
        per-table deleted-row counts over the erasure
        classification's project tables, plus the compaction outcome.

        Returns None when the project does not exist for this user
        (the no-op shape delete_project's boolean contract rests
        on). Token maps are deleted FIRST — they are the
        restoration capability itself, so in every execution shape
        the capability to un-wash dies before anything else (the
        account path's discipline, erase_user_material; the schema
        declares no foreign keys, so the order is discipline, not
        enforcement). After the delete commits, the file is
        compacted with VACUUM so freed pages stop carrying the
        deleted bytes in this file — including pages freed before
        secure_delete existed. A failed compaction never undoes
        the deletion: the outcome records ``vacuum: "failed"``
        (the account flow's downgrade pattern)."""
        if self.get_project(user_id, project_id) is None:
            return None
        counts: dict[str, int] = {}
        with self._lock:
            for table in ("token_maps", "inputs", "drafts", "messages",
                          "dispatch_resolutions", "identity_links"):
                cur = self._conn.execute(
                    f"DELETE FROM {table} WHERE project_id = ?",
                    (project_id,))
                counts[table] = cur.rowcount or 0
            cur = self._conn.execute(
                "DELETE FROM projects WHERE id = ?", (project_id,))
            counts["projects"] = cur.rowcount or 0
            self._conn.commit()
        vacuum_outcome = "completed"
        try:
            self.vacuum()
        except Exception:  # noqa: BLE001 — the deletion stands;
            # compaction is downgraded, never the erasure undone.
            logger.warning(
                "isp_docgen: VACUUM after project deletion failed; "
                "the deletion stands and the outcome records it.",
                exc_info=True)
            vacuum_outcome = "failed"
        return {"counts": counts, "vacuum": vacuum_outcome}

    def delete_project(self, user_id: str, project_id: str) -> bool:
        return self.delete_project_with_outcome(user_id, project_id) is not None

    def touch_project(self, project_id: str) -> None:
        with self._lock:
            self._conn.execute("UPDATE projects SET updated_at = ? WHERE id = ?",
                               (_iso_now(), project_id))
            self._conn.commit()

    # -- token maps ------------------------------------------------------
    def add_token_map(self, project_id: str, map_json: dict) -> str:
        # Encrypt BEFORE taking the lock (key loading may do file IO);
        # if the key is unavailable this raises and nothing is written.
        payload = _encrypt_map_payload(map_json)
        mid = _new_id()
        with self._lock:
            self._conn.execute(
                "INSERT INTO token_maps (id, project_id, map_json, created_at)"
                " VALUES (?, ?, ?, ?)",
                (mid, project_id, payload, _iso_now()),
            )
            self._conn.commit()
        return mid

    def _decode_map_row(self, map_id: str, stored: str) -> dict:
        """Parse one stored map payload. Encrypted envelopes decrypt;
        legacy plaintext rows (written before token-map encryption)
        still parse — and are rewritten encrypted in place, so the
        database migrates as rows are read. The rewrite is
        best-effort: a read of legacy data must not fail because the
        key is momentarily unavailable (the WRITE path is the
        fail-closed one). Caller holds the lock."""
        parsed = json.loads(stored)
        if _is_encrypted_map_payload(parsed):
            return _decrypt_map_payload(stored)
        try:
            upgraded = _encrypt_map_payload(parsed)
        except ValueError:
            upgraded = None
        if upgraded is not None:
            self._conn.execute(
                "UPDATE token_maps SET map_json = ? WHERE id = ?",
                (upgraded, map_id))
            self._conn.commit()
        return parsed

    def get_token_map_json(self, map_id: Optional[str]) -> Optional[dict]:
        if not map_id:
            return None
        with self._lock:
            row = self._conn.execute(
                "SELECT map_json FROM token_maps WHERE id = ?", (map_id,)
            ).fetchone()
            if row is None:
                return None
            return self._decode_map_row(map_id, row["map_json"])

    def list_project_map_jsons(self, project_id: str) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, map_json FROM token_maps WHERE project_id = ?"
                " ORDER BY created_at, rowid",
                (project_id,),
            ).fetchall()
            return [self._decode_map_row(r["id"], r["map_json"])
                    for r in rows]

    # -- inputs ----------------------------------------------------------
    def add_input(self, project_id: str, *, filename: str, input_type: str,
                  period: str, source: str, historical: bool, status: str,
                  refusal_reasons: list[str], washed_text: Optional[str],
                  map_id: Optional[str], trace: dict,
                  restrictions_json: str = "") -> dict:
        iid = _new_id()
        with self._lock:
            self._conn.execute(
                "INSERT INTO inputs (id, project_id, filename, input_type,"
                " period, source, historical, status, refusal_reasons_json,"
                " washed_text, map_id, trace_json, restrictions_json,"
                " created_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (iid, project_id, filename, input_type, period, source,
                 1 if historical else 0, status,
                 json.dumps(refusal_reasons), washed_text, map_id,
                 json.dumps(trace), restrictions_json, _iso_now()),
            )
            self._conn.commit()
        self.touch_project(project_id)
        return self.get_input(project_id, iid)

    def get_input(self, project_id: str, input_id: str) -> Optional[dict]:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM inputs WHERE id = ? AND project_id = ?",
                (input_id, project_id),
            ).fetchone()
        return _input_row(row) if row else None

    def list_inputs(self, project_id: str) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM inputs WHERE project_id = ? ORDER BY created_at, rowid",
                (project_id,),
            ).fetchall()
        return [_input_row(r) for r in rows]

    def input_counts(self, project_id: str) -> dict:
        """Washed/refused input counts for one project — the roster's
        material fact (a count, never a judgement about whether more
        material is required)."""
        counts = {"washed": 0, "refused": 0}
        with self._lock:
            rows = self._conn.execute(
                "SELECT status, COUNT(*) AS n FROM inputs"
                " WHERE project_id = ? GROUP BY status",
                (project_id,),
            ).fetchall()
        for r in rows:
            if r["status"] in counts:
                counts[r["status"]] = r["n"]
        return counts

    def delete_input(self, project_id: str, input_id: str) -> bool:
        row = self.get_input(project_id, input_id)
        if row is None:
            return False
        with self._lock:
            self._conn.execute("DELETE FROM inputs WHERE id = ?", (input_id,))
            if row.get("map_id"):
                self._conn.execute("DELETE FROM token_maps WHERE id = ?",
                                   (row["map_id"],))
            self._conn.commit()
        self.touch_project(project_id)
        return True

    # -- drafts ----------------------------------------------------------
    def save_draft(self, project_id: str, service: str, *, sections: list,
                   questions: dict, origin: str,
                   restrictions_json: str = "",
                   resolution_json: str = "") -> dict:
        with self._lock:
            self._conn.execute(
                "INSERT INTO drafts (project_id, service, sections_json,"
                " questions_json, origin, restrictions_json, resolution_json,"
                " updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)"
                " ON CONFLICT(project_id, service) DO UPDATE SET"
                " sections_json = excluded.sections_json,"
                " questions_json = excluded.questions_json,"
                " origin = excluded.origin,"
                " restrictions_json = excluded.restrictions_json,"
                " resolution_json = excluded.resolution_json,"
                " updated_at = excluded.updated_at",
                (project_id, service, json.dumps(sections),
                 json.dumps(questions), origin, restrictions_json,
                 resolution_json, _iso_now()),
            )
            self._conn.commit()
        self.touch_project(project_id)
        return self.get_draft(project_id, service)

    def get_draft(self, project_id: str, service: str) -> Optional[dict]:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM drafts WHERE project_id = ? AND service = ?",
                (project_id, service),
            ).fetchone()
        if row is None:
            return None
        return {
            "project_id": row["project_id"],
            "service": row["service"],
            "sections": json.loads(row["sections_json"]),
            "questions": json.loads(row["questions_json"]),
            "origin": row["origin"],
            "restrictions_json": row["restrictions_json"] or "",
            "resolution": (json.loads(row["resolution_json"])
                           if row["resolution_json"] else None),
            "reviewed_at": row["reviewed_at"] or None,
            "reviewed_by": row["reviewed_by"] or None,
            "reviewed_content_sha256":
                row["reviewed_content_sha256"] or None,
            "archived": (json.loads(row["archived_sections_json"])
                         if row["archived_sections_json"] else None),
            "updated_at": row["updated_at"],
        }

    def mark_draft_reviewed(self, project_id: str, service: str,
                            reviewed_by: str,
                            content_sha256: str = "") -> bool:
        """Record completed professional review of a draft — the
        founder's explicit attestation. Deliberately NOT columns
        save_draft writes: regeneration and editing preserve the
        attestation, exactly as they preserve edited sections.
        ``content_sha256`` is the substantive-content fingerprint of
        the document AS ATTESTED (computed by the service over the
        stored sections): re-attestation updates timestamp, actor
        and fingerprint together, which is the natural meaning of
        reviewing the new revision."""
        with self._lock:
            cur = self._conn.execute(
                "UPDATE drafts SET reviewed_at = ?, reviewed_by = ?,"
                " reviewed_content_sha256 = ?"
                " WHERE project_id = ? AND service = ?",
                (_iso_now(), reviewed_by, content_sha256,
                 project_id, service))
            self._conn.commit()
            found = cur.rowcount > 0
        if found:
            self.touch_project(project_id)
        return found

    def set_draft_archive(self, project_id: str, service: str,
                          archive: dict) -> bool:
        """Preserve a legacy draft's record on its own row at
        supersession time (sections + questions + origin, as one
        JSON object). Written at most once: an existing archive is
        the preserved previous work and is never overwritten —
        returns False when one is already set."""
        with self._lock:
            cur = self._conn.execute(
                "UPDATE drafts SET archived_sections_json = ?"
                " WHERE project_id = ? AND service = ?"
                " AND archived_sections_json = ''",
                (json.dumps(archive), project_id, service))
            self._conn.commit()
            return cur.rowcount > 0

    # -- messages ----------------------------------------------------------
    def add_message(self, project_id: str, *, role: str, washed_text: str,
                    map_id: Optional[str] = None,
                    restrictions_json: str = "") -> dict:
        mid = _new_id()
        with self._lock:
            self._conn.execute(
                "INSERT INTO messages (id, project_id, role, washed_text,"
                " map_id, restrictions_json, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                (mid, project_id, role, washed_text, map_id,
                 restrictions_json, _iso_now()),
            )
            self._conn.commit()
        self.touch_project(project_id)
        return {"id": mid, "project_id": project_id, "role": role,
                "washed_text": washed_text, "map_id": map_id,
                "restrictions_json": restrictions_json}

    def list_messages(self, project_id: str) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM messages WHERE project_id = ?"
                " ORDER BY created_at, rowid",
                (project_id,),
            ).fetchall()
        return [{"id": r["id"], "project_id": r["project_id"], "role": r["role"],
                 "washed_text": r["washed_text"], "map_id": r["map_id"],
                 "restrictions_json": r["restrictions_json"] or "",
                 "created_at": r["created_at"]} for r in rows]

    # -- dispatch resolutions (audit) --------------------------------------
    def add_dispatch_resolution(self, project_id: str, *, kind: str,
                                service: str, record: dict) -> dict:
        rid = _new_id()
        with self._lock:
            self._conn.execute(
                "INSERT INTO dispatch_resolutions (id, project_id, kind,"
                " service, record_json, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (rid, project_id, kind, service, json.dumps(record),
                 _iso_now()),
            )
            self._conn.commit()
        return {"id": rid, "project_id": project_id, "kind": kind,
                "service": service, "record": record}

    def list_dispatch_resolutions(self, project_id: str) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM dispatch_resolutions WHERE project_id = ?"
                " ORDER BY created_at, rowid",
                (project_id,),
            ).fetchall()
        return [{"id": r["id"], "project_id": r["project_id"],
                 "kind": r["kind"], "service": r["service"],
                 "record": json.loads(r["record_json"]),
                 "created_at": r["created_at"]} for r in rows]

    # -- identity links (founder-confirmed, project-scoped) -------------
    #
    # The durable record of the founder's identity decisions inside
    # one project (identity_links.py): a 'link' row joins the
    # input-scoped token references the founder confirmed are one
    # person; a 'dismissal' row records a candidate he kept
    # separate, keyed by its candidate key so it is never proposed
    # again. A row holds NO name: the canonical name is derived at
    # read time from the joined tokens' own map originals, so this
    # table carries no identifier the (encrypted) token maps do not
    # already hold. Project data in full: per-project deletion and
    # the account erasure classification cover it like every other
    # project table (see DOCGEN_ERASURE_USER_TABLES).

    def add_identity_record(self, project_id: str, *, kind: str,
                            candidate_key: str, refs: list,
                            provenance: dict) -> dict:
        rid = _new_id()
        now = _iso_now()
        with self._lock:
            self._conn.execute(
                "INSERT INTO identity_links (id, project_id, kind,"
                " candidate_key, refs_json, provenance_json, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                (rid, project_id, kind, candidate_key, json.dumps(refs),
                 json.dumps(provenance), now),
            )
            self._conn.commit()
        self.touch_project(project_id)
        return {"id": rid, "project_id": project_id, "kind": kind,
                "candidate_key": candidate_key, "refs": refs,
                "provenance": provenance, "created_at": now}

    def list_identity_records(self, project_id: str) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM identity_links WHERE project_id = ?"
                " ORDER BY created_at, rowid",
                (project_id,),
            ).fetchall()
        return [{"id": r["id"], "project_id": r["project_id"],
                 "kind": r["kind"], "candidate_key": r["candidate_key"],
                 "refs": json.loads(r["refs_json"]),
                 "provenance": json.loads(r["provenance_json"]),
                 "created_at": r["created_at"]} for r in rows]

    def delete_identity_records_for_input(self, project_id: str,
                                          input_id: str) -> int:
        """Drop every identity record (link or dismissal) that
        references a token of one input — the record's references
        die with the material they referenced, so a link can never
        outlive the maps that give its tokens meaning. Returns the
        number of records removed."""
        removed = 0
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, refs_json FROM identity_links"
                " WHERE project_id = ?", (project_id,)).fetchall()
            for r in rows:
                refs = json.loads(r["refs_json"])
                if any(ref.get("input_id") == input_id for ref in refs):
                    self._conn.execute(
                        "DELETE FROM identity_links WHERE id = ?",
                        (r["id"],))
                    removed += 1
            if removed:
                self._conn.commit()
        return removed

    # -- docgen-scoped provider configuration -------------------------
    #
    # The account's drafting configuration for THIS workspace only
    # (founder ruling 2026-12-11, "Precedent"): provider + model,
    # an OPTIONAL docgen-specific API key (encrypted at rest through
    # the same settings-encryption helper as the token maps — never
    # written unencrypted, never returned by any view), and the
    # recorded founder clearance under which washed material in his
    # workspaces is cleared for dispatch to that configured target.
    # The row may hold no docgen key: the key then resolves from
    # the account's saved credential at dispatch time
    # (provider_config.resolve_scoped_key) and is never copied
    # here. The account-wide LLM profile is a different record in a
    # different store and is never read or written by this store.

    def get_scoped_provider_config(self, user_id: str) -> Optional[dict]:
        """The stored docgen-scoped configuration as a VIEW: provider,
        model, whether a key is stored, and the recorded clearance.
        The key itself is never in this shape — it leaves the store
        only through ``get_scoped_provider_api_key``, in-process, at
        dispatch time."""
        with self._lock:
            row = self._conn.execute(
                "SELECT provider, model, api_key_ciphertext,"
                " clearance_json, updated_at FROM docgen_settings"
                " WHERE user_id = ?",
                (user_id,),
            ).fetchone()
        if row is None or not (row["provider"] or "").strip():
            return None
        try:
            clearance = json.loads(row["clearance_json"] or "")
        except (ValueError, TypeError):
            clearance = None
        return {
            "provider": row["provider"],
            "model": row["model"],
            "key_present": bool((row["api_key_ciphertext"] or "").strip()),
            "clearance": clearance if isinstance(clearance, dict) else None,
            "updated_at": row["updated_at"],
        }

    def get_scoped_provider_api_key(self, user_id: str) -> Optional[str]:
        """The decrypted scoped API key, for in-process adapter
        construction at dispatch time only. None when no key is
        stored or the stored ciphertext cannot be decrypted (a key
        that cannot be read configures nothing — the VE credential
        store's discipline)."""
        from local_ai.vision_execution import storage as _settings_storage

        with self._lock:
            row = self._conn.execute(
                "SELECT api_key_ciphertext FROM docgen_settings"
                " WHERE user_id = ?",
                (user_id,),
            ).fetchone()
        if row is None or not (row["api_key_ciphertext"] or "").strip():
            return None
        try:
            return _settings_storage.decrypt_credential_secret(
                row["api_key_ciphertext"])
        except Exception:  # noqa: BLE001 — unreadable reads as unconfigured
            return None

    def set_scoped_provider_config(self, user_id: str, *, provider: str,
                                   model: str, api_key_plain: Optional[str],
                                   clearance: dict) -> None:
        """Store the scoped configuration. ``api_key_plain`` selects
        the docgen-specific key's fate: a non-empty string stores
        that key (encrypted via the settings-encryption helper
        BEFORE it touches the database; fail-closed like the token
        maps — when no encryption key is available this raises and
        nothing is written, because the key is never stored
        unencrypted); an empty string stores NO docgen key (the
        account's saved key is then the key source — it is never
        copied here); None keeps the key already stored."""
        from local_ai.vision_execution import storage as _settings_storage

        if api_key_plain is None or api_key_plain == "":
            ciphertext = api_key_plain  # resolved under the lock below
        else:
            try:
                ciphertext = _settings_storage.encrypt_credential_secret(
                    api_key_plain.strip())
            except ValueError as exc:
                raise ValueError(
                    "Cannot store the document generator's API key: the "
                    "settings encryption key is unavailable, and API keys "
                    f"are never written unencrypted. ({exc})"
                ) from exc
        now = _iso_now()
        with self._lock:
            if ciphertext is None:
                row = self._conn.execute(
                    "SELECT api_key_ciphertext FROM docgen_settings"
                    " WHERE user_id = ?", (user_id,)).fetchone()
                ciphertext = (row["api_key_ciphertext"] or "") if row else ""
            self._conn.execute(
                "INSERT INTO docgen_settings (user_id, provider, model,"
                " api_key_ciphertext, clearance_json, updated_at)"
                " VALUES (?, ?, ?, ?, ?, ?)"
                " ON CONFLICT(user_id) DO UPDATE SET"
                " provider = excluded.provider, model = excluded.model,"
                " api_key_ciphertext = excluded.api_key_ciphertext,"
                " clearance_json = excluded.clearance_json,"
                " updated_at = excluded.updated_at",
                (user_id, provider, model, ciphertext,
                 json.dumps(clearance), now),
            )
            self._conn.commit()

    def clear_scoped_provider_config(self, user_id: str) -> None:
        """Remove the scoped configuration outright (the key and the
        recorded clearance die with the row)."""
        with self._lock:
            self._conn.execute(
                "DELETE FROM docgen_settings WHERE user_id = ?",
                (user_id,))
            self._conn.commit()

    # -- Scope S erasure primitives (founder's ruling 2026-12-10 §VII) --
    #
    # Store-side primitives only: the generation-manifest
    # integration (generation delete:execute/1.9) calls these;
    # this store does not join any standing generation here.
    # Every primitive is scoped to exactly one user, through
    # that user's own projects; another user's rows are never
    # read for the census and never touched by erase.

    @staticmethod
    def _erasure_scope_sql(table: str) -> str:
        """The WHERE fragment scoping one classified table to one
        user's material (see DOCGEN_USER_KEY_COLUMNS): the
        user-keyed table directly, every project-keyed table
        through the owner's projects."""
        if DOCGEN_USER_KEY_COLUMNS[table] == "user_id":
            return "user_id = ?"
        return "project_id IN (SELECT id FROM projects WHERE user_id = ?)"

    def erasure_census(self, user_id: str) -> dict[str, Any]:
        """Census of one user's material over
        DOCGEN_ERASURE_USER_TABLES (mirrors the conversation
        store's census shape): per-table row counts,
        content-bearing counts, and row ids (SQLite rowids, as
        strings). Every table here is deleted outright on
        erasure — there are no tombstone tables in this store —
        so content == tables for every table and ``actionable``
        is the total row count. READ-ONLY: the census counts
        rows only; a token map's ciphertext is never decoded
        here."""
        tables: dict[str, int] = {}
        content: dict[str, int] = {}
        ids: dict[str, list[str]] = {}
        with self._lock:
            for table in DOCGEN_ERASURE_USER_TABLES:
                scope = self._erasure_scope_sql(table)
                rows = self._conn.execute(
                    f"SELECT rowid AS rid FROM {table} WHERE {scope} "
                    "ORDER BY rid",
                    (user_id,),
                ).fetchall()
                tables[table] = len(rows)
                content[table] = len(rows)
                ids[table] = [str(r["rid"]) for r in rows]
        return {
            "tables": tables,
            "content": content,
            "ids": ids,
            "actionable": sum(tables.values()),
        }

    def erase_user_material(self, user_id: str) -> dict[str, int]:
        """Delete ALL of one user's classified material in this
        store (founder's ruling 2026-12-10 §VII): every table in
        DOCGEN_ERASURE_USER_TABLES — the projects, the source
        material and its washed text, the restoration token maps
        (their ciphertext dies with the rows; no decryption is
        needed or attempted), the docgen-scoped provider
        configuration (the founder's encrypted API key and the
        recorded clearance die with the row), the drafts including
        archived drafts, the discussion history, and the dispatch
        resolutions. Outright deletion — no tombstones in this
        store. Returns per-table deleted counts. The closing
        commit routes through the store's boundary state, so
        under a caller-owned erasure boundary the commit is
        suppressed into the flow's transaction; outside it, it
        commits exactly as the store's other writes do."""
        counts: dict[str, int] = {}
        with self._lock:
            # Token maps FIRST: they are the most sensitive
            # artifact in the store (the restoration capability
            # itself — a list of the real identifiers), so in
            # every execution shape the capability to un-wash
            # dies before anything else. The docgen-scoped
            # provider configuration (the founder's encrypted
            # API key) dies with them. The remaining
            # project-keyed children follow, the projects rows
            # last — the order delete_project keeps (the schema
            # declares no foreign keys; the order is discipline,
            # not enforcement). Under the erasure flow's
            # caller-owned boundary the step is one transaction
            # (all-or-nothing, resumable by re-run); this order
            # governs any execution outside that boundary.
            for table in (
                "token_maps",
                "docgen_settings",
                "inputs",
                "drafts",
                "messages",
                "dispatch_resolutions",
                "identity_links",
                "projects",
            ):
                scope = self._erasure_scope_sql(table)
                cur = self._conn.execute(
                    f"DELETE FROM {table} WHERE {scope}", (user_id,)
                )
                counts[table] = cur.rowcount or 0
            self.boundary_state.commit(self._conn)
        return counts

    def erasure_recount(self, user_id: str) -> dict[str, int]:
        """Independent recount of everything the erase covers
        (mirrors the conversation store's recount shape):
        per-table counts over DOCGEN_ERASURE_USER_TABLES plus
        ``total``. A fully executed erase recounts zero
        everywhere."""
        counts: dict[str, int] = {}
        with self._lock:
            for table in DOCGEN_ERASURE_USER_TABLES:
                scope = self._erasure_scope_sql(table)
                counts[table] = int(
                    self._conn.execute(
                        f"SELECT COUNT(*) AS n FROM {table} WHERE {scope}",
                        (user_id,),
                    ).fetchone()["n"]
                )
        counts["total"] = sum(counts.values())
        return counts

    def vacuum(self) -> None:
        """File hygiene after erasure (mirrors the conversation
        and chalk stores): reclaimed pages stop carrying deleted
        bytes in THIS file — the token maps' ciphertext
        included."""
        with self._lock:
            self.boundary_state.commit(self._conn)
            self._conn.execute("VACUUM")


def _project_row(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "user_id": row["user_id"],
        "label": row["label"],
        "services": json.loads(row["services_json"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _input_row(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "project_id": row["project_id"],
        "filename": row["filename"],
        "input_type": row["input_type"],
        "period": row["period"],
        "source": row["source"],
        "historical": bool(row["historical"]),
        "status": row["status"],
        "refusal_reasons": json.loads(row["refusal_reasons_json"]),
        "washed_text": row["washed_text"],
        "map_id": row["map_id"],
        "trace": json.loads(row["trace_json"]),
        "restrictions_json": row["restrictions_json"] or "",
        "created_at": row["created_at"],
    }

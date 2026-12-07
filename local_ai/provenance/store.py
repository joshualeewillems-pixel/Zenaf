"""SQLite registry for minted artifacts, the derivation DAG, engagement events,
creatorship disputes, and per-user reputation.

Layout (under <repo>/data/provenance/):
  provenance.db — provenance_artifacts, provenance_links, provenance_events,
                  provenance_disputes, provenance_reputation

Design rules (from the minting spec):
- The registry is the source of truth. Anything embedded in the file
  (C2PA, QR, EXIF) is a re-identification hint, never the record.
- Derivation links form a DAG in provenance_links (multi-parent mashups
  allowed). Under remix_policy=approval a link stays 'pending' until the
  parent creator approves — no upstream reach flows while pending.
- importer != creator: an import records custodian_user_id (who brought it
  in); creator_user_id is whoever the evidence supports (NULL = unattributed).
- Visibility: unlisted at creation; the mint act flips to private; public
  is always an explicit user action.
- first-seen is the prior, not the verdict: earliest created_at breaks ties
  only when no evidence decides.

Threading: one connection guarded by a lock is enough for user-triggered use.

Foundation A (provenance erasure packet Rev 2, Gate B authorized
2026-11-29): the registry is a Scope S store. It carries the same
content-free erasure tombstone as the narrative and observations
stores, routes its commits through a caller-owned StoreBoundary
(local_ai/identity/boundary.py) so the erasure flow can hold its
writes to the operation's classified read set, refuses blind writes
against artifact ids with no live row (packet §3.2 / N3), and
implements the classification, erasure, recount and reference-scrub
operations the flow drives (packet §§1–4). Dispositions are the
packet's matrix: determinate rows are erased/severed/detached/
recomputed; jointly held rows (A3/A4 artifacts, P2 disputes) are
never touched by the step — they are counted and reported as held.
"""

from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from local_ai.identity.boundary import (
    BoundaryState,
    register_boundary_state,
    unregister_boundary_state,
)

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = REPO_ROOT / "data" / "provenance"
DEFAULT_DB_PATH = DATA_DIR / "provenance.db"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS provenance_artifacts (
    artifact_id TEXT PRIMARY KEY,
    creator_user_id TEXT,
    custodian_user_id TEXT,
    created_at TEXT NOT NULL,
    title TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT '',
    archetype_cast TEXT NOT NULL DEFAULT '[]',
    source_hash TEXT,
    modality TEXT NOT NULL DEFAULT 'image',
    phash TEXT,
    sha256 TEXT,
    visibility TEXT NOT NULL DEFAULT 'unlisted',
    remix_policy TEXT NOT NULL DEFAULT 'open',
    minted INTEGER NOT NULL DEFAULT 0,
    imported INTEGER NOT NULL DEFAULT 0,
    disputed INTEGER NOT NULL DEFAULT 0,
    creator_declared INTEGER NOT NULL DEFAULT 0,
    reach_cached REAL NOT NULL DEFAULT 0,
    reach_updated_at TEXT,
    c2pa_manifest BLOB,
    styled_by TEXT,
    variation_of TEXT,
    tier TEXT
);
CREATE INDEX IF NOT EXISTS idx_prov_art_sha ON provenance_artifacts(sha256);
CREATE INDEX IF NOT EXISTS idx_prov_art_phash ON provenance_artifacts(phash);
CREATE INDEX IF NOT EXISTS idx_prov_art_creator ON provenance_artifacts(creator_user_id);
CREATE TABLE IF NOT EXISTS provenance_links (
    child_id TEXT NOT NULL,
    parent_id TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'linked',
    created_at TEXT NOT NULL,
    PRIMARY KEY (child_id, parent_id)
);
CREATE INDEX IF NOT EXISTS idx_prov_links_parent ON provenance_links(parent_id);
CREATE INDEX IF NOT EXISTS idx_prov_links_child ON provenance_links(child_id);
CREATE TABLE IF NOT EXISTS provenance_events (
    event_id TEXT PRIMARY KEY,
    artifact_id TEXT NOT NULL,
    type TEXT NOT NULL,
    actor_user_id TEXT,
    at TEXT NOT NULL,
    context TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_prov_events_art ON provenance_events(artifact_id);
CREATE TABLE IF NOT EXISTS provenance_disputes (
    dispute_id TEXT PRIMARY KEY,
    artifact_id TEXT NOT NULL,
    challenger_user_id TEXT NOT NULL,
    evidence TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'open',
    created_at TEXT NOT NULL,
    resolved_at TEXT,
    resolution_note TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_prov_disputes_art ON provenance_disputes(artifact_id);
CREATE TABLE IF NOT EXISTS provenance_reputation (
    user_id TEXT PRIMARY KEY,
    false_claims INTEGER NOT NULL DEFAULT 0,
    frivolous_challenges INTEGER NOT NULL DEFAULT 0
);
-- Foundation A: the erasure tombstone, same content-free shape as the
-- narrative and observations stores (user, boundary time, operation
-- id, counts — never content). Additive only: pre-Foundation-A code
-- ignores this table, which is what makes a downgrade safe.
CREATE TABLE IF NOT EXISTS steward_erasure_tombstones (
    user_id TEXT PRIMARY KEY,
    erased_at TEXT NOT NULL,
    operation_id TEXT NOT NULL DEFAULT '',
    counts_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);
"""

VISIBILITIES = ("private", "unlisted", "public")
REMIX_POLICIES = ("open", "approval")
LINK_STATUSES = ("linked", "pending")
DISPUTE_STATUSES = ("open", "verified", "rejected", "disputed")


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _new_id() -> str:
    return uuid.uuid4().hex


def _row_to_artifact(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "artifact_id": row["artifact_id"],
        "creator_user_id": row["creator_user_id"],
        "custodian_user_id": row["custodian_user_id"],
        "created_at": row["created_at"],
        "title": row["title"],
        "description": row["description"],
        "archetype_cast": json.loads(row["archetype_cast"] or "[]"),
        "source_hash": row["source_hash"],
        "modality": row["modality"],
        "phash": row["phash"],
        "sha256": row["sha256"],
        "visibility": row["visibility"],
        "remix_policy": row["remix_policy"],
        "minted": bool(row["minted"]),
        "imported": bool(row["imported"]),
        "disputed": bool(row["disputed"]),
        "creator_declared": bool(row["creator_declared"]),
        "reach_cached": row["reach_cached"],
        "reach_updated_at": row["reach_updated_at"],
        "has_c2pa_manifest": row["c2pa_manifest"] is not None,
        "styled_by": row["styled_by"] if "styled_by" in row.keys() else None,
        "variation_of": row["variation_of"] if "variation_of" in row.keys() else None,
        # Phase 4 (tier enforcement): NULL = unlabeled (legacy rows and
        # non-pipeline artifacts). Never read as a tier.
        "tier": row["tier"] if "tier" in row.keys() else None,
    }


class ProvenanceStore:
    """SQLite-backed provenance registry."""

    def __init__(self, db_path: Path | str | None = None) -> None:
        self.db_path = Path(db_path) if db_path else DEFAULT_DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        # Foundation A: commits route through the boundary state so a
        # caller-owned StoreBoundary can gate this store's writes
        # during an erasure operation. With no boundary standing the
        # state is a transparent commit passthrough.
        self.boundary_state = BoundaryState("provenance")
        register_boundary_state(self._conn, self.boundary_state)
        with self._lock:
            self._conn.executescript(_SCHEMA)
            self.boundary_state.commit(self._conn)
            self._migrate()

    def _migrate(self) -> None:
        """Additive migrations for DBs created before a column existed.

        (CREATE TABLE IF NOT EXISTS never alters an existing table, so new
        columns need explicit ALTERs here. Keep this additive-only.)
        """
        cols = {
            row["name"]
            for row in self._conn.execute("PRAGMA table_info(provenance_artifacts)")
        }
        for name in ("styled_by", "variation_of", "tier"):
            if name not in cols:
                self._conn.execute(
                    f"ALTER TABLE provenance_artifacts ADD COLUMN {name} TEXT"
                )
        self.boundary_state.commit(self._conn)

    def close(self) -> None:
        with self._lock:
            unregister_boundary_state(self._conn)
            self._conn.close()

    # -- artifacts ------------------------------------------------------

    def create_artifact(
        self,
        *,
        creator_user_id: str | None,
        custodian_user_id: str | None,
        title: str = "",
        description: str = "",
        archetype_cast: list[str] | None = None,
        source_hash: str | None = None,
        modality: str = "image",
        phash: str | None = None,
        sha256: str | None = None,
        visibility: str = "unlisted",
        remix_policy: str = "open",
        imported: bool = False,
        creator_declared: bool = False,
        c2pa_manifest: bytes | None = None,
        styled_by: str | None = None,
        variation_of: str | None = None,
        # Phase 4 (tier enforcement): "evidence" for verbatim user
        # records (journal entries), "dramatization" for tellings
        # shaped for effect (stories, packs, quote cards). None =
        # unlabeled (legacy rows, non-pipeline artifacts) — never
        # interpreted as a tier. Any other value is a programming
        # error and raises.
        tier: str | None = None,
    ) -> dict[str, Any]:
        if visibility not in VISIBILITIES:
            raise ValueError(f"bad visibility: {visibility}")
        if tier not in (None, "evidence", "dramatization"):
            raise ValueError(f"bad provenance tier: {tier!r}")
        if remix_policy not in REMIX_POLICIES:
            raise ValueError(f"bad remix_policy: {remix_policy}")
        artifact_id = _new_id()
        now = _now_iso()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO provenance_artifacts (
                    artifact_id, creator_user_id, custodian_user_id, created_at,
                    title, description, archetype_cast, source_hash, modality,
                    phash, sha256, visibility, remix_policy, minted, imported,
                    disputed, creator_declared, reach_cached, reach_updated_at,
                    c2pa_manifest, styled_by, variation_of, tier
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    artifact_id, creator_user_id, custodian_user_id, now,
                    title, description, json.dumps(archetype_cast or []),
                    source_hash, modality, phash, sha256, visibility,
                    remix_policy, 0, int(imported), 0, int(creator_declared),
                    0.0, None, c2pa_manifest, styled_by, variation_of, tier,
                ),
            )
            self.boundary_state.commit(self._conn)
        return self.get_artifact(artifact_id)

    def get_artifact(self, artifact_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM provenance_artifacts WHERE artifact_id = ?",
                (artifact_id,),
            ).fetchone()
        return _row_to_artifact(row) if row else None

    def update_artifact(self, artifact_id: str, **fields: Any) -> dict[str, Any] | None:
        allowed = {
            "creator_user_id", "title", "description", "archetype_cast",
            "source_hash", "visibility", "remix_policy", "minted", "imported",
            "disputed", "creator_declared", "reach_cached", "reach_updated_at",
            "c2pa_manifest", "styled_by", "variation_of", "phash", "sha256",
            "tier",
        }
        updates = {k: v for k, v in fields.items() if k in allowed}
        if "visibility" in updates and updates["visibility"] not in VISIBILITIES:
            raise ValueError(f"bad visibility: {updates['visibility']}")
        if "remix_policy" in updates and updates["remix_policy"] not in REMIX_POLICIES:
            raise ValueError(f"bad remix_policy: {updates['remix_policy']}")
        if "archetype_cast" in updates:
            updates["archetype_cast"] = json.dumps(updates["archetype_cast"] or [])
        for bool_field in ("minted", "imported", "disputed", "creator_declared"):
            if bool_field in updates:
                updates[bool_field] = int(bool(updates[bool_field]))
        if not updates:
            existing = self.get_artifact(artifact_id)
            if existing is None:
                # Foundation A (N3): no blind writes against an
                # artifact id with no live row.
                raise KeyError(artifact_id)
            return existing
        set_clause = ", ".join(f"{k} = ?" for k in updates)
        with self._lock:
            live = self._conn.execute(
                "SELECT 1 FROM provenance_artifacts WHERE artifact_id = ?",
                (artifact_id,),
            ).fetchone()
            if live is None:
                raise KeyError(artifact_id)
            self._conn.execute(
                f"UPDATE provenance_artifacts SET {set_clause} WHERE artifact_id = ?",
                (*updates.values(), artifact_id),
            )
            self.boundary_state.commit(self._conn)
        return self.get_artifact(artifact_id)

    def find_by_sha256(self, sha256: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM provenance_artifacts WHERE sha256 = ? ORDER BY created_at ASC LIMIT 1",
                (sha256,),
            ).fetchone()
        return _row_to_artifact(row) if row else None

    def list_artifacts(self) -> list[dict[str, Any]]:
        """All artifacts ordered by creation (used for near-match scans)."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM provenance_artifacts ORDER BY created_at ASC"
            ).fetchall()
        return [_row_to_artifact(r) for r in rows]

    def list_user_artifacts(self, user_id: str) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                """SELECT * FROM provenance_artifacts
                   WHERE creator_user_id = ? OR custodian_user_id = ?
                   ORDER BY created_at DESC""",
                (user_id, user_id),
            ).fetchall()
        return [_row_to_artifact(r) for r in rows]

    # -- links (derivation DAG) ------------------------------------------

    def add_link(self, child_id: str, parent_id: str, status: str = "linked") -> dict[str, Any]:
        if status not in LINK_STATUSES:
            raise ValueError(f"bad link status: {status}")
        with self._lock:
            # Foundation A (N3): a link whose endpoint has no live
            # artifact row is refused, never inserted blind (the
            # pre-Foundation-A hazard: a severed link could be
            # resurrected by a later blind insert).
            for endpoint in (child_id, parent_id):
                live = self._conn.execute(
                    "SELECT 1 FROM provenance_artifacts WHERE artifact_id = ?",
                    (endpoint,),
                ).fetchone()
                if live is None:
                    raise KeyError(endpoint)
            self._conn.execute(
                """INSERT OR IGNORE INTO provenance_links
                   (child_id, parent_id, status, created_at) VALUES (?,?,?,?)""",
                (child_id, parent_id, status, _now_iso()),
            )
            self.boundary_state.commit(self._conn)
            row = self._conn.execute(
                "SELECT * FROM provenance_links WHERE child_id = ? AND parent_id = ?",
                (child_id, parent_id),
            ).fetchone()
        return dict(row)

    def set_link_status(self, child_id: str, parent_id: str, status: str) -> dict[str, Any] | None:
        if status not in LINK_STATUSES:
            raise ValueError(f"bad link status: {status}")
        with self._lock:
            self._conn.execute(
                "UPDATE provenance_links SET status = ? WHERE child_id = ? AND parent_id = ?",
                (status, child_id, parent_id),
            )
            self.boundary_state.commit(self._conn)
            row = self._conn.execute(
                "SELECT * FROM provenance_links WHERE child_id = ? AND parent_id = ?",
                (child_id, parent_id),
            ).fetchone()
        return dict(row) if row else None

    def get_link(self, child_id: str, parent_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM provenance_links WHERE child_id = ? AND parent_id = ?",
                (child_id, parent_id),
            ).fetchone()
        return dict(row) if row else None

    def children_of(self, parent_id: str, *, linked_only: bool = True) -> list[dict[str, Any]]:
        q = "SELECT * FROM provenance_links WHERE parent_id = ?"
        if linked_only:
            q += " AND status = 'linked'"
        with self._lock:
            rows = self._conn.execute(q, (parent_id,)).fetchall()
        return [dict(r) for r in rows]

    def parents_of(self, child_id: str, *, linked_only: bool = True) -> list[dict[str, Any]]:
        q = "SELECT * FROM provenance_links WHERE child_id = ?"
        if linked_only:
            q += " AND status = 'linked'"
        with self._lock:
            rows = self._conn.execute(q, (child_id,)).fetchall()
        return [dict(r) for r in rows]

    # -- events ----------------------------------------------------------

    def log_event(
        self,
        artifact_id: str,
        type: str,
        actor_user_id: str | None = None,
        context: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        event_id = _new_id()
        now = _now_iso()
        with self._lock:
            # Foundation A (N3): no events against an artifact id
            # with no live row.
            live = self._conn.execute(
                "SELECT 1 FROM provenance_artifacts WHERE artifact_id = ?",
                (artifact_id,),
            ).fetchone()
            if live is None:
                raise KeyError(artifact_id)
            self._conn.execute(
                """INSERT INTO provenance_events
                   (event_id, artifact_id, type, actor_user_id, at, context)
                   VALUES (?,?,?,?,?,?)""",
                (event_id, artifact_id, type, actor_user_id, now, json.dumps(context or {})),
            )
            self.boundary_state.commit(self._conn)
        return {
            "event_id": event_id, "artifact_id": artifact_id, "type": type,
            "actor_user_id": actor_user_id, "at": now, "context": context or {},
        }

    def events_for(self, artifact_id: str) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM provenance_events WHERE artifact_id = ? ORDER BY at ASC",
                (artifact_id,),
            ).fetchall()
        return [
            {
                "event_id": r["event_id"], "artifact_id": r["artifact_id"],
                "type": r["type"], "actor_user_id": r["actor_user_id"],
                "at": r["at"], "context": json.loads(r["context"] or "{}"),
            }
            for r in rows
        ]

    # -- disputes ---------------------------------------------------------

    def file_dispute(
        self, artifact_id: str, challenger_user_id: str, evidence: str = ""
    ) -> dict[str, Any]:
        dispute_id = _new_id()
        now = _now_iso()
        with self._lock:
            self._conn.execute(
                """INSERT INTO provenance_disputes
                   (dispute_id, artifact_id, challenger_user_id, evidence,
                    status, created_at, resolved_at, resolution_note)
                   VALUES (?,?,?,?,?,?,?,?)""",
                (dispute_id, artifact_id, challenger_user_id, evidence,
                 "open", now, None, ""),
            )
            self._conn.execute(
                "UPDATE provenance_artifacts SET disputed = 1 WHERE artifact_id = ?",
                (artifact_id,),
            )
            self.boundary_state.commit(self._conn)
            row = self._conn.execute(
                "SELECT * FROM provenance_disputes WHERE dispute_id = ?",
                (dispute_id,),
            ).fetchone()
        return dict(row)

    def get_dispute(self, dispute_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM provenance_disputes WHERE dispute_id = ?",
                (dispute_id,),
            ).fetchone()
        return dict(row) if row else None

    def resolve_dispute(
        self, dispute_id: str, outcome: str, resolution_note: str = ""
    ) -> dict[str, Any] | None:
        if outcome not in ("verified", "rejected", "disputed"):
            raise ValueError(f"bad dispute outcome: {outcome}")
        now = _now_iso()
        with self._lock:
            self._conn.execute(
                """UPDATE provenance_disputes
                   SET status = ?, resolved_at = ?, resolution_note = ?
                   WHERE dispute_id = ?""",
                (outcome, now, resolution_note, dispute_id),
            )
            self.boundary_state.commit(self._conn)
            row = self._conn.execute(
                "SELECT * FROM provenance_disputes WHERE dispute_id = ?",
                (dispute_id,),
            ).fetchone()
        return dict(row) if row else None

    def list_disputes(self, status: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            if status:
                rows = self._conn.execute(
                    "SELECT * FROM provenance_disputes WHERE status = ? ORDER BY created_at DESC",
                    (status,),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT * FROM provenance_disputes ORDER BY created_at DESC"
                ).fetchall()
        return [dict(r) for r in rows]

    # -- reputation ---------------------------------------------------------

    def get_reputation(self, user_id: str) -> dict[str, Any]:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM provenance_reputation WHERE user_id = ?",
                (user_id,),
            ).fetchone()
        if row:
            return dict(row)
        return {"user_id": user_id, "false_claims": 0, "frivolous_challenges": 0}

    def bump_reputation(self, user_id: str, field: str) -> dict[str, Any]:
        if field not in ("false_claims", "frivolous_challenges"):
            raise ValueError(f"bad reputation field: {field}")
        with self._lock:
            self._conn.execute(
                """INSERT INTO provenance_reputation (user_id, false_claims, frivolous_challenges)
                   VALUES (?, 0, 0) ON CONFLICT(user_id) DO NOTHING""",
                (user_id,),
            )
            self._conn.execute(
                f"UPDATE provenance_reputation SET {field} = {field} + 1 WHERE user_id = ?",
                (user_id,),
            )
            self.boundary_state.commit(self._conn)
            row = self._conn.execute(
                "SELECT * FROM provenance_reputation WHERE user_id = ?",
                (user_id,),
            ).fetchone()
        return dict(row)

    # -- erasure tombstone (Foundation A) ------------------------------
    #
    # Same content-free shape and first-writer-wins discipline as the
    # narrative and observations tombstones. The flow in
    # local_ai/identity/erasure.py owns when these are written; the
    # store only carries them.

    def _erasure_tombstone_locked(self, user_id: str) -> dict | None:
        row = self._conn.execute(
            "SELECT user_id, erased_at, operation_id, counts_json, "
            "created_at FROM steward_erasure_tombstones WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        return dict(row) if row is not None else None

    def get_erasure_tombstone(self, user_id: str) -> dict | None:
        """The registry erasure tombstone for the user, or None."""
        with self._lock:
            return self._erasure_tombstone_locked(user_id)

    def write_erasure_tombstone(
        self, user_id: str, erased_at: str, operation_id: str = ""
    ) -> dict:
        """Write the tombstone if none stands (first writer wins —
        the boundary is the operation record's T)."""
        with self._lock:
            existing = self._erasure_tombstone_locked(user_id)
            if existing is None:
                self._conn.execute(
                    "INSERT INTO steward_erasure_tombstones (user_id, "
                    "erased_at, operation_id, counts_json, created_at) "
                    "VALUES (?, ?, ?, '{}', ?)",
                    (user_id, erased_at, operation_id, _now_iso()),
                )
                self.boundary_state.commit(self._conn)
                existing = self._erasure_tombstone_locked(user_id)
        return existing

    def rewrite_erasure_tombstone(
        self, user_id: str, erased_at: str, operation_id: str = ""
    ) -> dict:
        """Reconcile the tombstone to the operation record's T (only
        under a signature-verified record's authority)."""
        with self._lock:
            self._conn.execute(
                "INSERT INTO steward_erasure_tombstones (user_id, "
                "erased_at, operation_id, counts_json, created_at) "
                "VALUES (?, ?, ?, '{}', ?) ON CONFLICT(user_id) DO "
                "UPDATE SET erased_at = excluded.erased_at, "
                "operation_id = excluded.operation_id",
                (user_id, erased_at, operation_id, _now_iso()),
            )
            self.boundary_state.commit(self._conn)
            row = self._erasure_tombstone_locked(user_id)
        return row

    def set_erasure_tombstone_counts(
        self, user_id: str, counts: dict[str, int]
    ) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE steward_erasure_tombstones SET counts_json = ? "
                "WHERE user_id = ?",
                (json.dumps(counts, ensure_ascii=False), user_id),
            )
            self.boundary_state.commit(self._conn)

    def vacuum(self) -> None:
        """VACUUM the database (file hygiene after an erasure)."""
        with self._lock:
            self.boundary_state.commit(self._conn)
            self._conn.execute("VACUUM")

    # -- erasure classification (Foundation A, packet §§1–4) -----------
    #
    # The classification is a pure read over a full registry snapshot:
    # the registry is small, jointly held material makes per-row
    # queries the wrong shape, and the erasure flow binds the whole
    # classification (plus a digest of the snapshot it was computed
    # from) into the signed operation record before any write runs.

    def _erasure_snapshot_locked(self) -> dict[str, Any]:
        arts = [
            dict(r)
            for r in self._conn.execute(
                "SELECT artifact_id, creator_user_id, custodian_user_id, "
                "title, description, archetype_cast, source_hash, sha256, "
                "modality, tier, disputed, variation_of, styled_by "
                "FROM provenance_artifacts"
            ).fetchall()
        ]
        links = [
            dict(r)
            for r in self._conn.execute(
                "SELECT child_id, parent_id, status FROM provenance_links"
            ).fetchall()
        ]
        events = [
            dict(r)
            for r in self._conn.execute(
                "SELECT event_id, artifact_id, type, actor_user_id, "
                "context FROM provenance_events"
            ).fetchall()
        ]
        disputes = [
            dict(r)
            for r in self._conn.execute(
                "SELECT dispute_id, artifact_id, challenger_user_id, "
                "evidence, resolution_note, status FROM provenance_disputes"
            ).fetchall()
        ]
        reputation_users = [
            r["user_id"]
            for r in self._conn.execute(
                "SELECT user_id FROM provenance_reputation"
            ).fetchall()
        ]
        return {
            "artifacts": arts,
            "links": links,
            "events": events,
            "disputes": disputes,
            "reputation_users": reputation_users,
        }

    def registry_snapshot(self) -> dict[str, Any]:
        """The raw registry snapshot the classifier and the
        post-erasure audit read: every content table's rows with
        JSON columns still in their stored (raw) form, so
        unparseable payloads are visible as text instead of
        raising in a parsed read path."""
        with self._lock:
            return self._erasure_snapshot_locked()

    @staticmethod
    def _artifact_class(art: dict[str, Any], user_id: str) -> str:
        """The packet §1.1 matrix, as a pure function of the two
        attribution columns. 'erase' = the row is the user's alone
        (A1/A2/A5/J1); 'held' = jointly held with another user
        (A3/A4); 'retain' = another user's record, or unattributed
        material the user does not custody (A6/A7)."""
        creator = art["creator_user_id"]
        custodian = art["custodian_user_id"]
        if creator == user_id and custodian in (user_id, None):
            return "erase"
        if creator is None and custodian == user_id:
            return "erase"
        if creator == user_id or custodian == user_id:
            return "held"
        return "retain"

    def classify_for_erasure(self, user_id: str) -> dict[str, Any]:
        """Classify every registry record touching `user_id` under
        the packet §1 matrix. Pure read; returns JSON-serializable
        entries, counts, the erased-id/hash sets (in-process only —
        the caller never persists them), the recompute-affected set,
        the held set, and a digest of the snapshot classified."""
        import hashlib

        with self._lock:
            snap = self._erasure_snapshot_locked()
        arts = {a["artifact_id"]: a for a in snap["artifacts"]}
        classes = {
            aid: self._artifact_class(a, user_id) for aid, a in arts.items()
        }
        erased_ids = {aid for aid, c in classes.items() if c == "erase"}
        held_artifact_ids = {aid for aid, c in classes.items() if c == "held"}

        # Dependency groups (packet §1.3): connected components of
        # the reference graph that contain at least one erase-class
        # artifact. Edges: links (either direction, either status),
        # variation_of, key_line_source entry_artifact_id references,
        # event-context artifact references, and source_hash equality.
        adjacency: dict[str, set[str]] = {aid: set() for aid in arts}

        def _edge(x: str, y: str) -> None:
            if x in adjacency and y in adjacency and x != y:
                adjacency[x].add(y)
                adjacency[y].add(x)

        for link in snap["links"]:
            _edge(link["child_id"], link["parent_id"])
        hash_index: dict[str, list[str]] = {}
        for a in snap["artifacts"]:
            if a["variation_of"]:
                _edge(a["artifact_id"], a["variation_of"])
            for h in (a["sha256"], a["source_hash"]):
                if h:
                    hash_index.setdefault(h, []).append(a["artifact_id"])
            try:
                doc = json.loads(a["description"] or "")
            except (ValueError, TypeError):
                doc = None
            if isinstance(doc, dict):
                src = doc.get("key_line_source")
                if isinstance(src, dict) and src.get("entry_artifact_id"):
                    _edge(a["artifact_id"], src["entry_artifact_id"])
        for ids in hash_index.values():
            for other in ids[1:]:
                _edge(ids[0], other)
        for ev in snap["events"]:
            try:
                ctx = json.loads(ev["context"] or "{}")
            except (ValueError, TypeError):
                ctx = None
            if isinstance(ctx, dict):
                for value in _json_leaf_strings(ctx):
                    if value in arts:
                        _edge(ev["artifact_id"], value)

        groups: dict[str, str] = {}
        seen: set[str] = set()
        for start in sorted(arts):
            if start in seen:
                continue
            component: list[str] = []
            stack = [start]
            seen.add(start)
            while stack:
                node = stack.pop()
                component.append(node)
                for nxt in adjacency[node]:
                    if nxt not in seen:
                        seen.add(nxt)
                        stack.append(nxt)
            if any(classes[m] == "erase" for m in component):
                gid = "grp-" + hashlib.sha256(
                    "\n".join(sorted(component)).encode()
                ).hexdigest()[:12]
                for member in component:
                    groups[member] = gid

        entries: list[dict[str, Any]] = []

        def _entry(rid: str, kind: str, disposition: str, group: str | None):
            entries.append(
                {"id": rid, "kind": kind, "disposition": disposition,
                 "group": group}
            )

        for aid in sorted(erased_ids):
            _entry(aid, "artifact", "erase", groups.get(aid))
        for aid in sorted(held_artifact_ids):
            _entry(aid, "artifact", "held", groups.get(aid))

        links_erased = 0
        links_severed = 0
        for link in snap["links"]:
            child, parent = link["child_id"], link["parent_id"]
            if child not in arts or parent not in arts:
                continue  # pre-existing dangling row: not this operation's
            in_child = child in erased_ids
            in_parent = parent in erased_ids
            lid = f"{child}>{parent}"
            if in_child and in_parent:
                _entry(lid, "link", "erase", groups.get(child))
                links_erased += 1
            elif in_child or in_parent:
                # L2 severance: the link row goes; a held endpoint's
                # own row is never touched by severance.
                _entry(lid, "link", "sever", groups.get(child))
                links_severed += 1

        events_erased_subject = 0
        events_erased_actor = 0
        events_held_with_subject = 0
        e2_subjects: set[str] = set()
        e2_event_ids: list[str] = []
        for ev in snap["events"]:
            subject = ev["artifact_id"]
            if subject in erased_ids:
                _entry(ev["event_id"], "event", "erase", groups.get(subject))
                events_erased_subject += 1
            elif subject in held_artifact_ids:
                # Part of the held record; remains with it.
                events_held_with_subject += 1
            elif ev["actor_user_id"] == user_id and subject in arts:
                # E2: the user's engagement on a surviving work.
                _entry(ev["event_id"], "event", "erase", groups.get(subject))
                events_erased_actor += 1
                e2_event_ids.append(ev["event_id"])
                e2_subjects.add(subject)

        disputes_erased = 0
        held_dispute_ids: set[str] = set()
        for d in snap["disputes"]:
            subject = d["artifact_id"]
            if subject in erased_ids:
                # P1: dies with the artifact — including disputes the
                # user filed on their own work and any admin
                # resolution_note on them (packet Q5 default).
                _entry(d["dispute_id"], "dispute", "erase", groups.get(subject))
                disputes_erased += 1
            elif d["challenger_user_id"] == user_id and subject in arts:
                # P2 (and disputes on held artifacts): held.
                _entry(d["dispute_id"], "dispute", "held", groups.get(subject))
                held_dispute_ids.add(d["dispute_id"])

        if user_id in snap["reputation_users"]:
            _entry(user_id, "reputation", "erase", None)

        # X1 detach: surviving (non-held) rows whose variation_of
        # names an erased artifact. Held rows keep their pointers —
        # a held row stays byte-identical; its references are held
        # material, resolved with the held cell itself.
        pointers_detached = 0
        for a in snap["artifacts"]:
            if (
                classes[a["artifact_id"]] == "retain"
                and a["variation_of"] in erased_ids
            ):
                _entry(a["artifact_id"], "artifact", "detach",
                       groups.get(a["artifact_id"]))
                pointers_detached += 1

        # §4 affected set, computed on the pre-erasure linked graph:
        # surviving ancestors of erased artifacts, E2 subjects, and
        # their ancestors. Held artifacts are never recomputed (their
        # cached number is part of the held row).
        parents_linked: dict[str, set[str]] = {}
        for link in snap["links"]:
            if link["status"] == "linked":
                parents_linked.setdefault(link["child_id"], set()).add(
                    link["parent_id"]
                )

        def _ancestors(start: str) -> set[str]:
            out: set[str] = set()
            stack = [start]
            while stack:
                node = stack.pop()
                for parent in parents_linked.get(node, ()):
                    if parent not in out:
                        out.add(parent)
                        stack.append(parent)
            return out

        affected: set[str] = set()
        for seed in erased_ids | e2_subjects:
            affected |= _ancestors(seed)
        affected |= e2_subjects
        affected = {
            aid
            for aid in affected
            if aid in arts and classes[aid] == "retain"
        }
        for aid in sorted(affected):
            _entry(aid, "artifact", "recompute", groups.get(aid))

        entries.sort(key=lambda e: (e["kind"], e["id"], e["disposition"]))
        erased_hashes = sorted(
            {
                h
                for aid in erased_ids
                for h in (arts[aid]["sha256"], arts[aid]["source_hash"])
                if h
            }
        )
        counts = {
            "artifacts": len(erased_ids),
            "journal_twins": sum(
                1
                for aid in erased_ids
                if arts[aid]["modality"] == "text"
                and arts[aid]["tier"] == "evidence"
            ),
            "artifacts_held": len(held_artifact_ids),
            "links": links_erased,
            "links_severed": links_severed,
            "events": events_erased_subject + events_erased_actor,
            "events_with_subject": events_erased_subject,
            "events_by_actor": events_erased_actor,
            "events_held_with_subject": events_held_with_subject,
            "disputes": disputes_erased,
            "disputes_held": len(held_dispute_ids),
            "reputation": 1 if user_id in snap["reputation_users"] else 0,
            "pointers_detached": pointers_detached,
            "dependency_groups": len(set(groups.values())),
        }
        digest_payload = {
            "artifacts": sorted(
                [a["artifact_id"], a["creator_user_id"],
                 a["custodian_user_id"], a["variation_of"],
                 a["source_hash"], a["sha256"], a["disputed"]]
                for a in snap["artifacts"]
            ),
            "links": sorted(
                [l["child_id"], l["parent_id"], l["status"]]
                for l in snap["links"]
            ),
            "events": sorted(
                [e["event_id"], e["artifact_id"], e["actor_user_id"]]
                for e in snap["events"]
            ),
            "disputes": sorted(
                [d["dispute_id"], d["artifact_id"],
                 d["challenger_user_id"], d["status"]]
                for d in snap["disputes"]
            ),
            "reputation_users": sorted(snap["reputation_users"]),
        }
        return {
            "entries": entries,
            "counts": counts,
            "erased_ids": sorted(erased_ids),
            "erased_hashes": erased_hashes,
            "affected_ids": sorted(affected),
            "held_ids": sorted(held_artifact_ids | held_dispute_ids),
            "held_records": len(held_artifact_ids) + len(held_dispute_ids),
            "e2_event_ids": sorted(e2_event_ids),
            "registry_digest": hashlib.sha256(
                json.dumps(digest_payload, sort_keys=True).encode()
            ).hexdigest(),
        }

    # -- erasure execution (packet §3.3 order) --------------------------

    def erase_for_user(self, user_id: str) -> dict[str, Any]:
        """Execute the determinate dispositions of the classification
        for `user_id`. Held rows are never written. Returns counts
        (the only thing that may leave the store toward a receipt)
        plus the in-process erased/affected sets the flow needs for
        verification; the erased-id set is never persisted here."""
        from local_ai.provenance.reach import recompute_for_erasure

        plan = self.classify_for_erasure(user_id)
        erased_ids = set(plan["erased_ids"])
        erased_hashes = set(plan["erased_hashes"])
        held_artifact_ids = {
            e["id"]
            for e in plan["entries"]
            if e["kind"] == "artifact" and e["disposition"] == "held"
        }
        held_dispute_ids = {
            e["id"]
            for e in plan["entries"]
            if e["kind"] == "dispute" and e["disposition"] == "held"
        }
        scrubbed = 0
        detached = 0
        with self._lock:
            cur = self._conn
            if erased_ids:
                marks = ",".join("?" for _ in erased_ids)
                ids = sorted(erased_ids)
                # P1: disputes on erased artifacts die with them.
                cur.execute(
                    f"DELETE FROM provenance_disputes WHERE artifact_id IN ({marks})",
                    ids,
                )
                # E1: events on erased artifacts.
                cur.execute(
                    f"DELETE FROM provenance_events WHERE artifact_id IN ({marks})",
                    ids,
                )
                # L1 + L2 in one pass: links internal to the erase
                # set, and links with exactly one erased endpoint
                # (severed — the surviving or held endpoint's own
                # row is untouched).
                cur.execute(
                    "DELETE FROM provenance_links WHERE child_id IN "
                    f"({marks}) OR parent_id IN ({marks})",
                    ids + ids,
                )
                # The artifact rows themselves (A1/A2/A5/J1).
                cur.execute(
                    f"DELETE FROM provenance_artifacts WHERE artifact_id IN ({marks})",
                    ids,
                )
            # R1: the reputation row is exclusively the user's.
            cur.execute(
                "DELETE FROM provenance_reputation WHERE user_id = ?",
                (user_id,),
            )
            # E2: the user's events on surviving artifacts, by the
            # classified id set (events on held artifacts are not in
            # it — they remain with the held record).
            e2_ids = plan["e2_event_ids"]
            if e2_ids:
                marks = ",".join("?" for _ in e2_ids)
                cur.execute(
                    f"DELETE FROM provenance_events WHERE event_id IN ({marks})",
                    list(e2_ids),
                )
            # X1: detach variation_of pointers on surviving rows.
            if erased_ids:
                rows = cur.execute(
                    "SELECT artifact_id, variation_of FROM provenance_artifacts"
                ).fetchall()
                for row in rows:
                    if row["variation_of"] in erased_ids and (
                        row["artifact_id"] not in held_artifact_ids
                    ):
                        cur.execute(
                            "UPDATE provenance_artifacts SET variation_of = NULL "
                            "WHERE artifact_id = ?",
                            (row["artifact_id"],),
                        )
                        detached += 1
            # §1.4 sweep (R2/R3/R5) over surviving material.
            scrubbed = self._scrub_references_locked(
                erased_ids,
                erased_hashes,
                skip_artifact_ids=held_artifact_ids,
                skip_dispute_ids=held_dispute_ids,
            )
            self.boundary_state.commit(self._conn)
        # §4 recompute, after the deletions, through the public read
        # path (the store lock is per-call; never held across it).
        recomputed = 0
        recomputed_frozen = 0
        for aid in plan["affected_ids"]:
            art = self.get_artifact(aid)
            if art is None:
                continue
            recompute_for_erasure(self, aid)
            recomputed += 1
            if art["disputed"]:
                recomputed_frozen += 1
        counts = dict(plan["counts"])
        counts.update(
            {
                "references_scrubbed": scrubbed,
                "pointers_detached": detached,
                "reach_recomputed": recomputed,
                "reach_recomputed_frozen": recomputed_frozen,
                "held_records": plan["held_records"],
            }
        )
        return {
            "counts": counts,
            "erased_ids": plan["erased_ids"],
            "erased_hashes": plan["erased_hashes"],
            "affected_ids": plan["affected_ids"],
            "held_ids": plan["held_ids"],
        }

    # -- the §1.4 reference sweep ---------------------------------------

    def _scrub_references_locked(
        self,
        erased_ids: set[str],
        erased_hashes: set[str],
        *,
        skip_artifact_ids: set[str] | frozenset[str] = frozenset(),
        skip_dispute_ids: set[str] | frozenset[str] = frozenset(),
    ) -> int:
        """Remove references to erased artifacts from surviving rows.
        R2: a JSON string value exactly equal to an erased id is
        removed (the key goes with it). R3: an erased id appearing as
        a substring of opaque text is replaced by a fixed token —
        identifiers only, never human words. R5: a source_hash
        byte-equal to an erased artifact's hash is set to NULL.
        Held rows are skipped: they stay byte-identical and their
        references are held material. Returns the number of values
        scrubbed. Caller holds the lock."""
        if not erased_ids and not erased_hashes:
            return 0
        cur = self._conn
        scrubbed = 0
        for row in cur.execute(
            "SELECT artifact_id, title, description, archetype_cast, "
            "source_hash, styled_by FROM provenance_artifacts"
        ).fetchall():
            if row["artifact_id"] in skip_artifact_ids:
                continue
            updates: dict[str, Any] = {}
            new_title, n = _redact_substrings(row["title"] or "", erased_ids)
            scrubbed += n
            if n:
                updates["title"] = new_title
            new_desc, n = _scrub_text_or_json(
                row["description"] or "", erased_ids
            )
            scrubbed += n
            if n:
                updates["description"] = new_desc
            new_cast, n = _scrub_text_or_json(
                row["archetype_cast"] or "[]", erased_ids
            )
            scrubbed += n
            if n:
                updates["archetype_cast"] = new_cast
            new_styled, n = _redact_substrings(
                row["styled_by"] or "", erased_ids
            )
            scrubbed += n
            if n:
                updates["styled_by"] = new_styled
            if row["source_hash"] and row["source_hash"] in erased_hashes:
                updates["source_hash"] = None
                scrubbed += 1
            if updates:
                set_clause = ", ".join(f"{k} = ?" for k in updates)
                cur.execute(
                    f"UPDATE provenance_artifacts SET {set_clause} "
                    "WHERE artifact_id = ?",
                    (*updates.values(), row["artifact_id"]),
                )
        for row in cur.execute(
            "SELECT event_id, context FROM provenance_events"
        ).fetchall():
            new_ctx, n = _scrub_text_or_json(row["context"] or "{}", erased_ids)
            scrubbed += n
            if n:
                cur.execute(
                    "UPDATE provenance_events SET context = ? WHERE event_id = ?",
                    (new_ctx, row["event_id"]),
                )
        for row in cur.execute(
            "SELECT dispute_id, evidence, resolution_note FROM provenance_disputes"
        ).fetchall():
            if row["dispute_id"] in skip_dispute_ids:
                continue
            updates = {}
            new_ev, n = _redact_substrings(row["evidence"] or "", erased_ids)
            scrubbed += n
            if n:
                updates["evidence"] = new_ev
            new_note, n = _redact_substrings(
                row["resolution_note"] or "", erased_ids
            )
            scrubbed += n
            if n:
                updates["resolution_note"] = new_note
            if updates:
                set_clause = ", ".join(f"{k} = ?" for k in updates)
                cur.execute(
                    f"UPDATE provenance_disputes SET {set_clause} "
                    "WHERE dispute_id = ?",
                    (*updates.values(), row["dispute_id"]),
                )
        return scrubbed

    def scrub_erased_references(
        self,
        erased_ids: set[str] | list[str],
        erased_hashes: set[str] | list[str],
        *,
        held_ids: set[str] | list[str] = (),
    ) -> int:
        """The §1.4 sweep as a standalone (the erasure flow's
        verification mop-up re-invokes it when the audit finds
        residue). Held rows are never touched."""
        held = set(held_ids)
        with self._lock:
            n = self._scrub_references_locked(
                set(erased_ids),
                set(erased_hashes),
                skip_artifact_ids=held,
                skip_dispute_ids=held,
            )
            self.boundary_state.commit(self._conn)
        return n

    def erasure_recount(self, user_id: str) -> dict[str, int]:
        """Independent recount of what an erasure for `user_id` would
        still find: determinate entries must be zero for the store to
        verify. Held rows are counted, never treated as residue."""
        plan = self.classify_for_erasure(user_id)
        determinate = sum(
            1
            for e in plan["entries"]
            if e["disposition"] in ("erase", "sever", "detach", "recompute")
        )
        with self._lock:
            dangling_links = self._conn.execute(
                "SELECT COUNT(*) AS n FROM provenance_links WHERE "
                "child_id NOT IN (SELECT artifact_id FROM provenance_artifacts) "
                "OR parent_id NOT IN (SELECT artifact_id FROM provenance_artifacts)"
            ).fetchone()["n"]
            dangling_variation = self._conn.execute(
                "SELECT COUNT(*) AS n FROM provenance_artifacts WHERE "
                "variation_of IS NOT NULL AND variation_of NOT IN "
                "(SELECT artifact_id FROM provenance_artifacts)"
            ).fetchone()["n"]
        counts = dict(plan["counts"])
        counts["determinate_entries"] = determinate
        counts["dangling_links"] = dangling_links
        counts["dangling_variation_of"] = dangling_variation
        return counts

    # -- takeout export (Governance Completion Plan Step 1) -----------

    def export_user_material(self, user_id: str) -> dict[str, Any]:
        """The owner's provenance record for takeout, under the
        same §1.1 ownership matrix the erasure classification uses
        (:meth:`classify_for_erasure`).

        Determinate rows — disposition ``erase``: the owner's alone
        — export in the store's shaped form: artifacts through
        ``_row_to_artifact`` (the C2PA manifest itself never
        leaves; its presence is the ``has_c2pa_manifest`` flag),
        links and disputes as their stored dicts, events with
        parsed context, and the owner's reputation row.

        HELD rows (A3/A4 artifacts, P2 disputes, and the events and
        links that are part of a held record) export as COUNTS
        ONLY under ``held_counts`` — no content and no identifiers
        of the other party leave the store for a held row (the
        receipt discipline, applied to export). A determinate
        artifact whose ``variation_of`` names a held artifact has
        that pointer withheld (None) for the same reason. Another
        user's determinate rows are never read.
        """
        plan = self.classify_for_erasure(user_id)
        own_ids = sorted(plan["erased_ids"])
        held_ids = {
            e["id"]
            for e in plan["entries"]
            if e["kind"] == "artifact" and e["disposition"] == "held"
        }
        e2_event_ids = sorted(plan["e2_event_ids"])

        def _marks(ids: list[str]) -> str:
            return ", ".join("?" for _ in ids)

        out: dict[str, Any] = {
            "artifacts": [],
            "links": [],
            "events": [],
            "disputes": [],
            "reputation": [],
            "held_counts": {
                "artifacts": int(plan["counts"]["artifacts_held"]),
                "disputes": int(plan["counts"]["disputes_held"]),
                "events": int(plan["counts"]["events_held_with_subject"]),
                "links": 0,
            },
        }
        with self._lock:
            if own_ids:
                marks = _marks(own_ids)
                art_rows = self._conn.execute(
                    "SELECT * FROM provenance_artifacts WHERE "
                    f"artifact_id IN ({marks}) "
                    "ORDER BY created_at, artifact_id",
                    own_ids,
                ).fetchall()
                artifacts = [_row_to_artifact(r) for r in art_rows]
                for art in artifacts:
                    if art.get("variation_of") in held_ids:
                        art["variation_of"] = None
                out["artifacts"] = artifacts
                link_rows = self._conn.execute(
                    "SELECT * FROM provenance_links WHERE "
                    f"child_id IN ({marks}) AND parent_id IN ({marks}) "
                    "ORDER BY created_at, child_id, parent_id",
                    own_ids + own_ids,
                ).fetchall()
                out["links"] = [dict(r) for r in link_rows]
                event_clauses = f"artifact_id IN ({marks})"
                event_args: list[Any] = list(own_ids)
                if e2_event_ids:
                    event_clauses += (
                        f" OR event_id IN ({_marks(e2_event_ids)})"
                    )
                    event_args += e2_event_ids
                event_rows = self._conn.execute(
                    "SELECT * FROM provenance_events WHERE "
                    f"({event_clauses}) ORDER BY at, event_id",
                    event_args,
                ).fetchall()
                out["events"] = [
                    {
                        "event_id": r["event_id"],
                        "artifact_id": r["artifact_id"],
                        "type": r["type"],
                        "actor_user_id": r["actor_user_id"],
                        "at": r["at"],
                        "context": json.loads(r["context"] or "{}"),
                    }
                    for r in event_rows
                ]
                dispute_rows = self._conn.execute(
                    "SELECT * FROM provenance_disputes WHERE "
                    f"artifact_id IN ({marks}) "
                    "ORDER BY created_at, dispute_id",
                    own_ids,
                ).fetchall()
                out["disputes"] = [dict(r) for r in dispute_rows]
            rep_row = self._conn.execute(
                "SELECT * FROM provenance_reputation WHERE user_id = ?",
                (user_id,),
            ).fetchone()
            if rep_row is not None:
                out["reputation"] = [dict(rep_row)]
            if held_ids:
                held_marks = _marks(sorted(held_ids))
                row = self._conn.execute(
                    "SELECT COUNT(*) AS n FROM provenance_links WHERE "
                    f"child_id IN ({held_marks}) "
                    f"OR parent_id IN ({held_marks})",
                    sorted(held_ids) + sorted(held_ids),
                ).fetchone()
                out["held_counts"]["links"] = int(row["n"])
        return out


# -- §1.4 sweep helpers ---------------------------------------------------

_REDACTION_TOKEN = "[erased-reference]"


def _json_leaf_strings(node: Any) -> list[str]:
    if isinstance(node, str):
        return [node]
    if isinstance(node, dict):
        out: list[str] = []
        for value in node.values():
            out.extend(_json_leaf_strings(value))
        return out
    if isinstance(node, list):
        out = []
        for value in node:
            out.extend(_json_leaf_strings(value))
        return out
    return []


def _redact_substrings(text: str, erased_ids: set[str]) -> tuple[str, int]:
    """R3: replace each erased id appearing as a substring with the
    fixed token. Returns (new_text, replacements)."""
    n = 0
    for eid in sorted(erased_ids):
        if eid and eid in text:
            n += text.count(eid)
            text = text.replace(eid, _REDACTION_TOKEN)
    return text, n


def _remove_id_values(node: Any, erased_ids: set[str]) -> tuple[Any, int]:
    """R2: remove JSON values exactly equal to an erased id (dict
    entries lose the key; list elements drop out)."""
    if isinstance(node, dict):
        out = {}
        n = 0
        for key, value in node.items():
            if isinstance(value, str) and value in erased_ids:
                n += 1
                continue
            new_value, m = _remove_id_values(value, erased_ids)
            n += m
            out[key] = new_value
        return out, n
    if isinstance(node, list):
        out = []
        n = 0
        for value in node:
            if isinstance(value, str) and value in erased_ids:
                n += 1
                continue
            new_value, m = _remove_id_values(value, erased_ids)
            n += m
            out.append(new_value)
        return out, n
    return node, 0


def _scrub_text_or_json(text: str, erased_ids: set[str]) -> tuple[str, int]:
    """A field that parses as JSON gets the R2 value sweep; opaque
    text gets the R3 substring redaction."""
    try:
        doc = json.loads(text)
    except (ValueError, TypeError):
        return _redact_substrings(text, erased_ids)
    if isinstance(doc, (dict, list)):
        new_doc, n = _remove_id_values(doc, erased_ids)
        if n:
            return json.dumps(new_doc, ensure_ascii=False), n
        return text, 0
    return _redact_substrings(text, erased_ids)

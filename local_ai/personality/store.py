"""SQLite store for PersonalityProfiles (Phase 1: the user-defined side).

Layout (under <repo>/data/personality/):
  profiles.db  — profile_versions (immutable), profile_candidates (review queue)

Design rules (from docs/PERSONALITY_PROFILE.md + Joshua's directive):
- Versions are IMMUTABLE. publish() is the ONLY write path to
  profile_versions; it creates version = max+1 with a `supersedes` pointer.
- Candidates are inert proposals. propose() NEVER creates or mutates a
  version. Nothing becomes part of a profile without an explicit publish.
- The aspirational defaults (BUILT_IN_PERSONA_DEFINITIONS) are never read,
  written, or referenced here. This store holds the user-defined side only.
- Per-user scoping: every row carries user_id; the store filters strictly.
- Erasure exception (DEC-3, founder ruling 2026-12-07): version/snapshot
  immutability governs ordinary development, not permanent retention.
  The store-side erasure/takeout primitives (erasure_census /
  erase_user_material / erasure_recount / export_user_material) delete
  a visitor's classified rows outright, keyed strictly by user_id; see
  the DEC-3 classification comment below the schema.

Threading: one connection guarded by a lock is enough for user-triggered use.
"""
from __future__ import annotations

import copy
import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from local_ai.identity.boundary import BoundaryState
from local_ai.strands import strand_keys

from .schema import (
    CandidateStatus,
    ContextualFingerprint,
    DomainEntry,
    ExampleFragment,
    PersonalityProfile,
    ProfileCandidate,
    RedLine,
    StrandProfile,
    VoiceProfile,
)
from .temporal import (
    ANNUAL_SNAPSHOT_DAYS,
    SNAPSHOT_TRIGGER_ANNUAL,
    SNAPSHOT_TRIGGER_MANUAL,
    SNAPSHOT_TRIGGER_VOLUME,
    SNAPSHOT_TRIGGERS,
    VOLUME_TRIGGER_VERSIONS,
    ProfileSnapshot,
    snapshot_auto_label,
)

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = REPO_ROOT / "data" / "personality"
DEFAULT_DB_PATH = DATA_DIR / "profiles.db"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS profile_versions (
    profile_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    version INTEGER NOT NULL,
    supersedes INTEGER,
    created_at TEXT NOT NULL,
    source_summary TEXT NOT NULL DEFAULT '',
    approved_by TEXT NOT NULL DEFAULT 'user',
    profile_json TEXT NOT NULL,
    PRIMARY KEY (profile_id, version)
);
CREATE INDEX IF NOT EXISTS idx_versions_user ON profile_versions(user_id, version);
CREATE TABLE IF NOT EXISTS profile_candidates (
    candidate_id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    strand_key TEXT,
    ops_json TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT '',
    confidence REAL NOT NULL DEFAULT 0.5,
    rationale TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'proposed',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_candidates_user ON profile_candidates(user_id, status);
CREATE TABLE IF NOT EXISTS seat_weights (
    user_id TEXT NOT NULL DEFAULT '',
    strand_key TEXT NOT NULL,
    weight REAL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (user_id, strand_key)
);
CREATE TABLE IF NOT EXISTS personality_settings (
    user_id TEXT NOT NULL DEFAULT '',
    key TEXT NOT NULL,
    value TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL,
    PRIMARY KEY (user_id, key)
);
-- Phase 5: immutable profile snapshots (temporal archives / eras).
-- Insert-only: the store exposes NO update or delete path for this table.
-- era_name is unique per user when set (NULLs are distinct in SQLite).
CREATE TABLE IF NOT EXISTS profile_snapshots (
    snapshot_id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    profile_id TEXT NOT NULL,
    version INTEGER NOT NULL,
    trigger TEXT NOT NULL,
    era_name TEXT,
    auto_label TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    profile_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_snapshots_user ON profile_snapshots(user_id, created_at);
CREATE UNIQUE INDEX IF NOT EXISTS uq_snapshots_user_era ON profile_snapshots(user_id, era_name);
"""

_VALID_STATUSES: tuple[str, ...] = ("proposed", "accepted", "rejected", "published")

# -- DEC-3 erasure / takeout classification (founder ruling 2026-12-07) -----
#
# The ruling: "Enumerate visitor-specific personality versions,
# candidates, snapshots, weights and applicable derived material into
# selective erasure and takeout. Version immutability governs ordinary
# development, not permanent retention. Preserve the distinction
# between visitor-specific intelligence, relational development and
# foundational character definitions. Erasure must not silently delete
# another visitor's legitimate independent material or the Fellowship's
# canonical character definitions."
#
# Every table in profiles.db is classified into exactly one class:
#
# (a) VISITOR-SPECIFIC intelligence — material keyed to one visitor:
#     their published profile versions, the candidate proposals queued
#     for them, their immutable snapshots, and their settings (council
#     mode, custom archetype names/avatars). ERASED for that visitor
#     and exported in their takeout. Version/snapshot immutability is
#     an ordinary-development rule (no update/delete path in the
#     store's working API); it does not govern permanent retention, so
#     the erase primitive DELETES these rows outright — it never
#     tombstones them with content intact or blanked in place.
# (b) RELATIONAL DEVELOPMENT — seat_weights: the per-(visitor, strand)
#     blend weights, i.e. how this visitor's profile side has developed
#     in relation to each seat/strand. Its governing rule in the
#     existing record is this store's founding design rule — the store
#     "holds the user-defined side only" and every row carries a
#     user_id under strict per-user scoping — together with blend.py's
#     designation of these rows as the "per-strand USER-SIDE weight"
#     (the visitor's own overrides, set through the weights API). That
#     rule assigns the rows to the visitor, so they erase and export
#     WITH the visitor's material — but they are classified, counted
#     and reported as their own class, never silently folded into (a).
#     No erasure-specific disposition for seat_weights exists anywhere
#     in the prior record (the personality store stood outside every
#     Scope S generation through delete:execute/1.5); the disposition
#     above follows from the user-side rule, and DEC-3 is the first
#     erasure ruling to name the class.
# (c) FOUNDATIONAL CHARACTER DEFINITIONS — the Fellowship's canonical
#     character definitions. They do NOT live in this database at all:
#     they are code constants — BUILT_IN_PERSONA_DEFINITIONS in
#     local_ai/zenaf_tools.py and STOCK_ARCHETYPES in
#     local_ai/council/archetypes.py — which this store never reads,
#     writes, or references (see the module docstring). No table in
#     profiles.db is classified (c); the erase primitive issues DELETEs
#     only against the classified tables below, keyed strictly by
#     user_id, so it cannot reach canonical material by construction.
#     The DEC-3 tests pin this: the canonical definitions are
#     byte-identical after a full erase of a visitor.

#: Classification labels for the DEC-3 three-way distinction.
CLASS_VISITOR_SPECIFIC = "visitor_specific"
CLASS_RELATIONAL_DEVELOPMENT = "relational_development"
CLASS_FOUNDATIONAL = "foundational_character_definition"

#: Every table in profiles.db, classified under DEC-3. The governance
#: tests assert this classification against sqlite_master on a fresh
#: database (mirroring the VE classification discipline), so a future
#: table cannot silently become unclassified material.
PERSONALITY_TABLE_CLASSIFICATION: dict[str, str] = {
    "profile_versions": CLASS_VISITOR_SPECIFIC,
    "profile_candidates": CLASS_VISITOR_SPECIFIC,
    "seat_weights": CLASS_RELATIONAL_DEVELOPMENT,
    "personality_settings": CLASS_VISITOR_SPECIFIC,
    "profile_snapshots": CLASS_VISITOR_SPECIFIC,
}

#: The tables the erasure / takeout primitives cover: every classified
#: table in the store. (Class (c) material lives outside this database
#: and can never appear here.)
PERSONALITY_ERASURE_TABLES: tuple[str, ...] = tuple(PERSONALITY_TABLE_CLASSIFICATION)

#: The user-key column per covered table — one mapping for the census,
#: the erase primitive, the recount and the takeout export alike, so
#: the four can never drift apart. Every table in this store keys its
#: rows by ``user_id``.
PERSONALITY_USER_KEY_COLUMNS: dict[str, str] = {
    table: "user_id" for table in PERSONALITY_ERASURE_TABLES
}

#: The row-id expression per covered table, for the census's id lists.
_PERSONALITY_ROW_ID_EXPRESSIONS: dict[str, str] = {
    "profile_versions": "profile_id || ':' || version",
    "profile_candidates": "candidate_id",
    "seat_weights": "strand_key",
    "personality_settings": "key",
    "profile_snapshots": "snapshot_id",
}


def erasure_table_classification(conn: sqlite3.Connection) -> dict[str, str]:
    """Every live table in a profiles.db database, classified under
    DEC-3: ``visitor_specific``, ``relational_development``,
    ``foundational_character_definition``, or ``unclassified`` (a
    table no classification names — the governance tests treat any
    appearance of it as a failure)."""
    live = {
        str(r[0])
        for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' "
            "AND name NOT LIKE 'sqlite_%'"
        )
    }
    return {
        table: PERSONALITY_TABLE_CLASSIFICATION.get(table, "unclassified")
        for table in sorted(live)
    }


def _json_loads(raw: str | None, default: Any) -> Any:
    if not raw:
        return default
    try:
        return json.loads(raw)
    except Exception:
        return default


def _iso_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _profile_to_row(p: PersonalityProfile) -> dict:
    return {
        "profile_id": p.profile_id,
        "user_id": p.user_id,
        "version": p.version,
        "supersedes": p.supersedes,
        "created_at": p.created_at.isoformat(),
        "source_summary": p.source_summary,
        "approved_by": p.approved_by,
        "profile_json": p.model_dump_json(),
    }


def _row_to_profile(row: sqlite3.Row) -> PersonalityProfile:
    data = json.loads(row["profile_json"])
    # created_at etc. come from the JSON snapshot (immutable); row columns
    # carry the queryable metadata.
    return PersonalityProfile(**data)


def _row_to_candidate(row: sqlite3.Row) -> ProfileCandidate:
    return ProfileCandidate(
        candidate_id=row["candidate_id"],
        user_id=row["user_id"],
        strand_key=row["strand_key"],
        ops=_json_loads(row["ops_json"], []),
        source=row["source"],
        confidence=row["confidence"],
        rationale=row["rationale"],
        status=row["status"],
        created_at=datetime.fromisoformat(row["created_at"]),
    )


def _apply_ops(base: dict, candidate: ProfileCandidate) -> dict:
    """Apply a candidate's ops to a profile dict (in-memory only)."""
    for op in candidate.ops:
        if op.field.startswith("voice."):
            target = base["voice"]
            leaf = op.field.split(".", 1)[1]
            if op.op == "add":
                _add_unique(target[leaf], op.value)
            else:
                target[leaf] = op.value
            continue
        strands = base["strands"]
        sp = strands[candidate.strand_key]
        head, _, rest = op.field.partition(".")
        if rest:  # nested, e.g. fingerprint.risk_bias / reasoning.notes
            if op.op == "add":
                _add_unique(sp[head][rest], _coerce(head, rest, op.value))
            else:
                sp[head][rest] = op.value
        else:  # top-level strand list field
            _add_unique(sp[head], _coerce(head, "", op.value))
    return base


def _add_unique(lst: list, value: Any) -> None:
    marker = json.dumps(value, sort_keys=True, default=str)
    if all(json.dumps(v, sort_keys=True, default=str) != marker for v in lst):
        lst.append(value)


def _coerce(head: str, rest: str, value: Any) -> Any:
    """Validate structured values against their sub-models; pass scalars through."""
    if head == "domain_map":
        return DomainEntry(**value).model_dump() if isinstance(value, dict) else value
    if head == "red_lines":
        return RedLine(**value).model_dump() if isinstance(value, dict) else value
    if head == "examples":
        return ExampleFragment(**value).model_dump() if isinstance(value, dict) else value
    if head == "contextual_fingerprints":
        return ContextualFingerprint(**value).model_dump() if isinstance(value, dict) else value
    return value


class PersonalityStore:
    """Versioned, per-user personality profile store.

    The no-silent-write guarantee: `publish()` is the sole method that
    inserts into `profile_versions`. `propose()` only writes to the
    candidates table. There is no update path for published rows.
    """

    def __init__(self, db_path: Path | str | None = None, user_id: str | None = None) -> None:
        self.db_path = Path(db_path) if db_path else DEFAULT_DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        # None = unscoped (tests / local single-user); otherwise strict filter.
        self.user_id = user_id
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        #: Boundary participation for the Scope S erasure flow: the
        #: flow stands a caller-owned boundary on this state for the
        #: erasure step; with no boundary standing, the state's commit
        #: passes through untouched (mirrors the development store).
        self.boundary_state = BoundaryState("personality")
        with self._lock:
            self._conn.executescript(_SCHEMA)
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def _owner(self) -> tuple[str, tuple]:
        if self.user_id is None:
            return "", ()
        return "user_id = ?", (self.user_id,)

    # -- candidates (propose / review) ------------------------------------

    def propose(self, candidate: ProfileCandidate) -> ProfileCandidate:
        """Queue a candidate diff. NEVER creates or mutates a profile version."""
        owner = candidate.user_id or self.user_id or ""
        candidate.user_id = owner
        if candidate.status != "proposed":
            candidate.status = "proposed"
        with self._lock:
            self._conn.execute(
                "INSERT INTO profile_candidates "
                "(candidate_id, user_id, strand_key, ops_json, source, confidence,"
                " rationale, status, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    candidate.candidate_id,
                    candidate.user_id,
                    candidate.strand_key,
                    json.dumps([o.model_dump() for o in candidate.ops]),
                    candidate.source,
                    candidate.confidence,
                    candidate.rationale,
                    candidate.status,
                    candidate.created_at.isoformat(),
                ),
            )
            self._conn.commit()
        return candidate

    def list_candidates(self, status: CandidateStatus | None = None) -> list[ProfileCandidate]:
        clause, params = self._owner()
        q = "SELECT * FROM profile_candidates"
        filters, args = [], list(params)
        if clause:
            filters.append(clause)
        if status:
            filters.append("status = ?")
            args.append(status)
        if filters:
            q += " WHERE " + " AND ".join(filters)
        q += " ORDER BY created_at ASC"
        with self._lock:
            rows = self._conn.execute(q, args).fetchall()
        return [_row_to_candidate(r) for r in rows]

    def reject(self, candidate_ids: list[str]) -> int:
        """Mark candidates rejected. Rejected candidates are never published."""
        clause, params = self._owner()
        with self._lock:
            cur = self._conn.executemany(
                "UPDATE profile_candidates SET status = 'rejected' "
                f"WHERE candidate_id = ? AND status = 'proposed'{(' AND ' + clause) if clause else ''}",
                [(cid, *params) for cid in candidate_ids],
            )
            self._conn.commit()
            return cur.rowcount

    # -- publish (the ONLY version write path) -----------------------------

    def publish(
        self,
        candidate_ids: list[str],
        *,
        approved_by: str = "user",
        source_summary: str = "",
    ) -> PersonalityProfile:
        """Apply proposed candidates as a NEW immutable profile version.

        Raises ValueError if any candidate is missing, not proposed, or
        belongs to another user. Published candidates flip to 'published'.
        """
        clause, params = self._owner()
        with self._lock:
            cands: list[ProfileCandidate] = []
            for cid in candidate_ids:
                q = "SELECT * FROM profile_candidates WHERE candidate_id = ?"
                args: list[Any] = [cid]
                if clause:
                    q += f" AND {clause}"
                    args.extend(params)
                row = self._conn.execute(q, args).fetchone()
                if row is None:
                    raise ValueError(f"candidate {cid!r} not found")
                cand = _row_to_candidate(row)
                if cand.status != "proposed":
                    raise ValueError(f"candidate {cid!r} is {cand.status}, not proposed")
                cands.append(cand)

            current = self._latest_locked()
            if current is None:
                base: dict[str, Any] = PersonalityProfile(
                    profile_id=f"pp_{uuid.uuid4().hex[:12]}",
                    user_id=self.user_id or "",
                    version=1,
                    strands={k: StrandProfile() for k in strand_keys()},
                    voice=VoiceProfile(),
                ).model_dump(mode="json")
                new_version = 1
                supersedes = None
                profile_id = base["profile_id"]
            else:
                base = json.loads(current.model_dump_json())
                new_version = current.version + 1
                supersedes = current.version
                profile_id = current.profile_id

            for cand in cands:
                base = _apply_ops(base, cand)

            profile = PersonalityProfile(
                **{
                    **base,
                    "version": new_version,
                    "supersedes": supersedes,
                    "created_at": datetime.now(timezone.utc),
                    "source_summary": source_summary,
                    "approved_by": approved_by,
                }
            )
            row = _profile_to_row(profile)
            self._conn.execute(
                "INSERT INTO profile_versions "
                "(profile_id, user_id, version, supersedes, created_at,"
                " source_summary, approved_by, profile_json)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    row["profile_id"],
                    row["user_id"],
                    row["version"],
                    row["supersedes"],
                    row["created_at"],
                    row["source_summary"],
                    row["approved_by"],
                    row["profile_json"],
                ),
            )
            self._conn.executemany(
                "UPDATE profile_candidates SET status = 'published' WHERE candidate_id = ?",
                [(c.candidate_id,) for c in cands],
            )
            self._conn.commit()
            return profile

    # -- reads --------------------------------------------------------------

    def _latest_locked(self) -> PersonalityProfile | None:
        clause, params = self._owner()
        q = "SELECT * FROM profile_versions"
        if clause:
            q += f" WHERE {clause}"
        q += " ORDER BY version DESC LIMIT 1"
        row = self._conn.execute(q, params).fetchone()
        return _row_to_profile(row) if row else None

    def get_current(self) -> PersonalityProfile | None:
        """Latest published version, or None if the user never published."""
        with self._lock:
            return self._latest_locked()

    def get_version(self, version: int) -> PersonalityProfile | None:
        clause, params = self._owner()
        q = "SELECT * FROM profile_versions WHERE version = ?"
        args: list[Any] = [version]
        if clause:
            q += f" AND {clause}"
            args.extend(params)
        with self._lock:
            row = self._conn.execute(q, args).fetchone()
        return _row_to_profile(row) if row else None

    def list_versions(self) -> list[dict[str, Any]]:
        """Version metadata (no full payloads) for the review UI."""
        clause, params = self._owner()
        q = (
            "SELECT version, supersedes, created_at, source_summary, approved_by"
            " FROM profile_versions"
        )
        if clause:
            q += f" WHERE {clause}"
        q += " ORDER BY version ASC"
        with self._lock:
            rows = self._conn.execute(q, params).fetchall()
        return [dict(r) for r in rows]

    def version_count(self) -> int:
        clause, params = self._owner()
        q = "SELECT COUNT(*) AS n FROM profile_versions"
        if clause:
            q += f" WHERE {clause}"
        with self._lock:
            return int(self._conn.execute(q, params).fetchone()["n"])

    # -- seat weights (Phase 4: per-strand user-side blend weight) ----------

    def _weight_owner(self) -> str:
        """Owner key for the seat_weights table ('' = unscoped single-user)."""
        return self.user_id or ""

    def get_weight_overrides(self) -> dict[str, float | None]:
        """Manual per-strand weight overrides. Missing key = auto (None)."""
        owner = self._weight_owner()
        with self._lock:
            rows = self._conn.execute(
                "SELECT strand_key, weight FROM seat_weights WHERE user_id = ?",
                (owner,),
            ).fetchall()
        return {r["strand_key"]: (None if r["weight"] is None else float(r["weight"])) for r in rows}

    def set_weight_overrides(self, mapping: dict[str, float | None]) -> dict[str, float | None]:
        """Set per-strand weight overrides. None clears back to auto.

        Validates strand keys against the 7 canonical strands and weights
        against [0.0, 1.0]. Returns the full override map afterwards.
        """
        from local_ai.strands import strand_keys

        valid = set(strand_keys())
        owner = self._weight_owner()
        with self._lock:
            for key, weight in mapping.items():
                if key not in valid:
                    raise ValueError(f"unknown strand_key: {key!r} (expected one of {sorted(valid)})")
                if weight is None:
                    self._conn.execute(
                        "DELETE FROM seat_weights WHERE user_id = ? AND strand_key = ?",
                        (owner, key),
                    )
                else:
                    w = float(weight)
                    if not (0.0 <= w <= 1.0):
                        raise ValueError(f"weight for {key!r} must be in [0.0, 1.0]; got {weight!r}")
                    self._conn.execute(
                        "INSERT INTO seat_weights (user_id, strand_key, weight, updated_at)"
                        " VALUES (?, ?, ?, ?)"
                        " ON CONFLICT(user_id, strand_key) DO UPDATE SET weight = excluded.weight,"
                        " updated_at = excluded.updated_at",
                        (owner, key, w, _iso_now()),
                    )
            self._conn.commit()
        return self.get_weight_overrides()

    # -- council personality mode (user-chosen seat version) -----------------

    _COUNCIL_MODE_KEY = "council_mode"
    _COUNCIL_MODES = ("base", "mirror", "blend")

    def get_council_mode(self) -> str:
        """The user's default council personality mode. System default: blend."""
        owner = self._weight_owner()
        with self._lock:
            row = self._conn.execute(
                "SELECT value FROM personality_settings WHERE user_id = ? AND key = ?",
                (owner, self._COUNCIL_MODE_KEY),
            ).fetchone()
        v = (row["value"] if row else "").strip().lower()
        return v if v in self._COUNCIL_MODES else "blend"

    def set_council_mode(self, mode: str) -> str:
        """Set the user's default council personality mode. Validates input."""
        v = (mode or "").strip().lower()
        if v not in self._COUNCIL_MODES:
            raise ValueError(
                f"unknown council mode {mode!r} (expected one of {list(self._COUNCIL_MODES)})"
            )
        owner = self._weight_owner()
        with self._lock:
            self._conn.execute(
                "INSERT INTO personality_settings (user_id, key, value, updated_at)"
                " VALUES (?, ?, ?, ?)"
                " ON CONFLICT(user_id, key) DO UPDATE SET value = excluded.value,"
                " updated_at = excluded.updated_at",
                (owner, self._COUNCIL_MODE_KEY, v, _iso_now()),
            )
            self._conn.commit()
        return v

    # -- council archetype custom names (naming unlock milestones) ----------

    _ARCHETYPE_NAME_PREFIX = "archetype_name_"
    _ARCHETYPE_NAME_MAX_LEN = 60

    def _archetype_name_key(self, archetype_id: str) -> str:
        from local_ai.council.archetypes import get_archetype

        arch = get_archetype(archetype_id)
        if arch is None:
            raise ValueError(f"unknown archetype {archetype_id!r}")
        return self._ARCHETYPE_NAME_PREFIX + arch.id

    def get_archetype_name(self, archetype_id: str) -> str | None:
        """The user's custom display name for a council archetype seat.

        Returns None when the seat still uses its stock name. Raises
        ValueError for unknown archetype ids.
        """
        key = self._archetype_name_key(archetype_id)
        owner = self._weight_owner()
        with self._lock:
            row = self._conn.execute(
                "SELECT value FROM personality_settings WHERE user_id = ? AND key = ?",
                (owner, key),
            ).fetchone()
        v = (row["value"] if row else "").strip()
        return v or None

    def set_archetype_name(self, archetype_id: str, name: str) -> str:
        """Set a custom display name for a council archetype seat.

        Validates the archetype id and the name (non-empty, max 60 chars).
        Returns the stored name. Unlock gating happens at the API layer.
        """
        key = self._archetype_name_key(archetype_id)
        v = (name or "").strip()
        if not v:
            raise ValueError("display name is empty")
        if len(v) > self._ARCHETYPE_NAME_MAX_LEN:
            raise ValueError(
                f"display name is {len(v)} chars (max {self._ARCHETYPE_NAME_MAX_LEN})"
            )
        owner = self._weight_owner()
        with self._lock:
            self._conn.execute(
                "INSERT INTO personality_settings (user_id, key, value, updated_at)"
                " VALUES (?, ?, ?, ?)"
                " ON CONFLICT(user_id, key) DO UPDATE SET value = excluded.value,"
                " updated_at = excluded.updated_at",
                (owner, key, v, _iso_now()),
            )
            self._conn.commit()
        return v

    # -- council archetype avatars (seat avatar unlocks) -------------------

    _ARCHETYPE_AVATAR_PREFIX = "archetype_avatar_"
    _ARCHETYPE_AVATAR_MAX_LEN = 2048

    def _archetype_avatar_key(self, archetype_id: str) -> str:
        from local_ai.council.archetypes import get_archetype

        arch = get_archetype(archetype_id)
        if arch is None:
            raise ValueError(f"unknown archetype {archetype_id!r}")
        return self._ARCHETYPE_AVATAR_PREFIX + arch.id

    def get_archetype_avatar(self, archetype_id: str) -> str | None:
        """The user's custom avatar URL for a council archetype seat.

        Returns None when the seat still uses the default ??? placeholder.
        Raises ValueError for unknown archetype ids.
        """
        key = self._archetype_avatar_key(archetype_id)
        owner = self._weight_owner()
        with self._lock:
            row = self._conn.execute(
                "SELECT value FROM personality_settings WHERE user_id = ? AND key = ?",
                (owner, key),
            ).fetchone()
        v = (row["value"] if row else "").strip()
        return v or None

    def set_archetype_avatar(self, archetype_id: str, avatar_url: str) -> str:
        """Set a custom avatar URL for a council archetype seat.

        Validates the archetype id and the URL (non-empty, max 2048 chars,
        must look like a URL or absolute path). Returns the stored URL.
        Unlock gating happens at the API layer.
        """
        key = self._archetype_avatar_key(archetype_id)
        v = (avatar_url or "").strip()
        if not v:
            raise ValueError("avatar URL is empty")
        if len(v) > self._ARCHETYPE_AVATAR_MAX_LEN:
            raise ValueError(
                f"avatar URL is {len(v)} chars (max {self._ARCHETYPE_AVATAR_MAX_LEN})"
            )
        if not (
            v.startswith(("http://", "https://", "data:image/", "/"))
            or v.startswith("blob:")
        ):
            raise ValueError("avatar URL must be an http(s), data:, blob:, or /path URL")
        owner = self._weight_owner()
        with self._lock:
            self._conn.execute(
                "INSERT INTO personality_settings (user_id, key, value, updated_at)"
                " VALUES (?, ?, ?, ?)"
                " ON CONFLICT(user_id, key) DO UPDATE SET value = excluded.value,"
                " updated_at = excluded.updated_at",
                (owner, key, v, _iso_now()),
            )
            self._conn.commit()
        return v

    def clear_archetype_avatar(self, archetype_id: str) -> None:
        """Remove a custom avatar, restoring the ??? placeholder."""
        key = self._archetype_avatar_key(archetype_id)
        owner = self._weight_owner()
        with self._lock:
            self._conn.execute(
                "DELETE FROM personality_settings WHERE user_id = ? AND key = ?",
                (owner, key),
            )
            self._conn.commit()

    # -- profile snapshots (Phase 5: temporal archives / eras) --------------
    # Insert-only: there is deliberately NO update or delete method for
    # snapshots. A snapshot is a named, immutable archive of one published
    # profile version — the addressable unit era rental will one day serve.

    def _snapshot_owner(self) -> str:
        return self.user_id or ""

    @staticmethod
    def _row_to_snapshot(row: sqlite3.Row) -> ProfileSnapshot:
        return ProfileSnapshot(
            snapshot_id=row["snapshot_id"],
            user_id=row["user_id"],
            profile_id=row["profile_id"],
            version=row["version"],
            trigger=row["trigger"],
            era_name=row["era_name"],
            auto_label=row["auto_label"],
            note=row["note"],
            created_at=datetime.fromisoformat(row["created_at"]),
            profile_json=row["profile_json"],
        )

    def create_snapshot(
        self,
        *,
        trigger: str,
        era_name: str | None = None,
        note: str = "",
    ) -> ProfileSnapshot:
        """Archive the CURRENT published profile version as an immutable snapshot.

        Always creates a new row (use `ensure_snapshot` for the idempotent
        auto-triggers). Raises ValueError if there is no published profile
        yet, on an unknown trigger, or on a duplicate era_name for this user.
        """
        if trigger not in SNAPSHOT_TRIGGERS:
            raise ValueError(
                f"unknown snapshot trigger {trigger!r} (expected one of {list(SNAPSHOT_TRIGGERS)})"
            )
        era = (era_name or "").strip() or None
        if era is not None and len(era) > 120:
            raise ValueError("era_name must be 120 characters or fewer")
        with self._lock:
            current = self._latest_locked()
            if current is None:
                raise ValueError("no published profile version to snapshot yet")
            created = datetime.now(timezone.utc)
            snap = ProfileSnapshot(
                snapshot_id=f"ps_{uuid.uuid4().hex[:12]}",
                user_id=self._snapshot_owner(),
                profile_id=current.profile_id,
                version=current.version,
                trigger=trigger,  # type: ignore[arg-type]
                era_name=era,
                auto_label=snapshot_auto_label(current.version, trigger, created),
                note=note or "",
                created_at=created,
                profile_json=current.model_dump_json(),
            )
            try:
                self._conn.execute(
                    "INSERT INTO profile_snapshots "
                    "(snapshot_id, user_id, profile_id, version, trigger, era_name,"
                    " auto_label, note, created_at, profile_json)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        snap.snapshot_id,
                        snap.user_id,
                        snap.profile_id,
                        snap.version,
                        snap.trigger,
                        snap.era_name,
                        snap.auto_label,
                        snap.note,
                        snap.created_at.isoformat(),
                        snap.profile_json,
                    ),
                )
                self._conn.commit()
            except sqlite3.IntegrityError:
                raise ValueError(f"era name {era!r} is already used for this user")
            return snap

    def ensure_snapshot(
        self, trigger: str, *, era_name: str | None = None, note: str = ""
    ) -> tuple[ProfileSnapshot, bool]:
        """Idempotent snapshot for the automatic triggers (volume / annual).

        If a snapshot with this trigger already archives the current
        profile version, returns it with created=False instead of
        duplicating. Manual snapshots always go through create_snapshot.
        """
        if trigger not in (SNAPSHOT_TRIGGER_VOLUME, SNAPSHOT_TRIGGER_ANNUAL):
            raise ValueError(
                f"ensure_snapshot is for auto triggers; got {trigger!r} "
                "(use create_snapshot for manual snapshots)"
            )
        with self._lock:
            current = self._latest_locked()
            owner = self._snapshot_owner()
            if current is not None:
                row = self._conn.execute(
                    "SELECT * FROM profile_snapshots WHERE user_id = ? AND trigger = ?"
                    " AND version = ? ORDER BY created_at DESC LIMIT 1",
                    (owner, trigger, current.version),
                ).fetchone()
                if row is not None:
                    return self._row_to_snapshot(row), False
        snap = self.create_snapshot(trigger=trigger, era_name=era_name, note=note)
        return snap, True

    def list_snapshots(self) -> list[dict[str, Any]]:
        """Snapshot metadata (no full payloads), newest last."""
        owner = self._snapshot_owner()
        with self._lock:
            rows = self._conn.execute(
                "SELECT snapshot_id, profile_id, version, trigger, era_name,"
                " auto_label, note, created_at FROM profile_snapshots"
                " WHERE user_id = ? ORDER BY created_at ASC",
                (owner,),
            ).fetchall()
        return [dict(r) for r in rows]

    def get_snapshot(self, snapshot_id: str) -> ProfileSnapshot | None:
        """Fetch a snapshot by id, or None."""
        owner = self._snapshot_owner()
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM profile_snapshots WHERE user_id = ? AND snapshot_id = ?",
                (owner, snapshot_id),
            ).fetchone()
        return self._row_to_snapshot(row) if row is not None else None

    def get_snapshot_by_era(self, era_name: str) -> ProfileSnapshot | None:
        """Fetch a snapshot by its user-given era name, or None."""
        era = (era_name or "").strip()
        if not era:
            return None
        owner = self._snapshot_owner()
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM profile_snapshots WHERE user_id = ? AND era_name = ?",
                (owner, era),
            ).fetchone()
        return self._row_to_snapshot(row) if row is not None else None

    def _last_snapshot_locked(self, trigger: str | None = None) -> dict[str, Any] | None:
        owner = self._snapshot_owner()
        q = "SELECT * FROM profile_snapshots WHERE user_id = ?"
        args: list[Any] = [owner]
        if trigger:
            q += " AND trigger = ?"
            args.append(trigger)
        q += " ORDER BY created_at DESC LIMIT 1"
        row = self._conn.execute(q, args).fetchone()
        return dict(row) if row is not None else None

    # -- snapshot triggers -------------------------------------------------

    def check_volume_trigger(self) -> bool:
        """True when training volume since the last volume snapshot is due
        for archiving: >= VOLUME_TRIGGER_VERSIONS newly published profile
        versions. A scheduler calls this via run_temporal_maintenance()."""
        with self._lock:
            last = self._last_snapshot_locked(SNAPSHOT_TRIGGER_VOLUME)
            q = "SELECT COUNT(*) AS n FROM profile_versions WHERE user_id = ?"
            args: list[Any] = [self._snapshot_owner()]
            if last is not None:
                q += " AND created_at > ?"
                args.append(last["created_at"])
            n = int(self._conn.execute(q, args).fetchone()["n"])
        return n >= VOLUME_TRIGGER_VERSIONS

    def annual_snapshot_due(self) -> bool:
        """True when no annual snapshot exists within ANNUAL_SNAPSHOT_DAYS.

        The annual policy: one snapshot per year, marking the year's era
        boundary. A scheduler calls this via run_temporal_maintenance().
        """
        with self._lock:
            last = self._last_snapshot_locked(SNAPSHOT_TRIGGER_ANNUAL)
        if last is None:
            return True
        last_at = datetime.fromisoformat(last["created_at"])
        age_days = (datetime.now(timezone.utc) - last_at).total_seconds() / 86400.0
        return age_days >= ANNUAL_SNAPSHOT_DAYS

    # -- DEC-3 erasure / takeout primitives --------------------------------
    # Store-side primitives only: the Scope S erasure operation (a
    # later generation) composes these exactly as it composes the
    # development store's. Every primitive is keyed strictly by the
    # explicit ``user_id`` argument — never by the store's own scoping
    # — and touches only the DEC-3 classified tables
    # (``PERSONALITY_ERASURE_TABLES``). Foundational character
    # definitions live outside this database (code constants) and no
    # primitive here can reach them.

    def erasure_census(self, user_id: str) -> dict[str, Any]:
        """Census of one visitor's personality material, for the
        erasure operation's classification and recounts (and the
        takeout symmetry check): per-table row counts, content-bearing
        counts, row ids, and the DEC-3 class of each table, over
        ``PERSONALITY_ERASURE_TABLES``.

        Every covered row is content-bearing by standing — the erase
        primitive deletes covered rows outright (DEC-3: immutability
        governs ordinary development, not permanent retention) — so
        ``content`` equals ``tables`` and ``actionable`` is the total
        number of rows the erase primitive still has work on: a fully
        executed erasure recounts actionable == 0. READ-ONLY.
        """
        tables: dict[str, int] = {}
        content: dict[str, int] = {}
        ids: dict[str, list[str]] = {}
        classes: dict[str, str] = {}
        with self._lock:
            for table in PERSONALITY_ERASURE_TABLES:
                key = PERSONALITY_USER_KEY_COLUMNS[table]
                rid = _PERSONALITY_ROW_ID_EXPRESSIONS[table]
                rows = self._conn.execute(
                    f"SELECT {rid} AS rid FROM {table} "
                    f"WHERE {key} = ? ORDER BY rid",
                    (user_id,),
                ).fetchall()
                tables[table] = len(rows)
                content[table] = len(rows)
                ids[table] = [str(r["rid"]) for r in rows]
                classes[table] = PERSONALITY_TABLE_CLASSIFICATION[table]
        return {
            "tables": tables,
            "content": content,
            "ids": ids,
            "classes": classes,
            "actionable": sum(tables.values()),
        }

    def erasure_recount(self, user_id: str) -> dict[str, int]:
        """Independent recount of everything the erase covers: the
        visitor's row count in every DEC-3 covered table, plus a
        ``total``. Used by the wired flow's verification step: the
        store is verified erased for this visitor when the recount is
        zero in every covered table. READ-ONLY."""
        counts: dict[str, int] = {}
        with self._lock:
            for table in PERSONALITY_ERASURE_TABLES:
                key = PERSONALITY_USER_KEY_COLUMNS[table]
                counts[table] = int(
                    self._conn.execute(
                        f"SELECT COUNT(*) FROM {table} WHERE {key} = ?",
                        (user_id,),
                    ).fetchone()[0]
                )
        counts["total"] = sum(counts.values())
        return counts

    def erase_user_material(self, user_id: str) -> dict[str, int]:
        """Erase one visitor's personality material under DEC-3.

        Deletes the visitor's rows outright in every covered table —
        profile versions and snapshots included: their immutability
        governs ordinary development, not permanent retention, so
        erasure never leaves a content-bearing (or blanked-content)
        tombstone row behind. ``seat_weights`` rows erase under their
        own relational-development class disposition (the store's
        user-side rule — see the classification comment above) and are
        counted under their own table name in the returned dict.

        Scoped strictly by ``user_id``: another visitor's rows are
        never touched, and no foundational character definition can be
        reached — those live in code constants outside this database,
        and this method issues DELETEs only against the classified
        tables. Returns per-table deleted counts.

        The closing commit routes through the store's boundary state:
        under the Scope S flow's caller-owned boundary the commit is
        suppressed into the flow's transaction; outside it, it commits
        exactly as the store's other writes do.
        """
        counts: dict[str, int] = {}
        with self._lock:
            for table in PERSONALITY_ERASURE_TABLES:
                key = PERSONALITY_USER_KEY_COLUMNS[table]
                cur = self._conn.execute(
                    f"DELETE FROM {table} WHERE {key} = ?", (user_id,)
                )
                counts[table] = cur.rowcount
            self.boundary_state.commit(self._conn)
        return counts

    def vacuum(self) -> None:
        """File hygiene after erasure (the flow's VACUUM step,
        mirroring the narrative and development stores)."""
        with self._lock:
            self._conn.execute("VACUUM")

    # -- takeout export ------------------------------------------------------

    def export_user_material(
        self, user_id: str
    ) -> dict[str, list[dict[str, Any]]]:
        """Every record family this store holds for one visitor, in
        the store's own shaped form (the takeout section's source):
        profile versions and snapshots with their ``profile_json``
        payload parsed as ``profile``, candidates with ``ops_json``
        parsed as ``ops``, weights and settings as stored. Scoped to
        ``user_id`` by each table's user-key column; another visitor's
        rows are never read. Families follow
        ``PERSONALITY_ERASURE_TABLES`` order, so the export's coverage
        and the erasure enumeration are the same list by construction
        — relational-development rows (seat_weights) included under
        their own family name.
        """
        out: dict[str, list[dict[str, Any]]] = {}
        with self._lock:
            for table in PERSONALITY_ERASURE_TABLES:
                key = PERSONALITY_USER_KEY_COLUMNS[table]
                rows = self._conn.execute(
                    f"SELECT * FROM {table} WHERE {key} = ? ORDER BY rowid",
                    (user_id,),
                ).fetchall()
                out[table] = [self._export_row(table, r) for r in rows]
        return out

    @staticmethod
    def _export_row(table: str, row: sqlite3.Row) -> dict[str, Any]:
        out = dict(row)
        if table in ("profile_versions", "profile_snapshots"):
            out["profile"] = _json_loads(out.pop("profile_json"), {})
        elif table == "profile_candidates":
            out["ops"] = _json_loads(out.pop("ops_json"), [])
        return out

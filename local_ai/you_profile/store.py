"""Durable store for per-seat "You" profiles — one row per (user, archetype).

SQLite, following the PersonalityStore conventions (one shared DB file,
rows owner-scoped by user_id, thread-locked connection).

What belongs here (and ONLY here):
  - personal_name — the private name the user co-gave their inner echo of
    this seat in the keystone-4 recognition conversation. It exists nowhere
    else in the system. (Distinct from the seat rename in naming.py: that
    renames the *character*; this names the *user's own part*.)
  - avatar_ref — a reference (asset id / URL) for the echo's avatar.
  - current_snapshot_id — a POINTER into the PersonalityStore's snapshot
    table: which archived era this seat's echo currently anchors to. The
    snapshot payload itself stays in the PersonalityStore.

What NEVER belongs here: depth scores, training signals, persona payloads,
snapshot payloads, conversation state (thread_state). Those have ground-truth
stores; duplicating them here would create a parallel model that drifts.

Erasure: this store joins the Scope S manifest under generation
delete:execute/1.10 (founder's consolidated erasure determinations
2026-12-10 §I). The personal_name held here exists nowhere else in
the system, and the store's snapshot pointer keys into the
personality store — an erasure that deleted the personality record
and left these rows standing would leave the most identifying
single field in the system behind, pointing at a snapshot that no
longer exists. The classification and primitives below close that.
"""

from __future__ import annotations

import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from local_ai.identity.boundary import BoundaryState

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = REPO_ROOT / "data" / "you_profiles"
DEFAULT_DB_PATH = DATA_DIR / "you_profiles.db"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS you_profiles (
    user_id TEXT NOT NULL,
    archetype_id TEXT NOT NULL,
    personal_name TEXT,
    avatar_ref TEXT,
    current_snapshot_id TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (user_id, archetype_id)
);
"""

#: Fields the upsert may touch. Everything else about a seat's echo is
#: derived from its ground-truth store at read time.
_WRITABLE_FIELDS = ("personal_name", "avatar_ref", "current_snapshot_id")

#: Erasure classification (founder's consolidated erasure
#: determinations 2026-12-10 §I — this store joins the Scope S
#: manifest under generation delete:execute/1.10): every table
#: in this store's schema, classified for selective erasure
#: through the generation-manifest mechanism. The store's one
#: table is ERASE — every row is keyed to one user (``user_id``)
#: and holds that user's per-seat echo identity record: the
#: private name the user co-gave the echo (which exists nowhere
#: else), its avatar reference, and its pointer into the
#: personality store's snapshots. The rows erase WITH the
#: account, in the same Scope S act whose personality step
#: erases the snapshots the pointer names — neither the name
#: nor a dangling pointer survives. No row class in this store
#: is jointly held or a third party's.
YOU_PROFILE_ERASURE_USER_TABLES: tuple[str, ...] = ("you_profiles",)

#: Tables retained as global (non-user) material, with the reason
#: recorded per table. NONE in this store: the one schema table
#: is per-user identity material, so the retained-global set is
#: empty by classification, not by omission. The governance test
#: (tests/test_erasure_generation_1_10.py) fails on any schema
#: table named in neither this mapping nor
#: ``YOU_PROFILE_ERASURE_USER_TABLES``.
YOU_PROFILE_ERASURE_RETAINED_GLOBAL_TABLES: dict[str, str] = {}

#: The user-key column per ERASE table — one mapping for the
#: census, the erase primitive, the recount and the takeout
#: export alike, so the four can never drift apart.
YOU_PROFILE_USER_KEY_COLUMNS: dict[str, str] = {
    table: "user_id" for table in YOU_PROFILE_ERASURE_USER_TABLES
}

#: Max length for the echo's personal name (mirrors naming.MAX_DISPLAY_NAME_LEN).
MAX_PERSONAL_NAME_LEN = 60
#: Max length for an avatar reference (asset id or URL).
MAX_AVATAR_REF_LEN = 2000


def _iso_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class _Unset:
    """Sentinel for "field not provided" (distinct from an explicit None)."""


UNSET = _Unset()


class YouProfileStore:
    """Owner-scoped durable store for per-seat echo identity records."""

    def __init__(self, db_path: Path | str | None = None) -> None:
        self.db_path = Path(db_path) if db_path else DEFAULT_DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        #: Boundary participation for the Scope S erasure flow:
        #: the flow stands a caller-owned boundary on this state
        #: for the erasure step; with no boundary standing, the
        #: state's commit passes through untouched (mirrors the
        #: chalk and docgen stores).
        self.boundary_state = BoundaryState("you_profile")
        with self._lock:
            self._conn.executescript(_SCHEMA)
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def get(self, user_id: str, archetype_id: str) -> dict[str, Any] | None:
        """The echo identity record for (user, seat), or None if never set."""
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM you_profiles WHERE user_id = ? AND archetype_id = ?",
                (user_id, archetype_id),
            ).fetchone()
        return dict(row) if row is not None else None

    def list_for_user(self, user_id: str) -> list[dict[str, Any]]:
        """All echo identity records for a user, ordered by archetype id."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM you_profiles WHERE user_id = ? ORDER BY archetype_id",
                (user_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    def upsert(
        self,
        user_id: str,
        archetype_id: str,
        *,
        personal_name: Any = UNSET,
        avatar_ref: Any = UNSET,
        current_snapshot_id: Any = UNSET,
    ) -> dict[str, Any]:
        """Create or partially update the echo record. Idempotent.

        Only fields explicitly passed are touched; passing None clears a
        field. Returns the full record after the write.
        """
        if not isinstance(user_id, str) or not user_id.strip():
            raise ValueError("user_id must be a non-empty string")
        provided: dict[str, Any] = {}
        for name, value in (
            ("personal_name", personal_name),
            ("avatar_ref", avatar_ref),
            ("current_snapshot_id", current_snapshot_id),
        ):
            if value is not UNSET:
                provided[name] = value
        _validate(provided)

        now = _iso_now()
        with self._lock:
            existing = self._conn.execute(
                "SELECT * FROM you_profiles WHERE user_id = ? AND archetype_id = ?",
                (user_id, archetype_id),
            ).fetchone()
            if existing is None:
                row = {
                    "user_id": user_id,
                    "archetype_id": archetype_id,
                    "personal_name": None,
                    "avatar_ref": None,
                    "current_snapshot_id": None,
                    "created_at": now,
                    "updated_at": now,
                }
                row.update(provided)
                self._conn.execute(
                    "INSERT INTO you_profiles"
                    " (user_id, archetype_id, personal_name, avatar_ref,"
                    "  current_snapshot_id, created_at, updated_at)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (
                        row["user_id"],
                        row["archetype_id"],
                        row["personal_name"],
                        row["avatar_ref"],
                        row["current_snapshot_id"],
                        row["created_at"],
                        row["updated_at"],
                    ),
                )
            else:
                row = dict(existing)
                row.update(provided)
                row["updated_at"] = now
                assignments = ", ".join(f"{k} = ?" for k in provided)
                if assignments:
                    self._conn.execute(
                        f"UPDATE you_profiles SET {assignments}, updated_at = ?"
                        " WHERE user_id = ? AND archetype_id = ?",
                        (*provided.values(), now, user_id, archetype_id),
                    )
            self._conn.commit()
        return row

    # -- takeout export -------------------------------------------------------

    def export_user_material(
        self, user_id: str
    ) -> dict[str, list[dict[str, Any]]]:
        """Every echo identity record this store holds for one
        user, in the store's own shaped form (a takeout section's
        source, mirroring ``DevelopmentStore.export_user_material``):
        the private per-seat echo names, avatar refs, and snapshot
        pointers — exactly the rows ``list_for_user`` serves.
        Scoped to ``user_id``; another user's rows are never read.
        An export never creates a database: when no database file
        exists the stable empty shape is returned without touching
        SQLite.
        """
        out: dict[str, list[dict[str, Any]]] = {"you_profiles": []}
        if not self.db_path.exists():
            return out
        out["you_profiles"] = self.list_for_user(user_id)
        return out

    def delete(self, user_id: str, archetype_id: str) -> bool:
        """Remove the echo record entirely. Returns True if one existed."""
        with self._lock:
            cur = self._conn.execute(
                "DELETE FROM you_profiles WHERE user_id = ? AND archetype_id = ?",
                (user_id, archetype_id),
            )
            self._conn.commit()
            return cur.rowcount > 0

    # -- Scope S erasure primitives (generation delete:execute/1.10) --
    #
    # Store-side primitives only (founder's consolidated erasure
    # determinations 2026-12-10 §I): the generation-manifest
    # integration calls these; this store does not join any
    # standing generation here. Every primitive is scoped to
    # exactly one user; another user's rows are never read for
    # the census and never touched by erase. The census counts
    # rows only — it never reads a personal name.

    def erasure_census(self, user_id: str) -> dict[str, Any]:
        """Census of one user's material over
        ``YOU_PROFILE_ERASURE_USER_TABLES`` (mirrors the chalk
        store's census shape): per-table row counts,
        content-bearing counts, and row ids (SQLite rowids, as
        strings). Every table here is deleted outright on
        erasure — there are no tombstone tables in this store —
        so content == tables for every table and ``actionable``
        is the total row count. READ-ONLY: counts and rowids
        only; no name, avatar reference, or snapshot pointer is
        read."""
        tables: dict[str, int] = {}
        content: dict[str, int] = {}
        ids: dict[str, list[str]] = {}
        with self._lock:
            for table in YOU_PROFILE_ERASURE_USER_TABLES:
                key = YOU_PROFILE_USER_KEY_COLUMNS[table]
                rows = self._conn.execute(
                    f"SELECT rowid AS rid FROM {table} WHERE {key} = ? "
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
        store (founder's determinations 2026-12-10 §I): every
        table in ``YOU_PROFILE_ERASURE_USER_TABLES`` — the
        private echo names, avatar references, and snapshot
        pointers, gone with the account and with the personality
        snapshots the pointers name. Outright deletion — no
        tombstones in this store. Returns per-table deleted
        counts. The closing commit routes through the store's
        boundary state, so under a caller-owned erasure boundary
        the commit is suppressed into the flow's transaction;
        outside it, it commits exactly as the store's other
        writes do."""
        counts: dict[str, int] = {}
        with self._lock:
            for table in YOU_PROFILE_ERASURE_USER_TABLES:
                key = YOU_PROFILE_USER_KEY_COLUMNS[table]
                cur = self._conn.execute(
                    f"DELETE FROM {table} WHERE {key} = ?", (user_id,)
                )
                counts[table] = cur.rowcount or 0
            self.boundary_state.commit(self._conn)
        return counts

    def erasure_recount(self, user_id: str) -> dict[str, int]:
        """Independent recount of everything the erase covers
        (mirrors the chalk store's recount shape): per-table
        counts over ``YOU_PROFILE_ERASURE_USER_TABLES`` plus
        ``total``. A fully executed erase recounts zero
        everywhere."""
        counts: dict[str, int] = {}
        with self._lock:
            for table in YOU_PROFILE_ERASURE_USER_TABLES:
                key = YOU_PROFILE_USER_KEY_COLUMNS[table]
                counts[table] = int(
                    self._conn.execute(
                        f"SELECT COUNT(*) AS n FROM {table} WHERE {key} = ?",
                        (user_id,),
                    ).fetchone()["n"]
                )
        counts["total"] = sum(counts.values())
        return counts

    def vacuum(self) -> None:
        """File hygiene after erasure (mirrors the chalk and
        docgen stores): reclaimed pages stop carrying deleted
        bytes in THIS file."""
        with self._lock:
            self.boundary_state.commit(self._conn)
            self._conn.execute("VACUUM")


def _validate(provided: dict[str, Any]) -> None:
    name = provided.get("personal_name")
    if name is not None:
        if not isinstance(name, str):
            raise ValueError("personal_name must be a string")
        if len(name.strip()) > MAX_PERSONAL_NAME_LEN:
            raise ValueError(
                f"personal_name must be {MAX_PERSONAL_NAME_LEN} characters or fewer"
            )
    avatar_ref = provided.get("avatar_ref")
    if avatar_ref is not None:
        if not isinstance(avatar_ref, str):
            raise ValueError("avatar_ref must be a string")
        if len(avatar_ref) > MAX_AVATAR_REF_LEN:
            raise ValueError(
                f"avatar_ref must be {MAX_AVATAR_REF_LEN} characters or fewer"
            )
    snapshot_id = provided.get("current_snapshot_id")
    if snapshot_id is not None and not isinstance(snapshot_id, str):
        raise ValueError("current_snapshot_id must be a string")

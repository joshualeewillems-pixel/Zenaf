"""Follow-through persistence: nudges, commitments, growth states, engine events.

Own SQLite database (``data/followthrough/followthrough.db``), following the
provenance-store pattern. Growth states live here rather than in the VE tables
on purpose: the legacy VE surface is large and slated for trimming, and growth
is follow-through's progression language — keeping it here keeps VE untouched.

Erasure: this store is enumerated by the Scope S erasure operation
under generation delete:execute/1.7, by DEC-2's derivative clause
(founder ruling 2026-12-07: erasure must not silently leave erased
personal intelligence active through surviving derivatives).
Commitments carry the visitor's verbatim words (``source_quote``)
and nudges, growth states and engine events are derived from the
visitor's own record, so the whole store erases WITH the
conversation material it derives from, under the same Scope S act.
The store-side primitives live below
(``FOLLOWTHROUGH_ERASURE_USER_TABLES`` / ``erasure_census`` /
``erase_user_material`` / ``erasure_recount``).
"""

from __future__ import annotations

import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from local_ai.identity.boundary import BoundaryState

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = REPO_ROOT / "data" / "followthrough"
DEFAULT_DB_PATH = DATA_DIR / "followthrough.db"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS followthrough_nudges (
  id TEXT PRIMARY KEY,
  user_id TEXT NOT NULL,
  kind TEXT NOT NULL,
  entity_type TEXT NOT NULL,
  entity_id TEXT NOT NULL,
  severity TEXT NOT NULL,
  why_text TEXT NOT NULL DEFAULT '',
  entity_title TEXT NOT NULL DEFAULT '',
  suggested_seat TEXT,
  created_at TEXT NOT NULL,
  acked_at TEXT,
  snoozed_until TEXT,
  resolved_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_ft_nudges_user_key
  ON followthrough_nudges (user_id, kind, entity_type, entity_id);

CREATE TABLE IF NOT EXISTS commitments (
  id TEXT PRIMARY KEY,
  user_id TEXT NOT NULL,
  text TEXT NOT NULL,
  source_quote TEXT,
  linked_task_id TEXT,
  status TEXT NOT NULL DEFAULT 'open',
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_ft_commitments_user
  ON commitments (user_id, status);
CREATE INDEX IF NOT EXISTS idx_ft_commitments_user_task
  ON commitments (user_id, linked_task_id, status);

CREATE TABLE IF NOT EXISTS entity_growth (
  entity_type TEXT NOT NULL,
  entity_id TEXT NOT NULL,
  user_id TEXT NOT NULL,
  state TEXT NOT NULL,
  transitioned_at TEXT NOT NULL,
  PRIMARY KEY (entity_type, entity_id)
);

CREATE TABLE IF NOT EXISTS engine_events (
  id TEXT PRIMARY KEY,
  user_id TEXT NOT NULL,
  event TEXT NOT NULL,
  nudge_id TEXT,
  detail TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_ft_events_user
  ON engine_events (user_id, created_at);
"""


#: DEC-2 derivative-closure classification (founder ruling
#: 2026-12-07, DEC-2's derivative clause; enumerated under
#: generation delete:execute/1.7): every table in this store's
#: schema, classified for selective erasure through the
#: generation-manifest mechanism. All four tables are ERASE —
#: each is keyed to one user (``user_id``), and each holds the
#: covered user's own derivative material: commitments (with
#: their verbatim ``source_quote`` of the visitor's words),
#: nudges about the visitor's own entities, growth states for
#: the visitor's entities, and the engine events of the
#: visitor's own follow-through activity. No row class in this
#: store is jointly held or a third party's: entity references
#: point at the visitor's own vision-execution records, which
#: the same Scope S act erases under their own step.
FOLLOWTHROUGH_ERASURE_USER_TABLES: tuple[str, ...] = (
    "followthrough_nudges",
    "commitments",
    "entity_growth",
    "engine_events",
)

#: Tables retained as global (non-user) material, with the reason
#: recorded per table. NONE in this store: every schema table is
#: per-user derivative material, so the retained-global set is
#: empty by classification, not by omission. The governance test
#: (tests/test_erasure_generation_1_7.py) fails on any schema
#: table named in neither this mapping nor
#: ``FOLLOWTHROUGH_ERASURE_USER_TABLES``.
FOLLOWTHROUGH_ERASURE_RETAINED_GLOBAL_TABLES: dict[str, str] = {}

#: The user-key column per ERASE table — one mapping for the
#: census, the erase primitive, the recount and the takeout
#: export alike, so the four can never drift apart.
FOLLOWTHROUGH_USER_KEY_COLUMNS: dict[str, str] = {
    table: "user_id" for table in FOLLOWTHROUGH_ERASURE_USER_TABLES
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _new_id() -> str:
    return uuid.uuid4().hex[:12]


def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    return dict(row)


class FollowthroughStore:
    """SQLite-backed store for the follow-through engine."""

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
        #: development and personality stores).
        self.boundary_state = BoundaryState("followthrough")
        with self._lock:
            self._conn.executescript(_SCHEMA)
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # -- nudges ---------------------------------------------------------------
    def create_nudge(
        self,
        user_id: str,
        kind: str,
        entity_type: str,
        entity_id: str,
        severity: str,
        why_text: str,
        entity_title: str = "",
        suggested_seat: str | None = None,
    ) -> dict[str, Any]:
        if not isinstance(user_id, str) or not user_id.strip():
            raise ValueError("user_id must be a non-empty string")
        nid = _new_id()
        now = _now_iso()
        with self._lock:
            self._conn.execute(
                """INSERT INTO followthrough_nudges
                   (id, user_id, kind, entity_type, entity_id, severity, why_text,
                    entity_title, suggested_seat, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (nid, user_id, kind, entity_type, entity_id, severity, why_text,
                 entity_title, suggested_seat, now),
            )
            self._conn.commit()
        return self.get_nudge(nid, user_id) or {}

    def get_nudge(self, nudge_id: str, user_id: str) -> dict[str, Any] | None:
        with self._lock:
            cur = self._conn.execute(
                "SELECT * FROM followthrough_nudges WHERE id = ? AND user_id = ?",
                (nudge_id, user_id),
            )
            row = cur.fetchone()
        return _row_to_dict(row) if row else None

    def active_nudge(
        self, user_id: str, kind: str, entity_type: str, entity_id: str
    ) -> dict[str, Any] | None:
        """An existing nudge for this (kind, entity) that is still live:
        not acked, not resolved, and not currently snoozed."""
        now = _now_iso()
        with self._lock:
            cur = self._conn.execute(
                """SELECT * FROM followthrough_nudges
                   WHERE user_id = ? AND kind = ? AND entity_type = ? AND entity_id = ?
                     AND acked_at IS NULL AND resolved_at IS NULL
                     AND (snoozed_until IS NULL OR snoozed_until <= ?)
                   ORDER BY created_at DESC LIMIT 1""",
                (user_id, kind, entity_type, entity_id, now),
            )
            row = cur.fetchone()
        return _row_to_dict(row) if row else None

    def recently_acked(
        self, user_id: str, kind: str, entity_type: str, entity_id: str, within_days: int
    ) -> bool:
        """True if the same (kind, entity) was acked within the cooldown window."""
        with self._lock:
            cur = self._conn.execute(
                """SELECT 1 FROM followthrough_nudges
                   WHERE user_id = ? AND kind = ? AND entity_type = ? AND entity_id = ?
                     AND acked_at IS NOT NULL
                     AND acked_at >= datetime('now', ?)
                   LIMIT 1""",
                (user_id, kind, entity_type, entity_id, f"-{int(within_days)} days"),
            )
            return cur.fetchone() is not None

    def snoozed(
        self, user_id: str, kind: str, entity_type: str, entity_id: str
    ) -> bool:
        """True if the same (kind, entity) has a live snooze."""
        now = _now_iso()
        with self._lock:
            cur = self._conn.execute(
                """SELECT 1 FROM followthrough_nudges
                   WHERE user_id = ? AND kind = ? AND entity_type = ? AND entity_id = ?
                     AND acked_at IS NULL AND resolved_at IS NULL
                     AND snoozed_until IS NOT NULL AND snoozed_until > ?
                   LIMIT 1""",
                (user_id, kind, entity_type, entity_id, now),
            )
            return cur.fetchone() is not None

    def list_feed_nudges(self, user_id: str) -> list[dict[str, Any]]:
        """Nudges for the feed: live (not acked/resolved, snooze expired or absent)."""
        now = _now_iso()
        with self._lock:
            cur = self._conn.execute(
                """SELECT * FROM followthrough_nudges
                   WHERE user_id = ? AND acked_at IS NULL AND resolved_at IS NULL
                     AND (snoozed_until IS NULL OR snoozed_until <= ?)
                   ORDER BY created_at ASC""",
                (user_id, now),
            )
            return [_row_to_dict(r) for r in cur.fetchall()]

    def list_active_keys(self, user_id: str) -> set[tuple[str, str, str]]:
        """(kind, entity_type, entity_id) of all live nudges — for auto-resolution."""
        now = _now_iso()
        with self._lock:
            cur = self._conn.execute(
                """SELECT kind, entity_type, entity_id FROM followthrough_nudges
                   WHERE user_id = ? AND acked_at IS NULL AND resolved_at IS NULL
                     AND (snoozed_until IS NULL OR snoozed_until <= ?)""",
                (user_id, now),
            )
            return {(r[0], r[1], r[2]) for r in cur.fetchall()}

    def ack_nudge(self, nudge_id: str, user_id: str) -> dict[str, Any] | None:
        with self._lock:
            cur = self._conn.execute(
                """UPDATE followthrough_nudges SET acked_at = ?
                   WHERE id = ? AND user_id = ? AND acked_at IS NULL""",
                (_now_iso(), nudge_id, user_id),
            )
            self._conn.commit()
            if cur.rowcount == 0:
                return None
        nudge = self.get_nudge(nudge_id, user_id) or {}
        self.log_event(user_id, "nudge_acked", nudge_id=nudge_id,
                       detail=nudge.get("kind", ""))
        return nudge

    def snooze_nudge(
        self, nudge_id: str, user_id: str, until_iso: str
    ) -> dict[str, Any] | None:
        with self._lock:
            cur = self._conn.execute(
                """UPDATE followthrough_nudges SET snoozed_until = ?
                   WHERE id = ? AND user_id = ? AND acked_at IS NULL
                   AND resolved_at IS NULL""",
                (until_iso, nudge_id, user_id),
            )
            self._conn.commit()
            if cur.rowcount == 0:
                return None
        nudge = self.get_nudge(nudge_id, user_id) or {}
        self.log_event(user_id, "nudge_snoozed", nudge_id=nudge_id,
                       detail=f"until={until_iso}")
        return nudge

    def resolve_nudge(self, nudge_id: str, user_id: str) -> None:
        """Auto-resolve: the condition behind the nudge no longer holds."""
        with self._lock:
            self._conn.execute(
                """UPDATE followthrough_nudges SET resolved_at = ?
                   WHERE id = ? AND user_id = ? AND resolved_at IS NULL""",
                (_now_iso(), nudge_id, user_id),
            )
            self._conn.commit()

    # -- commitments ----------------------------------------------------------
    def create_commitment(
        self, user_id: str, text: str, source_quote: str | None = None
    ) -> dict[str, Any]:
        if not isinstance(user_id, str) or not user_id.strip():
            raise ValueError("user_id must be a non-empty string")
        cid = _new_id()
        now = _now_iso()
        with self._lock:
            self._conn.execute(
                """INSERT INTO commitments
                   (id, user_id, text, source_quote, status, created_at, updated_at)
                   VALUES (?, ?, ?, ?, 'open', ?, ?)""",
                (cid, user_id, text, source_quote, now, now),
            )
            self._conn.commit()
        return self.get_commitment(cid, user_id) or {}

    def get_commitment(
        self, commitment_id: str, user_id: str
    ) -> dict[str, Any] | None:
        with self._lock:
            cur = self._conn.execute(
                "SELECT * FROM commitments WHERE id = ? AND user_id = ?",
                (commitment_id, user_id),
            )
            row = cur.fetchone()
        return _row_to_dict(row) if row else None

    def list_commitments(
        self, user_id: str, status: str | None = None
    ) -> list[dict[str, Any]]:
        with self._lock:
            if status:
                cur = self._conn.execute(
                    "SELECT * FROM commitments WHERE user_id = ? AND status = ? "
                    "ORDER BY created_at DESC",
                    (user_id, status),
                )
            else:
                cur = self._conn.execute(
                    "SELECT * FROM commitments WHERE user_id = ? ORDER BY created_at DESC",
                    (user_id,),
                )
            return [_row_to_dict(r) for r in cur.fetchall()]

    def list_commitments_for_task(
        self, user_id: str, task_id: str, status: str | None = "open"
    ) -> list[dict[str, Any]]:
        """Commitments directly linked to one task (S3, verdict refinement C).

        Linkage is the column, not inference: a commitment is directly
        linked to the focused node iff ``linked_task_id == task_id`` AND
        the status matches (open by default). Unlinked commitments
        (``linked_task_id IS NULL``) and commitments linked to other
        tasks never match. Owner-scoped like ``list_commitments``.
        """
        with self._lock:
            if status:
                cur = self._conn.execute(
                    "SELECT * FROM commitments "
                    "WHERE user_id = ? AND linked_task_id = ? AND status = ? "
                    "ORDER BY created_at DESC",
                    (user_id, task_id, status),
                )
            else:
                cur = self._conn.execute(
                    "SELECT * FROM commitments "
                    "WHERE user_id = ? AND linked_task_id = ? "
                    "ORDER BY created_at DESC",
                    (user_id, task_id),
                )
            return [_row_to_dict(r) for r in cur.fetchall()]

    def link_commitment(
        self, commitment_id: str, user_id: str, task_id: str
    ) -> dict[str, Any] | None:
        with self._lock:
            cur = self._conn.execute(
                """UPDATE commitments SET linked_task_id = ?, updated_at = ?
                   WHERE id = ? AND user_id = ?""",
                (task_id, _now_iso(), commitment_id, user_id),
            )
            self._conn.commit()
            if cur.rowcount == 0:
                return None
        return self.get_commitment(commitment_id, user_id)

    def unlink_commitments_for_task(
        self, user_id: str, task_id: str
    ) -> list[dict[str, Any]]:
        """W3 §8.2 (founder verdict + refinement 2026-11-06): unlink
        every commitment linked to one task, owner-scoped.

        Sets ``linked_task_id = NULL``; the commitment survives with
        its existing ownership, status, content, and provenance —
        nothing is deleted, no replacement is manufactured. Open
        commitments become eligible to resurface as
        ``commitment_open`` under the existing attention rules;
        terminal commitments remain terminal.

        Idempotent by construction: rows already unlinked (or linked
        to another task) do not match the WHERE clause, so retrying
        the unlink is a no-op. Returns the unlinked rows (empty list
        when nothing was linked).
        """
        with self._lock:
            cur = self._conn.execute(
                """SELECT * FROM commitments
                   WHERE user_id = ? AND linked_task_id = ?""",
                (user_id, task_id),
            )
            rows = [_row_to_dict(r) for r in cur.fetchall()]
            if not rows:
                return []
            self._conn.execute(
                """UPDATE commitments SET linked_task_id = NULL, updated_at = ?
                   WHERE user_id = ? AND linked_task_id = ?""",
                (_now_iso(), user_id, task_id),
            )
            self._conn.commit()
            for row in rows:
                row["linked_task_id"] = None
            return rows

    def list_live_nudges_for_entity(
        self, user_id: str, entity_type: str, entity_id: str
    ) -> list[dict[str, Any]]:
        """W3 §8.2: live nudge rows for one entity (acked_at IS NULL
        AND resolved_at IS NULL) — including snoozed rows, which are
        live but invisible to the auto-resolve loop until their
        snooze expires. Used by the deletion-time resolution step so
        a deleted entity's cards (snoozed or not) resolve at delete
        time instead of lingering.
        """
        with self._lock:
            cur = self._conn.execute(
                """SELECT * FROM followthrough_nudges
                   WHERE user_id = ? AND entity_type = ? AND entity_id = ?
                     AND acked_at IS NULL AND resolved_at IS NULL
                   ORDER BY created_at ASC""",
                (user_id, entity_type, entity_id),
            )
            return [_row_to_dict(r) for r in cur.fetchall()]

    def set_commitment_status(
        self, commitment_id: str, user_id: str, status: str
    ) -> dict[str, Any] | None:
        if status not in ("open", "done", "dismissed"):
            raise ValueError(f"unknown commitment status {status!r}")
        with self._lock:
            cur = self._conn.execute(
                """UPDATE commitments SET status = ?, updated_at = ?
                   WHERE id = ? AND user_id = ?""",
                (status, _now_iso(), commitment_id, user_id),
            )
            self._conn.commit()
            if cur.rowcount == 0:
                return None
        return self.get_commitment(commitment_id, user_id)

    # -- growth states --------------------------------------------------------
    def get_growth(
        self, entity_type: str, entity_id: str, user_id: str
    ) -> dict[str, Any] | None:
        with self._lock:
            cur = self._conn.execute(
                """SELECT * FROM entity_growth
                   WHERE entity_type = ? AND entity_id = ? AND user_id = ?""",
                (entity_type, entity_id, user_id),
            )
            row = cur.fetchone()
        return _row_to_dict(row) if row else None

    def set_growth(
        self, entity_type: str, entity_id: str, user_id: str, state: str
    ) -> dict[str, Any]:
        if not isinstance(user_id, str) or not user_id.strip():
            raise ValueError("user_id must be a non-empty string")
        now = _now_iso()
        with self._lock:
            self._conn.execute(
                """INSERT INTO entity_growth
                   (entity_type, entity_id, user_id, state, transitioned_at)
                   VALUES (?, ?, ?, ?, ?)
                   ON CONFLICT (entity_type, entity_id)
                   DO UPDATE SET state = excluded.state,
                                 transitioned_at = excluded.transitioned_at
                   WHERE entity_growth.user_id = excluded.user_id""",
                (entity_type, entity_id, user_id, state, now),
            )
            self._conn.commit()
        return self.get_growth(entity_type, entity_id, user_id) or {}

    def clear_growth(self, entity_type: str, entity_id: str, user_id: str) -> None:
        with self._lock:
            self._conn.execute(
                """DELETE FROM entity_growth
                   WHERE entity_type = ? AND entity_id = ? AND user_id = ?""",
                (entity_type, entity_id, user_id),
            )
            self._conn.commit()

    def growth_user_ids(self, user_id: str) -> dict[tuple[str, str], dict[str, Any]]:
        """All growth states for a user, keyed by (entity_type, entity_id)."""
        with self._lock:
            cur = self._conn.execute(
                "SELECT * FROM entity_growth WHERE user_id = ?", (user_id,)
            )
            return {(r["entity_type"], r["entity_id"]): _row_to_dict(r)
                    for r in cur.fetchall()}

    # -- engine events (future training signal for the engine) -----------------
    def log_event(
        self,
        user_id: str,
        event: str,
        nudge_id: str | None = None,
        detail: str = "",
    ) -> None:
        if not isinstance(user_id, str) or not user_id.strip():
            raise ValueError("user_id must be a non-empty string")
        with self._lock:
            self._conn.execute(
                """INSERT INTO engine_events
                   (id, user_id, event, nudge_id, detail, created_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (_new_id(), user_id, event, nudge_id, detail, _now_iso()),
            )
            self._conn.commit()

    def list_events(
        self, user_id: str, limit: int = 100
    ) -> list[dict[str, Any]]:
        with self._lock:
            cur = self._conn.execute(
                """SELECT * FROM engine_events WHERE user_id = ?
                   ORDER BY created_at DESC LIMIT ?""",
                (user_id, limit),
            )
            return [_row_to_dict(r) for r in cur.fetchall()]

    # -- takeout export -------------------------------------------------------

    def export_user_material(
        self, user_id: str
    ) -> dict[str, list[dict[str, Any]]]:
        """Every record family this store holds for one user, in
        the store's own shaped form (a takeout section's source,
        mirroring ``DevelopmentStore.export_user_material``):
        commitments with their verbatim text and source_quote,
        nudges, growth states, and engine events — the complete
        rows the store's getters serve, scoped to ``user_id``;
        another user's rows are never read. An export never
        creates a database: when no database file exists the
        stable empty shape is returned without touching SQLite.
        """
        out: dict[str, list[dict[str, Any]]] = {
            "commitments": [],
            "followthrough_nudges": [],
            "entity_growth": [],
            "engine_events": [],
        }
        if not self.db_path.exists():
            return out
        with self._lock:
            out["commitments"] = [
                _row_to_dict(r)
                for r in self._conn.execute(
                    "SELECT * FROM commitments WHERE user_id = ? "
                    "ORDER BY created_at, rowid",
                    (user_id,),
                ).fetchall()
            ]
            out["followthrough_nudges"] = [
                _row_to_dict(r)
                for r in self._conn.execute(
                    "SELECT * FROM followthrough_nudges WHERE user_id = ? "
                    "ORDER BY created_at, rowid",
                    (user_id,),
                ).fetchall()
            ]
            out["entity_growth"] = [
                _row_to_dict(r)
                for r in self._conn.execute(
                    "SELECT * FROM entity_growth WHERE user_id = ? "
                    "ORDER BY entity_type, entity_id",
                    (user_id,),
                ).fetchall()
            ]
            out["engine_events"] = [
                _row_to_dict(r)
                for r in self._conn.execute(
                    "SELECT * FROM engine_events WHERE user_id = ? "
                    "ORDER BY created_at, rowid",
                    (user_id,),
                ).fetchall()
            ]
        return out

    # -- DEC-2 derivative-closure erasure primitives -------------------
    #
    # Store-side primitives only (founder ruling DEC-2's
    # derivative clause, 2026-12-07): the generation-manifest
    # integration (generation delete:execute/1.7) calls these;
    # this store does not join any standing generation here.
    # Every primitive is scoped to exactly one user; another
    # user's rows are never read for export and never touched
    # by erase.

    def erasure_census(self, user_id: str) -> dict[str, Any]:
        """Census of one user's material over
        ``FOLLOWTHROUGH_ERASURE_USER_TABLES`` (mirrors the
        conversation store's census shape): per-table row
        counts, content-bearing counts, and row ids (SQLite
        rowids, as strings). Every table here is deleted
        outright on erasure — there are no tombstone tables in
        this store — so content == tables for every table and
        ``actionable`` is the total row count. READ-ONLY."""
        tables: dict[str, int] = {}
        content: dict[str, int] = {}
        ids: dict[str, list[str]] = {}
        with self._lock:
            for table in FOLLOWTHROUGH_ERASURE_USER_TABLES:
                key = FOLLOWTHROUGH_USER_KEY_COLUMNS[table]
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
        store (DEC-2 derivative clause): every table in
        ``FOLLOWTHROUGH_ERASURE_USER_TABLES`` — commitments
        with their verbatim source quotes included. Outright
        deletion — no tombstones in this store. Returns
        per-table deleted counts. The closing commit routes
        through the store's boundary state, so under a
        caller-owned erasure boundary the commit is suppressed
        into the flow's transaction; outside it, it commits
        exactly as the store's other writes do."""
        counts: dict[str, int] = {}
        with self._lock:
            for table in FOLLOWTHROUGH_ERASURE_USER_TABLES:
                key = FOLLOWTHROUGH_USER_KEY_COLUMNS[table]
                cur = self._conn.execute(
                    f"DELETE FROM {table} WHERE {key} = ?", (user_id,)
                )
                counts[table] = cur.rowcount or 0
            self.boundary_state.commit(self._conn)
        return counts

    def erasure_recount(self, user_id: str) -> dict[str, int]:
        """Independent recount of everything the erase covers
        (mirrors the conversation store's recount shape):
        per-table counts over
        ``FOLLOWTHROUGH_ERASURE_USER_TABLES`` plus ``total``.
        A fully executed erase recounts zero everywhere."""
        counts: dict[str, int] = {}
        with self._lock:
            for table in FOLLOWTHROUGH_ERASURE_USER_TABLES:
                key = FOLLOWTHROUGH_USER_KEY_COLUMNS[table]
                counts[table] = int(
                    self._conn.execute(
                        f"SELECT COUNT(*) AS n FROM {table} WHERE {key} = ?",
                        (user_id,),
                    ).fetchone()["n"]
                )
        counts["total"] = sum(counts.values())
        return counts

    def vacuum(self) -> None:
        """File hygiene after erasure (mirrors the conversation
        and development stores): reclaimed pages stop carrying
        deleted bytes in THIS file."""
        with self._lock:
            self.boundary_state.commit(self._conn)
            self._conn.execute("VACUUM")

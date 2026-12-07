"""Per-response feedback persistence: one row per explicit widget submit.

Own SQLite database (``data/feedback/feedback.db``), following the
per-domain convention (personality, followthrough, provenance, conversation).
Strict per-user rows: every read and write is scoped by user_id.

V1 boundary: rows are inert data. Nothing here analyzes feedback, discusses
it, or writes training data, preferences, or profile changes — a future
review-queue tie-in reads these rows; this module never acts on them.
An untouched widget creates no row at all (the frontend only POSTs on
explicit submit), so absence of a row means "no feedback", never "neutral".

Erasure: this store is enumerated by the Scope S erasure operation
under generation delete:execute/1.7, by DEC-2's derivative clause
(founder ruling 2026-12-07: erasure must not silently leave erased
personal intelligence active through surviving derivatives). The
rows are the visitor's own notes and ratings on responses in their
own conversations, so they erase WITH the conversation material
they belong to, under the same Scope S act. The store-side
primitives live below (``FEEDBACK_ERASURE_USER_TABLES`` /
``erasure_census`` / ``erase_user_material`` / ``erasure_recount``).
"""

from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from local_ai.identity.boundary import BoundaryState

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = REPO_ROOT / "data" / "feedback"
DEFAULT_DB_PATH = DATA_DIR / "feedback.db"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS response_feedback (
  id TEXT PRIMARY KEY,
  user_id TEXT NOT NULL,
  response_ref TEXT NOT NULL,
  conversation_id TEXT NOT NULL DEFAULT 'local',
  seat TEXT NOT NULL,
  slider INTEGER NOT NULL,
  checks_json TEXT NOT NULL DEFAULT '[]',
  note TEXT NOT NULL DEFAULT '',
  review_status TEXT NOT NULL DEFAULT 'unreviewed',
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_feedback_user_created
  ON response_feedback (user_id, created_at, id);
"""


#: DEC-2 derivative-closure classification (founder ruling
#: 2026-12-07, DEC-2's derivative clause; enumerated under
#: generation delete:execute/1.7): every table in this store's
#: schema, classified for selective erasure through the
#: generation-manifest mechanism. The store's one table is
#: ERASE — every row is the covered user's own feedback (their
#: ratings, checks and free-text notes on responses, keyed by
#: ``user_id`` and to their conversation), so it erases WITH
#: the conversation material it belongs to, under the same
#: Scope S act. No row class in this store is jointly held or
#: a third party's.
FEEDBACK_ERASURE_USER_TABLES: tuple[str, ...] = ("response_feedback",)

#: Tables retained as global (non-user) material, with the reason
#: recorded per table. NONE in this store: the one schema table
#: is per-user material, so the retained-global set is empty by
#: classification, not by omission. The governance test
#: (tests/test_erasure_generation_1_7.py) fails on any schema
#: table named in neither this mapping nor
#: ``FEEDBACK_ERASURE_USER_TABLES``.
FEEDBACK_ERASURE_RETAINED_GLOBAL_TABLES: dict[str, str] = {}

#: The user-key column per ERASE table — one mapping for the
#: census, the erase primitive, the recount and the takeout
#: export alike, so the four can never drift apart.
FEEDBACK_USER_KEY_COLUMNS: dict[str, str] = {
    table: "user_id" for table in FEEDBACK_ERASURE_USER_TABLES
}


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


class FeedbackStore:
    """SQLite-backed store for per-response feedback records."""

    def __init__(self, db_path: str | Path | None = None) -> None:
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
        self.boundary_state = BoundaryState("feedback")
        with self._lock:
            self._conn.executescript(_SCHEMA)
            # N1 (item 5): the reach designation column — a nullable
            # field on the existing row, added in place for stores
            # created before it existed. Unmarked (NULL) is the
            # visitor-side default; the mark records INTENDED
            # developmental reach only and authorizes nothing.
            cols = {
                r["name"]
                for r in self._conn.execute(
                    "PRAGMA table_info(response_feedback)"
                ).fetchall()
            }
            if "reach" not in cols:
                self._conn.execute(
                    "ALTER TABLE response_feedback ADD COLUMN reach TEXT"
                )
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def add_feedback(
        self,
        user_id: str,
        response_ref: str,
        conversation_id: str,
        seat: str,
        slider: int,
        checks: list[str],
        note: str,
        reach: str | None = None,
    ) -> dict[str, Any]:
        """Insert exactly one record for one explicit widget submit.

        ``reach`` (N1, item 5) is the submitter's intended
        developmental reach for this row — one of the developmental
        store's REACHES, or None (unmarked, the visitor-side
        default). It is a designation recorded on the row; it is
        deliberately NOT part of ``checks`` (the closed reception
        vocabulary), because reach and reception are different
        dimensions and must never collapse into one another.
        """
        if not isinstance(user_id, str) or not user_id.strip():
            raise ValueError("user_id must be a non-empty string")
        if reach is not None:
            from local_ai.development.store import REACHES

            if reach not in REACHES:
                raise ValueError(f"unknown reach: {reach!r}")
        row_id = uuid.uuid4().hex[:16]
        now = _utcnow()
        checks_json = json.dumps(list(checks), ensure_ascii=True)
        with self._lock:
            self._conn.execute(
                "INSERT INTO response_feedback (id, user_id, response_ref, "
                "conversation_id, seat, slider, checks_json, note, "
                "review_status, created_at, reach) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    row_id,
                    user_id,
                    response_ref,
                    conversation_id or "local",
                    seat,
                    slider,
                    checks_json,
                    note or "",
                    "unreviewed",
                    now,
                    reach,
                ),
            )
            self._conn.commit()
        return {
            "id": row_id,
            "user_id": user_id,
            "response_ref": response_ref,
            "conversation_id": conversation_id or "local",
            "seat": seat,
            "slider": slider,
            "checks": list(checks),
            "note": note or "",
            "review_status": "unreviewed",
            "created_at": now,
            "reach": reach,
        }

    def list_feedback(
        self,
        user_id: str,
        conversation_id: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        """Newest-first records for this user (optionally one thread).
        Strictly per-user; a user never sees another user's rows."""
        limit = max(1, min(int(limit or 50), 200))
        with self._lock:
            if conversation_id:
                rows = self._conn.execute(
                    "SELECT id, user_id, response_ref, conversation_id, seat, "
                    "slider, checks_json, note, review_status, created_at, reach "
                    "FROM response_feedback "
                    "WHERE user_id = ? AND conversation_id = ? "
                    "ORDER BY created_at DESC, id DESC LIMIT ?",
                    (user_id, conversation_id, limit),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT id, user_id, response_ref, conversation_id, seat, "
                    "slider, checks_json, note, review_status, created_at, reach "
                    "FROM response_feedback WHERE user_id = ? "
                    "ORDER BY created_at DESC, id DESC LIMIT ?",
                    (user_id, limit),
                ).fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            out.append(self._row_to_feedback(r))
        return out

    @staticmethod
    def _row_to_feedback(r: sqlite3.Row) -> dict[str, Any]:
        try:
            checks = json.loads(r["checks_json"] or "[]")
        except Exception:
            checks = []
        return {
            "id": r["id"],
            "user_id": r["user_id"],
            "response_ref": r["response_ref"],
            "conversation_id": r["conversation_id"],
            "seat": r["seat"],
            "slider": r["slider"],
            "checks": checks,
            "note": r["note"],
            "review_status": r["review_status"],
            "created_at": r["created_at"],
            "reach": r["reach"],
        }

    # -- takeout export -------------------------------------------------------

    def export_user_material(
        self, user_id: str
    ) -> dict[str, list[dict[str, Any]]]:
        """Every feedback record this store holds for one user, in
        the store's own shaped form (a takeout section's source,
        mirroring ``DevelopmentStore.export_user_material``):
        per-response feedback with checks parsed and free-text
        notes verbatim, oldest first, with NO row cap (unlike the
        review-facing ``list_feedback``). Scoped to ``user_id``;
        another user's rows are never read. An export never
        creates a database: when no database file exists the
        stable empty shape is returned without touching SQLite.
        """
        out: dict[str, list[dict[str, Any]]] = {"response_feedback": []}
        if not self.db_path.exists():
            return out
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, user_id, response_ref, conversation_id, seat, "
                "slider, checks_json, note, review_status, created_at, reach "
                "FROM response_feedback WHERE user_id = ? "
                "ORDER BY created_at, id",
                (user_id,),
            ).fetchall()
        out["response_feedback"] = [self._row_to_feedback(r) for r in rows]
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
        ``FEEDBACK_ERASURE_USER_TABLES`` (mirrors the
        conversation store's census shape): per-table row
        counts, content-bearing counts, and row ids (SQLite
        rowids, as strings). The one table here is deleted
        outright on erasure — there are no tombstone tables in
        this store — so content == tables and ``actionable``
        is the total row count. READ-ONLY."""
        tables: dict[str, int] = {}
        content: dict[str, int] = {}
        ids: dict[str, list[str]] = {}
        with self._lock:
            for table in FEEDBACK_ERASURE_USER_TABLES:
                key = FEEDBACK_USER_KEY_COLUMNS[table]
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
        ``FEEDBACK_ERASURE_USER_TABLES`` — the visitor's own
        feedback notes included. Outright deletion — no
        tombstones in this store. Returns per-table deleted
        counts. The closing commit routes through the store's
        boundary state, so under a caller-owned erasure boundary
        the commit is suppressed into the flow's transaction;
        outside it, it commits exactly as the store's other
        writes do."""
        counts: dict[str, int] = {}
        with self._lock:
            for table in FEEDBACK_ERASURE_USER_TABLES:
                key = FEEDBACK_USER_KEY_COLUMNS[table]
                cur = self._conn.execute(
                    f"DELETE FROM {table} WHERE {key} = ?", (user_id,)
                )
                counts[table] = cur.rowcount or 0
            self.boundary_state.commit(self._conn)
        return counts

    def erasure_recount(self, user_id: str) -> dict[str, int]:
        """Independent recount of everything the erase covers
        (mirrors the conversation store's recount shape):
        per-table counts over ``FEEDBACK_ERASURE_USER_TABLES``
        plus ``total``. A fully executed erase recounts zero
        everywhere."""
        counts: dict[str, int] = {}
        with self._lock:
            for table in FEEDBACK_ERASURE_USER_TABLES:
                key = FEEDBACK_USER_KEY_COLUMNS[table]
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

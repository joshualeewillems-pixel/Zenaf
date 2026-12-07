"""OPS-7 chalk drawings — persistence for Jynx's [[chalk]] carriage.

Own SQLite database (``data/chalk/chalk.db``), following the
per-domain convention (conversations, personality, provenance).
Strictly per-user rows: every read and write is scoped by user_id,
and a drawing id resolves only for its owner — a foreign or
nonexistent id yields nothing, indistinguishably (PR #409
owner-isolation discipline).

A drawing is the parsed product of one [[chalk]] tail instruction
set: an ordered list of marks (stencil-kit stamps and freehand
strokes) in its own coordinate space, keyed to the conversation
that produced it and to that conversation's selected subject where
one exists (the LiveContext entity the turn was focused on). The
store is written only by the conversation service's chalk seam,
only for Jynx (maverick) turns, and only while the
``ZENAF_CHALK_CARRIAGE`` rollout flag is on; the read side is the
Scroll's drawing feed (GET /conversation/drawings).

Erasure note, stated plainly: this store was a new record home
and was NOT enumerated by the Scope S erasure operation when it
landed (the gap was recorded in the OPS-7 build report rather
than silently claimed covered). The conversations store joined
Scope S under generation delete:execute/1.6 (DEC-2), and this
store — a conversation derivative, keyed to the conversations
that produced it — is enumerated under generation
delete:execute/1.7 by the DEC-2 derivative clause (founder
ruling 2026-12-07: erasure must not silently leave erased
personal intelligence active through surviving derivatives).
The store-side primitives live below
(``CHALK_ERASURE_USER_TABLES`` / ``erasure_census`` /
``erase_user_material`` / ``erasure_recount``).

Threading: one connection guarded by a lock, as with the
conversation store.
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
DATA_DIR = REPO_ROOT / "data" / "chalk"
DEFAULT_DB_PATH = DATA_DIR / "chalk.db"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS chalk_drawings (
  id TEXT PRIMARY KEY,
  user_id TEXT NOT NULL,
  conversation_id TEXT NOT NULL,
  subject_type TEXT,
  subject_id TEXT,
  user_message_id TEXT,
  reply_message_id TEXT,
  title TEXT,
  space_w INTEGER NOT NULL,
  space_h INTEGER NOT NULL,
  marks_json TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_chalk_drawings_user_order
  ON chalk_drawings (user_id, created_at, id);
"""

#: The read feed's bound: the Scroll shows drawings as sections in
#: the order made; 500 is far beyond any real session count and
#: keeps a runaway store from expanding a response without limit.
LIST_LIMIT = 500


#: DEC-2 derivative-closure classification (founder ruling
#: 2026-12-07, DEC-2's derivative clause; enumerated under
#: generation delete:execute/1.7): every table in this store's
#: schema, classified for selective erasure through the
#: generation-manifest mechanism. The store's one table is
#: ERASE — every row is keyed to one user (``user_id``) and to
#: that user's conversation; the marks are the conversation's
#: derivative content, so under DEC-2 they erase WITH the
#: conversation material they derive from, under the same
#: Scope S act. No row class in this store is jointly held or
#: a third party's: a drawing is the covered user's own record
#: of marks made in their own conversation.
CHALK_ERASURE_USER_TABLES: tuple[str, ...] = ("chalk_drawings",)

#: Tables retained as global (non-user) material, with the reason
#: recorded per table. NONE in this store: the one schema table
#: is per-user derivative material, so the retained-global set is
#: empty by classification, not by omission. The governance test
#: (tests/test_erasure_generation_1_7.py) fails on any schema
#: table named in neither this mapping nor
#: ``CHALK_ERASURE_USER_TABLES``.
CHALK_ERASURE_RETAINED_GLOBAL_TABLES: dict[str, str] = {}

#: The user-key column per ERASE table — one mapping for the
#: census, the erase primitive, the recount and the takeout
#: export alike, so the four can never drift apart.
CHALK_USER_KEY_COLUMNS: dict[str, str] = {
    table: "user_id" for table in CHALK_ERASURE_USER_TABLES
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class ChalkStore:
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
        self.boundary_state = BoundaryState("chalk")
        with self._lock:
            self._conn.executescript(_SCHEMA)
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # -- writes -----------------------------------------------------

    def record_drawing(
        self,
        *,
        user_id: str,
        conversation_id: str,
        title: str | None,
        space: dict[str, Any],
        marks: list[dict[str, Any]],
        subject_type: str | None = None,
        subject_id: str | None = None,
        user_message_id: str | None = None,
        reply_message_id: str | None = None,
    ) -> dict[str, Any]:
        """Persist one validated drawing for its owner; return it."""
        drawing_id = str(uuid.uuid4())
        created_at = _now_iso()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO chalk_drawings (
                  id, user_id, conversation_id, subject_type, subject_id,
                  user_message_id, reply_message_id, title,
                  space_w, space_h, marks_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    drawing_id,
                    user_id,
                    conversation_id,
                    subject_type,
                    subject_id,
                    user_message_id,
                    reply_message_id,
                    title,
                    int(space["w"]),
                    int(space["h"]),
                    json.dumps(marks),
                    created_at,
                ),
            )
            self._conn.commit()
        return self.get_drawing(user_id, drawing_id)

    # -- reads (owner-scoped, always) --------------------------------

    def get_drawing(self, user_id: str, drawing_id: str) -> dict[str, Any] | None:
        """One drawing by id, for its owner only. A foreign or
        nonexistent id returns None — the two are indistinguishable."""
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM chalk_drawings WHERE id = ? AND user_id = ?",
                (drawing_id, user_id),
            ).fetchone()
        return self._row_to_drawing(row) if row is not None else None

    def list_drawings(
        self,
        user_id: str,
        limit: int = LIST_LIMIT,
        conversation_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """The owner's drawings in the order they were made.

        With ``conversation_id``, only the drawings born in that
        conversation — a scroll's sheet carries its own
        conversation's drawings, never the whole feed (founder,
        2026-11-25). The filter is a read key, not a second store:
        rows still resolve owner-scoped first, so a foreign
        conversation id yields nothing, indistinguishably.
        """
        with self._lock:
            if conversation_id is not None:
                rows = self._conn.execute(
                    """
                    SELECT * FROM chalk_drawings
                    WHERE user_id = ? AND conversation_id = ?
                    ORDER BY created_at, rowid
                    LIMIT ?
                    """,
                    (user_id, conversation_id, int(limit)),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    """
                    SELECT * FROM chalk_drawings
                    WHERE user_id = ?
                    ORDER BY created_at, rowid
                    LIMIT ?
                    """,
                    (user_id, int(limit)),
                ).fetchall()
        return [self._row_to_drawing(r) for r in rows]

    # -- takeout export -------------------------------------------------------

    def export_user_material(
        self, user_id: str
    ) -> dict[str, list[dict[str, Any]]]:
        """Every drawing this store holds for one visitor, in the
        store's own shaped form (a takeout section's source,
        mirroring ``DevelopmentStore.export_user_material``):
        titles and marks parsed, in the order made, with NO feed
        cap (unlike ``list_drawings``), each row carrying its
        owner's id. Scoped to ``user_id``; another visitor's
        drawings are never read. An export never creates a
        database: when no database file exists the stable empty
        shape is returned without touching SQLite.
        """
        out: dict[str, list[dict[str, Any]]] = {"chalk_drawings": []}
        if not self.db_path.exists():
            return out
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT * FROM chalk_drawings
                WHERE user_id = ?
                ORDER BY created_at, rowid
                """,
                (user_id,),
            ).fetchall()
        drawings: list[dict[str, Any]] = []
        for r in rows:
            drawing = self._row_to_drawing(r)
            drawing["user_id"] = r["user_id"]
            drawings.append(drawing)
        out["chalk_drawings"] = drawings
        return out

    # -- DEC-2 derivative-closure erasure / takeout primitives --------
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
        ``CHALK_ERASURE_USER_TABLES`` (mirrors the conversation
        store's census shape): per-table row counts,
        content-bearing counts, and row ids (SQLite rowids, as
        strings). Every table here is deleted outright on
        erasure — there are no tombstone tables in this store —
        so content == tables for every table and ``actionable``
        is the total row count. READ-ONLY."""
        tables: dict[str, int] = {}
        content: dict[str, int] = {}
        ids: dict[str, list[str]] = {}
        with self._lock:
            for table in CHALK_ERASURE_USER_TABLES:
                key = CHALK_USER_KEY_COLUMNS[table]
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
        ``CHALK_ERASURE_USER_TABLES``. Outright deletion — no
        tombstones in this store. Returns per-table deleted
        counts. The closing commit routes through the store's
        boundary state, so under a caller-owned erasure boundary
        the commit is suppressed into the flow's transaction;
        outside it, it commits exactly as the store's other
        writes do."""
        counts: dict[str, int] = {}
        with self._lock:
            for table in CHALK_ERASURE_USER_TABLES:
                key = CHALK_USER_KEY_COLUMNS[table]
                cur = self._conn.execute(
                    f"DELETE FROM {table} WHERE {key} = ?", (user_id,)
                )
                counts[table] = cur.rowcount or 0
            self.boundary_state.commit(self._conn)
        return counts

    def erasure_recount(self, user_id: str) -> dict[str, int]:
        """Independent recount of everything the erase covers
        (mirrors the conversation store's recount shape):
        per-table counts over ``CHALK_ERASURE_USER_TABLES`` plus
        ``total``. A fully executed erase recounts zero
        everywhere."""
        counts: dict[str, int] = {}
        with self._lock:
            for table in CHALK_ERASURE_USER_TABLES:
                key = CHALK_USER_KEY_COLUMNS[table]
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

    # -- shape --------------------------------------------------------

    @staticmethod
    def _row_to_drawing(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "title": row["title"],
            "space": {"w": row["space_w"], "h": row["space_h"]},
            "marks": json.loads(row["marks_json"]),
            "conversation_id": row["conversation_id"],
            "subject_type": row["subject_type"],
            "subject_id": row["subject_id"],
            "user_message_id": row["user_message_id"],
            "reply_message_id": row["reply_message_id"],
            "created_at": row["created_at"],
        }

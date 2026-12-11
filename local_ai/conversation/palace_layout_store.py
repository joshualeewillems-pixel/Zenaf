"""Palace overhead layout records — persistence for the dome's
task-level plan (the hybrid packing port, 2026-11-27).

Own SQLite database (``data/palace_layout/palace_layout.db``),
following the per-domain convention (conversations, chalk,
personality, provenance) and the chalk store's shape in
particular: one connection guarded by a lock, strictly per-user
rows — every read and write is scoped by user_id, and a project
key resolves only for its owner; a foreign or nonexistent key
yields nothing, indistinguishably (PR #409 owner-isolation
discipline).

One record per (user, project): the overhead plan's layout for
that project, in the port proposal's shape — ``{version, scale,
positions: {taskId: [x, y]}, weights: {taskId: weight},
lastTransition: {reflow, steppedDown, movedRooms}, unplaced:
[{id, radius, cause}]}``. The record is derived geometry, not a
visitor record: it is written by the Palace surface only when a
layout is computed or changes, read when a project opens, and a
lost record costs one visible re-layout, never corruption. The
layout rule itself lives client-side (palaceOverheadLogic.ts);
this store validates the record's shape fail-closed and keeps
it — it never computes a layout.

The loose-tasks grouping rides under the reserved key
``loose-tasks``: it names no Vision Execution record, and the
key is still owner-scoped like any other.

Erasure note, stated plainly (the chalk store's precedent): this
store was born (2026-11-27) outside the Scope S erasure
operation — the gap was recorded here rather than silently
claimed covered — and joins the manifest under generation
delete:execute/1.10 (founder's consolidated erasure
determinations 2026-12-10 §I): a layout record holds no visitor
words — task ids, weights and coordinates only — but its rows
key to Vision Execution projects, so an erasure that deleted
the projects and left the layouts standing would orphan
derived geometry against records that no longer exist. The
classification and primitives below close that: the store's
one table erases with the account, under the same Scope S act.

Threading: one connection guarded by a lock, as with the chalk
and conversation stores.
"""

from __future__ import annotations

import json
import math
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from local_ai.identity.boundary import BoundaryState

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = REPO_ROOT / "data" / "palace_layout"
DEFAULT_DB_PATH = DATA_DIR / "palace_layout.db"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS palace_layouts (
  user_id TEXT NOT NULL,
  project_id TEXT NOT NULL,
  record_json TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  PRIMARY KEY (user_id, project_id)
);
"""

#: Bounds that keep a runaway or hostile payload out of the store:
#: a real project's plan is a few KB; 500 rooms is far beyond any
#: real project, and 256 KB is far beyond 500 rooms' geometry.
MAX_ROOMS = 500
MAX_RECORD_BYTES = 256 * 1024

_UNPLACED_CAUSES = {"PROVEN_INFEASIBLE", "SEARCH_EXHAUSTION"}

#: Erasure classification (founder's consolidated erasure
#: determinations 2026-12-10 §I — this store joins the Scope S
#: manifest under generation delete:execute/1.10): every table
#: in this store's schema, classified for selective erasure
#: through the generation-manifest mechanism. The store's one
#: table is ERASE — every row is keyed to one user (``user_id``)
#: and holds derived layout geometry for that user's own Vision
#: Execution projects (task ids, weights, coordinates — no
#: visitor words), so it erases WITH the account whose projects
#: it describes; left standing, the rows would orphan against
#: deleted projects. No row class in this store is jointly held
#: or a third party's.
PALACE_LAYOUT_ERASURE_USER_TABLES: tuple[str, ...] = ("palace_layouts",)

#: Tables retained as global (non-user) material, with the reason
#: recorded per table. NONE in this store: the one schema table
#: is per-user derived geometry, so the retained-global set is
#: empty by classification, not by omission. The governance test
#: (tests/test_erasure_generation_1_10.py) fails on any schema
#: table named in neither this mapping nor
#: ``PALACE_LAYOUT_ERASURE_USER_TABLES``.
PALACE_LAYOUT_ERASURE_RETAINED_GLOBAL_TABLES: dict[str, str] = {}

#: The user-key column per ERASE table — one mapping for the
#: census, the erase primitive, the recount and the takeout
#: export alike, so the four can never drift apart.
PALACE_LAYOUT_USER_KEY_COLUMNS: dict[str, str] = {
    table: "user_id" for table in PALACE_LAYOUT_ERASURE_USER_TABLES
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _is_finite_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def validate_layout_record(record: Any) -> dict[str, Any]:
    """The record's shape, fail-closed. Returns the record
    normalized to exactly the stored fields; raises ValueError on
    anything malformed — a bad record is refused whole, never
    partially persisted."""
    if not isinstance(record, dict):
        raise ValueError("layout record must be an object")
    version = record.get("version")
    if not isinstance(version, int) or isinstance(version, bool) or version < 1:
        raise ValueError("layout record version must be a positive integer")
    scale = record.get("scale")
    if not _is_finite_number(scale) or scale <= 0:
        raise ValueError("layout record scale must be a positive number")
    positions = record.get("positions")
    if not isinstance(positions, dict) or len(positions) > MAX_ROOMS:
        raise ValueError("layout record positions must be an object of at most 500 entries")
    clean_positions: dict[str, list[float]] = {}
    for task_id, xy in positions.items():
        if not isinstance(task_id, str) or not task_id:
            raise ValueError("layout record position keys must be task ids")
        if (
            not isinstance(xy, (list, tuple))
            or len(xy) != 2
            or not all(_is_finite_number(v) for v in xy)
        ):
            raise ValueError("layout record positions must be [x, y] number pairs")
        clean_positions[task_id] = [float(xy[0]), float(xy[1])]
    weights = record.get("weights")
    if not isinstance(weights, dict) or len(weights) > MAX_ROOMS:
        raise ValueError("layout record weights must be an object of at most 500 entries")
    clean_weights: dict[str, float] = {}
    for task_id, w in weights.items():
        if not isinstance(task_id, str) or not task_id or not _is_finite_number(w) or w <= 0:
            raise ValueError("layout record weights must be positive numbers keyed by task id")
        clean_weights[task_id] = float(w)
    transition = record.get("lastTransition")
    if not isinstance(transition, dict):
        raise ValueError("layout record lastTransition must be an object")
    reflow = transition.get("reflow")
    stepped = transition.get("steppedDown")
    moved = transition.get("movedRooms")
    if not isinstance(reflow, bool):
        raise ValueError("layout record lastTransition.reflow must be a boolean")
    if not isinstance(stepped, int) or isinstance(stepped, bool) or stepped < 0:
        raise ValueError("layout record lastTransition.steppedDown must be a non-negative integer")
    if not isinstance(moved, int) or isinstance(moved, bool) or moved < 0:
        raise ValueError("layout record lastTransition.movedRooms must be a non-negative integer")
    unplaced = record.get("unplaced")
    if not isinstance(unplaced, list) or len(unplaced) > MAX_ROOMS:
        raise ValueError("layout record unplaced must be a list of at most 500 entries")
    clean_unplaced: list[dict[str, Any]] = []
    for entry in unplaced:
        if not isinstance(entry, dict):
            raise ValueError("layout record unplaced entries must be objects")
        uid = entry.get("id")
        radius = entry.get("radius")
        cause = entry.get("cause")
        if not isinstance(uid, str) or not uid:
            raise ValueError("layout record unplaced entries need a task id")
        if not _is_finite_number(radius) or radius <= 0:
            raise ValueError("layout record unplaced entries need a positive radius")
        if cause not in _UNPLACED_CAUSES:
            raise ValueError("layout record unplaced entries need a known cause")
        clean_unplaced.append({"id": uid, "radius": float(radius), "cause": cause})
    clean = {
        "version": version,
        "scale": float(scale),
        "positions": clean_positions,
        "weights": clean_weights,
        "lastTransition": {"reflow": reflow, "steppedDown": stepped, "movedRooms": moved},
        "unplaced": clean_unplaced,
    }
    if len(json.dumps(clean)) > MAX_RECORD_BYTES:
        raise ValueError("layout record is too large")
    return clean


class PalaceLayoutStore:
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
        #: chalk and docgen stores).
        self.boundary_state = BoundaryState("palace_layout")
        with self._lock:
            self._conn.executescript(_SCHEMA)
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # -- writes -----------------------------------------------------

    def put_layout(
        self,
        *,
        user_id: str,
        project_id: str,
        record: dict[str, Any],
    ) -> dict[str, Any]:
        """Persist one project's layout record for its owner
        (upsert: the current record replaces the previous one —
        the plan keeps only the standing composition). The record
        is validated fail-closed before it is stored; the stored
        (normalized) record is returned."""
        clean = validate_layout_record(record)
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO palace_layouts (user_id, project_id, record_json, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(user_id, project_id)
                DO UPDATE SET record_json = excluded.record_json,
                              updated_at = excluded.updated_at
                """,
                (user_id, project_id, json.dumps(clean), _now_iso()),
            )
            self._conn.commit()
        return clean

    # -- reads (owner-scoped, always) --------------------------------

    # -- takeout export -------------------------------------------------------

    def export_user_material(
        self, user_id: str
    ) -> dict[str, list[dict[str, Any]]]:
        """Every layout record this store holds for one visitor,
        in the store's own shaped form (a takeout section's
        source, mirroring ``DevelopmentStore.export_user_material``):
        one entry per (visitor, project) with the layout geometry
        parsed back into its record shape. Scoped to ``user_id``;
        another visitor's layouts are never read. An export never
        creates a database: when no database file exists the
        stable empty shape is returned without touching SQLite.
        """
        out: dict[str, list[dict[str, Any]]] = {"palace_layouts": []}
        if not self.db_path.exists():
            return out
        with self._lock:
            rows = self._conn.execute(
                "SELECT user_id, project_id, record_json, updated_at "
                "FROM palace_layouts WHERE user_id = ? ORDER BY project_id",
                (user_id,),
            ).fetchall()
        out["palace_layouts"] = [
            {
                "user_id": r["user_id"],
                "project_id": r["project_id"],
                "record": json.loads(r["record_json"]),
                "updated_at": r["updated_at"],
            }
            for r in rows
        ]
        return out

    def get_layout(self, user_id: str, project_id: str) -> dict[str, Any] | None:
        """One project's layout record, for its owner only. A
        foreign or nonexistent key returns None — the two are
        indistinguishable."""
        with self._lock:
            row = self._conn.execute(
                "SELECT record_json FROM palace_layouts WHERE user_id = ? AND project_id = ?",
                (user_id, project_id),
            ).fetchone()
        if row is None:
            return None
        return json.loads(row["record_json"])

    # -- Scope S erasure primitives (generation delete:execute/1.10) --
    #
    # Store-side primitives only (founder's consolidated erasure
    # determinations 2026-12-10 §I): the generation-manifest
    # integration calls these; this store does not join any
    # standing generation here. Every primitive is scoped to
    # exactly one user; another user's rows are never read for
    # the census and never touched by erase. The census counts
    # rows only — it never parses a layout record's geometry.

    def erasure_census(self, user_id: str) -> dict[str, Any]:
        """Census of one user's material over
        ``PALACE_LAYOUT_ERASURE_USER_TABLES`` (mirrors the chalk
        store's census shape): per-table row counts,
        content-bearing counts, and row ids (SQLite rowids, as
        strings). Every table here is deleted outright on
        erasure — there are no tombstone tables in this store —
        so content == tables for every table and ``actionable``
        is the total row count. READ-ONLY: counts and rowids
        only; the stored geometry is never read or parsed."""
        tables: dict[str, int] = {}
        content: dict[str, int] = {}
        ids: dict[str, list[str]] = {}
        with self._lock:
            for table in PALACE_LAYOUT_ERASURE_USER_TABLES:
                key = PALACE_LAYOUT_USER_KEY_COLUMNS[table]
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
        table in ``PALACE_LAYOUT_ERASURE_USER_TABLES``. Outright
        deletion — no tombstones in this store. Returns per-table
        deleted counts. The closing commit routes through the
        store's boundary state, so under a caller-owned erasure
        boundary the commit is suppressed into the flow's
        transaction; outside it, it commits exactly as the
        store's other writes do."""
        counts: dict[str, int] = {}
        with self._lock:
            for table in PALACE_LAYOUT_ERASURE_USER_TABLES:
                key = PALACE_LAYOUT_USER_KEY_COLUMNS[table]
                cur = self._conn.execute(
                    f"DELETE FROM {table} WHERE {key} = ?", (user_id,)
                )
                counts[table] = cur.rowcount or 0
            self.boundary_state.commit(self._conn)
        return counts

    def erasure_recount(self, user_id: str) -> dict[str, int]:
        """Independent recount of everything the erase covers
        (mirrors the chalk store's recount shape): per-table
        counts over ``PALACE_LAYOUT_ERASURE_USER_TABLES`` plus
        ``total``. A fully executed erase recounts zero
        everywhere."""
        counts: dict[str, int] = {}
        with self._lock:
            for table in PALACE_LAYOUT_ERASURE_USER_TABLES:
                key = PALACE_LAYOUT_USER_KEY_COLUMNS[table]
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

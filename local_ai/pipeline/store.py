"""Pipeline-local storage: journal entries, taste observations/profiles, and
narrative-marker precision stats.

The artifact registry itself lives in `local_ai.provenance`; this store
holds pipeline working state. Journal entries are ALSO registered as
`journal_entry` artifacts in the provenance registry (private by default)
so the story→entry link is walkable in the lineage view — `artifact_id`
here points at that record.

Erasure: this store joins the Scope S manifest under generation
delete:execute/1.10 (founder's consolidated erasure determinations
2026-12-10 §I). The journal entries are the visitor's own primary
words — the coverage statements through coverage/9 disclosed them
as not reached, with a separate journal action recorded as being
prepared; the /1.10 generation supersedes that commitment by
including this store in the same act, so the entry text and its
registry twin now erase in one operation. The classification
below is at table grain: the per-user tables erase; the one
global table (``marker_stats``) is retained under the governed
exception recorded in ``PIPELINE_ERASURE_RETAINED_GLOBAL_TABLES``.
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
from local_ai.presence_ingest.store import PresenceStore

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = REPO_ROOT / "data" / "pipeline"
DEFAULT_DB_PATH = DATA_DIR / "pipeline.db"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS journal_entries (
    entry_id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    text TEXT NOT NULL,
    created_at TEXT NOT NULL,
    source_hash TEXT NOT NULL,
    artifact_id TEXT,
    suggested_at TEXT,
    suggested_marker TEXT,
    suggested_modality TEXT,
    suggestion_copy TEXT,
    dismissed INTEGER NOT NULL DEFAULT 0,
    storified INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_journal_user ON journal_entries(user_id, created_at);
-- NOTE: taste_observations was consolidated into the canonical
-- TrainingSignal store (kind="taste_observation"); the table is no longer
-- created. Pre-existing tables are imported by
-- local_ai.presence_ingest.migrate.migrate_taste_observations.
CREATE TABLE IF NOT EXISTS taste_profiles (
    user_id TEXT PRIMARY KEY,
    shaped INTEGER NOT NULL DEFAULT 0,
    summary TEXT NOT NULL DEFAULT '',
    style_anchors TEXT NOT NULL DEFAULT '[]',
    tools TEXT NOT NULL DEFAULT '[]',
    modalities TEXT NOT NULL DEFAULT '[]',
    observation_count INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT
);
CREATE TABLE IF NOT EXISTS marker_stats (
    marker TEXT PRIMARY KEY,
    suggestions INTEGER NOT NULL DEFAULT 0,
    accepts INTEGER NOT NULL DEFAULT 0
);
"""


#: Erasure classification (founder's consolidated erasure
#: determinations 2026-12-10 §I — this store joins the Scope S
#: manifest under generation delete:execute/1.10): every table
#: this store's schema can hold, classified for selective
#: erasure through the generation-manifest mechanism. The
#: per-user tables are ERASE — ``journal_entries`` (the user's
#: own primary words, with their suggestion record) and
#: ``taste_profiles`` (the derived per-user taste profile) are
#: keyed to one user (``user_id``) and erase with the account.
#: ``taste_observations`` is classified defensively: the table
#: is no longer created (its rows were consolidated into the
#: canonical TrainingSignal store, whose own store erases under
#: the presence step) and survives only in pre-consolidation
#: databases, where its rows are still the user's own words —
#: so where the table exists it erases too, and where it does
#: not the primitives read it as empty. No row class in the
#: ERASE tables is jointly held or a third party's.
PIPELINE_ERASURE_USER_TABLES: tuple[str, ...] = (
    "journal_entries",
    "taste_profiles",
    "taste_observations",
)

#: Tables retained as global (non-user) material, with the basis
#: and scope recorded per table. ONE in this store:
#: ``marker_stats`` — retained under the founder's §II
#: determination (2026-12-10), whose gate the aggregation path
#: establishes from the code: the table's only writer is
#: ``PipelineStore.record_suggestion``, an irreversible global
#: increment (suggestions / accepts) whose marker argument
#: reaches it from exactly one source — the fixed four-marker
#: vocabulary of ``local_ai.pipeline.markers`` (``heros_journey``,
#: ``punchline``, ``emotional_charge``, ``visual_specificity``),
#: code-level constants chosen by deterministic heuristics over
#: an entry's text, never supplied by a user, a route, or the
#: entry itself. The table carries no user column, no timestamp,
#: and no entry reference; no reader joins it to any user or
#: entry; and its counters are sums that cannot be decomposed
#: into individual contributions. The aggregates therefore
#: carry no individual identifiers, no user-specific
#: associations, and no recoverable individual contributions,
#: and no material in them requires derivative closure. SCOPE:
#: this retention covers exactly the four markers' two counters
#: in this table — nothing else in the store is retained, and
#: any change to what the counters count (a new writer, a
#: user-supplied marker, a per-user dimension) voids this
#: classification and requires re-determination. The governance
#: test (tests/test_erasure_generation_1_10.py) fails on any
#: schema table named in neither this mapping nor
#: ``PIPELINE_ERASURE_USER_TABLES``.
PIPELINE_ERASURE_RETAINED_GLOBAL_TABLES: dict[str, str] = {
    "marker_stats": (
        "retained-global aggregate (founder's determinations "
        "2026-12-10 §II): global suggestion/accept counters over "
        "the fixed four-marker code vocabulary; no user key, no "
        "entry reference, irreversible increments — no individual "
        "identifiers, user-specific associations, or recoverable "
        "individual contributions"
    ),
}

#: The user-key column per ERASE table — one mapping for the
#: census, the erase primitive, and the recount alike, so the
#: three can never drift apart.
PIPELINE_USER_KEY_COLUMNS: dict[str, str] = {
    table: "user_id" for table in PIPELINE_ERASURE_USER_TABLES
}

#: ERASE tables a current database may legitimately not hold
#: (see the classification above): the primitives treat a
#: missing one as empty rather than failing.
_PIPELINE_OPTIONAL_TABLES: frozenset[str] = frozenset({"taste_observations"})


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _new_id() -> str:
    return uuid.uuid4().hex


class PipelineStore:
    """SQLite-backed pipeline state.

    Taste observations are training data: they live in the canonical
    TrainingSignal store (see local_ai.presence_ingest), not here.
    taste_profiles is derived working state and stays local.
    """

    def __init__(
        self,
        db_path: Path | str | None = None,
        presence_store: PresenceStore | None = None,
    ) -> None:
        self._db_path_explicit = db_path is not None
        self.db_path = Path(db_path) if db_path else DEFAULT_DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._presence_store = presence_store
        self._owned_signals: PresenceStore | None = None
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        #: Boundary participation for the Scope S erasure flow:
        #: the flow stands a caller-owned boundary on this state
        #: for the erasure step; with no boundary standing, the
        #: state's commit passes through untouched (mirrors the
        #: chalk and docgen stores).
        self.boundary_state = BoundaryState("pipeline")
        with self._lock:
            self._conn.executescript(_SCHEMA)
            self._conn.commit()

    def _signals(self) -> PresenceStore:
        if self._presence_store is not None:
            return self._presence_store
        if self._owned_signals is None:
            if self._db_path_explicit:
                # A path-scoped store must stay scoped: falling back to the
                # global canonical signals DB here would leak shared state
                # into (and out of) an otherwise isolated store — the
                # pipeline tests' tmp_path stores observed each other's and
                # the repo's accumulated taste observations that way.
                # Default construction (production) is unaffected and keeps
                # reading the canonical store.
                self._owned_signals = PresenceStore(self.db_path.parent / "signals.db")
            else:
                self._owned_signals = PresenceStore()
        return self._owned_signals

    def close(self) -> None:
        with self._lock:
            self._conn.close()
            if self._owned_signals is not None:
                self._owned_signals.close()
                self._owned_signals = None

    # -- journal entries ----------------------------------------------------

    def create_entry(
        self, user_id: str, text: str, source_hash: str, artifact_id: str | None = None
    ) -> dict[str, Any]:
        if not isinstance(user_id, str) or not user_id.strip():
            raise ValueError("user_id must be a non-empty string")
        entry_id = _new_id()
        now = _now_iso()
        with self._lock:
            self._conn.execute(
                """INSERT INTO journal_entries
                   (entry_id, user_id, text, created_at, source_hash, artifact_id)
                   VALUES (?,?,?,?,?,?)""",
                (entry_id, user_id, text, now, source_hash, artifact_id),
            )
            self._conn.commit()
        return self.get_entry(entry_id)

    def get_entry(self, entry_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM journal_entries WHERE entry_id = ?", (entry_id,)
            ).fetchone()
        return dict(row) if row else None

    def get_entry_by_artifact_id(
        self, artifact_id: str
    ) -> dict[str, Any] | None:
        """Find a journal entry via its registry artifact id.

        Added for the S4 tier migration: a story artifact links to its
        source entry's artifact, and the migration must recover the
        entry text to re-verify the story's key line. Additive lookup;
        no existing behavior changes.
        """
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM journal_entries WHERE artifact_id = ?",
                (artifact_id,),
            ).fetchone()
        return dict(row) if row else None

    def list_entries(self, user_id: str, limit: int = 50) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                """SELECT * FROM journal_entries WHERE user_id = ?
                   ORDER BY created_at DESC LIMIT ?""",
                (user_id, limit),
            ).fetchall()
        return [dict(r) for r in rows]

    def update_entry(self, entry_id: str, **fields: Any) -> dict[str, Any] | None:
        allowed = {
            "artifact_id", "suggested_at", "suggested_marker", "suggested_modality",
            "suggestion_copy", "dismissed", "storified",
        }
        updates = {k: v for k, v in fields.items() if k in allowed}
        if "dismissed" in updates:
            updates["dismissed"] = int(bool(updates["dismissed"]))
        if "storified" in updates:
            updates["storified"] = int(bool(updates["storified"]))
        if not updates:
            return self.get_entry(entry_id)
        set_clause = ", ".join(f"{k} = ?" for k in updates)
        with self._lock:
            self._conn.execute(
                f"UPDATE journal_entries SET {set_clause} WHERE entry_id = ?",
                (*updates.values(), entry_id),
            )
            self._conn.commit()
        return self.get_entry(entry_id)

    # -- taste ----------------------------------------------------------------
    # Observations are canonical training signals (kind="taste_observation");
    # the old taste_observations table is read-only legacy for migration.

    def add_taste_observation(
        self, user_id: str, question: str, answer: str
    ) -> dict[str, Any]:
        from local_ai.pipeline.taste import taste_observation_signal

        store = self._signals()
        _migrate_observations(store, self.db_path)
        obs_id = _new_id()
        now = _now_iso()
        signal = taste_observation_signal(
            obs_id=obs_id, user_id=user_id, question=question, answer=answer
        )
        store.save_candidate_signals([signal])
        return {
            "obs_id": obs_id,
            "user_id": user_id,
            "question": question,
            "answer": answer,
            "created_at": now,
        }

    def count_observations(self, user_id: str) -> int:
        store = self._signals()
        _migrate_observations(store, self.db_path)
        return store.count_signals_by_kind("taste_observation", actor=user_id)

    def list_observations(self, user_id: str, limit: int = 20) -> list[dict[str, Any]]:
        store = self._signals()
        _migrate_observations(store, self.db_path)
        signals = store.list_signals_by_kind(
            "taste_observation", actor=user_id, limit=limit
        )
        out = []
        for s in signals:
            obs_id = s.signal_id
            if obs_id.startswith("taste:"):
                obs_id = obs_id[len("taste:"):]
            out.append(
                {
                    "obs_id": obs_id,
                    "user_id": s.actor,
                    "question": (s.provenance or {}).get("question", ""),
                    "answer": s.summary.split(" -> ", 1)[-1]
                    if " -> " in s.summary
                    else s.summary,
                    "created_at": datetime.fromtimestamp(
                        s.ts_ms / 1000, tz=timezone.utc
                    ).isoformat(),
                }
            )
        return out

    def get_taste_profile(self, user_id: str) -> dict[str, Any]:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM taste_profiles WHERE user_id = ?", (user_id,)
            ).fetchone()
        if row is None:
            return {
                "user_id": user_id,
                "shaped": False,
                "summary": "",
                "style_anchors": [],
                "tools": [],
                "modalities": [],
                "observation_count": 0,
                "updated_at": None,
            }
        d = dict(row)
        d["shaped"] = bool(d["shaped"])
        for key in ("style_anchors", "tools", "modalities"):
            try:
                d[key] = json.loads(d[key] or "[]")
            except (json.JSONDecodeError, TypeError):
                d[key] = []
        return d

    def save_taste_profile(
        self,
        user_id: str,
        *,
        summary: str = "",
        style_anchors: list[str] | None = None,
        tools: list[str] | None = None,
        modalities: list[str] | None = None,
        observation_count: int = 0,
    ) -> dict[str, Any]:
        if not isinstance(user_id, str) or not user_id.strip():
            raise ValueError("user_id must be a non-empty string")
        now = _now_iso()
        shaped = int(bool(summary or style_anchors or tools or modalities))
        with self._lock:
            self._conn.execute(
                """INSERT INTO taste_profiles
                   (user_id, shaped, summary, style_anchors, tools, modalities,
                    observation_count, updated_at)
                   VALUES (?,?,?,?,?,?,?,?)
                   ON CONFLICT(user_id) DO UPDATE SET
                     shaped=excluded.shaped, summary=excluded.summary,
                     style_anchors=excluded.style_anchors, tools=excluded.tools,
                     modalities=excluded.modalities,
                     observation_count=excluded.observation_count,
                     updated_at=excluded.updated_at""",
                (
                    user_id, shaped, summary,
                    json.dumps(style_anchors or []),
                    json.dumps(tools or []),
                    json.dumps(modalities or []),
                    observation_count, now,
                ),
            )
            self._conn.commit()
        return self.get_taste_profile(user_id)

    # -- marker stats -----------------------------------------------------------

    def record_suggestion(self, marker: str, accepted: bool) -> dict[str, int]:
        """Per-marker precision tracking: suggestions shown vs. accepted.

        Call with accepted=False on dismiss, accepted=True when a suggested
        entry gets storified. Cheap tuning signal — no model involved.
        """
        with self._lock:
            self._conn.execute(
                """INSERT INTO marker_stats (marker, suggestions, accepts)
                   VALUES (?, 1, ?)
                   ON CONFLICT(marker) DO UPDATE SET
                     suggestions = suggestions + 1,
                     accepts = accepts + excluded.accepts""",
                (marker, 1 if accepted else 0),
            )
            self._conn.commit()
            row = self._conn.execute(
                "SELECT suggestions, accepts FROM marker_stats WHERE marker = ?",
                (marker,),
            ).fetchone()
        return {"suggestions": row["suggestions"], "accepts": row["accepts"]}

    def marker_precision(self, marker: str) -> float | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT suggestions, accepts FROM marker_stats WHERE marker = ?",
                (marker,),
            ).fetchone()
        if row is None or row["suggestions"] < 5:
            return None  # not enough data to judge
        return row["accepts"] / row["suggestions"]

    # -- Scope S erasure primitives (generation delete:execute/1.10) --
    #
    # Store-side primitives only (founder's consolidated erasure
    # determinations 2026-12-10 §I): the generation-manifest
    # integration calls these; this store does not join any
    # standing generation here. Every primitive is scoped to
    # exactly one user; another user's rows are never read for
    # the census and never touched by erase. The census counts
    # rows only — it never reads journal text. The retained
    # global table (``marker_stats``) is never touched by any
    # primitive here: it is outside the erase classification by
    # the governed exception recorded in
    # ``PIPELINE_ERASURE_RETAINED_GLOBAL_TABLES``.

    def _erasure_table_present(self, table: str) -> bool:
        """Whether a classified table exists in THIS database
        (the legacy ``taste_observations`` table survives only in
        pre-consolidation databases). Caller holds the lock."""
        if table not in _PIPELINE_OPTIONAL_TABLES:
            return True
        row = self._conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name = ?",
            (table,),
        ).fetchone()
        return row is not None

    def erasure_census(self, user_id: str) -> dict[str, Any]:
        """Census of one user's material over
        ``PIPELINE_ERASURE_USER_TABLES`` (mirrors the docgen
        store's census shape): per-table row counts,
        content-bearing counts, and row ids (SQLite rowids, as
        strings). Every ERASE table here is deleted outright on
        erasure — there are no tombstone tables in this store —
        so content == tables for every table and ``actionable``
        is the total row count. READ-ONLY: counts and rowids
        only; journal text is never read, and the retained
        ``marker_stats`` table is not part of the census."""
        tables: dict[str, int] = {}
        content: dict[str, int] = {}
        ids: dict[str, list[str]] = {}
        with self._lock:
            for table in PIPELINE_ERASURE_USER_TABLES:
                if not self._erasure_table_present(table):
                    tables[table] = 0
                    content[table] = 0
                    ids[table] = []
                    continue
                key = PIPELINE_USER_KEY_COLUMNS[table]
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
        table in ``PIPELINE_ERASURE_USER_TABLES`` — the journal
        entries themselves (the user's own primary words, whose
        provenance-registry twins the same operation's registry
        step erases) and the derived taste profile. The retained
        ``marker_stats`` aggregates are NOT touched (governed
        exception, §II). Outright deletion — no tombstones in
        this store. Returns per-table deleted counts. The
        closing commit routes through the store's boundary
        state, so under a caller-owned erasure boundary the
        commit is suppressed into the flow's transaction;
        outside it, it commits exactly as the store's other
        writes do."""
        counts: dict[str, int] = {}
        with self._lock:
            for table in PIPELINE_ERASURE_USER_TABLES:
                if not self._erasure_table_present(table):
                    counts[table] = 0
                    continue
                key = PIPELINE_USER_KEY_COLUMNS[table]
                cur = self._conn.execute(
                    f"DELETE FROM {table} WHERE {key} = ?", (user_id,)
                )
                counts[table] = cur.rowcount or 0
            self.boundary_state.commit(self._conn)
        return counts

    def erasure_recount(self, user_id: str) -> dict[str, int]:
        """Independent recount of everything the erase covers
        (mirrors the docgen store's recount shape): per-table
        counts over ``PIPELINE_ERASURE_USER_TABLES`` plus
        ``total``. A fully executed erase recounts zero
        everywhere. The retained ``marker_stats`` table is not
        part of the recount."""
        counts: dict[str, int] = {}
        with self._lock:
            for table in PIPELINE_ERASURE_USER_TABLES:
                if not self._erasure_table_present(table):
                    counts[table] = 0
                    continue
                key = PIPELINE_USER_KEY_COLUMNS[table]
                counts[table] = int(
                    self._conn.execute(
                        f"SELECT COUNT(*) AS n FROM {table} WHERE {key} = ?",
                        (user_id,),
                    ).fetchone()["n"]
                )
        counts["total"] = sum(counts.values())
        return counts

    def vacuum(self) -> None:
        """File hygiene after erasure (mirrors the docgen and
        chalk stores): reclaimed pages stop carrying deleted
        bytes in THIS file — the journal text included."""
        with self._lock:
            self.boundary_state.commit(self._conn)
            self._conn.execute("VACUUM")


def _migrate_observations(signals: PresenceStore, pipeline_db_path) -> None:
    """Lazily import legacy taste_observations rows once per store path."""
    from local_ai.presence_ingest import migrate as _migrate

    _migrate.ensure_migrated(signals, pipeline_db_path=pipeline_db_path)

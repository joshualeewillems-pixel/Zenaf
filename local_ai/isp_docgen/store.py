"""Durable store for the ISP Document Generator workspace.

SQLite, following the YouProfileStore conventions (one shared DB file
under ``data/isp_docgen/``, rows owner-scoped by user_id, thread-locked
connection).

What belongs here (and ONLY here):
- projects — the founder's roster: one row per person-document in
  progress (his own label for the person + the services in play).
- inputs — uploaded material AFTER the capture wash: the washed text,
  the wash trace (counts/classes only) and a pointer to its token map.
  Refused inputs keep only their refusal reasons + trace — no payload.
  ORIGINALS ARE NEVER STORED (see the package docstring).
- token_maps — the opaque-token maps, one per washed piece of material
  (document-scoped, the washing capability's discipline). Server-side
  only: routes never serialize a map to a client.
- drafts — the generated documents, stored WASHED (structured sections
  + questions, the prototype's sidecar shape). Restoration happens at
  read/export time, server-side.
- messages — the discussion thread, stored WASHED (founder messages are
  washed at capture like any other material; system replies are
  generated from washed context and stored as generated).

What NEVER belongs here: original uploaded text, original discussion
text, anything from another account.
"""
from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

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
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS drafts (
    project_id TEXT NOT NULL,
    service TEXT NOT NULL,
    sections_json TEXT NOT NULL DEFAULT '[]',
    questions_json TEXT NOT NULL DEFAULT '{}',
    origin TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL,
    PRIMARY KEY (project_id, service)
);
CREATE TABLE IF NOT EXISTS messages (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    role TEXT NOT NULL,                 -- 'founder' | 'system'
    washed_text TEXT NOT NULL,
    map_id TEXT,
    created_at TEXT NOT NULL
);
"""

INPUT_TYPES = ("prev-isp", "observations", "coach-note", "client-info", "other")


def _iso_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _new_id() -> str:
    return uuid.uuid4().hex


class DocGenStore:
    """Owner-scoped durable store for docgen working papers."""

    def __init__(self, db_path: Path | str | None = None) -> None:
        self.db_path = Path(db_path) if db_path else DEFAULT_DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.executescript(_SCHEMA)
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

    def delete_project(self, user_id: str, project_id: str) -> bool:
        if self.get_project(user_id, project_id) is None:
            return False
        with self._lock:
            for table in ("inputs", "drafts", "messages", "token_maps"):
                self._conn.execute(f"DELETE FROM {table} WHERE project_id = ?",
                                   (project_id,))
            self._conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))
            self._conn.commit()
        return True

    def touch_project(self, project_id: str) -> None:
        with self._lock:
            self._conn.execute("UPDATE projects SET updated_at = ? WHERE id = ?",
                               (_iso_now(), project_id))
            self._conn.commit()

    # -- token maps ------------------------------------------------------
    def add_token_map(self, project_id: str, map_json: dict) -> str:
        mid = _new_id()
        with self._lock:
            self._conn.execute(
                "INSERT INTO token_maps (id, project_id, map_json, created_at)"
                " VALUES (?, ?, ?, ?)",
                (mid, project_id, json.dumps(map_json), _iso_now()),
            )
            self._conn.commit()
        return mid

    def get_token_map_json(self, map_id: Optional[str]) -> Optional[dict]:
        if not map_id:
            return None
        with self._lock:
            row = self._conn.execute(
                "SELECT map_json FROM token_maps WHERE id = ?", (map_id,)
            ).fetchone()
        return json.loads(row["map_json"]) if row else None

    def list_project_map_jsons(self, project_id: str) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT map_json FROM token_maps WHERE project_id = ?"
                " ORDER BY created_at, rowid",
                (project_id,),
            ).fetchall()
        return [json.loads(r["map_json"]) for r in rows]

    # -- inputs ----------------------------------------------------------
    def add_input(self, project_id: str, *, filename: str, input_type: str,
                  period: str, source: str, historical: bool, status: str,
                  refusal_reasons: list[str], washed_text: Optional[str],
                  map_id: Optional[str], trace: dict) -> dict:
        iid = _new_id()
        with self._lock:
            self._conn.execute(
                "INSERT INTO inputs (id, project_id, filename, input_type,"
                " period, source, historical, status, refusal_reasons_json,"
                " washed_text, map_id, trace_json, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (iid, project_id, filename, input_type, period, source,
                 1 if historical else 0, status,
                 json.dumps(refusal_reasons), washed_text, map_id,
                 json.dumps(trace), _iso_now()),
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
                   questions: dict, origin: str) -> dict:
        with self._lock:
            self._conn.execute(
                "INSERT INTO drafts (project_id, service, sections_json,"
                " questions_json, origin, updated_at) VALUES (?, ?, ?, ?, ?, ?)"
                " ON CONFLICT(project_id, service) DO UPDATE SET"
                " sections_json = excluded.sections_json,"
                " questions_json = excluded.questions_json,"
                " origin = excluded.origin,"
                " updated_at = excluded.updated_at",
                (project_id, service, json.dumps(sections),
                 json.dumps(questions), origin, _iso_now()),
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
            "updated_at": row["updated_at"],
        }

    # -- messages ----------------------------------------------------------
    def add_message(self, project_id: str, *, role: str, washed_text: str,
                    map_id: Optional[str] = None) -> dict:
        mid = _new_id()
        with self._lock:
            self._conn.execute(
                "INSERT INTO messages (id, project_id, role, washed_text,"
                " map_id, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (mid, project_id, role, washed_text, map_id, _iso_now()),
            )
            self._conn.commit()
        self.touch_project(project_id)
        return {"id": mid, "project_id": project_id, "role": role,
                "washed_text": washed_text, "map_id": map_id}

    def list_messages(self, project_id: str) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM messages WHERE project_id = ?"
                " ORDER BY created_at, rowid",
                (project_id,),
            ).fetchall()
        return [{"id": r["id"], "project_id": r["project_id"], "role": r["role"],
                 "washed_text": r["washed_text"], "map_id": r["map_id"],
                 "created_at": r["created_at"]} for r in rows]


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
        "created_at": row["created_at"],
    }

"""
SQLite pragma regression tests.

Never open or verify pragmas against the production vision_execution.db
here — use tmp_path-only files so tests cannot corrupt or lock real data.

History: this file also covered the clinic intake mirror's
``open_mirror_sqlite`` until PR #112 (7cedfbb, 2026-10-16) removed the
``local_ai/intake`` package per founder approval; that parametrize case
was removed with the orphaned intake tests (Workstream B baseline,
2026-12-07). The vision_execution opener below is the surviving half.
"""

from __future__ import annotations

from pathlib import Path

from local_ai.vision_execution.storage import open_sqlite_with_ve_pragmas


def _assert_wal_and_busy(conn) -> None:
    journal = conn.execute("PRAGMA journal_mode").fetchone()[0]
    assert str(journal).lower() == "wal"
    busy = conn.execute("PRAGMA busy_timeout").fetchone()[0]
    assert busy == 5000


def test_sqlite_pragmas_wal_and_busy_timeout(tmp_path: Path) -> None:
    # Do not point this at repo vision_execution.db — only tmp_path files.
    db = tmp_path / "ve_pragma_test.db"
    conn = open_sqlite_with_ve_pragmas(db)
    try:
        _assert_wal_and_busy(conn)
    finally:
        conn.close()

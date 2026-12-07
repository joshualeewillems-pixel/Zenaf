"""Takeout accommodation — the permission state and receipts
family (DEC-1 consent preservation, founder's ruling 2026-12-07).

Preservation and exportability are independent properties: the
visitor's current permission state (``user_permissions_settings``)
and their stance-history receipts
(``user_permission_stance_history``) are exportable through the
takeout's ``vision_execution`` section as the ``permission_state``
/ ``permission_receipts`` families, composed directly from the
tables — whatever their erasure classification is. Verified:

- presence and shape: the state is the stored row byte-for-byte;
  the receipts are the full history in stored order; the covered
  export is unchanged (the settings family stays held out of it);
- the distinction: current state only under ``permission_state``,
  history only under ``permission_receipts`` — a granted-then-
  withdrawn stance exports as a withdrawn state plus its receipt
  rows, never as a granted state reconstructed from receipts;
- owner scoping: a second user's row and receipts never appear;
- absence as absence: no row -> ``None`` / ``[]``; no database
  file -> the stable empty shape, and no file is created;
- exporting grants nothing: the export is read-only — every row
  of both tables is byte-identical before and after;
- independence: the accommodation changes no erasure behaviour —
  census, wipe, and recount over the covered set are exactly
  what they were without it.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

USER = "accommodation-owner"
OTHER = "accommodation-other"
TS0 = "2026-12-01T00:00:00+00:00"
TS1 = "2026-12-02T00:00:00+00:00"
TS2 = "2026-12-03T00:00:00+00:00"


def _ve_conn(path: Path) -> sqlite3.Connection:
    from local_ai.vision_execution import storage as S

    conn = S.open_sqlite_with_ve_pragmas(path, check_same_thread=False)
    S.init_db(conn)
    return conn


def _ins(conn: sqlite3.Connection, table: str, **cols) -> None:
    names = ", ".join(cols)
    marks = ", ".join("?" for _ in cols)
    conn.execute(
        f"INSERT INTO {table} ({names}) VALUES ({marks})",
        tuple(cols.values()),
    )


def _seed_permissions(conn: sqlite3.Connection) -> None:
    """The owner granted, then withdrew; the other user stands
    granted. Receipts record both of the owner's events."""
    _ins(
        conn,
        "user_permissions_settings",
        user_id=USER,
        consent_given=0,
        consent_version="permissions-v2",
        consent_at=TS0,
        permissions_json='{"steward_derivation": false}',
        updated_at=TS2,
    )
    _ins(
        conn,
        "user_permissions_settings",
        user_id=OTHER,
        consent_given=1,
        consent_version="permissions-v2",
        consent_at=TS0,
        permissions_json='{"steward_derivation": true}',
        updated_at=TS0,
    )
    _ins(
        conn,
        "user_permission_stance_history",
        user_id=USER,
        capability="steward_derivation",
        row_key="default",
        old_stance=None,
        new_stance="granted",
        surface="settings",
        changed_at=TS0,
    )
    _ins(
        conn,
        "user_permission_stance_history",
        user_id=USER,
        capability="steward_derivation",
        row_key="default",
        old_stance="granted",
        new_stance="withdrawn",
        surface="settings",
        changed_at=TS1,
    )
    _ins(
        conn,
        "user_permission_stance_history",
        user_id=OTHER,
        capability="steward_derivation",
        row_key="default",
        old_stance=None,
        new_stance="granted",
        surface="settings",
        changed_at=TS0,
    )
    conn.commit()


def _stored_row(conn: sqlite3.Connection, user_id: str) -> dict | None:
    row = conn.execute(
        "SELECT * FROM user_permissions_settings WHERE user_id = ?",
        (user_id,),
    ).fetchone()
    return dict(row) if row is not None else None


def _stored_receipts(conn: sqlite3.Connection, user_id: str) -> list[dict]:
    return [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM user_permission_stance_history "
            "WHERE user_id = ? ORDER BY rowid",
            (user_id,),
        ).fetchall()
    ]


def _dump_permission_tables(conn: sqlite3.Connection) -> str:
    state = [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM user_permissions_settings ORDER BY rowid"
        ).fetchall()
    ]
    receipts = [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM user_permission_stance_history ORDER BY rowid"
        ).fetchall()
    ]
    return json.dumps({"state": state, "receipts": receipts}, sort_keys=True)


# ---------------------------------------------------------------------------
# The store primitive
# ---------------------------------------------------------------------------


def test_permission_export_presence_shape_and_stored_order(tmp_path):
    from local_ai.vision_execution import storage as S

    conn = _ve_conn(tmp_path / "ve.db")
    try:
        _seed_permissions(conn)
        out = S.export_permission_material(USER, conn)

        # The state is the stored row, byte-for-byte, as one object.
        assert out["permission_state"] == _stored_row(conn, USER)
        # The receipts are the full history, in stored order, each
        # row as stored.
        assert out["permission_receipts"] == _stored_receipts(conn, USER)
        assert [r["new_stance"] for r in out["permission_receipts"]] == [
            "granted",
            "withdrawn",
        ]
    finally:
        conn.close()


def test_permission_export_distinction_state_vs_receipts(tmp_path):
    from local_ai.vision_execution import storage as S

    conn = _ve_conn(tmp_path / "ve.db")
    try:
        _seed_permissions(conn)
        out = S.export_permission_material(USER, conn)

        # Granted then withdrawn: the current state stands
        # withdrawn; the grant survives only as a receipt — never
        # as a granted state reconstructed from receipts.
        assert out["permission_state"]["consent_given"] == 0
        assert len(out["permission_receipts"]) == 2
        assert out["permission_receipts"][0]["new_stance"] == "granted"
        assert out["permission_receipts"][1]["new_stance"] == "withdrawn"
        # The state object is the settings row, not a history row:
        # it carries the row's own fields and no receipt fields.
        assert "permissions_json" in out["permission_state"]
        assert "new_stance" not in out["permission_state"]
        for receipt in out["permission_receipts"]:
            assert "permissions_json" not in receipt
    finally:
        conn.close()


def test_permission_export_owner_scoping(tmp_path):
    from local_ai.vision_execution import storage as S

    conn = _ve_conn(tmp_path / "ve.db")
    try:
        _seed_permissions(conn)
        out = S.export_permission_material(USER, conn)
        assert out["permission_state"]["user_id"] == USER
        assert {r["user_id"] for r in out["permission_receipts"]} == {USER}

        other_out = S.export_permission_material(OTHER, conn)
        assert other_out["permission_state"] == _stored_row(conn, OTHER)
        assert other_out["permission_state"]["consent_given"] == 1
        assert len(other_out["permission_receipts"]) == 1

        blob = json.dumps(out)
        assert OTHER not in blob
    finally:
        conn.close()


def test_permission_export_absence_as_absence(tmp_path):
    from local_ai.vision_execution import storage as S

    conn = _ve_conn(tmp_path / "ve.db")
    try:
        _seed_permissions(conn)
        out = S.export_permission_material("no-such-user", conn)
        assert out == {"permission_state": None, "permission_receipts": []}
    finally:
        conn.close()


def test_permission_export_no_database_no_create(tmp_path, monkeypatch):
    from local_ai.vision_execution import storage as S

    missing = tmp_path / "vision_execution.db"
    monkeypatch.setattr(S, "_DB_PATH", missing)
    out = S.export_permission_material(USER)
    assert out == {"permission_state": None, "permission_receipts": []}
    assert not missing.exists()


def test_permission_export_grants_nothing_and_writes_nothing(tmp_path):
    from local_ai.vision_execution import storage as S

    conn = _ve_conn(tmp_path / "ve.db")
    try:
        _seed_permissions(conn)
        before = _dump_permission_tables(conn)
        S.export_permission_material(USER, conn)
        S.export_permission_material(OTHER, conn)
        after = _dump_permission_tables(conn)
        # Exporting is a pure read: no grant, no restoration, no
        # expansion — and no normalize-on-read write either. The
        # withdrawn state stays withdrawn, byte-for-byte.
        assert after == before
    finally:
        conn.close()


def test_accommodation_leaves_erasure_behaviour_unchanged(tmp_path):
    from local_ai.vision_execution import storage as S

    conn = _ve_conn(tmp_path / "ve.db")
    try:
        _seed_permissions(conn)
        # The covered export is untouched by the accommodation:
        # its family set is exactly VE_TAKEOUT_EXPORT_TABLES, the
        # settings family is never one of them, and the stance
        # history rides it exactly while — and only while — the
        # standing classification counts it covered. (On current
        # main that is the case: 27 families, receipts included.
        # The consent-preservation amendment reclassifies both
        # tables as preserved; this pin is written against the
        # standing classification, whichever it is, because the
        # accommodation's claim is invariance, not a frozen
        # classification.)
        covered = S.export_user_material(USER, conn)
        assert set(covered) == set(S.VE_TAKEOUT_EXPORT_TABLES)
        assert "user_permissions_settings" not in covered
        assert "user_permissions_settings" not in S.VE_TAKEOUT_EXPORT_TABLES
        history_covered = "user_permission_stance_history" in covered
        assert history_covered == (
            "user_permission_stance_history" in S.ERASURE_COVERED_TABLES
        )
        if history_covered:
            assert [
                r["id"] for r in covered["user_permission_stance_history"]
            ] == [r["id"] for r in _stored_receipts(conn, USER)]

        # Census, wipe, and recount treat the two permission
        # tables exactly as the standing classification dictates —
        # the export primitive changed none of it. Covered: they
        # are counted and wiped like any covered family.
        # Preserved (post-amendment): they are never targeted and
        # survive byte-identical.
        settings_before = _stored_row(conn, USER)
        receipts_before = _stored_receipts(conn, USER)
        census = S.ve_erasure_census(conn, USER)
        counts = S.ve_erasure_wipe(conn, USER)
        recount = S.ve_erasure_recount(conn, USER)
        if "user_permissions_settings" in S.ERASURE_COVERED_TABLES:
            assert census["user_permissions_settings"] == 1
            assert census["user_permission_stance_history"] == 2
            assert counts["user_permissions_settings"] == 1
            assert counts["user_permission_stance_history"] == 2
            assert recount["user_permissions_settings"] == 0
            assert recount["user_permission_stance_history"] == 0
        else:
            assert "user_permissions_settings" not in census
            assert "user_permission_stance_history" not in census
            assert _stored_row(conn, USER) == settings_before
            assert _stored_receipts(conn, USER) == receipts_before
        conn.rollback()
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# The takeout section
# ---------------------------------------------------------------------------


def test_ve_section_carries_permission_families(tmp_path, monkeypatch):
    from local_ai.identity import service
    from local_ai.vision_execution import storage as ve_storage

    conn = _ve_conn(tmp_path / "ve.db")
    try:
        _seed_permissions(conn)
        monkeypatch.setattr(ve_storage, "get_connection", lambda: conn)
        section = service._ve_takeout_section(USER)

        assert section["permission_state"] == _stored_row(conn, USER)
        assert section["permission_receipts"] == _stored_receipts(conn, USER)
        # The covered families are unchanged: the settings table
        # does not appear as a covered family key, and the covered
        # export's 27 families all ride along as before.
        assert "user_permissions_settings" not in section
        for family in ve_storage.VE_TAKEOUT_EXPORT_TABLES:
            assert family in section
        # A list-shaped family, so the bundle counts it like every
        # other list family; the state object is not a list.
        assert isinstance(section["permission_receipts"], list)
        assert isinstance(section["permission_state"], dict)
    finally:
        conn.close()


def test_ve_empty_section_shape_carries_permission_keys():
    from local_ai.identity import service

    section = service._empty_ve_takeout_section(USER)
    assert section["permission_state"] is None
    assert section["permission_receipts"] == []

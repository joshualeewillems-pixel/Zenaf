"""DEC-3 personality-store erasure/takeout primitives — pin tests.

Founder ruling 2026-12-07 (DEC-3): "Enumerate visitor-specific
personality versions, candidates, snapshots, weights and applicable
derived material into selective erasure and takeout. Version
immutability governs ordinary development, not permanent retention.
Preserve the distinction between visitor-specific intelligence,
relational development and foundational character definitions.
Erasure must not silently delete another visitor's legitimate
independent material or the Fellowship's canonical character
definitions."

Deterministic, hermetic: temp stores only, no live record, no model
calls. Pins:

- the three-way classification is complete over the live schema
  (governance: a future table left unclassified fails);
- erasing visitor A deletes A's versions (deleted, NOT tombstoned),
  candidates, snapshots and settings (visitor-specific class) and
  A's seat_weights (relational-development class, erased under the
  store's user-side rule and reported as its own class);
- visitor B's rows are byte-identical after A's erase;
- the Fellowship's canonical character definitions (code constants
  outside profiles.db) are byte-identical after A's erase;
- the recount is zero for the erased visitor in every covered class;
- the takeout export returns only the exporting visitor's material.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from local_ai.council.archetypes import STOCK_ARCHETYPES
from local_ai.personality.schema import CandidateOp, ProfileCandidate
from local_ai.personality.store import (
    CLASS_FOUNDATIONAL,
    CLASS_RELATIONAL_DEVELOPMENT,
    CLASS_VISITOR_SPECIFIC,
    PERSONALITY_ERASURE_TABLES,
    PERSONALITY_TABLE_CLASSIFICATION,
    PersonalityStore,
    erasure_table_classification,
)
from local_ai.zenaf_tools import BUILT_IN_PERSONA_DEFINITIONS

USER_A = "dec3-visitor-a"
USER_B = "dec3-visitor-b"

# Expected seeded row counts per user (see _seed).
SEEDED_COUNTS = {
    "profile_versions": 1,
    "profile_candidates": 2,
    "seat_weights": 2,
    "personality_settings": 2,
    "profile_snapshots": 1,
}


def _candidate(candidate_id: str, user: str, tag: str) -> ProfileCandidate:
    return ProfileCandidate(
        candidate_id=candidate_id,
        user_id=user,
        strand_key="self",
        ops=[CandidateOp(op="add", field="heuristics", value=f"{tag} heuristic")],
        source="manual",
        confidence=0.8,
        rationale=f"{tag} rationale",
        created_at=datetime.now(timezone.utc),
    )


def _seed(db_path: Path, user: str, tag: str) -> dict:
    """One visitor's personality material across every table, built
    through the store's own write API."""
    store = PersonalityStore(db_path=db_path, user_id=user)
    try:
        published = _candidate(f"pc_{tag}_published", user, tag)
        store.propose(published)
        profile = store.publish([published.candidate_id], source_summary=f"{tag} v1")
        pending = _candidate(f"pc_{tag}_pending", user, tag)
        store.propose(pending)
        snap = store.create_snapshot(
            trigger="manual", era_name=f"{tag} era", note=f"{tag} note"
        )
        store.set_weight_overrides({"self": 0.7, "word": 0.25})
        store.set_council_mode("mirror")
        store.set_archetype_name("guardian", f"{tag} Guardian")
    finally:
        store.close()
    return {"profile_id": profile.profile_id, "snapshot_id": snap.snapshot_id}


def _raw_rows(db_path: Path) -> dict[str, list[tuple]]:
    """Every row of every table in the file, in rowid order."""
    conn = sqlite3.connect(str(db_path))
    try:
        tables = [
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' "
                "AND name NOT LIKE 'sqlite_%' ORDER BY name"
            )
        ]
        return {
            t: conn.execute(f"SELECT * FROM {t} ORDER BY rowid").fetchall()
            for t in tables
        }
    finally:
        conn.close()


def _rows_for(rows: dict[str, list[tuple]], user: str) -> dict[str, list[tuple]]:
    """Rows belonging to one user (user_id is column index 1 in
    profile_versions and index 0 or 1 in the others — filter on the
    full row text instead, which is exact for these fixtures)."""
    return {
        t: [r for r in rs if user in [str(c) for c in r]]
        for t, rs in rows.items()
    }


def _canonical_digest() -> str:
    """Byte-level digest of the Fellowship's canonical character
    definitions: BUILT_IN_PERSONA_DEFINITIONS (local_ai/zenaf_tools.py)
    and STOCK_ARCHETYPES (local_ai/council/archetypes.py) — the code
    constants where class (c) material actually lives."""
    payload = {
        "persona_definitions": BUILT_IN_PERSONA_DEFINITIONS,
        "stock_archetypes": [dataclasses.asdict(a) for a in STOCK_ARCHETYPES],
    }
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, default=str).encode()
    ).hexdigest()


# ---------------------------------------------------------------------------
# Governance: the classification is complete over the live schema
# ---------------------------------------------------------------------------


def test_every_schema_table_is_classified(tmp_path):
    store = PersonalityStore(db_path=tmp_path / "profiles.db", user_id=USER_A)
    try:
        classification = erasure_table_classification(store._conn)
    finally:
        store.close()
    assert classification, "fresh store has no tables?"
    assert "unclassified" not in classification.values(), classification
    assert set(classification) == set(PERSONALITY_TABLE_CLASSIFICATION)


def test_three_way_classification_shape(tmp_path):
    # Visitor-specific: versions, candidates, snapshots, settings.
    for table in (
        "profile_versions",
        "profile_candidates",
        "profile_snapshots",
        "personality_settings",
    ):
        assert PERSONALITY_TABLE_CLASSIFICATION[table] == CLASS_VISITOR_SPECIFIC
    # Relational development: seat_weights, its own class — not folded
    # into visitor-specific, not foundational.
    assert (
        PERSONALITY_TABLE_CLASSIFICATION["seat_weights"]
        == CLASS_RELATIONAL_DEVELOPMENT
    )
    # Foundational definitions: NO table inside profiles.db carries
    # them — the class exists in the ruling, and in this store it is
    # empty by construction (the definitions live in code constants).
    assert CLASS_FOUNDATIONAL not in PERSONALITY_TABLE_CLASSIFICATION.values()
    assert set(PERSONALITY_ERASURE_TABLES) == set(PERSONALITY_TABLE_CLASSIFICATION)


# ---------------------------------------------------------------------------
# Census / export before erase
# ---------------------------------------------------------------------------


def test_census_and_export_cover_only_the_visitor(tmp_path):
    db = tmp_path / "profiles.db"
    _seed(db, USER_A, "alpha")
    _seed(db, USER_B, "beta")
    store = PersonalityStore(db_path=db, user_id=USER_A)
    try:
        census = store.erasure_census(USER_A)
        assert census["tables"] == SEEDED_COUNTS
        assert census["content"] == SEEDED_COUNTS
        assert census["actionable"] == sum(SEEDED_COUNTS.values())
        assert census["classes"]["seat_weights"] == CLASS_RELATIONAL_DEVELOPMENT
        assert census["classes"]["profile_versions"] == CLASS_VISITOR_SPECIFIC
        assert census["ids"]["profile_candidates"] == [
            "pc_alpha_pending",
            "pc_alpha_published",
        ]

        export = store.export_user_material(USER_A)
        assert set(export) == set(PERSONALITY_ERASURE_TABLES)
        for table, rows in export.items():
            assert len(rows) == SEEDED_COUNTS[table], table
            for row in rows:
                assert row["user_id"] == USER_A, (table, row)
        # Shaped forms: payloads parsed, not raw JSON strings.
        version = export["profile_versions"][0]
        assert version["profile"]["user_id"] == USER_A
        assert "profile_json" not in version
        candidate = export["profile_candidates"][0]
        assert isinstance(candidate["ops"], list) and "ops_json" not in candidate
        weights = {r["strand_key"]: r["weight"] for r in export["seat_weights"]}
        assert weights == {"self": 0.7, "word": 0.25}
    finally:
        store.close()


# ---------------------------------------------------------------------------
# Erase: the ruling pinned
# ---------------------------------------------------------------------------


def test_erase_removes_visitor_a_and_preserves_b_and_canonical(tmp_path):
    db = tmp_path / "profiles.db"
    _seed(db, USER_A, "alpha")
    _seed(db, USER_B, "beta")
    before = _raw_rows(db)
    b_before = _rows_for(before, USER_B)
    canonical_before = _canonical_digest()
    assert all(b_before[t] for t in SEEDED_COUNTS)  # B really seeded everywhere

    store = PersonalityStore(db_path=db, user_id=USER_A)
    try:
        counts = store.erase_user_material(USER_A)
        # Every class erased, each reported under its own table —
        # seat_weights (relational development) counted separately,
        # never folded into another family's number.
        assert counts == SEEDED_COUNTS

        # Recount: zero for the erased visitor in every covered class.
        recount = store.erasure_recount(USER_A)
        assert recount == {**{t: 0 for t in SEEDED_COUNTS}, "total": 0}
        assert store.erasure_census(USER_A)["actionable"] == 0
        # B's recount is untouched.
        assert store.erasure_recount(USER_B) == {
            **SEEDED_COUNTS,
            "total": sum(SEEDED_COUNTS.values()),
        }
        # Export after erase: nothing of A's remains to take out.
        assert all(not rows for rows in store.export_user_material(USER_A).values())
    finally:
        store.close()

    after = _raw_rows(db)
    # Versions/snapshots are DELETED, not tombstoned: no row of A's
    # survives in any table, blanked content or otherwise.
    assert _rows_for(after, USER_A) == {t: [] for t in after}
    # Visitor B's rows are byte-identical.
    assert _rows_for(after, USER_B) == b_before
    # The Fellowship's canonical character definitions are
    # byte-identical — the erase cannot reach them.
    assert _canonical_digest() == canonical_before


def test_erase_is_scoped_to_the_named_visitor_not_the_store_scope(tmp_path):
    """The primitives key strictly by their user_id argument: an
    unscoped store erasing B removes B only."""
    db = tmp_path / "profiles.db"
    _seed(db, USER_A, "alpha")
    _seed(db, USER_B, "beta")
    store = PersonalityStore(db_path=db)  # unscoped
    try:
        counts = store.erase_user_material(USER_B)
        assert counts == SEEDED_COUNTS
        assert store.erasure_recount(USER_B)["total"] == 0
        assert store.erasure_recount(USER_A)["total"] == sum(SEEDED_COUNTS.values())
    finally:
        store.close()


def test_erase_unknown_visitor_is_a_no_op(tmp_path):
    db = tmp_path / "profiles.db"
    _seed(db, USER_A, "alpha")
    before = _raw_rows(db)
    store = PersonalityStore(db_path=db, user_id=USER_A)
    try:
        counts = store.erase_user_material("dec3-nobody")
        assert counts == {t: 0 for t in SEEDED_COUNTS}
    finally:
        store.close()
    assert _raw_rows(db) == before


def test_canonical_definitions_live_outside_profiles_db(tmp_path):
    """Class (c) evidence: the canonical definitions are code
    constants; a freshly seeded profiles.db contains no row whose
    content reproduces them, and the store module never references
    the persona-definitions symbol."""
    db = tmp_path / "profiles.db"
    _seed(db, USER_A, "alpha")
    rows = _raw_rows(db)
    canonical_blob = json.dumps(BUILT_IN_PERSONA_DEFINITIONS, sort_keys=True)
    for table, table_rows in rows.items():
        for row in table_rows:
            assert canonical_blob not in json.dumps(row, default=str), table
    import local_ai.personality.store as store_module

    assert not hasattr(store_module, "BUILT_IN_PERSONA_DEFINITIONS")

"""Character-development join — acceptance tests (founder's ruling
2026-11-29: "join first" — the developmental store joins the Scope S
erasure operation and takeout BEFORE the loop's activation).

Deterministic, hermetic: every store is a fixture/temp file, no
live-user deletion, no model calls. The join mirrors the S4
vision-execution join's shape:

- a fresh operation binds the seven-store generation
  (``delete:execute/1.4``, coverage/4) and the development step
  erases the covered user's developmental record through the
  store's OWN erase primitive, verified by the census recount;
- another user's developmental rows are byte-identical after;
- takeout carries the owner's developmental record in every
  family of the store's erasure enumeration, and none of another
  user's;
- neither counting nor exporting ever creates the database file.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3

import pytest

from local_ai.development.store import (
    DEV_ERASURE_USER_TABLES,
    DevelopmentStore,
)
from local_ai.fellowship.observations import ObservationStore
from local_ai.identity import erasure as erasure_mod
from local_ai.identity import service as identity_service
from local_ai.identity.erasure import (
    COVERAGE_STATEMENT_V3,
    COVERAGE_STATEMENT_V4,
    COVERAGE_STATEMENT_V5,
    COVERAGE_STATEMENT_V6,
    COVERAGE_STATEMENT_V7,
    COVERAGE_STATEMENT_V8,

)
from local_ai.identity.store import IdentityStore
from local_ai.narrative.eligibility import read_operation_records
from local_ai.narrative.store import NarrativeStore
from local_ai.presence_ingest.store import PresenceStore

USER = "join-owner"
OTHER = "join-other"
CHARACTER = "mentor"


def _seed_development(store: DevelopmentStore, user: str, tag: str) -> dict:
    """One user's developmental record across every family, built
    through the store's own write API. Returns the seeded ids."""
    store.register_authorship(CHARACTER, user)
    state = store.mint_character_state(
        character_id=CHARACTER,
        author_id=user,
        content={"material": [f"{tag} state material"]},
    )
    material = store.add_perspective_material(
        character_id=CHARACTER,
        author_id=user,
        body=f"{tag} perspective body",
        character_state_id=state["id"],
    )
    act = store.record_act(
        author_id=user,
        character_id=CHARACTER,
        verbatim=f"{tag} correction words",
        reach="character_development",
        targets=[{"material_id": material["id"]}],
        ops=[{"op": "revise", "material_id": material["id"]}],
    )
    verdict = store.record_verdict(
        act_id=act["id"],
        author_id=user,
        character_id=CHARACTER,
        before_state_id=None,
        after_state_id=state["id"],
        before_material=[],
        after_material=[{"id": material["id"], "body": f"{tag} perspective body"}],
        standing_change=f"{tag} standing change",
    )
    designation = store.designate(
        author_id=user,
        material_ref=material["id"],
        purpose="native_development",
    )
    preserved_id = store.preserve_components(
        user_id=user,
        conversation_id=f"conv-{tag}",
        archetype_id=CHARACTER,
        assistant_message_id=f"msg-{tag}",
        manifest_prompt_sha256=f"sha-{tag}",
        components={"character_state_id": state["id"]},
    )
    store.preserve_summary(
        user_id=user,
        conversation_id=f"conv-{tag}",
        archetype_id=CHARACTER,
        summary=f"{tag} thread summary",
    )
    link = store.link_expression(
        author_id=user,
        character_id=CHARACTER,
        linked_kind="interaction",
        lineage_act_id=act["id"],
        ref=f"conv-{tag}",
        note=f"{tag} link note",
    )
    return {
        "state": state["id"],
        "material": material["id"],
        "act": act["id"],
        "verdict": verdict["id"],
        "designation": designation["id"],
        "preserved": preserved_id,
        "link": link["id"],
    }


def _dump_dev_db(db_path) -> dict[str, list[tuple]]:
    """Every table's full contents, rowid-ordered — the
    byte-identity comparison surface for the other user."""
    conn = sqlite3.connect(str(db_path))
    try:
        return {
            table: conn.execute(
                f"SELECT * FROM {table} ORDER BY rowid"
            ).fetchall()
            for table in DEV_ERASURE_USER_TABLES
        }
    finally:
        conn.close()


class _EmptyPresenceStore:
    def list_signals(self, status=None):
        return []

    def list_sessions(self):
        return []

    def close(self):
        pass


class Env:
    """One hermetic installation: identity + narrative +
    observations + presence on temp files, development on a temp
    file seeded for two users."""

    def __init__(self, tmp_path, *, with_dev: bool = True):
        self.dir = tmp_path
        tmp_path.mkdir(parents=True, exist_ok=True)
        self.istore = IdentityStore(db_path=tmp_path / "identity.db")
        identity_service.issue_license(owner_id=USER, store=self.istore)
        self.license_id = self.istore.get_license().license_id
        self.nstore = NarrativeStore(db_path=tmp_path / "narrative.db")
        self.ostore = ObservationStore(db_path=tmp_path / "observations.db")
        self.pdb = tmp_path / "signals.db"
        self.pstore = PresenceStore(db_path=self.pdb)
        self.uploads = tmp_path / "uploads"
        self.uploads.mkdir()
        self.log = tmp_path / "activity.log"
        self.log.write_text("", encoding="utf-8")
        self.dev_path = tmp_path / "development.db"
        self.dev = None
        self.seeded: dict[str, dict] = {}
        if with_dev:
            self.dev = DevelopmentStore(self.dev_path)
            self.seeded[USER] = _seed_development(self.dev, USER, "owner")
            self.seeded[OTHER] = _seed_development(self.dev, OTHER, "other")

    def delete(self, **overrides):
        kwargs = dict(
            store=self.istore,
            requesting_user_id=USER,
            narrative_store=self.nstore,
            observation_store=self.ostore,
            presence_store=self.pstore,
            presence_upload_root=self.uploads,
            presence_db_path=self.pdb,
            development_store=self.dev,
            log_path=self.log,
            owner_resolver=lambda: USER,
        )
        kwargs.update(overrides)
        return identity_service.delete_all("DELETE", **kwargs)

    def reader(self, user_id=USER):
        return read_operation_records(self.istore, user_id)


@pytest.fixture()
def env(tmp_path):
    return Env(tmp_path)


# ---------------------------------------------------------------------
# Erasure: the development step inside the current operation
# ---------------------------------------------------------------------


def test_erasure_covers_development_and_spares_the_other_user(env):
    census_before = env.dev.erasure_census(USER)
    assert census_before["actionable"] > 0
    expected_rows = sum(census_before["tables"].values())

    receipt = env.delete()

    # The operation is the current generation (/1.10,
    # twenty-one-store: the DEC-2 derivative closure landed
    # /1.7's fifteen on top of /1.6's twelve, the
    # consent-preservation amendment bound the same manifest as
    # /1.8 under coverage/8, the ISP workspace join widened it
    # to sixteen as /1.9 under coverage/9, and the consolidated
    # erasure correction widened it to twenty-one as /1.10
    # under coverage/10), and the development step verified.
    assert receipt.summary["stores"]["development"] == "verified"
    assert set(receipt.summary["stores"]) == set(erasure_mod.SCOPE_S_STORES)
    assert receipt.summary["development_rows"] == expected_rows
    assert receipt.summary["coverage"] == erasure_mod.COVERAGE_STATEMENT_V10
    completed = env.reader().completed
    assert completed is not None
    assert completed.scope == "delete:execute/1.10"
    assert completed.scope_version == "1.10"
    assert completed.coverage_id == "coverage/10"


    # The covered user's developmental content is gone: nothing
    # actionable remains, delete-table rows are removed, and
    # tombstone rows stand content-free.
    census_after = env.dev.erasure_census(USER)
    assert census_after["actionable"] == 0
    for table in (
        "character_authorship",
        "preserved_components",
        "summary_history",
        "expression_links",
    ):
        assert census_after["tables"][table] == 0, table
    export_after = env.dev.export_user_material(USER)
    assert export_after["perspective_material"][0]["body"] == ""
    assert export_after["authorial_acts"][0]["verbatim"] == ""
    assert export_after["character_states"][0]["content"] == {}

    # The other user's material is untouched: same actionable
    # census, same content. (Row-level byte-identity is proven by
    # test_erasure_other_user_rows_byte_identical.)
    other_census = env.dev.erasure_census(OTHER)
    assert other_census["actionable"] == census_before["actionable"]
    other_export = env.dev.export_user_material(OTHER)
    assert other_export["perspective_material"][0]["body"] == (
        "other perspective body"
    )
    assert other_export["authorial_acts"][0]["verbatim"] == (
        "other correction words"
    )
    assert other_export["character_states"][0]["content"] == {
        "material": ["other state material"]
    }


def test_erasure_other_user_rows_byte_identical(env):
    """Full-table dumps filtered to the other user's rows are
    byte-identical before and after the owner's erasure."""
    import local_ai.development.store as dev_mod

    def other_rows(dump):
        out = {}
        for table, rows in dump.items():
            key_idx = None
            cols = [
                r[1]
                for r in env.dev._conn.execute(
                    f"PRAGMA table_info({table})"
                ).fetchall()
            ]
            key_idx = cols.index(dev_mod.DEV_USER_KEY_COLUMNS[table])
            out[table] = [r for r in rows if r[key_idx] == OTHER]
        return out

    before = other_rows(_dump_dev_db(env.dev_path))
    env.delete()
    after = other_rows(_dump_dev_db(env.dev_path))
    assert after == before
    assert all(before[table] for table in DEV_ERASURE_USER_TABLES)


def test_erasure_without_development_database_creates_nothing(tmp_path):
    env = Env(tmp_path, with_dev=False)
    assert not env.dev_path.exists()
    receipt = env.delete(
        development_store=None, development_db_path=env.dev_path
    )
    assert receipt.summary["stores"]["development"] == "verified"
    assert receipt.summary["development_rows"] == 0
    # Counting and stepping did not resurrect the database.
    assert not env.dev_path.exists()


def test_earlier_generations_do_not_gain_the_development_store():
    """Generation discipline: the /1.2 and /1.3 manifests are
    preserved verbatim (neither gains development; /1.3 keeps its
    activity store) and the reader binds /1.4 to exactly the
    seven stores."""
    assert "development" not in erasure_mod.SCOPE_S_STORES_V2
    assert "development" not in erasure_mod.SCOPE_S_STORES_V3
    assert "activity" in erasure_mod.SCOPE_S_STORES_V3
    assert erasure_mod._generation_stores("delete:execute/1.2") == (
        erasure_mod.SCOPE_S_STORES_V2
    )
    assert erasure_mod._generation_stores("delete:execute/1.3") == (
        erasure_mod.SCOPE_S_STORES_V3
    )
    assert erasure_mod._generation_stores("delete:execute/1.4") == (
        erasure_mod.SCOPE_S_STORES_V4
    )
    from local_ai.narrative.eligibility import _GENERATION_TOKENS

    assert _GENERATION_TOKENS["delete:execute/1.3"]["scope_version"] == "1.3"
    assert _GENERATION_TOKENS["delete:execute/1.3"]["stores"] == frozenset(
        erasure_mod.SCOPE_S_STORES_V3
    )
    assert _GENERATION_TOKENS["delete:execute/1.4"]["scope_version"] == "1.4"
    assert _GENERATION_TOKENS["delete:execute/1.4"]["stores"] == frozenset(
        erasure_mod.SCOPE_S_STORES_V4
    )


def test_coverage_registry_and_route_speak_coverage_8():
    """The receipt's coverage surface names the development store
    truthfully, and the route's pre-act description is the same
    registered text a fresh operation binds (T-X19 discipline).
    The coverage/5 entry remains the Foundation A generation's
    preserved statement, byte-identical, as does coverage/4 for
    the join generation. (The current-generation pointers
    below were advanced openly at the /1.8 landing and again at
    the /1.9 landing and again at the /1.10 landing: a fresh
    operation now binds coverage/10; the coverage/8 statement
    remains the /1.8 generation's preserved text.)"""
    assert erasure_mod.COVERAGE_ID == "coverage/10"
    assert erasure_mod.COVERAGE_STATEMENTS["coverage/5"] == COVERAGE_STATEMENT_V5

    assert erasure_mod.COVERAGE_STATEMENTS["coverage/4"] == COVERAGE_STATEMENT_V4
    assert "character development record" in COVERAGE_STATEMENT_V4
    assert "character development record" in COVERAGE_STATEMENT_V5
    assert "character development record" in COVERAGE_STATEMENT_V6
    cov_id, cov_sha = erasure_mod._coverage_binding()
    assert cov_id == "coverage/10"
    from local_ai.narrative.eligibility import render_bound_coverage

    assert render_bound_coverage(cov_id, cov_sha) == erasure_mod.COVERAGE_STATEMENT_V10
    assert render_bound_coverage(
        "coverage/8",
        hashlib.sha256(COVERAGE_STATEMENT_V8.encode("utf-8")).hexdigest(),
    ) == COVERAGE_STATEMENT_V8

    # Earlier entries are preserved verbatim (append-only).
    assert (
        erasure_mod.COVERAGE_STATEMENTS["coverage/3"]
        == erasure_mod.COVERAGE_STATEMENT_V3
    )
    assert (
        erasure_mod.COVERAGE_STATEMENTS["coverage/2"]
        == erasure_mod.COVERAGE_STATEMENT_V2
    )
    assert (
        erasure_mod.COVERAGE_STATEMENTS["coverage/1"]
        == erasure_mod.COVERAGE_STATEMENT
    )
    from api.routes.identity_routes import router

    delete_route = next(r for r in router.routes if r.path == "/identity/delete")
    assert delete_route.description == erasure_mod.COVERAGE_STATEMENT_V10



# ---------------------------------------------------------------------
# Takeout: the development section
# ---------------------------------------------------------------------


def test_takeout_carries_development_for_the_owner_only(env):
    bundle = identity_service.build_takeout(
        store=env.istore,
        presence_store=_EmptyPresenceStore(),
        requesting_user_id=USER,
        owner_resolver=lambda: USER,
        development_store=env.dev,
    )
    assert bundle["takeout_version"] == 3
    section = bundle["development"]
    assert section["owner_id"] == USER

    seeded = env.seeded[USER]
    assert [r["id"] for r in section["character_states"]] == [seeded["state"]]
    assert [r["id"] for r in section["perspective_material"]] == [
        seeded["material"]
    ]
    assert [r["id"] for r in section["authorial_acts"]] == [seeded["act"]]
    assert [r["id"] for r in section["verdict_records"]] == [seeded["verdict"]]
    assert [r["id"] for r in section["designations"]] == [seeded["designation"]]
    assert [r["id"] for r in section["preserved_components"]] == [
        seeded["preserved"]
    ]
    assert [r["id"] for r in section["expression_links"]] == [seeded["link"]]
    assert len(section["summary_history"]) == 1
    assert len(section["character_authorship"]) == 1

    # Shaped as the store's getters shape them: parsed structures,
    # not raw JSON text.
    assert section["character_states"][0]["content"] == {
        "material": ["owner state material"]
    }
    assert section["authorial_acts"][0]["ops"] == [
        {"op": "revise", "material_id": seeded["material"]}
    ]
    assert section["verdict_records"][0]["after_material"][0]["body"] == (
        "owner perspective body"
    )
    assert section["designations"][0]["confers_training_authorization"] is False
    assert section["preserved_components"][0]["components"] == {
        "character_state_id": seeded["state"]
    }

    # Counts agree with the section.
    counts = bundle["counts"]["development"]
    for table in DEV_ERASURE_USER_TABLES:
        assert counts[table] == len(section[table]), table

    # None of the other user's material appears anywhere in the
    # development section.
    blob = json.dumps(section)
    assert "other perspective body" not in blob
    assert "other correction words" not in blob
    assert env.seeded[OTHER]["act"] not in blob
    assert env.seeded[OTHER]["state"] not in blob


def test_takeout_without_development_database_creates_nothing(tmp_path):
    env = Env(tmp_path, with_dev=False)
    bundle = identity_service.build_takeout(
        store=env.istore,
        presence_store=_EmptyPresenceStore(),
        requesting_user_id=USER,
        owner_resolver=lambda: USER,
        development_db_path=env.dev_path,
    )
    section = bundle["development"]
    assert section["owner_id"] == USER
    for table in DEV_ERASURE_USER_TABLES:
        assert section[table] == [], table
        assert bundle["counts"]["development"][table] == 0
    assert not env.dev_path.exists()


# ---------------------------------------------------------------------
# Symmetry: whatever takeout exports, erasure reaches
# ---------------------------------------------------------------------


def test_erasure_takeout_symmetry_over_the_store_schema(env):
    """Every table in the store's schema is (a) in the erasure
    enumeration, (b) in the census, and (c) in the takeout export —
    the same list by construction, proven against the live schema
    so a future table cannot silently join one path only."""
    schema_tables = {
        r[0]
        for r in env.dev._conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' "
            "AND name NOT LIKE 'sqlite_%'"
        ).fetchall()
    }
    assert schema_tables == set(DEV_ERASURE_USER_TABLES)
    census = env.dev.erasure_census(USER)
    assert set(census["tables"]) == schema_tables
    assert set(census["ids"]) == schema_tables
    export = env.dev.export_user_material(USER)
    assert set(export) == schema_tables
    empty = identity_service._empty_development_takeout_section(USER)
    assert set(empty) - {"owner_id"} == schema_tables

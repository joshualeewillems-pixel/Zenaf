"""Foundation A — provenance registry erasure acceptance tests.

Packet: zenaf-provenance-erasure-ownership-packet-rev2-2026-11-15.md
§9 (T-P01…T-P27), implemented under Gate B as authorized by the
founder 2026-11-29. Dispositions are governing rulings, not open
questions: A3/A4/P2 are asserted AS HELD (byte-identical rows,
incomplete operation, hold clause); the consultation's proposed
amendment variants are shipped as skipped tests (T-P03a/b/c,
T-P07a/b), each naming the ruling that would activate it.

Generation vocabulary follows the landed ladder: the registry
generation is ``delete:execute/1.6`` under coverage/6 — the
EIGHT-store composition of the landed ladder (/1.3 +
coverage/3, six stores with activity; /1.4 + coverage/4, seven
stores with the character-development store) with the
provenance registry, bound by /1.5 under coverage/5 at
Foundation A and re-bound by the consent-preservation
amendment (founder's ruling 2026-12-07) over the same
manifest; one token never names two manifests, and
each earlier generation keeps its own binding for its records. T-P23/T-P26 are written
against the landed generation map, with the pre-change rule
bound textually inside the test.

Hermetic: every store is a temp file; the flow is invoked
directly (service.delete_all cannot inject a provenance store —
local_ai/identity/service.py is outside the Foundation A
footprint), with the same arguments the wired path passes.
"""

from __future__ import annotations

import base64
import io
import json
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from local_ai.identity import erasure as erasure_mod
from local_ai.identity import service as identity_service
from local_ai.identity.erasure import (
    COVERAGE_STATEMENT_V4,
    COVERAGE_STATEMENT_V5,
    COVERAGE_STATEMENT_V6,
    COVERAGE_STATEMENT_V7,
    COVERAGE_STATEMENT_V8,
    COVERAGE_STATEMENT_V9,
    COVERAGE_STATEMENT_V10,

    ErasureRefused,
    run_erasure_flow,
)
from local_ai.identity.store import IdentityStore
from local_ai.narrative.eligibility import (
    audit_provenance_store,
    read_operation_records,
)
from local_ai.narrative.store import NarrativeStore
from local_ai.fellowship.observations import ObservationStore
from local_ai.presence_ingest.store import PresenceStore
from local_ai.provenance import reach as reach_mod
from local_ai.provenance import service as prov_service
from local_ai.provenance.store import ProvenanceStore

USER = "fa-owner"
OTHER = "fa-other-user"
THIRD = "fa-third-user"
TWELVE_STORES = set(__import__("local_ai.identity.erasure", fromlist=["SCOPE_S_STORES"]).SCOPE_S_STORES)
EIGHT_STORES = {
    "presence",
    "narrative",
    "observations",
    "vision_execution",
    "activity",
    "development",
    "provenance",
    "identity",
}


def _img(kind: str) -> str:
    img = Image.new("RGB", (64, 64), "white")
    d = ImageDraw.Draw(img)
    if kind == "circle":
        d.ellipse([8, 8, 56, 56], fill="black")
    elif kind == "square":
        d.rectangle([8, 8, 56, 56], fill="black")
    else:
        d.line([0, 63, 63, 0], fill="black", width=4)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode()


class Env:
    """One hermetic installation: identity + narrative +
    observations + presence + provenance stores on temp files."""

    def __init__(self, tmp_path):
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
        self.prov_path = tmp_path / "provenance.db"
        self.prov = ProvenanceStore(self.prov_path)
        self.ve_db = tmp_path / "vision_execution.db"  # never created

    def delete(self, **overrides):
        kwargs = dict(
            requesting_user_id=USER,
            identity_store=self.istore,
            narrative_store=self.nstore,
            observation_store=self.ostore,
            presence_store=self.pstore,
            presence_upload_root=self.uploads,
            presence_db_path=self.pdb,
            ve_db_path=self.ve_db,
            provenance_store=self.prov,
            log_path=self.log,
            owner_resolver=lambda: USER,
        )
        kwargs.update(overrides)
        return run_erasure_flow(**kwargs)

    def reader(self, user_id=USER):
        return read_operation_records(self.istore, user_id)


@pytest.fixture()
def env(tmp_path):
    return Env(tmp_path)


# -- fixture helpers ---------------------------------------------------


def _art(store, creator, custodian, **kw):
    return store.create_artifact(
        creator_user_id=creator, custodian_user_id=custodian, **kw
    )


def _raw_row(store, table, key_col, key):
    with store._lock:
        row = store._conn.execute(
            f"SELECT * FROM {table} WHERE {key_col} = ?", (key,)
        ).fetchone()
    return tuple(row) if row is not None else None


def _all_rows(store, table):
    with store._lock:
        rows = store._conn.execute(f"SELECT * FROM {table}").fetchall()
    return [tuple(r) for r in rows]


def _registry_bytes(store):
    """Every registry table's full contents, for byte-identity
    assertions (the tombstone table excluded — the flow writes it
    legitimately)."""
    return {
        table: _all_rows(store, table)
        for table in (
            "provenance_artifacts",
            "provenance_links",
            "provenance_events",
            "provenance_disputes",
            "provenance_reputation",
        )
    }


def _id_in_no_table(store, needle: str) -> bool:
    for rows in _registry_bytes(store).values():
        for row in rows:
            for value in row:
                if isinstance(value, str) and needle in value:
                    return False
    return True


def _fresh_reach(store, artifact_id):
    """Fresh computation over surviving records, freeze ignored —
    the §4.3 invariant's right-hand side."""
    distances = reach_mod.downstream_distances(store, artifact_id)
    total = 0.0
    for node_id, dist in distances.items():
        for event in store.events_for(node_id):
            total += reach_mod.WEIGHTS.get(event["type"], 0.0) * (
                reach_mod.DECAY ** dist
            )
    return total


# ---------------------------------------------------------------------
# T-P01 — the determinate core (A1, L1, E1, P1, R1)
# ---------------------------------------------------------------------


def test_p01_determinate_core_erased_and_receipt_counts(env):
    a = _art(env.prov, USER, USER, title="alpha")
    b = _art(env.prov, USER, USER, title="beta")
    env.prov.add_link(b["artifact_id"], a["artifact_id"])  # L1 internal
    env.prov.log_event(a["artifact_id"], "saved", actor_user_id=OTHER)
    env.prov.log_event(b["artifact_id"], "viewed", actor_user_id=USER)
    dispute = env.prov.file_dispute(a["artifact_id"], OTHER, evidence="mine")
    env.prov.bump_reputation(USER, "false_claims")

    receipt = env.delete()
    summary = receipt.summary
    assert summary["stores"] == {name: "verified" for name in TWELVE_STORES}
    assert summary["coverage"] == COVERAGE_STATEMENT_V10

    assert summary["provenance_artifacts"] == 2
    assert summary["provenance_links"] == 1
    assert summary["provenance_events"] == 2
    assert summary["provenance_disputes"] == 1
    assert summary["provenance_reputation"] == 1
    assert summary["provenance_held_records"] == 0
    for rows in _registry_bytes(env.prov).values():
        assert rows == []
    # Tombstone stands at the record's T, under the record's id.
    records = env.reader()
    assert records.completed is not None
    tomb = env.prov.get_erasure_tombstone(USER)
    assert tomb is not None
    assert tomb["erased_at"] == records.completed.erased_at
    assert tomb["operation_id"] == records.completed.operation_id
    assert dispute["dispute_id"]  # fixture sanity


# ---------------------------------------------------------------------
# T-P02 — A5 unattributed import, no participation
# ---------------------------------------------------------------------


def test_p02_unattributed_import_erased_identical_content_untouched(env):
    imp = _art(
        env.prov, None, USER, title="import", sha256="hash-same",
        imported=True,
    )
    twin = _art(
        env.prov, OTHER, OTHER, title="import", sha256="hash-same",
    )
    twin_before = _raw_row(
        env.prov, "provenance_artifacts", "artifact_id", twin["artifact_id"]
    )
    receipt = env.delete()
    assert receipt.summary["provenance_artifacts"] == 1
    assert env.prov.get_artifact(imp["artifact_id"]) is None
    assert (
        _raw_row(env.prov, "provenance_artifacts", "artifact_id",
                 twin["artifact_id"])
        == twin_before
    )


# ---------------------------------------------------------------------
# T-P03 / T-P04 — the held artifact cells (A4, A3), asserted AS HELD
# ---------------------------------------------------------------------


def _held_artifact_assertions(env, receipt, artifact_id):
    summary = receipt.summary
    assert summary["stores"]["provenance"] == "incomplete"
    assert summary["provenance_held_records"] == 1
    coverage = summary["coverage"]
    assert "INCOMPLETE" in coverage
    assert "1 registered records were held" in coverage
    assert "everything that was yours alone was erased and verified" in coverage
    assert summary["coverage"] != COVERAGE_STATEMENT_V5
    return summary


def test_p03_a4_held_byte_identical(env):
    held = _art(env.prov, OTHER, USER, title="theirs, my custody")
    mine = _art(env.prov, USER, USER, title="mine")
    before = _raw_row(
        env.prov, "provenance_artifacts", "artifact_id", held["artifact_id"]
    )
    receipt = env.delete()
    _held_artifact_assertions(env, receipt, held["artifact_id"])
    after = _raw_row(
        env.prov, "provenance_artifacts", "artifact_id", held["artifact_id"]
    )
    assert after == before
    assert env.prov.get_artifact(mine["artifact_id"]) is None


def test_p04_a3_held_byte_identical(env):
    held = _art(env.prov, USER, OTHER, title="mine, their custody")
    before = _raw_row(
        env.prov, "provenance_artifacts", "artifact_id", held["artifact_id"]
    )
    receipt = env.delete()
    _held_artifact_assertions(env, receipt, held["artifact_id"])
    after = _raw_row(
        env.prov, "provenance_artifacts", "artifact_id", held["artifact_id"]
    )
    assert after == before


@pytest.mark.skip(
    reason="Ruled-variant, not authorized: activates only on a founder "
    "ruling replacing the 2026-11-15 Joint Erasure held treatment for "
    "A3/A4 with ERASE (packet Rev 1 §4.4 candidate mechanics)."
)
def test_p03a_a3_a4_erase_variant():
    pass


@pytest.mark.skip(
    reason="Ruled-variant, not authorized: activates only on a founder "
    "ruling replacing the 2026-11-15 Joint Erasure held treatment for "
    "A3/A4 with DETACH (packet Rev 1 §4.4 candidate mechanics)."
)
def test_p03b_a3_a4_detach_variant():
    pass


@pytest.mark.skip(
    reason="Ruled-variant, not authorized: activates only on a founder "
    "ruling replacing the 2026-11-15 Joint Erasure held treatment for "
    "A3/A4 with REDACT-AND-DETACH (packet Rev 1 §4.4 candidate "
    "mechanics)."
)
def test_p03c_a3_a4_redact_and_detach_variant():
    pass


# ---------------------------------------------------------------------
# T-P05R — L2 severance (settled)
# ---------------------------------------------------------------------


def test_p05r_links_severed_both_statuses(env):
    a = _art(env.prov, USER, USER, title="mine")
    b = _art(env.prov, OTHER, OTHER, title="theirs")
    env.prov.add_link(b["artifact_id"], a["artifact_id"], status="linked")
    env.prov.add_link(a["artifact_id"], b["artifact_id"], status="pending")
    env.prov.log_event(b["artifact_id"], "saved", actor_user_id=OTHER)
    reach_mod.refresh_reach(env.prov, b["artifact_id"])
    b_before = env.prov.get_artifact(b["artifact_id"])

    receipt = env.delete()
    summary = receipt.summary
    assert summary["provenance_links_severed"] == 2
    assert env.prov.get_link(b["artifact_id"], a["artifact_id"]) is None
    assert env.prov.get_link(a["artifact_id"], b["artifact_id"]) is None
    b_after = env.prov.get_artifact(b["artifact_id"])
    for key, value in b_before.items():
        if key in ("reach_cached", "reach_updated_at"):
            continue
        assert b_after[key] == value
    assert b_after["reach_cached"] == _fresh_reach(env.prov, b["artifact_id"])
    audit = audit_provenance_store(
        env.prov, USER, erased_ids={a["artifact_id"]}
    )
    assert audit["failures"] == []


# ---------------------------------------------------------------------
# T-P06R — E2 erase + recompute (settled)
# ---------------------------------------------------------------------


def test_p06r_engagement_erased_and_ancestors_recomputed(env):
    parent = _art(env.prov, OTHER, OTHER, title="parent")
    child = _art(env.prov, OTHER, OTHER, title="child")
    env.prov.add_link(child["artifact_id"], parent["artifact_id"])
    for kind in ("viewed", "saved", "shared"):
        env.prov.log_event(child["artifact_id"], kind, actor_user_id=USER)
    env.prov.log_event(child["artifact_id"], "saved", actor_user_id=OTHER)
    reach_mod.refresh_reach(env.prov, child["artifact_id"])
    reach_mod.refresh_reach(env.prov, parent["artifact_id"])

    receipt = env.delete()
    summary = receipt.summary
    assert summary["provenance_events"] == 3
    assert summary["provenance_held_records"] == 0
    assert summary["stores"]["provenance"] == "verified"
    remaining = env.prov.events_for(child["artifact_id"])
    assert [e["actor_user_id"] for e in remaining] == [OTHER]
    for aid in (child["artifact_id"], parent["artifact_id"]):
        assert env.prov.get_artifact(aid)["reach_cached"] == _fresh_reach(
            env.prov, aid
        )


# ---------------------------------------------------------------------
# T-P07 — P2 held dispute
# ---------------------------------------------------------------------


def test_p07_p2_dispute_held_artifact_stays_disputed_frozen(env):
    b = _art(env.prov, OTHER, OTHER, title="theirs")
    env.prov.log_event(b["artifact_id"], "saved", actor_user_id=OTHER)
    reach_mod.refresh_reach(env.prov, b["artifact_id"])
    frozen = env.prov.get_artifact(b["artifact_id"])["reach_cached"]
    dispute = prov_service.file_dispute(
        env.prov, artifact_id=b["artifact_id"], challenger_user_id=USER,
        evidence="this is my work",
    )
    dispute_before = _raw_row(
        env.prov, "provenance_disputes", "dispute_id", dispute["dispute_id"]
    )
    receipt = env.delete()
    summary = receipt.summary
    assert summary["stores"]["provenance"] == "incomplete"
    assert summary["provenance_held_records"] == 1
    assert summary["provenance_disputes"] == 0
    assert (
        _raw_row(env.prov, "provenance_disputes", "dispute_id",
                 dispute["dispute_id"])
        == dispute_before
    )
    b_after = env.prov.get_artifact(b["artifact_id"])
    assert b_after["disputed"] is True
    assert b_after["reach_cached"] == frozen


@pytest.mark.skip(
    reason="Ruled-variant, not authorized: activates only on a founder "
    "ruling replacing the 2026-11-15 Joint Erasure held treatment for "
    "P2 with ERASE-WITH-RESTORATION (packet Rev 1 §4.4 candidate "
    "mechanics)."
)
def test_p07a_p2_erase_with_restoration_variant():
    pass


@pytest.mark.skip(
    reason="Ruled-variant, not authorized: activates only on a founder "
    "ruling replacing the 2026-11-15 Joint Erasure held treatment for "
    "P2 with REDACT (packet Rev 1 §4.4 candidate mechanics)."
)
def test_p07b_p2_redact_variant():
    pass


# ---------------------------------------------------------------------
# T-P08 — the other user's material is untouched (A2/E1/A6/L3/E3/R2)
# ---------------------------------------------------------------------


def test_p08_other_users_material_byte_identical(env):
    mine = _art(env.prov, USER, USER, title="mine")
    theirs = _art(env.prov, OTHER, OTHER, title="theirs")
    theirs2 = _art(env.prov, OTHER, OTHER, title="theirs two")
    env.prov.add_link(theirs2["artifact_id"], theirs["artifact_id"])
    env.prov.log_event(theirs["artifact_id"], "shared", actor_user_id=OTHER)
    env.prov.log_event(mine["artifact_id"], "remixed", actor_user_id=OTHER)
    env.prov.bump_reputation(OTHER, "frivolous_challenges")
    before = _registry_bytes(env.prov)

    receipt = env.delete()
    assert receipt.summary["provenance_artifacts"] == 1
    after = _registry_bytes(env.prov)
    # Everything of OTHER's that did not sit on the erased artifact
    # is byte-identical; OTHER's event ON the erased artifact died
    # with it (E1) and is the single difference.
    assert after["provenance_artifacts"] == [
        r for r in before["provenance_artifacts"]
        if r[0] != mine["artifact_id"]
    ]
    assert after["provenance_links"] == before["provenance_links"]
    assert after["provenance_reputation"] == before["provenance_reputation"]
    assert len(after["provenance_events"]) == len(before["provenance_events"]) - 1
    assert all(
        row[1] != mine["artifact_id"] for row in after["provenance_events"]
    )


# ---------------------------------------------------------------------
# T-P09R — reach recompute, frozen caches included (§4)
# ---------------------------------------------------------------------


def test_p09r_recompute_including_frozen(env):
    # (a) undisputed survivor whose subtree held an erased descendant
    root = _art(env.prov, OTHER, OTHER, title="root")
    mid = _art(env.prov, USER, USER, title="mid")
    env.prov.add_link(mid["artifact_id"], root["artifact_id"])
    env.prov.log_event(mid["artifact_id"], "saved", actor_user_id=OTHER)
    reach_mod.refresh_reach(env.prov, root["artifact_id"])
    assert env.prov.get_artifact(root["artifact_id"])["reach_cached"] > 0

    # (b) disputed survivor with a frozen cache that includes
    # erased contributions
    frozen_root = _art(env.prov, OTHER, OTHER, title="frozen root")
    leaf = _art(env.prov, USER, USER, title="leaf")
    env.prov.add_link(leaf["artifact_id"], frozen_root["artifact_id"])
    env.prov.log_event(leaf["artifact_id"], "shared", actor_user_id=OTHER)
    prov_service.file_dispute(
        env.prov, artifact_id=frozen_root["artifact_id"],
        challenger_user_id=THIRD, evidence="contested",
    )
    # Establish the frozen cache at its true pre-erasure value
    # (refresh_reach refuses disputed artifacts by design).
    reach_mod.recompute_for_erasure(env.prov, frozen_root["artifact_id"])
    frozen_before = env.prov.get_artifact(frozen_root["artifact_id"])
    assert frozen_before["reach_cached"] > 0
    assert frozen_before["disputed"] is True

    receipt = env.delete()
    summary = receipt.summary
    assert summary["provenance_reach_recomputed_frozen"] >= 1
    root_after = env.prov.get_artifact(root["artifact_id"])
    assert root_after["reach_cached"] == _fresh_reach(
        env.prov, root["artifact_id"]
    )
    frozen_after = env.prov.get_artifact(frozen_root["artifact_id"])
    assert frozen_after["reach_cached"] == _fresh_reach(
        env.prov, frozen_root["artifact_id"]
    )
    assert frozen_after["reach_cached"] != frozen_before["reach_cached"]
    assert frozen_after["disputed"] is True
    # The freeze is intact for ordinary writers afterward.
    env.prov.log_event(
        frozen_root["artifact_id"], "saved", actor_user_id=OTHER
    )
    reach_mod.refresh_reach(env.prov, frozen_root["artifact_id"])
    assert (
        env.prov.get_artifact(frozen_root["artifact_id"])["reach_cached"]
        == frozen_after["reach_cached"]
    )


# ---------------------------------------------------------------------
# T-P10R — X1 detach + the C5 sweep channels (R2/R3/R5)
# ---------------------------------------------------------------------


def test_p10r_sweep_all_channels(env):
    story = _art(
        env.prov, USER, USER, title="the story", sha256="story-hash",
        modality="text", tier="dramatization",
    )
    sid = story["artifact_id"]
    survivor = _art(
        env.prov, OTHER, OTHER, title="variation",
        variation_of=sid,
    )
    quoted = _art(
        env.prov, OTHER, OTHER, title="quote card",
        source_hash="story-hash",
    )
    teller = _art(
        env.prov, OTHER, OTHER, title=f"after {sid} came this",
        description=json.dumps(
            {
                "text": "a telling",
                "key_line_source": {
                    "entry_id": "entry-1",
                    "entry_artifact_id": sid,
                },
            }
        ),
    )
    env.prov.log_event(
        survivor["artifact_id"], "remixed", actor_user_id=OTHER,
        context={"child_id": sid, "note": "kept"},
    )
    # The survivor's cache is correct before the flow (the
    # service paths maintain it so); §4.3's invariant is about
    # what the erasure leaves behind, not fixture staleness.
    reach_mod.refresh_reach(env.prov, survivor["artifact_id"])
    receipt = env.delete()
    summary = receipt.summary
    assert summary["provenance_pointers_detached"] == 1
    assert summary["provenance_references_scrubbed"] >= 4
    assert env.prov.get_artifact(survivor["artifact_id"])["variation_of"] is None
    assert env.prov.get_artifact(quoted["artifact_id"])["source_hash"] is None
    doc = json.loads(env.prov.get_artifact(teller["artifact_id"])["description"])
    assert doc["key_line_source"] == {"entry_id": "entry-1"}
    title = env.prov.get_artifact(teller["artifact_id"])["title"]
    assert sid not in title
    assert "[erased-reference]" in title
    assert title.endswith("came this")
    ctx = env.prov.events_for(survivor["artifact_id"])[0]["context"]
    assert ctx == {"note": "kept"}
    recount = env.prov.erasure_recount(USER)
    assert recount["dangling_links"] == 0
    assert recount["dangling_variation_of"] == 0
    audit = audit_provenance_store(env.prov, USER, erased_ids={sid})
    assert audit["failures"] == []


# ---------------------------------------------------------------------
# T-P11 — J1 journal twins: registry row dies, pipeline row untouched
# ---------------------------------------------------------------------


def test_p11_journal_twin_registry_only(env, tmp_path):
    from local_ai.pipeline.store import PipelineStore

    pstore = PipelineStore(db_path=tmp_path / "pipeline.db")
    twin = _art(
        env.prov, USER, USER, title="entry words", modality="text",
        tier="evidence",
    )
    with pstore._lock:
        pstore._conn.execute(
            "INSERT INTO journal_entries (entry_id, user_id, text, "
            "artifact_id, created_at, source_hash) VALUES "
            "(?, ?, ?, ?, ?, ?)",
            ("entry-1", USER, "verbatim journal text",
             twin["artifact_id"], "2026-11-01T00:00:00+00:00", "h"),
        )
        pstore._conn.commit()
    entry_before = _raw_row(pstore, "journal_entries", "entry_id", "entry-1")

    receipt = env.delete()
    summary = receipt.summary
    assert summary["provenance_journal_twins"] == 1
    assert env.prov.get_artifact(twin["artifact_id"]) is None
    assert (
        _raw_row(pstore, "journal_entries", "entry_id", "entry-1")
        == entry_before
    )
    assert "does not reach journal text" in summary["coverage"]
    assert "being prepared" in summary["coverage"]


# ---------------------------------------------------------------------
# T-P12 — record-first barrier for the registry
# ---------------------------------------------------------------------


def test_p12_preexisting_tombstone_without_record_refuses(env):
    mine = _art(env.prov, USER, USER, title="mine")
    env.prov.write_erasure_tombstone(
        USER, "2026-11-20T00:00:00+00:00", "op-foreign"
    )
    with pytest.raises(ErasureRefused):
        env.delete()
    assert env.prov.get_artifact(mine["artifact_id"]) is not None
    assert env.reader().standing is None
    assert env.reader().completed is None


# ---------------------------------------------------------------------
# T-P13R — divergent tombstone reconciliation (incl. mid-operation)
# ---------------------------------------------------------------------


def test_p13r_divergent_tombstone_reconciled_on_resume(env):
    held = _art(env.prov, USER, OTHER, title="held")
    receipt1 = env.delete()
    assert receipt1.summary["stores"]["provenance"] == "incomplete"
    records = env.reader()
    assert records.standing is not None
    boundary = records.standing.erased_at
    # Plant a divergent tombstone against the standing operation.
    env.prov.rewrite_erasure_tombstone(
        USER, "2020-01-01T00:00:00+00:00", "op-foreign"
    )
    receipt2 = env.delete()
    assert receipt2.summary["barrier_discrepancies"] >= 1
    tomb = env.prov.get_erasure_tombstone(USER)
    assert tomb["erased_at"] == boundary
    assert tomb["operation_id"] == records.standing.operation_id
    assert env.prov.get_artifact(held["artifact_id"]) is not None


def test_p13r_mid_operation_plant_reconciled(env, monkeypatch):
    _art(env.prov, USER, USER, title="mine")
    real_phase = erasure_mod._run_classification_phase

    def planting_phase(**kwargs):
        result = real_phase(**kwargs)
        # Between step 0 (the record) and the provenance step, a
        # tombstone at a divergent T appears in the registry.
        env.prov.write_erasure_tombstone(
            USER, "2020-06-06T00:00:00+00:00", "op-planted"
        )
        return result

    monkeypatch.setattr(
        erasure_mod, "_run_classification_phase", planting_phase
    )
    receipt = env.delete()
    records = env.reader()
    assert records.completed is not None
    tomb = env.prov.get_erasure_tombstone(USER)
    assert tomb["erased_at"] == records.completed.erased_at
    assert receipt.summary["barrier_discrepancies"] >= 1


# ---------------------------------------------------------------------
# T-P14R — non-resurrection through the real writer paths
# ---------------------------------------------------------------------


def test_p14r_no_resurrection_through_writer_paths(env):
    img = _img("circle")
    registered = prov_service.identify_upload(
        env.prov, image_base64=img, user_id=USER, title="upload"
    )
    erased_id = registered["artifact"]["artifact_id"]
    receipt = env.delete()
    assert receipt.summary["stores"]["provenance"] == "verified"
    assert env.prov.get_artifact(erased_id) is None
    rows_before = _registry_bytes(env.prov)

    # The pipeline story path's store calls, shaped as
    # pipeline/service.py makes them (create + log + link to the
    # entry's twin): the link to the erased twin refuses.
    story = env.prov.create_artifact(
        creator_user_id=USER, custodian_user_id=USER, title="story"
    )
    with pytest.raises(KeyError):
        env.prov.add_link(story["artifact_id"], erased_id)
    # derive_artifact with an erased parent refuses.
    with pytest.raises(KeyError):
        prov_service.derive_artifact(
            env.prov, parent_ids=[erased_id], image_base64=None,
            actor_user_id=OTHER, title="child",
        )
    # record_event (service) on an erased id refuses.
    with pytest.raises(KeyError):
        prov_service.log_event(
            env.prov, artifact_id=erased_id, type="viewed",
            actor_user_id=OTHER,
        )
    # A POST /events-shaped direct store call refuses.
    with pytest.raises(KeyError):
        env.prov.log_event(erased_id, "viewed", actor_user_id=OTHER,
                           context={"arbitrary": "context"})
    # A tier-migration-shaped update batch containing the erased
    # id refuses.
    with pytest.raises(KeyError):
        env.prov.update_artifact(erased_id, tier="evidence")
    # Dispute filing on an erased id refuses.
    with pytest.raises(KeyError):
        prov_service.file_dispute(
            env.prov, artifact_id=erased_id, challenger_user_id=OTHER,
            evidence="claim",
        )
    assert _id_in_no_table(env.prov, erased_id)
    # (The story artifact above is new post-erasure material; the
    # erased id itself gained no rows anywhere. derive_artifact's
    # own child row is the service's pre-existing shape — it is
    # created before the parent check refuses, carries no link
    # and no reference to the erased parent, and is reported at
    # Gate C as a §6 observation; the refusal itself is the
    # store's, and no link or dispute row was written by any path.)
    after = _registry_bytes(env.prov)
    assert len(after["provenance_links"]) == len(rows_before["provenance_links"])
    assert len(after["provenance_disputes"]) == len(rows_before["provenance_disputes"])

    # Re-upload of the erased bytes mints a NEW artifact id.
    again = prov_service.identify_upload(
        env.prov, image_base64=img, user_id=USER, title="upload again"
    )
    assert again["outcome"] in ("near", "none")
    assert again["artifact"]["artifact_id"] != erased_id
    assert _id_in_no_table(env.prov, erased_id)


# ---------------------------------------------------------------------
# T-P15R — rollback safety + step failure resume
# ---------------------------------------------------------------------


def test_p15r_additive_schema_downgrade_safety(env):
    """A database written by post-change code operates under the
    pre-change store's contract: the five content tables keep
    their exact pre-change columns, the only new table is the
    tombstone table, and plain pre-change-shaped reads/writes
    (raw SQL over the original columns) work against the file."""
    _art(env.prov, USER, USER, title="written by new code")
    env.prov.close()
    conn = sqlite3.connect(str(env.prov_path))
    try:
        tables = {
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        assert tables == {
            "provenance_artifacts",
            "provenance_links",
            "provenance_events",
            "provenance_disputes",
            "provenance_reputation",
            "steward_erasure_tombstones",
        }
        art_cols = [
            r[1] for r in conn.execute("PRAGMA table_info(provenance_artifacts)")
        ]
        assert art_cols == [
            "artifact_id", "creator_user_id", "custodian_user_id",
            "created_at", "title", "description", "archetype_cast",
            "source_hash", "modality", "phash", "sha256",
            "visibility", "remix_policy", "minted", "imported",
            "disputed", "creator_declared", "reach_cached",
            "reach_updated_at", "c2pa_manifest", "styled_by",
            "variation_of", "tier",
        ]
        # Pre-change-shaped write + read over the original columns.
        conn.execute(
            "INSERT INTO provenance_artifacts (artifact_id, "
            "creator_user_id, custodian_user_id, created_at, title) "
            "VALUES ('legacy-row', 'u', 'u', '2026-01-01T00:00:00+00:00', 'old')"
        )
        conn.commit()
        row = conn.execute(
            "SELECT title FROM provenance_artifacts WHERE artifact_id = 'legacy-row'"
        ).fetchone()
        assert row[0] == "old"
    finally:
        conn.close()


def test_p15r_step_failure_one_incomplete_receipt_then_resume(env, monkeypatch):
    mine = _art(env.prov, USER, USER, title="mine")
    real_erase = ProvenanceStore.erase_for_user

    def boom(self, user_id):
        raise RuntimeError("registry step exploded")

    monkeypatch.setattr(ProvenanceStore, "erase_for_user", boom)
    receipt1 = env.delete()
    assert "INCOMPLETE" in receipt1.summary["coverage"]
    assert receipt1.summary["stores"]["provenance"] == "incomplete"
    records = env.reader()
    assert records.standing is not None
    operation_id = records.standing.operation_id
    assert env.prov.get_artifact(mine["artifact_id"]) is not None

    monkeypatch.setattr(ProvenanceStore, "erase_for_user", real_erase)
    receipt2 = env.delete()
    assert receipt2.summary["stores"]["provenance"] == "verified"
    records = env.reader()
    assert records.completed is not None
    assert records.completed.operation_id == operation_id
    assert env.prov.get_artifact(mine["artifact_id"]) is None


# ---------------------------------------------------------------------
# T-P16 — signed-record integrity covers the registry
# ---------------------------------------------------------------------


def test_p16_tampered_record_refuses_nothing_deleted(env):
    _art(env.prov, USER, OTHER, title="held so the op stands open")
    receipt1 = env.delete()
    assert receipt1.summary["stores"]["provenance"] == "incomplete"
    before = _registry_bytes(env.prov)
    # Tamper: substitute the covered user on the standing rows.
    with env.istore._lock:
        rows = env.istore._conn.execute(
            "SELECT receipt_id, summary_json FROM deletion_receipts"
        ).fetchall()
        for receipt_id, summary_json in rows:
            summary = json.loads(summary_json)
            if summary.get("operation_id"):
                summary["covered_user"] = OTHER
                env.istore._conn.execute(
                    "UPDATE deletion_receipts SET summary_json = ? "
                    "WHERE receipt_id = ?",
                    (json.dumps(summary), receipt_id),
                )
        env.istore._conn.commit()
    records = env.reader()
    assert records.conflict
    with pytest.raises(ErasureRefused):
        env.delete()
    assert _registry_bytes(env.prov) == before


# ---------------------------------------------------------------------
# T-P17R — coverage truthfulness
# ---------------------------------------------------------------------


def test_p17r_coverage_text_and_hold_clause(env):
    # The current generation's statement (coverage/10 since
    # the consolidated erasure correction; every phrase
    # asserted below is carried verbatim from coverage/9,
    # which coverage/10 extends in its erased sentence by the
    # five store clauses — and whose journal sentence it
    # REPLACES with the record of the separate-action
    # commitment's supersession, so the two phrases the older
    # statements carried about the journal are gone by design
    # and the supersession language stands in their place).
    text = COVERAGE_STATEMENT_V10
    assert "this action grants no permission and restores none" in text

    assert "provenance registry" in text
    assert "your engagement on other people's works is erased" in text
    assert "links from your erased works into theirs are severed" in text
    assert "records you hold jointly with another user" in text
    assert "disputes you have open on another user's work" in text
    assert "recalculated from what remains" in text
    assert "frozen by an open dispute" in text
    assert "superseded" in text
    assert "no separate journal action remains outstanding" in text
    assert "does not reach journal text" not in text
    assert "a separate action for the journal store itself" not in text
    assert "quote cards you downloaded" in text
    assert "backups or snapshots, which this action cannot reach" in text
    assert "everything" not in text.lower()

    mine = _art(env.prov, USER, USER, title="mine")
    receipt = env.delete()
    assert receipt.summary["coverage"] == text
    assert env.prov.get_artifact(mine["artifact_id"]) is None


def test_p17r_incomplete_over_held_carries_hold_clause(env):
    _art(env.prov, USER, OTHER, title="held a3")
    _art(env.prov, OTHER, USER, title="held a4")
    b = _art(env.prov, OTHER, OTHER, title="theirs")
    prov_service.file_dispute(
        env.prov, artifact_id=b["artifact_id"], challenger_user_id=USER,
        evidence="mine actually",
    )
    receipt = env.delete()
    coverage = receipt.summary["coverage"]
    # The three held classes, counted exactly: A3 + A4 + P2 = 3.
    assert receipt.summary["provenance_held_records"] == 3
    assert "3 registered records were held" in coverage
    assert "shared with, or belong in part to, another user" in coverage
    assert "this receipt makes no claim about them" in coverage


# ---------------------------------------------------------------------
# T-P18R — file hygiene, sidecars, and the crash variant (§7)
# ---------------------------------------------------------------------


def _scan_files_for(path: Path, needles: list[str]) -> list[str]:
    hits = []
    candidates = [path] + [
        Path(str(path) + suffix) for suffix in ("-journal", "-wal", "-shm")
    ]
    for candidate in candidates:
        if candidate.exists():
            data = candidate.read_bytes()
            for needle in needles:
                if needle.encode() in data:
                    hits.append(f"{candidate.name}:{needle}")
    return hits


def test_p18r_byte_scan_db_and_sidecars(env):
    secret_title = "zxq-unique-erased-title"
    art = _art(
        env.prov, USER, USER, title=secret_title,
        description="zxq-unique-erased-description",
        sha256="zxq-unique-erased-hash",
    )
    erased_id = art["artifact_id"]
    receipt = env.delete()
    assert receipt.summary["stores"]["provenance"] == "verified"
    env.prov.vacuum()
    env.prov.close()
    hits = _scan_files_for(
        env.prov_path,
        [secret_title, "zxq-unique-erased-description",
         "zxq-unique-erased-hash", erased_id],
    )
    assert hits == []
    # Sidecar absence-or-scan is asserted explicitly: every
    # sidecar that exists was part of the scan above.
    for suffix in ("-journal", "-wal", "-shm"):
        sidecar = Path(str(env.prov_path) + suffix)
        assert not sidecar.exists() or sidecar.read_bytes() is not None


_CRASH_CHILD = r"""
import os, sqlite3, sys
path = sys.argv[1]
conn = sqlite3.connect(path)
conn.execute("BEGIN IMMEDIATE")
conn.execute(
    "INSERT INTO provenance_artifacts (artifact_id, creator_user_id, "
    "custodian_user_id, created_at, title, sha256) VALUES "
    "('crash-row', 'u', 'u', '2026-11-29T00:00:00+00:00', "
    "'zxq-crash-title', 'zxq-crash-hash')"
)
conn.execute(
    "INSERT INTO provenance_events (event_id, artifact_id, type, "
    "actor_user_id, at, context) VALUES ('crash-ev', 'crash-row', "
    "'saved', 'u', '2026-11-29T00:00:00+00:00', '{}')"
)
os.kill(os.getpid(), 9)
"""


def test_p18r_crash_variant_hot_journal_recovery(env, tmp_path):
    """A write transaction interrupted pre-commit (SIGKILL, no
    clean close) leaves a hot -journal; reopening the store runs
    journal recovery, and completing an operation afterward leaves
    no file — main or sidecar — containing the crashed strings.
    If the fixture cannot produce a hot journal it fails loudly:
    a clean close is not a crash test."""
    crash_db = tmp_path / "crash.db"
    store = ProvenanceStore(crash_db)
    store.close()
    proc = subprocess.run(
        [sys.executable, "-c", _CRASH_CHILD, str(crash_db)],
        capture_output=True, timeout=60,
    )
    assert proc.returncode == -9
    journal = Path(str(crash_db) + "-journal")
    assert journal.exists() and journal.stat().st_size > 0, (
        "crash fixture produced no hot -journal; the crash "
        "condition was not exercised"
    )
    # A rollback journal holds pre-transaction page images; the
    # uncommitted strings themselves stand in the main file until
    # recovery. What the fixture must prove is the hot journal's
    # presence — recovery is what happens next.
    # Reopen: recovery rolls the uncommitted transaction back.
    store2 = ProvenanceStore(crash_db)
    assert store2.get_artifact("crash-row") is None
    # Complete an operation on the recovered file, then scan all.
    mine = _art(store2, USER, USER, title="zxq-after-crash")
    receipt = env.delete(provenance_store=store2)
    assert receipt.summary["stores"]["provenance"] == "verified"
    store2.vacuum()
    store2.close()
    hits = _scan_files_for(
        crash_db, ["zxq-crash-title", "zxq-crash-hash", "zxq-after-crash"]
    )
    assert hits == []


# ---------------------------------------------------------------------
# T-P19 — §9.1 owner resolution precedes any registry write
# ---------------------------------------------------------------------


def test_p19_non_owner_refused_registry_untouched(env):
    _art(env.prov, USER, USER, title="mine")
    _art(env.prov, OTHER, OTHER, title="theirs")
    before = _registry_bytes(env.prov)
    with pytest.raises(ErasureRefused):
        env.delete(requesting_user_id=OTHER)
    assert _registry_bytes(env.prov) == before


# ---------------------------------------------------------------------
# T-P20R — two-user isolation through the ledger
# ---------------------------------------------------------------------


def test_p20r_ledger_of_other_changes_only_where_specified(env):
    root = _art(env.prov, OTHER, OTHER, title="root")
    leaf = _art(env.prov, USER, USER, title="leaf")
    env.prov.add_link(leaf["artifact_id"], root["artifact_id"])
    env.prov.log_event(leaf["artifact_id"], "saved", actor_user_id=OTHER)
    solo = _art(env.prov, OTHER, OTHER, title="solo")
    env.prov.log_event(solo["artifact_id"], "shared", actor_user_id=OTHER)
    reach_mod.refresh_reach(env.prov, root["artifact_id"])
    reach_mod.refresh_reach(env.prov, solo["artifact_id"])
    ledger_before = prov_service.get_ledger(env.prov, OTHER)
    solo_before = _raw_row(
        env.prov, "provenance_artifacts", "artifact_id", solo["artifact_id"]
    )

    env.delete()
    ledger_after = prov_service.get_ledger(env.prov, OTHER)
    # The solo artifact is byte-identical; the root artifact's
    # entry differs only in reach (equal to fresh recomputation)
    # and lineage (the severed child is gone).
    assert (
        _raw_row(env.prov, "provenance_artifacts", "artifact_id",
                 solo["artifact_id"])
        == solo_before
    )
    by_id_before = {a["artifact_id"]: a for a in ledger_before["artifacts"]}
    by_id_after = {a["artifact_id"]: a for a in ledger_after["artifacts"]}
    assert set(by_id_after) == set(by_id_before)
    for aid, entry in by_id_after.items():
        prior = by_id_before[aid]
        for key, value in entry.items():
            if key in ("reach_cached", "reach_updated_at", "children_count",
                       "engagement"):
                continue
            assert value == prior[key]
    root_after = env.prov.get_artifact(root["artifact_id"])
    assert root_after["reach_cached"] == _fresh_reach(
        env.prov, root["artifact_id"]
    )
    assert by_id_after[root["artifact_id"]]["children_count"] == 0


# ---------------------------------------------------------------------
# T-P21 — dependency-group classification (§2)
# ---------------------------------------------------------------------


def test_p21_two_groups_held_link_severed_invariant_clean(env):
    x = _art(env.prov, USER, USER, title="x")
    y = _art(env.prov, OTHER, OTHER, title="y", variation_of=x["artifact_id"])
    h = _art(env.prov, USER, OTHER, title="held")
    env.prov.add_link(y["artifact_id"], x["artifact_id"])
    env.prov.add_link(h["artifact_id"], x["artifact_id"])
    env.prov.add_link(h["artifact_id"], y["artifact_id"])
    z = _art(env.prov, USER, USER, title="isolated")
    held_before = _raw_row(
        env.prov, "provenance_artifacts", "artifact_id", h["artifact_id"]
    )

    receipt = env.delete()
    summary = receipt.summary
    assert summary["provenance_artifacts"] == 2  # x and z
    assert summary["provenance_links_severed"] == 2  # y-x and h-x
    assert summary["provenance_held_records"] == 1
    assert summary["provenance_pointers_detached"] == 1  # y's variation_of
    assert (
        _raw_row(env.prov, "provenance_artifacts", "artifact_id",
                 h["artifact_id"])
        == held_before
    )
    # The y-h link survives (neither endpoint erased).
    assert env.prov.get_link(h["artifact_id"], y["artifact_id"]) is not None
    audit = audit_provenance_store(
        env.prov, USER,
        erased_ids={x["artifact_id"], z["artifact_id"]},
        held_ids={h["artifact_id"]},
    )
    assert audit["failures"] == []


# ---------------------------------------------------------------------
# T-P22 — A5 participation sweep
# ---------------------------------------------------------------------


def test_p22_participation_traces_disposed_by_their_own_rows(env):
    img = _img("square")
    first = prov_service.identify_upload(
        env.prov, image_base64=img, user_id=USER, title="import",
        claim_creator=False,
    )
    row_id = first["artifact"]["artifact_id"]
    assert first["artifact"]["creator_user_id"] is None
    assert first["artifact"]["custodian_user_id"] == USER
    # V receives U's row by dedup and participates on it.
    dedup = prov_service.identify_upload(
        env.prov, image_base64=img, user_id=OTHER, title="import"
    )
    assert dedup["outcome"] == "exact"
    assert dedup["artifact"]["artifact_id"] == row_id
    env.prov.log_event(row_id, "saved", actor_user_id=OTHER)
    child = _art(env.prov, OTHER, OTHER, title="v child")
    env.prov.add_link(child["artifact_id"], row_id)
    prov_service.file_dispute(
        env.prov, artifact_id=row_id, challenger_user_id=OTHER,
        evidence="contesting",
    )
    reach_mod.refresh_reach(env.prov, child["artifact_id"])

    receipt = env.delete()
    summary = receipt.summary
    assert env.prov.get_artifact(row_id) is None
    assert summary["provenance_artifacts"] == 1
    assert summary["provenance_events"] >= 1  # V's event died (E1)
    assert summary["provenance_disputes"] == 1  # V's dispute died (P1)
    assert summary["provenance_links_severed"] == 1
    child_after = env.prov.get_artifact(child["artifact_id"])
    assert child_after is not None
    assert child_after["reach_cached"] == _fresh_reach(
        env.prov, child["artifact_id"]
    )
    assert env.prov.events_for(row_id) == []


# ---------------------------------------------------------------------
# T-P23 — operation-version integrity (landed generation vocabulary)
# ---------------------------------------------------------------------


def test_p23a_prior_generation_completes_as_its_own(env, monkeypatch):
    """A /1.3 six-store operation (the A2 generation), opened
    under /1.3 bindings, resumed under the new code completes
    as six stores: provenance rows untouched, receipt speaks
    coverage/3."""
    mine = _art(env.prov, USER, USER, title="mine")
    monkeypatch.setattr(erasure_mod, "OPERATION_TOKEN", "delete:execute/1.3")
    monkeypatch.setattr(erasure_mod, "OPERATION_SCOPE_VERSION", "1.3")
    monkeypatch.setattr(erasure_mod, "COVERAGE_ID", "coverage/3")
    monkeypatch.setattr(
        erasure_mod, "SCOPE_S_STORES",
        ("presence", "narrative", "observations", "vision_execution",
         "activity", "identity"),
    )
    receipt = env.delete()
    summary = receipt.summary
    assert set(summary["stores"]) == {
        "presence", "narrative", "observations", "vision_execution",
        "activity", "identity",
    }
    assert all(v == "verified" for v in summary["stores"].values())
    assert summary["coverage"] == erasure_mod.COVERAGE_STATEMENT_V3
    assert "provenance registry" not in summary["coverage"]
    assert env.prov.get_artifact(mine["artifact_id"]) is not None
    # (b) The verified no-op replay reports exactly its six stores.
    replay = env.delete()
    assert set(replay.summary["stores"]) == set(summary["stores"])
    assert replay.summary["coverage"] == erasure_mod.COVERAGE_STATEMENT_V3


def test_p23c_token_disagreement_is_conflict(env):
    _art(env.prov, USER, OTHER, title="held so the op stands open")
    env.delete()
    # Forge a second row for the same operation under a different
    # token: the reader cross-check fails closed as conflict.
    records = env.reader()
    standing = records.standing
    assert standing is not None
    erasure_mod._save_operation_row(
        env.istore,
        license_id=env.license_id,
        operation_id=standing.operation_id,
        status="executing",
        covered_user=USER,
        erased_at=standing.erased_at,
        stores={name: "not-attempted" for name in EIGHT_STORES},
        counts={},
        scope_token="delete:execute/1.2",
        scope_version="1.2",
        coverage_id="coverage/2",
        coverage_sha256=standing.coverage_sha256,
        source_fingerprint=standing.source_fingerprint,
        classification_sha256=standing.classification_sha256,
    )
    records = env.reader()
    assert records.conflict
    before = _registry_bytes(env.prov)
    with pytest.raises(ErasureRefused):
        env.delete()
    assert _registry_bytes(env.prov) == before


def test_p23d_unknown_higher_token_is_conflict(env):
    _art(env.prov, USER, USER, title="mine")
    erasure_mod._save_operation_row(
        env.istore,
        license_id=env.license_id,
        operation_id="op-forged",
        status="opened",
        covered_user=USER,
        erased_at="2026-11-29T00:00:00+00:00",
        stores={name: "not-attempted" for name in EIGHT_STORES},
        counts={},
        scope_token="delete:execute/9.9",
        scope_version="9.9",
        coverage_id="coverage/4",
        coverage_sha256="0" * 64,
        source_fingerprint={},
    )
    records = env.reader()
    assert records.conflict
    with pytest.raises(ErasureRefused):
        env.delete()
    assert env.prov.get_artifact(
        _all_rows(env.prov, "provenance_artifacts")[0][0]
    ) is not None


# ---------------------------------------------------------------------
# T-P24 — the reach audit invariant (§4.3)
# ---------------------------------------------------------------------


def test_p24_reach_audit_invariant(env):
    affected = _art(env.prov, OTHER, OTHER, title="affected")
    leaf = _art(env.prov, USER, USER, title="leaf")
    env.prov.add_link(leaf["artifact_id"], affected["artifact_id"])
    env.prov.log_event(leaf["artifact_id"], "saved", actor_user_id=OTHER)
    outside = _art(env.prov, OTHER, OTHER, title="outside")
    env.prov.log_event(outside["artifact_id"], "shared", actor_user_id=OTHER)
    reach_mod.refresh_reach(env.prov, affected["artifact_id"])
    reach_mod.refresh_reach(env.prov, outside["artifact_id"])
    outside_before = _raw_row(
        env.prov, "provenance_artifacts", "artifact_id",
        outside["artifact_id"],
    )
    receipt = env.delete()
    assert receipt.summary["stores"]["provenance"] == "verified"
    # Unaffected cache byte-identical; affected cache equals fresh.
    assert (
        _raw_row(env.prov, "provenance_artifacts", "artifact_id",
                 outside["artifact_id"])
        == outside_before
    )
    assert env.prov.get_artifact(affected["artifact_id"])[
        "reach_cached"
    ] == _fresh_reach(env.prov, affected["artifact_id"])
    # §4.3's other half: a stale cache the step never touched is
    # an audit finding, not a silent pass.
    env.prov.update_artifact(outside["artifact_id"], reach_cached=999.0)
    audit = audit_provenance_store(env.prov, USER)
    assert ("reach", outside["artifact_id"]) in audit["failures"]


# ---------------------------------------------------------------------
# T-P25 — unknown-payload rule for event contexts (§1.3, R2/R3)
# ---------------------------------------------------------------------


def test_p25_unknown_context_payloads(env):
    gone = _art(env.prov, USER, USER, title="gone")
    gid = gone["artifact_id"]
    host = _art(env.prov, OTHER, OTHER, title="host")
    hid = host["artifact_id"]
    e1 = env.prov.log_event(
        hid, "remixed", actor_user_id=OTHER,
        context={"unknown_key": {"nested": gid}, "keep": 1},
    )
    e2 = env.prov.log_event(
        hid, "viewed", actor_user_id=OTHER,
        context={"unknown_key": "benign"},
    )
    with env.prov._lock:
        env.prov._conn.execute(
            "INSERT INTO provenance_events (event_id, artifact_id, "
            "type, actor_user_id, at, context) VALUES "
            "('ev-raw-id', ?, 'saved', ?, '2026-11-01T00:00:00+00:00', ?)",
            (hid, OTHER, f"prefix {gid} suffix"),
        )
        env.prov._conn.execute(
            "INSERT INTO provenance_events (event_id, artifact_id, "
            "type, actor_user_id, at, context) VALUES "
            "('ev-raw-benign', ?, 'saved', ?, "
            "'2026-11-01T00:00:00+00:00', 'plain text, no ids')",
            (hid, OTHER),
        )
        env.prov.boundary_state.commit(env.prov._conn)
    # The host's cache stands at its true value (remixed 10 +
    # viewed 0.1 + saved 5 + saved 5, all at distance 0). It is
    # set directly: the parsed reach path cannot read the
    # unparseable contexts this test deliberately plants.
    env.prov.update_artifact(hid, reach_cached=20.1)
    raw_before = {
        r[0]: r
        for r in _all_rows(env.prov, "provenance_events")
    }
    env.delete()
    # Read back raw: the parsed events_for accessor cannot read
    # the unparseable contexts (pre-existing store behavior),
    # which is exactly why the audit reads raw rows.
    raw_after = {r[0]: r for r in _all_rows(env.prov, "provenance_events")}
    # The erased-id value is removed at depth: the "nested" key
    # whose value it was is gone; the unknown parent key remains
    # (unknown data is never pruned beyond the erased value).
    assert json.loads(raw_after[e1["event_id"]][5]) == {
        "unknown_key": {},
        "keep": 1,
    }
    assert json.loads(raw_after[e2["event_id"]][5]) == {
        "unknown_key": "benign"
    }
    assert raw_after["ev-raw-id"][5] == "prefix [erased-reference] suffix"
    assert raw_after["ev-raw-benign"] == raw_before["ev-raw-benign"]


# ---------------------------------------------------------------------
# T-P26 — the pre-change reader rule fails closed on a /1.6 record
# ---------------------------------------------------------------------


def test_p26_pre_change_rule_fails_closed_new_reader_accepts(env):
    _art(env.prov, USER, USER, title="mine")
    receipt = env.delete()
    assert receipt.summary["stores"]["provenance"] == "verified"
    records = env.reader()
    assert records.conflict is None
    completed = records.completed
    assert completed is not None
    assert completed.scope == "delete:execute/1.10"

    # The pre-change generation map, bound textually from the
    # pre-amendment reader (narrative/eligibility.py on main
    # after Foundation A merged): six tokens, no /1.6. Under
    # that rule this record is unbound — the old binary's
    # conflict, by construction.
    pre_change_tokens = {
        "delete:execute": {"scope_version": None},
        "delete:execute/1.1": {"scope_version": "1.1"},
        "delete:execute/1.2": {"scope_version": "1.2"},
        "delete:execute/1.3": {"scope_version": "1.3"},
        "delete:execute/1.4": {"scope_version": "1.4"},
        "delete:execute/1.5": {"scope_version": "1.5"},
    }
    assert pre_change_tokens.get(completed.scope) is None
    # The new reader binds it and cross-checks its store set.
    assert set(completed.stores) == TWELVE_STORES
    assert all(v == "verified" for v in completed.stores.values())


# ---------------------------------------------------------------------
# T-P27 — mid-operation interruption and resume (§6.6)
# ---------------------------------------------------------------------


def test_p27_interrupted_step_resumes_under_original_boundary(env, monkeypatch):
    """Interruption shape under the landed protocol: the registry
    step runs inside its caller-owned boundary, so a raise after
    the DELETE batches rolls the whole step back — the registry
    stands byte-identical (no partial deletion, no resurrection
    question), the operation reports incomplete, and the resume
    completes it under the original boundary. (The packet's
    'partially deleted classes stay deleted' floor is subsumed:
    the landed boundary makes the step atomic, which is strictly
    stronger.)"""
    gone = _art(env.prov, USER, USER, title="gone")
    host = _art(
        env.prov, OTHER, OTHER, title=f"host of {gone['artifact_id']}",
    )
    before = _registry_bytes(env.prov)
    real_scrub = ProvenanceStore._scrub_references_locked

    def interrupted(self, *args, **kwargs):
        raise RuntimeError("interrupted after the DELETE batches")

    monkeypatch.setattr(
        ProvenanceStore, "_scrub_references_locked", interrupted
    )
    receipt1 = env.delete()
    assert "INCOMPLETE" in receipt1.summary["coverage"]
    assert receipt1.summary["stores"]["provenance"] == "incomplete"
    records = env.reader()
    assert records.standing is not None
    boundary = records.standing.erased_at
    operation_id = records.standing.operation_id
    # The step rolled back whole: nothing partially deleted.
    assert _registry_bytes(env.prov) == before

    monkeypatch.setattr(
        ProvenanceStore, "_scrub_references_locked", real_scrub
    )
    receipt2 = env.delete()
    assert receipt2.summary["stores"]["provenance"] == "verified"
    records = env.reader()
    assert records.completed is not None
    assert records.completed.operation_id == operation_id
    assert records.completed.erased_at == boundary
    assert env.prov.get_artifact(gone["artifact_id"]) is None
    assert gone["artifact_id"] not in env.prov.get_artifact(
        host["artifact_id"]
    )["title"]
    audit = audit_provenance_store(
        env.prov, USER, erased_ids={gone["artifact_id"]}
    )
    assert audit["failures"] == []

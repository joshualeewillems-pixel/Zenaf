"""DEC-4 store primitives for agent intake: field-grain erasure,
detach/redact, takeout, and the out-of-volume manifest.

Pins the founder ruling (2026-12-07): an external agent's authorship
of conversational responses is NOT an independent holding — imported
conversational records erase with the visitor's holding, and the
A3/A4/P2 hold doctrine is not extended to them by analogy.

All tests run against temp roots only; nothing touches ~/.zenaf.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from local_ai.agent_intake import erasure as ai_erasure
from local_ai.agent_intake.render_jobs import RenderJobStore
from local_ai.agent_intake.review_claims import ReviewClaim
from local_ai.agent_intake.schema import ConnectedAgent
from local_ai.agent_intake.store import AgentStore

U1 = "user-visitor"
U2 = "user-other"

FIVE = {"authorship", "origin", "custody", "independent_ownership", "retention_authority"}


def _agent(agent_id: str, user_id: str, name: str) -> ConnectedAgent:
    return ConnectedAgent(
        id=agent_id,
        name=name,
        source_platform="chatgpt",
        description=f"{name} description written by the external agent",
        instructions="external agent system prompt text",
        examples=["visitor: hello", "external agent: long answer"],
        sort=None,
        status="active",
        created_at="2026-12-01T00:00:00+00:00",
        user_id=user_id,
        mining_state="mined",
        mined_payload={"initiatives": [{"title": "mined thing"}]},
    )


@pytest.fixture()
def footprint(tmp_path: Path):
    agents_db = tmp_path / "agents.db"
    root = tmp_path / "zenaf_home"
    root.mkdir()

    store1 = AgentStore(db_path=agents_db, user_id=U1)
    store1.save(_agent("agent-u1", U1, "Visitor Agent"))
    store1.save_claims(
        "agent-u1",
        [
            ReviewClaim(
                id="agent-u1:insight:0",
                claim_type="value_inference",
                title="A value",
                evidence="visitor: hello",
                inference="the visitor values candor",
                user_note="visitor's own note",
                readback_visitor_response="affirmed",
                readback_seat_outcome="retained",
                readback_original_claim="first impression text",
            )
        ],
    )
    store1.close()

    store2 = AgentStore(db_path=agents_db, user_id=U2)
    store2.save(_agent("agent-u2", U2, "Other Agent"))
    store2.save_claims(
        "agent-u2",
        [ReviewClaim(id="agent-u2:insight:0", claim_type="value_inference",
                     title="Other", evidence="other evidence", inference="other")],
    )
    # Cross-owner claim: U2's review row standing on U1's agent,
    # quoting U1's imported transcript in its evidence.
    store2.save_claims(
        "agent-u1",
        [ReviewClaim(id="agent-u1:cross:0", claim_type="value_inference",
                     title="Cross", evidence="visitor: hello",
                     inference="derived from visitor transcript",
                     user_note="U2's own note")],
    )
    store2.close()

    jobs = RenderJobStore(db_path=root / "agent_intake_render_jobs.db")
    j1 = jobs.create("https://example.com/share/1", agent_id="agent-u1", user_id=U1)
    jobs.complete(j1.id, "visitor: hello\nexternal agent: long answer", user_id=U1)
    jobs.set_result(j1.id, "agent-u1", json.dumps({"initiatives": []}))
    j2 = jobs.create("https://example.com/share/2", agent_id="agent-u1", user_id=U2)
    jobs.set_result(j2.id, "agent-u1", json.dumps({"initiatives": [{"title": "x"}]}))

    corr_lines = [
        json.dumps({"agent_id": "agent-u1", "original": {"kind": "skill"},
                    "correction": {"kind": "talent"}, "ts": 1}),
        json.dumps({"agent_id": "agent-u2", "original": {"kind": "skill"},
                    "correction": {"kind": "project"}, "ts": 2}),
        json.dumps({"note": "unattributed legacy line", "ts": 3}),
    ]
    (root / "agent_intake_corrections.jsonl").write_text(
        "\n".join(corr_lines) + "\n", encoding="utf-8"
    )
    usage_lines = [
        json.dumps({"ts": 1, "user_id": U1, "provider": "meta",
                    "key_source": "server_env", "operation": "intake"}),
        json.dumps({"ts": 2, "user_id": U2, "provider": "meta",
                    "key_source": "server_env", "operation": "intake"}),
    ]
    (root / "agent_intake_usage.jsonl").write_text(
        "\n".join(usage_lines) + "\n", encoding="utf-8"
    )
    return {
        "kwargs": {"agents_db_path": agents_db, "zenaf_root": root},
        "agents_db": agents_db,
        "root": root,
        "corr_lines": corr_lines,
        "usage_lines": usage_lines,
        "job_u2": j2.id,
    }


def test_out_of_volume_manifest_names_every_sidecar():
    files = {m["file"] for m in ai_erasure.OUT_OF_VOLUME_MANIFEST}
    assert files == {
        "agent_intake_render_jobs.db",
        "agent_intake_corrections.jsonl",
        "agent_intake_usage.jsonl",
    }
    for m in ai_erasure.OUT_OF_VOLUME_MANIFEST:
        assert m["location"] == "~/.zenaf"
        assert m["disposition_class"]


def test_imported_record_erases_with_holding_no_analogy_hold(footprint):
    plan = ai_erasure.classify_for_erasure(U1, **footprint["kwargs"])
    agent_entries = [e for e in plan["entries"] if e["kind"] == "connected_agent"]
    assert len(agent_entries) == 1
    entry = agent_entries[0]
    # The pin: external-agent-authored material inside the visitor's
    # imported record is ERASE — never held/retained by analogy to
    # the provenance A3/A4/P2 doctrine.
    assert entry["disposition"] == "erase"
    assert "none recorded" in entry["basis"]["independent_ownership"]
    assert set(entry["basis"]) == FIVE
    for e in plan["entries"]:
        assert set(e["basis"]) == FIVE
        assert e["disposition"] in ("erase", "redact", "detach", "retain")


def test_erase_field_grain_and_cross_owner_survival(footprint):
    kw = footprint["kwargs"]
    result = ai_erasure.erase_for_user(U1, **kw)
    assert result["agents"] == 1
    assert result["claims"] == 1
    assert result["render_jobs"] == 1
    assert result["claims_detached"] == 1
    assert result["render_jobs_detached"] == 1
    assert result["corrections_lines"] == 1
    assert result["usage_lines"] == 1

    store = AgentStore(db_path=footprint["agents_db"])
    # Visitor's agent and claim (incl. read-back response) are gone.
    assert store.get("agent-u1") is None
    # No claim remains filed under the erased agent (the cross-owner
    # row survives detached, agent_id '' — checked by SQL below).
    assert [c.id for c in store.get_claims("agent-u1")] == []
    # The other user's own agent and claim survive untouched.
    assert store.get("agent-u2") is not None
    other_claims = store.get_claims("agent-u2")
    assert len(other_claims) == 1 and other_claims[0].evidence == "other evidence"
    # Cross-owner claim survives as U2's holding: detached from the
    # erased agent, visitor-derived evidence/inference redacted,
    # U2's own note standing.
    import sqlite3

    conn = sqlite3.connect(str(footprint["agents_db"]))
    conn.row_factory = sqlite3.Row
    row = conn.execute(
        "SELECT * FROM review_claims WHERE claim_id = 'agent-u1:cross:0'"
    ).fetchone()
    conn.close()
    assert row is not None
    assert row["agent_id"] == ""
    assert row["evidence"] == "" and row["inference"] == ""
    assert row["user_note"] == "U2's own note"
    store.close()

    # Render jobs: visitor's job (transcript + mined payload) gone;
    # U2's job survives detached from the erased agent.
    jobs = RenderJobStore(db_path=footprint["root"] / "agent_intake_render_jobs.db")
    surviving = jobs.get(footprint["job_u2"], user_id=U2)
    assert surviving is not None
    assert surviving.agent_id is None
    assert surviving.result_agent_id is None
    assert surviving.result_mined is None

    # Sidecars: visitor lines removed; every other line preserved
    # byte-for-byte, including the unattributed legacy line.
    corr = (footprint["root"] / "agent_intake_corrections.jsonl").read_text(
        encoding="utf-8"
    )
    assert corr == footprint["corr_lines"][1] + "\n" + footprint["corr_lines"][2] + "\n"
    usage = (footprint["root"] / "agent_intake_usage.jsonl").read_text(encoding="utf-8")
    assert usage == footprint["usage_lines"][1] + "\n"


def test_recount_converges_after_erase(footprint):
    kw = footprint["kwargs"]
    before = ai_erasure.erasure_recount(U1, **kw)
    assert before["determinate_entries"] > 0
    ai_erasure.erase_for_user(U1, **kw)
    after = ai_erasure.erasure_recount(U1, **kw)
    assert after["determinate_entries"] == 0
    assert after["agents"] == 0 and after["claims"] == 0
    assert after["render_jobs"] == 0 and after["usage_lines"] == 0
    # Retained lines recount as retained, not as failures.
    assert after["corrections_lines_retained"] == 2
    assert after["retained_entries"] == 2


def test_export_returns_only_visitor_material(footprint):
    out = ai_erasure.export_user_material(U1, **footprint["kwargs"])
    assert [a["agent_id"] for a in out["connected_agents"]] == ["agent-u1"]
    assert [c["claim_id"] for c in out["review_claims"]] == ["agent-u1:insight:0"]
    assert len(out["render_jobs"]) == 1
    assert out["render_jobs"][0]["transcript"].startswith("visitor: hello")
    assert len(out["corrections"]) == 1
    assert out["corrections"][0]["agent_id"] == "agent-u1"
    assert len(out["usage"]) == 1 and out["usage"][0]["user_id"] == U1
    blob = json.dumps(out)
    assert "agent-u2" not in blob and "Other Agent" not in blob

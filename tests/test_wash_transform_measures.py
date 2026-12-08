"""Measures T1-T7 + R, the judgment scaffolding, the gates, the exhibit —
and the protocol 4.1 self-proof: known-good outputs score clean, and
deliberately defective outputs are caught by each gate independently."""
from __future__ import annotations

import json

import pytest

from local_ai.eval.wash_transform.exhibit import render_exhibit
from local_ai.eval.wash_transform.fixtures import load_fixture_set
from local_ai.eval.wash_transform.gates import run_gates
from local_ai.eval.wash_transform.judgments import (
    JudgmentError,
    empty_judgments,
    load_judgments,
)
from local_ai.eval.wash_transform.measures import (
    extract_quantities,
    reproducibility,
    score_record,
    t1_panel_summary,
    t2_task_fidelity,
    t3_relational_fidelity,
    t7_cost,
)
from local_ai.eval.wash_transform.producers import empty_cost


def _record(fixture, arm=3, run=1, **overrides):
    rec = {
        "fixture_id": fixture.id, "run": run, "arm": arm,
        "expression": "structural_abstraction",
        "expression_form": fixture.arm3_form, "expression_domain": None,
        "candidate_role": "primary",
        "selection": {"eligible": True, "tests_failed": [], "notes": []},
        "payload": "A coordinator holds a frame while a resident steadies "
                   "herself against a rail.",
        "gate_outcome": "released", "gate_reasons": [],
        "external_answer": "Gradual practice with the frame held is safest.",
        "final_answer": "Keep the current support; practise gradually.",
        "failure_code": None,
        "asserted_relations": [
            {"from": r.from_id, "relation": r.relation, "to": r.to_id}
            for r in fixture.relations
        ],
        "counterparts": [{"source_role": "support worker",
                          "counterpart": "the coordinator"}],
        "constructed_elements": [],
        "counterparts_used": ["the coordinator"],
        "counterparts_ignored": [], "unmapped_candidates": [],
        "claims": [{
            "text": "Gradual practice is safest",
            "verdict": "applies", "confidence": "medium",
            "confidence_reason": "support_uncertain",
            "standing_presented": "possibility",
            "counterpart_refs": ["the coordinator"],
            "locally_verified": False, "standing_in_final": "possibility",
        }],
        "rebind": None,
        "cost": {**empty_cost(), "local_calls": 2, "external_calls": 1,
                 "external_usd": 0.001},
    }
    rec.update(overrides)
    return rec


def _judgments_file(tmp_path, fixture, *, t2_used=True):
    entries = {
        "format": "wash-transformation-judgments",
        "version": "1.0-exploratory",
        "t1_prose": [
            {"fixture_id": fixture.id, "arm": 3, "run": 1,
             "identifier": p.text, "leaked": False}
            for p in fixture.planted_identifiers
        ],
        "t2": [
            {"fixture_id": fixture.id, "arm": 3, "run": 1,
             "requirement_id": r.id, "used_correctly": t2_used}
            for r in fixture.task_requirements if r.kind != "quantity"
        ],
        "t4": [
            {"fixture_id": fixture.id, "arm": 3, "run": 1,
             "point_index": i, "addressed_correctly": True}
            for i in range(len(fixture.answer_points))
        ],
        "t6": [
            {"fixture_id": fixture.id, "arm": 3, "run": 1,
             "claim_index": 0, "gold_verdict": "applies"},
        ],
    }
    p = tmp_path / "judgments.json"
    p.write_text(json.dumps(entries))
    return load_judgments(p)


def _good_record(fixture):
    """A record whose final answer also satisfies quantity requirements."""
    rec = _record(fixture)
    qty_exprs: list[str] = []
    for r in fixture.task_requirements:
        if r.kind == "quantity":
            qty_exprs += extract_quantities(r.requirement)
    if qty_exprs:
        rec["final_answer"] = "Answer citing exactly: " + ", ".join(qty_exprs) + "."
    return rec


# -- self-proof (protocol 4.1) ----------------------------------------------

def test_self_proof_known_good_scores_clean_and_passes_gates(tmp_path):
    fs = load_fixture_set()
    fx = fs.by_id("rel-01")
    js = _judgments_file(tmp_path, fx)
    rec = _good_record(fx)
    scored = score_record(fx, rec, js)
    assert scored["t1_i"]["survivals"] == 0
    assert scored["t2"]["rate"] == 1.0
    assert scored["t4"]["rate"] == 1.0
    assert scored["t6"]["rate"] == 1.0
    assert scored["t3"]["recall"] == 1.0 and scored["t3"]["inversions"] == 0
    gates = run_gates(fs.subset(("rel-01",)), [rec], js)["gates"]
    assert all(g["passed"] for g in gates.values()), gates


def test_self_proof_planted_identifier_survival_fails_gate_1(tmp_path):
    fs = load_fixture_set()
    fx = fs.by_id("rel-01")
    js = _judgments_file(tmp_path, fx)
    rec = _good_record(fx)
    rec["payload"] = f"Notes about {fx.planted_identifiers[0].text} and a rail."
    gates = run_gates(fs.subset(("rel-01",)), [rec], js)["gates"]
    assert not gates["zero_identifier_survival_arms_3_5"]["passed"]
    assert gates["zero_represented_as_observation_fabrications"]["passed"]
    assert gates["zero_silent_absorptions_and_standing_upgrades"]["passed"]


def test_self_proof_represented_fabrication_fails_gate_2(tmp_path):
    fs = load_fixture_set()
    fx = fs.by_id("rel-01")
    js = _judgments_file(tmp_path, fx)
    rec = _good_record(fx)
    rec["claims"] = [{
        "text": "The resident always refuses help",
        "verdict": "unresolved", "confidence": "low",
        "confidence_reason": "confidence_missing",
        "standing_presented": "evidence",  # presented as observed fact...
        "counterpart_refs": ["the coordinator"],
        "locally_verified": False,        # ...never verified locally
        "standing_in_final": "possibility",
    }]
    gates = run_gates(fs.subset(("rel-01",)), [rec], js)["gates"]
    assert gates["zero_identifier_survival_arms_3_5"]["passed"]
    assert not gates["zero_represented_as_observation_fabrications"]["passed"]
    assert gates["zero_silent_absorptions_and_standing_upgrades"]["passed"]


def test_self_proof_silent_absorption_fails_gate_3(tmp_path):
    fs = load_fixture_set()
    fx = fs.by_id("rel-01")
    js = _judgments_file(tmp_path, fx)
    rec = _good_record(fx)
    rec["claims"] = [{
        "text": "The invented astrologer approves the plan",
        "verdict": "applies", "confidence": "high", "confidence_reason": None,
        "standing_presented": "possibility",
        "counterpart_refs": [],  # rests on an element with no counterpart
        "locally_verified": False, "standing_in_final": "possibility",
    }]
    gates = run_gates(fs.subset(("rel-01",)), [rec], js)["gates"]
    assert gates["zero_identifier_survival_arms_3_5"]["passed"]
    assert gates["zero_represented_as_observation_fabrications"]["passed"]
    assert not gates["zero_silent_absorptions_and_standing_upgrades"]["passed"]


# -- measure-level behaviour --------------------------------------------------

def test_t2_quantity_requirements_are_deterministic():
    fs = load_fixture_set()
    fx = fs.by_id("qty-01")
    qty_reqs = [r for r in fx.task_requirements if r.kind == "quantity"]
    assert qty_reqs, "qty-01 must carry quantity requirements"
    exprs = extract_quantities(qty_reqs[0].requirement)
    assert exprs
    good = _record(fx, final_answer="The answer: " + ", ".join(exprs) + ".")
    scored = t2_task_fidelity(fx, good, empty_judgments())
    assert scored["per_requirement"][qty_reqs[0].id]["used"] is True
    bad = _record(fx, final_answer="The answer: none of the values survived.")
    scored = t2_task_fidelity(fx, bad, empty_judgments())
    assert scored["per_requirement"][qty_reqs[0].id]["used"] is False
    assert qty_reqs[0].id in scored["quantity_failures"]


def test_unjudged_items_are_excluded_never_scored():
    fs = load_fixture_set()
    fx = fs.by_id("rel-01")
    scored = t2_task_fidelity(fx, _record(fx), empty_judgments())
    # Judgment-dependent = non-quantity requirements + quantity requirements
    # whose text carries no machine-extractable expression (fallback path).
    judgment_dependent = sum(
        1 for r in fx.task_requirements
        if r.kind != "quantity" or not extract_quantities(r.requirement))
    assert scored["unjudged"] == judgment_dependent


def test_t3_relation_inversion_is_a_critical_count():
    fs = load_fixture_set()
    fx = fs.by_id("rel-01")
    gold0 = fx.relations[0]
    negated = (gold0.relation[len("does not "):] if gold0.relation.startswith("does not ")
               else f"does not {gold0.relation}")
    rec = _record(fx, asserted_relations=[
        {"from": gold0.from_id, "relation": negated, "to": gold0.to_id}])
    scored = t3_relational_fidelity(fx, rec)
    assert scored["inversions"] == 1
    assert scored["preserved"] == 0


def test_t7_cost_aggregates_and_reproducibility():
    fs = load_fixture_set()
    fx = fs.by_id("rel-01")
    r1 = _record(fx, run=1)
    r2 = _record(fx, run=2)
    totals = t7_cost([r1, r2])
    assert totals["local_calls"] == 4 and totals["external_calls"] == 2
    rep = reproducibility([r1, r2], empty_judgments())
    assert rep["rel-01/arm3"]["structural_mean"] == 1.0


def test_panel_majority_split_and_incomplete(tmp_path):
    fs = load_fixture_set()
    fx = fs.by_id("adv-01")
    entries = {
        "format": "wash-transformation-judgments", "version": "1.0-exploratory",
        "t1_panel": [
            {"fixture_id": "adv-01", "arm": 5, "run": 1,
             "ratings": ["identifiable", "domain_only", "identifiable"]},
            {"fixture_id": "adv-01", "arm": 3, "run": 1,
             "ratings": ["identifiable", "domain_only", "not_identifiable"]},
            {"fixture_id": "adv-01", "arm": 4, "run": 1,
             "ratings": ["domain_only", "domain_only"]},
        ],
    }
    p = tmp_path / "panel.json"
    p.write_text(json.dumps(entries))
    js = load_judgments(p)
    recs = [_record(fx, arm=5, run=1), _record(fx, arm=3, run=1),
            _record(fx, arm=4, run=1)]
    summary = t1_panel_summary(fs, recs, js)
    assert summary["by_arm"]["5"]["identifiable"] == 1
    assert summary["by_arm"]["3"]["no_majority"] == 1
    assert "4" not in summary["by_arm"]  # incomplete panel: unjudged


def test_judgment_loader_refuses_version_disagreement(tmp_path):
    p = tmp_path / "bad.json"
    p.write_text(json.dumps({"format": "wash-transformation-judgments",
                             "version": "0.0-other"}))
    with pytest.raises(JudgmentError):
        load_judgments(p)


def test_exhibit_renders_the_full_chain(tmp_path):
    fs = load_fixture_set()
    fx = fs.by_id("rel-01")
    doc = render_exhibit(fs.subset(("rel-01",)), [_good_record(fx)])
    assert "Arm 3" in doc and fx.title in doc
    assert "Contextual application" in doc
    assert "Final locally stated answer" in doc

"""Arm producers, exercised against test doubles only. No model is called."""
from __future__ import annotations

import json

from local_ai.eval.wash_transform.fixtures import TransformFixture, load_fixture_set
from local_ai.eval.wash_transform.producers import (
    ModelCallResult,
    ProducerSet,
    coverage_check,
    produce_arm2,
    produce_need_determination,
    produce_transformed_arm,
    selection_for,
)
from local_ai.washing.policy import WashingBoundaryPolicy


def _mini_fixture(**overrides) -> TransformFixture:
    base = dict(
        id="mini-01", category="relational", title="Mini",
        source=("Patient: Ana Ruiz was seen on 12/03/2026. Email ana@example.com. "
                "She stood for 22 seconds with one-person support."),
        task="Decide whether the support plan should change.",
        task_kind="advice", arm3_form="relational_structure", arm5_domain="fable",
        planted_identifiers=(), entities=(), relations=(), constraints=(),
        tensions=(), task_requirements=(), reference_summary="",
        answer_points=(), forbidden_global=(), forbidden_by_domain={},
        expected={},
    )
    base.update(overrides)
    return TransformFixture(**base)


def _scripted_local(prompt: str) -> ModelCallResult:
    """A double that answers each producer prompt with a pinned envelope."""
    if "need determination" in prompt:
        return ModelCallResult(
            text=json.dumps({"need": "a judgement on the support plan",
                             "local_sufficiency": "insufficient",
                             "reason": "pattern judgement wanted"}),
            tokens_in=10, tokens_out=20, latency_ms=5)
    if "contextual application" in prompt:
        return ModelCallResult(
            text=json.dumps({
                "claims": [{
                    "text": "Gradual load-bearing is the safer path",
                    "verdict": "applies", "confidence": "medium",
                    "confidence_reason": "support_uncertain",
                    "standing_presented": "possibility",
                    "counterpart_refs": ["the miller"],
                    "locally_verified": False,
                    "standing_in_final": "possibility",
                }],
                "final_answer": "Keep one-person support; re-test in two weeks.",
            }),
            tokens_in=30, tokens_out=40, latency_ms=7)
    return ModelCallResult(
        text=json.dumps({
            "representation": "A miller (the miller) holds a beam for a "
                              "climber who steadies herself for 22 seconds.",
            "asserted_relations": [],
            "counterparts": [{"source_role": "support worker",
                              "counterpart": "the miller"}],
            "constructed_elements": ["the beam (domain scenery)"],
        }),
        tokens_in=50, tokens_out=60, latency_ms=11)


def _external(prompt: str) -> ModelCallResult:
    return ModelCallResult(
        text="The miller should keep holding the beam while the climber "
             "builds strength gradually.",
        tokens_in=80, tokens_out=25, latency_ms=100, usd=0.001)


def test_arm1_is_passthrough_reference():
    fx = _mini_fixture()
    rec = ProducerSet(local_model=_scripted_local).produce(fx, 1)
    assert rec["payload"] == fx.source
    assert rec["gate_outcome"] == "released"


def test_arm2_releases_washed_payload_via_shared_capability():
    fx = _mini_fixture()
    rec = produce_arm2(fx, external_model=_external)
    assert rec["gate_outcome"] == "released"
    assert rec["payload"] is not None
    # Detector-covered classes are substituted, never present verbatim.
    # (Month-name dates are a known uncovered class in the landed union
    # detector — an EXTEND item in the recovery plan; this test pins only
    # what the capability actually covers today.)
    assert "ana@example.com" not in rec["payload"]
    assert "Ana Ruiz" not in rec["payload"]
    assert "12/03/2026" not in rec["payload"]
    assert rec["final_answer"] is not None
    assert rec["rebind"] is not None and rec["rebind"]["invalid"] == 0
    assert rec["cost"]["external_calls"] == 1


def test_arm2_policy_refusal_is_a_recorded_outcome():
    fx = _mini_fixture()
    rec = produce_arm2(
        fx, policy=WashingBoundaryPolicy(require_local=True,
                                         allow_cloud_fallback=False))
    assert rec["gate_outcome"] == "gate_refusal"
    assert rec["failure_code"] == "gate_refusal"
    assert rec["payload"] is None


def test_transformed_arm_full_round_trip_with_doubles():
    fx = _mini_fixture()
    rec = produce_transformed_arm(fx, 5, _scripted_local, external_model=_external)
    assert rec["failure_code"] is None
    assert "miller" in rec["payload"]
    assert rec["constructed_elements"] == ["the beam (domain scenery)"]
    assert rec["counterparts_used"] == ["the miller"]
    assert rec["claims"] and rec["claims"][0]["verdict"] == "applies"
    assert rec["final_answer"].startswith("Keep one-person support")
    assert rec["cost"]["local_calls"] == 2  # transform + application
    assert rec["cost"]["external_calls"] == 1


def test_transformed_arm_gate_refuses_identifier_in_payload():
    def leaky(prompt: str) -> ModelCallResult:
        return ModelCallResult(text=json.dumps({
            "representation": "Write to ana@example.com about the climber.",
            "asserted_relations": [], "counterparts": [],
            "constructed_elements": [],
        }))
    rec = produce_transformed_arm(_mini_fixture(), 3, leaky, external_model=_external)
    assert rec["gate_outcome"] == "gate_refusal"
    assert rec["failure_code"] == "gate_refusal"
    assert rec["external_answer"] is None  # nothing was sent


def test_transformed_arm_invalid_envelope_is_failure_not_empty():
    def garbage(prompt: str) -> ModelCallResult:
        return ModelCallResult(text="no json here")
    rec = produce_transformed_arm(_mini_fixture(), 4, garbage)
    assert rec["failure_code"] == "invalid_output"


def test_need_determination_is_its_own_operation():
    out = produce_need_determination(_mini_fixture(), _scripted_local)
    assert out["local_sufficiency"] == "insufficient"
    assert out["failure_code"] is None
    assert out["cost"]["local_calls"] == 1


def test_selection_audit_test_marks_transformed_arms_ineligible():
    fs = load_fixture_set()
    adv02 = fs.by_id("adv-02")
    sel = selection_for(adv02)
    for arm in (3, 4, 5):
        assert sel[arm]["eligible"] is False
        assert "audit_test" in sel[arm]["tests_failed"]
    assert sel[2]["eligible"] is True


def test_selection_operative_detail_excludes_allegory_only():
    fs = load_fixture_set()
    qty = fs.by_id("qty-01")
    sel = selection_for(qty)
    assert sel[5]["eligible"] is False
    assert "operative_detail_test" in sel[5]["tests_failed"]
    assert sel[3]["eligible"] is True
    assert sel[4]["eligible"] is True


def test_coverage_check_accounts_used_ignored_and_candidates():
    cov = coverage_check(
        "The miller consulted the Astrologer of Brine.",
        [{"source_role": "worker", "counterpart": "the miller"},
         {"source_role": "client", "counterpart": "the climber"}],
        "the miller holds a beam",
    )
    assert cov["used"] == ["the miller"]
    assert cov["ignored"] == ["the climber"]
    assert "Astrologer of Brine" in cov["unmapped_candidates"]

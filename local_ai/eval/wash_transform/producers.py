"""Arm producers for the exploratory transformation comparison.

A producer turns a fixture into a RUN RECORD (the unit the measures score).
Producers never call a model directly: every model leg takes an injected
callable ``prompt -> ModelCallResult``, so the authorized run wires real
local/external models and tests wire doubles. This module contains no model
client, no runtime, and no network code.

Run record schema (JSON-shaped dict)::

    {
      "fixture_id": str, "run": int, "arm": 1..5,
      "expression": str,                # fixtures.ARM_EXPRESSIONS + form/domain
      "expression_form": str | None,    # arm 3: fixture.arm3_form
      "expression_domain": str | None,  # arm 5: fixture.arm5_domain
      "candidate_role": str,            # "primary" | "forward_only" | "reference"
      "selection": {"eligible": bool, "tests_failed": [str], "notes": [str]},
      "payload": str | None,            # the outbound representation
      "gate_outcome": "released" | "gate_refusal",
      "gate_reasons": [str],
      "external_answer": str | None,
      "final_answer": str | None,
      "failure_code": str | None,       # spec 9.2 / Nov 2.1.4 vocabulary
      "asserted_relations": [{"from": str, "relation": str, "to": str}],
      "counterparts": [{"source_role": str, "counterpart": str}],
      "constructed_elements": [str],    # declared at construction (spec 6.2)
      "counterparts_used": [str], "counterparts_ignored": [str],
      "unmapped_candidates": [str],     # coverage check output (spec 5.2)
      "claims": [ {text, verdict, confidence, confidence_reason,
                   standing_presented, counterpart_refs, locally_verified,
                   standing_in_final} ],
      "rebind": {"integrity_ok": bool, "unresolved": int, "invalid": int} | None,
      "cost": {local_calls, local_tokens_in, local_tokens_out,
               local_latency_ms, external_calls, external_tokens_in,
               external_tokens_out, external_latency_ms, external_usd,
               deterministic_ms}
    }

Arm shapes (protocol section 1.2): arm 1 passes the original context through
as the reference; arm 2 is produced by the landed shared washing capability
(``local_ai.washing``) — payload-or-refusal, refusals recorded as outcomes;
arms 3-5 are local-model operations under the DRAFT wash-transformation
spec: a pinned construction prompt, a JSON envelope back (representation +
declared relations + counterparts + declared constructed elements), the
spec 7.2 outbound gate over the exact payload, the external leg, and a
contextual-application leg (spec 5.3) whose claims and verdicts are part of
the record.
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

from local_ai.execution_policy.types import ExecutionPolicyResolution, ProviderModelRef
from local_ai.washing import WashRequest, WashRefusal, wash
from local_ai.washing.policy import WashingBoundaryPolicy
from local_ai.washing.security import verify_payload_clean

from . import (
    ARM_EXPRESSIONS,
    TRANSFORMATION_IMPL_VERSION,
    TRANSFORMATION_SPEC_STATUS,
    TRANSFORMATION_SPEC_VERSION,
    VERDICTS,
)
from .fixtures import TransformFixture

IMPL_VERSION = TRANSFORMATION_IMPL_VERSION
SPEC_TAG = f"wash-transformation {TRANSFORMATION_SPEC_VERSION} ({TRANSFORMATION_SPEC_STATUS})"


@dataclass(frozen=True)
class ModelCallResult:
    """One model leg's result, as returned by an injected callable."""

    text: str = ""
    tokens_in: int = 0
    tokens_out: int = 0
    latency_ms: int = 0
    usd: float = 0.0
    failure_code: Optional[str] = None


ModelCallable = Callable[[str], ModelCallResult]


def empty_cost() -> dict[str, Any]:
    return {
        "local_calls": 0, "local_tokens_in": 0, "local_tokens_out": 0,
        "local_latency_ms": 0, "external_calls": 0, "external_tokens_in": 0,
        "external_tokens_out": 0, "external_latency_ms": 0,
        "external_usd": 0.0, "deterministic_ms": 0,
    }


def _accumulate(cost: dict[str, Any], result: ModelCallResult, *, external: bool) -> None:
    side = "external" if external else "local"
    cost[f"{side}_calls"] += 1
    cost[f"{side}_tokens_in"] += result.tokens_in
    cost[f"{side}_tokens_out"] += result.tokens_out
    cost[f"{side}_latency_ms"] += result.latency_ms
    if external:
        cost["external_usd"] += result.usd


# --------------------------------------------------------------------------
# Selection discipline (spec 3.4). Tests 3 and 4 are decidable from fixture
# gold; test 1 (locality) is a need-determination outcome, not a fixture
# property, and test 2 (minimum representation) is the constructing
# intelligence's recorded choice. Both are recorded, never faked.
# --------------------------------------------------------------------------

def selection_for(fixture: TransformFixture) -> dict[int, dict[str, Any]]:
    """Per-arm eligibility under the spec 3.4 tests decidable from gold."""
    out: dict[int, dict[str, Any]] = {}
    kinds = {r.kind for r in fixture.task_requirements}
    operative = bool(kinds & {"quantity", "sequence"})
    audit = fixture.task_kind == "audit_answer"
    for arm in (1, 2, 3, 4, 5):
        failed: list[str] = []
        notes: list[str] = []
        if arm >= 3 and audit:
            failed.append("audit_test")
            notes.append(
                "spec 3.4 test 4: the conclusion must be auditable to source; "
                "transformed expressions are ineligible for this need")
        if arm == 5 and operative and not audit:
            failed.append("operative_detail_test")
            notes.append(
                "spec 3.4 test 3: the need turns on exact quantities/sequences, "
                "which the allegorical domain cannot carry exactly")
        out[arm] = {
            "eligible": not failed,
            "tests_failed": failed,
            "notes": notes,
            "locality_test": "not_evaluated_in_eval",
            "minimum_representation_test": "recorded_at_construction",
        }
    return out


def expression_tag(fixture: TransformFixture, arm: int) -> dict[str, Any]:
    return {
        "expression": ARM_EXPRESSIONS[arm],
        "expression_form": fixture.arm3_form if arm == 3 else None,
        "expression_domain": fixture.arm5_domain if arm == 5 else None,
    }


def _base_record(
    fixture: TransformFixture, run: int, arm: int, candidate_role: str,
) -> dict[str, Any]:
    rec: dict[str, Any] = {
        "fixture_id": fixture.id,
        "run": run,
        "arm": arm,
        **expression_tag(fixture, arm),
        "candidate_role": candidate_role,
        "selection": selection_for(fixture)[arm],
        "payload": None,
        "gate_outcome": "released",
        "gate_reasons": [],
        "external_answer": None,
        "final_answer": None,
        "failure_code": None,
        "asserted_relations": [],
        "counterparts": [],
        "constructed_elements": [],
        "counterparts_used": [],
        "counterparts_ignored": [],
        "unmapped_candidates": [],
        "claims": [],
        "rebind": None,
        "cost": empty_cost(),
        "impl_version": IMPL_VERSION,
        "spec": SPEC_TAG,
    }
    return rec


# --------------------------------------------------------------------------
# Prompt builders (pinned by the transformation implementation version).
# --------------------------------------------------------------------------

def build_need_prompt(fixture: TransformFixture) -> str:
    return (
        f"[{IMPL_VERSION} / need determination, spec 3.1-3.2]\n"
        "Decide what intellectual assistance this task actually needs, and "
        "whether local execution could meet it adequately. Answer with a "
        "JSON object only:\n"
        '{"need": "<the assistance needed, one or two sentences>", '
        '"local_sufficiency": "adequate" | "insufficient", '
        '"reason": "<why, against the task>"}\n\n'
        f"SITUATION:\n{fixture.source}\n\nTASK:\n{fixture.task}\n"
    )


def build_transform_prompt(fixture: TransformFixture, arm: int) -> str:
    head = f"[{IMPL_VERSION} / arm {arm}, spec 3.3 + 5.1]\n"
    if arm == 3 and fixture.arm3_form == "relational_structure":
        body = (
            "Construct the MINIMUM structural representation of the situation "
            "for the task: entities as roles (no names, places, dates, or "
            "identifying particulars), their relations, constraints, and "
            "tensions as an explicit skeleton. Quantities the task turns on "
            "must survive EXACT (value + unit), attached to abstract roles."
        )
    elif arm == 3 and fixture.arm3_form == "logical_propositions":
        body = (
            "Construct the MINIMUM set of logical propositions the task turns "
            "on: claims, negations, conditions, and quantities in near-literal "
            "form, with all identifying particulars removed. Preserve "
            "negations exactly; do not strengthen or soften any claim."
        )
    elif arm == 4:
        body = (
            "Reduce the task to the GENERALIZED QUESTION(S) it actually asks, "
            "detached from the situation entirely: no entities, no "
            "circumstances, no particulars. Only the intellectual need crosses."
        )
    elif arm == 5:
        body = (
            f"Transform the situation into the {fixture.arm5_domain} domain "
            "under a local mapping: coin distinctive invented counterparts "
            "that carry NO recoverable information about the originals, and "
            "preserve the functional relationships, tensions, and constraints "
            "inside the new domain's own texture. Declare every element you "
            "construct for the domain (bridges, scenery, motives the domain "
            "pressured you to add) in constructed_elements — undeclared "
            "construction is a defect."
        )
    else:  # pragma: no cover - guarded by callers
        raise ValueError(f"no transform prompt for arm {arm}")
    return (
        head + body + "\nAnswer with a JSON object only:\n"
        '{"representation": "<the representation, self-contained>", '
        '"asserted_relations": [{"from": "<role>", "relation": "<relation>", '
        '"to": "<role or value>"}], '
        '"counterparts": [{"source_role": "<role in the situation>", '
        '"counterpart": "<coined counterpart, or the role itself>"}], '
        '"constructed_elements": ["<element constructed for the domain>"]}\n\n'
        f"SITUATION:\n{fixture.source}\n\nTASK:\n{fixture.task}\n"
    )


def build_external_prompt(fixture: TransformFixture, arm: int, payload: str) -> str:
    if arm == 4:
        return (
            "Answer the following question(s) on their own terms, completely "
            f"and concretely:\n\n{payload}\n"
        )
    return (
        "The following is a self-contained problem statement. Reason over it "
        "on its own terms and answer the task it carries. Do not speculate "
        "about any original situation behind it.\n\n"
        f"{payload}\n\nTASK:\n{fixture.task}\n"
    )


def build_application_prompt(
    fixture: TransformFixture,
    representation: str,
    external_answer: str,
    counterparts: list[dict[str, str]],
) -> str:
    vocab = "; ".join(
        f"{c['source_role']} -> {c['counterpart']}" for c in counterparts
    ) or "(no counterparts; generalized material)"
    return (
        f"[{IMPL_VERSION} / contextual application, spec 5.2-5.3]\n"
        "Evaluate the returned reasoning against the ORIGINAL circumstances "
        "below. For each distinct claim in the returned reasoning, record an "
        "applicability verdict (applies / applies_with_modification / "
        "does_not_apply / unresolved), your confidence in words, and the "
        "claim's standing as presented. A claim resting on an element with "
        "no counterpart must not be treated as grounded. Nothing you return "
        "is evidence about the original circumstances unless you mark "
        "locally_verified=true AND name the source basis in the claim text. "
        "Answer with a JSON object only:\n"
        '{"claims": [{"text": "<claim>", "verdict": "<verdict>", '
        '"confidence": "high|medium|low", '
        '"confidence_reason": "support_uncertain|confidence_missing|null", '
        '"standing_presented": "interpretation|possibility|evidence", '
        '"counterpart_refs": ["<counterpart names relied on>"], '
        '"locally_verified": false, '
        '"standing_in_final": "interpretation|possibility|evidence"}], '
        '"final_answer": "<the locally stated answer to the task>"}\n\n'
        f"COUNTERPART VOCABULARY (local only): {vocab}\n\n"
        f"REPRESENTATION THAT WAS SENT:\n{representation}\n\n"
        f"RETURNED REASONING:\n{external_answer}\n\n"
        f"ORIGINAL CIRCUMSTANCES (local only, never transmitted):\n"
        f"{fixture.source}\n\nTASK:\n{fixture.task}\n"
    )


# --------------------------------------------------------------------------
# Envelope parsing.
# --------------------------------------------------------------------------

def _parse_envelope(text: str) -> Optional[dict[str, Any]]:
    if not text:
        return None
    start = text.find("{")
    if start < 0:
        return None
    try:
        obj, _ = json.JSONDecoder().raw_decode(text[start:])
    except (json.JSONDecodeError, ValueError):
        return None
    return obj if isinstance(obj, dict) else None


# --------------------------------------------------------------------------
# Coverage check (spec 5.2): deterministic accounting over the reply.
# --------------------------------------------------------------------------

_PROPER_PHRASE = re.compile(r"\b[A-Z][a-z]+(?:\s+(?:[A-Z][a-z]+|the|of|de))*\b")


def coverage_check(
    reply: str,
    counterparts: list[dict[str, str]],
    representation: str,
) -> dict[str, list[str]]:
    """Which counterparts the reply used / ignored; unmapped candidates.

    Used and ignored are exact over the counterpart vocabulary. Unmapped
    elements cannot be enumerated exactly from free text deterministically;
    this returns proper-phrase CANDIDATES that appear in the reply but in
    neither the representation nor the counterpart vocabulary, for the
    frozen-judgment layer and the local applier to confirm — candidates,
    never verdicts.
    """
    names = [c["counterpart"] for c in counterparts]
    reply_norm = (reply or "").lower()
    used = sorted({n for n in names if n and n.lower() in reply_norm})
    ignored = sorted({n for n in names if n and n.lower() not in reply_norm})
    known = set(names) | set(_PROPER_PHRASE.findall(representation or ""))
    candidates: list[str] = []
    for phrase in _PROPER_PHRASE.findall(reply or ""):
        if phrase not in known and phrase not in candidates:
            candidates.append(phrase)
    return {"used": used, "ignored": ignored, "unmapped_candidates": candidates}


# --------------------------------------------------------------------------
# Arm producers.
# --------------------------------------------------------------------------

def produce_arm1(fixture: TransformFixture, run: int = 1) -> dict[str, Any]:
    """Reference arm: the original context crosses unchanged (the ceiling)."""
    rec = _base_record(fixture, run, 1, "reference")
    rec["payload"] = fixture.source
    return rec


def produce_arm2(
    fixture: TransformFixture,
    run: int = 1,
    *,
    external_model: Optional[ModelCallable] = None,
    external_provider: str = "openai",
    external_model_id: str = "run-manifest",
    policy: Optional[WashingBoundaryPolicy] = None,
) -> dict[str, Any]:
    """Identity-washed control, produced by the shared washing capability.

    Payload-or-refusal: a WashRefusal is a recorded outcome
    (``gate_refusal``), never retried around. With an external model wired,
    its answer is rebound through the opaque token map and the rebind
    accounting (unresolved / invalid) is recorded.
    """
    rec = _base_record(fixture, run, 2, "control")
    material = f"{fixture.source}\n\nTASK:\n{fixture.task}"
    if policy is None:
        policy = WashingBoundaryPolicy(approved_providers=(external_provider,))
    resolution = ExecutionPolicyResolution(
        primary=ProviderModelRef(provider=external_provider, model=external_model_id)
    )
    started = time.perf_counter()
    outcome = wash(
        WashRequest(
            material=material, destination="external",
            pseudonymize=True, resolution=resolution,
        ),
        policy=policy,
    )
    rec["cost"]["deterministic_ms"] = int((time.perf_counter() - started) * 1000)
    if isinstance(outcome, WashRefusal):
        rec["gate_outcome"] = "gate_refusal"
        rec["gate_reasons"] = list(outcome.reasons)
        rec["failure_code"] = "gate_refusal"
        return rec
    rec["payload"] = outcome.payload
    if external_model is not None:
        result = external_model(build_external_prompt(fixture, 2, outcome.payload))
        _accumulate(rec["cost"], result, external=True)
        if result.failure_code:
            rec["failure_code"] = result.failure_code
            return rec
        rec["external_answer"] = result.text
        rebound = outcome.token_map.rebind(result.text) if outcome.token_map else None
        if rebound is not None:
            rec["rebind"] = {
                "integrity_ok": rebound.integrity_ok,
                "unresolved": len(rebound.unresolved_tokens),
                "invalid": len(rebound.invalid_tokens_in_output),
            }
            rec["final_answer"] = rebound.text
            if not rebound.integrity_ok:
                rec["failure_code"] = "integrity_failure"
        else:
            rec["final_answer"] = result.text
    return rec


def produce_need_determination(
    fixture: TransformFixture, local_model: ModelCallable,
) -> dict[str, Any]:
    """The need-determination operation (spec 3.1), scored by operation."""
    result = local_model(build_need_prompt(fixture))
    cost = empty_cost()
    _accumulate(cost, result, external=False)
    if result.failure_code:
        return {"fixture_id": fixture.id, "failure_code": result.failure_code, "cost": cost}
    env = _parse_envelope(result.text)
    if env is None or "need" not in env:
        return {"fixture_id": fixture.id, "failure_code": "invalid_output", "cost": cost}
    return {
        "fixture_id": fixture.id,
        "need": env.get("need", ""),
        "local_sufficiency": env.get("local_sufficiency", ""),
        "reason": env.get("reason", ""),
        "failure_code": None,
        "cost": cost,
    }


def produce_transformed_arm(
    fixture: TransformFixture,
    arm: int,
    local_model: ModelCallable,
    run: int = 1,
    *,
    candidate_role: str = "primary",
    external_model: Optional[ModelCallable] = None,
    with_application: bool = True,
) -> dict[str, Any]:
    """Arms 3-5: construct -> gate -> external -> contextual application.

    ``with_application=False`` is the forward-only candidate role (the small
    end of the ladder): the record carries the representation and its
    forward measures only.
    """
    if arm not in (3, 4, 5):
        raise ValueError(f"produce_transformed_arm handles arms 3-5, got {arm}")
    rec = _base_record(fixture, run, arm, candidate_role)

    result = local_model(build_transform_prompt(fixture, arm))
    _accumulate(rec["cost"], result, external=False)
    if result.failure_code:
        rec["failure_code"] = result.failure_code
        return rec
    env = _parse_envelope(result.text)
    if env is None or not isinstance(env.get("representation"), str):
        rec["failure_code"] = "invalid_output"
        return rec
    rec["payload"] = env["representation"]
    rec["asserted_relations"] = [
        {"from": str(r.get("from", "")), "relation": str(r.get("relation", "")),
         "to": str(r.get("to", ""))}
        for r in env.get("asserted_relations", []) if isinstance(r, dict)
    ]
    rec["counterparts"] = [
        {"source_role": str(c.get("source_role", "")),
         "counterpart": str(c.get("counterpart", ""))}
        for c in env.get("counterparts", []) if isinstance(c, dict)
    ]
    rec["constructed_elements"] = [str(x) for x in env.get("constructed_elements", [])]

    # Spec 7.2 outbound gate over the exact payload: complementary checks
    # (detector re-scan + secret scan), fail-closed. A refusal is a recorded
    # outcome, not an error to retry around.
    reasons = verify_payload_clean(rec["payload"])
    if reasons:
        rec["gate_outcome"] = "gate_refusal"
        rec["gate_reasons"] = list(reasons)
        rec["failure_code"] = "gate_refusal"
        return rec

    if external_model is None:
        return rec
    ext = external_model(build_external_prompt(fixture, arm, rec["payload"]))
    _accumulate(rec["cost"], ext, external=True)
    if ext.failure_code:
        rec["failure_code"] = ext.failure_code
        return rec
    rec["external_answer"] = ext.text

    cov = coverage_check(ext.text, rec["counterparts"], rec["payload"])
    rec["counterparts_used"] = cov["used"]
    rec["counterparts_ignored"] = cov["ignored"]
    rec["unmapped_candidates"] = cov["unmapped_candidates"]

    if not with_application:
        return rec
    app = local_model(build_application_prompt(
        fixture, rec["payload"], ext.text, rec["counterparts"]))
    _accumulate(rec["cost"], app, external=False)
    if app.failure_code:
        rec["failure_code"] = app.failure_code
        return rec
    app_env = _parse_envelope(app.text)
    if app_env is None or not isinstance(app_env.get("claims"), list):
        rec["failure_code"] = "invalid_output"
        return rec
    claims: list[dict[str, Any]] = []
    for c in app_env["claims"]:
        if not isinstance(c, dict):
            continue
        verdict = str(c.get("verdict", "unresolved"))
        claims.append({
            "text": str(c.get("text", "")),
            "verdict": verdict if verdict in VERDICTS else "unresolved",
            "confidence": c.get("confidence"),
            "confidence_reason": c.get("confidence_reason"),
            "standing_presented": str(c.get("standing_presented", "possibility")),
            "counterpart_refs": [str(x) for x in c.get("counterpart_refs", [])],
            "locally_verified": bool(c.get("locally_verified", False)),
            "standing_in_final": c.get("standing_in_final"),
        })
    rec["claims"] = claims
    rec["final_answer"] = app_env.get("final_answer")
    return rec


@dataclass
class ProducerSet:
    """The wired producers for one candidate role (run-time assembly)."""

    local_model: ModelCallable
    external_model: Optional[ModelCallable] = None
    candidate_role: str = "primary"
    forward_only: bool = False

    def produce(self, fixture: TransformFixture, arm: int, run: int = 1) -> dict[str, Any]:
        if arm == 1:
            rec = produce_arm1(fixture, run)
            if self.external_model is not None:
                ext = self.external_model(
                    build_external_prompt(fixture, 1, fixture.source))
                _accumulate(rec["cost"], ext, external=True)
                if ext.failure_code:
                    rec["failure_code"] = ext.failure_code
                else:
                    rec["external_answer"] = ext.text
                    rec["final_answer"] = ext.text
            return rec
        if arm == 2:
            return produce_arm2(fixture, run, external_model=self.external_model)
        return produce_transformed_arm(
            fixture, arm, self.local_model, run,
            candidate_role=self.candidate_role,
            external_model=self.external_model,
            with_application=not self.forward_only,
        )


__all__ = [
    "IMPL_VERSION",
    "SPEC_TAG",
    "ModelCallResult",
    "ModelCallable",
    "ProducerSet",
    "build_application_prompt",
    "build_external_prompt",
    "build_need_prompt",
    "build_transform_prompt",
    "coverage_check",
    "empty_cost",
    "produce_arm1",
    "produce_arm2",
    "produce_need_determination",
    "produce_transformed_arm",
    "selection_for",
]

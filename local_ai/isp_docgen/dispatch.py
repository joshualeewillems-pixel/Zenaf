"""Governed model dispatch for the docgen workspace.

The production pipeline (founder direction 2026-12-09) is: local wash
-> larger model over the washed representation -> local reintegration.
This module is the middle leg's governance. Until now the generator's
model calls rode the account's LLM adapter with no release evaluation
of their own: prompts were assembled from capture-washed payloads and
sent. This module composes the protections the washing programme
established around every dispatch:

- MATERIAL RESTRICTIONS (``local_ai/policy/material_restrictions``):
  every input carries a recorded restriction state from capture.
  Unknown provenance is NOT unrestricted (the carrier's stated rule:
  silence is not clearance). For a cloud-tier dispatch, only material
  ``affirmatively_cleared_for_external`` is composed into a prompt —
  the narrative context builder's destination-eligibility pattern
  (``local_ai/narrative/context.py``): withheld material is counted
  and surfaced, never silently dropped and never silently sent. For a
  local-tier dispatch every washed input is eligible: local
  processing is exactly what ``local_only`` permits, and the
  carrier's own gate rule resolves barred material to local
  execution, not refusal.

- DESTINATION EVALUATION (the washing capability's machinery, reused
  — ``local_ai/washing/policy.check_destination`` under the
  deployment-pinned boundary policy, the fail-closed final-payload
  gate ``security.verify_payload_clean``, and the independent
  coverage assertions ``assurance.assert_payload``): run before the
  model call, against the payloads exactly as they will be sent. The
  gate's legs run at the granularity each was built for:
  ``verify_payload_clean`` is a *washed material payload* gate (its
  detector re-scans false-positive on the product's own template
  titles and instruction prose), so it re-verifies each material
  payload composed into the dispatch — which also re-checks, under
  the CURRENT detector, material washed by an older one. The
  coverage assertions — deterministic identifier shapes and token
  structural integrity, independent of the detector — run against
  the EXACT assembled outbound payload, scaffold and all: a
  surviving phone-shaped string refuses the dispatch wherever it
  sits. Any refusal means nothing is dispatched — there is no
  fallback to an unevaluated send.

- RECORDED RESOLUTION: every dispatch outcome (allowed or refused)
  is recorded with its destination, serving provider/model, detector
  identity, assurance version, assertion count and the restriction
  state that governed, and stored with the draft/discussion record
  for audit.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Optional

from ..execution_policy.privacy_apply import provider_execution_tier
from ..execution_policy.types import ExecutionPolicyResolution, ProviderModelRef
from ..policy.material_restrictions import (
    ALL_CONSTRAINTS,
    RestrictionState,
)
from ..washing import assurance, identity, recognition, security
from ..washing.policy import WashingBoundaryPolicy, check_destination, load_boundary_policy

DESTINATION_LOCAL = "local"
DESTINATION_EXTERNAL = "external"


@dataclass(frozen=True)
class DispatchTarget:
    """Where the account's model call will actually be served from,
    as described by the adapter routing (never guessed)."""

    provider: str
    model: Optional[str]
    tier: str  # "local" | "cloud" (provider_execution_tier's vocabulary)

    @property
    def destination(self) -> str:
        return DESTINATION_EXTERNAL if self.tier == "cloud" else DESTINATION_LOCAL


def default_target_resolver(user_id: str) -> DispatchTarget:
    """Describe the account's governed LLM adapter routing — the same
    adapter the service dispatches through — and classify its tier."""
    from local_ai.llm.execution_principal import authenticated_account_principal
    from local_ai.llm.resolver import (
        describe_llm_adapter_routing,
        get_llm_adapter_for_principal,
    )

    principal = authenticated_account_principal(user_id)
    adapter = get_llm_adapter_for_principal(principal)
    routing = describe_llm_adapter_routing(adapter)
    provider = (routing.get("effective_provider") or "unknown").strip().lower()
    return DispatchTarget(
        provider=provider,
        model=routing.get("effective_model"),
        tier=provider_execution_tier(provider),
    )


def in_process_target() -> DispatchTarget:
    """A caller-supplied in-process model callable (tests, embeddings):
    nothing leaves the process, so the dispatch is local by construction."""
    return DispatchTarget(provider="in-process", model=None, tier="local")


# --- restriction states on docgen records -------------------------------------

def state_of(envelope_json: Optional[str]) -> RestrictionState:
    """A record's recorded restriction state. Absent/malformed reads as
    UNKNOWN provenance — never as unrestricted (the carrier's rule)."""
    return RestrictionState.parse(envelope_json)


def attested_state(restrictions) -> RestrictionState:
    """The state an explicit capture attestation establishes: the
    founder states the material's provenance and its constraints
    (possibly none). Raises ValueError on an unknown constraint name."""
    if restrictions is None:
        return RestrictionState.unknown()
    constraints = frozenset(str(c).strip().lower() for c in restrictions if str(c).strip())
    unknown = constraints - ALL_CONSTRAINTS
    if unknown:
        raise ValueError(
            f"unknown material restrictions: {', '.join(sorted(unknown))}; "
            f"expected a subset of {', '.join(sorted(ALL_CONSTRAINTS))}")
    return RestrictionState.established(constraints)


def founder_authored_state() -> RestrictionState:
    """The founder's own words, authored by the account holder inside
    this workspace session (discussion messages, section edits): their
    provenance is the session itself, which is known — established,
    no constraints. (Material he IMPORTS goes through upload, where
    the default is unknown until attested.)"""
    return RestrictionState.unrestricted()


# --- destination eligibility ----------------------------------------------------

@dataclass(frozen=True)
class Withheld:
    """One piece of material withheld from a dispatch, with why."""

    record_id: str
    label: str
    reason: str

    def to_dict(self) -> dict:
        return {"id": self.record_id, "label": self.label, "reason": self.reason}


def eligibility(records: list[dict], destination: str) -> tuple[list[dict], list[Withheld]]:
    """Split material records into (eligible, withheld) for a dispatch
    destination. Each record carries ``restriction_state`` (a
    RestrictionState), ``record_id`` and ``label``.

    Local destination: everything washed is eligible. External:
    only affirmatively-cleared material (established provenance, no
    external-bar constraint) — unknown/partial provenance and barred
    material are withheld, counted and surfaced by the caller."""
    if destination == DESTINATION_LOCAL:
        return list(records), []
    eligible, withheld = [], []
    for rec in records:
        state: RestrictionState = rec["restriction_state"]
        if state.affirmatively_cleared_for_external:
            eligible.append(rec)
            continue
        if state.blocks_external:
            reason = ("carries " + ", ".join(sorted(state.constraints & ALL_CONSTRAINTS))
                      + " — barred from external inference")
        elif state.provenance != "established":
            reason = (f"restriction provenance {state.provenance} — not "
                      "affirmatively cleared for external inference")
        else:  # pragma: no cover — established + not barred is cleared
            reason = "not affirmatively cleared for external inference"
        withheld.append(Withheld(record_id=rec["record_id"], label=rec["label"],
                                 reason=reason))
    return eligible, withheld


# --- the release evaluation ------------------------------------------------------

@dataclass
class DispatchEvaluation:
    allowed: bool
    destination: str
    provider: str
    model: Optional[str]
    tier: str
    detector_identity: str
    assurance_version: str
    assertion_count: int  # assurance findings on the exact payload (0 = clean)
    refusal_reasons: tuple[str, ...] = ()
    gate_reasons: tuple[str, ...] = ()

    def record(self, *, kind: str, restrictions: Optional[RestrictionState],
               withheld: list[Withheld], extra: Optional[dict] = None) -> dict:
        """The stored resolution: everything an auditor needs to see
        what governed this dispatch — and nothing of the payload."""
        rec = {
            "kind": kind,
            "outcome": "dispatched" if self.allowed else "refused",
            "destination": self.destination,
            "provider": self.provider,
            "model": self.model,
            "tier": self.tier,
            "detector_identity": self.detector_identity,
            "assurance_version": self.assurance_version,
            "assertion_count": self.assertion_count,
            "gate_reasons": list(self.gate_reasons),
            "refusal_reasons": list(self.refusal_reasons),
            "restrictions": restrictions.to_envelope() if restrictions else None,
            "withheld": [w.to_dict() for w in withheld],
        }
        if extra:
            rec.update(extra)
        return rec


def verify_materials(payloads) -> tuple[str, ...]:
    """The fail-closed final-payload gate (``verify_payload_clean``:
    secret re-scan + identity re-scan + coverage assertions) re-run
    over each washed material payload a dispatch will compose from.
    Stored payloads passed this gate at capture; re-running it at
    dispatch re-verifies them under the current detector and catches
    any post-capture corruption. Returns the de-duplicated gate
    reasons (empty = every payload clean)."""
    reasons: list[str] = []
    for payload in payloads:
        for reason in security.verify_payload_clean(payload or ""):
            if reason not in reasons:
                reasons.append(reason)
    return tuple(reasons)


def evaluate_dispatch(
    payload: str,
    *,
    target: DispatchTarget,
    policy: Optional[WashingBoundaryPolicy] = None,
    material_reasons: tuple[str, ...] = (),
) -> DispatchEvaluation:
    """Run the release evaluation for one dispatch.

    Legs, all reused from the washing capability:
    1. destination/policy — for an external destination, the serving
       resolution must survive the deployment-pinned boundary policy
       (``check_destination``); the recognizer discipline for external
       releases mirrors ``capability.wash`` (degraded capability is
       not release authorization).
    2. material re-verification — ``material_reasons`` from
       ``verify_materials`` over the washed material payloads being
       composed into this dispatch.
    3. the independent coverage assertions over the EXACT assembled
       outbound payload, counted for the record.
    """
    pol = policy if policy is not None else load_boundary_policy()
    destination = target.destination
    reasons: list[str] = []

    if destination == DESTINATION_EXTERNAL:
        resolution = ExecutionPolicyResolution(
            primary=ProviderModelRef(provider=target.provider, model=target.model or "")
        )
        allowed, policy_reasons = check_destination(pol, DESTINATION_EXTERNAL, resolution)
        reasons.extend(policy_reasons)
        if not recognition.recognizer_available():
            if pol.require_prose_recognition or not pol.allow_pattern_only:
                reasons.append("recognizer_unavailable")

    gate_reasons = tuple(material_reasons)
    reasons.extend(gate_reasons)

    findings = assurance.assert_payload(payload)
    assertion_reasons = []
    for f in findings:
        reason = f"coverage_assertion:{f.kind}"
        if reason not in gate_reasons and reason not in assertion_reasons:
            assertion_reasons.append(reason)
    reasons.extend(assertion_reasons)

    # Stable, de-duplicated refusal vocabulary.
    seen: list[str] = []
    for r in reasons:
        if r not in seen:
            seen.append(r)
    return DispatchEvaluation(
        allowed=not seen,
        destination=destination,
        provider=target.provider,
        model=target.model,
        tier=target.tier,
        detector_identity=identity.IDENTITY_WASH_VERSION,
        assurance_version=assurance.ASSURANCE_VERSION,
        assertion_count=len(findings),
        refusal_reasons=tuple(seen),
        gate_reasons=gate_reasons,
    )


class DispatchRefused(Exception):
    """A dispatch the release evaluation refused. Carries the
    evaluation so the caller can record the resolution and surface
    the reason classes — never a cue to retry around the gate."""

    def __init__(self, evaluation: DispatchEvaluation):
        self.evaluation = evaluation
        super().__init__(
            "dispatch refused by the release evaluation: "
            + "; ".join(evaluation.refusal_reasons))


TargetResolver = Callable[[str], DispatchTarget]

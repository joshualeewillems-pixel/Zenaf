"""Governed model dispatch for the docgen workspace.

The production pipeline (founder direction 2026-12-09) is: local wash
-> larger model over the washed representation -> local reintegration.
This module is the middle leg's governance. Until now the generator's
model calls rode the account's LLM adapter with no release evaluation
of their own: prompts were assembled from capture-washed payloads and
sent. This module composes the protections the washing programme
established around every dispatch:

- MATERIAL RESTRICTIONS (``local_ai/policy/material_restrictions``):
  every input carries a restriction state the SYSTEM determines at
  capture (founder ruling 2026-12-09 07:58 PT: washing and its
  governance are an internal capability — the user uploads documents;
  the system determines what may go where). The determination derives
  from the washing capability's deployment-pinned boundary policy
  (a policy that pins processing to local determines, by itself, that
  captured material cannot leave the protected environment) and never
  asks the user anything. Unknown provenance is NOT unrestricted (the
  carrier's stated rule: silence is not clearance) — that default is
  now the system's own determination, not the residue of a form the
  user did not fill in. An OPTIONAL override (an accessible granular
  control, never a required step) may tighten the state or explicitly
  clear the material; it merges tighten-only over the system
  determination, so it cannot loosen a deployment pin. For a
  cloud-tier dispatch, only material
  ``affirmatively_cleared_for_external`` is composed into a prompt —
  the narrative context builder's destination-eligibility pattern
  (``local_ai/narrative/context.py``): withheld material is counted
  and surfaced, never silently dropped and never silently sent. For a
  local-tier dispatch every washed input is eligible: local
  processing is exactly what ``local_only`` permits, and the
  carrier's own gate rule resolves barred material to local
  execution, not refusal.

- ALLOCATION (same ruling): when material is ineligible for the
  account's external destination but the account has an authorized
  LOCAL-tier computational resource configured, the work is allocated
  to that local tier over the full washed material instead of
  proceeding without the material or refusing. When no such resource
  is configured, the surface states the specific limitation — which
  material cannot leave the protected environment, and that no
  authorized local resource is configured — in system-action
  language, never as a task handed back to the user.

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
  surviving phone-shaped string in CAPTURED material refuses the
  dispatch wherever it sits. One provenance exception, deliberate
  (founder-hit wedge, 2026-12-11): a discussion payload also
  carries the assistant's own previous replies, and generated text
  is not captured material — it is model output over
  already-dispatched washed content, which can contain no captured
  identifier the gate has not already passed on, because the model
  only ever saw tokens. Asserting coverage over generated turns as
  if they were captured material wedged a live project permanently
  (a reply's own digit run / phone-shaped string refused every
  later turn). The discussion path therefore evaluates the
  assertions over the payload with generated turns replaced by a
  provenance placeholder (``assertion_text`` below): every captured
  segment — inputs, founder turns, draft state, scaffold — is
  asserted exactly as composed, and the evaluation record states
  the scope. Any refusal means nothing is dispatched — there is no
  fallback to an unevaluated send.

- RECORDED RESOLUTION: every dispatch outcome (allowed or refused)
  is recorded with its destination, serving provider/model, detector
  identity, assurance version, assertion count and the restriction
  state that governed, and stored with the draft/discussion record
  for audit.

- DOCGEN-SCOPED TARGET + FOUNDER CLEARANCE (founder ruling
  2026-12-11, "Precedent"): the account may carry a docgen-scoped
  provider configuration (``provider_config.py``) — a drafting
  provider/model/key that ONLY this dispatch path consults. When it
  is in force, ``default_target_resolver`` describes that target,
  marked founder-cleared, and the recorded clearance clears WASHED
  docgen material for dispatch to that target: unknown-provenance
  washed material — withheld from every other external destination
  — is eligible here, because the founder's recorded ruling is the
  clearance. Restriction labels still bind in full: material
  carrying an external-bar constraint is withheld exactly as
  before, and the destination/policy, material re-verification and
  coverage-assertion legs below are unchanged. The clearance is a
  property of this target in this path only; it is recorded in
  every resolution it governs.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Optional

from ..execution_policy.privacy_apply import provider_execution_tier
from ..execution_policy.types import ExecutionPolicyResolution, ProviderModelRef
from ..policy.material_restrictions import (
    ALL_CONSTRAINTS,
    RestrictionState,
    merge_attestation,
)
from ..washing import assurance, identity, recognition, security
from ..washing.policy import (
    POLICY_VERSION,
    WashingBoundaryPolicy,
    check_destination,
    load_boundary_policy,
)

DESTINATION_LOCAL = "local"
DESTINATION_EXTERNAL = "external"


@dataclass(frozen=True)
class DispatchTarget:
    """Where the account's model call will actually be served from,
    as described by the adapter routing (never guessed)."""

    provider: str
    model: Optional[str]
    tier: str  # "local" | "cloud" (provider_execution_tier's vocabulary)
    #: True only for the docgen-scoped configured target, when the
    #: founder's recorded clearance (provider_config.FOUNDER_CLEARANCE)
    #: is in force for it. Eligibility then clears washed docgen
    #: material that carries no external-bar constraint; every other
    #: target leaves this False and evaluates exactly as before.
    founder_cleared: bool = False

    @property
    def destination(self) -> str:
        return DESTINATION_EXTERNAL if self.tier == "cloud" else DESTINATION_LOCAL


def default_target_resolver(user_id: str, store=None) -> DispatchTarget:
    """Describe where this account's docgen model calls will actually
    be served from (never guessed).

    The docgen-scoped configuration wins when it is in force: the
    founder configured a drafting provider for THIS workspace, and
    that — not the account-wide profile — is where docgen dispatch
    goes. ``store`` is the service's own DocGenStore; a caller
    without one gets the account-adapter description exactly as
    before. With no scoped configuration in force, the description
    is the account's governed LLM adapter routing — the same adapter
    the service dispatches through — classified by tier."""
    if store is not None:
        from . import provider_config

        config = provider_config.load_scoped_config(store, user_id)
        if config is not None:
            return provider_config.scoped_dispatch_target(config)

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


def default_local_dispatch(user_id: str):
    """The account's authorized LOCAL-tier computational resource, if
    one is configured — the allocation fallback for material that
    cannot leave the protected environment.

    What "local tier" concretely binds to here: the account's own
    Ollama connection as configured in its LLM profile (the
    ``ollama_base_url`` / ``ollama_model`` settings the adapter
    resolver itself reads — or an account whose default provider IS
    ollama), gate-checked by the same
    ``user_llm_adapter_gate_for_principal`` the resolver applies, and
    served in-process by ``OllamaProvider``. "Configured" means the
    profile names that connection; "authorized" means the gate does
    not block it. Sufficiency is configuration + authorization — this
    probe makes no judgement about the local model's quality.

    Returns ``(DispatchTarget, generate_callable)``, or None when no
    such resource is configured/authorized — the caller then surfaces
    the specific limitation instead of dispatching. Any failure while
    probing reads as "not configured": the fallback is an allocation
    convenience, never a path around a gate."""
    try:
        from local_ai.llm.execution_principal import authenticated_account_principal
        from local_ai.llm.provider_registry import (
            user_llm_adapter_gate_for_principal,
        )
        from local_ai.providers.ollama import OllamaProvider
        from local_ai.vision_execution import storage

        principal = authenticated_account_principal(user_id)
        profile = (storage.get_user_llm_profile(principal.account_user_id)
                   if principal.account_user_id else {})
        base = (profile.get("ollama_base_url") or "").strip() or None
        model = (profile.get("ollama_model") or "").strip() or None
        default_is_ollama = (
            (profile.get("default_provider") or "").strip().lower() == "ollama")
        if model is None and base is None and not default_is_ollama:
            return None  # the account configures no local resource
        if user_llm_adapter_gate_for_principal(principal, "ollama", profile):
            return None  # configured, but not authorized for this account
        provider = OllamaProvider(base_url=base, model=model)

        def generate(prompt: str) -> str:
            return provider.generate(prompt, timeout=300)

        return (DispatchTarget(provider="ollama", model=provider.model,
                               tier="local"), generate)
    except Exception:  # noqa: BLE001 — a failed probe is "not configured"
        return None


# --- restriction states on docgen records -------------------------------------

def state_of(envelope_json: Optional[str]) -> RestrictionState:
    """A record's recorded restriction state. Absent/malformed reads as
    UNKNOWN provenance — never as unrestricted (the carrier's rule)."""
    return RestrictionState.parse(envelope_json)


def attested_state(restrictions) -> RestrictionState:
    """The state an explicit capture OVERRIDE establishes: the founder
    states the material's provenance and its constraints (possibly
    none). Raises ValueError on an unknown constraint name."""
    if restrictions is None:
        return RestrictionState.unknown()
    constraints = frozenset(str(c).strip().lower() for c in restrictions if str(c).strip())
    unknown = constraints - ALL_CONSTRAINTS
    if unknown:
        raise ValueError(
            f"unknown material restrictions: {', '.join(sorted(unknown))}; "
            f"expected a subset of {', '.join(sorted(ALL_CONSTRAINTS))}")
    return RestrictionState.established(constraints)


def system_determined_state(
        policy: Optional[WashingBoundaryPolicy] = None) -> RestrictionState:
    """The restriction state the SYSTEM determines for freshly captured
    material, derived from the washing capability's policy machinery —
    no user input is asked for or needed (founder ruling 2026-12-09
    07:58 PT).

    - Provenance: the system cannot establish where uploaded material
      originated, so provenance is UNKNOWN — and unknown is never read
      as unrestricted. That default is a system determination now, not
      the absence of an attestation.
    - Constraints: the deployment-pinned boundary policy speaks for
      the environment the material was captured into. A policy that
      requires local processing (``require_local`` — the confidential
      profile) determines by itself that this material cannot leave
      the protected environment: the state carries ``local_only`` +
      ``no_external`` (constraints bind in every provenance, including
      unknown). Under any other profile the policy pins no locality
      constraint on the material itself, so none is recorded.
    """
    pol = policy if policy is not None else load_boundary_policy()
    if pol.require_local:
        return RestrictionState(
            provenance="unknown",
            constraints=frozenset({"local_only", "no_external"}))
    return RestrictionState.unknown()


def capture_state(restrictions,
                  policy: Optional[WashingBoundaryPolicy] = None) -> RestrictionState:
    """The restriction state recorded at capture: the system's own
    determination, with the OPTIONAL override merged over it when the
    founder chose to use one. The merge is the carrier's tighten-only
    attestation merge — an override can add constraints and can
    establish provenance the system left unknown (that is its
    explicit-clear path), but it can never remove a constraint the
    system determined: a per-input control does not loosen a
    deployment pin. Absence of any override yields the fully automatic
    system determination."""
    base = system_determined_state(policy)
    if restrictions is None:
        return base
    return merge_attestation(base, attested_state(restrictions))


def determination_record(state: RestrictionState, *,
                         policy: Optional[WashingBoundaryPolicy] = None,
                         override_applied: bool = False) -> dict:
    """The audit record of a capture determination — who determined
    the state and from what — stored with the input's wash trace.
    Shape only: policy identity and the resulting state, no content."""
    pol = policy if policy is not None else load_boundary_policy()
    return {
        "determined_by": "override" if override_applied else "system",
        "policy_version": POLICY_VERSION,
        "policy_profile": pol.profile,
        "policy_require_local": pol.require_local,
        "override_applied": bool(override_applied),
        "provenance": state.provenance,
        "constraints": sorted(state.constraints),
    }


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


def eligibility(records: list[dict], destination: str, *,
                founder_cleared: bool = False) -> tuple[list[dict], list[Withheld]]:
    """Split material records into (eligible, withheld) for a dispatch
    destination. Each record carries ``restriction_state`` (a
    RestrictionState), ``record_id`` and ``label``.

    Local destination: everything washed is eligible. External:
    only affirmatively-cleared material (established provenance, no
    external-bar constraint) — unknown/partial provenance and barred
    material are withheld, counted and surfaced by the caller.

    Founder-cleared external (the docgen-scoped target under the
    founder's recorded 2026-12-11 clearance): the clearance stands
    in for provenance establishment for WASHED docgen material, so a
    record whose state carries NO external-bar constraint is
    eligible whatever its provenance. Barred material is withheld
    exactly as without the clearance — labels bind in every
    provenance, and the clearance is not one."""
    if destination == DESTINATION_LOCAL:
        return list(records), []
    eligible, withheld = [], []
    for rec in records:
        state: RestrictionState = rec["restriction_state"]
        if state.affirmatively_cleared_for_external:
            eligible.append(rec)
            continue
        if founder_cleared and not state.blocks_external:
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
    assertion_count: int  # assurance findings on the asserted text (0 = clean)
    #: What the coverage assertions ran over: "exact_payload" (the
    #: assembled outbound payload, the default everywhere) or
    #: "provenance_scoped" (the discussion path: the payload with
    #: generated assistant turns replaced by a provenance placeholder
    #: — captured material asserted exactly as composed).
    assertion_scope: str = "exact_payload"
    refusal_reasons: tuple[str, ...] = ()
    gate_reasons: tuple[str, ...] = ()
    #: Whether the target was the founder-cleared docgen-scoped
    #: target — recorded so the audit shows the clearance governed.
    founder_cleared: bool = False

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
            "founder_cleared": self.founder_cleared,
            "detector_identity": self.detector_identity,
            "assurance_version": self.assurance_version,
            "assertion_count": self.assertion_count,
            "assertion_scope": self.assertion_scope,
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
    assertion_text: Optional[str] = None,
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
    3. the independent coverage assertions, counted for the record —
       over the EXACT assembled outbound payload, unless the caller
       supplies ``assertion_text``: the same payload with segments
       whose provenance is GENERATED (the discussion path's prior
       assistant turns — model output over already-dispatched washed
       content, never captured material) replaced by a provenance
       placeholder. Captured segments are asserted exactly as
       composed either way; the record states which scope governed.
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

    if assertion_text is None:
        findings = assurance.assert_payload(payload)
        assertion_scope = "exact_payload"
    else:
        findings = assurance.assert_payload(assertion_text)
        assertion_scope = "provenance_scoped"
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
        assertion_scope=assertion_scope,
        refusal_reasons=tuple(seen),
        gate_reasons=gate_reasons,
        founder_cleared=target.founder_cleared,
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

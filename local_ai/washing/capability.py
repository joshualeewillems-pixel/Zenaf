"""
The single entry discipline for the shared washing capability.

Callers present material + destination; the capability composes the stages
the destination requires (identity, then security), verifies the FINAL
payload, checks the deployment-pinned boundary policy, and returns either a
:class:`WashRelease` or a :class:`WashRefusal` — never a partial send.

Semantic operations exist in the vocabulary as slots only: the semantic
stages are consumers/specifications elsewhere (extraction is a Nov-contract
consumer; abstraction/transformation are specified elsewhere). Requesting one
here refuses with ``semantic_stage_not_integrated`` — this build does NOT
fake them by passing material through.

Traces follow council_wash's shape: versions, transform summary
(class:count only), refusal reasons — NO raw echoes of material or matched
text anywhere in the trace.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional, Union

from ..execution_policy.types import ExecutionPolicyResolution
from . import identity, security
from .policy import WashingBoundaryPolicy, check_destination, load_boundary_policy
from .tokens import OpaqueTokenMap

CAPABILITY_VERSION = "washing_capability_v1"

SEMANTIC_STAGE_NOT_INTEGRATED = "semantic_stage_not_integrated"


class WashOperation(str, Enum):
    IDENTITY_WASHING = "identity_washing"
    SECURITY_WASHING = "security_washing"
    SEMANTIC_EXTRACTION = "semantic_extraction"
    SEMANTIC_ABSTRACTION = "semantic_abstraction"
    ALLEGORICAL_TRANSFORMATION = "allegorical_transformation"
    CONTEXTUAL_APPLICATION = "contextual_application"


_SEMANTIC_OPERATIONS = frozenset({
    WashOperation.SEMANTIC_EXTRACTION,
    WashOperation.SEMANTIC_ABSTRACTION,
    WashOperation.ALLEGORICAL_TRANSFORMATION,
    WashOperation.CONTEXTUAL_APPLICATION,
})

_DEFAULT_OPERATIONS = (WashOperation.IDENTITY_WASHING, WashOperation.SECURITY_WASHING)


@dataclass(frozen=True)
class WashRequest:
    material: str
    destination: str = "local"
    operations: tuple[WashOperation, ...] = _DEFAULT_OPERATIONS
    pseudonymize: bool = False
    resolution: Optional[ExecutionPolicyResolution] = None


@dataclass(frozen=True)
class WashTrace:
    capability_version: str = CAPABILITY_VERSION
    identity_version: str = identity.IDENTITY_WASH_VERSION
    security_version: str = security.SECURITY_WASH_VERSION
    destination: str = "local"
    operations: tuple[str, ...] = ()
    transform_summary: dict[str, int] = field(default_factory=dict)
    refusal_reasons: tuple[str, ...] = ()

    def to_dict(self) -> dict:
        return {
            "capability_version": self.capability_version,
            "identity_version": self.identity_version,
            "security_version": self.security_version,
            "destination": self.destination,
            "operations": list(self.operations),
            "transform_summary": dict(self.transform_summary),
            "refusal_reasons": list(self.refusal_reasons),
        }


@dataclass(frozen=True)
class WashRelease:
    payload: str
    trace: WashTrace
    # Held locally by the caller when pseudonymize=True; never serialized
    # into the payload or the trace.
    token_map: Optional[OpaqueTokenMap] = None


@dataclass(frozen=True)
class WashRefusal:
    reasons: tuple[str, ...]
    trace: WashTrace
    payload: None = None


WashOutcome = Union[WashRelease, WashRefusal]


def _trace(request: WashRequest, summary: dict[str, int], reasons: tuple[str, ...]) -> WashTrace:
    return WashTrace(
        destination=request.destination,
        operations=tuple(op.value for op in request.operations),
        transform_summary=dict(summary),
        refusal_reasons=tuple(reasons),
    )


def wash(
    request: WashRequest,
    policy: Optional[WashingBoundaryPolicy] = None,
) -> WashOutcome:
    pol = policy if policy is not None else load_boundary_policy()
    summary: dict[str, int] = {}

    # Semantic slots are honest: not integrated in this build.
    if any(op in _SEMANTIC_OPERATIONS for op in request.operations):
        reasons = (SEMANTIC_STAGE_NOT_INTEGRATED,)
        return WashRefusal(reasons=reasons, trace=_trace(request, summary, reasons))

    # Boundary policy runs before release for external destinations.
    if (request.destination or "").strip().lower() == "external":
        allowed, policy_reasons = check_destination(pol, request.destination, request.resolution)
        if not allowed:
            reasons = tuple(policy_reasons)
            return WashRefusal(reasons=reasons, trace=_trace(request, summary, reasons))

    text = request.material or ""
    token_map: Optional[OpaqueTokenMap] = OpaqueTokenMap() if request.pseudonymize else None

    if WashOperation.IDENTITY_WASHING in request.operations:
        text, findings = identity.wash_identity(
            text, pseudonymize=request.pseudonymize, token_map=token_map
        )
        for f in findings:
            key = f"identity:{f.class_name}"
            summary[key] = summary.get(key, 0) + 1

    if WashOperation.SECURITY_WASHING in request.operations:
        text, sec_summary = security.wash_security(text)
        for entry in sec_summary:
            name, _, count = entry.partition(":")
            key = f"security:{name}"
            summary[key] = summary.get(key, 0) + int(count or 0)

    if token_map is not None:
        token_map.freeze_sent()

    # Fail-closed gate on the FINAL payload: residual findings -> no payload.
    reasons = tuple(security.verify_payload_clean(text))
    if reasons:
        return WashRefusal(reasons=reasons, trace=_trace(request, summary, reasons))

    return WashRelease(payload=text, trace=_trace(request, summary, ()), token_map=token_map)

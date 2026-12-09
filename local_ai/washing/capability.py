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
text anywhere in the trace. Since identity_wash_v3 the trace also exposes
the recognizer's availability, the actual detection coverage (findings by
class, grouped by source — pattern / recognition / propagation), and the
temporal findings record (kind + span offsets only, never matched text).
Since identity_wash_v5 it also carries the observational variant-cluster
record (counts only — S5) and the independent coverage-assurance count
(``assurance.py``: deterministic shape assertions, independent of the
detector, composed into the gate in ``security.py`` — they add refusals,
never remove them).

Degraded capability is not release authorization: for an external
destination, if the policy requires prose recognition and the recognizer
is unavailable, the wash REFUSES with ``recognizer_unavailable`` rather
than silently falling back to pattern-only detection (see ``policy.py``
for the full composition).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional, Union

from ..execution_policy.types import ExecutionPolicyResolution
from . import assurance, identity, recognition, security
from .policy import WashingBoundaryPolicy, check_destination, load_boundary_policy
from .tokens import OpaqueTokenMap

CAPABILITY_VERSION = "washing_capability_v1"

SEMANTIC_STAGE_NOT_INTEGRATED = "semantic_stage_not_integrated"
RECOGNIZER_UNAVAILABLE = "recognizer_unavailable"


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
    # Prose-recognition exposure (identity_wash_v3): availability is None
    # when no identity stage ran; coverage counts substitution findings by
    # class within each source bucket; temporal findings are recorded as
    # kind + span offsets (positions in the ORIGINAL material — no text).
    recognizer_available: Optional[bool] = None
    detection_coverage: dict[str, dict[str, int]] = field(default_factory=dict)
    temporal_findings: tuple[dict[str, object], ...] = ()
    propagation_ambiguous_parts: int = 0
    # Observational variant-cluster record (identity_wash_v5, S5): counts
    # only — class, number of distinct surfaces, number of occurrences.
    # No surfaces, no matched text: a split's existence is visible, its
    # membership stays in the local token map.
    variant_clusters: tuple[dict[str, object], ...] = ()
    # Independent coverage assurance (v5): how many deterministic
    # assertions fired on the final payload (0 on a clean release; the
    # refusal reasons name the kinds when the gate refused).
    coverage_assertion_findings: int = 0

    def to_dict(self) -> dict:
        return {
            "capability_version": self.capability_version,
            "identity_version": self.identity_version,
            "security_version": self.security_version,
            "destination": self.destination,
            "operations": list(self.operations),
            "transform_summary": dict(self.transform_summary),
            "refusal_reasons": list(self.refusal_reasons),
            "recognizer_available": self.recognizer_available,
            "detection_coverage": {
                bucket: dict(counts)
                for bucket, counts in self.detection_coverage.items()
            },
            "temporal_findings": [dict(t) for t in self.temporal_findings],
            "propagation_ambiguous_parts": self.propagation_ambiguous_parts,
            "variant_clusters": [dict(c) for c in self.variant_clusters],
            "coverage_assertion_findings": self.coverage_assertion_findings,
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


def _trace(
    request: WashRequest,
    summary: dict[str, int],
    reasons: tuple[str, ...],
    *,
    recognizer_available: Optional[bool] = None,
    detection_coverage: Optional[dict[str, dict[str, int]]] = None,
    temporal_findings: tuple[dict[str, object], ...] = (),
    propagation_ambiguous_parts: int = 0,
    variant_clusters: tuple[dict[str, object], ...] = (),
    coverage_assertion_findings: int = 0,
) -> WashTrace:
    return WashTrace(
        destination=request.destination,
        operations=tuple(op.value for op in request.operations),
        transform_summary=dict(summary),
        refusal_reasons=tuple(reasons),
        recognizer_available=recognizer_available,
        detection_coverage=detection_coverage or {},
        temporal_findings=temporal_findings,
        propagation_ambiguous_parts=propagation_ambiguous_parts,
        variant_clusters=variant_clusters,
        coverage_assertion_findings=coverage_assertion_findings,
    )


def wash(
    request: WashRequest,
    policy: Optional[WashingBoundaryPolicy] = None,
) -> WashOutcome:
    pol = policy if policy is not None else load_boundary_policy()
    summary: dict[str, int] = {}
    is_external = (request.destination or "").strip().lower() == "external"
    wants_identity = WashOperation.IDENTITY_WASHING in request.operations

    # Semantic slots are honest: not integrated in this build.
    if any(op in _SEMANTIC_OPERATIONS for op in request.operations):
        reasons = (SEMANTIC_STAGE_NOT_INTEGRATED,)
        return WashRefusal(reasons=reasons, trace=_trace(request, summary, reasons))

    # Boundary policy runs before release for external destinations.
    if is_external:
        allowed, policy_reasons = check_destination(pol, request.destination, request.resolution)
        if not allowed:
            reasons = tuple(policy_reasons)
            return WashRefusal(reasons=reasons, trace=_trace(request, summary, reasons))

    # Degraded capability is not release authorization: an external release
    # whose policy requires prose recognition refuses when the recognizer is
    # unavailable — and so does a release under a policy that never
    # permitted pattern-only operation. The requirement dominates the
    # allowance; a local wash releases nothing and never refuses here.
    recognizer_available: Optional[bool] = None
    if wants_identity:
        recognizer_available = recognition.recognizer_available()
        if is_external and not recognizer_available:
            if pol.require_prose_recognition or not pol.allow_pattern_only:
                reasons = (RECOGNIZER_UNAVAILABLE,)
                return WashRefusal(
                    reasons=reasons,
                    trace=_trace(
                        request, summary, reasons,
                        recognizer_available=False,
                    ),
                )

    text = request.material or ""
    token_map: Optional[OpaqueTokenMap] = OpaqueTokenMap() if request.pseudonymize else None
    coverage: dict[str, dict[str, int]] = {}
    temporal_record: tuple[dict[str, object], ...] = ()
    ambiguous_parts = 0
    cluster_record: tuple[dict[str, object], ...] = ()

    if wants_identity:
        result = identity.detect_all(text)
        recognizer_available = result.recognizer_available
        ambiguous_parts = result.propagation_ambiguous_parts
        cluster_record = tuple(
            {
                "class_name": c.class_name,
                "surface_count": c.surface_count,
                "occurrence_count": c.occurrence_count,
            }
            for c in result.variant_clusters
        )
        for f in result.findings:
            key = f"identity:{f.class_name}"
            summary[key] = summary.get(key, 0) + 1
            bucket = identity.coverage_bucket(f.source)
            bucket_counts = coverage.setdefault(bucket, {})
            bucket_counts[f.class_name] = bucket_counts.get(f.class_name, 0) + 1
        temporal_record = tuple(
            {"kind": t.kind, "start": t.start, "end": t.end}
            for t in result.temporal_findings
        )
        text = identity.substitute_findings(
            text, result.findings,
            pseudonymize=request.pseudonymize, token_map=token_map,
        )

    if WashOperation.SECURITY_WASHING in request.operations:
        text, sec_summary = security.wash_security(text)
        for entry in sec_summary:
            name, _, count = entry.partition(":")
            key = f"security:{name}"
            summary[key] = summary.get(key, 0) + int(count or 0)

    if token_map is not None:
        token_map.freeze_sent()

    trace_kwargs = dict(
        recognizer_available=recognizer_available if wants_identity else None,
        detection_coverage=coverage,
        temporal_findings=temporal_record,
        propagation_ambiguous_parts=ambiguous_parts,
        variant_clusters=cluster_record,
    )

    # Fail-closed gate on the FINAL payload: residual findings -> no payload.
    # The gate composes the security re-scan, the identity re-scan, and the
    # independent coverage assertions (security.verify_payload_clean); the
    # assertion count rides the trace either way, so a clean release states
    # that the independent layer ran and found nothing.
    assertion_findings = assurance.assert_payload(text, token_map=token_map)
    trace_kwargs["coverage_assertion_findings"] = len(assertion_findings)
    reasons = tuple(security.verify_payload_clean(text, token_map=token_map))
    if reasons:
        return WashRefusal(
            reasons=reasons, trace=_trace(request, summary, reasons, **trace_kwargs)
        )

    return WashRelease(
        payload=text,
        trace=_trace(request, summary, (), **trace_kwargs),
        token_map=token_map,
    )

"""
Shared washing capability: one entry discipline for material that crosses a
privacy boundary. Stages: identity washing (restored clinic detector unioned
with presence capture patterns), security washing (council_wash, composed —
not forked), opaque-token pseudonymization, and a deployment-pinned boundary
policy. Semantic stages exist in the operation vocabulary as slots only and
refuse as not-integrated rather than passing material through.
"""
from __future__ import annotations

from .assurance import ASSURANCE_VERSION, AssuranceFinding, assert_payload
from .capability import (
    WashOperation,
    WashRefusal,
    WashRelease,
    WashRequest,
    WashTrace,
    wash,
)
from .detection import DETECTION_VERSION, detect_phi, redact
from .identity import (
    CLASS_TABLE,
    IDENTITY_WASH_VERSION,
    IDENTITY_WASH_VERSION_HISTORY,
    DetectionResult,
    IdentityFinding,
    TemporalFinding,
    VariantClusterRecord,
    detect,
    detect_all,
    temporal_findings,
    verify_identity_clean,
    wash_identity,
)
from .policy import (
    WashingBoundaryPolicy,
    check_destination,
    load_boundary_policy,
)
from .presentation import (
    PRESENTATION_VERSION,
    PresentationEntry,
    PresentationResult,
    render_presentation,
)
from .recognition import (
    MODEL_NAME as RECOGNIZER_MODEL_NAME,
    MODEL_VERSION as RECOGNIZER_MODEL_VERSION,
    RECOGNITION_VERSION,
    RecognitionStatus,
    recognizer_available,
)
from .security import verify_payload_clean, wash_security
from .tokens import OpaqueTokenMap, WashRebindResult

WASHING_CAPABILITY_VERSION = "washing_capability_v1"

__all__ = [
    "WASHING_CAPABILITY_VERSION",
    "ASSURANCE_VERSION",
    "DETECTION_VERSION",
    "IDENTITY_WASH_VERSION",
    "IDENTITY_WASH_VERSION_HISTORY",
    "RECOGNITION_VERSION",
    "RECOGNIZER_MODEL_NAME",
    "RECOGNIZER_MODEL_VERSION",
    "CLASS_TABLE",
    "AssuranceFinding",
    "DetectionResult",
    "IdentityFinding",
    "TemporalFinding",
    "VariantClusterRecord",
    "RecognitionStatus",
    "OpaqueTokenMap",
    "WashRebindResult",
    "WashOperation",
    "WashRefusal",
    "WashRelease",
    "WashRequest",
    "WashTrace",
    "WashingBoundaryPolicy",
    "PRESENTATION_VERSION",
    "PresentationEntry",
    "PresentationResult",
    "assert_payload",
    "check_destination",
    "detect",
    "detect_all",
    "detect_phi",
    "load_boundary_policy",
    "recognizer_available",
    "redact",
    "render_presentation",
    "temporal_findings",
    "verify_identity_clean",
    "verify_payload_clean",
    "wash",
    "wash_identity",
    "wash_security",
]

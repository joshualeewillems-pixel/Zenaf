"""
Shared washing capability: one entry discipline for material that crosses a
privacy boundary. Stages: identity washing (restored clinic detector unioned
with presence capture patterns), security washing (council_wash, composed —
not forked), opaque-token pseudonymization, and a deployment-pinned boundary
policy. Semantic stages exist in the operation vocabulary as slots only and
refuse as not-integrated rather than passing material through.
"""
from __future__ import annotations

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
    IdentityFinding,
    detect,
    verify_identity_clean,
    wash_identity,
)
from .policy import (
    WashingBoundaryPolicy,
    check_destination,
    load_boundary_policy,
)
from .security import verify_payload_clean, wash_security
from .tokens import OpaqueTokenMap, WashRebindResult

WASHING_CAPABILITY_VERSION = "washing_capability_v1"

__all__ = [
    "WASHING_CAPABILITY_VERSION",
    "DETECTION_VERSION",
    "IDENTITY_WASH_VERSION",
    "IDENTITY_WASH_VERSION_HISTORY",
    "CLASS_TABLE",
    "IdentityFinding",
    "OpaqueTokenMap",
    "WashRebindResult",
    "WashOperation",
    "WashRefusal",
    "WashRelease",
    "WashRequest",
    "WashTrace",
    "WashingBoundaryPolicy",
    "check_destination",
    "detect",
    "detect_phi",
    "load_boundary_policy",
    "redact",
    "verify_identity_clean",
    "verify_payload_clean",
    "wash",
    "wash_identity",
    "wash_security",
]

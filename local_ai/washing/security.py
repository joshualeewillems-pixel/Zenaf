"""
Security washing stage: composition over ``local_ai/council_wash``, not a fork.

Reuse choice: this module imports council_wash's own ``_redact_identifiers``
(the redaction itself) and ``_wash_safety_ok`` (the fail-closed re-scan)
directly, rather than wrapping ``prepare_council_contexts`` — the latter
appends a council-specific neutral-snapshot appendix to the payload, which is
not part of a general washing capability. No council patterns are copied here.

The final-payload gate (``verify_payload_clean``) covers THREE legs:

1. secret classes — council_wash's re-scan;
2. identity classes — identity.verify_identity_clean (the detector
   re-scanning its own output);
3. independent coverage assurance (v5, ``assurance.py``) — deterministic
   shape assertions written independently of the detector, plus token /
   map structural integrity. Legs 1–2 share the detector's blind spots by
   construction; leg 3 exists because the 2026-12-08 calibration measured
   a shared blind spot releasing a live telephone number. Assurance only
   ever ADDS refusal reasons — the gate's fail-closed semantics are
   unchanged, and no leg can remove another leg's refusal.
"""
from __future__ import annotations

from typing import Optional

from .. import council_wash
from . import assurance, identity
from .tokens import OpaqueTokenMap

SECURITY_WASH_VERSION = council_wash.WASH_VERSION


def wash_security(text: str) -> tuple[str, list[str]]:
    """Delegate to council_wash's redaction. Returns (washed, summary)."""
    if not text:
        return text, []
    return council_wash._redact_identifiers(text)


def verify_payload_clean(
    text: str, *, token_map: Optional[OpaqueTokenMap] = None
) -> list[str]:
    """
    Refusal reasons for a final payload: council_wash's safety re-scan,
    the identity re-scan, and the independent coverage assertions. An
    empty list means clean. ``token_map`` (when the caller holds one)
    enables the map-consistency assertions; without it those assertions
    are skipped, never silently passed as checked.
    """
    reasons: list[str] = []
    _ok, sec_reasons = council_wash._wash_safety_ok(text or "")
    reasons.extend(sec_reasons)
    for f in identity.verify_identity_clean(text or ""):
        reason = f"residual_identity:{f.class_name}"
        if reason not in reasons:
            reasons.append(reason)
    for a in assurance.assert_payload(text or "", token_map=token_map):
        reason = f"coverage_assertion:{a.kind}"
        if reason not in reasons:
            reasons.append(reason)
    return reasons

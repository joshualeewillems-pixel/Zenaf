"""
Security washing stage: composition over ``local_ai/council_wash``, not a fork.

Reuse choice: this module imports council_wash's own ``_redact_identifiers``
(the redaction itself) and ``_wash_safety_ok`` (the fail-closed re-scan)
directly, rather than wrapping ``prepare_council_contexts`` — the latter
appends a council-specific neutral-snapshot appendix to the payload, which is
not part of a general washing capability. No council patterns are copied here.

The final-payload gate (``verify_payload_clean``) covers BOTH secret classes
(council_wash's re-scan) and identity classes (identity.verify_identity_clean).
"""
from __future__ import annotations

from .. import council_wash
from . import identity

SECURITY_WASH_VERSION = council_wash.WASH_VERSION


def wash_security(text: str) -> tuple[str, list[str]]:
    """Delegate to council_wash's redaction. Returns (washed, summary)."""
    if not text:
        return text, []
    return council_wash._redact_identifiers(text)


def verify_payload_clean(text: str) -> list[str]:
    """
    Refusal reasons for a final payload: council_wash's safety re-scan plus
    the identity re-scan. An empty list means clean.
    """
    reasons: list[str] = []
    _ok, sec_reasons = council_wash._wash_safety_ok(text or "")
    reasons.extend(sec_reasons)
    for f in identity.verify_identity_clean(text or ""):
        reason = f"residual_identity:{f.class_name}"
        if reason not in reasons:
            reasons.append(reason)
    return reasons

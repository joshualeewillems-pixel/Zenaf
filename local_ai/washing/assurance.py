"""
Independent coverage assurance for washed payloads (founder direction
2026-12-08).

Why this module exists: the release gate's identity leg is the detector
re-scanning its own output (``identity.verify_identity_clean``). The
2026-12-08 calibration demonstrated the failure mode of that arrangement —
a telephone form the detector's pattern did not cover escaped detection
AND the identically-built re-scan, inside a wash that released. One
detector performing both substitution and final re-scan has a shared
blind spot by construction.

This module is the independent second look. Its patterns are written
here, from the identifier shapes themselves — it imports NOTHING from
``identity`` or ``detection`` (only the token SHAPE from ``tokens``, so
legitimately-present wash tokens can be masked out before asserting).
It runs against the FINAL payload at the gate (composed in
``security.verify_payload_clean``) and only ever ADDS findings: the
gate's fail-closed semantics are unchanged, and no assertion here can
remove a refusal another leg produced.

What it asserts (deterministic, shape-level):

- ``phone_shaped``: a 10-digit 3-3-4 form with tolerant separators
  (independently implemented — including separator runs and whitespace
  the detector might not tolerate).
- ``email_shaped``: an address-shaped string.
- ``digit_run``: a run of >= 7 digits (the digit-run class's remit,
  independently re-derived — catches a run the detector's span
  resolution dropped).
- ``zip_shaped``: a ZIP+4 anywhere, or a 5-digit ZIP in address context
  (immediately after "City, ST"). Bare 5-digit runs are NOT asserted —
  they collide with operative quantities, the same discipline as S3.
- ``labelled_value``: an administrative ID label (UCI / consumer / MRN /
  DOB / SSN / account / member / ...) still followed by a digit group —
  a labelled value that survived substitution.
- ``malformed_token``: a ``[[WASH_REF:...`` opening that is not a
  well-formed wash token — a structural integrity failure in the
  payload itself.
- ``unmapped_token`` / ``occurrence_mismatch`` (only when a token map
  is supplied): a well-formed wash token in the payload that the map
  does not hold, or whose occurrence count in the payload disagrees
  with the map's occurrence records — map/payload consistency.

Findings carry kind + span offsets only, never matched text — the same
trace discipline as the rest of the capability.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from typing import Optional

from .tokens import OpaqueTokenMap, WASH_TOKEN_RE

ASSURANCE_VERSION = "coverage_assurance_v1"


@dataclass(frozen=True)
class AssuranceFinding:
    kind: str
    start: int
    end: int


# Independent shape patterns. Written from the shapes, not imported from
# the detector: that independence is the point of the layer.
_PHONE_SHAPE = re.compile(
    r"(?:\+?1[-.\s]{0,3})?\(?\d{3}\)?[-.\s]{0,3}\d{3}[-.\s]{0,3}\d{4}"
)
_EMAIL_SHAPE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_DIGIT_RUN_SHAPE = re.compile(r"\d{7,}")
_ZIP4_SHAPE = re.compile(r"\b\d{5}-\d{4}\b")
_ZIP_ADDRESS_SHAPE = re.compile(r",\s*[A-Z]{2}\s+\d{5}\b")
_LABELLED_VALUE_SHAPE = re.compile(
    r"\b(?i:uci|unique\s+consumer\s+identifier|consumer\s+(?:id|no\.?|number)|"
    r"member\s+id|client\s+id|case\s+(?:id|no\.?)|account\s+(?:id|no\.?)|"
    r"mrn|medical\s+record|dob|date\s+of\s+birth|ssn|social\s+security)"
    r"\s*[:#]?\s*[:#]?\s*\d{4,}"
    r"|\b(?i:consumer|account|member|case|client|patient)\s*[:#]\s*\d{4,}"
    r"|\b(?i:id)\s*[:#]\s*\d{4,}"
)
_TOKEN_OPEN = "[[WASH_REF:"
_PLAIN_TOKEN_RE = re.compile(r"\[[A-Z][A-Z0-9_]*\]")


def _mask_tokens(text: str) -> str:
    """Blank out legitimate tokens so their innards can't trip a shape."""
    masked = WASH_TOKEN_RE.sub(" token ", text)
    return _PLAIN_TOKEN_RE.sub(" token ", masked)


def assert_payload(
    text: str, *, token_map: Optional[OpaqueTokenMap] = None
) -> list[AssuranceFinding]:
    """
    Deterministic coverage assertions over a final payload. Returns
    findings (kind + offsets); an empty list means no assertion fired.
    Never raises on malformed input — malformed input is a finding.
    """
    if not text:
        return []
    findings: list[AssuranceFinding] = []

    # Structural integrity: every wash-token opening must be a
    # well-formed token.
    pos = 0
    while True:
        idx = text.find(_TOKEN_OPEN, pos)
        if idx < 0:
            break
        m = WASH_TOKEN_RE.match(text, idx)
        if m is None:
            findings.append(AssuranceFinding("malformed_token", idx, idx + len(_TOKEN_OPEN)))
            pos = idx + len(_TOKEN_OPEN)
        else:
            pos = m.end()

    # Map consistency: payload tokens must be the map's tokens, with
    # occurrence counts agreeing with the map's occurrence records.
    if token_map is not None:
        payload_counts = Counter(m.group(0) for m in WASH_TOKEN_RE.finditer(text))
        for token, count in payload_counts.items():
            entry = token_map._by_token.get(token)
            if entry is None:
                findings.append(AssuranceFinding("unmapped_token", 0, 0))
                continue
            recorded = token_map._occurrences.get(token)
            if recorded is not None and len(recorded) != count:
                findings.append(AssuranceFinding("occurrence_mismatch", 0, 0))

    masked = _mask_tokens(text)
    for kind, pattern in (
        ("phone_shaped", _PHONE_SHAPE),
        ("email_shaped", _EMAIL_SHAPE),
        ("digit_run", _DIGIT_RUN_SHAPE),
        ("zip_shaped", _ZIP4_SHAPE),
        ("zip_shaped", _ZIP_ADDRESS_SHAPE),
        ("labelled_value", _LABELLED_VALUE_SHAPE),
    ):
        for m in pattern.finditer(masked):
            findings.append(AssuranceFinding(kind, m.start(), m.end()))
    findings.sort(key=lambda f: (f.start, f.kind))
    return findings

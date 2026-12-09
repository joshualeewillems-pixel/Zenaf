"""
PHI detection and redaction — restored clinic detector.

Provenance: restored from the clinic intake module ``local_ai/intake/redaction.py``
as it existed at ``7cedfbb^`` (the clinic product was removed 2026-10-16, PR #112;
the product stays deleted — only this dependency-free detector is restored, into
the shared washing capability).

Two restore fixes, named (both recorded in the recovery plan, 2026-12-07 §1/R1):

(a) Per-class substitution tokens. The original ``redact()`` replaced every
    finding uniformly with ``"[REDACTED]"``; the per-class labels survived only
    as ``detect_phi`` labels. Here ``redact()`` substitutes each class's own
    token (``[EMAIL]``, ``[PHONE]``, ``[SSN]``, ``[DOB]``, ``[DATE]``,
    ``[MRN]``, ``[NAME]``).
(b) IGNORECASE fix. The original compiled everything with ``re.IGNORECASE``,
    which defeated the patient-name heuristic's capitalization requirement
    (``"patient reported feeling tired"`` matched as a name). Here the label
    words match case-insensitively via scoped inline flags (``(?i:...)``)
    while the name pattern's capitalized-name requirement stays
    case-SENSITIVE: ``"Patient: Jane Smith"`` detects; ``"patient reported
    feeling tired"`` does not.

(c) Labelled-ID extension (identity_wash_v5, founder direction 2026-12-08):
    a general label-anchored identifier pattern (``[ID]``) joins the labelled
    family. The calibration specimens showed a regional-center consumer ID
    caught only by the generic digit-run class, recorded as an anonymous
    ``[NUMBER]`` — label anchoring is what distinguishes an ID from an
    operative number of the same shape. The label set is administrative and
    general (UCI / consumer / member / client / case / account ID forms) —
    deliberately NOT a single institution's subsystem. A bare ``id`` label
    requires an explicit ``:`` or ``#`` separator; compound labels allow the
    labelled family's usual optional separators. The digit group is >= 4,
    matching the MRN precedent.

Dependency-free (stdlib ``re`` only).
"""
from __future__ import annotations

import re
from typing import Any

DETECTION_VERSION = "clinic_phi_detection_restored_v1"

# Labelled-ID label alternatives (v5, fix (c)): compound administrative ID
# labels. The bare word "consumer" is included because the measured specimen
# form is "Consumer:" followed by the number; the digit-group requirement
# (>= 4 digits after bounded separators) is what keeps the label honest.
_ID_LABEL = (
    r"uci|unique\s+consumer\s+identifier|"
    r"consumer(?:\s+(?:id|no\.?|number))?|"
    r"member\s+id|client\s+id|case\s+(?:id|no\.?)|account\s+(?:id|no\.?)"
)

# Patterns that may indicate PHI (restored verbatim in shape; see fix (b) for
# the scoped-flag changes to the DOB / MRN / NAME label words).
PHI_PATTERNS = [
    (r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b", "[EMAIL]"),
    (r"\b\d{3}[-.\s]?\d{3}[-.\s]?\d{4}\b", "[PHONE]"),
    (r"\b\d{3}-\d{2}-\d{4}\b", "[SSN]"),
    (r"\b(?i:dob|date of birth)\s*:?\s*\d{1,2}[-/]\d{1,2}[-/]\d{2,4}\b", "[DOB]"),
    (r"\b\d{1,2}[-/]\d{1,2}[-/]\d{2,4}\b", "[DATE]"),
    (r"\b(?i:mrn|medical record)\s*:?\s*#?\s*\d{4,}\b", "[MRN]"),
    (
        rf"\b(?i:{_ID_LABEL})\s*[:#]?\s*[:#]?\s*\d{{4,}}\b"
        rf"|\b(?i:id)\s*[:#]\s*\d{{4,}}\b",
        "[ID]",
    ),
    (r"\b(?i:patient|pt)\s*:?\s*[A-Z][a-z]+(?:\s+[A-Z][a-z]+)+\b", "[NAME]"),
]

_COMPILED = [(re.compile(pattern), label) for pattern, label in PHI_PATTERNS]


def detect_phi(text: str) -> list[dict[str, Any]]:
    """
    Detect potential PHI spans in text. Returns list of {start, end, label, matched}.
    Does not modify text; for display or audit only.
    """
    if not text or not isinstance(text, str):
        return []
    findings = []
    for pattern, label in _COMPILED:
        for m in pattern.finditer(text):
            findings.append({
                "start": m.start(),
                "end": m.end(),
                "label": label,
                "matched": text[m.start() : m.end()],
            })
    return findings


def redact(text: str) -> str:
    """
    Return a copy of text with PHI patterns replaced by their per-class tokens
    (restore fix (a)). Use the result for any external AI or logging; keep the
    original internal only.
    """
    if not text or not isinstance(text, str):
        return text
    out = text
    for pattern, label in _COMPILED:
        out = pattern.sub(label, out)
    return out

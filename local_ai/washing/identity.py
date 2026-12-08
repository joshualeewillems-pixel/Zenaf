"""
Identity washing: ONE union detection surface reconciling the restored clinic
detector (``detection.py``) with the presence-ingest capture patterns
(``local_ai/presence_ingest/redact.py``). The presence module and its consumers
are NOT edited — this union wraps/reconciles their pattern sets.

Class table (class name | source | substitution token):

    email              | clinic + presence | [EMAIL]
    phone              | clinic + presence | [PHONE]   (union pattern: presence's
                       broader form — optional +1 country code, parenthesized
                       area code)
    ssn                | clinic + presence | [SSN]     (clinic label wins;
                       presence's [ID] token for SSN is SUPERSEDED by [SSN]
                       in this union)
    dob_labelled_date  | clinic            | [DOB]     (v2: the labelled value
                       may be a month-name date as well as a numeric date)
    general_date       | clinic            | [DATE]    (v2: month-name forms —
                       "14 March 2026", "March 14, 2026", abbreviated months,
                       ordinal days, "3rd of May" — alongside the numeric form)
    mrn_labelled       | clinic            | [MRN]
    patient_name       | clinic            | [NAME]
    long_digit_run     | presence          | [NUMBER]  (any >= 7-digit run)

Span resolution: all classes are detected over the raw text, then overlaps are
resolved by explicit precedence — labelled classes (tier 0) beat general
classes (tier 1), which beat digit runs (tier 2); within a tier the longer
span wins. Substitution therefore never double-tokenizes a span. Note: a
contiguous >= 10-digit run is phone-shaped under the union phone pattern
(optional country code + 3-3-4) and classifies as phone, mirroring
presence's own substitution order; the digit-run class surfaces for
7-9 digit runs (and digit runs not consumed by a higher-tier span).

Verification (plan E2): ``verify_identity_clean`` is ``detect`` used as a
re-scanner — detect -> substitute -> re-scan; residual findings are the
refusal signal.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

from . import detection
from .tokens import OpaqueTokenMap, WASH_TOKEN_RE

IDENTITY_WASH_VERSION = "identity_wash_v2"

#: Detector version history, oldest first. The predecessor stays referenceable
#: so a measurement (e.g. a T1 leakage figure) can name the detector that
#: produced it and results across a version change are never silently
#: conflated. v1: numeric dates only. v2: + month-name date forms (see the
#: month-name block below).
IDENTITY_WASH_VERSION_HISTORY = ("identity_wash_v1", IDENTITY_WASH_VERSION)

_TIER_LABELLED = 0
_TIER_GENERAL = 1
_TIER_DIGIT_RUN = 2


@dataclass(frozen=True)
class _ClassSpec:
    name: str
    token: str
    tier: int
    source: str
    pattern: re.Pattern


@dataclass(frozen=True)
class IdentityFinding:
    start: int
    end: int
    class_name: str
    label: str  # substitution token for this class
    source: str  # per-class provenance: "clinic", "presence", or "clinic+presence"
    matched: str


# Union patterns. Clinic patterns are taken from detection.PHI_PATTERNS by
# label so the two surfaces cannot drift apart; phone uses the broader
# presence form; long_digit_run is presence's.
_CLINIC = {label: pattern for pattern, label in detection.PHI_PATTERNS}

_PHONE_UNION = r"(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}"
_LONG_DIGIT_RUN = r"\d{7,}"

# Month-name dates (identity_wash_v2 extension; the clinic numeric form above
# is unchanged). False-positive discipline: a month name is matched ONLY in
# its capitalized proper-noun form and ONLY adjacent to a day number (1-31,
# optional ordinal suffix), with an optional 4-digit year (1900-2099). So the
# modal verb "may" and the verb "march" (lowercase), a bare month name
# ("June", a person named April), and "May" opening a sentence with no day
# number next to it never match; a capitalized month directly followed by a
# day number ("May 14 people attended") is genuinely date-shaped on the page
# and is treated as a date — the backstop errs toward redaction there.
# Deliberately excluded: lowercase month names, two-digit years, year-first
# forms, and month/day without a day number.
_MONTH_NAME = (
    r"(?:January|February|March|April|May|June|July|August|September|"
    r"October|November|December|"
    r"Jan\.?|Feb\.?|Mar\.?|Apr\.?|Jun\.?|Jul\.?|Aug\.?|"
    r"Sept\.?|Sep\.?|Oct\.?|Nov\.?|Dec\.?)"
)
_DAY_NUM = r"(?:0?[1-9]|[12][0-9]|3[01])"
_ORDINAL_SUFFIX = r"(?:st|nd|rd|th)?"
_YEAR4 = r"(?:,?\s+(?:19|20)[0-9]{2})?"
_MONTH_FIRST_DATE = rf"{_MONTH_NAME}\s+{_DAY_NUM}{_ORDINAL_SUFFIX}{_YEAR4}"
_DAY_FIRST_DATE = rf"{_DAY_NUM}{_ORDINAL_SUFFIX}\s+{_MONTH_NAME}{_YEAR4}"
_DAY_OF_MONTH_DATE = rf"{_DAY_NUM}{_ORDINAL_SUFFIX}\s+of\s+{_MONTH_NAME}{_YEAR4}"
# Lookarounds rather than \b at the edges: an abbreviated month may end the
# span with its period ("14 Mar."), after which \b would fail.
_MONTH_NAME_DATE = (
    rf"(?<![0-9A-Za-z])(?:{_MONTH_FIRST_DATE}|{_DAY_FIRST_DATE}|"
    rf"{_DAY_OF_MONTH_DATE})(?![0-9A-Za-z])"
)
_DOB_MONTH_NAME_DATE = (
    rf"\b(?i:dob|date of birth)\s*:?\s*(?:{_MONTH_NAME_DATE})"
)

_CLASS_SPECS: tuple[_ClassSpec, ...] = (
    _ClassSpec("dob_labelled_date", "[DOB]", _TIER_LABELLED, "clinic",
               re.compile(_CLINIC["[DOB]"] + "|" + _DOB_MONTH_NAME_DATE)),
    _ClassSpec("mrn_labelled", "[MRN]", _TIER_LABELLED, "clinic",
               re.compile(_CLINIC["[MRN]"])),
    _ClassSpec("patient_name", "[NAME]", _TIER_LABELLED, "clinic",
               re.compile(_CLINIC["[NAME]"])),
    _ClassSpec("email", "[EMAIL]", _TIER_GENERAL, "clinic+presence",
               re.compile(_CLINIC["[EMAIL]"])),
    _ClassSpec("phone", "[PHONE]", _TIER_GENERAL, "clinic+presence",
               re.compile(_PHONE_UNION)),
    _ClassSpec("ssn", "[SSN]", _TIER_GENERAL, "clinic+presence",
               re.compile(_CLINIC["[SSN]"])),
    _ClassSpec("general_date", "[DATE]", _TIER_GENERAL, "clinic",
               re.compile(_CLINIC["[DATE]"] + "|" + _MONTH_NAME_DATE)),
    _ClassSpec("long_digit_run", "[NUMBER]", _TIER_DIGIT_RUN, "presence",
               re.compile(_LONG_DIGIT_RUN)),
)

_SPEC_BY_NAME = {s.name: s for s in _CLASS_SPECS}

#: Documented class table: (class name, source, substitution token).
CLASS_TABLE = tuple((s.name, s.source, s.token) for s in _CLASS_SPECS)


def detect(text: str) -> list[IdentityFinding]:
    """Detect all union classes and resolve overlaps by precedence."""
    if not text or not isinstance(text, str):
        return []
    raw: list[tuple[int, IdentityFinding]] = []
    for spec in _CLASS_SPECS:
        for m in spec.pattern.finditer(text):
            raw.append((spec.tier, IdentityFinding(
                start=m.start(), end=m.end(), class_name=spec.name,
                label=spec.token, source=spec.source, matched=m.group(0),
            )))
    # Precedence: lower tier first; within a tier, longer span first.
    raw.sort(key=lambda tf: (tf[0], -(tf[1].end - tf[1].start), tf[1].start))
    accepted: list[IdentityFinding] = []
    for _tier, f in raw:
        if any(f.start < a.end and a.start < f.end for a in accepted):
            continue
        accepted.append(f)
    accepted.sort(key=lambda f: f.start)
    return accepted


def wash_identity(
    text: str,
    *,
    pseudonymize: bool = False,
    token_map: Optional[OpaqueTokenMap] = None,
) -> tuple[str, list[IdentityFinding]]:
    """
    Substitute detected spans. Plain mode uses the per-class tokens;
    ``pseudonymize=True`` replaces spans with opaque tokens from
    ``token_map`` (a new map is created when none is supplied — pass one in
    to retain it for later rebind).
    """
    if not text or not isinstance(text, str):
        return text, []
    findings = detect(text)
    if pseudonymize and token_map is None:
        token_map = OpaqueTokenMap()
    out = text
    for f in reversed(findings):  # right-to-left keeps earlier spans valid
        replacement = (
            token_map.add(f.matched, f.class_name) if pseudonymize else f.label
        )
        out = out[: f.start] + replacement + out[f.end :]
    return out, findings


def verify_identity_clean(text: str) -> list[IdentityFinding]:
    """
    Re-scan washed output. Opaque wash tokens legitimately present in a
    pseudonymized payload are masked first (their random hex could otherwise
    trip the digit-run class); everything else residual is a finding.
    """
    if not text:
        return []
    masked = WASH_TOKEN_RE.sub("[[WASH_REF]]", text)
    return detect(masked)

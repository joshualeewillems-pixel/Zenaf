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

v3 (founder authorization 2026-12-08): a prose RECOGNITION source
(``recognition.py`` — spaCy ``en_core_web_sm``, pinned, lazily loaded) feeds
additional span classes into the SAME precedence resolution, at tier 1
(general), ranked below pattern spans of equal length so established pattern
behaviour wins ties:

    person_name        | recognition (PERSON)   | [NAME]
    organization       | recognition (ORG)      | [ORG]
    location           | recognition (GPE/LOC)  | [LOCATION]
    entity             | recognition (other named-thing labels) | [ENTITY]
    general_date       | recognition (calendar-shaped DATE/TIME) | [DATE]

Classification uncertainty never blocks substitution: a recognized span is
substituted under whatever class it maps to, and a named-thing entity
outside the named classes takes the neutral ``[ENTITY]`` token. Quantity-
family labels (CARDINAL / ORDINAL / QUANTITY / MONEY / PERCENT) are NOT
ingested: operative quantities are preserved by construction, and the
temporal discipline below governs time quantities.

Temporal discipline (founder rule, binding): recognition DATE/TIME spans are
sub-classified deterministically (see ``_classify_temporal``). Identifying
calendar information (month name, 4-digit year, numeric date) substitutes
as ``[DATE]``. Operative durations and quantities are PRESERVED and
recorded as temporal findings. Ages, tenure, recurring schedules and
unclassifiable temporals are also findings — recorded with their spans,
never indiscriminately substituted, never silently passed without record.

v4 (founder ruling 2026-12-08, on the recognition-before-transformation
probe's evidence): a clock time (H:MM, including ranges) with NO calendar
component is OPERATIVE temporal information, not an identifying calendar
date — it takes the operative-duration discipline (preserved, recorded as
an ``operative_time`` finding, never silently substituted as ``[DATE]``).
The probe showed every operative deadline and start time in two fixtures
tokenized as a date, capping the fidelity of any downstream transformation
at every model size. A clock time carried INSIDE a span that does carry a
calendar component still substitutes with that span — but the loss is not
silent: the substituted clock time is recorded as an
``operative_time_substituted`` finding, so a consumer can see that the
payload no longer carries an operative constraint the source stated.
Deterministic relative representations (offsets from a document-local
anchor) for values that cannot be released absolutely were considered
under the same ruling and DEFERRED: they require splitting recognition
spans and a document-level anchor computation, neither of which exists in
this span discipline, and whether reconstructed-from-anchor values are an
acceptable release is a policy question not yet ruled on.

Name-part propagation (deterministic): within one detection pass, a bare
occurrence of a detected full person name's part is substituted with the
SAME token as the full entity, under the safeguards in ``_propagate_name_parts``
(unambiguous part, guarded common/calendar words need person-reference
context, never into another entity's span). Propagated findings carry
``source="propagation"`` and are distinguishable in coverage from direct
detections. Sharing the token is identity resolution only: substitution
records each occurrence's own surface form in the token map, so the
occurrence-aware restoration (``OpaqueTokenMap.restore``) gives the bare
occurrence back its bare form; only the string-only rebind restores the
canonical full form.

v4 propagation corrections (same probe, same ruling): a part occurrence
immediately followed by an operative discriminator (a trailing letter or
number designator — "Batch B" against a "Batch A" seed) heads a DISTINCT
discriminated entity and never takes the seed's token; token keying
preserves the full discriminated surface. And a recognition class is a
detection label, not established identity: where a bare occurrence's
surface is exactly an unambiguous part of one detected person entity and
person-reference context holds, propagation may displace a conflicting
recognition finding (a month word read as a date; a name part read as a
location) instead of letting the wrong class stand.

v5 (founder direction 2026-12-08, on the three-specimen washing
calibration): five mechanism updates, each the smallest change its
specimen evidence supports, plus an independent coverage-assurance layer
at the gate (``assurance.py``, composed in ``security.py`` — the detector
does not grade its own homework; see that module).

- S1, phone separator tolerance: the union phone pattern's inter-group
  separators are runs of 0–3 characters from the separator set
  (``[-.\\s]`` — whitespace included, so extraction-induced whitespace
  such as a line break inside the separator run is covered) instead of
  v4's single optional character. The measured escape was a
  space-hyphen-space run before the final group, in a wash that RELEASED.
  The 10-digit 3-3-4 shape is unchanged.
- S2, labelled identifiers: a general label-anchored ID class
  (``labelled_id`` / ``[ID]``, tier 0) extends the existing labelled
  machinery (the clinic pattern lives in ``detection.PHI_PATTERNS``
  beside DOB/MRN). The label set is administrative and general — not one
  institution's subsystem. A labelled span takes precedence over the
  generic ``long_digit_run`` tier, so the trace can say an ID was
  present instead of recording an anonymous ``[NUMBER]``.
- S3, address-anchored ZIP coverage: a line-shaped address pattern
  (street line or PO Box, with optional multiline city/state/ZIP
  continuation) substitutes as ``location``; and a ZIP (5 or ZIP+4)
  immediately following an accepted location/address span is absorbed
  into that span. Bare 5-digit runs are still NEVER matched on their
  own — they collide with operative quantities.
- S4, furniture anchoring: the ALL-CAPS surname-first comma form is
  detected as ``person_name`` only with structural or labelled context
  (a name-family label immediately before it on the line, the form
  occupying its own line, a labelled field sharing its line, or its
  line repeating in the document — the furniture signature).
  Capitalization alone never suffices.
- S5, variant-cluster record (STRICTLY OBSERVATIONAL): a deterministic
  post-detection pass clusters the distinct surfaces of the person_name
  and organization classes (same initial, edit distance <= 2) and
  records COUNTS ONLY (clusters, surfaces, occurrences) on the
  detection result and the wash trace. It is a record of possible
  variant correspondence — never identity resolution, never token
  unification: variant surfaces keep their distinct tokens exactly as
  before (founder ruling 2026-12-08 17:41 stands).

v6 (founder direction 2026-12-08 23:06 + 2026-12-09 08:05, on the S6
design establishment and reconciliation): two changes, both inside the
existing span discipline.

- The protected-span registry now GOVERNS PASS 1 as well as remediation
  rounds (reconciliation item F1, adopted as a separately documented
  behaviour delta). The registry — every temporal finding (classifier
  tier) plus every quantity-family recognition span (label-only tier:
  CARDINAL / ORDINAL / QUANTITY / MONEY / PERCENT, previously discarded
  at this point and now emitted on the result as ``quantity_spans``) —
  vetoes pass-1 substitution candidates under the precedence stated in
  ``_registry_veto``: tier-0 labelled identity is never protected
  (P1); a clock time carried inside a substituting calendar span stays
  the one sanctioned exception (P4, ``operative_time_substituted``);
  the shape-only digit-run candidate and general (recognition /
  propagation) candidates veto on any intersection with a protected
  span (the digit-run hole; P2 including its reverse-containment
  rule), while structured pattern-tier matches govern their own
  text against quantity sub-readings and spill-over readings and
  are vetoed only when a classifier-backed temporal span contains
  them; a vetoed candidate is never trimmed (P3). Remediation
  eligibility applies P2 unmodified — see ``iteration.py``.
  Blocked candidates are recorded on the result
  (``registry_blocked``) — counts only reach the trace. This closes the
  measured pass-1 hole in which ``long_digit_run`` substituted a
  >= 7-digit operative quantity by shape alone whenever the recognizer
  had read the same span as a quantity or a temporal. Because the
  filter lives in ``detect_all``, the gate's re-scan applies the same
  reading: a registry-protected span is a recorded finding, not a
  residual. Label-only-tier errors (a distinctive figure is itself
  identifying; a quantity label is not an operative role) are a named
  recalibration measurement, not an assumption.
- ``detect_all`` also retains the pass's RAW candidate spans (before
  precedence resolution) on the result (``raw_candidates``) — the S6
  remediation ledger's boundary-shift analysis needs pass 1's
  suppressed neighbourhood, not only its winners (reconciliation (f)).
  Raw candidates are internal evidence; nothing serializes them.

Iterative remediation itself lives in ``iteration.py`` and engages in
``capability.wash`` between this stage and the security stage; this
module's detection behaviour is otherwise unchanged.

Recognizer absence degrades this module to exactly the v2 pattern union —
and says so: ``detect_all`` reports ``recognizer_available`` on every pass.
Whether an unavailable recognizer may still release material is a POLICY
question (``policy.py`` / ``capability.py``), never a silent fallback here.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from typing import Optional

from . import detection, recognition
from .tokens import OpaqueTokenMap, WASH_TOKEN_RE

#: The plain class tokens this module substitutes ([NAME], [SSN], ...).
_PLAIN_TOKEN_RE = re.compile(r"\[[A-Z][A-Z0-9_]*\]")

IDENTITY_WASH_VERSION = "identity_wash_v6"

#: Detector version history, oldest first. The predecessor stays referenceable
#: so a measurement (e.g. a T1 leakage figure) can name the detector that
#: produced it and results across a version change are never silently
#: conflated. v1: numeric dates only. v2: + month-name date forms (see the
#: month-name block below). v3: + spaCy prose recognition source, temporal
#: sub-classification, and name-part propagation (see the module docstring).
#: v4: operative clock times are findings, not date substitutions, and the
#: two propagation corrections (discriminator guard, conflicting-label
#: displacement) — see the module docstring. v5: phone separator tolerance,
#: the labelled_id class, address-anchored ZIP coverage, furniture anchoring
#: for ALL-CAPS surname-first forms, and the observational variant-cluster
#: record (S1–S5, see the module docstring). v6: the protected-span registry
#: governs pass 1 (F1) and quantity-family spans + raw candidates are
#: emitted for the S6 remediation machinery (see the module docstring).
IDENTITY_WASH_VERSION_HISTORY = (
    "identity_wash_v1",
    "identity_wash_v2",
    "identity_wash_v3",
    "identity_wash_v4",
    "identity_wash_v5",
    IDENTITY_WASH_VERSION,
)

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
    # Pseudonymization key override: when set, the opaque token is minted for
    # this original instead of ``matched``. Name-part propagation uses it so
    # a bare mention ("Marta") resolves to the SAME token as its full entity
    # ("Marta Ellison") — that is identity resolution. Textual restoration
    # is a different operation: the map records this occurrence's own
    # surface (``matched``) as an occurrence of that token, so the
    # occurrence-aware restoration restores "Marta" at this site and the
    # full form only where the full form stood; the string-only rebind
    # restores the canonical full form (see tokens.py).
    token_original: Optional[str] = None
    # S3 absorption bookkeeping (v6): when _absorb_trailing_zips extended
    # this finding's span to swallow a trailing ZIP, the offset where the
    # absorbed tail begins (the finding's pre-absorption end). The
    # registry filter runs before absorption; the remediation fidelity
    # check uses this to judge the core span and the absorbed tail
    # separately — a protected reading OF the ZIP region itself (the
    # recognizer reading "CA 95010" as a date) is a sub-reading of the
    # absorbed text, not independent operative content.
    absorbed_tail_start: Optional[int] = None


@dataclass(frozen=True)
class TemporalFinding:
    """
    A recognized temporal span that is RECORDED, not substituted.

    ``kind`` is one of: ``operative_duration`` (durations / time quantities
    that are the material's operative detail), ``operative_time`` (a clock
    time / time-of-day with no calendar component — operative temporal
    information, v4), ``age``, ``tenure``, ``recurring_schedule``
    (potentially identifying temporal information requiring contextual
    treatment), or ``unclassified_temporal`` (a temporal span the
    deterministic rules could not classify — a finding, never a silent
    pass).

    One kind is the exception to "recorded, not substituted":
    ``operative_time_substituted`` (v4) records a clock time that was
    carried inside a calendar span and therefore DID substitute with it.
    It exists so the loss of an operative constraint is visible in the
    trace rather than silent — a question stripped of its operative
    constraints is not adequately transformed, and this record is how a
    consumer can tell that happened.
    """

    start: int
    end: int
    kind: str
    matched: str


@dataclass(frozen=True)
class VariantClusterRecord:
    """
    One observational variant cluster (v5, S5): distinct detected surfaces
    of one class that MAY be variant spellings of one entity (same initial,
    edit distance <= 2). COUNTS ONLY — the surfaces themselves never enter
    the record or the trace; membership stays in the local token map.

    This record asserts nothing about identity. It exists so a split that
    already happened in detection is visible in the record instead of
    silent. Token unification would be identity resolution and stands
    outside authorization (founder ruling 2026-12-08 17:41).
    """

    class_name: str
    surface_count: int
    occurrence_count: int


@dataclass(frozen=True)
class DetectionResult:
    """One full detection pass: substitutions + temporal record + state."""

    findings: tuple[IdentityFinding, ...]  # spans to substitute, span order
    temporal_findings: tuple[TemporalFinding, ...]  # recorded, preserved
    recognizer_available: bool
    propagation_ambiguous_parts: int = 0  # parts shared by >= 2 entities
    # Observational only (v5, S5): possible variant correspondence among
    # detected surfaces. Never used to merge, key, or substitute anything.
    variant_clusters: tuple[VariantClusterRecord, ...] = ()
    # v6: quantity-family recognition spans (CARDINAL / ORDINAL /
    # QUANTITY / MONEY / PERCENT) — the protected registry's label-only
    # tier. Emitted for the registry (pass-1 filter + remediation
    # eligibility); never substitution findings.
    quantity_spans: tuple[tuple[int, int, str], ...] = ()
    # v6: every candidate span BEFORE precedence resolution (pattern +
    # furniture + recognition; propagation excluded). Internal evidence
    # for the remediation ledger's boundary-shift analysis — the
    # suppressed neighbourhood, not only the winners.
    raw_candidates: tuple[IdentityFinding, ...] = ()
    # v6 (F1): accepted candidates the protected registry vetoed in
    # pass 1. Recorded so the veto is visible (counts reach the trace);
    # their spans stand in the payload as recorded findings, exactly as
    # temporal findings do, and the gate's re-scan reads them the same
    # way — they are not residuals.
    registry_blocked: tuple[IdentityFinding, ...] = ()


@dataclass(frozen=True)
class ProtectedSpan:
    """
    One span of the protected registry (v6, reconciliation (c)).

    ``tier`` is ``"classifier"`` for temporal findings (each classified
    by the deterministic ``_classify_temporal`` rules) and
    ``"label_only"`` for quantity-family recognition spans — a quantity
    label is evidence of an operative SHAPE, not of an operative ROLE,
    and the two tiers must not be conflated. ``kind`` is the temporal
    kind for the classifier tier, ``"quantity"`` for the label-only
    tier.
    """

    start: int
    end: int
    kind: str
    tier: str


def protected_spans(result: DetectionResult) -> tuple[ProtectedSpan, ...]:
    """The protected registry for one detection analysis of a text."""
    spans = [
        ProtectedSpan(t.start, t.end, t.kind, "classifier")
        for t in result.temporal_findings
    ]
    spans.extend(
        ProtectedSpan(start, end, "quantity", "label_only")
        for start, end, _label in result.quantity_spans
    )
    spans.sort(key=lambda s: (s.start, s.end))
    return tuple(spans)


def _registry_veto(
    finding: IdentityFinding,
    tier: int,
    protected: tuple[ProtectedSpan, ...],
    *,
    remediation: bool = False,
) -> bool:
    """
    F1 / reconciliation (c) precedence: does the protected registry veto
    this substitution candidate? Deterministic; coordinates are the
    candidate text's own (pass 1: the original; remediation: original
    coordinates via ``iteration.py``).

    Shared rules:

    - P1: tier-0 labelled identity is never protected — no veto.
    - P4: intersections consisting solely of ``operative_time_substituted``
      spans contained in the candidate are the sanctioned exception —
      no veto.

    Remediation (``remediation=True``) applies disposition (c)'s P2
    unmodified: ANY other intersection vetoes — a residual is an
    emergent reading of substituted text, weaker evidence than the
    registry's reading of the original, and protection defeats it.

    Pass 1 arbitrates within ONE analysis of the original, where the
    deterministic pattern matches are primary readings and the
    registry's spans are simultaneous readings of the same text:

    - the shape-only candidate (``long_digit_run``, tier 2) vetoes on
      ANY intersection — this is the measured hole F1 closes: a
      >= 7-digit run the recognizer read as a quantity or a temporal
      no longer substitutes by shape alone;
    - a recognition/propagation candidate (a general reading) vetoes
      on any intersection (P2, including the reverse-containment gap:
      a broad general reading must not swallow operative content);
    - a structured pattern-tier candidate (phone, email, ssn, date,
      address — the union's deliberate classifications) is vetoed
      only when a CLASSIFIED operative temporal span contains it
      (operative duration/time, age, tenure, recurring schedule —
      the classifier established operative meaning around it). An
      ``unclassified_temporal`` reading is a non-classification and
      does not override a structured classification of the same
      span (the recognizer reading a contiguous 10-digit phone run
      as a date it cannot classify — the union classifies that shape
      as a phone). Quantity readings of the candidate's own text
      (the CARDINAL fragment inside a phone number, the house
      number in an address) are sub-readings of the match itself
      and never veto it, and neither do crossings (the recognizer's
      DATE reading of "CA 94105 today" spilling past an address's
      end): the deterministic match governs its own text.

    P3 throughout: a vetoed candidate is dropped whole, never trimmed.
    """
    if tier == _TIER_LABELLED:
        return False
    intersecting = [
        p for p in protected if finding.start < p.end and p.start < finding.end
    ]
    if not intersecting:
        return False
    if all(
        p.kind == "operative_time_substituted"
        and finding.start <= p.start
        and p.end <= finding.end
        for p in intersecting
    ):
        return False
    if remediation:
        return True
    if tier == _TIER_DIGIT_RUN:
        return True
    if coverage_bucket(finding.source) != "pattern":
        return True
    return any(
        p.tier == "classifier"
        and p.kind not in ("unclassified_temporal", "operative_time_substituted")
        and p.start <= finding.start
        and finding.end <= p.end
        for p in intersecting
    )


#: Coverage grouping for traces: finding source -> coverage bucket.
def coverage_bucket(source: str) -> str:
    if source == "recognition":
        return "recognition"
    if source == "propagation":
        return "propagation"
    return "pattern"


# Union patterns. Clinic patterns are taken from detection.PHI_PATTERNS by
# label so the two surfaces cannot drift apart; phone uses the broader
# presence form; long_digit_run is presence's.
_CLINIC = {label: pattern for pattern, label in detection.PHI_PATTERNS}

# Phone (v5, S1): inter-group separators are runs of 0-3 characters from
# the separator set [-.\s] — the set includes whitespace, so a separator
# run carrying extraction-induced whitespace (a line break, a tab, doubled
# spaces around a hyphen: the measured " - " escape) is covered. The
# 10-digit 3-3-4 shape itself is unchanged from the presence union form.
_PHONE_SEP = r"[-.\s]{0,3}"
_PHONE_UNION = (
    rf"(?:\+?1{_PHONE_SEP})?\(?\d{{3}}\)?{_PHONE_SEP}\d{{3}}"
    rf"{_PHONE_SEP}\d{{4}}"
)
_LONG_DIGIT_RUN = r"\d{7,}"

# Address (v5, S3): a line-shaped postal address — a street line (house
# number + name words + street-type word) or a PO Box line, with an
# optional continuation carrying city, state and ZIP (5 or ZIP+4) on the
# same line or the next (multiline address blocks). The street/box anchor
# is the discipline: no address shape, no match, so operative quantities
# and bare 5-digit runs are never absorbed by this class.
_ADDRESS_NAME_WORD = r"(?:[A-Z][a-z]+|[A-Z]{2,}|[A-Z]\.)"
_ADDRESS_STREET_TYPE = (
    r"(?:Street|St|Avenue|Ave|Road|Rd|Boulevard|Blvd|Drive|Dr|Lane|Ln|"
    r"Court|Ct|Circle|Cir|Way|Place|Pl|Terrace|Ter|Trail|Trl|Highway|Hwy|"
    r"Parkway|Pkwy|Square|Sq)"
)
_ADDRESS_CONTINUATION = (
    rf"(?:,?[ \t]*(?:\n[ \t]*)?{_ADDRESS_NAME_WORD}"
    rf"(?:[ \t]+{_ADDRESS_NAME_WORD}){{0,2}},[ \t]*[A-Za-z]{{2}}"
    rf",?[ \t]+\d{{5}}(?:-\d{{4}})?)"
)
# ALL-CAPS address line (the specimens' provider/furniture form): house
# number + caps words + state + ZIP, no commas, no street-type word. The
# terminal state+ZIP is the anchor — without it this alternative does
# not fire, so caps prose and caps headers are not absorbed.
_ADDRESS_CAPS_LINE = (
    r"\b\d{1,6}[ \t]+(?:[A-Z]{2,}[ \t]+){1,4}[A-Z]{2}"
    r"[ \t]+\d{5}(?:-\d{4})?\b"
)
_ADDRESS = (
    rf"(?:\b\d{{1,6}}[ \t]+(?:{_ADDRESS_NAME_WORD}[ \t]+){{0,3}}"
    rf"{_ADDRESS_STREET_TYPE}\b\.?"
    rf"(?:[ \t]+(?:Apt|Apartment|Suite|Ste|Unit|#)[ \t]*[A-Za-z0-9-]+)?"
    rf"|\bP\.?O\.?[ \t]+Box[ \t]+\d+"
    rf"|{_ADDRESS_CAPS_LINE})"
    rf"(?:{_ADDRESS_CONTINUATION})?"
)
# A ZIP (5 or ZIP+4) immediately following an accepted location/address
# span is absorbed into that span (v5, S3). The gap is a comma and/or
# horizontal whitespace, optionally carrying the two-letter state code
# (either case — the specimens write it both "CA" and "Ca", and one form
# sets a comma after it: "City, Ca, 95076") when the location span ended
# at the city — absorption never reaches across a sentence or a line
# break to grab an unrelated number.
_TRAILING_ZIP_RE = re.compile(
    r",?[ \t]*(?:[A-Za-z]{2},?[ \t]*)?(\d{5}(?:-\d{4})?)(?!\d)"
)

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
    _ClassSpec("labelled_id", "[ID]", _TIER_LABELLED, "clinic",
               re.compile(_CLINIC["[ID]"])),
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
    _ClassSpec("address", "[LOCATION]", _TIER_GENERAL, "pattern",
               re.compile(_ADDRESS)),
    _ClassSpec("long_digit_run", "[NUMBER]", _TIER_DIGIT_RUN, "presence",
               re.compile(_LONG_DIGIT_RUN)),
)

_SPEC_BY_NAME = {s.name: s for s in _CLASS_SPECS}


def class_tier(class_name: str) -> int:
    """Precedence tier of a class (labelled 0 / general 1 / digit-run 2).

    Pattern classes take their spec's tier; recognition and propagation
    classes are general tier. Used by the remediation machinery
    (``iteration.py``) for ledger records and fidelity checks.
    """
    spec = _SPEC_BY_NAME.get(class_name)
    return spec.tier if spec is not None else _TIER_GENERAL

#: Recognition-source classes (v3): (class name, source, substitution token).
_RECOGNITION_CLASSES: tuple[tuple[str, str, str], ...] = (
    ("person_name", "recognition", "[NAME]"),
    ("organization", "recognition", "[ORG]"),
    ("location", "recognition", "[LOCATION]"),
    ("entity", "recognition", "[ENTITY]"),
)
_RECOGNITION_TOKEN = {name: token for name, _src, token in _RECOGNITION_CLASSES}

#: Documented class table: (class name, source, substitution token).
CLASS_TABLE = tuple((s.name, s.source, s.token) for s in _CLASS_SPECS) + tuple(
    (name, source, token) for name, source, token in _RECOGNITION_CLASSES
)

# spaCy label -> washing class for named-thing entities. DATE/TIME go through
# the temporal sub-classification instead; quantity-family labels (CARDINAL,
# ORDINAL, QUANTITY, MONEY, PERCENT) are deliberately NOT ingested as
# substitution findings — operative quantities are preserved by
# construction. Since v6 they are emitted as registry spans instead (see
# _QUANTITY_LABELS and DetectionResult.quantity_spans).
_LABEL_TO_CLASS = {
    "PERSON": "person_name",
    "ORG": "organization",
    "GPE": "location",
    "LOC": "location",
    "NORP": "entity",
    "EVENT": "entity",
    "WORK_OF_ART": "entity",
    "LAW": "entity",
    "PRODUCT": "entity",
    "FAC": "entity",
    "LANGUAGE": "entity",
}

#: Quantity-family recognition labels: the protected registry's
#: label-only tier (reconciliation (c)). Exactly the labels
#: ``_LABEL_TO_CLASS`` deliberately does not ingest.
_QUANTITY_LABELS = frozenset({
    "CARDINAL", "ORDINAL", "QUANTITY", "MONEY", "PERCENT",
})


# ------------------------------------------------------- temporal discipline

_WEEKDAY_RE = re.compile(
    r"\b(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)s?\b"
)
_MONTH_WORD_RE = re.compile(
    r"\b(?:January|February|March|April|May|June|July|August|September|"
    r"October|November|December)\b"
)
_NUMBER_WORD = (
    r"(?:\d+(?:\.\d+)?|one|two|three|four|five|six|seven|eight|nine|ten|"
    r"eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|"
    r"nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)"
)
_TEMPORAL_UNIT_RE = re.compile(
    rf"{_NUMBER_WORD}\s*(minutes?|hours?|days?|weeks?|months?|years?)\b",
    re.IGNORECASE,
)


_CLOCK_TIME_RE = re.compile(r"\b\d{1,2}:\d{2}\b")
# Numeric date form (24/01, 05-06-2024). The lookbehind keeps the tail of
# a clock range ("09:00-13:00" contains "00-13") from matching as a date:
# a digit group immediately preceded by a colon or a digit is part of a
# larger time/number, not the start of a date form.
_NUMERIC_DATE_RE = re.compile(r"(?<![0-9:])\d{1,2}[/-]\d{1,2}(?:[/-]\d{2,4})?\b")


def _classify_temporal(matched: str, following: str) -> tuple[str, str]:
    """
    Deterministic sub-classification of one recognition DATE/TIME span.

    Returns ``("substitute", "general_date")`` for identifying calendar
    information, or ``("finding", kind)`` for a recorded-but-preserved span.
    Rules, applied in order (stated here so the behaviour is arguable):

    1. Recurring schedule — the span says "every ...", names weekdays, or
       carries a recurrence word (each/weekly/daily/monthly/annually):
       a finding, kind ``recurring_schedule``. Checked first so "Friday
       every week" is never mistaken for a calendar date.
    2. Identifying calendar information — a month name or a 4-digit year:
       substitute ``[DATE]``, whatever else the span carries. (A numeric
       date form also substitutes — rule 4 — once a clock time has had
       its say, because the tail of a clock range is shaped like one.)
    3. Operative clock time (v4) — the span's temporal content is a clock
       time (H:MM, including a range such as "09:00-13:00") and it carries
       no numeric date form: a time-of-day functioning as a constraint of
       the undertaking (a deadline, a start time, opening hours) is
       operative temporal information -> finding, kind ``operative_time``,
       taking exactly the operative-duration discipline: preserved where
       the machinery preserves operative temporal information, recorded
       in the trace, never silently substituted as ``[DATE]``. A span
       carrying BOTH a numeric date form and a clock time substitutes
       under rule 4, and ``detect_all`` records the clock time as an
       ``operative_time_substituted`` finding so the loss is visible.
    4. Numeric date form (and no clock time claiming rule 3): substitute
       ``[DATE]``.
    5. Age — "... old" in the span, or a months-quantity (a person's age in
       months is the ordinary prose use): finding, kind ``age``.
    6. Number + time unit: minutes/hours/days/weeks are the operative
       quantities of the material -> finding, kind ``operative_duration``.
       Years: a possessive immediately after the span ("eleven years'")
       marks tenure -> finding, kind ``tenure``; a bare years-quantity is
       likewise age/tenure-shaped rather than a task duration -> ``tenure``.
    7. A bare time-unit word with no quantity ("hours", "all day"): an
       operative duration reference -> ``operative_duration``.
    8. Anything else ("morning", "any week", a bare day number): finding,
       kind ``unclassified_temporal`` — recorded, never silently passed.
    """
    low = matched.lower()
    if (
        re.search(r"\bevery\b", low)
        or _WEEKDAY_RE.search(matched)
        or re.search(r"\b(?:each|weekly|daily|monthly|annually)\b", low)
    ):
        return "finding", "recurring_schedule"
    if _MONTH_WORD_RE.search(matched) or re.search(
        r"\b(?:19|20)\d{2}\b", matched
    ):
        return "substitute", "general_date"
    has_numeric_date = _NUMERIC_DATE_RE.search(matched) is not None
    if _CLOCK_TIME_RE.search(matched) and not has_numeric_date:
        return "finding", "operative_time"
    if has_numeric_date:
        return "substitute", "general_date"
    if re.search(r"\bold\b", low):
        return "finding", "age"
    m = _TEMPORAL_UNIT_RE.search(matched)
    if m:
        unit = m.group(1).lower()
        if unit.startswith(("minute", "hour", "day", "week")):
            return "finding", "operative_duration"
        if unit.startswith("month"):
            return "finding", "age"
        # years
        if following.startswith(("'", "’")):
            return "finding", "tenure"
        return "finding", "tenure"
    if re.search(r"\b(?:hours?|days?|weeks?|months?|years?)\b", low):
        return "finding", "operative_duration"
    return "finding", "unclassified_temporal"


# ------------------------------------------------------- name-part propagation

#: Operative discriminator designator following a name part: a single
#: capital letter with optional digits ("A", "B", "A1") or a digit run
#: ("3", "12"), not itself followed by an alphanumeric (so "AB" opening a
#: word, or a longer token, is not a designator). See the discriminator
#: guard in _propagate_name_parts.
_DISCRIMINATOR_RE = re.compile(r"\s+(?:[A-Z]\d*|\d+)(?![A-Za-z0-9])")

#: Recognition classes a propagation may displace when the conflicting
#: span is exactly an unambiguous person-name part and person-reference
#: context holds: a month word read as a date, a name part read as a
#: location. A detection label is not established identity (v4).
_DISPLACEABLE_CLASSES = ("general_date", "location")

#: Parts that are also common English words or calendar words. A bare
#: occurrence of a guarded part propagates ONLY with person-reference
#: context (see _propagate_name_parts); sentence-initial capitalization
#: alone never suffices for these.
_GUARDED_PARTS = frozenset({
    "january", "february", "march", "april", "may", "june", "july",
    "august", "september", "october", "november", "december",
    "jan", "feb", "mar", "apr", "jun", "jul", "aug", "sep", "sept",
    "oct", "nov", "dec",
    "will", "can", "mark", "bill", "grace", "hope", "faith", "charity",
    "chase", "miles", "summer", "winter", "autumn", "spring", "fall",
    "ray", "art", "guy", "rich", "frank", "earnest", "oscar", "victor",
    "christian", "roman", "paris", "austin", "jordan", "taylor",
})
_TITLE_TOKENS = frozenset({
    "dr", "dr.", "mr", "mr.", "mrs", "mrs.", "ms", "ms.", "miss", "prof",
    "prof.", "patient:", "pt:",
})
_ADDRESS_VERBS = frozenset({
    "told", "asked", "thanked", "emailed", "called", "met", "saw",
    "greeted", "paged", "visited", "phoned", "texted", "wrote",
})


def _person_parts(matched: str) -> list[str]:
    """Name parts of a detected full person name (titles/labels stripped)."""
    tokens = matched.replace(",", " ").split()
    parts: list[str] = []
    for tok in tokens:
        if tok.lower() in _TITLE_TOKENS:
            continue
        cleaned = tok.strip(".'’")
        if cleaned:
            parts.append(cleaned)
    return parts


def _guarded_context_ok(text: str, start: int, end: int, part: str) -> bool:
    """
    Person-reference context for a guarded name part's bare occurrence:
    a possessive ('s) attached, a title immediately before, or an
    address/speech verb within the three preceding tokens. A date context
    (month followed by a day number, or preceded by in/of/during) defeats
    it — that occurrence is the calendar word, not the person.
    """
    after = text[end : end + 12]
    month_parts = {
        "january", "february", "march", "april", "may", "june", "july",
        "august", "september", "october", "november", "december",
        "jan", "feb", "mar", "apr", "jun", "jul", "aug", "sep",
        "sept", "oct", "nov", "dec",
    }
    if part.lower() in month_parts and re.match(r"\s+\d{1,2}\b", after):
        # "April 14" shape: month + day number — the calendar word.
        return False
    before_words = re.findall(r"[A-Za-z]+", text[max(0, start - 40) : start])
    if before_words and before_words[-1].lower() in ("in", "of", "during", "by"):
        return False
    if after.startswith(("'s", "’s")):
        return True
    if before_words and before_words[-1].lower().strip(".") in {
        "dr", "mr", "mrs", "ms", "miss", "prof",
    }:
        return True
    if any(w.lower() in _ADDRESS_VERBS for w in before_words[-3:]):
        return True
    return False


def _propagate_name_parts(
    text: str,
    accepted: list[IdentityFinding],
    person_spans: list[tuple[int, int]],
) -> tuple[list[IdentityFinding], int, list[IdentityFinding]]:
    """
    Deterministic name-part propagation. Seeds are accepted full person
    names (recognition PERSON findings with >= 2 parts). A part carried by
    exactly ONE detected entity may propagate; a part shared by >= 2
    entities is ambiguous — no propagation, counted. Occurrences already
    inside an accepted span or another entity's span never propagate.
    Guarded parts (common/calendar words) additionally require
    person-reference context.

    One displacement is permitted: a recognition-sourced finding whose
    span is exactly the part and whose class is a conflicting non-person
    label — ``general_date`` (a bare month word the recognizer read as a
    date — "thanked April", "April's slides") or ``location`` (a bare
    name part the recognizer read as a place — "has told Marta", v4) —
    yields to propagation when the person-reference context check passes.
    A recognition class is a detection label, not established identity:
    where the surface is exactly an unambiguous part of one detected
    person entity and the context confirms the person reading, the person
    reading governs rather than the wrong class silently standing.
    Without a detected person entity carrying that part, month words are
    never displaced (the adv-03 months substitute as dates, as measured).

    Discriminator guard (v4): a part occurrence immediately followed by
    an operative discriminator — a trailing letter/number designator
    ("Batch B" against a "Batch A" seed, "Ward 4" against "Ward 3") —
    heads a DISTINCT discriminated entity, not a bare mention of the
    seed, and never takes the seed's token. Token keying therefore
    preserves the full discriminated surface. (An occurrence the
    designator continues into the seed's own full surface is the seed's
    full-form mention and is not guarded off.)

    Returns (new findings, ambiguous part count, displaced findings).
    """
    part_to_entities: dict[str, set[int]] = {}
    entity_parts: list[tuple[IdentityFinding, list[str]]] = []
    for idx, f in enumerate(accepted):
        if f.class_name != "person_name" or f.source != "recognition":
            continue
        parts = _person_parts(f.matched)
        if len(parts) < 2:
            continue
        entity_parts.append((f, parts))
        for part in parts:
            part_to_entities.setdefault(part, set()).add(idx)
    if not entity_parts:
        return [], 0, []

    ambiguous = sum(1 for s in part_to_entities.values() if len(s) > 1)

    propagated: list[IdentityFinding] = []
    displaced: list[IdentityFinding] = []
    for idx, (entity, parts) in enumerate(entity_parts):
        for part in parts:
            if len(part) < 3 or len(part_to_entities[part]) > 1:
                continue
            guarded = part.lower() in _GUARDED_PARTS
            for m in re.finditer(
                rf"(?<![A-Za-z]){re.escape(part)}(?![A-Za-z])", text
            ):
                s, e = m.start(), m.end()
                if any(s < p.end and p.start < e for p in propagated):
                    continue
                disc = _DISCRIMINATOR_RE.match(text, e)
                if disc is not None and text[s : disc.end()] != entity.matched:
                    # Discriminated surface ("Batch B" against a "Batch A"
                    # seed): a distinct operative entity — never the
                    # seed's token.
                    continue
                overlapping = [
                    f for f in accepted
                    if s < f.end and f.start < e
                ]
                displace = None
                if overlapping:
                    if (
                        len(overlapping) == 1
                        and overlapping[0].class_name in _DISPLACEABLE_CLASSES
                        and overlapping[0].source == "recognition"
                        and overlapping[0].matched == part
                        and _guarded_context_ok(text, s, e, part)
                    ):
                        displace = overlapping[0]
                    else:
                        continue
                elif any(s < oe and os_ < e for os_, oe in person_spans):
                    continue
                if guarded and displace is None and not _guarded_context_ok(
                    text, s, e, part
                ):
                    continue
                if displace is not None:
                    displaced.append(displace)
                propagated.append(IdentityFinding(
                    start=s, end=e, class_name="person_name", label="[NAME]",
                    source="propagation", matched=m.group(0),
                    token_original=entity.matched,
                ))
    propagated.sort(key=lambda f: f.start)
    return propagated, ambiguous, displaced


# ------------------------------------- v5: ZIP absorption (S3), furniture
# ------------------------------------------------- anchoring (S4), variant
# ------------------------------------------------------- clusters (S5)

def _absorb_trailing_zips(
    text: str, accepted: list[IdentityFinding]
) -> list[IdentityFinding]:
    """
    S3 absorption: extend an accepted location/address finding to swallow
    a ZIP (5 or ZIP+4) that immediately follows it, when the ZIP is not
    already inside another accepted span. The finding's span and matched
    text grow together, so the token map records the whole address as the
    token's original and occurrence-aware restoration stays exact. A ZIP
    with no address anchor in front of it is never touched.
    """
    out: list[IdentityFinding] = []
    for f in accepted:
        if f.class_name in ("location", "address"):
            m = _TRAILING_ZIP_RE.match(text, f.end)
            if m is not None:
                zstart, zend = m.start(1), m.end(1)
                if not any(
                    zstart < o.end and o.start < zend
                    for o in accepted
                    if o is not f
                ):
                    f = IdentityFinding(
                        start=f.start, end=zend, class_name=f.class_name,
                        label=f.label, source=f.source,
                        matched=text[f.start : zend],
                        token_original=f.token_original,
                        absorbed_tail_start=f.end,
                    )
        out.append(f)
    return out


#: The ALL-CAPS surname-first comma form (S4 candidate shape): a caps
#: surname (apostrophes/hyphens allowed), a comma, one or two caps given
#: words, and an optional trailing initial. The given words carry a
#: label-word guard: a furniture field label (DOB, UCI, ...) following
#: the name on the same line is the block's next field, not part of the
#: name — without the guard the candidate would swallow the label and
#: collide with that field's own labelled span. The shape alone is a
#: CANDIDATE — it is promoted to a finding only by the structural
#: context check in _detect_furniture_names. Capitalization alone never
#: suffices.
_CAPS_GIVEN_WORD = r"(?!(?:DOB|UCI|MRN|SSN)\b)[A-Z]{2,}"
_CAPS_COMMA_NAME_RE = re.compile(
    rf"[A-Z][A-Z'’-]{{1,}},\s*{_CAPS_GIVEN_WORD}"
    rf"(?:[ \t]+{_CAPS_GIVEN_WORD})?(?:[ \t]+[A-Z]\.)?"
)
#: A name-family label immediately before the form on the same line.
_FURNITURE_LABEL_RE = re.compile(
    r"(?i)(?:name|consumer|patient|client|member|individual)\s*:\s*$"
)
#: A labelled field sharing the form's line (the furniture block's shape:
#: the name travels with labelled fields — DOB, UCI, dates, IDs).
_FURNITURE_FIELD_RE = re.compile(
    r"(?i)\b(?:dob|date of birth|uci|mrn|ssn|consumer|name|id)\s*[:#]"
)


def _detect_furniture_names(text: str) -> list[tuple[int, IdentityFinding]]:
    """
    S4: ALL-CAPS surname-first forms as person_name findings, anchored on
    structure and labels rather than capitalization (founder qualification
    2026-12-08). A candidate is promoted when ANY of these holds:

    - label-anchored (tier 0): a name-family label ("Consumer:", "Name:",
      ...) immediately precedes it on the same line;
    - line-anchored (tier 1): the form's line, stripped, IS the form
      (it occupies its own line — the page-furniture shape);
    - block-anchored (tier 1): a labelled field (DOB:, UCI#, ...) shares
      the form's line — the identification-block shape;
    - repetition-anchored (tier 1): the form's stripped line repeats in
      the document — furniture repeats; prose does not.

    A caps comma form floating in ordinary prose with none of these
    contexts is NOT promoted here (recognition may still see it; that is
    recognition's own reading, unchanged).
    """
    lines = text.split("\n")
    line_starts: list[int] = []
    pos = 0
    for line in lines:
        line_starts.append(pos)
        pos += len(line) + 1
    stripped_counts = Counter(line.strip() for line in lines if line.strip())

    out: list[tuple[int, IdentityFinding]] = []
    for idx, line in enumerate(lines):
        base = line_starts[idx]
        for m in _CAPS_COMMA_NAME_RE.finditer(line):
            before = line[: m.start()]
            tier: Optional[int] = None
            if _FURNITURE_LABEL_RE.search(before):
                tier = _TIER_LABELLED
            elif line.strip() == m.group(0).strip():
                tier = _TIER_GENERAL
            elif _FURNITURE_FIELD_RE.search(line):
                tier = _TIER_GENERAL
            elif stripped_counts[line.strip()] >= 2:
                tier = _TIER_GENERAL
            if tier is None:
                continue
            out.append((tier, IdentityFinding(
                start=base + m.start(), end=base + m.end(),
                class_name="person_name", label="[NAME]", source="pattern",
                matched=m.group(0),
            )))
    return out


def _levenshtein(a: str, b: str, cap: int = 2) -> int:
    """Edit distance with an early exit above ``cap`` (S5 clustering)."""
    if abs(len(a) - len(b)) > cap:
        return cap + 1
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
        if min(prev) > cap:
            return cap + 1
    return prev[-1]


#: Classes whose detected surfaces the variant-cluster record covers.
_VARIANT_CLUSTER_CLASSES = ("person_name", "organization")


def _variant_clusters(
    findings: list[IdentityFinding],
) -> tuple[VariantClusterRecord, ...]:
    """
    S5 (observational only): cluster the DISTINCT surfaces of each
    covered class — same initial, edit distance <= 2, as measured in the
    calibration — and record counts for clusters of >= 2 surfaces. The
    surfaces themselves never enter the record. Nothing here feeds back
    into detection, keying, or substitution: variants keep distinct
    tokens; this pass only makes the split visible.
    """
    records: list[VariantClusterRecord] = []
    for class_name in _VARIANT_CLUSTER_CLASSES:
        surfaces = Counter(
            f.matched for f in findings if f.class_name == class_name
        )
        keys = sorted(surfaces)
        if len(keys) < 2:
            continue
        parent = {k: k for k in keys}

        def find(x: str) -> str:
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        for i, a in enumerate(keys):
            for b in keys[i + 1 :]:
                if (
                    a[0].lower() == b[0].lower()
                    and _levenshtein(a.lower(), b.lower()) <= 2
                ):
                    parent[find(a)] = find(b)
        groups: dict[str, list[str]] = {}
        for k in keys:
            groups.setdefault(find(k), []).append(k)
        for members in groups.values():
            if len(members) >= 2:
                records.append(VariantClusterRecord(
                    class_name=class_name,
                    surface_count=len(members),
                    occurrence_count=sum(surfaces[s] for s in members),
                ))
    records.sort(key=lambda r: (r.class_name, -r.occurrence_count))
    return tuple(records)


# ------------------------------------------------------------- detection core

# Source rank within a tier: pattern spans win ties over recognition spans,
# which win over propagation spans. (Tier and longer-span still dominate,
# exactly as the established precedence prescribes.)
_SOURCE_RANK = {"pattern": 0, "recognition": 1, "propagation": 2}


def _finding_rank(f: IdentityFinding, tier: int) -> tuple[int, int, int, int]:
    bucket = coverage_bucket(f.source)
    return (tier, -(f.end - f.start), _SOURCE_RANK[bucket], f.start)


def detect_all(text: str) -> DetectionResult:
    """
    One full detection pass over ``text``: pattern union + recognition
    source (when available) + name-part propagation, resolved under the
    precedence discipline, plus the temporal findings record.
    """
    if not text or not isinstance(text, str):
        return DetectionResult((), (), recognition.recognizer_available())
    raw: list[tuple[int, IdentityFinding]] = []
    for spec in _CLASS_SPECS:
        for m in spec.pattern.finditer(text):
            raw.append((spec.tier, IdentityFinding(
                start=m.start(), end=m.end(), class_name=spec.name,
                label=spec.token, source=spec.source, matched=m.group(0),
            )))
    # S4 (v5): structurally/label-anchored furniture forms join the same
    # precedence resolution as every other candidate.
    raw.extend(_detect_furniture_names(text))

    available = recognition.recognizer_available()
    temporal: list[TemporalFinding] = []
    quantity_spans: list[tuple[int, int, str]] = []
    person_spans: list[tuple[int, int]] = []
    if available:
        for ent in recognition.recognize(text):
            if ent.label in ("DATE", "TIME"):
                following = text[ent.end : ent.end + 2]
                action, kind = _classify_temporal(ent.text, following)
                if action == "substitute":
                    raw.append((_TIER_GENERAL, IdentityFinding(
                        start=ent.start, end=ent.end,
                        class_name="general_date", label="[DATE]",
                        source="recognition", matched=ent.text,
                    )))
                    # Visibility (v4): a clock time carried inside this
                    # calendar span substitutes with it, and the payload
                    # loses an operative constraint the source stated.
                    # Record each such clock time so the loss is visible
                    # in the trace, never silent.
                    for cm in _CLOCK_TIME_RE.finditer(ent.text):
                        temporal.append(TemporalFinding(
                            start=ent.start + cm.start(),
                            end=ent.start + cm.end(),
                            kind="operative_time_substituted",
                            matched=cm.group(0),
                        ))
                else:
                    temporal.append(TemporalFinding(
                        start=ent.start, end=ent.end, kind=kind,
                        matched=ent.text,
                    ))
                continue
            class_name = _LABEL_TO_CLASS.get(ent.label)
            if class_name is None:
                # Quantity-family labels: never substitution findings —
                # operative quantities are preserved by construction.
                # v6: the spans are EMITTED (label-only registry tier)
                # instead of discarded, so the protected registry can
                # govern shape-only candidates over them (F1).
                if ent.label in _QUANTITY_LABELS:
                    quantity_spans.append((ent.start, ent.end, ent.label))
                continue
            if ent.label == "PERSON":
                person_spans.append((ent.start, ent.end))
            raw.append((_TIER_GENERAL, IdentityFinding(
                start=ent.start, end=ent.end, class_name=class_name,
                label=_RECOGNITION_TOKEN[class_name], source="recognition",
                matched=ent.text,
            )))

    raw_candidates = tuple(f for _tier, f in raw)
    raw.sort(key=lambda tf: _finding_rank(tf[1], tf[0]))
    accepted: list[IdentityFinding] = []
    tier_of: dict[int, int] = {}
    for _tier, f in raw:
        if any(f.start < a.end and a.start < f.end for a in accepted):
            continue
        accepted.append(f)
        tier_of[id(f)] = _tier

    # F1 (v6): the protected registry governs pass 1. The registry is
    # computed from THIS analysis of the text (temporal findings +
    # quantity spans); vetoed candidates are recorded, never trimmed,
    # and stand as findings rather than substitutions.
    registry = protected_spans(DetectionResult(
        findings=(), temporal_findings=tuple(temporal),
        recognizer_available=available, quantity_spans=tuple(quantity_spans),
    ))
    registry_blocked: list[IdentityFinding] = []
    if registry:
        kept: list[IdentityFinding] = []
        for f in accepted:
            if _registry_veto(f, tier_of[id(f)], registry):
                registry_blocked.append(f)
            else:
                kept.append(f)
        accepted = kept

    propagated, ambiguous, displaced = _propagate_name_parts(
        text, accepted, person_spans
    )
    if displaced:
        displaced_ids = {id(f) for f in displaced}
        accepted = [f for f in accepted if id(f) not in displaced_ids]
    for f in propagated:
        if any(f.start < a.end and a.start < f.end for a in accepted):
            continue
        if registry and _registry_veto(f, _TIER_GENERAL, registry):
            registry_blocked.append(f)
            continue
        accepted.append(f)
    # S3 (v5): absorb a trailing ZIP into an accepted location/address
    # span before anything is substituted.
    accepted = _absorb_trailing_zips(text, accepted)
    accepted.sort(key=lambda f: f.start)
    temporal.sort(key=lambda t: t.start)
    return DetectionResult(
        findings=tuple(accepted),
        temporal_findings=tuple(temporal),
        recognizer_available=available,
        propagation_ambiguous_parts=ambiguous,
        variant_clusters=_variant_clusters(accepted),
        quantity_spans=tuple(quantity_spans),
        raw_candidates=raw_candidates,
        registry_blocked=tuple(registry_blocked),
    )


def detect(text: str) -> list[IdentityFinding]:
    """Detect all classes and resolve overlaps by precedence."""
    return list(detect_all(text).findings)


def temporal_findings(text: str) -> list[TemporalFinding]:
    """The temporal record for ``text`` (recorded spans, not substitutions)."""
    return list(detect_all(text).temporal_findings)


def substitute_findings(
    text: str,
    findings: list[IdentityFinding] | tuple[IdentityFinding, ...],
    *,
    pseudonymize: bool = False,
    token_map: Optional[OpaqueTokenMap] = None,
) -> str:
    """
    Apply substitution findings to ``text``.

    Two passes: minting/recording runs in material (ascending span) order
    so the token map's occurrence records pair with the payload's token
    occurrences in order; the substitution itself runs right-to-left so
    earlier spans stay valid. In pseudonymized mode every finding records
    its own surface form (``matched``) as an occurrence of the token minted
    for its key original (``token_original or matched``) — that record is
    what lets occurrence-aware restoration restore each occurrence's own
    expression later.
    """
    ordered = sorted(findings, key=lambda f: f.start)
    replacements: dict[int, str] = {}
    for f in ordered:
        if pseudonymize:
            assert token_map is not None
            replacements[id(f)] = token_map.add(
                f.token_original or f.matched, f.class_name, surface=f.matched
            )
        else:
            replacements[id(f)] = f.label
    out = text
    for f in reversed(ordered):
        replacement = replacements[id(f)]
        out = out[: f.start] + replacement + out[f.end :]
    return out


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
    result = detect_all(text)
    if pseudonymize and token_map is None:
        token_map = OpaqueTokenMap()
    out = substitute_findings(
        text, result.findings, pseudonymize=pseudonymize, token_map=token_map
    )
    return out, list(result.findings)


def verify_identity_clean(text: str) -> list[IdentityFinding]:
    """
    Re-scan washed output. Tokens legitimately present in a washed payload
    are masked first: opaque wash tokens (their random hex could otherwise
    trip the digit-run class) and the plain class tokens ([SSN], [DOB],
    ...) — at v3 the recognizer otherwise reads the letter sequence inside
    a class token as an organization, i.e. it flags the capability's own
    substitution as residue. Everything else residual is a finding.
    """
    if not text:
        return []
    masked = WASH_TOKEN_RE.sub("[[WASH_REF]]", text)
    masked = _PLAIN_TOKEN_RE.sub(" token ", masked)
    return detect(masked)

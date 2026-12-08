"""Narrative Steward — recognition: the missing caller (Gate B).

The Steward's interpretive machinery was built and never invoked:
the lens canon (``lenses.py``) carries observable fit signals and
cautions and nothing proposes a fitting; ``correspondence`` accepts
explicit evidence refs from a caller that did not exist. This
module is that caller — one recognition pass with four outlets, all
writing proposals through the store's existing transitions and
nothing else. Pair assessment is not among its machinery: Outlet C
consumes ``discovery``'s candidate set (see its bullet below), so
emergent discovery remains the single assessor of thread pairs.

- **Outlet A — progressions.** One thread's evidence, ordered, is
  tested by deterministic gates (G1–G4 below) and, only when every
  gate passes, by at most one generation through the injected
  ``generate_fn`` seam (derivation's idiom). A surviving candidate
  is proposed as a ``ThreadReading`` (author ``steward``, status
  ``proposed``, progression ``unknown`` — no lens named, no
  position claimed) whose structured payload is the sequence
  itself: steps that observe, one labelled development claim, both
  rival explanations, any contradiction the record carries, and a
  coverage note.
- **Outlet B — fittings.** Deterministic, generation-free: a canon
  lens is proposed when at least two of its fit signals match
  distinct evidence points (F1). Competing lenses are proposed
  together, unranked — the canon carries no scores and neither
  does this module. Durable rejection is the store's own rule
  (``set_fitting``, Phase 4 T2): recognition never passes
  ``reopen_of``; a refused fitting surfaces here as abstention
  (F2).
- **Outlet C — correspondences.** Deterministic tension detection
  (C1) over DISCOVERY's pair assessment, consumed not re-run:
  ``discovery.discover`` supplies the candidate pairs, their
  shared refs, rarity scores, and coverage dedupe (so a pair a
  discovery proposal already covers never surfaces here) — read
  over the established thread set §1 preserved for this outlet —
  and this outlet adds only what discovery lacks — the opposition
  test (two threads sharing an entity ref whose change records
  stand in opposition). Generation for this outlet has its OWN
  switch (``ZENAF_RECOGNITION_CORRESPONDENCE_GEN``, default off):
  with it off, detection runs and records its result in the
  result object — and generates nothing, proposes nothing. With
  it on, at most one generation per pass proposes the structure,
  and recognition validates substantive limitations before the
  call (C2); ``propose_correspondence`` re-enforces its own
  abstentions.
- **Outlet D — card sections (Story-First Phase 1B).** A thread's
  structural abstraction: a reading whose payload carries the
  personal card's sections — ``structure`` (roles, relationships,
  conflicts, reversals, sacrifices, consequences, changes over
  time; every entry citing its evidence refs), ``distinctions``
  (what the narrative is not), and ``tags`` — alongside the
  existing tensions, open questions, and milestones. A
  deterministic pre-filter runs first (S1 multiplicity, S2
  detectable structural material, S3 dedup against the thread's
  own card readings): card-shaped structure is detectable in the
  evidence without any model call, and when the pre-filter fails
  nothing is generated. Generation has its OWN switch
  (``ZENAF_RECOGNITION_CARD_SECTIONS_GEN``, default off) on the
  correspondence precedent: with it off, the pre-filter runs and
  records its result — and generates nothing, proposes nothing.
  The reading lands through ``propose_reading`` at ``proposed``
  standing, seat-less, like all derivation: a card's structure is
  an interpretation, never a fact about the visitor, and no
  verdict path is touched.

Assessment is pure: :func:`assess_thread`, :func:`assess_pairs`,
and :func:`assess_card_sections` write nothing and return a
result object. Only :func:`propose_all` writes, and only through
``propose_reading``, ``set_fitting``, and
``propose_correspondence``. Abstention is the default at every
outlet and writes nothing: a pass that proposes nothing is a
complete, successful pass.

Generation abstention records (founder ruling 2026-12-07) are
the one expenditure exception, and they keep the same shape: the
assess functions only REPORT a decline (or a substantive
validation rejection) on the result object, keyed to the
assessment's four identity dimensions — evidence signature,
non-evidence context digest, instruction identity, backend
capability — and :func:`run_recognition_pass`, which alone owns
the budgets and therefore knows whether a real call occurred,
writes the record through the store. A standing record abstains
its outlet before spend on exactly the conditions that produced
it; any dimension moving yields a different key and the
assessment re-opens. The records are system-authored operational
state: no evidence, proposal, standing, review, read-model,
dismissal, or training path reads them — only the three
generation call sites that write them.

The identity dimensions are EFFECTIVE, not nominal (founder
correction 2026-12-07): the capability dimension carries the
dispatch's effective generation configuration, derived from the
request construction itself, and the instruction dimension is
mechanically composed from the outlet's version constant (kept
for provenance) plus a digest of the operative prompt assembly
rendered over canonical sample inputs — so a change to the
templates, the evidence rendering, or its truncation moves the
identity without anyone remembering to bump a version. And a
record is written only for an outcome a NORMALLY COMPLETED
generation produced: the dispatch carries the provider's finish
reason through to the classification seam, which evaluates the
completion metadata before the content — an explicit decline is
a genuine abstention; empty content, truncation, filtering,
refusal, malformed output, and unverified completion are
technical failures, never recorded as abstentions.

Technical failures ARE recorded (extension, founder ruling
2026-12-07) — as their own class in the same record, under the
same condition key, with retry state: per-pass caps bound
expenditure in rate but not duration, so a window whose
generation persistently fails technically would otherwise be
re-bought on every sweep forever. A technical-failure record
suppresses nothing: the standing check is three-way (suppressed
/ retry-gated / clear), retries wait out an increasing delay
(floored at any retry guidance the provider returned), and
after a finite configurable run of consecutive failures
automatic retries suspend under that key — the assessment's
status stays INCOMPLETE, never a decline. Refusals and filtering
are deterministic for identical inputs and never become
retry-eligible under the same key. A completed assessment —
candidate, abstention, or validation failure — ends the failure
run. Budget exhaustion remains unrecorded: no call occurred, so
no outcome exists.

Boundaries, inherited and re-stated so they are checkable here:

- Consent and eligibility are not re-implemented. The pass runs
  inside the sweep's existing consent gate (see ``sweep.py``);
  evidence considered is only evidence already attached to threads
  in the store — already consent-gated, tier-E, and
  eligibility-filtered at derivation time. When an erasure
  tombstone stands, recognition additionally excludes evidence
  rows at or before the boundary from every window and every
  generation input (fail closed, the conservative reader-side
  complement to D2's write-time funnels).
- No generation backend is resolved here. ``generate_fn`` is
  injected; when it is None, generation-dependent steps abstain.
  This module imports no generation machinery, no conversation
  path (reply/service/encounter/meeting), no signals store, and
  no review/intake filing path — derivation's separation. The
  production hand-off lives with the caller: the sweep resolves
  the backend the way derivation resolves its own (derivation's
  ``_resolve_generate_fn``) and injects the result at its
  recognition call site, inside the same consent gate.
- Evidence text is prompt context, never stored (derivation's
  rule); the store's rows carry a note, an entity ref, and a
  timestamp, and the generation input is assembled from exactly
  those — a row with no words renders as a record with no words.
- Ordering is the store's evidence order: rows attach under one
  lock in the order their origin records were derived, and
  ``evidence_for`` returns them in that order. Derivative
  timestamps (a reading's, a proposal's) never order a sequence.

Switches (read per call, so tests flip them with ``setenv``):

- ``ZENAF_RECOGNITION`` — master switch for the pass, default ON
  since the 2026-12-07 reconciliation (established functionality;
  the sweep's per-visitor consent gate governs the pass itself).
  Explicitly off ⇒ the sweep behaves exactly as it did before this
  module.
- ``ZENAF_RECOGNITION_CORRESPONDENCE_GEN`` — Outlet C generation
  only, default OFF, independent of the progression path.
- ``ZENAF_RECOGNITION_CARD_SECTIONS_GEN`` — Outlet D generation
  only, default OFF, independent of every other outlet: enabling
  it enables neither progression nor correspondence generation.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any, Callable

from .correspondence import propose_correspondence
from .derivation import (
    correspondence_signature_from_fields,
    fitting_signature_from_keys,
    production_capability_label,
    provider_retry_guidance_seconds,
)
from .models import (
    GENERATION_STANDING_CLEAR,
    GENERATION_STANDING_RETRY_GATED,
    GENERATION_STANDING_SUPPRESSED,
    GenerationStanding,
)
from .discovery import _live_threads, _thread_ref_map, discover
from .lenses import LENSES, NarrativeLens, get_lens
from .models import ThreadChange, ThreadEvidence
from .store import NarrativeStore

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants — the gates, as data
# ---------------------------------------------------------------------------

#: Threads the recognition pass surveys: ongoing stories. Nascent
#: threads are proposals themselves; finished threads are closed.
PASS_THREAD_STATUSES: tuple[str, ...] = ("active", "dormant")

#: Whole-record bound: the thread's most recent evidence rows, plus
#: ALL its change records. The bound is stated in every candidate's
#: coverage note, never silently applied.
MAX_EVIDENCE_WINDOW = 40

#: G1 — multiplicity and separation.
MIN_PROGRESSION_POINTS = 3
MIN_PROGRESSION_DAYS = 2

#: Change kinds that count as intervening movement for G2. A
#: verdict on thread evidence reaches the store as one of these
#: (the Phase 3 detectors record claim verdicts as extended /
#: contradicted changes), so the verdict branch of G2 reads the
#: same rows.
_MOVEMENT_KINDS: tuple[str, ...] = ("milestone", "extended")
_MOVEMENT_STATUSES: tuple[str, ...] = ("proposed", "confirmed")

#: Caps per pass per user (enforced by run_recognition_pass's
#: budgeted wrappers; a single assess call generates at most once).
MAX_PROGRESSION_GENERATIONS_PER_PASS = 2
MAX_CORRESPONDENCE_GENERATIONS_PER_PASS = 1
MAX_CARD_SECTION_GENERATIONS_PER_PASS = 1

#: F1 — a lens needs this many fit signals, each matched to a
#: DISTINCT evidence point.
MIN_FIT_SIGNALS = 2

#: C2 — limitations shorter than this are not substantive.
MIN_LIMITATIONS_CHARS = 20

#: The reading-payload kind marking a progression candidate.
PROGRESSION_READING_KIND = "progression_candidate"

#: The reading-payload kind marking a card-section candidate
#: (Outlet D). The card view surfaces the payload's ``structure``
#: / ``distinctions`` / ``tags`` keys; the kind marker is what the
#: S3 dedup scans for.
CARD_SECTIONS_READING_KIND = "card_sections"

#: S1 — multiplicity and separation for a card abstraction (the
#: G1 values, independently tunable: one mention is not a
#: structure, and a structure spans more than a day).
MIN_CARD_SECTION_POINTS = 3
MIN_CARD_SECTION_DAYS = 2

#: The structure block's fields (design Rev 2, Step 2): the shape
#: of a narrative, each field a list of evidence-cited entries.
STRUCTURE_FIELDS: tuple[str, ...] = (
    "roles",
    "relationships",
    "conflicts",
    "reversals",
    "sacrifices",
    "consequences",
    "changes_over_time",
)

#: Change kinds that are themselves structural material for S2 —
#: recorded movement of any shape (an extension, a contradiction,
#: a milestone, a reopening) is a change over time in the record.
_STRUCTURAL_CHANGE_KINDS: tuple[str, ...] = (
    "extended",
    "contradicted",
    "milestone",
    "reopened",
)

#: Opposed change shapes for C1: one thread's movement against the
#: other's reversal or reopening.
_OPPOSED_PAIRS: tuple[tuple[str, str], ...] = (
    ("extended", "contradicted"),
    ("milestone", "reopened"),
)

#: Coverage-note omission classes that always hold of a candidate:
#: the record it did NOT rest on, stated so the silence is
#: inspectable (proposal §3).
_STANDING_OMISSIONS: tuple[str, ...] = (
    "dramatization-tier material (inadmissible as evidence by type)",
    "pre-consent activity never derived",
    "claims excluded post-erasure (Option B)",
)

#: Per-outlet instruction versions (founder ruling 2026-12-07):
#: the human-readable half of the instruction dimension of the
#: generation-abstention condition key, on the
#: SYNOPSIS_INSTRUCTION_VERSION precedent. They are preserved
#: for provenance — a record names the instruction lineage it
#: was written under — but they are NOT the identity mechanism:
#: the dimension's value is mechanically composed by
#: :func:`_instruction_identity` from the constant plus a digest
#: of the operative prompt assembly, so a prompt edit moves the
#: identity whether or not anyone bumps the constant. Bump the
#: constant when a prompt's INTENT changes, for the record's
#: readability; never rely on the bump for correctness.
PROGRESSION_INSTRUCTION_VERSION = "recognition-progression-v1"
CORRESPONDENCE_INSTRUCTION_VERSION = "recognition-correspondence-v1"
CARD_SECTIONS_INSTRUCTION_VERSION = "recognition-card-sections-v1"

#: Generation outcome classes (founder ruling 2026-12-07, as
#: corrected the same day). A genuine abstention (the backend
#: explicitly declined, in a normally completed generation) and
#: a substantive validation rejection (a normally completed
#: generation the deterministic discipline refused) both confer
#: expenditure protection under unchanged conditions, recorded
#: under their own class — neither masquerades as the other.
#: Malformed output and technical failure are the classes of an
#: assessment that never successfully completed — garbled
#: output, empty content, a truncated or filtered or refused
#: generation, an unverified completion: they must not be
#: SUPPRESSED (see :func:`_generation_outcome` for the boundary,
#: and the completion gate at each call site, which evaluates
#: the provider's finish reason before any content is
#: interpreted), and since the technical-failure extension
#: (founder ruling 2026-12-07) they are recorded under the
#: technical-failure class with a failure shape, gated by the
#: retry discipline rather than by suppression.
GEN_OUTCOME_ABSTENTION = "abstention"
GEN_OUTCOME_VALIDATION_FAILURE = "validation_failure"
GEN_OUTCOME_MALFORMED = "malformed"
GEN_OUTCOME_TECHNICAL = "technical_failure"

#: Technical failure shapes (the store's
#: GENERATION_FAILURE_SHAPES vocabulary, named here at the
#: classification seam): why an attempt did not complete.
FAILURE_SHAPE_PROVIDER_ERROR = "provider_error"
FAILURE_SHAPE_EMPTY = "empty_response"
FAILURE_SHAPE_TRUNCATION = "truncation"
FAILURE_SHAPE_FILTERING = "filtering"
FAILURE_SHAPE_REFUSAL = "refusal"
FAILURE_SHAPE_MALFORMED = "malformed_output"
FAILURE_SHAPE_UNVERIFIED = "unverified_completion"
FAILURE_SHAPE_ABNORMAL = "abnormal_completion"

#: The finish reason that proves a NORMALLY COMPLETED
#: generation on the OpenAI-compatible wire the dispatch uses.
#: Only under this completion state may an outcome be recorded:
#: every other reported state (length, content_filter, …) is an
#: abnormal ending, and an unreported state is an unverified
#: completion — neither can evidence a genuine abstention.
NORMAL_COMPLETION = "stop"


# ---------------------------------------------------------------------------
# Switches
# ---------------------------------------------------------------------------


def _switch_enabled(name: str) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return False
    return raw.strip().lower() in ("1", "true", "yes", "on")


def recognition_enabled() -> bool:
    """Master switch for the recognition pass (default ON).

    The Slice A switch idiom (``candidates.py``), with the default
    originally inverted per the Gate B brief: unset meant off, so
    the sweep behaved as before until the switch was deliberately
    set. It was set on staging in November 2026 and the pass has
    run in ordinary use since; the deployment-configuration
    reconciliation (2026-12-07) classifies it as established
    functionality, so the default is now ON and an explicit env
    value still wins. The flip cannot bypass visitor consent: the
    sweep re-checks the visitor's steward-derivation consent
    before every recognition pass, so the pass runs only for
    consenting visitors regardless of this switch.
    """
    raw = os.environ.get("ZENAF_RECOGNITION")
    if raw is None:
        return True
    return raw.strip().lower() in ("1", "true", "yes", "on")


def correspondence_generation_enabled() -> bool:
    """Outlet C's OWN generation switch (default OFF).

    Independent of the progression path by design: enabling
    progression generation never enables correspondence
    generation. Live enablement is a separate founder decision
    with its own spending boundary. The 2026-12-07 reconciliation
    classifies the generation outlets as consent-gated mechanisms:
    they generate over a visitor's derived narrative material and
    can only ever run inside the consent-gated recognition pass,
    and their defaults stay OFF so generation (and its spend) is
    never a fresh deployment's default behaviour — enablement
    remains a deliberate operator decision layered over visitor
    consent.
    """
    return _switch_enabled("ZENAF_RECOGNITION_CORRESPONDENCE_GEN")


def card_sections_generation_enabled() -> bool:
    """Outlet D's OWN generation switch (default OFF).

    Independent of every other outlet by design, on the
    correspondence precedent: enabling progression or
    correspondence generation never enables card-section
    generation, and live enablement is a separate founder
    decision with its own spending boundary. Classified a
    consent-gated mechanism by the 2026-12-07 reconciliation, on
    the same terms as Outlet C: default OFF, deliberate enablement
    only, and runnable only inside the consent-gated pass.
    """
    return _switch_enabled("ZENAF_RECOGNITION_CARD_SECTIONS_GEN")


# ---------------------------------------------------------------------------
# Result types — assessment returns objects, never rows
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ProgressionCandidate:
    """One validated progression for one thread, ready to propose."""

    thread_id: str
    #: The ThreadReading payload (proposal §4 schema, plus the
    #: sequence signature G4 dedupes on).
    reading: dict
    #: Thread-evidence row ids the reading cites, in step order.
    evidence_refs: tuple[str, ...]
    gate_trace: tuple[str, ...] = ()


@dataclass(frozen=True)
class FittingCandidate:
    """One lens proposed for one thread, with its matched signals."""

    thread_id: str
    lens_id: str
    evidence_refs: tuple[str, ...]
    #: (fit signal text, evidence row id) — the matched signals
    #: travel with the candidate so the review surface can show
    #: WHY this lens was suggested; the lens's cautions and source
    #: note ride along verbatim from the canon.
    matched_signals: tuple[tuple[str, str], ...]
    cautions: tuple[str, ...] = ()
    source_note: str = ""


@dataclass(frozen=True)
class CorrespondenceDetection:
    """One deterministic tension pair (Outlet C, pre-generation).

    A detection is not a candidate: it becomes one only when
    generation (behind its own switch) produces a validated
    structure for it. Detections are reported even when generation
    is off, so the deterministic half of the outlet is inspectable.
    """

    thread_a_id: str
    thread_b_id: str
    shared_entity_refs: tuple[str, ...]
    opposed_kinds: tuple[str, str]
    score: float
    evidence_refs: tuple[str, ...]


@dataclass(frozen=True)
class CorrespondenceCandidate:
    """One validated correspondence structure, ready to propose."""

    thread_ids: tuple[str, str]
    evidence_refs: tuple[str, ...]
    structural_tension: str
    proposed_relationship: str
    limitations: str
    candidate_metaphor: str | None = None
    mapping: dict | None = None


@dataclass(frozen=True)
class CardSectionCandidate:
    """One validated card abstraction for one thread (Outlet D).

    ``reading`` is the ThreadReading payload: the card sections
    (``structure`` / ``distinctions`` / ``tags``) alongside the
    existing tensions, open questions, and milestones, plus the
    kind marker, the sections signature S3 dedupes on, and the
    coverage note.
    """

    thread_id: str
    reading: dict
    #: Thread-evidence row ids the structure entries cite, in
    #: window order — the reading's evidence refs.
    evidence_refs: tuple[str, ...]
    gate_trace: tuple[str, ...] = ()


@dataclass(frozen=True)
class AbstentionReport:
    """One generation outcome reported by an assess function.

    Carries everything the pass needs to write the outcome
    record — the outlet, the four identity dimensions, and the
    outcome class — and nothing else: no evidence content, no
    generated text. A report is not a record: the pass writes it
    only when its budget proves a real call occurred (a budget
    wrapper's synthetic NONE reports identically and is dropped,
    so budget exhaustion — no attempted assessment — records
    nothing, technical failures included).
    """

    outlet: str
    condition_key: str
    evidence_signature: str
    context_digest: str
    instruction_version: str
    capability: str
    #: The store's outcome class: GEN_OUTCOME_ABSTENTION,
    #: GEN_OUTCOME_VALIDATION_FAILURE, or GEN_OUTCOME_TECHNICAL.
    outcome: str
    #: For a technical failure, its shape (the store's
    #: GENERATION_FAILURE_SHAPES vocabulary); "" otherwise.
    failure_shape: str = ""
    #: For a technical failure, retry guidance the provider
    #: returned with the failure (seconds), when it returned any.
    retry_guidance_seconds: float | None = None


@dataclass(frozen=True)
class CompletionReport:
    """One COMPLETED assessment (a candidate was produced),
    reported by an assess function so the pass can end the
    condition key's technical-failure run.

    Carries only the outlet and the key: a completion is not an
    outcome record and writes nothing of its own — the pass
    clears the key's failure state if one stands (the failure
    history remains in the record as operational history), and
    does nothing at all when none stands.
    """

    outlet: str
    condition_key: str


@dataclass
class RecognitionResult:
    """The outcome of one assessment or pass. Never a stored row."""

    candidates: list = field(default_factory=list)
    detections: list[CorrespondenceDetection] = field(default_factory=list)
    threads_examined: int = 0
    pairs_examined: int = 0
    generation_calls: int = 0
    #: Gate traces and abstention reasons, in order. A run that
    #: proposes nothing still explains itself.
    notes: list[str] = field(default_factory=list)
    #: Generation outcomes reported by the assess functions, for
    #: the pass to record (see AbstentionReport). Never candidates.
    abstention_reports: list[AbstentionReport] = field(default_factory=list)
    #: Completed assessments (candidates produced), for the pass
    #: to clear any standing technical-failure run on their keys
    #: (see CompletionReport).
    completion_reports: list[CompletionReport] = field(default_factory=list)

    @property
    def abstained(self) -> bool:
        """True when the assessment produced nothing proposable."""
        return not self.candidates

    def to_dict(self) -> dict[str, Any]:
        return {
            "candidates": len(self.candidates),
            "detections": len(self.detections),
            "threads_examined": self.threads_examined,
            "pairs_examined": self.pairs_examined,
            "generation_calls": self.generation_calls,
            "notes": list(self.notes),
        }


# ---------------------------------------------------------------------------
# Deterministic text matching (relevance.py idiom — local copies, so
# recognition stays readable without the derivation pipeline)
# ---------------------------------------------------------------------------

_TOKEN_RE = re.compile(r"[a-z][a-z0-9']+")
_MIN_TOKEN_LEN = 4
_TOKEN_COHESION_MIN = 2

_STOPWORDS = frozenset(
    {
        "about", "above", "across", "after", "again", "against", "also",
        "among", "another", "around", "because", "been", "before",
        "being", "below", "between", "both", "came", "come", "does",
        "doing", "done", "down", "each", "even", "ever", "every",
        "from", "have", "having", "here", "into", "just", "like",
        "made", "make", "many", "more", "most", "much", "must",
        "never", "only", "other", "ought", "over", "same", "such",
        "than", "that", "their", "them", "then", "there", "these",
        "they", "this", "those", "through", "under", "upon",
        "very", "want", "well", "were", "what", "when", "where",
        "which", "while", "will", "with", "within", "would",
        "your", "yours",
    }
)


def _stem(token: str) -> str:
    t = token.rstrip("'")
    for suffix in ("ingly", "edly", "ing", "ed", "es", "s"):
        if t.endswith(suffix) and len(t) - len(suffix) >= 3:
            return t[: -len(suffix)]
    return t


def _tokens(text: str) -> set[str]:
    out: set[str] = set()
    for raw in _TOKEN_RE.findall((text or "").lower()):
        if len(raw) < _MIN_TOKEN_LEN or raw in _STOPWORDS:
            continue
        out.add(_stem(raw))
    return out


# ---------------------------------------------------------------------------
# Window assembly — the whole-record bound, barrier-aware
# ---------------------------------------------------------------------------


def _barrier_cutoff(store: NarrativeStore, user_id: str) -> str | None:
    """The user's erasure boundary (ISO), or None when none stands."""
    try:
        tombstone = store.get_erasure_tombstone(user_id)
    except Exception:
        logger.exception("recognition: tombstone read failed; failing closed")
        return "9999"  # fail closed: everything is at-or-before this
    if not tombstone:
        return None
    return str(tombstone.get("erased_at") or "") or None


def _thread_window(
    store: NarrativeStore, user_id: str, thread_id: str, cutoff: str | None
) -> tuple[list[ThreadEvidence], list[ThreadChange], int]:
    """(window rows in order, changes, rows excluded by the barrier).

    The window is the thread's most recent ``MAX_EVIDENCE_WINDOW``
    evidence rows, in the store's evidence order. Changes are the
    thread's full change record (the bound covers evidence rows;
    changes are few and all are read).
    """
    rows = store.evidence_for(user_id, thread_id)
    excluded = 0
    if cutoff is not None:
        kept = [r for r in rows if (r.created_at or "") > cutoff]
        excluded = len(rows) - len(kept)
        rows = kept
    window = rows[-MAX_EVIDENCE_WINDOW:]
    changes = store.changes_for(user_id, thread_id)
    return window, changes, excluded


def _coverage_note(
    window: list[ThreadEvidence], *, truncated: bool, barrier_excluded: int
) -> dict:
    omitted = list(_STANDING_OMISSIONS)
    if truncated:
        omitted.append(
            f"evidence older than the {MAX_EVIDENCE_WINDOW}-row window"
        )
    if barrier_excluded:
        omitted.append("evidence at or before the erasure boundary")
    return {
        "evidence_examined": len(window),
        "span": [
            window[0].created_at if window else "",
            window[-1].created_at if window else "",
        ],
        "omitted_classes": omitted,
    }


def progression_signature(thread_id: str, rows: list[ThreadEvidence]) -> str:
    """Content-addressed signature of one sequence (G4).

    Mirrors derivation's signature grammar (sorted evidence keys),
    namespaced by its own ``progression:`` prefix. Consulted under
    the store's existing content-addressed dismissal regime (kind
    ``extension`` — the thread-scoped regime; DISMISSAL_KINDS is
    fixed store vocabulary and the prefix keeps this namespace
    disjoint from derivation's own signatures).
    """
    keys = sorted(f"{r.ref_kind}:{r.ref_id}" for r in rows)
    return f"progression:{thread_id}:" + "|".join(keys)


def card_sections_signature(
    thread_id: str, rows: list[ThreadEvidence]
) -> str:
    """Content-addressed signature of one evidence window (S3).

    Same grammar as :func:`progression_signature`, namespaced by
    its own ``card_sections:`` prefix so the two kinds' dedup
    namespaces stay disjoint. New evidence changes the signature
    and re-opens eligibility.
    """
    keys = sorted(f"{r.ref_kind}:{r.ref_id}" for r in rows)
    return f"card_sections:{thread_id}:" + "|".join(keys)


# ---------------------------------------------------------------------------
# Generation abstention identity — the condition key (founder ruling
# 2026-12-07)
# ---------------------------------------------------------------------------


def _generation_capability_label() -> str:
    """The backend identity dimension of the condition key.

    The label is derivation's (``production_capability_label``):
    derivation owns backend resolution for this package, so it
    owns the backend's name — recognition resolves no backend and
    imports no generation machinery (its module boundary), and
    simply names the backend the caller hands it in production:
    the intake dispatch its call sites fix (``provider_id="meta"``
    at every outlet, the sweep's hand-off supplying derivation's
    resolved backend), with the model that dispatch will run AND
    the effective generation configuration it will send (the
    label's ``cfg:`` digest — founder correction 2026-12-07: a
    material configuration change re-opens an assessment even
    when provider and model stand still).
    """
    return production_capability_label()


def _context_digest(parts: dict[str, Any]) -> str:
    """Digest of an assessment's non-evidence prompt inputs.

    Canonical JSON (sorted keys) over caller-canonicalized parts:
    callers pass sorted collections of content keys, kinds, and
    refs, so ordering differences in the underlying records,
    incidental timestamps, and volatile row ids cannot move the
    digest — only a material change in what the prompt will carry
    does.
    """
    canonical = json.dumps(parts, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _condition_key(
    *,
    outlet: str,
    evidence_signature: str,
    context_digest: str,
    instruction_version: str,
    capability: str,
) -> str:
    """The composite abstention identity: exactly the ruling's
    four dimensions, outlet-namespaced. Deterministic by
    construction (canonical JSON, sorted) — the same assessment
    conditions always produce this key, and a material change in
    any single dimension produces a different one."""
    canonical = json.dumps(
        {
            "outlet": outlet,
            "evidence": evidence_signature,
            "context": context_digest,
            "instructions": instruction_version,
            "capability": capability,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return (
        f"{outlet}:"
        + hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    )


# ---------------------------------------------------------------------------
# Instruction identity — mechanically composed (founder correction
# 2026-12-07)
# ---------------------------------------------------------------------------

#: Canonical sample inputs for the assembly digest. Fixed,
#: content-free, and chosen to exercise every transformation the
#: assembly performs: a note longer than the evidence rendering's
#: truncation cap (so the cap itself is inside the digest), a row
#: with no words, both movement statuses, a flagged contradiction.
_ASSEMBLY_ROWS: tuple[ThreadEvidence, ...] = (
    ThreadEvidence(
        id="ev-assembly-1",
        thread_id="assembly",
        ref_kind="event",
        ref_id="assembly-1",
        note="assembly sample " + "x" * 700,
        created_at="2026-01-01T00:00:00+00:00",
        entity_ref="task:assembly",
    ),
    ThreadEvidence(
        id="ev-assembly-2",
        thread_id="assembly",
        ref_kind="journal_entry",
        ref_id="assembly-2",
        note="",
        created_at="2026-01-02T00:00:00+00:00",
    ),
)

_ASSEMBLY_CHANGES: tuple[ThreadChange, ...] = (
    ThreadChange(
        id="ch-assembly-1",
        thread_id="assembly",
        kind="milestone",
        evidence_refs=["ev-assembly-1"],
        status="confirmed",
    ),
    ThreadChange(
        id="ch-assembly-2",
        thread_id="assembly",
        kind="extended",
        evidence_refs=["ev-assembly-2"],
        status="proposed",
    ),
)


@lru_cache(maxsize=None)
def _assembly_digest(outlet: str) -> str:
    """Digest of one outlet's OPERATIVE PROMPT ASSEMBLY.

    The outlet's prompt is rendered over the canonical sample
    inputs above, through the very helpers the call sites render
    with (template, :func:`_render_evidence` with its truncation,
    :func:`_render_movements`, :func:`_render_contradiction_block`,
    :func:`_render_opposed`) and the rendered text is digested.
    The identity is therefore mechanically determined by the
    assembly itself: any material change to what the model is
    shown — a template edit, a rendering-format change, a
    truncation change — produces a different rendered sample and
    moves the digest, with no version bump to remember. Real
    assessment content never enters it (the samples are
    constants), so evidence, timestamps, and ordering in the
    visitor's record cannot move it. Cached per process: the
    assembly is code, and code does not change mid-process.
    """
    rows = list(_ASSEMBLY_ROWS)
    changes = list(_ASSEMBLY_CHANGES)
    if outlet == "progression":
        rendered = _PROGRESSION_PROMPT.format(
            evidence=_render_evidence(rows),
            movements=_render_movements(changes),
            contradiction_block=_render_contradiction_block(
                {"ev-assembly-1"}
            ),
        )
    elif outlet == "correspondence":
        rendered = _CORRESPONDENCE_PROMPT.format(
            evidence_a=_render_evidence(rows),
            evidence_b=_render_evidence(rows),
            opposed=_render_opposed(
                ("extended", "contradicted"), ["project:assembly"]
            ),
        )
    elif outlet == "card_sections":
        rendered = _CARD_SECTIONS_PROMPT.format(
            evidence=_render_evidence(rows),
            movements=_render_movements(changes) or "none recorded",
        )
    else:
        raise ValueError(f"unknown assembly outlet: {outlet!r}")
    return hashlib.sha256(rendered.encode("utf-8")).hexdigest()


def _instruction_identity(outlet: str, version: str) -> str:
    """The instruction dimension's value for one assessment:
    the outlet's human-readable version constant (provenance)
    composed with its mechanical assembly digest (identity).

    A record stores this composed value, so the lineage stays
    readable — ``recognition-progression-v1+asm:…`` — while the
    identity it keys on is determined by the operative assembly,
    never by the convention of bumping the constant.
    """
    return f"{version}+asm:{_assembly_digest(outlet)[:16]}"


def correspondence_pair_signature(
    store: NarrativeStore,
    user_id: str,
    detection: CorrespondenceDetection,
) -> str:
    """Content-addressed signature of one correspondence
    assessment (the abstention evidence dimension).

    The existing ``correspondence_signature_from_fields`` cannot
    serve: it keys on the generated relationship statement, which
    a decline never produces. This signature keys on what the
    assessment CONSUMED: the sorted thread pair, the cited
    evidence's content keys, and a digest of BOTH threads' full
    evidence-key sets — so new evidence on either thread changes
    the signature and re-opens the assessment, as a new row
    re-opens a progression window.
    """
    thread_ids = tuple(
        sorted((detection.thread_a_id, detection.thread_b_id))
    )
    cited = sorted(
        _evidence_keys_for(
            store, user_id, thread_ids, detection.evidence_refs
        )
    )
    full = {
        thread_id: sorted(
            f"{row.ref_kind}:{row.ref_id}"
            for row in store.evidence_for(user_id, thread_id)
        )
        for thread_id in thread_ids
    }
    digest = _context_digest({"cited": cited, "full": full})
    return f"correspondence:{thread_ids[0]}|{thread_ids[1]}:{digest}"


def _standing_discipline(
    store: NarrativeStore,
    user_id: str,
    *,
    outlet: str,
    condition_key: str,
) -> GenerationStanding:
    """Consult the generation outcome records, failure-isolated.

    A failed check is logged and treated as a CLEAR standing —
    the memory layer never breaks the primary act (the dismissal
    check's direction, PR #440): the cost of a missed check is
    one re-spend, never a broken assessment.
    """
    try:
        return store.generation_abstention_discipline(
            user_id, outlet=outlet, condition_key=condition_key
        )
    except Exception:
        logger.exception(
            "recognition: standing check failed for %s; "
            "assessing without it",
            outlet,
        )
        return GenerationStanding(status=GENERATION_STANDING_CLEAR)


def _standing_blocks(
    standing: GenerationStanding, subject: str, notes: list[str]
) -> bool:
    """Whether a key's standing forbids a generation attempt now;
    appends the explaining note when it does.

    A SUPPRESSED key (a completed assessment stands) and a
    RETRY_GATED key whose delay has not elapsed (or whose
    retries are suspended) both block; a retry-gated key whose
    delay HAS elapsed proceeds — this attempt is the bounded
    retry the discipline allows.
    """
    if standing.status == GENERATION_STANDING_SUPPRESSED:
        notes.append(
            f"{subject}: abstention standing on unchanged "
            f"conditions ({standing.record.outcome}) — no re-spend"
        )
        return True
    if (
        standing.status == GENERATION_STANDING_RETRY_GATED
        and not standing.eligible
    ):
        if standing.suspended:
            notes.append(
                f"{subject}: technical-failure retries suspended "
                "on unchanged conditions — the assessment stands "
                "incomplete, not re-spent"
            )
        else:
            notes.append(
                f"{subject}: technical-failure retry gated until "
                f"{standing.next_eligible_at} — no re-spend yet"
            )
        return True
    return False


def _technical_report(
    *,
    outlet: str,
    condition_key: str,
    evidence_signature: str,
    context_digest: str,
    instruction_version: str,
    capability: str,
    failure_shape: str,
    retry_guidance_seconds: float | None = None,
) -> AbstentionReport:
    """An assess function's report of a technical failure: the
    attempt occurred and did not complete. The pass records it
    (budget permitting) under the technical-failure class —
    never as an abstention or a rejection."""
    return AbstentionReport(
        outlet=outlet,
        condition_key=condition_key,
        evidence_signature=evidence_signature,
        context_digest=context_digest,
        instruction_version=instruction_version,
        capability=capability,
        outcome=GEN_OUTCOME_TECHNICAL,
        failure_shape=failure_shape,
        retry_guidance_seconds=retry_guidance_seconds,
    )


def _content_keys_for_rows(
    window: list[ThreadEvidence], row_ids: Any
) -> list[str]:
    """Sorted content keys ("<kind>:<id>") for window row ids —
    addressed by ref, so rebuilt rows (new row ids, same refs)
    key identically. Unresolvable ids are absent, never invented."""
    by_id = {row.id: row for row in window}
    keys = {
        f"{by_id[ref].ref_kind}:{by_id[ref].ref_id}"
        for ref in (row_ids or [])
        if ref in by_id
    }
    return sorted(keys)


# ---------------------------------------------------------------------------
# Outlet B — fitting matching (deterministic, generation-free)
# ---------------------------------------------------------------------------


def _point_surface(row: ThreadEvidence) -> set[str]:
    """The matchable text of one evidence point: its note, its
    entity identity, and its ref identity. (The thread's title is
    NOT an evidence point and never matches a signal.)"""
    parts = [row.note or "", row.entity_ref or "", row.ref_id or ""]
    return _tokens(" ".join(parts))


def _match_lens(
    lens: NarrativeLens, window: list[ThreadEvidence]
) -> list[tuple[str, str]] | None:
    """Match a lens's fit signals to distinct evidence points.

    A signal matches a point when they share at least
    ``_TOKEN_COHESION_MIN`` distinctive tokens (relevance's bar).
    Greedy in signal order, each point serving at most one signal
    for this lens. Returns [(signal, row id)] when at least
    ``MIN_FIT_SIGNALS`` signals matched, else None.
    """
    surfaces = [_point_surface(row) for row in window]
    used: set[int] = set()
    matched: list[tuple[str, str]] = []
    for signal in lens.fit_signals:
        signal_tokens = _tokens(signal)
        if not signal_tokens:
            continue
        for idx, surface in enumerate(surfaces):
            if idx in used:
                continue
            if len(signal_tokens & surface) >= _TOKEN_COHESION_MIN:
                matched.append((signal, window[idx].id))
                used.add(idx)
                break
    if len(matched) >= MIN_FIT_SIGNALS:
        return matched
    return None


def _assess_fittings(
    store: NarrativeStore,
    user_id: str,
    thread_id: str,
    window: list[ThreadEvidence],
    result: RecognitionResult,
) -> None:
    """Outlet B for one thread: append fitting candidates.

    Dedupe is deterministic and mirrors the store: a lens already
    proposed/offered/accepted on the same evidence set is not
    re-proposed, and a lens+evidence set matching a REJECTED
    fitting is skipped here (F2 — the store would refuse it; the
    assessment surfaces the refusal as abstention instead).
    """
    if not window:
        return
    existing = store.fittings_for(user_id, thread_id)
    for lens in LENSES:
        matched = _match_lens(lens, window)
        if matched is None:
            continue
        evidence_ids = tuple(row_id for _, row_id in matched)
        evidence_set = set(evidence_ids)
        skip = False
        for fitting in existing:
            if fitting.lens_id != lens.id:
                continue
            if set(fitting.evidence_refs or []) != evidence_set:
                continue
            # Same lens, same evidence: any standing status means
            # this exact proposal already exists in some decided
            # or pending form — proposed/offered/accepted would
            # duplicate; rejected is F2's durable refusal.
            skip = True
            if fitting.status == "rejected":
                result.notes.append(
                    f"fitting {lens.id} on {thread_id}: rejected on "
                    "this evidence — durable (F2), not re-proposed"
                )
            break
        if skip:
            continue
        result.candidates.append(
            FittingCandidate(
                thread_id=thread_id,
                lens_id=lens.id,
                evidence_refs=evidence_ids,
                matched_signals=tuple(matched),
                cautions=tuple(lens.cautions),
                source_note=lens.source_note,
            )
        )


# ---------------------------------------------------------------------------
# Outlet A — progression assessment (gated, at most one generation)
# ---------------------------------------------------------------------------

_PROGRESSION_PROMPT = """\
You are the Narrative Steward's slow-path analyst. You do NOT speak
to the user and you are not any council voice. Below is one thread's
evidence in chronological order. Propose, in plain system language,
whether these records form a progression — one story developing
over time — and exactly what developed.

Evidence (chronological):
{evidence}

Intervening movements recorded on the thread: {movements}
{contradiction_block}
If these records do NOT form a progression (a theme merely
recurring, or unrelated records), reply with exactly:
NONE

Otherwise reply with exactly one JSON object and nothing else:
{{"steps": [{{"evidence_refs": ["<evidence row id>", ...],
"observation": "what the record shows at this point"}}],
"development_claim": "the proposed development, stated as
interpretation", "rivals": {{"recurrence": "why this might be a
theme returning, addressed honestly", "coincidence": "why these
might be unrelated, addressed honestly"}}, "contradiction":
{{"evidence_refs": ["<evidence row id>", ...], "note": "how the
contradiction bears on the sequence"}} or null}}

Rules: at least three steps, in chronological order; every step
cites evidence row ids from the list above and nothing else;
observations state only what the record shows — the interpretation
lives in development_claim alone; chronology is not causation;
never invent facts, people, or events. Keep every string short.
"""


def _render_evidence(rows: list[ThreadEvidence]) -> str:
    lines = []
    for i, row in enumerate(rows, 1):
        text = (row.note or "").strip()
        if not text:
            text = "(record with no words)"
        about = f" about {row.entity_ref}" if row.entity_ref else ""
        lines.append(
            f"{i}. [{row.id}] ({row.ref_kind}:{row.ref_id}, "
            f"{row.created_at}){about} {text[:600]}"
        )
    return "\n".join(lines)


def _render_movements(changes: list[ThreadChange]) -> str:
    """The movements line the progression and card-section
    prompts carry: each change's kind with the evidence rows it
    cites. A named rendering (not an inline join at the call
    sites) so the prompt assembly has exactly one construction
    per component — the assembly digest below renders through
    these same helpers, so a rendering change moves the
    instruction identity by construction."""
    return ", ".join(
        f"{c.kind} (citing {', '.join(c.evidence_refs or [])})"
        for c in changes
    )


def _render_contradiction_block(flagged: set[str]) -> str:
    """The progression prompt's contradiction block (empty when
    nothing is flagged). See :func:`_render_movements` for why
    this is a named rendering."""
    if not flagged:
        return ""
    return (
        "\nContradiction on record: a confirmed change marks "
        "this evidence contradicted: "
        + ", ".join(sorted(flagged))
        + ". A candidate that ignores it will be discarded.\n"
    )


def _render_opposed(
    opposed_kinds: tuple[str, str], shared_refs: Any
) -> str:
    """The correspondence prompt's opposed-movements line. See
    :func:`_render_movements` for why this is a named rendering."""
    return (
        f"{opposed_kinds[0]} on one thread against "
        f"{opposed_kinds[1]} on the other, over "
        + ", ".join(shared_refs)
    )


def _finish_reason_of(raw: Any) -> str | None:
    """The completion metadata a generation return carries, if
    any: the provider's finish reason, transported through the
    dispatch on the return value itself (the intake dispatch's
    ``GenerationText``). A plain-str return — an injected test
    double, a budget wrapper's synthetic decline — carries
    none, and None means UNVERIFIED completion: not evidence of
    any ending, and in particular not evidence of a normal one.
    """
    finish = getattr(raw, "finish_reason", None)
    if isinstance(finish, str) and finish:
        return finish
    return None


def _abnormal_completion(raw: Any) -> str | None:
    """The finish reason when it proves an ABNORMAL ending, else
    None. Evaluated at each call site BEFORE any content is
    interpreted (founder correction 2026-12-07): a generation
    the provider ended by truncation (``length``), filtering or
    refusal (``content_filter``), or any other non-normal state
    is a technical failure whatever its content — including
    content that happens to parse — so it yields no candidate
    and no record. An unverified completion (no metadata) is
    NOT abnormal: its content is interpreted as before, and
    only its classification is capped (see
    :func:`_generation_outcome`).
    """
    finish = _finish_reason_of(raw)
    if finish is not None and finish != NORMAL_COMPLETION:
        return finish
    return None


def _abnormal_failure_shape(finish_reason: str) -> str:
    """The failure shape of an abnormally ended generation, from
    its finish reason: truncation at the output limit, filtering,
    an explicit refusal — deterministic for identical inputs,
    hence in the store's non-retryable set — or the generic
    abnormal ending for any other reported state."""
    return {
        "length": FAILURE_SHAPE_TRUNCATION,
        "content_filter": FAILURE_SHAPE_FILTERING,
        "refusal": FAILURE_SHAPE_REFUSAL,
    }.get(finish_reason, FAILURE_SHAPE_ABNORMAL)


def _technical_failure_shape(raw: Any, outcome: str) -> str:
    """The failure shape of a technical outcome classified after
    the completion gate: malformed output (a fresh sample can
    plausibly parse — retryable), an abnormal finish (the gate
    normally routes it first; classified here so the shape is
    total), empty content (absence of output — retryable), and
    everything else an UNVERIFIED completion: no ending could be
    evidenced, so nothing stronger can honestly be said."""
    if outcome == GEN_OUTCOME_MALFORMED:
        return FAILURE_SHAPE_MALFORMED
    finish = _finish_reason_of(raw)
    if finish is not None and finish != NORMAL_COMPLETION:
        return _abnormal_failure_shape(finish)
    text = raw.strip() if isinstance(raw, str) else ""
    if not text:
        return FAILURE_SHAPE_EMPTY
    return FAILURE_SHAPE_UNVERIFIED


def _generation_outcome(
    raw: str | None, parsed: Any, *, finish_reason: str | None = None
) -> str | None:
    """Classify one generation's outcome, or None when it
    produced a candidate (nothing to record).

    Completion metadata is evaluated BEFORE content (founder
    correction 2026-12-07 — the predecessor of this function
    classified an empty reply as a genuine abstention, conflating
    absence of output with an explicit decline):

    - An abnormally ended generation (a reported finish reason
      other than normal completion) is a TECHNICAL FAILURE,
      whatever the content — the call sites gate on this before
      parsing, so this branch is the classification's own
      statement of the same rule.
    - An explicit NONE is a GENUINE ABSTENTION only when the
      completion is verified normal (``finish_reason`` is
      :data:`NORMAL_COMPLETION`). An explicit NONE under an
      unverified completion is not recorded: nothing proves the
      assessment ran to its end. Mere absence of usable output
      — empty content under ANY completion state — is likewise
      never an abstention; it is a technical failure.
    - Output that does not parse into a JSON object is
      MALFORMED: it never became an assessable artefact, so it
      is classified apart from the completed classes — a garbled
      reply is a technical failure of the generation, recorded
      under that class with its own shape, and must not suppress
      an assessment that never successfully completed.
    - Anything else the validators refused is a SUBSTANTIVE
      VALIDATION REJECTION — the output was the contracted
      envelope and the deterministic discipline (citation
      discipline, chronology, minimums, C2 substantiveness,
      contradiction handling) rejected its content — recorded
      only under a verified normal completion; under an
      unverified one it, too, is a technical failure, because
      the ruling's validation class is defined over normally
      completed generations.
    """
    if parsed is not None:
        return None
    if finish_reason is not None and finish_reason != NORMAL_COMPLETION:
        return GEN_OUTCOME_TECHNICAL
    text = (raw or "").strip()
    if not text:
        return GEN_OUTCOME_TECHNICAL
    if text.upper() == "NONE" or text.upper().startswith("NONE\n"):
        if finish_reason == NORMAL_COMPLETION:
            return GEN_OUTCOME_ABSTENTION
        return GEN_OUTCOME_TECHNICAL
    try:
        data = json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return GEN_OUTCOME_MALFORMED
    if not isinstance(data, dict):
        return GEN_OUTCOME_MALFORMED
    if finish_reason != NORMAL_COMPLETION:
        return GEN_OUTCOME_TECHNICAL
    return GEN_OUTCOME_VALIDATION_FAILURE


def _parse_progression(
    raw: str | None,
    *,
    window: list[ThreadEvidence],
    flagged_contradiction_refs: set[str],
) -> dict | None:
    """Parse + validate a progression generation, or None = discard.

    Deterministic validation (proposal §2 step 4): every step cites
    at least one ref from the input set; steps are in chronological
    order (each step's refs lie strictly after the previous step's);
    at least three steps; the development claim stands apart from
    the observations; both rivals are addressed; a G3-flagged
    contradiction is cited (in the contradiction field AND in a
    step) and addressed. Any failure discards the whole candidate —
    no partial proposal is ever written.
    """
    text = (raw or "").strip()
    if not text or text.upper() == "NONE" or text.upper().startswith("NONE\n"):
        return None
    try:
        data = json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return None
    if not isinstance(data, dict):
        return None
    positions = {row.id: idx for idx, row in enumerate(window)}
    steps_in = data.get("steps")
    if not isinstance(steps_in, list) or len(steps_in) < MIN_PROGRESSION_POINTS:
        return None
    steps: list[dict] = []
    cited: list[str] = []
    last_max = -1
    for step in steps_in:
        if not isinstance(step, dict):
            return None
        refs = step.get("evidence_refs")
        observation = step.get("observation")
        if (
            not isinstance(refs, list)
            or not refs
            or not all(isinstance(r, str) for r in refs)
            or not isinstance(observation, str)
            or not observation.strip()
        ):
            return None
        if any(r not in positions for r in refs):
            return None  # citation outside the input set
        step_positions = [positions[r] for r in refs]
        if min(step_positions) <= last_max:
            return None  # out of chronological order
        last_max = max(step_positions)
        steps.append(
            {"evidence_refs": list(refs), "observation": observation.strip()}
        )
        cited.extend(refs)
    claim = data.get("development_claim")
    if not isinstance(claim, str) or not claim.strip():
        return None
    rivals = data.get("rivals")
    if not isinstance(rivals, dict):
        return None
    recurrence = rivals.get("recurrence")
    coincidence = rivals.get("coincidence")
    if not (
        isinstance(recurrence, str)
        and recurrence.strip()
        and isinstance(coincidence, str)
        and coincidence.strip()
    ):
        return None
    contradiction = data.get("contradiction")
    if flagged_contradiction_refs:
        if not isinstance(contradiction, dict):
            return None
        contra_refs = contradiction.get("evidence_refs")
        note = contradiction.get("note")
        if (
            not isinstance(contra_refs, list)
            or not all(isinstance(r, str) for r in contra_refs)
            or not flagged_contradiction_refs.issubset(set(contra_refs))
            or not isinstance(note, str)
            or not note.strip()
        ):
            return None
        if not flagged_contradiction_refs.intersection(cited):
            return None  # the contradiction must appear as a step
        contradiction = {
            "evidence_refs": list(contra_refs),
            "note": note.strip(),
        }
    elif contradiction is not None:
        if not isinstance(contradiction, dict):
            return None
        contra_refs = contradiction.get("evidence_refs")
        if (
            not isinstance(contra_refs, list)
            or any(r not in positions for r in contra_refs)
        ):
            return None
        contradiction = {
            "evidence_refs": list(contra_refs),
            "note": str(contradiction.get("note") or "").strip(),
        }
    out: dict[str, Any] = {
        "kind": PROGRESSION_READING_KIND,
        "steps": steps,
        "development_claim": claim.strip(),
        "rivals": {
            "recurrence": recurrence.strip(),
            "coincidence": coincidence.strip(),
        },
    }
    if contradiction is not None:
        out["contradiction"] = contradiction
    out["_cited_refs"] = cited
    return out


def _assess_progression(
    store: NarrativeStore,
    user_id: str,
    thread_id: str,
    window: list[ThreadEvidence],
    changes: list[ThreadChange],
    *,
    generate_fn: Callable | None,
    truncated: bool,
    barrier_excluded: int,
    result: RecognitionResult,
) -> None:
    """Outlet A for one thread: gates G1–G4, then ≤1 generation."""
    trace: list[str] = []
    positions = {row.id: idx for idx, row in enumerate(window)}

    # G1 — multiplicity and separation.
    days = {(row.created_at or "")[:10] for row in window}
    if len(window) < MIN_PROGRESSION_POINTS or len(days) < MIN_PROGRESSION_DAYS:
        result.notes.append(
            f"progression on {thread_id}: G1 abstain "
            f"({len(window)} points across {len(days)} day(s))"
        )
        return
    trace.append(
        f"G1 pass ({len(window)} points across {len(days)} days)"
    )

    # G2 — intervening typed movement.
    movement = [
        change
        for change in changes
        if change.kind in _MOVEMENT_KINDS
        and change.status in _MOVEMENT_STATUSES
        and any(
            positions.get(ref, -1) > 0 for ref in (change.evidence_refs or [])
        )
    ]
    if not movement:
        result.notes.append(
            f"progression on {thread_id}: G2 abstain "
            "(no intervening movement — recurrence is not progression)"
        )
        return
    trace.append(
        "G2 pass (movement: "
        + ", ".join(sorted({c.kind for c in movement}))
        + ")"
    )

    # G3 — contradiction screen: a confirmed contradicted change
    # touching the window flags its evidence; the flag travels into
    # the generation input and validation (§2 step 4).
    flagged: set[str] = set()
    for change in changes:
        if change.kind == "contradicted" and change.status == "confirmed":
            flagged.update(
                ref for ref in (change.evidence_refs or []) if ref in positions
            )
    if flagged:
        trace.append(
            f"G3 flagged contradiction on {len(flagged)} evidence row(s)"
        )

    # G4 — dismissal memory + prior progression readings. A
    # sequence already proposed, standing, or rejected on this
    # window is not proposed again; new evidence changes the
    # signature and re-opens eligibility.
    signature = progression_signature(thread_id, window)
    window_ids = {row.id for row in window}
    try:
        if store.is_dismissed(
            user_id, kind="extension", signature=signature
        ):
            result.notes.append(
                f"progression on {thread_id}: G4 abstain (dismissed)"
            )
            return
    except ValueError:
        pass  # unknown kind regimes never block assessment
    for reading in store.readings_for(user_id, thread_id):
        payload = reading.reading or {}
        if payload.get("kind") != PROGRESSION_READING_KIND:
            continue
        if payload.get("sequence_signature") == signature:
            result.notes.append(
                f"progression on {thread_id}: G4 abstain "
                f"(sequence already {reading.status})"
            )
            return
        if reading.status == "rejected" and window_ids.issubset(
            set(reading.evidence_refs or [])
        ):
            result.notes.append(
                f"progression on {thread_id}: G4 abstain "
                "(rejected on this evidence)"
            )
            return
    trace.append("G4 pass")

    if generate_fn is None:
        result.notes.append(
            f"progression on {thread_id}: gates pass, no generation "
            "injected — no candidate"
        )
        return

    # Abstention identity (founder ruling 2026-12-07): the four
    # dimensions of THIS assessment — G4's evidence signature; the
    # non-evidence prompt inputs about to be rendered (the
    # movement set and the G3 contradiction flags, as content keys
    # so rebuilt rows key identically, plus the window's subjects,
    # which the evidence rendering names); the outlet's
    # instruction identity (version constant + mechanical
    # assembly digest); the backend capability (provider, model,
    # effective configuration). The key's standing is consulted
    # BEFORE spend, three-way: a completed assessment's record
    # suppresses (a decline is distinguishable from an assessment
    # that has never occurred, and unchanged conditions are not
    # re-bought); a technical-failure record gates the retry
    # until its delay elapses (and suspends it outright at the
    # configured run or a non-retryable shape).
    movement_refs: list[str] = []
    for change in movement:
        movement_refs.extend(
            _content_keys_for_rows(window, change.evidence_refs)
        )
    context_digest = _context_digest(
        {
            "movements": sorted({c.kind for c in movement}),
            "movement_refs": sorted(set(movement_refs)),
            "contradiction_refs": _content_keys_for_rows(
                window, sorted(flagged)
            ),
            "subjects": sorted(
                {row.entity_ref for row in window if row.entity_ref}
            ),
        }
    )
    capability = _generation_capability_label()
    instruction_version = _instruction_identity(
        "progression", PROGRESSION_INSTRUCTION_VERSION
    )
    condition_key = _condition_key(
        outlet="progression",
        evidence_signature=signature,
        context_digest=context_digest,
        instruction_version=instruction_version,
        capability=capability,
    )
    standing = _standing_discipline(
        store, user_id, outlet="progression", condition_key=condition_key
    )
    if _standing_blocks(
        standing, f"progression on {thread_id}", result.notes
    ):
        return

    prompt = _PROGRESSION_PROMPT.format(
        evidence=_render_evidence(window),
        movements=_render_movements(movement),
        contradiction_block=_render_contradiction_block(flagged),
    )
    try:
        raw = generate_fn(
            prompt,
            provider_id="meta",
            user_id=user_id or None,
            operation="narrative-recognition",
            timeout=60,
        )
    except Exception as exc:
        logger.exception(
            "recognition: progression generation failed for %s", thread_id
        )
        result.abstention_reports.append(
            _technical_report(
                outlet="progression",
                condition_key=condition_key,
                evidence_signature=signature,
                context_digest=context_digest,
                instruction_version=instruction_version,
                capability=capability,
                failure_shape=FAILURE_SHAPE_PROVIDER_ERROR,
                retry_guidance_seconds=provider_retry_guidance_seconds(
                    exc
                ),
            )
        )
        result.notes.append(
            f"progression on {thread_id}: generation failed — "
            "technical failure recorded, no candidate"
        )
        return
    result.generation_calls += 1
    # Completion metadata BEFORE content: an abnormally ended
    # generation is a technical failure whatever it returned —
    # no candidate; the failure is recorded under its own class.
    abnormal = _abnormal_completion(raw)
    if abnormal is not None:
        result.abstention_reports.append(
            _technical_report(
                outlet="progression",
                condition_key=condition_key,
                evidence_signature=signature,
                context_digest=context_digest,
                instruction_version=instruction_version,
                capability=capability,
                failure_shape=_abnormal_failure_shape(abnormal),
            )
        )
        result.notes.append(
            f"progression on {thread_id}: generation ended "
            f"abnormally ({abnormal}) — technical failure "
            "recorded, no candidate"
        )
        return
    parsed = _parse_progression(
        raw, window=window, flagged_contradiction_refs=flagged
    )
    if parsed is None:
        outcome = _generation_outcome(
            raw, parsed, finish_reason=_finish_reason_of(raw)
        )
        if outcome == GEN_OUTCOME_MALFORMED:
            result.abstention_reports.append(
                _technical_report(
                    outlet="progression",
                    condition_key=condition_key,
                    evidence_signature=signature,
                    context_digest=context_digest,
                    instruction_version=instruction_version,
                    capability=capability,
                    failure_shape=_technical_failure_shape(raw, outcome),
                )
            )
            result.notes.append(
                f"progression on {thread_id}: generation output "
                "malformed — technical failure recorded, no candidate"
            )
        elif outcome == GEN_OUTCOME_TECHNICAL:
            result.abstention_reports.append(
                _technical_report(
                    outlet="progression",
                    condition_key=condition_key,
                    evidence_signature=signature,
                    context_digest=context_digest,
                    instruction_version=instruction_version,
                    capability=capability,
                    failure_shape=_technical_failure_shape(raw, outcome),
                )
            )
            result.notes.append(
                f"progression on {thread_id}: generation produced "
                "no completed assessment (empty or unverified "
                "completion) — technical failure recorded, "
                "no candidate"
            )
        elif outcome is not None:
            result.abstention_reports.append(
                AbstentionReport(
                    outlet="progression",
                    condition_key=condition_key,
                    evidence_signature=signature,
                    context_digest=context_digest,
                    instruction_version=instruction_version,
                    capability=capability,
                    outcome=outcome,
                )
            )
            result.notes.append(
                f"progression on {thread_id}: "
                + (
                    "generation declined — no candidate"
                    if outcome == GEN_OUTCOME_ABSTENTION
                    else "generation failed validation — no candidate"
                )
            )
        return
    cited = parsed.pop("_cited_refs")
    parsed["sequence_signature"] = signature
    parsed["coverage"] = _coverage_note(
        window, truncated=truncated, barrier_excluded=barrier_excluded
    )
    ordered_refs = tuple(sorted(set(cited), key=positions.__getitem__))
    result.candidates.append(
        ProgressionCandidate(
            thread_id=thread_id,
            reading=parsed,
            evidence_refs=ordered_refs,
            gate_trace=tuple(trace),
        )
    )
    result.completion_reports.append(
        CompletionReport(
            outlet="progression", condition_key=condition_key
        )
    )


def assess_thread(
    store: NarrativeStore,
    user_id: str,
    thread_id: str,
    *,
    generate_fn: Callable | None = None,
) -> RecognitionResult:
    """Assess one thread (Outlets B + A). Writes nothing.

    Fittings are assessed first (deterministic, free); the
    progression outlet runs its gates and generates at most once.
    The result carries every candidate plus the gate traces that
    explain any abstention.
    """
    result = RecognitionResult(threads_examined=1)
    thread = store.get_thread(user_id, thread_id)
    if thread is None:
        result.notes.append(f"thread {thread_id}: not found — abstain")
        return result
    cutoff = _barrier_cutoff(store, user_id)
    total_rows = len(store.evidence_for(user_id, thread_id))
    window, changes, barrier_excluded = _thread_window(
        store, user_id, thread_id, cutoff
    )
    truncated = (total_rows - barrier_excluded) > MAX_EVIDENCE_WINDOW
    _assess_fittings(store, user_id, thread_id, window, result)
    _assess_progression(
        store,
        user_id,
        thread_id,
        window,
        changes,
        generate_fn=generate_fn,
        truncated=truncated,
        barrier_excluded=barrier_excluded,
        result=result,
    )
    return result


# ---------------------------------------------------------------------------
# Outlet C — correspondence detection + bounded generation
# ---------------------------------------------------------------------------

_CORRESPONDENCE_PROMPT = """\
You are the Narrative Steward's slow-path analyst. You do NOT speak
to the user and you are not any council voice. Two of the user's
threads share an entity, and their recorded movements stand in
opposition. Propose, in plain system language, the STRUCTURE of
that tension — a correspondence the user may find illuminating —
or decline.

Thread A evidence:
{evidence_a}

Thread B evidence:
{evidence_b}

Opposed movements: {opposed}

If the shared entity does not establish a meaningful tension
between these observations, reply with exactly:
NONE

Otherwise reply with exactly one JSON object and nothing else:
{{"structural_tension": "the shape of the tension, stated plainly",
"proposed_relationship": "how the two observations relate",
"candidate_metaphor": "an optional illustrative metaphor, or null",
"mapping": {{"<element>": "<what it parallels>"}},
"limitations": "where the analogy breaks down — required, and
substantive: a framing without a breakdown imposes meaning"}}

Rules: cite no evidence beyond what is shown; invent no facts,
people, or events; the metaphor is illustrative only and is never
evidence for the relationship. Keep every string short.
"""


def _opposed_kinds(
    kinds_a: set[str], kinds_b: set[str]
) -> tuple[str, str] | None:
    """The opposed change shape between two threads, or None."""
    for kind_x, kind_y in _OPPOSED_PAIRS:
        if kind_x in kinds_a and kind_y in kinds_b:
            return (kind_x, kind_y)
        if kind_y in kinds_a and kind_x in kinds_b:
            return (kind_y, kind_x)
    return None


def _live_change_kinds(
    store: NarrativeStore, user_id: str, thread_id: str
) -> set[str]:
    """Change kinds standing on a thread (proposed or confirmed —
    a dismissed change is not a movement the record stands by)."""
    return {
        change.kind
        for change in store.changes_for(user_id, thread_id)
        if change.status in _MOVEMENT_STATUSES
    }


def _parse_correspondence(raw: str | None) -> dict | None:
    """Parse + validate a correspondence generation, or None.

    C2 lives here: limitations must be present and substantive
    before ``propose_correspondence`` is ever called (that module
    re-enforces the same abstention on its own side).
    """
    text = (raw or "").strip()
    if not text or text.upper() == "NONE" or text.upper().startswith("NONE\n"):
        return None
    try:
        data = json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return None
    if not isinstance(data, dict):
        return None
    tension = data.get("structural_tension")
    relationship = data.get("proposed_relationship")
    limitations = data.get("limitations")
    if not (isinstance(tension, str) and tension.strip()):
        return None
    if not (isinstance(relationship, str) and relationship.strip()):
        return None
    if not (
        isinstance(limitations, str)
        and len(limitations.strip()) >= MIN_LIMITATIONS_CHARS
    ):
        return None
    metaphor = data.get("candidate_metaphor")
    if metaphor is not None and not isinstance(metaphor, str):
        return None
    mapping = data.get("mapping")
    if mapping is not None and not isinstance(mapping, dict):
        return None
    return {
        "structural_tension": tension.strip(),
        "proposed_relationship": relationship.strip(),
        "candidate_metaphor": (metaphor or "").strip() or None,
        "mapping": mapping,
        "limitations": limitations.strip(),
    }


def assess_pairs(
    store: NarrativeStore,
    user_id: str,
    *,
    generate_fn: Callable | None = None,
) -> RecognitionResult:
    """Assess thread pairs for correspondences (Outlet C).

    Pair assessment is DISCOVERY's, consumed — never re-run here
    (reconciliation, founder ruling 2026-12-07). The emergent-
    discovery mechanism owns pair enumeration, shared-ref
    computation, rarity scoring, its precision gate, and coverage
    dedupe; this outlet calls :func:`discovery.discover` and reads
    its candidate set, so a pair carries ONE assessment however
    many consumers read it. Coverage dedupe is the dedupe against
    duplicate proposals: a pair whose shared refs are already
    covered by a standing thread — a discovery birth proposal
    included — never surfaces here, so a relationship already
    proposed by discovery is not re-proposed as a correspondence.

    The pairing UNIVERSE is the established set
    (:func:`discovery._live_threads`, active/dormant): §1 widened
    discovery's own pairing to provisional material and expressly
    preserved the established width for this outlet, so the
    assessment is consumed over the universe §1 prescribed —
    the machinery is discovery's; the width is correspondence's
    standing rule. Coverage dedupe and dismissal memory inside
    the assessment are universe-independent and bind in full.

    What remains correspondence's own — the residue discovery
    genuinely lacks — is: the C1 opposition test (discovery scores
    shared pattern; it knows nothing of opposed movements), the
    row-id evidence assembly ``propose_correspondence`` speaks,
    the existing-correspondence idempotency check, C2 validation,
    and the generation itself, behind this outlet's own switch.

    Deterministic detection always runs (C1 over discovery's
    candidates); detections are reported on the result. Generation
    happens only when the outlet's own switch is on and a
    ``generate_fn`` is injected, and only for the single strongest
    detection (discovery's rarity score). Writes nothing.
    """
    result = RecognitionResult()
    threads = _live_threads(store, user_id)
    result.threads_examined = len(threads)
    assessment = discover(store, user_id, threads=threads)
    result.pairs_examined = assessment.pairs_examined
    existing = store.correspondences_for(user_id)
    detections: list[CorrespondenceDetection] = []
    for candidate in assessment.candidates:
        opposed = _opposed_kinds(
            _live_change_kinds(store, user_id, candidate.thread_a_id),
            _live_change_kinds(store, user_id, candidate.thread_b_id),
        )
        if opposed is None:
            continue
        # Evidence assembly is correspondence's own: discovery's
        # candidates cite source refs, while a correspondence
        # cites thread-evidence ROW ids from both threads (the
        # only thing readings and correspondences may cite).
        ref_maps = {
            thread_id: _thread_ref_map(store, user_id, thread_id)
            for thread_id in (
                candidate.thread_a_id,
                candidate.thread_b_id,
            )
        }
        evidence_refs: list[str] = []
        for ref in candidate.shared_entity_refs:
            for thread_id in (
                candidate.thread_a_id,
                candidate.thread_b_id,
            ):
                row = ref_maps[thread_id][ref][0]
                if row.id not in evidence_refs:
                    evidence_refs.append(row.id)
        # Idempotency / durable rejection: the same pair on the
        # same evidence already has its correspondence, in
        # whatever decided or pending form; identical content
        # is not proposed twice.
        already = any(
            set(corr.thread_ids or [])
            == {candidate.thread_a_id, candidate.thread_b_id}
            and set(corr.evidence_refs or []) == set(evidence_refs)
            for corr in existing
        )
        if already:
            continue
        detections.append(
            CorrespondenceDetection(
                thread_a_id=candidate.thread_a_id,
                thread_b_id=candidate.thread_b_id,
                shared_entity_refs=candidate.shared_entity_refs,
                opposed_kinds=opposed,
                score=candidate.score,
                evidence_refs=tuple(evidence_refs),
            )
        )
    detections.sort(key=lambda d: (-d.score, d.thread_a_id, d.thread_b_id))
    result.detections = detections
    if not detections:
        result.notes.append("correspondence: no tension pair — abstain")
        return result
    if not correspondence_generation_enabled():
        result.notes.append(
            "correspondence: detection recorded; generation switch "
            "off — nothing generated, nothing proposed"
        )
        return result
    if generate_fn is None:
        result.notes.append(
            "correspondence: detection recorded; no generation "
            "injected — nothing proposed"
        )
        return result
    detection = detections[0]
    # Abstention identity (founder ruling 2026-12-07), on the
    # progression outlet's discipline: the pair signature over
    # what the assessment consumes; the non-evidence prompt inputs
    # (the opposed-kinds pair and the shared refs the prompt
    # names); the outlet's instruction identity (version constant
    # + mechanical assembly digest); the backend capability. A
    # standing record abstains before spend.
    signature = correspondence_pair_signature(store, user_id, detection)
    context_digest = _context_digest(
        {
            "opposed": list(detection.opposed_kinds),
            "shared_refs": sorted(detection.shared_entity_refs),
        }
    )
    capability = _generation_capability_label()
    instruction_version = _instruction_identity(
        "correspondence", CORRESPONDENCE_INSTRUCTION_VERSION
    )
    condition_key = _condition_key(
        outlet="correspondence",
        evidence_signature=signature,
        context_digest=context_digest,
        instruction_version=instruction_version,
        capability=capability,
    )
    standing = _standing_discipline(
        store,
        user_id,
        outlet="correspondence",
        condition_key=condition_key,
    )
    if _standing_blocks(standing, "correspondence", result.notes):
        return result
    rows_a = store.evidence_for(user_id, detection.thread_a_id)
    rows_b = store.evidence_for(user_id, detection.thread_b_id)
    wanted = set(detection.evidence_refs)
    prompt = _CORRESPONDENCE_PROMPT.format(
        evidence_a=_render_evidence(
            [r for r in rows_a if r.id in wanted] or rows_a[:5]
        ),
        evidence_b=_render_evidence(
            [r for r in rows_b if r.id in wanted] or rows_b[:5]
        ),
        opposed=_render_opposed(
            detection.opposed_kinds, detection.shared_entity_refs
        ),
    )
    try:
        raw = generate_fn(
            prompt,
            provider_id="meta",
            user_id=user_id or None,
            operation="narrative-recognition",
            timeout=60,
        )
    except Exception as exc:
        logger.exception("recognition: correspondence generation failed")
        result.abstention_reports.append(
            _technical_report(
                outlet="correspondence",
                condition_key=condition_key,
                evidence_signature=signature,
                context_digest=context_digest,
                instruction_version=instruction_version,
                capability=capability,
                failure_shape=FAILURE_SHAPE_PROVIDER_ERROR,
                retry_guidance_seconds=provider_retry_guidance_seconds(
                    exc
                ),
            )
        )
        result.notes.append(
            "correspondence: generation failed — technical "
            "failure recorded, no candidate"
        )
        return result
    result.generation_calls += 1
    # Completion metadata BEFORE content, as at every outlet.
    abnormal = _abnormal_completion(raw)
    if abnormal is not None:
        result.abstention_reports.append(
            _technical_report(
                outlet="correspondence",
                condition_key=condition_key,
                evidence_signature=signature,
                context_digest=context_digest,
                instruction_version=instruction_version,
                capability=capability,
                failure_shape=_abnormal_failure_shape(abnormal),
            )
        )
        result.notes.append(
            f"correspondence: generation ended abnormally "
            f"({abnormal}) — technical failure recorded, "
            "no candidate"
        )
        return result
    parsed = _parse_correspondence(raw)
    if parsed is None:
        outcome = _generation_outcome(
            raw, parsed, finish_reason=_finish_reason_of(raw)
        )
        if outcome == GEN_OUTCOME_MALFORMED:
            result.abstention_reports.append(
                _technical_report(
                    outlet="correspondence",
                    condition_key=condition_key,
                    evidence_signature=signature,
                    context_digest=context_digest,
                    instruction_version=instruction_version,
                    capability=capability,
                    failure_shape=_technical_failure_shape(raw, outcome),
                )
            )
            result.notes.append(
                "correspondence: generation output malformed — "
                "technical failure recorded, no candidate"
            )
        elif outcome == GEN_OUTCOME_TECHNICAL:
            result.abstention_reports.append(
                _technical_report(
                    outlet="correspondence",
                    condition_key=condition_key,
                    evidence_signature=signature,
                    context_digest=context_digest,
                    instruction_version=instruction_version,
                    capability=capability,
                    failure_shape=_technical_failure_shape(raw, outcome),
                )
            )
            result.notes.append(
                "correspondence: generation produced no completed "
                "assessment (empty or unverified completion) — "
                "technical failure recorded, no candidate"
            )
        elif outcome is not None:
            result.abstention_reports.append(
                AbstentionReport(
                    outlet="correspondence",
                    condition_key=condition_key,
                    evidence_signature=signature,
                    context_digest=context_digest,
                    instruction_version=instruction_version,
                    capability=capability,
                    outcome=outcome,
                )
            )
            result.notes.append(
                "correspondence: "
                + (
                    "generation declined — no candidate"
                    if outcome == GEN_OUTCOME_ABSTENTION
                    else "generation failed validation (C2) — "
                    "no candidate"
                )
            )
        return result
    result.candidates.append(
        CorrespondenceCandidate(
            thread_ids=(detection.thread_a_id, detection.thread_b_id),
            evidence_refs=detection.evidence_refs,
            structural_tension=parsed["structural_tension"],
            proposed_relationship=parsed["proposed_relationship"],
            limitations=parsed["limitations"],
            candidate_metaphor=parsed["candidate_metaphor"],
            mapping=parsed["mapping"],
        )
    )
    result.completion_reports.append(
        CompletionReport(
            outlet="correspondence", condition_key=condition_key
        )
    )
    return result


# ---------------------------------------------------------------------------
# Outlet D — card sections (Story-First Phase 1B)
# ---------------------------------------------------------------------------

_CARD_SECTIONS_PROMPT = """\
You are the Narrative Steward's slow-path analyst. You do NOT speak
to the user and you are not any council voice. Below is one thread's
evidence in chronological order. Abstract, in plain system language,
the STRUCTURE of the narrative these records form — the sections of
the personal card the Steward keeps of this story — or decline.

Evidence (chronological):
{evidence}

Movements recorded on the thread: {movements}

If these records do not yet form a structure worth abstracting
(a single note, or a theme with no shape), reply with exactly:
NONE

Otherwise reply with exactly one JSON object and nothing else:
{{"structure": {{"roles": [{{"text": "who or what fills a role in
this story", "evidence_refs": ["<evidence row id>", ...]}}],
"relationships": [{{"text": "...", "evidence_refs": [...]}}],
"conflicts": [{{"text": "...", "evidence_refs": [...]}}],
"reversals": [{{"text": "...", "evidence_refs": [...]}}],
"sacrifices": [{{"text": "...", "evidence_refs": [...]}}],
"consequences": [{{"text": "...", "evidence_refs": [...]}}],
"changes_over_time": [{{"text": "...", "evidence_refs": [...]}}]}},
"distinctions": ["what this narrative is NOT, on this evidence"],
"tags": ["short structural tag", "..."],
"tensions": ["..."], "open_questions": ["..."],
"milestones": ["..."]}}

Rules: every structure entry cites evidence row ids from the list
above and nothing else; a structure field with no supported entry
is an empty list — never invent an entry to fill a field;
distinctions state readings the evidence does not support,
comparisons that would mislead, or boundaries the user has
stated — at least one, addressed honestly; tags derive from the
structure alone; the structure is an interpretation of the story,
never a fact about the user; never invent facts, people, or
events. Keep every string short.
"""


def _string_list(value: Any) -> list[str] | None:
    """A list of non-empty strings, normalized, or None."""
    if not isinstance(value, list):
        return None
    out: list[str] = []
    for item in value:
        if not isinstance(item, str) or not item.strip():
            return None
        out.append(item.strip())
    return out


def _parse_card_sections(
    raw: str | None,
    *,
    window: list[ThreadEvidence],
) -> dict | None:
    """Parse + validate a card-section generation, or None.

    Deterministic validation, mirroring the progression parser:
    every structure entry cites at least one ref from the input
    set; at least one structure entry exists across the block's
    fields; distinctions are present and addressed (at least
    one); tags derive and are present; the existing reading
    fields are string lists when present. Any failure discards
    the whole candidate — no partial card is ever written.
    """
    text = (raw or "").strip()
    if not text or text.upper() == "NONE" or text.upper().startswith("NONE\n"):
        return None
    try:
        data = json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return None
    if not isinstance(data, dict):
        return None
    positions = {row.id: idx for idx, row in enumerate(window)}

    structure_in = data.get("structure")
    if not isinstance(structure_in, dict):
        return None
    if any(key not in STRUCTURE_FIELDS for key in structure_in):
        return None  # a field outside the block's shape
    structure: dict[str, list[dict]] = {}
    cited: list[str] = []
    entries = 0
    for field_name in STRUCTURE_FIELDS:
        raw_entries = structure_in.get(field_name) or []
        if not isinstance(raw_entries, list):
            return None
        cleaned: list[dict] = []
        for entry in raw_entries:
            if not isinstance(entry, dict):
                return None
            entry_text = entry.get("text")
            refs = entry.get("evidence_refs")
            if (
                not isinstance(entry_text, str)
                or not entry_text.strip()
                or not isinstance(refs, list)
                or not refs
                or not all(isinstance(r, str) for r in refs)
            ):
                return None
            if any(r not in positions for r in refs):
                return None  # citation outside the input set
            cleaned.append(
                {
                    "text": entry_text.strip(),
                    "evidence_refs": list(refs),
                }
            )
            cited.extend(refs)
            entries += 1
        structure[field_name] = cleaned
    if entries == 0:
        return None  # a structure block with no entries is no card

    distinctions = _string_list(data.get("distinctions"))
    if not distinctions:
        return None  # the section must be addressed, honestly
    tags = _string_list(data.get("tags"))
    if not tags:
        return None  # tags derive from the structure; none, no card

    out: dict[str, Any] = {
        "kind": CARD_SECTIONS_READING_KIND,
        "structure": structure,
        "distinctions": distinctions,
        "tags": tags,
    }
    for key in ("tensions", "open_questions", "milestones"):
        value = data.get(key)
        if value is None:
            out[key] = []
            continue
        cleaned_list = _string_list(value)
        if cleaned_list is None:
            return None
        out[key] = cleaned_list
    out["_cited_refs"] = cited
    return out


def assess_card_sections(
    store: NarrativeStore,
    user_id: str,
    thread_id: str,
    *,
    generate_fn: Callable | None = None,
) -> RecognitionResult:
    """Assess one thread for a card abstraction (Outlet D).

    The deterministic pre-filter runs first and always (S1–S3):
    card-shaped structure is detectable in the evidence without
    any model call, and a failed gate abstains before generation
    is even considered. Generation happens only when the outlet's
    own switch is on and a ``generate_fn`` is injected, and at
    most once. Writes nothing.
    """
    result = RecognitionResult(threads_examined=1)
    thread = store.get_thread(user_id, thread_id)
    if thread is None:
        result.notes.append(f"thread {thread_id}: not found — abstain")
        return result
    cutoff = _barrier_cutoff(store, user_id)
    total_rows = len(store.evidence_for(user_id, thread_id))
    window, changes, barrier_excluded = _thread_window(
        store, user_id, thread_id, cutoff
    )
    truncated = (total_rows - barrier_excluded) > MAX_EVIDENCE_WINDOW
    trace: list[str] = []

    # S1 — multiplicity and separation (G1's shape): one mention
    # is not a structure, and a structure spans more than a day.
    days = {(row.created_at or "")[:10] for row in window}
    if (
        len(window) < MIN_CARD_SECTION_POINTS
        or len(days) < MIN_CARD_SECTION_DAYS
    ):
        result.notes.append(
            f"card sections on {thread_id}: S1 abstain "
            f"({len(window)} points across {len(days)} day(s))"
        )
        return result
    trace.append(
        f"S1 pass ({len(window)} points across {len(days)} days)"
    )

    # S2 — detectable structural material, no model call: either
    # more than one subject stands in the record (relationships
    # and roles need relata) or the thread carries recorded
    # movement (a change over time is itself structural).
    entity_refs = {row.entity_ref for row in window if row.entity_ref}
    structural_changes = [
        change
        for change in changes
        if change.kind in _STRUCTURAL_CHANGE_KINDS
        and change.status in _MOVEMENT_STATUSES
    ]
    if len(entity_refs) < 2 and not structural_changes:
        result.notes.append(
            f"card sections on {thread_id}: S2 abstain "
            "(single subject, no recorded movement — no structure "
            "detectable in the record)"
        )
        return result
    trace.append(
        "S2 pass ("
        + (
            f"{len(entity_refs)} subjects"
            if len(entity_refs) >= 2
            else "recorded movement: "
            + ", ".join(sorted({c.kind for c in structural_changes}))
        )
        + ")"
    )

    # S3 — dedup against the thread's own card readings (G4's
    # reading-based discipline; the store's dismissal vocabulary
    # has no card kind and this outlet adds none): a card already
    # standing on this exact evidence is not re-proposed, and a
    # card the visitor rejected on evidence covering this window
    # is durably refused. New evidence changes the signature and
    # re-opens eligibility.
    signature = card_sections_signature(thread_id, window)
    window_ids = {row.id for row in window}
    for reading in store.readings_for(user_id, thread_id):
        payload = reading.reading or {}
        if payload.get("kind") != CARD_SECTIONS_READING_KIND:
            continue
        if (
            payload.get("sections_signature") == signature
            and reading.status in ("proposed", "accepted")
        ):
            result.notes.append(
                f"card sections on {thread_id}: S3 abstain "
                f"(card already {reading.status} on this evidence)"
            )
            return result
        if reading.status == "rejected" and (
            payload.get("sections_signature") == signature
            or window_ids.issubset(set(reading.evidence_refs or []))
        ):
            result.notes.append(
                f"card sections on {thread_id}: S3 abstain "
                "(rejected on this evidence)"
            )
            return result
    trace.append("S3 pass")

    if not card_sections_generation_enabled():
        result.notes.append(
            f"card sections on {thread_id}: pre-filter passed; "
            "generation switch off — nothing generated, "
            "nothing proposed"
        )
        return result
    if generate_fn is None:
        result.notes.append(
            f"card sections on {thread_id}: pre-filter passed; "
            "no generation injected — no candidate"
        )
        return result

    # Abstention identity (founder ruling 2026-12-07), on the
    # progression outlet's discipline: S3's evidence signature;
    # the non-evidence prompt inputs (the structural-change set
    # the prompt renders, as content keys, plus the window's
    # subjects); the outlet's instruction identity (version
    # constant + mechanical assembly digest); the backend
    # capability. A standing record abstains before spend.
    structural_refs: list[str] = []
    for change in structural_changes:
        structural_refs.extend(
            _content_keys_for_rows(window, change.evidence_refs)
        )
    context_digest = _context_digest(
        {
            "structural_kinds": sorted(
                {c.kind for c in structural_changes}
            ),
            "structural_refs": sorted(set(structural_refs)),
            "subjects": sorted(entity_refs),
        }
    )
    capability = _generation_capability_label()
    instruction_version = _instruction_identity(
        "card_sections", CARD_SECTIONS_INSTRUCTION_VERSION
    )
    condition_key = _condition_key(
        outlet="card_sections",
        evidence_signature=signature,
        context_digest=context_digest,
        instruction_version=instruction_version,
        capability=capability,
    )
    standing = _standing_discipline(
        store,
        user_id,
        outlet="card_sections",
        condition_key=condition_key,
    )
    if _standing_blocks(
        standing, f"card sections on {thread_id}", result.notes
    ):
        return result

    prompt = _CARD_SECTIONS_PROMPT.format(
        evidence=_render_evidence(window),
        movements=_render_movements(structural_changes)
        or "none recorded",
    )
    try:
        raw = generate_fn(
            prompt,
            provider_id="meta",
            user_id=user_id or None,
            operation="narrative-recognition",
            timeout=60,
        )
    except Exception as exc:
        logger.exception(
            "recognition: card-section generation failed for %s",
            thread_id,
        )
        result.abstention_reports.append(
            _technical_report(
                outlet="card_sections",
                condition_key=condition_key,
                evidence_signature=signature,
                context_digest=context_digest,
                instruction_version=instruction_version,
                capability=capability,
                failure_shape=FAILURE_SHAPE_PROVIDER_ERROR,
                retry_guidance_seconds=provider_retry_guidance_seconds(
                    exc
                ),
            )
        )
        result.notes.append(
            f"card sections on {thread_id}: generation failed — "
            "technical failure recorded, no candidate"
        )
        return result
    result.generation_calls += 1
    # Completion metadata BEFORE content, as at every outlet.
    abnormal = _abnormal_completion(raw)
    if abnormal is not None:
        result.abstention_reports.append(
            _technical_report(
                outlet="card_sections",
                condition_key=condition_key,
                evidence_signature=signature,
                context_digest=context_digest,
                instruction_version=instruction_version,
                capability=capability,
                failure_shape=_abnormal_failure_shape(abnormal),
            )
        )
        result.notes.append(
            f"card sections on {thread_id}: generation ended "
            f"abnormally ({abnormal}) — technical failure "
            "recorded, no candidate"
        )
        return result
    parsed = _parse_card_sections(raw, window=window)
    if parsed is None:
        outcome = _generation_outcome(
            raw, parsed, finish_reason=_finish_reason_of(raw)
        )
        if outcome == GEN_OUTCOME_MALFORMED:
            result.abstention_reports.append(
                _technical_report(
                    outlet="card_sections",
                    condition_key=condition_key,
                    evidence_signature=signature,
                    context_digest=context_digest,
                    instruction_version=instruction_version,
                    capability=capability,
                    failure_shape=_technical_failure_shape(raw, outcome),
                )
            )
            result.notes.append(
                f"card sections on {thread_id}: generation output "
                "malformed — technical failure recorded, "
                "no candidate"
            )
        elif outcome == GEN_OUTCOME_TECHNICAL:
            result.abstention_reports.append(
                _technical_report(
                    outlet="card_sections",
                    condition_key=condition_key,
                    evidence_signature=signature,
                    context_digest=context_digest,
                    instruction_version=instruction_version,
                    capability=capability,
                    failure_shape=_technical_failure_shape(raw, outcome),
                )
            )
            result.notes.append(
                f"card sections on {thread_id}: generation "
                "produced no completed assessment (empty or "
                "unverified completion) — technical failure "
                "recorded, no candidate"
            )
        elif outcome is not None:
            result.abstention_reports.append(
                AbstentionReport(
                    outlet="card_sections",
                    condition_key=condition_key,
                    evidence_signature=signature,
                    context_digest=context_digest,
                    instruction_version=instruction_version,
                    capability=capability,
                    outcome=outcome,
                )
            )
            result.notes.append(
                f"card sections on {thread_id}: "
                + (
                    "generation declined — no candidate"
                    if outcome == GEN_OUTCOME_ABSTENTION
                    else "generation failed validation — no candidate"
                )
            )
        return result
    cited = parsed.pop("_cited_refs")
    parsed["sections_signature"] = signature
    parsed["coverage"] = _coverage_note(
        window, truncated=truncated, barrier_excluded=barrier_excluded
    )
    positions = {row.id: idx for idx, row in enumerate(window)}
    ordered_refs = tuple(sorted(set(cited), key=positions.__getitem__))
    result.candidates.append(
        CardSectionCandidate(
            thread_id=thread_id,
            reading=parsed,
            evidence_refs=ordered_refs,
            gate_trace=tuple(trace),
        )
    )
    result.completion_reports.append(
        CompletionReport(
            outlet="card_sections", condition_key=condition_key
        )
    )
    return result


# ---------------------------------------------------------------------------
# Proposal — the only writer, through existing transitions only
# ---------------------------------------------------------------------------


def _evidence_keys_for(
    store: NarrativeStore,
    user_id: str,
    thread_ids: tuple[str, ...] | list[str],
    row_ids: tuple[str, ...] | list[str],
) -> list[str]:
    """Content keys ("<kind>:<id>") for cited evidence row ids,
    resolved over the given threads — the grounds half of a
    dismissal signature, addressed by ref so rebuilt rows (new
    row ids, same refs) key identically. Unresolvable ids are
    absent, never invented."""
    wanted = set(row_ids)
    keys_by_row_id: dict[str, str] = {}
    for thread_id in thread_ids:
        for row in store.evidence_for(user_id, thread_id):
            if row.id in wanted:
                keys_by_row_id[row.id] = (
                    f"{row.ref_kind}:{row.ref_id}"
                )
    return [keys_by_row_id[r] for r in row_ids if r in keys_by_row_id]


def _is_dismissed(
    store: NarrativeStore, user_id: str, *, kind: str, signature: str
) -> bool:
    """Consult dismissal memory, failure-isolated.

    A failed check is logged and treated as not dismissed — the
    same direction the review side's dismissal write fails
    (PR #440): the memory layer never breaks the primary act.
    The decided proposal's terminal status is the first layer;
    this check is the second, against re-proposal.
    """
    try:
        return store.is_dismissed(user_id, kind=kind, signature=signature)
    except Exception:
        logger.exception(
            "recognition: dismissal check failed for %s; "
            "proposing without it",
            kind,
        )
        return False


def propose_all(
    store: NarrativeStore, user_id: str, result: RecognitionResult
) -> list[str]:
    """Write a result's candidates as proposals. Returns their ids.

    Each candidate goes through exactly one existing transition —
    ``propose_reading`` for progressions and card sections,
    ``set_fitting`` (status proposed, proposed_by steward) for
    fittings, ``propose_correspondence`` for correspondences. A
    store refusal (e.g. F2's durable-rejection raise) is logged
    and skipped: a refused proposal leaves no row and never fails
    the pass.

    Dismissal memory is consulted HERE — at the final
    proposal-write, per candidate, immediately before its write
    (Consultation 1 disposition, 2026-11-25) — for the two kinds
    that carry it: fittings and correspondences. A rejection
    recorded while this pass was still assessing therefore gates
    the equivalent candidate in this same pass. The check lives
    only on this autonomous path: the shared writers
    (``set_fitting``, ``propose_correspondence``) consult no
    dismissal state, so a visitor-initiated proposal is never
    barred by it.
    """
    written: list[str] = []
    for candidate in result.candidates:
        try:
            if isinstance(candidate, ProgressionCandidate):
                reading = store.propose_reading(
                    user_id,
                    candidate.thread_id,
                    author="steward",
                    reading=candidate.reading,
                    evidence_refs=list(candidate.evidence_refs),
                )
                written.append(reading.id)
            elif isinstance(candidate, CardSectionCandidate):
                reading = store.propose_reading(
                    user_id,
                    candidate.thread_id,
                    author="steward",
                    reading=candidate.reading,
                    evidence_refs=list(candidate.evidence_refs),
                )
                written.append(reading.id)
            elif isinstance(candidate, FittingCandidate):
                signature = fitting_signature_from_keys(
                    candidate.thread_id,
                    candidate.lens_id,
                    _evidence_keys_for(
                        store,
                        user_id,
                        (candidate.thread_id,),
                        candidate.evidence_refs,
                    ),
                )
                if _is_dismissed(
                    store, user_id, kind="fitting", signature=signature
                ):
                    logger.info(
                        "recognition: fitting proposal dismissed "
                        "by verdict memory; skipped"
                    )
                    continue
                fitting = store.set_fitting(
                    user_id,
                    candidate.thread_id,
                    lens_id=candidate.lens_id,
                    evidence_refs=list(candidate.evidence_refs),
                    proposed_by="steward",
                    status="proposed",
                )
                written.append(fitting.id)
            elif isinstance(candidate, CorrespondenceCandidate):
                signature = correspondence_signature_from_fields(
                    candidate.thread_ids,
                    candidate.proposed_relationship,
                    candidate.mapping,
                    _evidence_keys_for(
                        store,
                        user_id,
                        candidate.thread_ids,
                        candidate.evidence_refs,
                    ),
                )
                if _is_dismissed(
                    store,
                    user_id,
                    kind="correspondence",
                    signature=signature,
                ):
                    logger.info(
                        "recognition: correspondence proposal "
                        "dismissed by verdict memory; skipped"
                    )
                    continue
                outcome = propose_correspondence(
                    store,
                    user_id,
                    evidence_refs=list(candidate.evidence_refs),
                    structural_tension=candidate.structural_tension,
                    proposed_relationship=candidate.proposed_relationship,
                    candidate_metaphor=candidate.candidate_metaphor,
                    mapping=candidate.mapping,
                    limitations=candidate.limitations,
                )
                if outcome.correspondence is not None:
                    written.append(outcome.correspondence.id)
                else:
                    logger.info(
                        "recognition: correspondence abstained at "
                        "write time: %s",
                        outcome.abstention_reason,
                    )
        except ValueError:
            logger.exception(
                "recognition: proposal refused by the store; skipped"
            )
    return written


# ---------------------------------------------------------------------------
# The pass — what the sweep calls
# ---------------------------------------------------------------------------


class _CallBudget:
    """A generate_fn wrapper enforcing a per-pass call cap.

    Past the cap the wrapper declines (``NONE``) without calling
    the wrapped function — budget exhaustion reads exactly like a
    generator decline downstream: no candidate, no row.
    """

    def __init__(self, fn: Callable | None, limit: int) -> None:
        self._fn = fn
        self._limit = limit
        self.used = 0

    def __call__(self, prompt: str, **kwargs: Any) -> str:
        if self._fn is None or self.used >= self._limit:
            return "NONE"
        self.used += 1
        return self._fn(prompt, **kwargs)


def _record_abstention_reports(
    store: NarrativeStore,
    user_id: str,
    result: RecognitionResult,
    *,
    real_spend: bool,
) -> list[AbstentionReport]:
    """Write a result's outcome reports — when a real call
    occurred. Returns the reports actually written.

    Only the pass can know a real call occurred: the budgets count
    real calls, and a budget wrapper's synthetic NONE (cap
    reached, no call made) produces a report indistinguishable
    from a real decline's at the assess layer — a technical-
    failure report included, since the wrapper's NONE classifies
    as an unverified completion. ``real_spend`` is the outlet
    budget's delta across the assess call, so budget exhaustion
    records nothing and never poisons a window that was not
    assessed. Writes are failure-isolated: a failed record
    loses expenditure protection for one window, never the pass.
    """
    if not real_spend:
        return []
    written: list[AbstentionReport] = []
    for report in result.abstention_reports:
        try:
            store.record_generation_abstention(
                user_id,
                outlet=report.outlet,
                condition_key=report.condition_key,
                evidence_signature=report.evidence_signature,
                context_digest=report.context_digest,
                instruction_version=report.instruction_version,
                capability=report.capability,
                outcome=report.outcome,
                failure_shape=report.failure_shape,
                retry_guidance_seconds=report.retry_guidance_seconds,
            )
            written.append(report)
        except Exception:
            logger.exception(
                "recognition: abstention record failed for %s; "
                "pass continues",
                report.outlet,
            )
    return written


def _clear_completion_reports(
    store: NarrativeStore,
    user_id: str,
    result: RecognitionResult,
) -> None:
    """End the technical-failure run of every key whose
    assessment completed in this result (a candidate was
    produced): the failure history remains in the record, but
    it no longer gates. Failure-isolated, like the outcome
    writes: a failed clear loses nothing but the clearing."""
    for report in result.completion_reports:
        try:
            store.clear_generation_failure_state(
                user_id,
                outlet=report.outlet,
                condition_key=report.condition_key,
            )
        except Exception:
            logger.exception(
                "recognition: failure-state clear failed for %s; "
                "pass continues",
                report.outlet,
            )


def run_recognition_pass(
    store: NarrativeStore,
    user_id: str,
    *,
    generate_fn: Callable | None = None,
) -> RecognitionResult:
    """One recognition pass for one user: assess + propose.

    Gated on the master switch (the sweep also gates; this is the
    second lock on the same door). Per-thread failures are logged
    and swallowed — a failed proposal can never break the sweep
    operation that produced the evidence (derivation's control
    invariant). Generation is budgeted per pass: progressions ≤
    ``MAX_PROGRESSION_GENERATIONS_PER_PASS``, correspondences ≤
    ``MAX_CORRESPONDENCE_GENERATIONS_PER_PASS``, card sections ≤
    ``MAX_CARD_SECTION_GENERATIONS_PER_PASS`` (and Outlets C and
    D additionally require their own switches, inside their
    assess functions).
    """
    merged = RecognitionResult()
    if not recognition_enabled():
        merged.notes.append("recognition switch off — pass skipped")
        return merged
    progression_budget = _CallBudget(
        generate_fn, MAX_PROGRESSION_GENERATIONS_PER_PASS
    )
    correspondence_budget = _CallBudget(
        generate_fn, MAX_CORRESPONDENCE_GENERATIONS_PER_PASS
    )
    card_budget = _CallBudget(
        generate_fn, MAX_CARD_SECTION_GENERATIONS_PER_PASS
    )
    threads = [
        thread
        for thread in store.threads_for(user_id, limit=None)
        if thread.status in PASS_THREAD_STATUSES
    ]
    for thread in threads:
        try:
            spent_before = progression_budget.used
            result = assess_thread(
                store,
                user_id,
                thread.id,
                generate_fn=(
                    progression_budget if generate_fn is not None else None
                ),
            )
            merged.abstention_reports.extend(
                _record_abstention_reports(
                    store,
                    user_id,
                    result,
                    real_spend=progression_budget.used > spent_before,
                )
            )
            _clear_completion_reports(store, user_id, result)
            merged.completion_reports.extend(result.completion_reports)
            propose_all(store, user_id, result)
            merged.candidates.extend(result.candidates)
            merged.notes.extend(result.notes)
            merged.threads_examined += 1
        except Exception:
            logger.exception(
                "recognition: thread %s failed; pass continues",
                thread.id,
            )
        try:
            spent_before = card_budget.used
            card_result = assess_card_sections(
                store,
                user_id,
                thread.id,
                generate_fn=(
                    card_budget if generate_fn is not None else None
                ),
            )
            merged.abstention_reports.extend(
                _record_abstention_reports(
                    store,
                    user_id,
                    card_result,
                    real_spend=card_budget.used > spent_before,
                )
            )
            _clear_completion_reports(store, user_id, card_result)
            merged.completion_reports.extend(
                card_result.completion_reports
            )
            propose_all(store, user_id, card_result)
            merged.candidates.extend(card_result.candidates)
            merged.notes.extend(card_result.notes)
        except Exception:
            logger.exception(
                "recognition: card sections for thread %s failed; "
                "pass continues",
                thread.id,
            )
    try:
        spent_before = correspondence_budget.used
        pair_result = assess_pairs(
            store,
            user_id,
            generate_fn=(
                correspondence_budget if generate_fn is not None else None
            ),
        )
        merged.abstention_reports.extend(
            _record_abstention_reports(
                store,
                user_id,
                pair_result,
                real_spend=correspondence_budget.used > spent_before,
            )
        )
        _clear_completion_reports(store, user_id, pair_result)
        merged.completion_reports.extend(pair_result.completion_reports)
        propose_all(store, user_id, pair_result)
        merged.candidates.extend(pair_result.candidates)
        merged.detections.extend(pair_result.detections)
        merged.pairs_examined += pair_result.pairs_examined
        merged.notes.extend(pair_result.notes)
    except Exception:
        logger.exception("recognition: pair assessment failed")
    merged.generation_calls = (
        progression_budget.used
        + correspondence_budget.used
        + card_budget.used
    )
    return merged

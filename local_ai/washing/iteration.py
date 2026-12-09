"""
S6: bounded iterative remediation inside the sealed washing environment
(founder direction 2026-12-08 22:52 + 23:06; design establishment and
reconciliation of 2026-12-08; implementation authorized 2026-12-09).

Two distinct acts, never conflated:

- **Iterative remediation** — when the single-pass identity stage leaves
  residuals the gate would refuse on, a bounded loop (cap:
  ``REMEDIATION_ROUND_CAP`` = 3 rounds beyond the initial pass) may
  apply additional substitution passes, inside the sealed environment,
  in an attempt to reach a payload the detector reads as clean.
- **Final release authorization** — unchanged and fail-closed, in
  ``capability.wash``: remediation only produces a candidate payload
  (the identity-stage artefact). Release still requires the destination
  policy, the security stage, the full final gate and the independent
  coverage assertions, exactly as in v5.

The one mechanism everything hangs on: **original coordinates**. Every
transform here (masking, identity substitution, a remediation
substitution) produces, alongside its output text, a composable
**segment table**; every finding, span and fidelity check is expressed
against the ORIGINAL document. A span in any payload translates to
original coordinates mechanically, and a span that cannot be translated
without crossing a replacement segment is detectably non-literal — it
is a blocker, never a substitution target.

Properties (design establishment sections, as reconciled):

- Restoration: remediation substitutes only findings whose translated
  original span lies entirely within literal segments; surfaces are
  sliced from the ORIGINAL, never from a payload; occurrence records
  carry original offsets, so the token map's occurrence list stays in
  original order and ``restore`` pairs occurrences correctly across
  passes. Before any release decision the identity artefact passes a
  self-check (pseudonymized: byte-exact ``restore`` + per-token
  occurrence-count equality; plain: segment-table reconstruction from
  the ledger). Failure is an integrity refusal.
- Provenance: one ledger accumulates every substitution (pass, class,
  source, origin category — initial vs emergent — original offsets,
  surface; sealed, never serialized). Cross-pass name-part propagation
  is NOT performed: an emergent bare part mints its own token keyed by
  its own original surface (identity resolution across passes stands
  outside authorization).
- Token immunity: detection for residuals runs on a segment-producing
  mask whose masked text is byte-identical to the gate's own masking
  (``verify_identity_clean``'s two substitutions, instrumented); a
  finding that intersects a placeholder or a token segment is a
  blocker, never substituted.
- Operative preservation: the protected registry (computed once, on
  the original, from the initial analysis — classifier-backed temporal
  findings + label-only quantity spans) governs remediation
  eligibility under the reconciled precedence (P1 labelled identity
  never protected; P2 any other intersection blocks; P3 never trim;
  P4 the bounded ``operative_time_substituted`` exception), and a
  per-pass fidelity check verifies mechanically that no protected span
  was damaged.
- Convergence calculus (reconciliation (e)): progress is >= 1 resolved
  targeted triple; residual counts need not fall. The design's
  ``remediation_stalled`` / ``remediation_oscillation`` states are
  RETIRED — under monotone substitution an applied target can never
  re-enter a residual set, so if one is ever measured the machinery is
  broken: that is an integrity failure, asserted in the loop. Reachable
  terminal states: converged / ``remediation_exhausted`` /
  ``remediation_overlap_ambiguity`` / ``remediation_integrity_failure``
  / ``remediation_detector_changed``, with deterministic precedence
  integrity > detector changed > ambiguity > exhausted (integrity and
  detector-change refuse immediately, mid-loop).
- Meaning invariant: monotone substitution over original spans only —
  every payload is the original with holes, never a rewritten
  document. The invariant prevents rewriting, not over-substitution;
  the trace therefore records the erosion measures (initial and
  remediation-only substitution fractions, original bytes consumed,
  class/source distributions, local substitution density, operative
  preservation). NO universal substitution-fraction threshold refuses
  (founder decision 2026-12-08 23:06 (2)) — the measures are recorded;
  thresholds follow calibration.
- Detector constancy: identity version, recognizer availability and
  recognizer model identity are pinned at entry and checked at every
  invocation; a mid-loop flip refuses ``remediation_detector_changed``.
  Detector invocations are counted separately from substitution rounds
  (worst case 5 loop-side: 1 initial analysis + 1 residual re-scan +
  <= 1 re-scan per round; the final gate's re-scan is the gate's, not
  the loop's).
- Coverage assurance is NEVER consulted inside the loop and its
  failures are never fed back into it; it runs once, post-convergence,
  at the final gate in ``capability.wash`` (design section 7).

The loop is not the interactive path: it engages only when the initial
re-scan finds residuals, inside ``capability.wash``'s identity stage.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Callable, Optional

from . import identity, recognition
from .identity import DetectionResult, IdentityFinding
from .tokens import OpaqueTokenMap, WASH_TOKEN_RE

ITERATION_VERSION = "washing_iteration_v1"

#: Provisional cap on remediation rounds beyond the initial pass
#: (founder decision 2026-12-08 23:06 (1)). A named constant in the
#: implementation, not a policy knob.
REMEDIATION_ROUND_CAP = 3

REASON_EXHAUSTED = "remediation_exhausted"
REASON_AMBIGUITY = "remediation_overlap_ambiguity"
REASON_INTEGRITY = "remediation_integrity_failure"
REASON_DETECTOR_CHANGED = "remediation_detector_changed"

_CLASS_LABEL = {name: token for name, _src, token in identity.CLASS_TABLE}

# The gate's plain-token mask pattern, imported (not copied) so the
# loop's masked view cannot drift from the gate's.
_PLAIN_TOKEN_RE = identity._PLAIN_TOKEN_RE


# ------------------------------------------------------------ segment table

@dataclass(frozen=True)
class Segment:
    """One output span of a transform, attributed to its input span.

    ``literal``: output bytes are byte-identical to the input span
    (``in_end - in_start == out_end - out_start``). ``replacement``:
    output bytes were produced by a substitution of the input span.
    Coordinates are Unicode code-point indices, half-open.
    """

    kind: str
    in_start: int
    in_end: int
    out_start: int
    out_end: int


@dataclass(frozen=True)
class SegmentTable:
    """A transform's full attribution: ordered segments tiling the
    input and the output, each exactly once."""

    segments: tuple[Segment, ...]
    in_len: int
    out_len: int

    def translate_output_span(
        self, start: int, end: int
    ) -> tuple[str, Optional[tuple[int, int]]]:
        """
        Three-valued translation of an OUTPUT span to input coordinates
        (reconciliation (b)): ``("literal", (s, e))`` — an exact
        contiguous literal preimage exists; ``("replacement", None)``
        — the span lies inside one replacement segment (replacement
        ancestry); ``("partial", None)`` — the span crosses a
        replacement boundary. Only the first is substitutable.
        """
        if start < 0 or end > self.out_len or start > end:
            return "partial", None
        covering = [
            seg for seg in self.segments
            if seg.out_start < end and start < seg.out_end
        ]
        if not covering:
            return "partial", None
        if all(seg.kind == "literal" for seg in covering):
            first, last = covering[0], covering[-1]
            istart = first.in_start + (start - first.out_start)
            iend = last.in_start + (end - last.out_start)
            return "literal", (istart, iend)
        if all(seg.kind == "replacement" for seg in covering):
            # wholly derived from replacement segments (one token, or
            # abutting replacements): replacement ancestry
            return "replacement", None
        return "partial", None

    def forward_translate(
        self, start: int, end: int
    ) -> Optional[tuple[int, int]]:
        """INPUT span -> OUTPUT span, when the input span is covered
        entirely by literal segments; otherwise None."""
        covering = [
            seg for seg in self.segments
            if seg.in_start < end and start < seg.in_end
        ]
        if not covering or any(seg.kind != "literal" for seg in covering):
            return None
        first, last = covering[0], covering[-1]
        return (
            first.out_start + (start - first.in_start),
            last.out_start + (end - last.in_start),
        )

    def compose(self, other: "SegmentTable") -> "SegmentTable":
        """Compose: ``self`` maps X->Y, ``other`` maps Y->Z; the result
        maps X->Z. Total: every output byte is accounted for by exactly
        one segment. A literal piece of ``other`` falling inside a
        replacement segment of ``self`` becomes a replacement segment
        carrying that segment's full input span (replacement ancestry);
        a replacement segment of ``other`` becomes one replacement
        segment whose input span covers the X-spans it touches."""
        assert self.out_len == other.in_len, "segment tables do not compose"
        out: list[Segment] = []
        a_idx = 0
        a_segs = self.segments
        for b in other.segments:
            pieces: list[Segment] = []
            y = b.in_start
            while y < b.in_end:
                while a_idx < len(a_segs) and a_segs[a_idx].out_end <= y:
                    a_idx += 1
                a = a_segs[a_idx]
                piece_end = min(b.in_end, a.out_end)
                piece_len = piece_end - y
                out_start = b.out_start + (y - b.in_start)
                if a.kind == "literal":
                    x_start = a.in_start + (y - a.out_start)
                    pieces.append(Segment(
                        "literal", x_start, x_start + piece_len,
                        out_start, out_start + piece_len,
                    ))
                else:
                    pieces.append(Segment(
                        "replacement", a.in_start, a.in_end,
                        out_start, out_start + piece_len,
                    ))
                y = piece_end
            if b.kind == "replacement":
                if pieces:
                    out.append(Segment(
                        "replacement",
                        pieces[0].in_start, pieces[-1].in_end,
                        b.out_start, b.out_end,
                    ))
                else:  # zero-length replacement output: keep the segment
                    out.append(Segment(
                        "replacement", b.in_start, b.in_end,
                        b.out_start, b.out_end,
                    ))
            else:
                out.extend(pieces)
        return SegmentTable(tuple(out), self.in_len, other.out_len)


def apply_substitutions(
    text: str, subs: list[tuple[int, int, str]]
) -> tuple[str, SegmentTable]:
    """
    Apply disjoint substitutions (input coords, any order) to ``text``;
    return the new text and the segment table input -> output. This is
    ``identity.substitute_findings``' operation, instrumented to emit
    its attribution (reconciliation section 1).
    """
    ordered = sorted(subs, key=lambda s: (s[0], s[1]))
    segments: list[Segment] = []
    parts: list[str] = []
    in_cursor = 0
    out_cursor = 0
    for start, end, replacement in ordered:
        if start > in_cursor:
            lit = text[in_cursor:start]
            segments.append(Segment(
                "literal", in_cursor, start, out_cursor, out_cursor + len(lit)
            ))
            parts.append(lit)
            out_cursor += len(lit)
        segments.append(Segment(
            "replacement", start, end, out_cursor, out_cursor + len(replacement)
        ))
        parts.append(replacement)
        out_cursor += len(replacement)
        in_cursor = end
    if in_cursor < len(text):
        lit = text[in_cursor:]
        segments.append(Segment(
            "literal", in_cursor, len(text), out_cursor, out_cursor + len(lit)
        ))
        parts.append(lit)
        out_cursor += len(lit)
    return "".join(parts), SegmentTable(tuple(segments), len(text), out_cursor)


def mask_with_table(text: str) -> tuple[str, SegmentTable]:
    """
    The gate's masking (``verify_identity_clean``: opaque tokens ->
    ``[[WASH_REF]]``, then plain class tokens -> ``" token "``),
    instrumented to emit its segment table. The masked TEXT is
    byte-identical to the gate's — behavioural identity with the gate
    is a test obligation (reconciliation section 1); only the loop gets
    the table.
    """
    subs = [
        (m.start(), m.end(), "[[WASH_REF]]")
        for m in WASH_TOKEN_RE.finditer(text)
    ]
    intermediate, table1 = apply_substitutions(text, subs)
    subs2 = [
        (m.start(), m.end(), " token ")
        for m in _PLAIN_TOKEN_RE.finditer(intermediate)
    ]
    masked, table2 = apply_substitutions(intermediate, subs2)
    return masked, table1.compose(table2)


# ------------------------------------------------------------------- ledger

@dataclass(frozen=True)
class LedgerEntry:
    """One substitution, recorded at substitution time from the
    translated original span. Sealed: surfaces live here and in the
    token map only — never in a payload or a trace."""

    pass_index: int
    class_name: str
    source: str
    origin: str  # "initial" | "emergent"
    first_seen_scan: Optional[int]
    start: int  # original coordinates
    end: int
    surface: str
    tier: int
    # Pass-1 S3 absorption: where the absorbed ZIP tail begins, when
    # the finding's span was extended by _absorb_trailing_zips.
    absorbed_tail_start: Optional[int] = None


@dataclass
class RemediationLedger:
    entries: list[LedgerEntry] = field(default_factory=list)
    # Per detection pass (1 = initial analysis; 2.. = residual scans):
    # the RAW candidate spans (class + original-coord span where the
    # pass's text is the original; masked-view passes record their own
    # coordinates and are used for counts only). Retained for the
    # boundary-shift (T1) analysis (reconciliation (f)).
    raw_candidates_by_pass: dict[int, tuple[tuple[int, int, str], ...]] = (
        field(default_factory=dict)
    )

    def surface_for(self, start: int, end: int) -> Optional[str]:
        for e in self.entries:
            if e.start == start and e.end == end:
                return e.surface
        return None


# ------------------------------------------------------------- driver types

@dataclass
class IdentityStageOutcome:
    """The identity stage's result for ``capability.wash``."""

    artefact: Optional[str]  # None on refusal
    refusal_reasons: tuple[str, ...]
    recognizer_available: Optional[bool]
    summary: dict[str, int] = field(default_factory=dict)
    coverage: dict[str, dict[str, int]] = field(default_factory=dict)
    temporal_record: tuple[dict[str, object], ...] = ()
    ambiguous_parts: int = 0
    cluster_record: tuple[dict[str, object], ...] = ()
    iteration_record: dict[str, object] = field(default_factory=dict)


class _LoopRefusal(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def _detector_state() -> tuple[str, bool, str, Optional[str]]:
    st = recognition.status()
    return (
        identity.IDENTITY_WASH_VERSION,
        st.available,
        st.model,
        st.model_version,
    )


def _by_class(triples) -> dict[str, int]:
    counts: dict[str, int] = {}
    for cls, _s, _e in triples:
        counts[cls] = counts.get(cls, 0) + 1
    return counts


class RemediationDriver:
    """
    The S6 loop over one material. ``detect_all_fn`` is injectable so
    the terminal-state machinery is exercisable deterministically with
    a stub detector (the real recognizer is not a test oracle for
    state machinery); ``_scan_residuals`` is overridable for fault
    injection (reconciliation (e): the impossible states are exercised
    by deliberately re-reporting a consumed target).
    """

    def __init__(
        self,
        material: str,
        *,
        pseudonymize: bool,
        token_map: Optional[OpaqueTokenMap],
        detect_all_fn: Callable[[str], DetectionResult] = identity.detect_all,
    ):
        self.material = material or ""
        self.pseudonymize = pseudonymize
        self.token_map = token_map
        self._detect_all = detect_all_fn
        self.ledger = RemediationLedger()
        self.invocations = 0
        self.pin: Optional[tuple[str, bool, str, Optional[str]]] = None
        self.records: list[dict[str, object]] = []
        self.summary: dict[str, int] = {}
        self.coverage: dict[str, dict[str, int]] = {}
        self.terminal_state = "not_engaged"
        self.engaged = False
        self.self_check = "not_run"
        self.rounds_used = 0
        self._initial: Optional[DetectionResult] = None
        self._registry: tuple[identity.ProtectedSpan, ...] = ()

    # ---------------------------------------------------------- utilities

    def _detect(self, text: str) -> DetectionResult:
        self.invocations += 1
        return self._detect_all(text)

    def _check_detector(self, result: DetectionResult) -> None:
        state = _detector_state()
        if state != self.pin or result.recognizer_available != self.pin[1]:
            raise _LoopRefusal(REASON_DETECTOR_CHANGED)

    def _detector_record(self) -> dict[str, object]:
        assert self.pin is not None
        return {
            "identity_version": self.pin[0],
            "recognizer_available": self.pin[1],
            "recognizer_model": self.pin[2],
        }

    def _record_substitution(self, finding_source: str, entry: LedgerEntry) -> None:
        self.ledger.entries.append(entry)
        key = f"identity:{entry.class_name}"
        self.summary[key] = self.summary.get(key, 0) + 1
        bucket = identity.coverage_bucket(finding_source)
        counts = self.coverage.setdefault(bucket, {})
        counts[entry.class_name] = counts.get(entry.class_name, 0) + 1

    def _entry_damages(self, e: LedgerEntry, p: identity.ProtectedSpan) -> bool:
        """Does ledger entry ``e`` damage protected span ``p``? Judged
        by the same ``_registry_veto`` precedence that licensed the
        entry's own stage: pass-1 entries under the pass-1 rule,
        remediation entries under P2 unmodified. One licensing
        subtlety: the registry filter runs BEFORE S3 ZIP absorption
        in ``detect_all``, so an absorbed finding is judged on its
        core span; an intersection lying entirely inside the absorbed
        tail is a protected reading of the ZIP region itself (the
        recognizer reading "CA 95010" as a date) — a sub-reading of
        the absorbed text, licensed exactly as the pattern fragment
        rule licenses sub-readings of a match."""
        if not (e.start < p.end and p.start < e.end):
            return False
        if (
            e.absorbed_tail_start is not None
            and p.start >= e.absorbed_tail_start
        ):
            return False
        probe = IdentityFinding(
            start=e.start, end=e.end, class_name=e.class_name,
            label="", source=e.source, matched="",
        )
        return identity._registry_veto(
            probe, e.tier, (p,), remediation=e.pass_index > 1
        )

    def _fidelity_violated(self) -> bool:
        """Per-pass fidelity check: no protected span may be damaged by
        a substitution except under the exact precedence that licensed
        it — checked mechanically against the ledger (segment-table
        bookkeeping), never by text search."""
        return any(
            self._entry_damages(e, p)
            for p in self._registry
            for e in self.ledger.entries
        )

    def _operative_preserved(self) -> int:
        return sum(
            1
            for p in self._registry
            if not any(
                self._entry_damages(e, p) for e in self.ledger.entries
            )
        )

    # ------------------------------------------------------- substitution

    def _apply_findings(
        self,
        text: str,
        findings: tuple[IdentityFinding, ...],
        *,
        pass_index: int,
        origin: str,
    ) -> tuple[str, SegmentTable]:
        subs: list[tuple[int, int, str]] = []
        for f in sorted(findings, key=lambda f: f.start):
            if self.pseudonymize:
                assert self.token_map is not None
                replacement = self.token_map.add(
                    f.token_original or f.matched,
                    f.class_name,
                    surface=f.matched,
                    original_offset=f.start,
                    pass_index=pass_index,
                )
            else:
                replacement = f.label
            subs.append((f.start, f.end, replacement))
            self._record_substitution(f.source, LedgerEntry(
                pass_index=pass_index, class_name=f.class_name,
                source=f.source, origin=origin, first_seen_scan=None,
                start=f.start, end=f.end, surface=f.matched,
                tier=identity.class_tier(f.class_name),
                absorbed_tail_start=f.absorbed_tail_start,
            ))
        return apply_substitutions(text, subs)

    def _apply_triples(
        self,
        payload: str,
        table: SegmentTable,
        triples: dict[tuple[str, int, int], str],
        *,
        pass_index: int,
        first_seen: dict[tuple[str, int, int], int],
    ) -> tuple[str, SegmentTable]:
        subs: list[tuple[int, int, str]] = []
        for (cls, start, end), source in sorted(
            triples.items(), key=lambda kv: kv[0][1]
        ):
            surface = self.material[start:end]
            forward = table.forward_translate(start, end)
            if forward is None:
                # An eligible (literal-translated) triple must forward-
                # translate; failure is broken bookkeeping.
                raise _LoopRefusal(REASON_INTEGRITY)
            if self.pseudonymize:
                assert self.token_map is not None
                replacement = self.token_map.add(
                    surface, cls, surface=surface,
                    original_offset=start, pass_index=pass_index,
                )
            else:
                replacement = _CLASS_LABEL[cls]
            subs.append((forward[0], forward[1], replacement))
            self._record_substitution(source, LedgerEntry(
                pass_index=pass_index, class_name=cls, source=source,
                origin="emergent",
                first_seen_scan=first_seen.get((cls, start, end)),
                start=start, end=end, surface=surface,
                tier=identity.class_tier(cls),
            ))
        new_payload, round_table = apply_substitutions(payload, subs)
        return new_payload, table.compose(round_table)

    # ------------------------------------------------------------- scans

    def _scan_residuals(
        self, payload: str, table: SegmentTable
    ) -> tuple[dict[tuple[str, int, int], str], list[tuple[str, str]], DetectionResult]:
        """
        One residual re-scan: mask (segment-producing), detect on the
        masked view, translate every finding to original coordinates.
        Returns (literal triples -> source, blockers, the scan result).
        A finding with replacement ancestry or a partial intersection
        is a blocker — recorded, never substituted.
        """
        masked, mask_table = mask_with_table(payload)
        result = self._detect(masked)
        self._check_detector(result)
        composed = table.compose(mask_table)
        triples: dict[tuple[str, int, int], str] = {}
        blockers: list[tuple[str, str]] = []
        for f in result.findings:
            kind, span = composed.translate_output_span(f.start, f.end)
            if kind == "literal" and span is not None:
                triples.setdefault((f.class_name, span[0], span[1]), f.source)
            else:
                blockers.append((f.class_name, kind))
        return triples, blockers, result

    def _eligibility(
        self, triples: dict[tuple[str, int, int], str]
    ) -> tuple[dict[tuple[str, int, int], str], dict[tuple[str, int, int], str]]:
        """Split residual triples into (eligible, vetoed) under the
        reconciled precedence, in ORIGINAL coordinates. P1: a triple
        whose span intersects a tier-0 labelled finding of the INITIAL
        analysis is identity the registry must not immunize."""
        initial_labelled = [
            f for f in (self._initial.findings if self._initial else ())
            if identity.class_tier(f.class_name) == 0
        ]
        eligible: dict[tuple[str, int, int], str] = {}
        vetoed: dict[tuple[str, int, int], str] = {}
        for triple, source in triples.items():
            cls, start, end = triple
            if any(start < f.end and f.start < end for f in initial_labelled):
                eligible[triple] = source
                continue
            probe = IdentityFinding(
                start=start, end=end, class_name=cls, label="",
                source=source, matched="",
            )
            if identity._registry_veto(
                probe, identity.class_tier(cls), self._registry,
                remediation=True,
            ):
                vetoed[triple] = source
            else:
                eligible[triple] = source
        return eligible, vetoed

    # --------------------------------------------------------- self-check

    def _run_self_check(self, artefact: str, table: SegmentTable) -> bool:
        """Reconciliation (a): the identity artefact's integrity check,
        inside the sealed environment, before any release decision."""
        if self.pseudonymize:
            assert self.token_map is not None
            result = self.token_map.restore(artefact)
            if not result.integrity_ok or result.unresolved_tokens:
                return False
            if result.text != self.material:
                return False
            payload_counts = Counter(
                m.group(0) for m in WASH_TOKEN_RE.finditer(artefact)
            )
            recorded = set(self.token_map.recorded_tokens())
            if set(payload_counts) != recorded:
                return False
            return all(
                self.token_map.occurrence_count(tok) == n
                for tok, n in payload_counts.items()
            )
        parts: list[str] = []
        for seg in table.segments:
            if seg.kind == "literal":
                parts.append(self.material[seg.in_start:seg.in_end])
            else:
                surface = self.ledger.surface_for(seg.in_start, seg.in_end)
                if surface is None:
                    return False
                parts.append(surface)
        return "".join(parts) == self.material

    # -------------------------------------------------------------- trace

    def _totals(self) -> dict[str, object]:
        total_bytes = len(self.material.encode("utf-8"))
        initial_bytes = sum(
            len(e.surface.encode("utf-8"))
            for e in self.ledger.entries if e.pass_index == 1
        )
        remediation_bytes = sum(
            len(e.surface.encode("utf-8"))
            for e in self.ledger.entries if e.pass_index > 1
        )
        starts = sorted(e.start for e in self.ledger.entries)
        density = 0
        for i, s in enumerate(starts):
            n = 0
            for t in starts[i:]:
                if t < s + 1000:
                    n += 1
                else:
                    break
            density = max(density, n)
        return {
            "substitutions_by_class": dict(Counter(
                e.class_name for e in self.ledger.entries
            )),
            "substituted_bytes_initial": initial_bytes,
            "substituted_bytes_remediation": remediation_bytes,
            "original_bytes": total_bytes,
            "initial_fraction": (
                round(initial_bytes / total_bytes, 6) if total_bytes else 0.0
            ),
            "remediation_fraction": (
                round(remediation_bytes / total_bytes, 6) if total_bytes else 0.0
            ),
            "total_fraction": (
                round((initial_bytes + remediation_bytes) / total_bytes, 6)
                if total_bytes else 0.0
            ),
            "class_distribution": dict(Counter(
                e.class_name for e in self.ledger.entries
            )),
            "source_distribution": dict(Counter(
                identity.coverage_bucket(e.source) for e in self.ledger.entries
            )),
            "max_local_density_per_1000": density,
            "operative_preserved": self._operative_preserved(),
            "operative_total": len(self._registry),
        }

    def _iteration_record(self) -> dict[str, object]:
        return {
            "version": ITERATION_VERSION,
            "engaged": self.engaged,
            "rounds_used": self.rounds_used,
            "detector_invocations": self.invocations,
            "terminal_state": self.terminal_state,
            "passes": self.records,
            "totals": self._totals(),
            "integrity_self_check": self.self_check,
            "token_survival": "not_run",
        }

    def _outcome(
        self, artefact: Optional[str], reasons: tuple[str, ...]
    ) -> IdentityStageOutcome:
        initial = self._initial
        return IdentityStageOutcome(
            artefact=artefact,
            refusal_reasons=reasons,
            recognizer_available=(
                initial.recognizer_available if initial is not None else None
            ),
            summary=self.summary,
            coverage=self.coverage,
            temporal_record=tuple(
                {"kind": t.kind, "start": t.start, "end": t.end}
                for t in (initial.temporal_findings if initial else ())
            ),
            ambiguous_parts=(
                initial.propagation_ambiguous_parts if initial else 0
            ),
            cluster_record=tuple(
                {
                    "class_name": c.class_name,
                    "surface_count": c.surface_count,
                    "occurrence_count": c.occurrence_count,
                }
                for c in (initial.variant_clusters if initial else ())
            ),
            iteration_record=self._iteration_record(),
        )

    # ---------------------------------------------------------------- run

    def run(self) -> IdentityStageOutcome:
        self.pin = _detector_state()
        try:
            return self._run_inner()
        except _LoopRefusal as refusal:
            self.terminal_state = refusal.reason
            return self._outcome(None, (refusal.reason,))

    def _run_inner(self) -> IdentityStageOutcome:
        material = self.material
        # --- initial analysis (detector invocation 1; the registry is
        # emitted inside this same analysis — no extra invocation).
        initial = self._detect(material)
        self._initial = initial
        self._check_detector(initial)
        self._registry = identity.protected_spans(initial)
        self.ledger.raw_candidates_by_pass[1] = tuple(
            (f.start, f.end, f.class_name) for f in initial.raw_candidates
        )
        # --- pass 1: the v5 pass, instrumented.
        payload, table = self._apply_findings(
            material, initial.findings, pass_index=1, origin="initial"
        )
        if self._fidelity_violated():
            raise _LoopRefusal(REASON_INTEGRITY)
        pass1_record: dict[str, object] = {
            "pass": 1,
            "role": "initial",
            "detector": self._detector_record(),
            "findings_by_source": {
                bucket: dict(counts)
                for bucket, counts in self.coverage.items()
            },
            "substitutions_by_class": dict(Counter(
                f.class_name for f in initial.findings
            )),
            "registry_blocked_by_class": dict(Counter(
                f.class_name for f in initial.registry_blocked
            )),
            "temporal_findings": [
                {"kind": t.kind, "start": t.start, "end": t.end}
                for t in initial.temporal_findings
            ],
            "propagation_ambiguous_parts": initial.propagation_ambiguous_parts,
            "token_shaped_literals": len(WASH_TOKEN_RE.findall(material)),
            "bytes_consumed": sum(
                len(e.surface.encode("utf-8"))
                for e in self.ledger.entries if e.pass_index == 1
            ),
        }
        self.records.append(pass1_record)
        # --- residual re-scan producing R_1 (detector invocation 2).
        triples, blockers, scan = self._scan_residuals(payload, table)
        self.ledger.raw_candidates_by_pass[2] = tuple(
            (f.start, f.end, f.class_name) for f in scan.raw_candidates
        )
        pass1_record["residuals_after_by_class"] = _by_class(triples)
        pass1_record["blockers_after"] = len(blockers)
        first_seen: dict[tuple[str, int, int], int] = {
            t: 1 for t in triples
        }
        if not triples and not blockers:
            self.terminal_state = "not_engaged"
            return self._converged(payload, table)
        self.engaged = True
        self.terminal_state = "engaged"
        # --- remediation rounds (cap: REMEDIATION_ROUND_CAP).
        current_triples, current_blockers = triples, blockers
        scan_index = 1
        while True:
            eligible, vetoed = self._eligibility(current_triples)
            if not eligible:
                # A zero-application round terminates the loop: any
                # blocked terminal member classifies as ambiguity;
                # eligible-but-unapplied cannot occur here (eligible
                # triples are always applied), so an empty split with
                # nothing blocked would be a machinery failure.
                if current_blockers or vetoed:
                    raise _LoopRefusal(REASON_AMBIGUITY)
                raise _LoopRefusal(REASON_INTEGRITY)
            if self.rounds_used >= REMEDIATION_ROUND_CAP:
                if current_blockers or vetoed:
                    raise _LoopRefusal(REASON_AMBIGUITY)
                raise _LoopRefusal(REASON_EXHAUSTED)
            round_no = self.rounds_used + 1
            before = dict(current_triples)
            payload, table = self._apply_triples(
                payload, table, eligible,
                pass_index=round_no + 1, first_seen=first_seen,
            )
            self.rounds_used = round_no
            if self._fidelity_violated():
                raise _LoopRefusal(REASON_INTEGRITY)
            new_triples, new_blockers, scan = self._scan_residuals(payload, table)
            scan_index += 1
            self.ledger.raw_candidates_by_pass[scan_index + 1] = tuple(
                (f.start, f.end, f.class_name) for f in scan.raw_candidates
            )
            applied = set(eligible)
            if applied & set(new_triples):
                # A consumed target reappearing in a later residual set
                # is unreachable under correct translation — the
                # invariant assertion of reconciliation (e).
                raise _LoopRefusal(REASON_INTEGRITY)
            for t in new_triples:
                first_seen.setdefault(t, scan_index)
            self.records.append({
                "pass": round_no + 1,
                "role": "remediation",
                "round": round_no,
                "detector": self._detector_record(),
                "residuals_before_by_class": _by_class(before),
                "substitutions_by_class": dict(Counter(
                    cls for cls, _s, _e in applied
                )),
                "registry_vetoes": len(vetoed),
                "blockers_before": len(current_blockers),
                "resolved": len(applied),
                "persistent_reported": len(set(before) & set(new_triples)),
                "emerged": len(set(new_triples) - set(before)),
                "residuals_after_by_class": _by_class(new_triples),
                "blockers_after": len(new_blockers),
                "bytes_consumed": sum(
                    len(self.material[s:e].encode("utf-8"))
                    for _cls, s, e in applied
                ),
            })
            current_triples, current_blockers = new_triples, new_blockers
            if not current_triples and not current_blockers:
                return self._converged(payload, table)

    def _converged(
        self, payload: str, table: SegmentTable
    ) -> IdentityStageOutcome:
        if self.terminal_state == "engaged":
            self.terminal_state = "converged"
        if not self._run_self_check(payload, table):
            self.self_check = "failed"
            raise _LoopRefusal(REASON_INTEGRITY)
        self.self_check = "passed"
        return self._outcome(payload, ())


def run_identity_stage(
    material: str,
    *,
    pseudonymize: bool,
    token_map: Optional[OpaqueTokenMap],
    detect_all_fn: Callable[[str], DetectionResult] = identity.detect_all,
) -> IdentityStageOutcome:
    """Run the identity stage with S6 remediation (see module docstring)."""
    return RemediationDriver(
        material,
        pseudonymize=pseudonymize,
        token_map=token_map,
        detect_all_fn=detect_all_fn,
    ).run()

"""Glue between the docgen workspace and the shared washing capability.

The capability (``local_ai/washing/capability.py``) is the single entry
discipline and is used exactly as designed: callers present material +
destination and receive a WashRelease or a WashRefusal — never a
partial send.

Destination classification (a deliberate, documented choice): the
capture wash is classified ``local`` — its release is into the
founder's own account store, which is the wash's destination at
capture time. The later model-facing disclosures (discussion,
population) never touch originals: they are built only from the
released washed payloads and ride the app's execution-policy-governed
LLM adapter, the same governed channel the council itself uses.

Token maps are document-scoped (the capability's discipline): each
uploaded input, each founder discussion message and each saved edit is
washed under its OWN map. The maps live only in the server-side store;
this module serializes them for that store and restores text across a
project's maps (each token belongs to exactly one map; restoration
applies each map's string rebind in turn and then accounts for any
token-shaped string no map resolved — left untouched, never guessed).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Sequence

from ..washing.capability import WashRefusal, WashRelease, WashRequest, wash
from ..washing.tokens import WASH_TOKEN_RE, OpaqueTokenMap

CAPTURE_DESTINATION = "local"


@dataclass(frozen=True)
class CaptureResult:
    status: str  # "washed" | "refused"
    payload: Optional[str]  # washed text; None when refused
    token_map: Optional[OpaqueTokenMap]  # server-side only; None when refused
    trace: dict  # counts/classes only — safe to show the founder
    refusal_reasons: tuple[str, ...] = ()
    # Segmented document capture only: content-free gap markers for
    # segments that refused (ordinal, character count, reason codes —
    # never segment text, never a hash of it). Empty unless the
    # segmented path engaged and stored the rest of the document.
    gaps: tuple[dict, ...] = ()


def wash_capture(text: str) -> CaptureResult:
    """Wash one piece of material at capture. Fail-closed: a refusal
    carries reasons and NO payload."""
    outcome = wash(WashRequest(
        material=text or "",
        destination=CAPTURE_DESTINATION,
        pseudonymize=True,
    ))
    if isinstance(outcome, WashRefusal):
        return CaptureResult(
            status="refused",
            payload=None,
            token_map=None,
            trace=outcome.trace.to_dict(),
            refusal_reasons=tuple(outcome.reasons),
        )
    assert isinstance(outcome, WashRelease)
    return CaptureResult(
        status="washed",
        payload=outcome.payload,
        token_map=outcome.token_map,
        trace=outcome.trace.to_dict(),
        refusal_reasons=(),
    )


# --- segmented capture for documents -----------------------------------------
#
# Founder direction 2026-12-11 (capture granularity): the capability's
# fail-closed verdict is the right granularity for DISPATCH eligibility
# but the wrong one for CAPTURE — one unwashable patch refused a whole
# document, including a client's only file. Document capture therefore
# keeps the whole-document wash as the primary path (a document that
# washes whole is captured exactly as wash_capture has always captured
# it) and, only on refusal, retries per segment. A segment that washes
# is stored; a segment that refuses is NOT stored as text — it becomes
# a content-free gap marker (segment ordinal, character length, refusal
# reason codes). Fail-closed is preserved at segment granularity: every
# stored segment passed the unchanged capability gate on its own, gap
# markers carry no material and are never dispatchable, and if every
# segment refuses, the original whole-document refusal stands.

SEGMENT_MAX_CHARS = 1500


def split_segments(text: str) -> list[str]:
    """Split a document into capture segments at natural boundaries:
    blank lines delimit paragraphs; a paragraph longer than
    SEGMENT_MAX_CHARS is split into runs of lines under the cap (a
    single line longer than the cap stays whole — lines are atomic).
    Separator blank lines are not retained; stored segments rejoin
    with a blank line."""
    blocks: list[str] = []
    current: list[str] = []
    for line in (text or "").split("\n"):
        if line.strip():
            current.append(line)
        elif current:
            blocks.append("\n".join(current))
            current = []
    if current:
        blocks.append("\n".join(current))
    segments: list[str] = []
    for block in blocks:
        if len(block) <= SEGMENT_MAX_CHARS:
            segments.append(block)
            continue
        run: list[str] = []
        run_len = 0
        for line in block.split("\n"):
            added = len(line) + (1 if run else 0)
            if run and run_len + added > SEGMENT_MAX_CHARS:
                segments.append("\n".join(run))
                run, run_len = [line], len(line)
            else:
                run.append(line)
                run_len += added
        if run:
            segments.append("\n".join(run))
    return segments


def _merge_segment_maps(
    washed: list[CaptureResult],
) -> tuple[str, OpaqueTokenMap]:
    """Join washed segment payloads into one document payload under
    ONE merged token map (the store keeps one map per input, as
    before). The same original washed in two segments resolves to ONE
    token: a later segment's payload is rewritten to the first
    segment's token and its occurrence records append in document
    order, so occurrence-aware restoration still gives each occurrence
    its own surface form."""
    merged = OpaqueTokenMap()
    payloads: list[str] = []
    for result in washed:
        payload = result.payload or ""
        seg_map = result.token_map
        if seg_map is not None:
            for token, (original, cls) in sorted(seg_map._by_token.items()):
                if token in merged._by_token:
                    # Independently minted maps colliding on one token
                    # string is a cryptographic impossibility; refuse
                    # the merge rather than guess a binding.
                    raise ValueError("token collision across segment maps")
                occurrences = list(seg_map._occurrences.get(token, []))
                canonical = merged._by_key.get((original, cls))
                if canonical is not None:
                    payload = payload.replace(token, canonical)
                    if occurrences:
                        merged._occurrences.setdefault(canonical, []).extend(
                            occurrences)
                        merged._occurrence_meta.setdefault(
                            canonical, []).extend(
                                [(None, None)] * len(occurrences))
                else:
                    merged.adopt(token, original, cls)
                    if occurrences:
                        merged._occurrences[token] = occurrences
                        merged._occurrence_meta[token] = (
                            [(None, None)] * len(occurrences))
        payloads.append(payload)
    merged.tokens_sent = frozenset(merged._by_token)
    return "\n\n".join(payloads), merged


def _merge_segment_traces(traces: list[dict], *, total: int,
                          gaps: tuple[dict, ...]) -> dict:
    """Merge washed segments' traces into the document trace: counts
    and classes sum; per-segment records whose offsets are
    segment-local (temporal findings, variant clusters, the iteration
    record) are not carried into the document trace. The
    capture_segments record carries the totals and the gap markers."""
    base = dict(traces[0])
    summary: dict[str, int] = {}
    coverage: dict[str, dict[str, int]] = {}
    for t in traces:
        for k, v in (t.get("transform_summary") or {}).items():
            summary[k] = summary.get(k, 0) + int(v)
        for bucket, counts in (t.get("detection_coverage") or {}).items():
            merged_bucket = coverage.setdefault(bucket, {})
            for k, v in (counts or {}).items():
                merged_bucket[k] = merged_bucket.get(k, 0) + int(v)
    base["transform_summary"] = summary
    base["detection_coverage"] = coverage
    base["temporal_findings"] = []
    base["variant_clusters"] = []
    base["iteration"] = {}
    base["refusal_reasons"] = []
    base["capture_segments"] = {
        "total": total,
        "stored": total - len(gaps),
        "gaps": [dict(g) for g in gaps],
    }
    return base


def wash_capture_document(text: str) -> CaptureResult:
    """Wash one uploaded DOCUMENT at capture — pasted text and PDF
    extractions both arrive here through the service. Whole-document
    wash first; on refusal, segmented capture (see the note above).
    If every segment refuses — or the document is a single segment —
    the whole-document refusal is returned unchanged."""
    whole = wash_capture(text)
    if whole.status == "washed":
        return whole
    segments = split_segments(text or "")
    if len(segments) <= 1:
        return whole
    results = [wash_capture(segment) for segment in segments]
    washed = [r for r in results if r.status == "washed"]
    if not washed:
        return whole
    gaps = tuple(
        {"ordinal": i + 1, "chars": len(segments[i]),
         "reasons": list(results[i].refusal_reasons)}
        for i in range(len(segments)) if results[i].status != "washed"
    )
    payload, merged_map = _merge_segment_maps(washed)
    trace = _merge_segment_traces(
        [r.trace for r in washed], total=len(segments), gaps=gaps)
    return CaptureResult(
        status="washed", payload=payload, token_map=merged_map,
        trace=trace, refusal_reasons=(), gaps=gaps)


# --- token map persistence (server-side store only) --------------------------

def serialize_map(token_map: Optional[OpaqueTokenMap]) -> Optional[dict]:
    """Serialize a token map for the server-side store. The serialized
    form contains originals — it is store-internal material, never sent
    to a client or a model (the routes expose only trace counts)."""
    if token_map is None:
        return None
    entries = []
    for token, (original, class_name) in sorted(token_map._by_token.items()):
        entries.append({
            "token": token,
            "original": original,
            "class": class_name,
            "occurrences": list(token_map._occurrences.get(token, [])),
        })
    return {"entries": entries, "tokens_sent": sorted(token_map.tokens_sent)}


def deserialize_map(data: Optional[dict]) -> Optional[OpaqueTokenMap]:
    if not data:
        return None
    token_map = OpaqueTokenMap()
    for entry in data.get("entries", []):
        token_map.adopt(entry["token"], entry["original"], entry["class"])
        occurrences = entry.get("occurrences") or []
        if occurrences:
            # adopt() registers identity only; occurrence records (each
            # occurrence's own surface form) are restored alongside so
            # occurrence-aware restore keeps working after a reload.
            token_map._occurrences[entry["token"]] = list(occurrences)
    sent = data.get("tokens_sent")
    if sent:
        token_map.tokens_sent = frozenset(sent)
    return token_map


# --- restoration across a project's maps --------------------------------------

def restore_across_maps(text: str, maps: Sequence[OpaqueTokenMap]) -> tuple[str, tuple[str, ...]]:
    """Restore originals into text that may carry tokens from several
    document-scoped maps. Returns (restored_text, unresolved_tokens):
    token-shaped strings no map resolved are left exactly as they are
    and reported — never guessed or partially restored."""
    out = text or ""
    for m in maps:
        if m is not None and len(m):
            out = m.rebind(out).text
    # findall returns (class, hex) groups; rebuild the full token strings.
    leftover = tuple(sorted({f"[[WASH_REF:{cls}:{hexpart}]]"
                             for cls, hexpart in WASH_TOKEN_RE.findall(out)}))
    return out, leftover

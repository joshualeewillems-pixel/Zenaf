"""Seed PersonalityProfile candidates from eligible TrainingSignals.

Eligibility follows the five-property model (founder directions
2026-12-07 13:20 + 13:28 PT, autonomy-gates audit §6): prompt-layer
personalization eligibility (property 4) = development authorization
(property 1, checked by the CALLER's gate — routes/sweep) +
evidential support (property 2, the ``derivation_block_reason``
structural bars below). Explicit visitor confirmation (property 3 —
the per-signal pending/approved/rejected status) is a RECORD, not a
gate on property 4: eligible signals are those with status
``pending`` OR ``approved`` that pass the structural bars. Rejected
signals are never listed — a visitor rejection is a disposition.
Nothing here writes a signal's status: a pending signal stays
pending (property 3 is never manufactured), and each candidate's
provenance/rationale records its source signals' confirmation state
(visitor-confirmed vs prepared-unconfirmed). Model-weight-training
eligibility (property 5) is separately authorized and is conferred
or marked by nothing here.

The presence-ingest distillation prompt already extracts "values/beliefs
revealed" and "communication and decision-making style" as free text in each
signal's summary/payload_redacted. This module parses what it can with
explicit heuristics — cue-word sentence extraction, keyword zone→strand
mapping — and emits PROPOSED candidates only. Confidence is marked modestly
because the parse is heuristic; the user reviews everything at publish.

Nothing here publishes. Nothing fabricates: every candidate quotes its
source signal and names the heuristic used.
"""
from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone

from local_ai.strands import strand_keys

from .schema import CandidateOp, ProfileCandidate

# zone/summary text -> strand key. Conservative on purpose: a miss means the
# signal is skipped (or lands on "self" for values-cues, marked low confidence).
_STRAND_KEYWORDS: dict[str, tuple[str, ...]] = {
    "word": ("word", "writing", "language", "rhetoric", "story", "communicat", "voice", "tone", "brief"),
    "number": ("number", "data", "analy", "metric", "evidence", "quant", "forecast"),
    "image": ("image", "visual", "design", "spatial", "aesthetic", "taste"),
    "sound": ("sound", "music", "rhythm", "audio", "listen"),
    "body": ("body", "craft", "making", "build", "physical", "hands"),
    "people": ("people", "team", "leader", "interpersonal", "manage", "care", "teach"),
    "self": ("self", "judgment", "values", "belief", "decision", "strategy", "direction", "principle"),
}

_VALUES_CUES = ("values", "beliefs", "believes", "principle", "never ", "always ", "non-negotiable")
_STYLE_CUES = ("style", "tone", "sounds like", "phrasing", "concise", "direct", "prefers")


def _sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+", (text or "").strip())
    return [p.strip() for p in parts if len(p.strip()) > 12]


def _map_zone_to_strand(zone: str, text: str) -> tuple[str | None, float, str]:
    """Return (strand_key, confidence, how). None when nothing matches."""
    blob = f"{zone} {text}".lower()
    for key in strand_keys():
        for kw in _STRAND_KEYWORDS[key]:
            if kw in blob:
                if kw in zone.lower():
                    return key, 0.45, f"zone {zone!r} matched strand {key!r} by keyword {kw!r}"
                return key, 0.35, f"text matched strand {key!r} by keyword {kw!r}"
    low = blob
    if any(c in low for c in ("values", "beliefs", "judgment", "decision")):
        return "self", 0.30, "no zone match; values/judgment cues mapped to 'self' heuristically"
    return None, 0.0, ""


def _cue_sentences(text: str, cues: tuple[str, ...]) -> list[str]:
    low_cues = cues
    out = []
    for s in _sentences(text):
        ls = s.lower()
        if any(c in ls for c in low_cues):
            out.append(s)
    return out


#: Provenance source of the historical manual-retrofit rows (Oct 2026).
#: Their provenance asserts "approved_by: joshua" while their canonical
#: status stayed pending — an inconsistency that per-record founder
#: clearance alone may resolve. Derivation must never consume them,
#: even if a bulk review ever flips their status: the exclusion is
#: structural (this predicate, applied in the derivation read path),
#: not a convention about their current status.
RETROFIT_SOURCE = "retrofit-manual"

#: Claim-feedback valences that carry no affirmative training content:
#: "rejected" is the record of an inference the user said was wrong,
#: and "observed" is the codebase's standing no-training-weight mark
#: (the unresolved verdict and the read-back gate both write it).
#: Seeding a profile candidate from either would invert the verdict.
_CLAIM_FEEDBACK_NO_TRAINING_VALENCES = ("rejected", "observed")


def derivation_block_reason(sig) -> str | None:
    """Why this signal must not feed candidate derivation, or None.

    The structural exclusion every derivation read path applies:
    flagged rows are never touched, promoted, or consumed — they stay
    exactly as recorded until per-record founder clearance.
    """
    prov = sig.provenance or {}
    if prov.get("source") == RETROFIT_SOURCE:
        return (
            "manual-retrofit row: provenance asserts an approval the "
            "canonical status does not record; per-record founder "
            "clearance only"
        )
    if "approved_by" in prov and sig.status != "approved":
        return (
            "provenance asserts an approval the canonical status "
            "does not record; excluded from derivation"
        )
    if sig.kind == "claim_feedback" and sig.valence in _CLAIM_FEEDBACK_NO_TRAINING_VALENCES:
        return (
            f"claim-feedback verdict with valence {sig.valence!r} "
            "carries no affirmative training content"
        )
    return None


#: Signal statuses eligible for candidate derivation (property 4):
#: prepared material is provisionally usable, so ``pending`` feeds
#: derivation alongside ``approved``. ``rejected`` is never eligible —
#: a visitor rejection is a disposition, not material.
ELIGIBLE_SIGNAL_STATUSES = ("pending", "approved")


def _confirmation_state(sig) -> str:
    """The signal's property-(3) confirmation state, for provenance.

    ``approved`` is visitor-confirmed; ``pending`` is
    prepared-unconfirmed. (Rejected signals never reach derivation.)
    """
    return "visitor-confirmed" if sig.status == "approved" else "prepared-unconfirmed"


def _eligible_signals(signals_store) -> list:
    """Pending-or-approved signals, deduped by signal id.

    The two status lists are merged and deduped by signal id (a
    store that returns a row under both listings contributes it
    once). Rejected signals are never listed.
    """
    out: list = []
    seen: set[str] = set()
    for status in ELIGIBLE_SIGNAL_STATUSES:
        for sig in signals_store.list_signals(status=status):
            if sig.signal_id in seen:
                continue
            seen.add(sig.signal_id)
            out.append(sig)
    return out


def seed_from_signals(personality_store, signals_store, user_id: str, limit: int = 200) -> list[ProfileCandidate]:
    """Propose candidates from eligible training signals. Never publishes.

    Eligible = status ``pending`` or ``approved`` (deduplicated by
    signal id), minus the structural bars in `derivation_block_reason`
    (property 2, unchanged). Skips signals already seeded (tracked via
    candidate `source` markers). Seeding writes NO signal status: a
    pending source signal is still ``pending`` afterwards, and each
    candidate's rationale records the source's confirmation state.
    """
    from .store import PersonalityStore  # noqa: F401  (typing aid only)

    existing_sources = {
        c.source for c in personality_store.list_candidates() if c.source.startswith("seed:signal:")
    }
    signals = _eligible_signals(signals_store)
    made: list[ProfileCandidate] = []
    now = datetime.now(timezone.utc)

    for sig in signals[:limit]:
        if derivation_block_reason(sig) is not None:
            continue
        marker = f"seed:signal:{sig.signal_id}"
        if marker in existing_sources:
            continue
        text = f"{sig.summary}\n{sig.payload_redacted or ''}"
        strand_key, conf, how = _map_zone_to_strand(sig.zone, text)
        if strand_key is None:
            continue

        value_hits = _cue_sentences(text, _VALUES_CUES)
        style_hits = _cue_sentences(text, _STYLE_CUES)

        if value_hits:
            s = value_hits[0][:280]
            made.append(
                ProfileCandidate(
                    candidate_id=f"pc_{uuid.uuid4().hex[:12]}",
                    user_id=user_id,
                    strand_key=strand_key,
                    ops=[CandidateOp(op="add", field="heuristics", value=f"Observed: {s}")],
                    source=marker,
                    confidence=round(conf, 2),
                    rationale=(
                        f"Seeded from {_confirmation_state(sig)} signal {sig.signal_id} "
                        f"(status={sig.status!r}, zone={sig.zone!r}, "
                        f"valence={sig.valence}). {how}. Sentence matched values-cues; "
                        "human review required."
                    ),
                    created_at=now,
                )
            )
        if style_hits:
            s = style_hits[0][:280]
            made.append(
                ProfileCandidate(
                    candidate_id=f"pc_{uuid.uuid4().hex[:12]}",
                    user_id=user_id,
                    strand_key=strand_key,
                    ops=[
                        CandidateOp(
                            op="add",
                            field="examples",
                            value={
                                "context": f"signal {sig.signal_id} ({sig.zone})",
                                "fragment": s,
                                "tag": "style-observation",
                            },
                        )
                    ],
                    source=marker,
                    confidence=round(max(conf - 0.05, 0.2), 2),
                    rationale=(
                        f"Seeded from {_confirmation_state(sig)} signal {sig.signal_id} "
                        f"(status={sig.status!r}, zone={sig.zone!r}). "
                        f"{how}. Sentence matched style-cues; kept as example fragment."
                    ),
                    created_at=now,
                )
            )

    for cand in made:
        personality_store.propose(cand)
    return made


# ---------------------------------------------------------------------------
# Context-conditional fingerprint seeding (decision signals -> candidates)
# ---------------------------------------------------------------------------

#: Cue words mapping free-text decision observations to fingerprint fields.
#: Conservative: a field is filled only when a cue sentence matches; the
#: value is always a quoted observation ("Observed: ..."), never a scalar
#: claim. Unmatched sentences are skipped, not forced into a field.
_FINGERPRINT_FIELD_CUES: dict[str, tuple[str, ...]] = {
    "risk_bias": ("risk", "bet ", "gamble", "downside", "play it safe", "reversible", "all-in"),
    "exploration_vs_exploitation": ("explore", "exploit", "try something new", "stick with", "experiment"),
    "time_horizon": ("long term", "long-term", "short term", "short-term", "quarter", "decade", "years out"),
    "evidence_preference": ("data", "evidence", "proof", "gut ", "intuition", "signal", "felt right"),
    "decision_style": ("decide", "decision", "chose to", "went with", "made the call"),
    "conflict_style": ("disagree", "push back", "consensus", "defer to", "overruled"),
    "failure_tolerance": ("fail", "mistake", "blew up", "recover", "wrong call"),
}


def _fingerprint_field_hits(text: str) -> dict[str, str]:
    """Map cue sentences to fingerprint fields. Field -> quoted sentence."""
    out: dict[str, str] = {}
    for field, cues in _FINGERPRINT_FIELD_CUES.items():
        hits = _cue_sentences(text, cues)
        if hits:
            out[field] = f"Observed: {hits[0][:280]}"
    return out


def seed_contextual_fingerprints(
    personality_store, signals_store, user_id: str, limit: int = 200
) -> list[ProfileCandidate]:
    """Propose context-conditional fingerprint candidates from decision signals.

    Groups ELIGIBLE (pending or approved, deduped by signal id)
    decision-layer signals by (strand, context envelope
    signature); each group with fingerprint-relevant observations becomes
    ONE proposed candidate adding a ContextualFingerprint entry to that
    strand. Never publishes, and writes no signal status. Skips groups
    already seeded (tracked via the candidate `source` marker, which
    names the exact signal ids). Each candidate's rationale records
    every source signal's confirmation state.
    """
    from local_ai.personality.context import get_signal_context

    existing_sources = {
        c.source for c in personality_store.list_candidates() if c.source.startswith("seed:ctx:")
    }
    signals = _eligible_signals(signals_store)
    now = datetime.now(timezone.utc)

    groups: dict[tuple[str | None, str], list] = {}
    for sig in signals[:limit]:
        if derivation_block_reason(sig) is not None:
            continue
        if getattr(sig, "layer", "") != "decision":
            continue
        ctx = get_signal_context(sig)
        if ctx.is_empty():
            continue
        text = f"{sig.summary}\n{sig.payload_redacted or ''}"
        strand_key, conf, how = _map_zone_to_strand(sig.zone, text)
        if strand_key is None:
            continue
        groups.setdefault((strand_key, ctx.signature()), []).append((sig, ctx, conf, how))

    made: list[ProfileCandidate] = []
    for (strand_key, signature), items in groups.items():
        sig_ids = sorted(s.signal_id for s, _, _, _ in items)
        marker = f"seed:ctx:{'+'.join(sig_ids)}"
        if marker in existing_sources:
            continue
        ctx = items[0][1]
        how = items[0][3]
        blob = "\n".join(f"{s.summary}\n{s.payload_redacted or ''}" for s, _, _, _ in items)
        field_hits = _fingerprint_field_hits(blob)
        if not field_hits:
            continue
        made.append(
            ProfileCandidate(
                candidate_id=f"pc_ctx_{uuid.uuid4().hex[:12]}",
                user_id=user_id,
                strand_key=strand_key,
                ops=[
                    CandidateOp(
                        op="add",
                        field="contextual_fingerprints",
                        value={
                            "context": ctx.model_dump(),
                            "fingerprint": field_hits,
                            "evidence": f"{len(items)} decision signal(s): {', '.join(sig_ids)}",
                            "decision_count": len(items),
                        },
                    )
                ],
                source=marker,
                confidence=0.30,
                rationale=(
                    f"Seeded from {len(items)} eligible decision signal(s) under envelope "
                    f"{signature}. Confirmation states: "
                    + ", ".join(
                        f"{s.signal_id}={_confirmation_state(s)}"
                        for s, _, _, _ in items
                    )
                    + f". {how}. Quoted observations only; human review required."
                ),
                created_at=now,
            )
        )

    for cand in made:
        personality_store.propose(cand)
    return made

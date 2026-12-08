"""Encounter synopses — the synopsis floor (governing direction §4).

The floor exists because significance cannot be reliably
determined at the time of an encounter: retaining only material
whose significance is presently recognizable would bias the record
toward already-established patterns and against emerging ones. So
every closed encounter leaves a compact generated account of
itself — a synopsis — retained even where the verbatim conversation
is not, so the encounter stays retrospectively discoverable.

A synopsis is NOT the rolling thread summary. The summary is a
single overwritten column on conversation thread state, purposed
for prompt-window continuity; a synopsis is a durable record in
the narrative store, written once per encounter and never
overwritten, provenance-stamped, purposed for retrospective
discoverability. The two are never merged, in code or in naming.

A synopsis is also NOT a reading. It carries no interpretation
standing and requires no visitor review; its purpose is an account
of the encounter, and its jurisdiction is to evidence that
encounter at the DERIVATIVE grade (refs.py Tier V, governing
§5.1) — admissible as derivative evidence, never as the visitor's
words, never as direct evidence.

Generation locus (governing §4): the encounter close-out or the
steward sweep — never per-turn. One bounded generation per
encounter, consent-gated on ``steward_derivation`` (Tier 2 ruling,
2026-11-23). A close-out that cannot generate in the moment owes
the synopsis to the sweep: the owed set is the standing store
query ``closed_scopes_without_synopsis``, re-derived from the
records each pass and discharged by writing the record. A
generation that declines or fails leaves NO synopsis row, and the
encounter's other dispositions proceed.

Discovery consumption (governing §4, retrospective discovery):
synopses enter candidacy as candidate material, matched against
pairable threads by the discovery mechanism's own arithmetic
(shared entity refs, rarity-weighted, the same minimum score).
A hit's outcome in this increment is attachment and citation only
(§8.3): a derivative-grade evidence row citing the synopsis record
is attached to the matched thread, and the candidate is recorded
on the pass result. Birth-then-``contains`` outcomes belong to
the link-proposal increment (I6) and are not built here. The
one-line rule (§5.6/§8.2) is enforced structurally: a synopsis is
never paired against its own encounter thread (same evidentiary
line), and synopses never add carriers to the rarity denominator
— a synopsis found a hundred times is still one derivation.

Expenditure discipline (founder ruling 2026-12-07): synopsis
generation shares the generation-outcome record with the
recognition outlets (``steward_generation_abstentions``, outlet
``synopsis``). A failed generation attempt — provider error,
truncation, filtering, refusal, empty output — is recorded as a
TECHNICAL FAILURE under the assessment's four-dimensional
condition key (span signature, scope context, instruction
identity, backend capability), and the standing check gates
re-spend exactly as at the recognition outlets: bounded retries
with increasing delay, suspension after a finite run, no
automatic retry of deterministic failures under unchanged
conditions. A failure record is not a synopsis and advances
nothing: the encounter still owes its synopsis until a
generation actually completes, and a completed generation
clears the key's failure run. The synopsis has no decline
protocol — its text is used verbatim or not at all — so this
outlet records technical failures and completions only, never
an abstention.

Interim synopses (ongoing-conversation synthesis, founder ruling
2026-12-07): an encounter that is still OPEN also leaves durable
synthesis as its material accumulates, without the visitor
archiving anything. Eligibility is material, never temporal and
never a significance judgment: an open encounter owes an interim
synopsis when the messages in its span beyond its last synthesis
(the standing record's ``span_end_message_id`` — the record IS
the watermark; no debt state is kept anywhere) reach the
material threshold. The sweep's synopsis stage derives that owed
set fresh each pass and discharges it after close-out debt,
inside the same per-pass generation cap. An interim record keys
distinctly (``thread_id#interim:<segment end id>``), carries the
interim instruction version as its completeness marking, and
accounts primarily for the NEW segment since the previous
synthesis, with the previous account supplied as continuity
context — the whole expanding transcript is not re-processed.
Interim records are preserved without overwrite or deletion; at
eventual close-out the terminal synopsis is still written over
the full span under the bare key, and the interims remain as the
partial-span accounts they are. Interim synopses are consumable
by discovery at the same derivative grade, under the same
disciplines, their completeness marking visible on the candidate.

The interim form differs from the terminal form in one
expenditure respect: its instruction carries an explicit decline
protocol (reply NONE when the new segment holds no accountable
substance), so an interim assessment CAN genuinely abstain. A
genuine abstention — an explicit NONE from a normally completed
generation — is recorded under the abstention class of the same
shared record, consulted before re-spend exactly as at the
recognition outlets; every other non-completion is a technical
failure under the discipline above. Neither an abstention nor a
failure advances the watermark: the watermark is the standing
synopsis record alone, and an encounter whose generation
abstained or failed remains owed.

Shared lineage (founder ruling 2026-12-07): synopses of one
encounter whose spans overlap are ONE evidentiary line. The
consumption movement therefore attaches at most one citation per
overlapping lineage to a thread — a terminal record and the
interims it subsumes never appear as two independent derivative
supports on the same thread, and a standing citation is never
rewritten (the first line stands; a later overlapping candidate
is reported as lineage-suppressed, not attached).
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any, Callable

from . import discovery as _discovery
from .derivation import (
    _resolve_completion_generate_fn,
    _resolve_generate_fn,
    production_capability_label,
    provider_retry_guidance_seconds,
)
from .models import (
    GENERATION_STANDING_CLEAR,
    GENERATION_STANDING_RETRY_GATED,
    GENERATION_STANDING_SUPPRESSED,
    GenerationStanding,
)
from .store import NarrativeStore

logger = logging.getLogger(__name__)

#: The synopsis instruction, versioned on the record (governing
#: §13 T-2: generation provenance rides the record itself).
SYNOPSIS_INSTRUCTION_VERSION = "encounter-synopsis-v1"

#: Per-pass discharge bound for owed synopses: an operational
#: constant in the shape of the sweep's batch bound, so one pass
#: never spends unbounded generation on a backlog — the owed set
#: is re-derived next pass and drains oldest-first. This is NOT
#: one of the governing direction §15 aggregate caps (whose
#: numeric values remain unratified); it bounds a single pass,
#: never the obligation.
SYNOPSIS_PASS_GENERATION_MAX = 3

#: The interim synopsis instruction, versioned on the record
#: exactly as the terminal instruction is (governing §13 T-2).
#: The distinct version IS the record's completeness marking: a
#: record carrying it is a partial account of an unfinished
#: encounter, and every reader can tell from the record alone.
INTERIM_SYNOPSIS_INSTRUCTION_VERSION = "encounter-synopsis-interim-v1"

#: The interim key form's marker: an interim record's encounter
#: key is ``thread_id + INTERIM_KEY_MARKER + segment end id`` —
#: distinct from the terminal record's bare key, immutable once
#: written, one key per synthesized segment.
INTERIM_KEY_MARKER = "#interim:"

#: Default material threshold for interim eligibility: roughly
#: twenty newly accumulated messages beyond the last synthesis
#: (the rolling summary's ~20-turn grain, adopted as precedent —
#: its counter is another mechanism's state and is NOT ridden;
#: the count here is derived from the span itself). The
#: threshold governs computational eligibility only — never the
#: significance of what has been said — and is configurable via
#: the environment (``ZENAF_SYNOPSIS_INTERIM_THRESHOLD``) in the
#: deployment-configuration grain.
INTERIM_MATERIAL_THRESHOLD_DEFAULT = 20
INTERIM_MATERIAL_THRESHOLD_ENV = "ZENAF_SYNOPSIS_INTERIM_THRESHOLD"


def interim_material_threshold() -> int:
    """The interim material threshold in force.

    The environment value wins when it parses to a positive
    integer; anything else (unset, unparsable, non-positive)
    leaves the default standing — a malformed configuration must
    never silently disable or unbound eligibility.
    """
    raw = os.environ.get(INTERIM_MATERIAL_THRESHOLD_ENV)
    if raw is not None:
        try:
            value = int(raw.strip())
        except (TypeError, ValueError):
            value = 0
        if value > 0:
            return value
    return INTERIM_MATERIAL_THRESHOLD_DEFAULT


#: (user_id, conversation_id, span_start_id, span_end_id) ->
#: the span's message dicts, oldest first (the conversation
#: store's message shape: id / role / body / archetype_id).
SpanMessages = Callable[[str, str, str, str], list[dict[str, Any]]]

_SYNOPSIS_INSTRUCTION = """\
You are writing the encounter synopsis for one encounter between a
visitor and a seat of the Fellowship: a compact account of what
occurred, kept so the encounter can be discovered later. Write
plainly, in the third person, in at most 200 words.

Discipline (non-negotiable):
- Attribute every position to its speaker: the visitor's stated
  positions are the visitor's; the seat's stated positions and
  recognitions are the seat's. Never merge them into one stance.
- Preserve reconsiderations as reconsiderations: where either
  party changed or qualified a position, record the movement, not
  just the endpoint.
- Mark provisional positions as provisional.
- Record objections and corrections as events ("the visitor
  objected that…", "the seat corrected…"), never smoothed into
  agreement.
- Leave what remained unresolved visibly unresolved.
- Do not quote the visitor as having said anything they did not
  say; this account is a compressed account, not a transcript,
  and will be labelled as generated wherever it is used.
- Assert nothing about significance: say what happened, not what
  it means.

The encounter transcript follows, oldest first.
"""

_INTERIM_SYNOPSIS_INSTRUCTION = """\
You are writing an interim synopsis for one ONGOING encounter
between a visitor and a seat of the Fellowship: a compact account
of the NEW material exchanged since the previous account of this
encounter, kept so the encounter stays discoverable while it
continues. The encounter is unfinished; this account is partial
by design and will be labelled interim wherever it is used.
Write plainly, in the third person, in at most 200 words.

Where a previous account of this encounter is supplied, it is
supplied for continuity only: use it to keep names, positions
and open threads coherent. Do not re-account its material as
new, and do not treat its statements as new evidence.

Discipline (non-negotiable):
- Attribute every position to its speaker: the visitor's stated
  positions are the visitor's; the seat's stated positions and
  recognitions are the seat's. Never merge them into one stance.
- Preserve reconsiderations as reconsiderations: where either
  party changed or qualified a position, record the movement, not
  just the endpoint.
- Mark provisional positions as provisional.
- Record objections and corrections as events ("the visitor
  objected that…", "the seat corrected…"), never smoothed into
  agreement.
- Leave what remained unresolved visibly unresolved.
- Do not quote the visitor as having said anything they did not
  say; this account is a compressed account, not a transcript,
  and will be labelled as generated wherever it is used.
- Assert nothing about significance: say what happened, not what
  it means.

If the new material contains no encounter substance you can
faithfully account — no substantive exchange since the previous
account — reply with exactly NONE and nothing else.

The new material follows, oldest first.
"""


def build_synopsis_prompt(
    scope: dict[str, Any],
    messages: list[dict[str, Any]],
    *,
    interim: bool = False,
    prior_synopsis_text: str = "",
) -> str:
    """The generation prompt for one encounter's synopsis.

    The transcript is rendered with speaker attribution preserved
    (visitor vs the seat, by archetype tag) — the content
    discipline of governing §4 starts with the input keeping the
    two parties' expressions distinct.

    ``interim`` renders the interim form: the interim instruction
    (the encounter is ongoing; the account covers the new segment
    only) and, when ``prior_synopsis_text`` is given, the previous
    account as a continuity block ahead of the segment. The
    terminal form (the default) is byte-identical to the floor's
    original rendering.
    """
    lines = [
        _INTERIM_SYNOPSIS_INSTRUCTION if interim else _SYNOPSIS_INSTRUCTION,
        "",
    ]
    seat = scope.get("archetype_id") or "the seat"
    lines.append(f"Encounter: conversation {scope.get('conversation_id', '')}, seat {seat}.")
    lines.append("")
    if interim and prior_synopsis_text:
        lines.append(
            "Previous account of this encounter (continuity only):"
        )
        lines.append(prior_synopsis_text)
        lines.append("")
    for message in messages:
        body = str(message.get("body") or "").strip()
        if not body:
            continue
        if message.get("role") == "user":
            speaker = "Visitor"
        else:
            speaker = f"Seat ({message.get('archetype_id') or seat})"
        lines.append(f"{speaker}: {body}")
    return "\n".join(lines)


def _encounter_entity_refs(
    store: NarrativeStore, user_id: str, thread_id: str | None
) -> list[str]:
    """The encounter's entity refs, from its own evidence rows.

    Deterministic, no generation: the noting writer and derivation
    annotate the encounter thread's evidence with what it is about;
    the synopsis record carries those refs so discovery's
    arithmetic can match the synopsis against other threads. Rows
    without an annotation contribute nothing (honest unknown).
    """
    if not thread_id:
        return []
    refs = {
        row.entity_ref
        for row in store.evidence_for(user_id, thread_id)
        if row.entity_ref
    }
    return sorted(refs)


# ---------------------------------------------------------------------------
# Expenditure discipline — the shared generation-outcome record
# (founder ruling 2026-12-07)
# ---------------------------------------------------------------------------

_ASSEMBLY_SCOPE: dict[str, Any] = {
    "conversation_id": "assembly",
    "archetype_id": "assembly",
}

_ASSEMBLY_MESSAGES: list[dict[str, Any]] = [
    {"role": "user", "body": "assembly sample"},
    {
        "role": "assistant",
        "archetype_id": "assembly",
        "body": "assembly reply",
    },
]


@lru_cache(maxsize=None)
def _synopsis_assembly_digest() -> str:
    """Digest of the synopsis prompt assembly, rendered over
    canonical sample inputs through :func:`build_synopsis_prompt`
    itself (recognition's mechanical instruction identity, on
    the same discipline): a change to the instruction text or
    the prompt construction moves the digest with no version
    bump to remember. Cached per process: the assembly is code,
    and code does not change mid-process."""
    rendered = build_synopsis_prompt(_ASSEMBLY_SCOPE, _ASSEMBLY_MESSAGES)
    return hashlib.sha256(rendered.encode("utf-8")).hexdigest()


def _synopsis_instruction_identity() -> str:
    """The instruction dimension's value for a synopsis
    assessment: the human-readable version constant (provenance)
    composed with the mechanical assembly digest (identity)."""
    return (
        f"{SYNOPSIS_INSTRUCTION_VERSION}"
        f"+asm:{_synopsis_assembly_digest()[:16]}"
    )


@lru_cache(maxsize=None)
def _interim_synopsis_assembly_digest() -> str:
    """Digest of the INTERIM prompt assembly, on the same
    mechanical discipline as the terminal form's: the interim
    prompt rendered over the canonical samples (with a sample
    prior account, so the continuity block is inside the digest)
    through :func:`build_synopsis_prompt` itself. A change to
    the interim instruction or the rendering moves the interim
    identity with no version bump to remember."""
    rendered = build_synopsis_prompt(
        _ASSEMBLY_SCOPE,
        _ASSEMBLY_MESSAGES,
        interim=True,
        prior_synopsis_text="assembly prior account",
    )
    return hashlib.sha256(rendered.encode("utf-8")).hexdigest()


def _interim_synopsis_instruction_identity() -> str:
    """The instruction dimension's value for an INTERIM synopsis
    assessment: the interim version constant (the completeness
    marking the record itself carries) composed with the interim
    assembly digest."""
    return (
        f"{INTERIM_SYNOPSIS_INSTRUCTION_VERSION}"
        f"+asm:{_interim_synopsis_assembly_digest()[:16]}"
    )


def _canonical_digest(parts: Any) -> str:
    canonical = json.dumps(parts, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _synopsis_condition(
    scope: dict[str, Any],
    messages: list[dict[str, Any]],
    *,
    interim: bool = False,
    prior_synopsis: dict[str, Any] | None = None,
) -> dict[str, str]:
    """A synopsis assessment's four identity dimensions, on the
    recognition outlets' discipline: the span signature (the
    conversation, its bounds, and each message's identity and
    content digest — a changed span is a changed assessment);
    the scope context (the encounter kind and seat); the
    instruction identity (version constant + assembly digest);
    the backend capability (derivation's label, as at every
    outlet). The composite key follows recognition's recipe.

    The terminal form (the default) is computed exactly as the
    floor's discipline established it. The interim form assesses
    a SEGMENT: its bounds are the segment's own first and last
    message ids, its context additionally carries the form and
    the continuity input's identity (the prior record it was
    handed — a different prior account is a different assessment
    context), and its instruction identity is the interim one.
    """
    span = [
        [
            str(message.get("id") or ""),
            hashlib.sha256(
                str(message.get("body") or "").encode("utf-8")
            ).hexdigest(),
        ]
        for message in messages
    ]
    if interim:
        span_start = str(messages[0].get("id") or "") if messages else ""
        span_end = str(messages[-1].get("id") or "") if messages else ""
    else:
        span_start = scope["span_start_message_id"]
        span_end = scope.get("span_end_message_id") or ""
    evidence_signature = f"synopsis:{scope['thread_id']}:" + (
        _canonical_digest(
            {
                "conversation": scope["conversation_id"],
                "span_start": span_start,
                "span_end": span_end,
                "messages": span,
            }
        )
    )
    if interim:
        context_digest = _canonical_digest(
            {
                "encounter_kind": "talk",
                "archetype_id": scope["archetype_id"],
                "interim": True,
                "prior_synopsis_id": (
                    str(prior_synopsis.get("id") or "")
                    if prior_synopsis
                    else ""
                ),
                "prior_span_end": (
                    str(prior_synopsis.get("span_end_message_id") or "")
                    if prior_synopsis
                    else ""
                ),
            }
        )
        instruction_version = _interim_synopsis_instruction_identity()
    else:
        context_digest = _canonical_digest(
            {
                "encounter_kind": "talk",
                "archetype_id": scope["archetype_id"],
            }
        )
        instruction_version = _synopsis_instruction_identity()
    capability = production_capability_label()
    condition_key = "synopsis:" + _canonical_digest(
        {
            "outlet": "synopsis",
            "evidence": evidence_signature,
            "context": context_digest,
            "instructions": instruction_version,
            "capability": capability,
        }
    )
    return {
        "condition_key": condition_key,
        "evidence_signature": evidence_signature,
        "context_digest": context_digest,
        "instruction_version": instruction_version,
        "capability": capability,
    }


def _synopsis_standing(
    store: NarrativeStore, user_id: str, condition_key: str
) -> GenerationStanding:
    """The key's standing, failure-isolated (the recognition
    outlets' contract): a failed check is CLEAR — the cost of a
    missed check is one re-spend, never a broken close-out."""
    try:
        return store.generation_abstention_discipline(
            user_id, outlet="synopsis", condition_key=condition_key
        )
    except Exception:
        logger.exception(
            "synopsis: standing check failed; generating without it"
        )
        return GenerationStanding(status=GENERATION_STANDING_CLEAR)


def _record_synopsis_failure(
    store: NarrativeStore,
    user_id: str,
    condition: dict[str, str],
    *,
    failure_shape: str,
    retry_guidance_seconds: float | None = None,
) -> None:
    """Record one failed synopsis generation attempt under the
    technical-failure class, failure-isolated: a failed record
    loses expenditure discipline for one encounter, never the
    synopsis mechanism itself."""
    try:
        store.record_generation_abstention(
            user_id,
            outlet="synopsis",
            condition_key=condition["condition_key"],
            evidence_signature=condition["evidence_signature"],
            context_digest=condition["context_digest"],
            instruction_version=condition["instruction_version"],
            capability=condition["capability"],
            outcome="technical_failure",
            failure_shape=failure_shape,
            retry_guidance_seconds=retry_guidance_seconds,
        )
    except Exception:
        logger.exception(
            "synopsis: technical-failure record failed; "
            "generation discipline continues"
        )


def _record_synopsis_abstention(
    store: NarrativeStore,
    user_id: str,
    condition: dict[str, str],
) -> None:
    """Record one GENUINE ABSTENTION at the synopsis outlet —
    the interim form's explicit NONE from a normally completed
    generation (the terminal form has no decline protocol and
    never reaches this). Same shared record, same failure
    isolation as the failure recording: the abstention is
    expenditure state, and its loss must never break the
    generation path that produced the decline."""
    try:
        store.record_generation_abstention(
            user_id,
            outlet="synopsis",
            condition_key=condition["condition_key"],
            evidence_signature=condition["evidence_signature"],
            context_digest=condition["context_digest"],
            instruction_version=condition["instruction_version"],
            capability=condition["capability"],
            outcome="abstention",
        )
    except Exception:
        logger.exception(
            "synopsis: abstention record failed; "
            "generation discipline continues"
        )


def _finish_reason_of(raw: Any) -> str | None:
    """The completion metadata a generation return carries, if
    any (the dispatch's GenerationText); a plain-str return
    carries none, and None means the completion is unverified."""
    finish = getattr(raw, "finish_reason", None)
    if isinstance(finish, str) and finish:
        return finish
    return None


def _synopsis_failure_shape(raw: Any) -> str:
    """Why a synopsis generation attempt did not complete, from
    its completion metadata — evaluated before its content, as
    at every outlet: a reported abnormal ending classifies by
    its finish reason (truncation, filtering, refusal — the
    latter two deterministic for identical inputs); empty output
    under a normal or unverified completion is an empty
    response."""
    finish = _finish_reason_of(raw)
    if finish is not None and finish != "stop":
        return {
            "length": "truncation",
            "content_filter": "filtering",
            "refusal": "refusal",
        }.get(finish, "abnormal_completion")
    return "empty_response"


def generate_encounter_synopsis(
    store: NarrativeStore,
    user_id: str,
    scope: dict[str, Any],
    *,
    span_messages: SpanMessages,
    generate_fn: Callable | None = None,
    generation_model: str = "",
) -> dict[str, Any] | None:
    """Generate and record one closed encounter's synopsis.

    ``scope`` is an encounter_scopes row (state 'closed'). Returns
    the synopsis record, or None when no record was written: a
    standing record already exists (written once, never
    overwritten), the span's source material is gone (nothing to
    synthesize — the encounter's loss is not papered over with an
    invented account), no generation backend is available, the
    assessment's condition key is retry-gated under the shared
    expenditure discipline (a recent technical failure's delay
    has not elapsed, or its retries are suspended), or the
    generation declined/failed (governing §4: a failed generation
    leaves no row — the failure itself is recorded under the
    technical-failure class, and the encounter keeps owing its
    synopsis). The caller owns the consent gate
    (``steward_derivation``): this function is the mechanism, the
    gate is the caller's ruling to apply.
    """
    existing = store.synopsis_for_encounter(
        user_id, "talk", scope["thread_id"]
    )
    if existing is not None:
        return existing
    try:
        messages = span_messages(
            user_id,
            scope["conversation_id"],
            scope["span_start_message_id"],
            scope.get("span_end_message_id") or "",
        )
    except Exception:
        logger.exception(
            "synopsis: span read failed for encounter %s; no record",
            scope["thread_id"],
        )
        return None
    messages = [m for m in messages if str(m.get("body") or "").strip()]
    if not messages:
        return None
    # Expenditure discipline (founder ruling 2026-12-07): the
    # assessment's condition key is consulted BEFORE spend, on
    # the same three-way standing as the recognition outlets.
    condition = _synopsis_condition(scope, messages)
    standing = _synopsis_standing(
        store, user_id, condition["condition_key"]
    )
    if standing.status == GENERATION_STANDING_SUPPRESSED:
        # Defensive: this outlet records no completed outcome
        # class, so no key of its own can stand suppressed; if a
        # record ever did, the discipline would be honoured.
        return None
    if (
        standing.status == GENERATION_STANDING_RETRY_GATED
        and not standing.eligible
    ):
        logger.info(
            "synopsis: encounter %s retry-gated under the "
            "technical-failure discipline; no generation spent",
            scope["thread_id"],
        )
        return None
    gen = _resolve_generate_fn(generate_fn)
    if gen is None:
        return None
    if not generation_model and generate_fn is None:
        # The backend was resolved internally (the production
        # dispatch): name it on the record. A caller-supplied
        # generate_fn with no label records an empty label —
        # provenance states what is known, never more.
        generation_model = _production_model_label()
    prompt = build_synopsis_prompt(scope, messages)
    try:
        raw = gen(prompt)
    except Exception as exc:
        logger.exception(
            "synopsis: generation failed for encounter %s; no record",
            scope["thread_id"],
        )
        _record_synopsis_failure(
            store,
            user_id,
            condition,
            failure_shape="provider_error",
            retry_guidance_seconds=provider_retry_guidance_seconds(exc),
        )
        return None
    # Completion metadata BEFORE content, as at every outlet: a
    # generation the provider ended abnormally (truncation,
    # filtering, refusal) is a technical failure whatever text it
    # carried — a partial account is not presented as a whole one.
    finish = _finish_reason_of(raw)
    if finish is not None and finish != "stop":
        _record_synopsis_failure(
            store,
            user_id,
            condition,
            failure_shape=_synopsis_failure_shape(raw),
        )
        return None
    text = str(raw or "").strip()
    if not text:
        _record_synopsis_failure(
            store,
            user_id,
            condition,
            failure_shape=_synopsis_failure_shape(raw),
        )
        return None
    record = store.record_encounter_synopsis(
        user_id,
        encounter_kind="talk",
        encounter_key=scope["thread_id"],
        thread_id=scope["thread_id"],
        conversation_id=scope["conversation_id"],
        archetype_id=scope["archetype_id"],
        span_start_message_id=scope["span_start_message_id"],
        span_end_message_id=scope.get("span_end_message_id") or "",
        synopsis_text=text,
        entity_refs=_encounter_entity_refs(store, user_id, scope["thread_id"]),
        source_retained=True,
        generation_model=generation_model,
        instruction_version=SYNOPSIS_INSTRUCTION_VERSION,
        consent_basis="steward_derivation",
    )
    # The assessment completed: end the key's technical-failure
    # run (the history remains in the outcome record; it no
    # longer gates). Failure-isolated, like the recording.
    try:
        store.clear_generation_failure_state(
            user_id,
            outlet="synopsis",
            condition_key=condition["condition_key"],
        )
    except Exception:
        logger.exception(
            "synopsis: failure-state clear failed for encounter "
            "%s; the synopsis stands",
            scope["thread_id"],
        )
    return record


def _is_interim_record(record: dict[str, Any]) -> bool:
    """True when a synopsis record is an interim record: its key
    carries the interim marker AND its instruction version is the
    interim one. Both signals are read from the record itself —
    no parallel marker state exists."""
    return (
        INTERIM_KEY_MARKER in str(record.get("encounter_key") or "")
        and record.get("instruction_version")
        == INTERIM_SYNOPSIS_INSTRUCTION_VERSION
    )


def _record_completeness(record: dict[str, Any]) -> str:
    """A synopsis record's completeness marking, read from the
    record itself: ``interim`` for a partial account of an
    unfinished encounter, ``terminal`` for a closed encounter's
    full-span account."""
    return "interim" if _is_interim_record(record) else "terminal"


def _spans_overlap(
    a: dict[str, Any], b: dict[str, Any]
) -> bool:
    """Whether two synopsis records OF ONE ENCOUNTER account for
    overlapping material (the shared-lineage test).

    A terminal record's span is the whole encounter, so it
    overlaps every other record of the encounter. Interim records
    account for disjoint segments by construction — each segment
    begins after the previous synthesis's span end — so two
    interims overlap only when their spans share an endpoint id
    (the producible anomaly shapes: the same segment re-derived,
    or a segment re-covering material whose watermark message was
    lost, which restarts at a standing segment's start).
    """
    if not _is_interim_record(a) or not _is_interim_record(b):
        return True
    endpoints_a = {
        a.get("span_start_message_id"),
        a.get("span_end_message_id"),
    }
    endpoints_b = {
        b.get("span_start_message_id"),
        b.get("span_end_message_id"),
    }
    return bool(endpoints_a & endpoints_b)


def _interim_segment(
    store: NarrativeStore,
    user_id: str,
    scope: dict[str, Any],
    span_messages: SpanMessages,
) -> tuple[dict[str, Any] | None, list[dict[str, Any]]] | None:
    """The interim segment for one open encounter: ``(prior, segment)``.

    ``prior`` is the encounter's latest standing synopsis record
    (any key form) or None; ``segment`` is the span's messages
    beyond the prior record's span end — the new material since
    the last synthesis — read through the injected span reader
    with an open end (span start → latest). Returns None when the
    span cannot be read (the eligibility simply cannot be derived;
    nothing is owed on an unreadable source, and the loss is not
    papered over). When the prior record's watermark message no
    longer reads (its source partially gone), the segment is
    everything that does read: the interim accounts for what is
    there, and the lineage guard in consumption keeps any overlap
    with the prior account to one evidentiary line.
    """
    records = store.synopses_for_encounter(user_id, scope["thread_id"])
    prior = records[-1] if records else None
    try:
        messages = span_messages(
            user_id,
            scope["conversation_id"],
            scope["span_start_message_id"],
            "",
        )
    except Exception:
        logger.exception(
            "synopsis: span read failed for open encounter %s; "
            "interim eligibility underivable",
            scope["thread_id"],
        )
        return None
    messages = [m for m in messages if str(m.get("body") or "").strip()]
    if prior is None:
        return None, messages
    watermark = prior.get("span_end_message_id") or ""
    ids = [str(m.get("id") or "") for m in messages]
    if watermark in ids:
        return prior, messages[ids.index(watermark) + 1:]
    return prior, messages


def interim_synopsis_owed(
    store: NarrativeStore,
    user_id: str,
    *,
    span_messages: SpanMessages,
    threshold: int | None = None,
) -> list[dict[str, Any]]:
    """The interim owed set, derived fresh from authoritative state.

    Every OPEN Talk encounter whose material beyond its last
    synthesis reaches the material threshold owes an interim
    synopsis. The derivation is the house owed-set pattern: open
    scopes (the store) × standing synopsis records (the watermark
    is the latest record's span end — an encounter with no record
    reads from its span start) × the conversation's messages (the
    injected reader). Nothing is recorded by the derivation; the
    debt is discharged by writing the interim record, whose span
    end becomes the new watermark. The threshold governs
    computational eligibility only: threshold + consent + the
    pass cap are the whole gate — no significance judgment is
    required before an ordinary useful synopsis. Each entry
    carries the scope, the prior record (the continuity input),
    and the derived segment, so the discharging pass does not
    re-read what it just derived.
    """
    bound = (
        interim_material_threshold() if threshold is None else threshold
    )
    owed: list[dict[str, Any]] = []
    for scope in store.open_encounter_scopes_for(user_id):
        derived = _interim_segment(store, user_id, scope, span_messages)
        if derived is None:
            continue
        prior, segment = derived
        if len(segment) >= bound:
            owed.append(
                {
                    "scope": scope,
                    "prior_synopsis": prior,
                    "segment_messages": segment,
                }
            )
    return owed


def generate_interim_synopsis(
    store: NarrativeStore,
    user_id: str,
    scope: dict[str, Any],
    *,
    span_messages: SpanMessages,
    generate_fn: Callable | None = None,
    generation_model: str = "",
    threshold: int | None = None,
    prior_synopsis: dict[str, Any] | None = None,
    segment_messages: list[dict[str, Any]] | None = None,
) -> dict[str, Any] | None:
    """Generate and record one OPEN encounter's interim synopsis.

    The interim counterpart of :func:`generate_encounter_synopsis`,
    under the same disciplines: the caller owns the consent gate;
    a failed or declined generation leaves no synopsis row. The
    expenditure discipline is the outlet's shared one: the
    assessment's four-dimensional condition (segment signature,
    scope context carrying the continuity input's identity,
    interim instruction identity, backend capability) is consulted
    before spend on the same three-way standing; technical
    failures are recorded under the failure class and a completed
    generation clears the run. The interim form additionally
    carries its decline protocol, so its generation resolves
    completion-aware: a genuine NONE from a normally completed
    generation is recorded as an abstention under the same
    condition — and neither an abstention nor a failure advances
    the watermark, which is the standing synopsis record alone;
    the encounter remains owed on the standing records.

    The generation's input is the SEGMENT — the messages beyond
    the prior synthesis's span end — with the prior account
    supplied as continuity context through the prompt builder; the
    whole expanding transcript is not re-processed. The record's
    span is the segment it accounts for, its key the interim key
    form (segment end in the key: one key per segment, written
    once), its instruction version the interim version (the
    completeness marking). Returns the record, or None when
    nothing was written: the segment is below the material
    threshold (not eligible), a standing record already covers
    this segment, the condition's standing gates re-spend, the
    source is gone, no backend is available, or the generation
    abstained/failed. ``prior_synopsis`` / ``segment_messages``
    let the discharging pass hand in what its derivation already
    computed; when absent they are derived here.
    """
    if segment_messages is None:
        derived = _interim_segment(store, user_id, scope, span_messages)
        if derived is None:
            return None
        prior_synopsis, segment_messages = derived
    segment = [
        m for m in segment_messages if str(m.get("body") or "").strip()
    ]
    bound = (
        interim_material_threshold() if threshold is None else threshold
    )
    if len(segment) < bound:
        return None
    segment_start_id = str(segment[0].get("id") or "")
    segment_end_id = str(segment[-1].get("id") or "")
    encounter_key = (
        f"{scope['thread_id']}{INTERIM_KEY_MARKER}{segment_end_id}"
    )
    existing = store.synopsis_for_encounter(
        user_id, "talk", encounter_key
    )
    if existing is not None:
        return existing
    # Expenditure discipline (founder ruling 2026-12-07): the
    # assessment's condition key is consulted BEFORE spend, on
    # the same three-way standing as the recognition outlets and
    # the terminal form above.
    condition = _synopsis_condition(
        scope, segment, interim=True, prior_synopsis=prior_synopsis
    )
    standing = _synopsis_standing(
        store, user_id, condition["condition_key"]
    )
    if standing.status == GENERATION_STANDING_SUPPRESSED:
        return None
    if (
        standing.status == GENERATION_STANDING_RETRY_GATED
        and not standing.eligible
    ):
        logger.info(
            "synopsis: interim generation for encounter %s "
            "retry-gated under the technical-failure discipline; "
            "no generation spent",
            scope["thread_id"],
        )
        return None
    gen = (
        generate_fn
        if generate_fn is not None
        else _resolve_completion_generate_fn()
    )
    if gen is None:
        return None
    if not generation_model and generate_fn is None:
        generation_model = _production_model_label()
    prompt = build_synopsis_prompt(
        scope,
        segment,
        interim=True,
        prior_synopsis_text=(
            str(prior_synopsis.get("synopsis_text") or "")
            if prior_synopsis
            else ""
        ),
    )
    try:
        raw = gen(prompt)
    except Exception as exc:  # generation failure leaves no record
        logger.exception(
            "synopsis: interim generation failed for encounter %s; "
            "no record",
            scope["thread_id"],
        )
        _record_synopsis_failure(
            store,
            user_id,
            condition,
            failure_shape="provider_error",
            retry_guidance_seconds=provider_retry_guidance_seconds(exc),
        )
        return None
    # Completion metadata BEFORE content, as at every outlet: the
    # decline protocol's NONE is evidence only from a generation
    # known to have completed normally; anything else is a
    # technical failure whatever text it carried.
    finish = _finish_reason_of(raw)
    if finish is not None and finish != "stop":
        _record_synopsis_failure(
            store,
            user_id,
            condition,
            failure_shape=_synopsis_failure_shape(raw),
        )
        return None
    text = str(raw or "").strip()
    if not text:
        _record_synopsis_failure(
            store,
            user_id,
            condition,
            failure_shape=_synopsis_failure_shape(raw),
        )
        return None
    if text.upper() == "NONE":
        if finish == "stop":
            # The genuine decline: expenditure state only — NO
            # synopsis row is written, so the watermark (the
            # standing record's span end) does not move and the
            # encounter remains owed under its standing.
            _record_synopsis_abstention(store, user_id, condition)
        else:
            # A NONE whose completion is unverified is not
            # evidence of a decline.
            _record_synopsis_failure(
                store,
                user_id,
                condition,
                failure_shape="unverified_completion",
            )
        return None
    record = store.record_encounter_synopsis(
        user_id,
        encounter_kind="talk",
        encounter_key=encounter_key,
        thread_id=scope["thread_id"],
        conversation_id=scope["conversation_id"],
        archetype_id=scope["archetype_id"],
        span_start_message_id=segment_start_id,
        span_end_message_id=segment_end_id,
        synopsis_text=text,
        entity_refs=_encounter_entity_refs(store, user_id, scope["thread_id"]),
        source_retained=True,
        generation_model=generation_model,
        instruction_version=INTERIM_SYNOPSIS_INSTRUCTION_VERSION,
        consent_basis="steward_derivation",
    )
    # The assessment completed: end the key's technical-failure
    # run, exactly as the terminal form does.
    try:
        store.clear_generation_failure_state(
            user_id,
            outlet="synopsis",
            condition_key=condition["condition_key"],
        )
    except Exception:
        logger.exception(
            "synopsis: failure-state clear failed for encounter "
            "%s; the synopsis stands",
            scope["thread_id"],
        )
    return record


@dataclass(frozen=True)
class SynopsisCandidate:
    """One synopsis ↔ thread antecedent candidate (writes nothing)."""

    synopsis_id: str
    thread_id: str
    shared_entity_refs: tuple[str, ...]
    score: float
    #: The shared ref with the greatest rarity weight — the
    #: citation's entity annotation when the candidate is attached.
    strongest_ref: str = ""
    #: The synopsis record's completeness marking (``"interim"``
    #: or ``"terminal"``), read from the record itself, so the
    #: assessment consuming the candidate can see whether the
    #: account is partial.
    completeness: str = "terminal"


def discover_synopsis_candidates(
    store: NarrativeStore,
    user_id: str,
    *,
    min_score: float = _discovery.DEFAULT_MIN_SCORE,
) -> list[SynopsisCandidate]:
    """Match synopses against pairable threads. Writes nothing.

    Discovery's own arithmetic (discovery.discover): shared entity
    refs scored by rarity — 2 / (number of pairable threads
    carrying the ref) — gated at the same minimum score. The
    pairing set is discovery's own (``_pairable_threads``: the
    pairable statuses, discovery's own proposals excluded by its
    recursion discipline — a synopsis is candidate material FOR
    discovery, so it is matched against exactly the threads
    discovery pairs). The synopsis's own encounter thread is
    always excluded (one line, one count: the synopsis and its
    source encounter are a single evidentiary line, governing
    §5.6), and synopses never add carriers to the rarity
    denominator.
    """
    threads = _discovery._pairable_threads(store, user_id)
    if not threads:
        return []
    ref_maps = {
        thread.id: _discovery._thread_ref_map(store, user_id, thread.id)
        for thread in threads
    }
    ref_thread_count: dict[str, int] = {}
    for mapping in ref_maps.values():
        for ref in mapping:
            ref_thread_count[ref] = ref_thread_count.get(ref, 0) + 1
    candidates: list[SynopsisCandidate] = []
    for record in store.encounter_synopses_for(user_id):
        try:
            refs = set(json.loads(record.get("entity_refs_json") or "[]"))
        except (TypeError, ValueError):
            refs = set()
        if not refs:
            continue
        for thread in threads:
            if thread.id == record.get("thread_id"):
                continue  # one line, one count (§5.6)
            shared = sorted(refs & set(ref_maps[thread.id]))
            if not shared:
                continue
            score = sum(2.0 / ref_thread_count[ref] for ref in shared)
            if score < min_score:
                continue
            strongest = max(
                shared, key=lambda ref: (2.0 / ref_thread_count[ref], ref)
            )
            candidates.append(
                SynopsisCandidate(
                    synopsis_id=record["id"],
                    thread_id=thread.id,
                    shared_entity_refs=tuple(shared),
                    score=score,
                    strongest_ref=strongest,
                    completeness=_record_completeness(record),
                )
            )
    return candidates


@dataclass
class SynopsisPassResult:
    """What one synopsis stage of a sweep pass did."""

    generated_ids: list[str] = field(default_factory=list)
    declined: int = 0
    owed_remaining: int = 0
    markers_flipped: list[str] = field(default_factory=list)
    candidates: list[dict[str, Any]] = field(default_factory=list)
    attached: list[dict[str, Any]] = field(default_factory=list)
    #: Interim discharge (ongoing-conversation synthesis): records
    #: written for still-open encounters, and the interim debt
    #: still standing after the pass.
    interim_generated_ids: list[str] = field(default_factory=list)
    interim_owed_remaining: int = 0
    #: Candidates whose attachment the shared-lineage guard
    #: suppressed: an overlapping synopsis of the same encounter
    #: already stands cited on the thread — one evidentiary line.
    lineage_suppressed: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "generated_ids": list(self.generated_ids),
            "declined": self.declined,
            "owed_remaining": self.owed_remaining,
            "markers_flipped": list(self.markers_flipped),
            "candidates": list(self.candidates),
            "attached": list(self.attached),
            "interim_generated_ids": list(self.interim_generated_ids),
            "interim_owed_remaining": self.interim_owed_remaining,
            "lineage_suppressed": list(self.lineage_suppressed),
        }


def run_synopsis_pass(
    store: NarrativeStore,
    user_id: str,
    *,
    span_messages: SpanMessages | None = None,
    generate_fn: Callable | None = None,
    generation_model: str = "",
    discharge_max: int = SYNOPSIS_PASS_GENERATION_MAX,
    interim_threshold: int | None = None,
) -> SynopsisPassResult:
    """One synopsis stage for a user: discharge, refresh, consume.

    The sweep's production entry point, run inside the sweep's
    consent gate (the caller checks ``steward_derivation``; without
    consent this stage never runs). Four movements:

    1. DISCHARGE — closed encounters still owing a synopsis get
       one, oldest first, up to ``discharge_max`` generations.
       Requires ``span_messages`` (the retained conversations);
       without a reader the debt simply stands for a later pass.
    2. INTERIM DISCHARGE — open encounters whose material beyond
       their last synthesis reached the material threshold get an
       interim synopsis, oldest first, inside the SAME per-pass
       cap: terminal close-out obligations are discharged first,
       and interim eligibility spends only the cap that remains.
    3. REFRESH — the source-retained marker of standing records is
       re-checked against the source: a span that no longer reads
       flips the marker, dated on the record. A failed read flips
       nothing (loss is asserted only on a clean empty read).
    4. CONSUME — synopses are matched against pairable threads
       (discover_synopsis_candidates); each candidate's outcome is
       attachment and citation: a derivative-grade evidence row
       citing the synopsis record joins the matched thread —
       unless an overlapping synopsis of the same encounter
       already stands cited there (shared lineage: one evidentiary
       line per encounter per thread; the candidate is reported
       as lineage-suppressed instead).
    """
    result = SynopsisPassResult()
    if span_messages is not None:
        owed = store.closed_scopes_without_synopsis(user_id)
        attempts = 0
        for scope in owed:
            if attempts >= discharge_max:
                break
            attempts += 1
            record = generate_encounter_synopsis(
                store,
                user_id,
                scope,
                span_messages=span_messages,
                generate_fn=generate_fn,
                generation_model=generation_model,
            )
            if record is None:
                result.declined += 1
            else:
                result.generated_ids.append(record["id"])
        result.owed_remaining = len(
            store.closed_scopes_without_synopsis(user_id)
        )
        owed_interim = interim_synopsis_owed(
            store,
            user_id,
            span_messages=span_messages,
            threshold=interim_threshold,
        )
        for entry in owed_interim:
            if attempts >= discharge_max:
                break
            attempts += 1
            record = generate_interim_synopsis(
                store,
                user_id,
                entry["scope"],
                span_messages=span_messages,
                generate_fn=generate_fn,
                generation_model=generation_model,
                threshold=interim_threshold,
                prior_synopsis=entry["prior_synopsis"],
                segment_messages=entry["segment_messages"],
            )
            if record is None:
                result.declined += 1
            else:
                result.interim_generated_ids.append(record["id"])
        result.interim_owed_remaining = len(
            interim_synopsis_owed(
                store,
                user_id,
                span_messages=span_messages,
                threshold=interim_threshold,
            )
        )
        for record in store.encounter_synopses_for(user_id):
            if record.get("encounter_kind") != "talk":
                continue
            if not record.get("source_retained"):
                continue
            try:
                messages = span_messages(
                    user_id,
                    record["conversation_id"],
                    record["span_start_message_id"],
                    record["span_end_message_id"] or "",
                )
            except Exception:
                logger.exception(
                    "synopsis: retention re-check failed for %s; "
                    "marker untouched",
                    record["id"],
                )
                continue
            if not messages:
                store.set_synopsis_source_retained(
                    user_id, record["id"], retained=False
                )
                result.markers_flipped.append(record["id"])
    records_by_id = {
        record["id"]: record
        for record in store.encounter_synopses_for(user_id)
    }
    cited_by_thread: dict[str, list[dict[str, Any]]] = {}

    def _cited_records(thread_id: str) -> list[dict[str, Any]]:
        """Synopsis records already cited on one thread (the
        standing evidentiary lines), resolved from its evidence
        rows — the lineage guard's view of what a new citation
        would duplicate."""
        if thread_id not in cited_by_thread:
            cited_by_thread[thread_id] = [
                records_by_id[row.ref_id]
                for row in store.evidence_for(user_id, thread_id)
                if row.ref_kind == "synopsis"
                and row.ref_id in records_by_id
            ]
        return cited_by_thread[thread_id]

    candidates = discover_synopsis_candidates(store, user_id)
    # Terminal candidates attach before interim ones (stable for
    # the rest): when a complete account and a partial account of
    # one encounter both match a thread in this pass, the complete
    # account is the lineage's representative and the partial is
    # suppressed — never the reverse.
    candidates.sort(
        key=lambda c: 0 if c.completeness == "terminal" else 1
    )
    for candidate in candidates:
        result.candidates.append(
            {
                "synopsis_id": candidate.synopsis_id,
                "thread_id": candidate.thread_id,
                "shared_entity_refs": list(candidate.shared_entity_refs),
                "score": candidate.score,
                "completeness": candidate.completeness,
            }
        )
        syn_record = records_by_id.get(candidate.synopsis_id)
        if syn_record is not None and any(
            other["id"] != syn_record["id"]
            and other.get("thread_id") == syn_record.get("thread_id")
            and _spans_overlap(other, syn_record)
            for other in _cited_records(candidate.thread_id)
        ):
            # Shared lineage: an overlapping synopsis of the same
            # encounter already stands cited on this thread. One
            # evidentiary line per encounter per thread — the
            # overlapping account adds no independent support, and
            # the standing citation is never rewritten.
            result.lineage_suppressed.append(
                {
                    "synopsis_id": candidate.synopsis_id,
                    "thread_id": candidate.thread_id,
                    "completeness": candidate.completeness,
                    "reason": "an overlapping synopsis of the same "
                    "encounter already stands cited on this thread "
                    "(one evidentiary line, governing §5.6)",
                }
            )
            continue
        # The citation carries the candidate's strongest shared
        # ref (greatest rarity weight) as its entity annotation.
        row_id = store.attach_synopsis_evidence(
            user_id,
            candidate.thread_id,
            synopsis_id=candidate.synopsis_id,
            entity_ref=candidate.strongest_ref,
            note="encounter synopsis antecedent — derivative "
            "evidence (governing §4)",
        )
        if syn_record is not None and all(
            other["id"] != syn_record["id"]
            for other in _cited_records(candidate.thread_id)
        ):
            _cited_records(candidate.thread_id).append(syn_record)
        result.attached.append(
            {
                "synopsis_id": candidate.synopsis_id,
                "thread_id": candidate.thread_id,
                "evidence_row_id": row_id,
                "completeness": candidate.completeness,
            }
        )
    return result


def production_synopsis_generator(
    store: NarrativeStore,
    user_id: str,
    scope: dict[str, Any],
    *,
    span_messages: SpanMessages,
) -> dict[str, Any] | None:
    """The close-out locus: generate a just-closed encounter's
    synopsis in the moment, when the moment can.

    Wired into the noting writer's close paths by
    ``default_noting_writer`` when the assembly supplies a span
    reader — the reader is INJECTED because the narrative package
    never imports the conversation store (the provider discipline
    the sweep's meeting provider established). Consent is checked
    HERE (``steward_derivation``, Tier 2 ruling): without it the
    close proceeds and the encounter simply owes its synopsis —
    and the sweep, equally gated, will not discharge the debt
    either, so a non-consenting visitor's encounters leave no
    synopsis, exactly as the floor's consent basis prescribes.
    All failures are the caller's to isolate; this function
    declines quietly (None) on any of its own.
    """
    from .consent import steward_consent_allowed

    if not steward_consent_allowed(user_id):
        return None
    return generate_encounter_synopsis(
        store,
        user_id,
        scope,
        span_messages=span_messages,
        generate_fn=None,
        generation_model=_production_model_label(),
    )


def _production_model_label() -> str:
    """The generating backend's label for the record's provenance.

    The dispatch llm_keys.generate resolves is the intake provider;
    naming it (plus this module's instruction version, recorded
    alongside) is the truthful provenance the record can carry.
    """
    try:
        from local_ai.agent_intake.llm_keys import resolve_intake_provider

        return f"intake:{resolve_intake_provider()}"
    except Exception:
        return "intake:unresolved"


__all__ = [
    "INTERIM_KEY_MARKER",
    "INTERIM_MATERIAL_THRESHOLD_DEFAULT",
    "INTERIM_MATERIAL_THRESHOLD_ENV",
    "INTERIM_SYNOPSIS_INSTRUCTION_VERSION",
    "SYNOPSIS_INSTRUCTION_VERSION",
    "SYNOPSIS_PASS_GENERATION_MAX",
    "SpanMessages",
    "SynopsisCandidate",
    "SynopsisPassResult",
    "build_synopsis_prompt",
    "discover_synopsis_candidates",
    "generate_encounter_synopsis",
    "generate_interim_synopsis",
    "interim_material_threshold",
    "interim_synopsis_owed",
    "production_synopsis_generator",
    "run_synopsis_pass",
]

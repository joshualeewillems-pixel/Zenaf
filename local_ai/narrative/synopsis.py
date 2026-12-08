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
"""

from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any, Callable

from . import discovery as _discovery
from .derivation import (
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


def build_synopsis_prompt(
    scope: dict[str, Any], messages: list[dict[str, Any]]
) -> str:
    """The generation prompt for one encounter's synopsis.

    The transcript is rendered with speaker attribution preserved
    (visitor vs the seat, by archetype tag) — the content
    discipline of governing §4 starts with the input keeping the
    two parties' expressions distinct.
    """
    lines = [_SYNOPSIS_INSTRUCTION, ""]
    seat = scope.get("archetype_id") or "the seat"
    lines.append(f"Encounter: conversation {scope.get('conversation_id', '')}, seat {seat}.")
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


def _canonical_digest(parts: Any) -> str:
    canonical = json.dumps(parts, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _synopsis_condition(
    scope: dict[str, Any], messages: list[dict[str, Any]]
) -> dict[str, str]:
    """A synopsis assessment's four identity dimensions, on the
    recognition outlets' discipline: the span signature (the
    conversation, its bounds, and each message's identity and
    content digest — a changed span is a changed assessment);
    the scope context (the encounter kind and seat); the
    instruction identity (version constant + assembly digest);
    the backend capability (derivation's label, as at every
    outlet). The composite key follows recognition's recipe."""
    span = [
        [
            str(message.get("id") or ""),
            hashlib.sha256(
                str(message.get("body") or "").encode("utf-8")
            ).hexdigest(),
        ]
        for message in messages
    ]
    evidence_signature = f"synopsis:{scope['thread_id']}:" + (
        _canonical_digest(
            {
                "conversation": scope["conversation_id"],
                "span_start": scope["span_start_message_id"],
                "span_end": scope.get("span_end_message_id") or "",
                "messages": span,
            }
        )
    )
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

    def to_dict(self) -> dict[str, Any]:
        return {
            "generated_ids": list(self.generated_ids),
            "declined": self.declined,
            "owed_remaining": self.owed_remaining,
            "markers_flipped": list(self.markers_flipped),
            "candidates": list(self.candidates),
            "attached": list(self.attached),
        }


def run_synopsis_pass(
    store: NarrativeStore,
    user_id: str,
    *,
    span_messages: SpanMessages | None = None,
    generate_fn: Callable | None = None,
    generation_model: str = "",
    discharge_max: int = SYNOPSIS_PASS_GENERATION_MAX,
) -> SynopsisPassResult:
    """One synopsis stage for a user: discharge, refresh, consume.

    The sweep's production entry point, run inside the sweep's
    consent gate (the caller checks ``steward_derivation``; without
    consent this stage never runs). Three movements:

    1. DISCHARGE — closed encounters still owing a synopsis get
       one, oldest first, up to ``discharge_max`` generations.
       Requires ``span_messages`` (the retained conversations);
       without a reader the debt simply stands for a later pass.
    2. REFRESH — the source-retained marker of standing records is
       re-checked against the source: a span that no longer reads
       flips the marker, dated on the record. A failed read flips
       nothing (loss is asserted only on a clean empty read).
    3. CONSUME — synopses are matched against pairable threads
       (discover_synopsis_candidates); each candidate's outcome is
       attachment and citation: a derivative-grade evidence row
       citing the synopsis record joins the matched thread.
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
    for candidate in discover_synopsis_candidates(store, user_id):
        result.candidates.append(
            {
                "synopsis_id": candidate.synopsis_id,
                "thread_id": candidate.thread_id,
                "shared_entity_refs": list(candidate.shared_entity_refs),
                "score": candidate.score,
            }
        )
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
        result.attached.append(
            {
                "synopsis_id": candidate.synopsis_id,
                "thread_id": candidate.thread_id,
                "evidence_row_id": row_id,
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
    "SYNOPSIS_INSTRUCTION_VERSION",
    "SYNOPSIS_PASS_GENERATION_MAX",
    "SpanMessages",
    "SynopsisCandidate",
    "SynopsisPassResult",
    "build_synopsis_prompt",
    "discover_synopsis_candidates",
    "generate_encounter_synopsis",
    "production_synopsis_generator",
    "run_synopsis_pass",
]

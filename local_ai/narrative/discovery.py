"""Narrative Steward Phase 3 — emergent narrative discovery.

Discovery asks "what might we have overlooked entirely?" — a
relationship not explicitly present in any individual conversation.
It is distinct from revision ("what might we have misunderstood?",
Phase 6) and distinct from correspondence (a metaphor illuminating
a tension, Phase 7): a discovery proposes a structural relationship
between threads, with no metaphor, no generated prose, and no
automatic chaining to anything else.

Deterministic and generation-free: candidates are thread PAIRS
whose evidence shares entity refs, scored by rarity — a ref that
appears in few threads is distinctive; a ref that appears
everywhere is generic. Precision gating, not generation:

- Single-thread candidates never surface (a pair is required).
- Low-overlap pairs never surface: the rarity-weighted score
  must reach ``min_score`` (default 1.0 — one ref unique to the
  pair, or equivalent weight).
- A pair already covered by an existing thread's evidence never
  surfaces (the relationship is already inside one story).
- Examining evidence and finding no defensible relationship is
  ABSTENTION, and abstention writes nothing: ``discover``
  returns a result object, not a row. Only ``propose`` writes,
  and only as nascent ``steward_proposal`` threads — reviewable
  births, never auto-activations, never training input.

A discovery proposal thread cites the shared evidence refs from
both threads, states the shared refs and the two alternative
explanations (shared underlying pattern vs coincidence) in its
scope note, and stays provisional until the user verdicts it.
Discovery never cites itself as evidence, never becomes evidence
for a later discovery, and never triggers a correspondence.

Pairing eligibility (founder ruling, 2026-12-07): discovery does
not require prior establishment. Nascent material IS pairable —
derivation-born nascent threads (origin ``steward_proposal``
without the discovery scope marker), user-declared threads, and
noting encounter threads pair alongside active/dormant threads,
with their standing carried through unchanged: a relationship
derived from provisional interpretations remains provisional,
and pairing upgrades nothing. The one nascent exclusion is
discovery's OWN proposals, identified by the discovery scope
marker (scope begins "discovery: threads share"): their cited
evidence is borrowed from their parents, so pairing them would
double-count it and let a recursive association manufacture
support. Finished statuses (resolved / retired / archived — a
rejected birth archives, so rejection is preserved) stay out,
and erased material is simply absent.

Production wiring: the steward sweep runs
:func:`run_discovery_pass` once per user per pass, inside the
same consent gate as the sweep's other derivation passes — no
consent, no discovery, and the pass is failure-isolated so a
discovery failure can never break the sweep that produced its
evidence. There is no separate switch: discovery is
deterministic and generation-free, and runs under exactly the
discipline derivation already runs under.

:func:`discover` is also the pair assessment recognition's
correspondence outlet consumes (reconciliation, 2026-12-07):
one assessment — pair enumeration, rarity scoring, coverage
dedupe — read by both consumers. The discovery pass proposes
births from it, over this module's widened pairable set; Outlet
C reads it over the established thread set §1 preserved for
that outlet (the ``threads`` parameter) and adds only its
opposition test on top. Neither re-runs the other's half, and
the coverage dedupe is what keeps a pair this module already
proposed from being re-proposed as a correspondence.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .conversational_context import (
    SeatExpressionContext,
    resolve_thread_exchanges,
    seat_expression_context,
)
from .currency import PLACEMENT_CURRENT, derive_currency
from .derivation import birth_signature_from_keys
from .models import NarrativeThread
from .refs import SourceRef
from .store import NarrativeStore

#: Thread statuses eligible for discovery pairing (founder ruling
#: 2026-12-07): nascent threads pair alongside active/dormant —
#: establishment is not a prerequisite for discovery. Within the
#: nascent set, discovery's own proposals are still never inputs
#: (see :func:`_is_discovery_proposal`); resolved/retired/archived
#: threads are finished business.
_PAIRABLE_STATUSES = ("active", "dormant", "nascent")

#: The scope prefix :func:`propose` writes on every discovery
#: proposal thread. It is the marker that identifies a thread as
#: discovery's own output — and therefore never a pairing input.
DISCOVERY_SCOPE_PREFIX = "discovery: threads share"

#: Default gate: one ref unique to the pair scores exactly 1.0.
DEFAULT_MIN_SCORE = 1.0


@dataclass(frozen=True)
class DiscoveryCandidate:
    """One candidate relationship between two threads."""

    thread_a_id: str
    thread_b_id: str
    shared_entity_refs: tuple[str, ...]
    score: float
    #: Evidence rows (one per shared ref, from either thread) that
    #: the proposal thread will cite. Row ids are thread-agnostic
    #: only as (kind, id) pairs — rebuilt as SourceRefs at propose
    #: time from the source rows.
    evidence_keys: tuple[tuple[str, str, str], ...] = ()
    #: The two alternatives, always stated together. A discovery
    #: never asserts which is true — that is the user's verdict.
    alternatives: tuple[str, ...] = (
        "a shared underlying pattern across both stories",
        "coincidence — the shared refs do not indicate a pattern",
    )
    #: Standing carried through, exactly as the store records it:
    #: each input thread's lifecycle status, and whether it holds
    #: a standing (accepted) reading — its ``standing_reading_id``
    #: — versus only proposed readings. No grade scale is invented:
    #: status + the standing pointer are the store's own facts.
    thread_a_status: str = ""
    thread_b_status: str = ""
    thread_a_standing_reading_id: str | None = None
    thread_b_standing_reading_id: str | None = None
    #: Ids of CURRENT proposed readings on the two inputs (currency
    #: per currency.py: superseded/rejected readings are history
    #: and never appear), carried as context only when BOTH inputs
    #: carry such a reading. Interpretations held about the inputs
    #: — explicitly NOT evidence: they never enter ``evidence_keys``
    #: and never affect the score.
    context_reading_ids: tuple[str, ...] = ()
    #: Shared refs whose pairing support came from an exchange read
    #: (§2 conversational context): the ref was found in the
    #: visitor's OWN words in the retained exchange behind a cited
    #: event, on at least one side where the event layer's annotated
    #: refs did not already carry it. Provenance only — the cited
    #: evidence remains the underlying Tier E event row.
    exchange_resolved_refs: tuple[str, ...] = ()
    #: Seat expression context for the shared refs: which seat
    #: expressed what about the ref, recorded as ids + typing
    #: ``seat_expression`` ONLY. Never evidence, never scored,
    #: never in ``evidence_keys`` (see conversational_context.py).
    exchange_context: tuple[SeatExpressionContext, ...] = ()

    @property
    def provisional(self) -> bool:
        """True when any input is nascent (unverdicted).

        A relationship derived from provisional material remains
        provisional: the flag describes the inputs' standing, and
        pairing itself establishes nothing.
        """
        return "nascent" in (self.thread_a_status, self.thread_b_status)


@dataclass
class DiscoveryResult:
    """The outcome of one discovery pass. Never a stored row."""

    candidates: list[DiscoveryCandidate] = field(default_factory=list)
    pairs_examined: int = 0
    #: True when pairs were examined and none passed the gate.
    #: Abstention is a complete result, not a failure — and it
    #: writes nothing.
    abstained: bool = False


def _live_threads(
    store: NarrativeStore, user_id: str
) -> list[NarrativeThread]:
    """Established threads (active/dormant).

    Kept at its original width for its other consumer — the
    recognition pass's correspondence pairing, which this ruling
    does not widen. Discovery itself pairs through
    :func:`_pairable_threads`.
    """
    return [
        thread
        for thread in store.threads_for(user_id, limit=None)
        if thread.status in ("active", "dormant")
    ]


def _is_discovery_proposal(thread: NarrativeThread) -> bool:
    """Is this thread discovery's own proposal output?

    Identified by the scope marker :func:`propose` writes. Such a
    thread's cited evidence is borrowed from its parents; pairing
    it would double-count that evidence (recursion discipline).
    """
    return bool(
        thread.scope and thread.scope.startswith(DISCOVERY_SCOPE_PREFIX)
    )


def _pairable_threads(
    store: NarrativeStore, user_id: str
) -> list[NarrativeThread]:
    """Threads discovery may pair: pairable statuses, minus
    discovery's own proposals (any status)."""
    return [
        thread
        for thread in store.threads_for(user_id, limit=None)
        if thread.status in _PAIRABLE_STATUSES
        and not _is_discovery_proposal(thread)
    ]


def _current_proposed_reading_ids(
    store: NarrativeStore, user_id: str, thread: NarrativeThread
) -> tuple[str, ...]:
    """Ids of the thread's CURRENT proposed readings.

    Currency is derived by currency.py over the thread's readings
    and change records — never read off raw status alone — so a
    reading organically superseded by a change record is history
    here even while its stored status still says ``proposed``,
    and stored superseded/rejected readings are history too.
    """
    readings = store.readings_for(user_id, thread.id)
    if not readings:
        return ()
    currency = derive_currency(
        thread, readings, store.changes_for(user_id, thread.id)
    )
    return tuple(
        reading.id
        for reading in readings
        if reading.status == "proposed"
        and currency[reading.id].placement == PLACEMENT_CURRENT
    )


def _thread_ref_map(
    store: NarrativeStore, user_id: str, thread_id: str
) -> dict[str, list]:
    """entity_ref -> evidence rows carrying it, for one thread."""
    by_ref: dict[str, list] = {}
    for row in store.evidence_for(user_id, thread_id):
        if row.entity_ref:
            by_ref.setdefault(row.entity_ref, []).append(row)
    return by_ref


def discover(
    store: NarrativeStore,
    user_id: str,
    *,
    min_score: float = DEFAULT_MIN_SCORE,
    threads: list[NarrativeThread] | None = None,
    conversation_store=None,
    activity_events=None,
) -> DiscoveryResult:
    """Find candidate cross-thread relationships. Writes nothing.

    Rarity weight for a shared ref is 2 / (number of pairable
    threads carrying it): a ref carried by exactly the pair scores
    1.0; a ref carried by ten threads scores 0.2. Pairs are
    skipped when an existing thread's evidence already covers all
    their shared refs (any status — a settled story is not
    re-proposed as a discovery).

    ``threads`` optionally supplies the pairing universe — the
    threads to pair, and the rarity denominator's population.
    The default (None) is discovery's own widened pairable set
    (:func:`_pairable_threads`). Recognition's correspondence
    outlet passes the established set (:func:`_live_threads`):
    §1 preserved that width for correspondence, and §3's
    reconciliation has correspondence consume THIS assessment
    rather than re-run a parallel one — one assessment machinery,
    with the universe each ruling prescribed for its consumer.
    Coverage dedupe and dismissal memory are universe-independent:
    they consult every thread and the dismissal store regardless
    of the pairing universe, so a pair a discovery proposal
    already covers never surfaces for any consumer.

    Conversational context (§2, founder ruling 2026-12-07): when
    a ``conversation_store`` and ``activity_events`` are supplied,
    each thread's cited conversation-turn events are resolved to
    their retained exchanges (read in place, nothing copied).
    Entity refs appearing in the visitor's OWN words within those
    exchanges count exactly as the thread's event-layer refs do —
    the same Tier E material, deduped by message id, so the store
    read never double-counts the event's evidence_text. Seat-side
    mentions contribute NOTHING to the score and NOTHING to
    evidence; they are recorded on the candidate only as
    ``exchange_context`` (seat expression, ids only).
    """
    if threads is None:
        threads = _pairable_threads(store, user_id)
    ref_maps = {
        thread.id: _thread_ref_map(store, user_id, thread.id)
        for thread in threads
    }
    original_ref_sets = {
        thread_id: set(mapping) for thread_id, mapping in ref_maps.items()
    }
    # Exchange-derived linkage (§2). exchange_refs[tid][ref] is the
    # thread's cited EVENT row whose exchange's visitor words carry
    # the ref — the Tier E row any proposal cites for that ref.
    exchange_refs: dict[str, dict[str, object]] = {}
    exchange_resolutions: dict[str, list] = {}
    if conversation_store is not None:
        events = (
            activity_events(user_id)
            if callable(activity_events)
            else activity_events
        )
        for thread in threads:
            resolutions = resolve_thread_exchanges(
                store, user_id, thread.id, conversation_store, events
            )
            exchange_resolutions[thread.id] = resolutions
            by_ref: dict[str, object] = {}
            rows_by_event = {
                row.ref_id: row
                for row in store.evidence_for(user_id, thread.id)
                if row.ref_kind == "event"
            }
            for resolution in resolutions:
                row = rows_by_event.get(resolution.event_id)
                if row is None:
                    continue
                for ref in resolution.visitor_entity_refs():
                    by_ref.setdefault(ref, row)
            exchange_refs[thread.id] = by_ref
            for ref, row in by_ref.items():
                ref_maps[thread.id].setdefault(ref, []).append(row)
    # Rarity denominator: ref_thread_count counts the pairing
    # universe in play — by default the WIDENED pairable set
    # (nascent material included, discovery's own proposals
    # excluded), under which a ref shared with provisional
    # material counts more carriers and scores LOWER than it did
    # when only established threads counted — the widened
    # denominator makes scores stricter, never looser. That is
    # the conservative direction, and it is intended. A supplied
    # universe (correspondence's established set) counts its own
    # population, exactly as that consumer's arithmetic always did.
    ref_thread_count: dict[str, int] = {}
    for mapping in ref_maps.values():
        for ref in mapping:
            ref_thread_count[ref] = ref_thread_count.get(ref, 0) + 1
    # Evidence keys per thread, for coverage dedupe: a pair is
    # skipped when a THIRD thread's evidence already covers all
    # their shared refs — the relationship already lives inside
    # one story. The pair's own threads never count (their own
    # evidence trivially covers their own refs).
    key_sets: dict[str, set[tuple[str, str]]] = {}
    for thread in store.threads_for(user_id, limit=None):
        key_sets[thread.id] = {
            (row.ref_kind, row.ref_id)
            for row in store.evidence_for(user_id, thread.id)
        }
    candidates: list[DiscoveryCandidate] = []
    pairs_examined = 0
    for i, thread_a in enumerate(threads):
        for thread_b in threads[i + 1 :]:
            pairs_examined += 1
            shared = sorted(
                set(ref_maps[thread_a.id]) & set(ref_maps[thread_b.id])
            )
            if not shared:
                continue
            score = sum(
                2.0 / ref_thread_count[ref] for ref in shared
            )
            if score < min_score:
                continue
            evidence_keys: list[tuple[str, str, str]] = []
            for ref in shared:
                rows = ref_maps[thread_a.id].get(ref) or ref_maps[
                    thread_b.id
                ][ref]
                row = rows[0]
                evidence_keys.append(
                    (row.ref_kind, row.ref_id, row.evidence_kind)
                )
            # Provenance: a shared ref is exchange-resolved when at
            # least one side's linkage came from the exchange read
            # rather than the event layer's annotated refs.
            exchange_resolved = tuple(
                ref
                for ref in shared
                if (
                    ref in exchange_refs.get(thread_a.id, {})
                    and ref not in original_ref_sets[thread_a.id]
                )
                or (
                    ref in exchange_refs.get(thread_b.id, {})
                    and ref not in original_ref_sets[thread_b.id]
                )
            )
            seat_context = seat_expression_context(
                exchange_resolutions.get(thread_a.id, [])
                + exchange_resolutions.get(thread_b.id, []),
                shared,
            )
            key_set = {(kind, ref_id) for kind, ref_id, _ in evidence_keys}
            covered_elsewhere = any(
                key_set <= key_sets[other.id]
                for other in store.threads_for(user_id, limit=None)
                if other.id not in (thread_a.id, thread_b.id)
            )
            if covered_elsewhere:
                continue
            # Dismissal memory, consulted before the candidate is
            # returned: the same thread_birth regime derivation
            # births obey. The signature is content-addressed over
            # the candidate's evidence keys, so a dismissed pair is
            # skipped on the same evidence while genuinely new
            # evidence produces a new signature and may surface.
            signature = birth_signature_from_keys(
                f"{kind}:{ref_id}" for kind, ref_id, _ in evidence_keys
            )
            if store.is_dismissed(
                user_id, kind="thread_birth", signature=signature
            ):
                continue
            # Provisional readings as context only: carried when
            # BOTH inputs hold a current proposed reading. They
            # never enter evidence_keys and never affect the score
            # — pairing remains evidence-row-based, so a pair can
            # never surface on reading overlap alone.
            context_a = _current_proposed_reading_ids(
                store, user_id, thread_a
            )
            context_b = _current_proposed_reading_ids(
                store, user_id, thread_b
            )
            context_reading_ids = (
                context_a + context_b if context_a and context_b else ()
            )
            candidates.append(
                DiscoveryCandidate(
                    thread_a_id=thread_a.id,
                    thread_b_id=thread_b.id,
                    shared_entity_refs=tuple(shared),
                    score=score,
                    evidence_keys=tuple(evidence_keys),
                    thread_a_status=thread_a.status,
                    thread_b_status=thread_b.status,
                    thread_a_standing_reading_id=(
                        thread_a.standing_reading_id
                    ),
                    thread_b_standing_reading_id=(
                        thread_b.standing_reading_id
                    ),
                    context_reading_ids=context_reading_ids,
                    exchange_resolved_refs=exchange_resolved,
                    exchange_context=seat_context,
                )
            )
    return DiscoveryResult(
        candidates=candidates,
        pairs_examined=pairs_examined,
        abstained=pairs_examined > 0 and not candidates,
    )


def _mean_parent_weights(
    weights_list: list[dict[str, float] | None],
) -> dict[str, float]:
    """Mean of parent threads' key-keyed weights (discovery birth).

    Only parents carrying weights contribute; two weightless parents
    yield {} — the discovery thread is born weightless, never with
    an invented vector. The mean is renormalized to sum 1.0; strands
    with zero weight are omitted, matching the birth aggregate.
    """
    present = [w for w in weights_list if w]
    if not present:
        return {}
    keys = sorted({key for w in present for key in w})
    mean = {
        key: sum(w.get(key, 0.0) for w in present) / len(present) for key in keys
    }
    total = sum(mean.values())
    if total <= 0:
        return {}
    return {key: value / total for key, value in mean.items() if value > 0}


def _input_standing_label(thread: NarrativeThread | None, status: str) -> str:
    """One input's standing in plain words, from the store's facts."""
    if status == "nascent":
        return "provisional (nascent, unverdicted)"
    standing = thread.standing_reading_id if thread is not None else None
    if standing:
        return f"established ({status}, standing reading held)"
    return f"established ({status}, no standing reading)"


def _standing_note(
    candidate: DiscoveryCandidate,
    thread_a: NarrativeThread | None,
    thread_b: NarrativeThread | None,
) -> str:
    """The inputs' standing for a proposal's scope note.

    Statuses come from the candidate when discover() recorded
    them, falling back to the fetched thread rows (a hand-built
    candidate carries none). The summary uses the founder's
    plain-words shapes: both provisional / one established, one
    provisional / both established, followed by each input's own
    standing in parentheses.
    """
    status_a = candidate.thread_a_status or (
        thread_a.status if thread_a is not None else ""
    )
    status_b = candidate.thread_b_status or (
        thread_b.status if thread_b is not None else ""
    )
    label_a = _input_standing_label(thread_a, status_a)
    label_b = _input_standing_label(thread_b, status_b)
    nascent_count = sum(1 for s in (status_a, status_b) if s == "nascent")
    if nascent_count == 2:
        summary = "both provisional (nascent, unverdicted)"
    elif nascent_count == 1:
        summary = "one established, one provisional"
    else:
        summary = "both established"
    note = f"inputs: {summary} ({label_a}; {label_b})"
    if candidate.context_reading_ids:
        note += (
            "; current proposed readings held about the inputs "
            f"({', '.join(candidate.context_reading_ids)}) are "
            "interpretations cited as context only, not evidence"
        )
    if candidate.exchange_resolved_refs:
        note += (
            "; exchange-resolved refs (found in the visitor's own "
            "words in the retained exchange behind a cited event): "
            + ", ".join(candidate.exchange_resolved_refs)
        )
    if candidate.exchange_context:
        entries = "; ".join(
            f"{entry.seat_archetype_id} expressed about "
            f"{entry.entity_ref} (message {entry.message_id})"
            for entry in candidate.exchange_context
        )
        note += (
            "; seat expression context (seat_expression, not "
            f"evidence): {entries}"
        )
    return note


def propose(
    store: NarrativeStore,
    user_id: str,
    candidates: list[DiscoveryCandidate],
) -> list[NarrativeThread]:
    """Write discovery candidates as reviewable birth proposals.

    Each proposal is a nascent ``steward_proposal`` thread citing
    the shared evidence. Nothing activates without a user verdict;
    a rejected proposal archives (the review wiring's birth
    verdict), and the coverage dedupe in :func:`discover` keeps a
    rejected discovery from being re-proposed on the same refs.
    """
    threads: list[NarrativeThread] = []
    for candidate in candidates:
        refs = [
            SourceRef(
                kind=kind, ref_id=ref_id, evidence_kind=evidence_kind
            )
            for kind, ref_id, evidence_kind in candidate.evidence_keys
        ]
        title_a = store.get_thread(user_id, candidate.thread_a_id)
        title_b = store.get_thread(user_id, candidate.thread_b_id)
        name_a = title_a.title if title_a else candidate.thread_a_id
        name_b = title_b.title if title_b else candidate.thread_b_id
        thread = store.create_thread(
            user_id,
            origin="steward_proposal",
            title=f"Shared pattern: {name_a} × {name_b}",
            scope=(
                "discovery: threads share "
                + ", ".join(candidate.shared_entity_refs)
                + "; either a shared underlying pattern or "
                "coincidence — provisional until verdict; "
                + _standing_note(candidate, title_a, title_b)
            ),
            evidence_refs=refs,
            strand_weights=_mean_parent_weights(
                [
                    title_a.strand_weights if title_a else None,
                    title_b.strand_weights if title_b else None,
                ]
            ),
        )
        threads.append(thread)
    return threads


@dataclass
class DiscoveryPassResult:
    """What one sweep discovery pass did. Counts and ids only."""

    candidates: int = 0
    pairs_examined: int = 0
    proposed_thread_ids: list[str] = field(default_factory=list)
    #: True when pairs were examined and none passed the gate —
    #: abstention is a complete result and wrote nothing beyond
    #: what ``propose`` was given (nothing).
    abstained: bool = False

    def to_dict(self) -> dict:
        return {
            "candidates": self.candidates,
            "pairs_examined": self.pairs_examined,
            "proposed_thread_ids": list(self.proposed_thread_ids),
            "abstained": self.abstained,
        }


def run_discovery_pass(
    store: NarrativeStore,
    user_id: str,
    *,
    min_score: float = DEFAULT_MIN_SCORE,
    conversation_store=None,
    activity_events=None,
) -> DiscoveryPassResult:
    """One discovery cycle for a user: discover, then propose.

    The sweep's production entry point. Writes only through
    :func:`propose` — nascent ``steward_proposal`` births in the
    review lifecycle, never activations. Re-running the pass is a
    no-op for pairs already proposed: the coverage dedupe in
    :func:`discover` sees the standing proposal thread's evidence
    and does not surface the pair again.
    """
    result = discover(
        store,
        user_id,
        min_score=min_score,
        conversation_store=conversation_store,
        activity_events=activity_events,
    )
    proposed = propose(store, user_id, result.candidates)
    return DiscoveryPassResult(
        candidates=len(result.candidates),
        pairs_examined=result.pairs_examined,
        proposed_thread_ids=[thread.id for thread in proposed],
        abstained=result.abstained,
    )

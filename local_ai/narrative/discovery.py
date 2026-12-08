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

Meaning signals (founder approval in principle, 2026-12-07):
the governing direction's §7 prescribes comparison by three
signals — shared entity refs, shared distinctive tokens, strand
similarity — and discovery historically implemented only refs.
Two of the remaining prescribed signals now feed THIS
assessment, over discovery's own pairing universe only (the
default ``threads=None`` read; an explicitly supplied universe
— correspondence's established set — is assessed exactly as
before, so that outlet's behaviour cannot silently change):

- Token cohesion at thread grain: two threads whose cited
  visitor words (the §2 exchange read's visitor segments behind
  their cited events) share at least derivation's distinctive-
  token bar become candidates. The tokens are IN the cited
  evidence; the proposal cites the Tier E event rows carrying
  them, from both threads.
- Reading-payload overlap: tensions / open questions shared
  across the two threads' CURRENT readings (currency-derived)
  select the pair as recognition-grounded candidacy (§8.2).
  The readings ride as context — named on the candidate, never
  evidence, never scored — and the proposal cites the Tier E
  rows those readings themselves cite.

Association is not corroboration (founder, 2026-12-07):
similarity between derived interpretations is grounds for
examination, not independent evidence of their correctness.
A meaning signal contributes NOTHING to the candidate's score,
rarity, or standing — the score remains the rarity score over
shared entity refs, and a meaning-only candidate scores 0.0.
Support accounting counts DISTINCT cited evidence: citations
of the same record count once, and cited visitor statements
that are near-identical across the pair (the same material
retold — §5.6: repeated accounts are one line) collapse to one,
so shared source lineage never inflates evidential support.
Every other discipline is unchanged: provisional in,
provisional out; dismissal memory consulted on the candidate's
evidence signature; coverage dedupe; the sweep's consent gate;
abstention still writes nothing.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .conversational_context import (
    SeatExpressionContext,
    resolve_thread_exchanges,
    seat_expression_context,
)
from .currency import PLACEMENT_CURRENT, derive_currency
from .derivation import _TOKEN_COHESION_MIN, _tokens, birth_signature_from_keys
from .models import NarrativeThread, ThreadReading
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

#: Candidacy signal names recorded on a candidate's
#: ``candidacy_signals`` — which comparison signals established
#: the pair's candidacy (gate-reaching, not merely present).
SIGNAL_ENTITY_REFS = "entity_refs"
SIGNAL_TOKEN_COHESION = "token_cohesion"
SIGNAL_READING_PAYLOAD_OVERLAP = "reading_payload_overlap"

#: Two cited visitor statements are the same material retold when
#: their distinctive-token sets are this near-identical (Jaccard).
#: Deliberately strict — ordinary topical overlap between
#: different statements must NOT collapse (§5.6 collapses
#: retellings, not resemblances).
_RETELLING_JACCARD = 0.8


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
    #: Which comparison signals ESTABLISHED this pair's candidacy
    #: (gate-reaching): any of ``entity_refs`` (the rarity score
    #: reached ``min_score``), ``token_cohesion`` (the inputs'
    #: cited visitor words share at least the distinctive-token
    #: bar), ``reading_payload_overlap`` (the inputs' current
    #: readings share tensions / open questions). Provenance for
    #: the proposal's scope note. Meaning signals select pairs
    #: for assessment ONLY: they contribute nothing to ``score``,
    #: to rarity, or to standing — association is not
    #: corroboration.
    candidacy_signals: tuple[str, ...] = ()
    #: The shared distinctive tokens when token cohesion fired —
    #: words IN the cited visitor evidence, recorded as
    #: provenance. Never evidence themselves.
    shared_tokens: tuple[str, ...] = ()
    #: Ids of the two inputs' CURRENT readings whose payloads
    #: (tensions / open questions) overlapped, when the payload
    #: signal fired. Tier I material carried as CONTEXT only —
    #: exactly the discipline of ``context_reading_ids``: never
    #: in ``evidence_keys``, never scored. The proposal cites
    #: the Tier E rows those readings cite.
    overlap_reading_ids: tuple[str, ...] = ()
    #: Distinctive tokens shared across the matched payload
    #: strings, when the payload signal fired. Provenance only.
    shared_payload_tokens: tuple[str, ...] = ()
    #: Support accounting over ``evidence_keys`` (§8.2: support
    #: counts underlying evidence once per claim). ``support_cited``
    #: is the number of DISTINCT cited records; ``support_distinct``
    #: is what remains after collapsing cited visitor statements
    #: that are near-identical across the pair — the same material
    #: retold counts once (§5.6), so shared source lineage never
    #: inflates support. ``shared_lineage`` records that such a
    #: cross-input collapse happened.
    support_cited: int = 0
    support_distinct: int = 0
    shared_lineage: bool = False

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


def _thread_visitor_words(
    resolutions: list, rows_by_event: dict[str, object]
) -> tuple[dict[str, object], dict[tuple[str, str], list[str]]]:
    """Visitor words behind one thread's cited events (§2 read).

    Returns ``(token_rows, texts_by_key)``: ``token_rows`` maps a
    distinctive token to the FIRST cited event row whose retained
    exchange carries the token in the visitor's own words;
    ``texts_by_key`` maps a cited row's ``(ref_kind, ref_id)`` to
    its exchange's visitor texts. Segments are deduped by message
    id across resolutions (overlapping exchange windows repeat
    messages; each message's words are attributed once, to the
    first row whose window contains it). Seat segments are never
    scanned — a seat's expression is not the visitor's words.
    """
    token_rows: dict[str, object] = {}
    texts_by_key: dict[tuple[str, str], list[str]] = {}
    seen_messages: set[str] = set()
    for resolution in resolutions:
        row = rows_by_event.get(resolution.event_id)
        if row is None:
            continue
        key = (row.ref_kind, row.ref_id)
        for segment in resolution.visitor_segments:
            if segment.message_id in seen_messages:
                continue
            seen_messages.add(segment.message_id)
            texts_by_key.setdefault(key, []).append(segment.body or "")
            for token in _tokens(segment.body or ""):
                token_rows.setdefault(token, row)
    return token_rows, texts_by_key


def _current_readings(
    store: NarrativeStore, user_id: str, thread: NarrativeThread
) -> list[ThreadReading]:
    """The thread's CURRENT readings, any verdict status.

    Currency is derived exactly as for the proposed-reading
    context (currency.py): organically superseded and stored
    superseded/rejected readings are history and never appear —
    a retired interpretation cannot ground new candidacy.
    """
    readings = store.readings_for(user_id, thread.id)
    if not readings:
        return []
    currency = derive_currency(
        thread, readings, store.changes_for(user_id, thread.id)
    )
    return [
        reading
        for reading in readings
        if currency[reading.id].placement == PLACEMENT_CURRENT
    ]


def _payload_strings(reading: ThreadReading) -> list[str]:
    """A reading's tensions + open questions, as plain strings."""
    payload = reading.reading or {}
    out: list[str] = []
    for key in ("tensions", "open_questions"):
        for item in payload.get(key) or []:
            if isinstance(item, str) and item.strip():
                out.append(item)
    return out


def _normalize_text(text: str) -> str:
    return " ".join((text or "").casefold().split())


def _prepared_payloads(
    readings: list[ThreadReading],
) -> list[tuple[str, list[tuple[str, set[str]]]]]:
    """One thread's current readings as (id, [(normalized, tokens)]).

    Readings with no payload strings are omitted — they cannot
    overlap anything.
    """
    out = []
    for reading in readings:
        strings = [
            (_normalize_text(text), _tokens(text))
            for text in _payload_strings(reading)
        ]
        if strings:
            out.append((reading.id, strings))
    return out


def _payload_overlap(
    prepared_a: list[tuple[str, list[tuple[str, set[str]]]]],
    prepared_b: list[tuple[str, list[tuple[str, set[str]]]]],
) -> tuple[tuple[str, ...], tuple[str, ...]] | None:
    """Reading-payload overlap between two threads' current readings.

    Two payload strings overlap when they are the same text up to
    case/whitespace, or share at least the distinctive-token bar
    (derivation's ``_TOKEN_COHESION_MIN`` — the same bar as every
    other cohesion test in the estate). Returns ``(reading_ids,
    shared_tokens)`` for the readings that matched, or None. The
    overlap is a candidacy signal only: it is computed over
    Tier I payload text and confers no support.
    """
    matched_ids: list[str] = []
    shared_tokens: set[str] = set()
    for id_a, strings_a in prepared_a:
        for id_b, strings_b in prepared_b:
            pair_tokens: set[str] = set()
            matched = False
            for norm_a, tokens_a in strings_a:
                for norm_b, tokens_b in strings_b:
                    if norm_a == norm_b:
                        matched = True
                        pair_tokens |= tokens_a & tokens_b
                    elif len(tokens_a & tokens_b) >= _TOKEN_COHESION_MIN:
                        matched = True
                        pair_tokens |= tokens_a & tokens_b
            if matched:
                for reading_id in (id_a, id_b):
                    if reading_id not in matched_ids:
                        matched_ids.append(reading_id)
                shared_tokens |= pair_tokens
    if not matched_ids:
        return None
    return tuple(matched_ids), tuple(sorted(shared_tokens))


def _support_accounting(
    evidence_keys: tuple[tuple[str, str, str], ...],
    key_sides: dict[tuple[str, str], set[str]],
    texts_by_key: dict[tuple[str, str], list[str]],
) -> tuple[int, int, bool]:
    """Distinct-evidence support over a candidate's citations.

    Returns ``(cited, distinct, shared_lineage)``. ``cited``
    counts distinct cited records — the same record cited through
    two readings or two signals counts ONCE. ``distinct``
    additionally collapses citations whose visitor statements are
    near-identical (token-set Jaccard >= ``_RETELLING_JACCARD``):
    the same material retold is one line of support (§5.6), never
    two. ``shared_lineage`` is True when a collapsed group spans
    BOTH inputs — the pair's material is shared at the source.
    Citations without readable visitor text (non-event rows, or
    no exchange read) are never collapsed: no basis, no discount.
    """
    cited_keys: list[tuple[str, str]] = []
    for kind, ref_id, _ in evidence_keys:
        if (kind, ref_id) not in cited_keys:
            cited_keys.append((kind, ref_id))
    token_sets: dict[tuple[str, str], list[set[str]]] = {}
    for key in cited_keys:
        sets = []
        for text in texts_by_key.get(key, []):
            tokens = _tokens(text)
            if tokens:
                sets.append(tokens)
        token_sets[key] = sets

    parent = list(range(len(cited_keys)))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def near_identical(i: int, j: int) -> bool:
        for tokens_i in token_sets[cited_keys[i]]:
            for tokens_j in token_sets[cited_keys[j]]:
                union = tokens_i | tokens_j
                if union and len(tokens_i & tokens_j) / len(union) >= (
                    _RETELLING_JACCARD
                ):
                    return True
        return False

    for i in range(len(cited_keys)):
        for j in range(i + 1, len(cited_keys)):
            if token_sets[cited_keys[i]] and token_sets[cited_keys[j]]:
                if near_identical(i, j):
                    parent[find(i)] = find(j)
    groups: dict[int, list[int]] = {}
    for i in range(len(cited_keys)):
        groups.setdefault(find(i), []).append(i)
    shared_lineage = False
    for members in groups.values():
        if len(members) < 2:
            continue
        sides: set[str] = set()
        for member in members:
            sides |= key_sides.get(cited_keys[member], set())
        if len(sides) > 1:
            shared_lineage = True
    return len(cited_keys), len(groups), shared_lineage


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

    Meaning signals (founder approval in principle, 2026-12-07)
    are computed ONLY over the default universe (``threads`` not
    supplied): token cohesion over the exchange read's visitor
    words, and reading-payload overlap over the narrative store's
    current readings. A supplied universe is assessed exactly as
    it was before the signals existed — correspondence's width
    and behaviour are preserved by construction, not by flag.
    Token cohesion additionally requires the §2 read (no
    conversation store, no visitor words, no signal — an honest
    absence, like the exchange-ref channel's).
    """
    meaning_signals = threads is None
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
    # Meaning-signal inputs (default universe only). Token maps
    # come from the SAME §2 resolutions the exchange-ref channel
    # just consumed — no second read of the conversation store.
    # Payload inputs are the threads' current readings, read from
    # the narrative store alone.
    token_maps: dict[str, dict[str, object]] = {}
    visitor_texts: dict[str, dict[tuple[str, str], list[str]]] = {}
    current_readings: dict[str, list[ThreadReading]] = {}
    prepared_payloads: dict[str, list] = {}
    if meaning_signals:
        for thread in threads:
            rows_by_event = {
                row.ref_id: row
                for row in store.evidence_for(user_id, thread.id)
                if row.ref_kind == "event"
            }
            token_rows, texts_by_key = _thread_visitor_words(
                exchange_resolutions.get(thread.id, []), rows_by_event
            )
            token_maps[thread.id] = token_rows
            visitor_texts[thread.id] = texts_by_key
            readings = _current_readings(store, user_id, thread)
            current_readings[thread.id] = readings
            prepared_payloads[thread.id] = _prepared_payloads(readings)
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
            score = sum(
                2.0 / ref_thread_count[ref] for ref in shared
            )
            # Meaning signals (default universe only) select pairs
            # for assessment; they never move the score. A pair
            # surfaces when the rarity gate reaches it OR a meaning
            # signal fires — and the assessment discipline below
            # (coverage dedupe, dismissal memory, Tier E citation)
            # is identical for every candidacy source.
            token_shared: tuple[str, ...] = ()
            overlap: tuple[tuple[str, ...], tuple[str, ...]] | None = None
            if meaning_signals:
                token_shared = tuple(
                    sorted(
                        set(token_maps.get(thread_a.id, ()))
                        & set(token_maps.get(thread_b.id, ()))
                    )
                )
                overlap = _payload_overlap(
                    prepared_payloads.get(thread_a.id, []),
                    prepared_payloads.get(thread_b.id, []),
                )
            ref_fired = bool(shared) and score >= min_score
            token_fired = len(token_shared) >= _TOKEN_COHESION_MIN
            payload_fired = overlap is not None
            if not (ref_fired or token_fired or payload_fired):
                continue
            candidacy_signals: list[str] = []
            if ref_fired:
                candidacy_signals.append(SIGNAL_ENTITY_REFS)
            if token_fired:
                candidacy_signals.append(SIGNAL_TOKEN_COHESION)
            if payload_fired:
                candidacy_signals.append(SIGNAL_READING_PAYLOAD_OVERLAP)
            evidence_keys: list[tuple[str, str, str]] = []
            if ref_fired:
                # The established citation, unchanged: one Tier E
                # row per shared ref. Meaning signals that also
                # fired ride as provenance/context on the candidate
                # — they do not widen this citation.
                for ref in shared:
                    rows = ref_maps[thread_a.id].get(ref) or ref_maps[
                        thread_b.id
                    ][ref]
                    row = rows[0]
                    evidence_keys.append(
                        (row.ref_kind, row.ref_id, row.evidence_kind)
                    )
            else:
                # Meaning-signal citation: the Tier E rows that
                # ground the association — for token cohesion, the
                # cited event rows whose visitor words carry the
                # shared tokens (from BOTH inputs); for payload
                # overlap, the rows the overlapping readings
                # themselves cite. The similarity is never the
                # evidence; these rows are.
                seen_keys: set[tuple[str, str, str]] = set()

                def _cite(row) -> None:
                    key = (row.ref_kind, row.ref_id, row.evidence_kind)
                    if key not in seen_keys:
                        seen_keys.add(key)
                        evidence_keys.append(key)

                if token_fired:
                    for token in token_shared:
                        _cite(token_maps[thread_a.id][token])
                        _cite(token_maps[thread_b.id][token])
                if payload_fired:
                    readings_by_id = {
                        reading.id: (thread, reading)
                        for thread in (thread_a, thread_b)
                        for reading in current_readings.get(thread.id, [])
                    }
                    rows_by_id = {
                        thread.id: {
                            row.id: row
                            for row in store.evidence_for(
                                user_id, thread.id
                            )
                        }
                        for thread in (thread_a, thread_b)
                    }
                    for reading_id in overlap[0]:
                        owner, reading = readings_by_id[reading_id]
                        for row_id in reading.evidence_refs or []:
                            row = rows_by_id[owner.id].get(row_id)
                            if row is not None:
                                _cite(row)
                evidence_keys.sort()
            if not evidence_keys:
                # A candidacy with nothing citable at Tier E is
                # not a candidacy: abstain on this pair rather
                # than propose an ungrounded association.
                continue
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
            # never enter evidence_keys and never affect the score.
            # (Payload-overlap candidacy is a separate channel:
            # its readings ride in overlap_reading_ids under the
            # same context-only discipline, and its citation is
            # the Tier E rows those readings cite — a pair still
            # never surfaces on interpretation alone.)
            context_a = _current_proposed_reading_ids(
                store, user_id, thread_a
            )
            context_b = _current_proposed_reading_ids(
                store, user_id, thread_b
            )
            context_reading_ids = (
                context_a + context_b if context_a and context_b else ()
            )
            # Support accounting over the final citation: distinct
            # records, with cross-input retellings of the same
            # material collapsed to one line (§5.6/§8.2). Computed
            # for every candidate; it never feeds the score.
            key_sides: dict[tuple[str, str], set[str]] = {}
            for kind, ref_id, _ in evidence_keys:
                sides: set[str] = set()
                if (kind, ref_id) in key_sets[thread_a.id]:
                    sides.add("a")
                if (kind, ref_id) in key_sets[thread_b.id]:
                    sides.add("b")
                key_sides[(kind, ref_id)] = sides
            texts_by_key: dict[tuple[str, str], list[str]] = {}
            for side_texts in (
                visitor_texts.get(thread_a.id, {}),
                visitor_texts.get(thread_b.id, {}),
            ):
                for key, texts in side_texts.items():
                    texts_by_key.setdefault(key, []).extend(texts)
            support_cited, support_distinct, shared_lineage = (
                _support_accounting(
                    tuple(evidence_keys), key_sides, texts_by_key
                )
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
                    candidacy_signals=tuple(candidacy_signals),
                    shared_tokens=token_shared if token_fired else (),
                    overlap_reading_ids=overlap[0] if overlap else (),
                    shared_payload_tokens=overlap[1] if overlap else (),
                    support_cited=support_cited,
                    support_distinct=support_distinct,
                    shared_lineage=shared_lineage,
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


def _candidacy_note(candidate: DiscoveryCandidate) -> str:
    """The candidacy basis + support accounting for a scope note.

    Empty for a pure entity-ref candidate with no retelling
    collapse — the established scope text is unchanged. When a
    meaning signal established candidacy, the note names it
    honestly: the signal selected the pair for examination; the
    cited Tier E rows are the evidence; the similarity itself is
    not corroboration. When the support accounting collapsed
    retellings, the note says so — shared lineage counted once
    is part of the proposal's record, not a silent adjustment.
    """
    meaning = [
        signal
        for signal in candidate.candidacy_signals
        if signal != SIGNAL_ENTITY_REFS
    ]
    if not meaning and not candidate.shared_lineage:
        return ""
    parts: list[str] = []
    if SIGNAL_TOKEN_COHESION in meaning:
        tokens = ", ".join(candidate.shared_tokens[:8])
        parts.append(
            "candidacy: token cohesion — the inputs' cited visitor "
            f"words share {len(candidate.shared_tokens)} distinctive "
            f"tokens ({tokens}); the tokens selected the pair for "
            "examination and are not themselves evidence"
        )
    if SIGNAL_READING_PAYLOAD_OVERLAP in meaning:
        terms = ", ".join(candidate.shared_payload_tokens[:8])
        parts.append(
            "candidacy: reading-payload overlap — the inputs' "
            "current readings ("
            + ", ".join(candidate.overlap_reading_ids)
            + ") share tensions/open questions"
            + (f" ({terms})" if terms else "")
            + " — a recognition over existing evidence (§8.2): "
            "the readings are context, not evidence, and their "
            "similarity is not corroboration"
        )
    if candidate.support_cited:
        collapsed = candidate.support_cited - candidate.support_distinct
        support = (
            f"support: {candidate.support_distinct} distinct cited "
            f"evidence items ({candidate.support_cited} cited"
        )
        if collapsed:
            support += (
                f"; {collapsed} collapsed as retellings of the same "
                "material — shared lineage counted once"
            )
        parts.append(support + ")")
    return "; " + "; ".join(parts) if parts else ""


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
        refs_clause = (
            ", ".join(candidate.shared_entity_refs)
            if candidate.shared_entity_refs
            else "no entity refs"
        )
        thread = store.create_thread(
            user_id,
            origin="steward_proposal",
            title=f"Shared pattern: {name_a} × {name_b}",
            scope=(
                "discovery: threads share "
                + refs_clause
                + "; either a shared underlying pattern or "
                "coincidence — provisional until verdict; "
                + _standing_note(candidate, title_a, title_b)
                + _candidacy_note(candidate)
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

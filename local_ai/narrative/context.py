"""Prepared steward context for branches (Phase 2, base plan S2).

``narrative_context_for`` is the fast-path read Phase 1 named but did
not build: a store read plus a bounded render. It adds no generation,
no per-request model analysis, and no new foreground work:

- Consent and relevance are re-validated at preparation time through
  Phase 1's ``prepare_context`` — the same dual default-off flags,
  the same deterministic relevance rules, the same fail-closed
  discipline. A preparation that fails any gate returns no content
  at all, not even a thread title.
- Rendering is facts only: thread title, status, scope, and evidence
  count — plus, since Gate B recognition, standing-frame facts: an
  ACCEPTED fitting's lens name and the count of ACCEPTED
  correspondences citing the thread. Proposed frames are never
  rendered. One thread rendered for two branches shows identical
  fact lines; only the registry-derived framing line names the
  receiving branch, so no cross-seat lexicon leaks into another
  seat's context.
- Stage 2 §4a is the sanctioned widening of the facts-only rule,
  inside this same consent-gated preparation (so consent and
  relevance are inherited, never re-decided): (a) an evidence-
  contents segment carries evidence TEXT, but only through
  ``evidence_access`` envelopes — per-row ownership guard first
  (fail-closed), durability determined per row, content only when
  durability is RETRIEVABLE or QUOTED, and speaker/author,
  timestamp, form and durability always rendered alongside the
  content (provenance-preserving). Rows the guard refuses or
  durability cannot resolve degrade to the pre-§4a counts/citations
  behaviour — absence of content, never an error. (b) a prior-
  readings segment carries a CURRENT reading's milestones, cast
  notes and primary scale/progression — explicitly labelled as an
  interpretation with its author and date, never as fact;
  superseded readings (currency-derived) never travel. Both
  segments are read live at assembly time and retained nowhere:
  nothing here copies evidence or reading material into any store,
  which the erasure hooks depend on.
- Standing threads condition a seat as established context: status
  ``active`` or ``dormant``. Nascent threads are proposals awaiting a
  user verdict (Phase 1 review); retired and archived threads are
  finished business. Founder ruling 2026-12-07 ("Autonomy Without
  Administrative Burden", Phase 2 item (ii)): provisional material
  must be usable IN ITS PROVISIONAL REGISTER within granted
  authority — verdicts add standing but are not a prerequisite for
  usable intelligence, and silence must never ripen provisional
  material into established material. The earlier sentence here —
  "Serving an unaccepted proposal as context would let a seat speak
  from state the user never validated" — is superseded by that
  ruling for provisional-register use: a nascent thread may now
  condition a seat, but only under the explicit provisional label
  (:data:`PROVISIONAL_THREAD_LABEL`) at every rendering site, and
  nothing about it may be rendered as established fact. Context
  assembly performs ZERO status transitions: a nascent thread stays
  nascent no matter how often it is served, and no verdict is
  manufactured by use, silence, or time. Dismissed, archived, and
  retired threads never appear.
- The aspiration bridge joins the same block ONLY when the user's
  existing aspiration gates all allow it: the aspiration feature
  flag, the ``aspiration_use_in_guidance`` permission, and the
  profile's own ``use_in_guidance`` toggle. Aspiration lines are
  user-stated profile text only — core aim, edge, obstacles,
  near/long-term aspirations, and the Phase 2 Heart fields (loves,
  sources of meaning, commitments). No inference runs here: no
  derived signal, no calibration, no directive. ``allow_inference``
  is not consulted because context is not a proposal.
- Decline needs no function: a seat that does not use available
  context writes nothing. This module creates no decline rows, no
  flags, and no disagreement records; the only rows a preparation
  writes are Phase 1's relevance-assessment records.

Attended refs: the caller supplies what the branch is currently
attending to. For the chat wiring that is the current user message:
``attended_refs_for_text`` matches the message's tokens against
entity refs already in the store — a deterministic lookup, not
analysis. A ref attends when every matchable token of its id part
appears in the message; refs with no matchable token (e.g. a
two-letter id) never attend via text, only via the explicit
``attended_entity_refs`` parameter.
"""

from __future__ import annotations

import json
import logging
import os
import re
from collections.abc import Callable
from dataclasses import dataclass, field

from .branches import get_branch
from .consent import coordination_allowed
from .coordination import prepare_context
from .currency import derive_currency
from .evidence_access import (
    CarrierRef,
    EvidenceEnvelope,
    OwnershipRefusal,
    determine_durability,
    guard_rows,
)
from .lenses import get_lens
from .store import NarrativeStore

logger = logging.getLogger(__name__)

#: The Weaver's branch id (archetype ``conductor``).
WEAVER_BRANCH_ID = "seat:conductor"

#: The Raven's branch id (archetype ``skeptic``) — the seat whose
#: jurisdiction is evidence, so the evidence-contents segment below
#: renders with prominence (its own heading, before the facts) for
#: this branch. Access is NOT exclusive: every branch this shared
#: preparation serves receives the same segment.
SKEPTIC_BRANCH_ID = "seat:skeptic"

#: Thread statuses that may condition a seat. Nascent threads are
#: unaccepted proposals; resolved threads are finished stories;
#: retired/archived threads are closed. Only active and dormant
#: threads are ongoing stories a seat may encounter.
CONTEXT_THREAD_STATUSES: tuple[str, ...] = ("active", "dormant")

#: Statuses eligible at THIS module's seat-facing context-assembly
#: sites (facts, pencil, champion pencil), per the founder ruling
#: 2026-12-07 recorded in the module docstring: the standing
#: statuses above PLUS ``nascent``, served only in its provisional
#: register (see :data:`PROVISIONAL_THREAD_LABEL`). This wider set
#: is deliberately local to this module: other consumers of
#: :data:`CONTEXT_THREAD_STATUSES` (attributed read, bench foliage,
#: conversation context preparation) keep the standing-only set —
#: their surfaces are not changed by this ruling's PR-2 scope.
SEAT_CONTEXT_THREAD_STATUSES: tuple[str, ...] = (
    "active",
    "dormant",
    "nascent",
)

#: The provisional register's label, rendered verbatim wherever
#: material drawn from a nascent (unverdicted) thread appears in
#: seat-facing text. It names the thread for what it is: a Steward
#: proposal the visitor has not confirmed.
PROVISIONAL_THREAD_LABEL = (
    "PROVISIONAL: Steward proposal the visitor has not confirmed"
)

#: Block-level explanation served alongside any nascent material in
#: the facts layer, so the provisional register is unmistakable.
_PROVISIONAL_REGISTER_LINE = (
    "Provisional material: threads marked "
    + PROVISIONAL_THREAD_LABEL
    + " are unverdicted proposals — use them only in their "
    "provisional register, never as established fact."
)

#: Bounds for one prepared block. The chat path's extra_instructions
#: cap is 8000 chars; the steward block stays far inside it so the
#: seat's own frame can never be silently truncated by context.
MAX_CONTEXT_THREADS = 5
MAX_CONTEXT_CHARS = 2000
_MAX_TITLE_CHARS = 120
_MAX_SCOPE_CHARS = 80
_MAX_ASPIRATION_LINE_CHARS = 200

# Bounds for the Stage 2 §4a segments (evidence contents + prior
# readings), inside the same overall block cap.
MAX_EVIDENCE_THREADS = 3
MAX_EVIDENCE_ITEMS_PER_THREAD = 5
_MAX_EVIDENCE_ITEM_CHARS = 300
MAX_READING_THREADS = 2
_MAX_READING_ITEM_CHARS = 200
_MAX_READING_MILESTONES = 3
_MAX_READING_CAST_NOTES = 3

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _tokens(text: str) -> set[str]:
    return set(_TOKEN_RE.findall((text or "").lower()))


def attended_refs_for_text(known_refs, text: str) -> frozenset[str]:
    """Entity refs the given text attends to, by deterministic lookup.

    ``known_refs`` are "<type>:<id>" identities already in the
    store. A ref attends when every matchable token (length >= 3)
    of its id part appears among the text's tokens. No model, no
    inference, no new knowledge — only refs the store already holds
    can attend, and only through tokens the user actually wrote.
    """
    message_tokens = _tokens(text)
    if not message_tokens:
        return frozenset()
    attended: set[str] = set()
    for ref in known_refs:
        ref = str(ref or "").strip()
        if not ref:
            continue
        id_part = ref.split(":", 1)[-1] if ":" in ref else ref
        id_tokens = {t for t in _tokens(id_part) if len(t) >= 3}
        if not id_tokens:
            continue
        if id_tokens <= message_tokens:
            attended.add(ref)
    return frozenset(attended)


@dataclass(frozen=True)
class PreparedContext:
    """The outcome of one prepared-context read.

    ``block`` is None whenever context is unavailable — no partial
    payload, no leaked title. ``threads`` carries the rendered
    facts (thread id, title, status, scope, evidence count) for
    exactly the threads in the block. ``assessment_ids`` names the
    Phase 1 relevance rows this preparation recorded, so any
    discrepancy flag can reference them.
    """

    available: bool
    reason: str
    block: str | None = None
    threads: tuple[dict, ...] = ()
    aspiration_included: bool = False
    assessment_ids: tuple[str, ...] = field(default_factory=tuple)
    #: Stage 2 §4a: whether the block carries envelope-guarded
    #: evidence contents / labelled prior-reading contents.
    evidence_contents_included: bool = False
    reading_contents_included: bool = False
    #: Material restrictions (bounded C3+C4 carrier): how many
    #: otherwise-eligible threads this preparation withheld because
    #: their material is not eligible for the declared destination.
    #: Zero whenever no destination was declared — the exclusion is
    #: counted, never silent.
    restricted_exclusions: int = 0


def _default_aspiration_reader(user_id: str):
    """The aspiration profile via its home store (lazy import: this
    module must not pull vision-execution storage in at import
    time, mirroring consent.py's leaf discipline)."""
    from local_ai.vision_execution.storage import get_aspiration_profile

    return get_aspiration_profile(user_id)


def _default_aspiration_permission_check(user_id: str) -> bool:
    """The aspiration layer's own permission gate (lazy import)."""
    from local_ai.vision_execution.storage import user_permission_enabled

    return bool(user_permission_enabled(user_id, "aspiration_use_in_guidance"))


def _aspiration_lines(
    user_id: str,
    *,
    aspiration_reader=None,
    aspiration_permission_check=None,
) -> tuple[list[str], bool]:
    """User-stated aspiration lines for the block, or ([], False).

    All three inherited gates must pass: the aspiration feature
    flag, the ``aspiration_use_in_guidance`` permission, and the
    profile's own ``use_in_guidance`` toggle. Any gate failing, any
    read error, or an empty profile yields no lines — aspiration is
    absent, never inferred, when the user has not allowed it in
    guidance. Lines are clipped profile text, never composed prose.
    """
    try:
        from local_ai.aspiration_layer import aspiration_guidance_injection_enabled

        if not aspiration_guidance_injection_enabled():
            return [], False
        permission_check = (
            aspiration_permission_check or _default_aspiration_permission_check
        )
        if not permission_check(user_id):
            return [], False
        reader = aspiration_reader or _default_aspiration_reader
        prof = reader(user_id) or {}
        if not isinstance(prof, dict) or not prof.get("use_in_guidance"):
            return [], False
    except Exception:
        return [], False
    lines: list[str] = []
    for label, key in (
        ("Core aim", "core_aim"),
        ("Active edge", "current_edge"),
        ("Obstacle now", "current_obstacles"),
        ("Near-term aspirations", "near_term_aspirations"),
        ("Long-term aspirations", "long_term_aspirations"),
        ("Loves", "heart_loves"),
        ("Sources of meaning", "heart_meaning"),
        ("Commitments", "heart_commitments"),
    ):
        value = str(prof.get(key) or "").strip()
        if value:
            lines.append(f"- {label}: {value[:_MAX_ASPIRATION_LINE_CHARS]}")
    return lines, bool(lines)


# ---------------------------------------------------------------------------
# Stage 2 §4a segments: evidence contents + prior-reading contents.
#
# Both are read LIVE at assembly time from the narrative store and
# retained nowhere — no envelope, note, or reading text is copied
# into any store by this preparation (the erasure hooks depend on
# carriers reading live and retaining nothing).
# ---------------------------------------------------------------------------

#: Char budgets for the §4a segments, on top of the facts block's own
#: cap: whole items are dropped past the budget, never cut mid-item
#: (the per-item caps above still apply first).
_MAX_EVIDENCE_SEGMENT_CHARS = 2900
_MAX_READING_SEGMENT_CHARS = 1200


def _evidence_envelopes_for_rows(
    user_id: str,
    thread,
    rows: list,
    *,
    event_text_resolver: Callable[[str], "str | None"] | None = None,
) -> list[EvidenceEnvelope]:
    """Envelope-guarded contents for one thread's evidence rows.

    Every row passes ``guard_rows`` first (per-row ownership,
    fail-closed): a ThreadEvidence row carries no user_id of its
    own, so the mapping handed to the guard names the row's owning
    thread's user — rows exist only under their thread, and the
    store's evidence reads are thread-scoped. A refused row
    contributes nothing at all.

    Durability per surviving row (``determine_durability``):
    live_fetch resolves ONLY ``event`` refs, through the fellowship
    activity-log resolver the pencil channel already uses (the one
    ref resolver the narrative layer has); every other ref kind has
    no live resolver here and falls through to the single named
    carrier — the evidence row itself, consulted as
    ``CarrierRef(kind="evidence_note", ref_id=row.id)`` and yielding
    the row's note. Content is kept only when the outcome carries
    it (RETRIEVABLE / QUOTED); UNAVAILABLE rows are dropped, which
    is exactly the pre-§4a counts/citations behaviour.
    """
    mappings: list[dict] = []
    for row in rows:
        mapping = dict(row.to_dict())
        mapping["user_id"] = thread.user_id
        mappings.append(mapping)
    guarded = guard_rows(mappings, user_id)
    notes = {row.id: (row.note or "") for row in rows}
    resolver = event_text_resolver or _resolve_event_evidence_text

    envelopes: list[EvidenceEnvelope] = []
    for row, guarded_row in zip(rows, guarded):
        if isinstance(guarded_row, OwnershipRefusal):
            continue

        def live_fetch(row=row, resolver=resolver) -> str | None:
            if row.ref_kind != "event":
                return None
            try:
                return resolver(row.ref_id)
            except Exception:
                return None

        def carrier_lookup(ref: CarrierRef, notes=notes) -> str | None:
            text = notes.get(ref.ref_id, "").strip()
            return text or None

        outcome = determine_durability(
            source_ids=(row.id,),
            live_fetch=live_fetch,
            carrier_lookup=carrier_lookup,
            carrier_ref=CarrierRef(kind="evidence_note", ref_id=row.id),
        )
        if outcome.content is None:
            continue
        envelopes.append(
            EvidenceEnvelope(
                source_system=f"narrative:{row.ref_kind}",
                source_ids=outcome.source_ids,
                speaker_or_author=(
                    "user"
                    if row.evidence_kind == "quote"
                    else f"{row.ref_kind} record"
                ),
                timestamp=row.created_at or "",
                form=(
                    "verbatim"
                    if outcome.durability == "RETRIEVABLE"
                    else "quoted"
                ),
                durability=outcome.durability,
                content=outcome.content,
                stored_type_text=None,
                about_target=row.entity_ref or thread.id,
            )
        )
        if len(envelopes) >= MAX_EVIDENCE_ITEMS_PER_THREAD:
            break
    return envelopes


def _reading_contents_for_thread(
    store: NarrativeStore, user_id: str, thread
) -> dict | None:
    """One thread's CURRENT reading contents (§4a), or None.

    Beyond the pencil channel's tensions/open questions, this
    carries milestones, cast notes, and primary scale/progression
    from the latest currency-CURRENT reading. Currency is derived
    fresh (``derive_currency``): superseded readings are history
    and never travel. Every block is labelled an interpretation
    with its author and date at render time — this segment never
    presents reading material as fact.
    """
    readings = store.readings_for(user_id, thread.id)
    if not readings:
        return None
    currency = derive_currency(
        thread, readings, store.changes_for(user_id, thread.id)
    )
    current = [r for r in readings if currency[r.id].placement == "current"]
    if not current:
        return None
    reading = current[-1]
    data = reading.reading or {}
    milestones = [
        str(m).strip()[:_MAX_READING_ITEM_CHARS]
        for m in (data.get("milestones") or [])
        if str(m).strip()
    ][:_MAX_READING_MILESTONES]
    cast_notes_raw = data.get("cast_notes") or {}
    cast_notes = [
        f"{seat}: {str(note).strip()}"[:_MAX_READING_ITEM_CHARS]
        for seat, note in sorted(cast_notes_raw.items())
        if str(note).strip()
    ][:_MAX_READING_CAST_NOTES]
    progression_text = None
    progression = reading.progression
    if progression is not None and progression.state == "positioned":
        progression_text = (
            f"{progression.lens_id} — phase {progression.phase}"
        )
    if (
        not milestones
        and not cast_notes
        and not reading.primary_scale
        and not progression_text
    ):
        return None
    return {
        "thread_id": thread.id,
        "title": (thread.title or "")[:_MAX_TITLE_CHARS],
        "status": thread.status,
        "author": reading.author,
        "date": (reading.created_at or "")[:10],
        "milestones": milestones,
        "cast_notes": cast_notes,
        "primary_scale": reading.primary_scale,
        "progression": progression_text,
    }


def _evidence_segment_lines(evidence_segments: list) -> list[str]:
    """Render evidence contents with provenance + durability.

    Speaker/author, source, timestamp, form and durability ride
    alongside every item — content never travels bare."""
    lines = [
        "Evidence contents — original evidence, carried with its "
        "provenance. Treat each item according to its form and "
        "durability: verbatim/retrievable is the source's own text; "
        "quoted survives only as a quote in its named carrier."
    ]
    used = len(lines[0])
    for segment in evidence_segments:
        # Segments are (title, envelopes) or, for material drawn
        # from a nascent thread, (title, envelopes, True): the
        # provisional flag puts the item under the provisional
        # label — the evidence is the source's own text, but the
        # thread carrying it is an unverdicted proposal.
        if len(segment) == 3:
            title, envelopes, provisional = segment
        else:
            title, envelopes = segment
            provisional = False
        if provisional:
            title = f"{title} — {PROVISIONAL_THREAD_LABEL}"
        for envelope in envelopes:
            content = " ".join((envelope.content or "").split())[
                :_MAX_EVIDENCE_ITEM_CHARS
            ]
            line = (
                f'- [{title}] "{content}" — speaker/author: '
                f"{envelope.speaker_or_author} · source: "
                f"{envelope.source_system} "
                f"{' '.join(envelope.source_ids)} · at "
                f"{envelope.timestamp or 'unknown time'} · form: "
                f"{envelope.form} · durability: {envelope.durability}"
            )
            if used + len(line) > _MAX_EVIDENCE_SEGMENT_CHARS:
                return lines
            lines.append(line)
            used += len(line)
    return lines


def _reading_segment_lines(reading_segments: list[dict]) -> list[str]:
    """Render prior-reading contents, labelled as interpretations."""
    lines = ["Prior readings — interpretations, not facts:"]
    used = len(lines[0])
    for segment in reading_segments:
        thread_label = segment["title"]
        if segment.get("status") == "nascent":
            # A reading on a nascent thread travels only under the
            # provisional label, on top of its interpretation label.
            thread_label = f"{thread_label} — {PROVISIONAL_THREAD_LABEL}"
        header = (
            f"Interpretation — reading by {segment['author']}, "
            f"{segment['date'] or 'undated'} (thread: "
            f"{thread_label}):"
        )
        items: list[str] = []
        for milestone in segment["milestones"]:
            items.append(f"- milestone: {milestone}")
        for note in segment["cast_notes"]:
            items.append(f"- cast note: {note}")
        if segment["primary_scale"]:
            items.append(f"- primary scale: {segment['primary_scale']}")
        if segment["progression"]:
            items.append(f"- progression: {segment['progression']}")
        block_lines = [header, *items]
        if used + sum(len(line) for line in block_lines) > (
            _MAX_READING_SEGMENT_CHARS
        ):
            break
        lines.extend(block_lines)
        used += sum(len(line) for line in block_lines)
    return lines


def _render_block(
    branch_display_name: str,
    thread_facts: list[dict],
    hidden_count: int,
    aspiration_lines: list[str],
    *,
    evidence_segments: list | None = None,
    reading_segments: list[dict] | None = None,
    prominent_evidence: bool = False,
) -> str:
    """Bounded facts-only render. Identical fact lines for every
    branch; only the framing line names the receiving branch."""
    lines = [
        "Steward context — ongoing threads relevant to this "
        "conversation. Facts only; interpret them in your own voice, "
        "or set them aside if they don't fit.",
        f"Prepared for {branch_display_name}.",
    ]
    evidence_lines = (
        _evidence_segment_lines(evidence_segments) if evidence_segments else []
    )
    reading_lines = (
        _reading_segment_lines(reading_segments) if reading_segments else []
    )
    if any(fact["status"] == "nascent" for fact in thread_facts):
        # The provisional register, stated once for the block and
        # again on every nascent thread's own line below.
        lines.append(_PROVISIONAL_REGISTER_LINE)
    if prominent_evidence:
        # Prominence by jurisdiction: for the skeptic (evidence is
        # its jurisdiction) the evidence-contents segment leads,
        # under its own heading, before the facts summary. The
        # segment's contents are identical for every branch —
        # access is shared, only placement differs.
        lines.extend(evidence_lines)
    for fact in thread_facts:
        provisional = fact["status"] == "nascent"
        if provisional:
            line = (
                f"- {fact['title']} [nascent — "
                f"{PROVISIONAL_THREAD_LABEL}]"
            )
        else:
            line = f"- {fact['title']} [{fact['status']}]"
        if fact["scope"]:
            line += f" (scope: {fact['scope']})"
        line += f" — {fact['evidence_count']} evidence ref(s)"
        if provisional:
            # Nothing about a nascent thread is rendered as
            # established: accepted-frame facts (an accepted
            # fitting, accepted correspondences) are standing
            # material and are not attached to a provisional line.
            lines.append(line)
            continue
        if fact.get("fitting_name"):
            # Standing frame (Gate B recognition): an ACCEPTED
            # fitting is a fact about the record, rendered like the
            # other facts. Proposed frames are never rendered.
            line += f" — fitting: {fact['fitting_name']} (accepted)"
        if fact.get("correspondence_count"):
            line += (
                f" — {fact['correspondence_count']} accepted "
                "correspondence(s)"
            )
        lines.append(line)
    if hidden_count > 0:
        lines.append(f"+{hidden_count} more relevant thread(s) not shown.")
    if not prominent_evidence:
        lines.extend(evidence_lines)
    lines.extend(reading_lines)
    if aspiration_lines:
        lines.append(
            "Your stated aspirations (shown only where you have "
            "allowed them in guidance):"
        )
        lines.extend(aspiration_lines)
    block = "\n".join(lines)
    # The facts block keeps its own cap; the §4a segments carry
    # their own budgets, so the combined cap grows by exactly those
    # budgets and no more.
    cap = MAX_CONTEXT_CHARS
    if evidence_lines:
        cap += _MAX_EVIDENCE_SEGMENT_CHARS
    if reading_lines:
        cap += _MAX_READING_SEGMENT_CHARS
    if len(block) > cap:
        block = block[:cap].rstrip() + "\n[…truncated]"
    return block


def narrative_context_for(
    store: NarrativeStore,
    user_id: str,
    branch_id: str,
    *,
    attended_text: str = "",
    attended_entity_refs: tuple[str, ...] | list[str] = (),
    attended_thread_ids: tuple[str, ...] | list[str] = (),
    connection=None,
    aspiration_reader=None,
    aspiration_permission_check=None,
    max_threads: int = MAX_CONTEXT_THREADS,
    evidence_text_resolver: Callable[[str], "str | None"] | None = None,
    destination: str | None = None,
) -> PreparedContext:
    """Prepare bounded steward context for one branch, or refuse it.

    Raises ``ValueError`` for an unknown branch id (a registry
    configuration error). Every other failure returns
    ``available=False`` with a reason code and ``block=None``.

    The consent pre-check is an early exit only: every thread
    preparation below re-validates both flags and relevance fresh
    through ``prepare_context``, so revoked consent or stale
    relevance closes availability even if the pre-check passed.

    ``destination`` declares the class of the call this context is
    being composed for (material restrictions, bounded C3+C4
    carrier): ``"external"`` composes only material affirmatively
    cleared for external inference — a thread whose material
    carries ``local_only``/``no_external``, or whose restriction
    provenance is unknown or partial (silence is not clearance),
    is withheld and counted in ``restricted_exclusions``.
    ``"local"`` and None (undeclared — every pre-carrier caller)
    compose exactly as before: ordinary internal use is
    undisturbed by material restrictions, and the ensuing call's
    own execution-policy funnel remains the locality gate.
    """
    contract = get_branch(branch_id)
    if contract is None:
        raise ValueError(f"unknown branch: {branch_id!r}")
    if "coordination" not in contract.capabilities:
        return PreparedContext(
            available=False, reason="branch_not_coordination_contracted"
        )
    if not coordination_allowed(user_id, connection=connection):
        # No coordination work at all when consent is closed: no
        # assessment rows, no relevance computation, no content.
        return PreparedContext(available=False, reason="consent_closed")

    # Seat-facing context assembly (founder ruling 2026-12-07,
    # PR-2): standing threads plus nascent threads in their
    # provisional register. Dismissed/archived/retired (and every
    # other non-eligible status) never appear. This read performs
    # no status transition — serving a nascent thread leaves it
    # nascent.
    standing = [
        t
        for t in store.threads_for(user_id, limit=None)
        if t.status in SEAT_CONTEXT_THREAD_STATUSES
    ]
    if not standing:
        return PreparedContext(available=False, reason="no_standing_threads")

    # Destination eligibility (material restrictions, bounded
    # C3+C4 carrier): when the caller declares an external
    # destination, compose context only from material the
    # destination is eligible to receive — per-thread, at the
    # source granularity the store carries. Withheld threads are
    # counted on the result, never silently dropped; when every
    # standing thread is withheld, availability closes with its
    # own reason rather than masquerading as irrelevance.
    restricted_exclusions = 0
    if destination is not None:
        if destination not in ("local", "external"):
            raise ValueError(f"unknown context destination: {destination!r}")
        if destination == "external":
            eligible = []
            for thread in standing:
                state = store.thread_restriction_state(user_id, thread.id)
                if state.affirmatively_cleared_for_external:
                    eligible.append(thread)
                else:
                    restricted_exclusions += 1
            standing = eligible
            if not standing:
                return PreparedContext(
                    available=False,
                    reason="material_restricted_for_destination",
                    restricted_exclusions=restricted_exclusions,
                )

    # One evidence read per thread: the refs are the candidate
    # entity refs and the lookup pool for attended-text matching.
    evidence_by_thread: dict[str, list] = {}
    known_refs: set[str] = set()
    for thread in standing:
        rows = store.evidence_for(user_id, thread.id)
        evidence_by_thread[thread.id] = rows
        for row in rows:
            if row.entity_ref:
                known_refs.add(row.entity_ref)
    attended = set(str(r) for r in attended_entity_refs)
    attended |= attended_refs_for_text(known_refs, attended_text)

    # Standing frames, read once per preparation: accepted
    # fittings (by thread) and accepted correspondences (counted
    # per cited thread). Only ACCEPTED frames are facts; proposed
    # or rejected frames never reach a seat's context.
    accepted_correspondences = store.correspondences_for(
        user_id, status="user_accepted"
    )
    correspondence_counts: dict[str, int] = {}
    for corr in accepted_correspondences:
        for cited_thread in corr.thread_ids or []:
            correspondence_counts[cited_thread] = (
                correspondence_counts.get(cited_thread, 0) + 1
            )

    available_facts: list[dict] = []
    assessment_ids: list[str] = []
    for thread in standing:
        thread_refs = [
            row.entity_ref for row in evidence_by_thread[thread.id] if row.entity_ref
        ]
        candidate_text = " ".join(
            part for part in (thread.title, thread.scope) if part
        )
        outcome = prepare_context(
            store,
            user_id,
            branch_id,
            thread_id=thread.id,
            candidate_text=candidate_text,
            candidate_entity_refs=thread_refs,
            candidate_strand_weights=thread.strand_weights,
            attended_entity_refs=sorted(attended),
            attended_thread_ids=attended_thread_ids,
            connection=connection,
        )
        if outcome.assessment is not None:
            assessment_ids.append(outcome.assessment.id)
        if not outcome.available or outcome.context is None:
            continue
        fitting_name = None
        accepted_fittings = store.fittings_for(
            user_id, thread.id, status="accepted"
        )
        if accepted_fittings:
            lens = get_lens(accepted_fittings[0].lens_id)
            fitting_name = (
                lens.name if lens is not None else accepted_fittings[0].lens_id
            )
        available_facts.append(
            {
                "thread_id": thread.id,
                "title": (thread.title or "")[:_MAX_TITLE_CHARS],
                "status": thread.status,
                "scope": (thread.scope or "")[:_MAX_SCOPE_CHARS],
                "evidence_count": len(evidence_by_thread[thread.id]),
                "fitting_name": fitting_name,
                "correspondence_count": correspondence_counts.get(
                    thread.id, 0
                ),
            }
        )
    if not available_facts:
        return PreparedContext(
            available=False,
            reason="no_relevant_threads",
            assessment_ids=tuple(assessment_ids),
            restricted_exclusions=restricted_exclusions,
        )

    shown = available_facts[:max_threads]
    hidden = len(available_facts) - len(shown)

    # Stage 2 §4a segments, built only from threads that already
    # passed every gate above (consent + relevance re-validated per
    # thread through prepare_context), read live at assembly and
    # retained nowhere. Any failure degrades that thread's segment
    # to the pre-§4a counts/citations behaviour — never an error.
    threads_by_id = {t.id: t for t in standing}
    evidence_segments: list = []
    for fact in shown[:MAX_EVIDENCE_THREADS]:
        thread = threads_by_id[fact["thread_id"]]
        try:
            envelopes = _evidence_envelopes_for_rows(
                user_id,
                thread,
                evidence_by_thread[thread.id],
                event_text_resolver=evidence_text_resolver,
            )
        except Exception:
            envelopes = []
        if envelopes:
            evidence_segments.append(
                (fact["title"], envelopes, fact["status"] == "nascent")
            )
    reading_segments: list[dict] = []
    for fact in shown[:MAX_READING_THREADS]:
        thread = threads_by_id[fact["thread_id"]]
        try:
            segment = _reading_contents_for_thread(store, user_id, thread)
        except Exception:
            segment = None
        if segment is not None:
            reading_segments.append(segment)

    aspiration_lines, aspiration_included = _aspiration_lines(
        user_id,
        aspiration_reader=aspiration_reader,
        aspiration_permission_check=aspiration_permission_check,
    )
    block = _render_block(
        contract.display_name,
        shown,
        hidden,
        aspiration_lines,
        evidence_segments=evidence_segments,
        reading_segments=reading_segments,
        prominent_evidence=(branch_id == SKEPTIC_BRANCH_ID),
    )
    return PreparedContext(
        available=True,
        reason="available",
        block=block,
        threads=tuple(shown),
        aspiration_included=aspiration_included,
        assessment_ids=tuple(assessment_ids),
        evidence_contents_included=bool(evidence_segments),
        reading_contents_included=bool(reading_segments),
        restricted_exclusions=restricted_exclusions,
    )


def weaver_context_provider(
    store: NarrativeStore | None = None,
    *,
    connection=None,
    aspiration_reader=None,
    aspiration_permission_check=None,
    with_selection: bool = False,
) -> object:
    """A chat-path provider returning the Weaver's prepared block.

    The returned callable takes ``(user_id, message, history)`` and
    returns the context block string, or None when nothing is
    available. It never raises: any failure degrades to no context,
    so a steward outage can never break a turn. The store is built
    lazily on first use when not supplied (the production path);
    tests pass an explicit store. History is accepted for call-site
    symmetry but deliberately unused — relevance is to this turn's
    message, so stale turns cannot pull stale threads into view.

    With ``with_selection=True`` the callable instead returns the
    full :class:`PreparedContext`, so a caller that records
    provenance (the conversation service's generation manifest,
    plan Q4.1) can name the threads the block was prepared from.
    The block text is identical either way; the default preserves
    the string contract every existing caller relies on.
    """

    state: dict[str, NarrativeStore | None] = {"store": store}

    def provider(user_id: str, message: str, history=None):
        try:
            if state["store"] is None:
                state["store"] = NarrativeStore()
            prepared = narrative_context_for(
                state["store"],
                user_id,
                WEAVER_BRANCH_ID,
                attended_text=message or "",
                connection=connection,
                aspiration_reader=aspiration_reader,
                aspiration_permission_check=aspiration_permission_check,
            )
            return prepared if with_selection else prepared.block
        except Exception:
            return None

    return provider


# ---------------------------------------------------------------------------
# Pencil-standing observations (founder ruling, 2026-11-21 — scoping
# Addendum 23). Readings are still never rendered as FACTS in the
# layer above; since the 2026-12-07 ruling (PR-2) that layer serves
# nascent threads in their provisional register alongside standing
# material. This section is a separate, narrower channel with its
# own standing:
#
# - A pencil observation is a PROPOSED reading's pattern language
#   (tensions, open questions) on a standing (active/dormant) thread
#   — or, in its provisional register, on a nascent thread —
#   served to the Jynx branch as material for its imagination. It is
#   marked uncertain in the block itself, carries no reading id and no
#   evidence ref — nothing in it is citable — and asserts nothing as
#   established about the visitor.
# - Every gate from the facts layer applies unchanged: the branch must
#   be coordination-contracted, BOTH consent flags must be open, and
#   relevance is re-validated per thread through ``prepare_context``
#   at preparation time. One additional gate is this channel's own:
#   the ``ZENAF_STEWARD_PENCIL`` master switch, default ON since
#   the 2026-12-07 reconciliation (the consent flags above remain
#   the operative control).
# - Nascent threads contribute in their provisional register
#   (founder ruling 2026-12-07, PR-2 — see the module docstring):
#   a thread the user has not accepted as born may travel here,
#   labelled on its own line as a Steward proposal the visitor has
#   not confirmed, on top of this channel's existing pencil
#   (uncertain, not-facts) framing. Serving it changes no status:
#   the thread stays nascent, the reading stays proposed.
# ---------------------------------------------------------------------------

#: The Jynx's branch id (archetype ``maverick``).
PENCIL_BRANCH_ID = "seat:maverick"

#: The champion's branch id (archetype ``champion``) — V3 (Valen
#: vertical slice, governing I3 bounded to champion): pencil carriage
#: for the encountering seat. The champion's carriage is separately
#: flagged (``ZENAF_PENCIL_CHAMPION``, see
#: :func:`pencil_champion_enabled`) and independently toggled from
#: every other slice switch; the toggle gates RENDERING only — never
#: capture (V1), never any relevance determination.
CHAMPION_BRANCH_ID = "seat:champion"

#: The archetype id whose encounter arcs V3 prepares.
CHAMPION_ARCHETYPE_ID = "champion"

#: Bounds for one pencil block, mirroring the facts layer's discipline.
MAX_PENCIL_THREADS = 5
MAX_PENCIL_CHARS = 2000
_MAX_PENCIL_ITEM_CHARS = 160
_MAX_PENCIL_TENSIONS = 3
_MAX_PENCIL_QUESTIONS = 2

_PENCIL_HEADER = (
    "Steward observations — pencil standing. These are the system's "
    "uncertain readings of patterns across this person's history, "
    "offered as material for your imagination. They are not facts "
    "and not evidence: do not cite them, do not present them as "
    "established, and do not announce where they came from. Let them "
    "inform what you notice, or set them aside."
)


def pencil_context_enabled() -> bool:
    """Master switch for pencil-standing serving (default ON).

    Same switch idiom as ``recognition_enabled``: an explicit env
    value wins. The switch shipped dark and was flipped on by
    founder direction (2026-11-21, "Merge and flip the switches");
    the deployment-configuration reconciliation (2026-12-07)
    classifies pencil serving as established functionality, so the
    default is now ON. Flipping the default cannot serve pencil
    material to a non-consenting visitor: the material exists only
    through consent-gated derivation, and every serving path in
    this module re-checks ``coordination_allowed`` (both steward
    consent flags, fail-closed) fresh before serving — the consent
    gate, not this switch, is the operative control (the
    ``ZENAF_TALK_SUBJECT_CARRIAGE`` precedent).
    """
    raw = os.environ.get("ZENAF_STEWARD_PENCIL")
    if raw is None:
        return True
    return raw.strip().lower() in ("1", "true", "yes", "on")


def pencil_champion_enabled() -> bool:
    """Carriage toggle for the encountering seat (champion) — V3.

    ``ZENAF_PENCIL_CHAMPION``, read per call, in the same idiom as
    :func:`pencil_context_enabled`. Shipped dark, enabled on staging
    by founder directive (2026-11-25), and classified established
    functionality by the 2026-12-07 reconciliation: default ON, an
    explicit env value still wins. Independent of the pencil master
    switch (both must be on for champion carriage to render) and of
    every other slice toggle: this flag's state influences no other
    code path — in particular not the obligation block's rendering
    and not any relevance determination. It gates rendering only:
    V1 capture writes whether or not it is set. Carriage itself
    rides the consent-checked serving paths of this module, so the
    default cannot bypass visitor consent.
    """
    raw = os.environ.get("ZENAF_PENCIL_CHAMPION")
    if raw is None:
        return True
    return raw.strip().lower() in ("1", "true", "yes", "on")


#: Resolves one fellowship event id to its verbatim evidence text
#: (the visitor's own words), or None when unresolvable. Injectable
#: so tests never touch the activity log.
EventTextResolver = Callable[[str], "str | None"]


def _resolve_event_evidence_text(event_id: str) -> str | None:
    """Default :data:`EventTextResolver`: the activity log scan, in
    the shape of ``noting.resolve_turn_event_id`` — a fellowship
    event's log detail carries its verbatim ``evidence`` text.
    Fail-closed: any failure or non-match returns None and the
    objection slot simply stays empty."""
    if not event_id:
        return None
    try:
        from local_ai import activity as _activity

        events = _activity.get_recent_activity(limit=100_000)
    except Exception:
        logger.exception("pencil: activity log scan failed")
        return None
    for event in events:
        if getattr(event, "id", "") != event_id:
            continue
        if getattr(event, "source", "") != "fellowship":
            return None
        try:
            detail = json.loads(getattr(event, "detail", "") or "{}")
        except (json.JSONDecodeError, TypeError):
            return None
        text = detail.get("evidence")
        return text if isinstance(text, str) and text.strip() else None
    return None


def _render_pencil_block(
    branch_display_name: str,
    items: list[dict],
    hidden_count: int,
) -> str:
    """Bounded pencil render. Pattern language only — tensions and
    open questions from proposed readings. No ids, no refs, no
    evidence text, no milestones (what has happened is fact-class;
    what is tense and unresolved is the observation).

    V3 adds the governing §9 rendering contract's two field classes,
    inside the same caps and the same header: ONE verbatim objection
    quote (the visitor's own words, attributed to the visitor — the
    single sanctioned exception to "no evidence text", because a
    quoted objection remains the visitor's expression where a
    paraphrase would become the system's interpretation) and the
    seat's own recognition in its own words, quoted to itself. Both
    ride the same per-item character discipline; neither has an
    action surface. Positions are never carried as labelled stances:
    they travel only transformed, as the tensions / open questions
    above."""
    lines = [_PENCIL_HEADER, f"Prepared for {branch_display_name}."]
    for item in items:
        parts = []
        if item["tensions"]:
            parts.append("tension: " + " / ".join(item["tensions"]))
        if item["open_questions"]:
            parts.append("open: " + " / ".join(item["open_questions"]))
        if item.get("recognition"):
            parts.append(f'own recognition, in its own words: "{item["recognition"]}"')
        if item.get("objection_quote"):
            parts.append(f'visitor objection, verbatim: "{item["objection_quote"]}"')
        if item.get("status") == "nascent":
            # Provisional register (founder ruling 2026-12-07):
            # material from an unverdicted thread carries the
            # provisional label on its own line, in addition to
            # this block's pencil-standing header.
            lines.append(
                f"- {item['title']} [{PROVISIONAL_THREAD_LABEL}] — "
                + " · ".join(parts)
            )
        else:
            lines.append(f"- {item['title']} — " + " · ".join(parts))
    if hidden_count > 0:
        lines.append(f"+{hidden_count} more observation(s) not shown.")
    block = "\n".join(lines)
    if len(block) > MAX_PENCIL_CHARS:
        block = block[:MAX_PENCIL_CHARS].rstrip() + "\n[…truncated]"
    return block


def _pencil_item_for_thread(
    store: NarrativeStore,
    user_id: str,
    thread,
    *,
    evidence_text_resolver: EventTextResolver | None = None,
) -> dict | None:
    """One thread's pencil item, or None when it carries nothing.

    The whitelist, exactly: tensions (≤3) and open questions (≤2)
    from the latest CURRENT proposed reading — plus V3's two §9
    field classes:

    - **the seat's own recognition in its own words**: the
      ``recognition`` statement of the latest current proposed
      reading AUTHORED BY A SEAT (V1's seat-authored readings; the
      store admits only seat ids and ``steward``/``user`` as reading
      authors, so a non-steward, non-user author is a seat). The
      lineage retains the full sequence; only the latest current
      recognition travels.
    - **one verbatim objection quote**: sourced from the CURRENT
      recognition reading's evidence ONLY — a held objection note
      (V1) on this thread whose cited evidence ref is among that
      reading's own evidence rows, resolved to the visitor's
      verbatim words. An objection evidenced anywhere else on the
      thread does NOT qualify: widening the slot's sourcing to
      thread evidence generally is an open founder decision and is
      deliberately not implemented here.

    Nothing else in a reading's payload travels — due items,
    decisions, next steps, milestones and every other key stay
    retained-only, per §9."""
    proposed = store.readings_for(user_id, thread.id, status="proposed")
    if not proposed:
        return None
    # Phase 1A (organic currency): a reading retired by a
    # successor through change lineage keeps stored status
    # "proposed" but is history, not current material — it must
    # never be served as the thread's living observation. The
    # latest CURRENT proposed reading carries the pencil.
    currency = derive_currency(
        thread, proposed, store.changes_for(user_id, thread.id)
    )
    current = [r for r in proposed if currency[r.id].placement == "current"]
    if not current:
        return None
    reading = (current[-1].reading or {})
    tensions = [
        str(t).strip()[:_MAX_PENCIL_ITEM_CHARS]
        for t in (reading.get("tensions") or [])
        if str(t).strip()
    ][:_MAX_PENCIL_TENSIONS]
    questions = [
        str(q).strip()[:_MAX_PENCIL_ITEM_CHARS]
        for q in (reading.get("open_questions") or [])
        if str(q).strip()
    ][:_MAX_PENCIL_QUESTIONS]

    recognition = None
    recognition_reading = None
    for candidate in reversed(current):
        if candidate.author in ("steward", "user", ""):
            continue
        statement = str((candidate.reading or {}).get("recognition") or "").strip()
        if statement:
            recognition = statement[:_MAX_PENCIL_ITEM_CHARS]
            recognition_reading = candidate
            break

    objection_quote = None
    if recognition_reading is not None:
        rows_by_id = {
            row.id: row for row in store.evidence_for(user_id, thread.id)
        }
        reading_refs = {
            (rows_by_id[row_id].ref_kind, rows_by_id[row_id].ref_id)
            for row_id in (recognition_reading.evidence_refs or [])
            if row_id in rows_by_id
        }
        if reading_refs:
            resolver = evidence_text_resolver or _resolve_event_evidence_text
            # Held AND kept objections (founder ruling
            # 2026-12-07): a kept objection stays eligible for
            # expression — as an objection, verbatim, never as
            # its conclusion — while a dismissed objection is
            # withdrawn (it is in neither status, so it never
            # reaches this list).
            objections = [
                note
                for note in store.held_notes_for(
                    user_id, thread.id, statuses=("held", "kept")
                )
                if note.get("kind") == "objection"
                and (
                    note.get("evidence_ref_kind"),
                    note.get("evidence_ref_id"),
                )
                in reading_refs
            ]
            if objections:
                note = objections[-1]
                if note.get("evidence_ref_kind") == "event":
                    text = resolver(str(note.get("evidence_ref_id") or ""))
                    if text and str(text).strip():
                        objection_quote = str(text).strip()[
                            :_MAX_PENCIL_ITEM_CHARS
                        ]

    if not tensions and not questions and not recognition and not objection_quote:
        return None
    return {
        "thread_id": thread.id,
        # The selected reading's id rides the prepared
        # context's thread facts (never the rendered block:
        # pencil material carries no citable ids) so the
        # generation manifest can record WHICH reading the
        # turn's material came from (plan Q4.1 source ids).
        "reading_id": current[-1].id,
        "status": thread.status,
        "title": (thread.title or "")[:_MAX_TITLE_CHARS],
        "tensions": tensions,
        "open_questions": questions,
        "recognition": recognition,
        "objection_quote": objection_quote,
    }


def _collect_pencil_items(
    store: NarrativeStore,
    user_id: str,
    branch_id: str,
    threads: list,
    *,
    attended_text: str = "",
    attended_entity_refs: tuple[str, ...] | list[str] = (),
    attended_thread_ids: tuple[str, ...] | list[str] = (),
    connection=None,
    evidence_text_resolver: EventTextResolver | None = None,
) -> tuple[list[dict], list[str]]:
    """Per-thread preparation for the pencil channel: every thread
    re-validated fresh through ``prepare_context`` (dual consent
    flags re-read per thread, relevance recomputed, assessment
    recorded), fail-closed per thread — a thread that fails any
    gate contributes nothing, not even its title."""
    evidence_by_thread: dict[str, list] = {}
    known_refs: set[str] = set()
    for thread in threads:
        rows = store.evidence_for(user_id, thread.id)
        evidence_by_thread[thread.id] = rows
        for row in rows:
            if row.entity_ref:
                known_refs.add(row.entity_ref)
    attended = set(str(r) for r in attended_entity_refs)
    attended |= attended_refs_for_text(known_refs, attended_text)

    items: list[dict] = []
    assessment_ids: list[str] = []
    for thread in threads:
        thread_refs = [
            row.entity_ref for row in evidence_by_thread[thread.id] if row.entity_ref
        ]
        candidate_text = " ".join(
            part for part in (thread.title, thread.scope) if part
        )
        outcome = prepare_context(
            store,
            user_id,
            branch_id,
            thread_id=thread.id,
            candidate_text=candidate_text,
            candidate_entity_refs=thread_refs,
            candidate_strand_weights=thread.strand_weights,
            attended_entity_refs=sorted(attended),
            attended_thread_ids=attended_thread_ids,
            connection=connection,
        )
        if outcome.assessment is not None:
            assessment_ids.append(outcome.assessment.id)
        if not outcome.available:
            continue
        item = _pencil_item_for_thread(
            store, user_id, thread, evidence_text_resolver=evidence_text_resolver
        )
        if item is not None:
            items.append(item)
    return items, assessment_ids


def pencil_context_for(
    store: NarrativeStore,
    user_id: str,
    branch_id: str = PENCIL_BRANCH_ID,
    *,
    attended_text: str = "",
    attended_entity_refs: tuple[str, ...] | list[str] = (),
    attended_thread_ids: tuple[str, ...] | list[str] = (),
    connection=None,
    max_threads: int = MAX_PENCIL_THREADS,
) -> PreparedContext:
    """Prepare pencil-standing steward observations for one branch.

    Mirrors ``narrative_context_for``'s gate order and fail-closed
    discipline, with the master switch first: when the switch is off
    this returns before any store read or assessment write, so the
    channel's existence costs nothing and changes nothing. Raises
    ``ValueError`` for an unknown branch id, as the facts layer does.
    """
    if not pencil_context_enabled():
        return PreparedContext(available=False, reason="pencil_flag_off")
    contract = get_branch(branch_id)
    if contract is None:
        raise ValueError(f"unknown branch: {branch_id!r}")
    if "coordination" not in contract.capabilities:
        return PreparedContext(
            available=False, reason="branch_not_coordination_contracted"
        )
    if not coordination_allowed(user_id, connection=connection):
        return PreparedContext(available=False, reason="consent_closed")

    # Pencil context assembly (founder ruling 2026-12-07, PR-2):
    # standing threads plus nascent threads in their provisional
    # register; no status transition is performed by serving.
    standing = [
        t
        for t in store.threads_for(user_id, limit=None)
        if t.status in SEAT_CONTEXT_THREAD_STATUSES
    ]
    if not standing:
        return PreparedContext(available=False, reason="no_standing_threads")

    items, assessment_ids = _collect_pencil_items(
        store,
        user_id,
        branch_id,
        standing,
        attended_text=attended_text,
        attended_entity_refs=attended_entity_refs,
        attended_thread_ids=attended_thread_ids,
        connection=connection,
    )
    if not items:
        return PreparedContext(
            available=False,
            reason="no_pencil_material",
            assessment_ids=tuple(assessment_ids),
        )

    shown = items[:max_threads]
    hidden = len(items) - len(shown)
    block = _render_pencil_block(contract.display_name, shown, hidden)
    return PreparedContext(
        available=True,
        reason="available",
        block=block,
        threads=tuple(
            {
                "thread_id": item["thread_id"],
                "reading_id": item["reading_id"],
                "title": item["title"],
            }
            for item in shown
        ),
        assessment_ids=tuple(assessment_ids),
    )


def _encounter_pencil_items(
    store: NarrativeStore,
    user_id: str,
    conversation_id: str,
    *,
    attended_text: str = "",
    connection=None,
    evidence_text_resolver: EventTextResolver | None = None,
) -> tuple[list[dict], list[str]]:
    """The encounter-scope preparation path (V3 build element ii).

    The active encounter arc — V1's encounter scope for this
    conversation with the champion — made preparable DURING its own
    encounter. Encounter-born material sits in V1's holding state on
    a thread that is not a standing (active/dormant) thread, so the
    standing selection above can never see it; this path bridges
    exactly that, and nothing more: the one open encounter thread
    for (user, conversation, champion), prepared through the same
    ``prepare_context`` discipline as every standing thread — both
    steward consent flags re-read fresh, relevance recomputed and
    recorded, fail-closed. Relevance for the arc is established by
    attendance: the conversation attends its own arc by standing in
    it, so the encounter's thread id is supplied as attended (the
    same input the facts layer takes from its callers), alongside
    any entity refs the current message attends. A closed encounter
    is not prepared: carriage is an in-encounter act."""
    scope = store.open_encounter_for(
        user_id, conversation_id, CHAMPION_ARCHETYPE_ID
    )
    if scope is None:
        return [], []
    thread = store.get_thread(user_id, scope["thread_id"])
    if thread is None:
        return [], []
    items, assessment_ids = _collect_pencil_items(
        store,
        user_id,
        CHAMPION_BRANCH_ID,
        [thread],
        attended_text=attended_text,
        attended_thread_ids=(thread.id,),
        connection=connection,
        evidence_text_resolver=evidence_text_resolver,
    )
    return items, assessment_ids


def champion_pencil_context_for(
    store: NarrativeStore,
    user_id: str,
    *,
    conversation_id: str,
    attended_text: str = "",
    attended_entity_refs: tuple[str, ...] | list[str] = (),
    attended_thread_ids: tuple[str, ...] | list[str] = (),
    connection=None,
    evidence_text_resolver: EventTextResolver | None = None,
    max_threads: int = MAX_PENCIL_THREADS,
) -> PreparedContext:
    """Prepare pencil-standing carriage for the champion (V3).

    Gate order mirrors :func:`pencil_context_for`, with the
    carriage toggle second: master switch off ⇒ nothing; carriage
    toggle off ⇒ nothing (and no store read or assessment write
    happens on either early return — the toggle gates rendering
    only, and a dark carriage costs nothing). What renders is the
    active encounter arc (encounter-scope preparation, above)
    alongside the standing-thread selection that exists today, under
    the one existing header and caps, the encounter's own arc first.
    """
    if not pencil_context_enabled():
        return PreparedContext(available=False, reason="pencil_flag_off")
    if not pencil_champion_enabled():
        return PreparedContext(
            available=False, reason="pencil_champion_flag_off"
        )
    contract = get_branch(CHAMPION_BRANCH_ID)
    if contract is None:
        raise ValueError(f"unknown branch: {CHAMPION_BRANCH_ID!r}")
    if "coordination" not in contract.capabilities:
        return PreparedContext(
            available=False, reason="branch_not_coordination_contracted"
        )
    if not coordination_allowed(user_id, connection=connection):
        return PreparedContext(available=False, reason="consent_closed")

    encounter_items, encounter_assessments = _encounter_pencil_items(
        store,
        user_id,
        conversation_id,
        attended_text=attended_text,
        connection=connection,
        evidence_text_resolver=evidence_text_resolver,
    )

    # Champion pencil context assembly (founder ruling 2026-12-07,
    # PR-2): the standing selection here likewise includes nascent
    # threads in their provisional register, alongside the encounter
    # arc above (encounter-born threads are nascent by construction
    # and already travel under the pencil header; their per-line
    # provisional label now applies uniformly).
    standing = [
        t
        for t in store.threads_for(user_id, limit=None)
        if t.status in SEAT_CONTEXT_THREAD_STATUSES
    ]
    standing_items: list[dict] = []
    standing_assessments: list[str] = []
    if standing:
        standing_items, standing_assessments = _collect_pencil_items(
            store,
            user_id,
            CHAMPION_BRANCH_ID,
            standing,
            attended_text=attended_text,
            attended_entity_refs=attended_entity_refs,
            attended_thread_ids=attended_thread_ids,
            connection=connection,
            evidence_text_resolver=evidence_text_resolver,
        )

    assessment_ids = encounter_assessments + standing_assessments
    seen: set[str] = set()
    items: list[dict] = []
    for item in encounter_items + standing_items:
        if item["thread_id"] in seen:
            continue
        seen.add(item["thread_id"])
        items.append(item)
    if not items:
        return PreparedContext(
            available=False,
            reason="no_pencil_material",
            assessment_ids=tuple(assessment_ids),
        )

    shown = items[:max_threads]
    hidden = len(items) - len(shown)
    block = _render_pencil_block(contract.display_name, shown, hidden)
    return PreparedContext(
        available=True,
        reason="available",
        block=block,
        threads=tuple(
            {
                "thread_id": item["thread_id"],
                "reading_id": item["reading_id"],
                "title": item["title"],
            }
            for item in shown
        ),
        assessment_ids=tuple(assessment_ids),
    )


def champion_context_provider(
    store: NarrativeStore | None = None,
    *,
    connection=None,
    with_selection: bool = False,
    evidence_text_resolver: EventTextResolver | None = None,
) -> object:
    """A chat-path provider returning the champion's pencil block (V3).

    Same contract as :func:`jynx_context_provider`, plus the
    conversation the turn belongs to: the service hands it as the
    ``conversation_id`` keyword, because encounter carriage is keyed
    to the encounter's own conversation — without it the provider
    fails closed and returns None. Takes ``(user_id, message,
    history)``, returns the block string or None, never raises. With
    either switch off (the default) it returns None before touching
    the store.
    """

    state: dict[str, NarrativeStore | None] = {"store": store}

    def provider(user_id: str, message: str, history=None, *, conversation_id=None):
        try:
            if not pencil_context_enabled() or not pencil_champion_enabled():
                return None
            if not conversation_id:
                return None
            if state["store"] is None:
                state["store"] = NarrativeStore()
            prepared = champion_pencil_context_for(
                state["store"],
                user_id,
                conversation_id=conversation_id,
                attended_text=message or "",
                connection=connection,
                evidence_text_resolver=evidence_text_resolver,
            )
            return prepared if with_selection else prepared.block
        except Exception:
            return None

    return provider


def jynx_context_provider(
    store: NarrativeStore | None = None,
    *,
    connection=None,
    with_selection: bool = False,
) -> object:
    """A chat-path provider returning the Jynx's pencil block.

    Same contract as ``weaver_context_provider``: takes
    ``(user_id, message, history)``, returns the block string or
    None, never raises. With the master switch off (the default) it
    returns None before touching the store. ``with_selection=True``
    returns the full :class:`PreparedContext` instead of the block
    string, exactly as on the Weaver's provider — the selected
    thread/reading ids ride its ``threads`` facts for the
    generation manifest, never the rendered block.
    """

    state: dict[str, NarrativeStore | None] = {"store": store}

    def provider(user_id: str, message: str, history=None):
        try:
            if not pencil_context_enabled():
                return None
            if state["store"] is None:
                state["store"] = NarrativeStore()
            prepared = pencil_context_for(
                state["store"],
                user_id,
                PENCIL_BRANCH_ID,
                attended_text=message or "",
                connection=connection,
            )
            return prepared if with_selection else prepared.block
        except Exception:
            return None

    return provider

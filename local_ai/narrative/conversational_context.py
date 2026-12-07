"""Conversational context for retrospective discovery (§2).

Founder ruling 2026-12-07: retrospective mechanisms must read the
retained conversational exchanges and meeting material behind a
thread's evidence — in place, from the owning stores — not only
the visitor-only event layer. This module is the resolver the
ruling calls for. It lives beside discovery (not inside
``evidence_access.py``, whose deliberate no-store-imports discipline
stands): it supplies exactly the kind of caller-side reads the
evidence-access design expects, and builds the existing
:class:`~local_ai.narrative.evidence_access.EvidenceEnvelope` rather
than a parallel shape.

Discipline, mechanically:

- NO COPIES. Segments are computed at read time from
  ConversationStore / MeetingService. Nothing here writes to any
  store, creates a table, or caches a transcript anywhere.
- TYPING IS STRUCTURAL, NOT A LABEL. A message's typing derives
  from its stored ``role`` alone: ``user`` -> ``visitor_words``,
  ``assistant`` -> ``seat_expression``. Only ``visitor_words``
  segments may contribute entity refs to discovery pairing, and
  this module never produces a Tier E :class:`SourceRef` for a
  seat message — seat segments carry refs of kind ``"event"`` /
  message ids for *citation of the expression itself* in chain
  beats, typed ``seat_expression`` wherever they flow. A seat's
  statement about the visitor is evidence of its expression,
  never evidence about the visitor.
- CORRECTIONS ARE NEVER INFERRED. The four-beat chain's correction
  beat exists only where an existing record marks one: a claim
  attached to the thread whose stored status is ``"corrected"``
  (the same records friction's O2 reads), or a thread change
  record. Tone and position never manufacture a correction.

Exchange window: the anchored visitor message, up to
``WINDOW_BEFORE`` (2) preceding turns for local context, and up to
``WINDOW_AFTER`` (3) following turns — exactly the span the
four-beat chain needs (seat reply, visitor response, seat's
subsequent expression) plus the turn that prompted the anchor.
The exchange around the cited turn, never whole transcripts.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any, Iterable

from .evidence_access import EvidenceEnvelope
from .refs import SourceRef

VISITOR_WORDS = "visitor_words"
SEAT_EXPRESSION = "seat_expression"
CORRECTION_RECORD = "correction_record"

WINDOW_BEFORE = 2
WINDOW_AFTER = 3

#: Entity refs as they appear in a visitor's own words:
#: ``"<type>:<id>"`` tokens (the fellowship observations'
#: vocabulary, refs.py). Only visitor text is ever scanned.
_ENTITY_REF_RE = re.compile(r"[A-Za-z][\w\-]*:[A-Za-z0-9][\w\-]*")


def typing_for_role(role: str | None) -> str:
    """The one typing rule: stored role decides, nothing else."""
    return VISITOR_WORDS if role == "user" else SEAT_EXPRESSION


def entity_refs_in_visitor_words(body: str | None) -> tuple[str, ...]:
    """Entity refs appearing literally in a visitor message body."""
    if not body:
        return ()
    seen: list[str] = []
    for match in _ENTITY_REF_RE.findall(body):
        if match not in seen:
            seen.append(match)
    return tuple(seen)


@dataclass(frozen=True)
class ExchangeSegment:
    """One retained message, read in place, with attribution."""

    message_id: str
    conversation_id: str
    speaker: str  # "visitor" | seat archetype_id
    role: str
    body: str
    created_at: str
    typing: str  # VISITOR_WORDS | SEAT_EXPRESSION

    def to_dict(self) -> dict[str, Any]:
        return {
            "message_id": self.message_id,
            "conversation_id": self.conversation_id,
            "speaker": self.speaker,
            "role": self.role,
            "body": self.body,
            "created_at": self.created_at,
            "typing": self.typing,
        }

    def envelope(self) -> EvidenceEnvelope:
        """The existing provenance envelope for this segment.

        ``speaker_or_author`` carries the same attribution as the
        segment: ``"visitor"`` for the visitor's own words, the
        seat's archetype id for its expression. ``about_target``
        is the conversation id (the envelope's documented use).
        """
        return EvidenceEnvelope(
            source_system="conversation_store",
            source_ids=(self.message_id,),
            speaker_or_author=self.speaker,
            timestamp=self.created_at,
            form="verbatim",
            durability="RETRIEVABLE",
            content=self.body,
            stored_type_text=None,
            about_target=self.conversation_id,
        )


def segment_from_message(message: dict[str, Any]) -> ExchangeSegment:
    role = str(message.get("role") or "")
    typing = typing_for_role(role)
    if typing == VISITOR_WORDS:
        speaker = "visitor"
    else:
        speaker = str(message.get("archetype_id") or "seat")
    return ExchangeSegment(
        message_id=str(message.get("id") or ""),
        conversation_id=str(message.get("conversation_id") or ""),
        speaker=speaker,
        role=role,
        body=str(message.get("body") or ""),
        created_at=str(message.get("created_at") or ""),
        typing=typing,
    )


# ---------------------------------------------------------------- events

def _event_fields(event: Any) -> dict[str, Any]:
    """Normalize a FellowshipEvent / ActivityEvent / dict to fields.

    Fellowship events ride the activity log: an ActivityEvent's
    ``detail`` is the JSON payload (summary + evidence + payload)
    ``emit_event`` wrote; a FellowshipEvent carries ``payload``
    directly. Both name the conversation in ``entity_id`` when
    ``entity_type == "conversation"`` (or ``"meeting"`` for a
    meeting completion).
    """
    if isinstance(event, dict):
        data = dict(event)
        payload = data.get("payload") or {}
        if not payload and data.get("detail"):
            try:
                payload = (json.loads(data["detail"]) or {}).get("payload") or {}
            except Exception:
                payload = {}
        return {
            "id": str(data.get("id") or ""),
            "kind": str(data.get("kind") or data.get("type") or ""),
            "entity_type": str(data.get("entity_type") or ""),
            "entity_id": str(data.get("entity_id") or ""),
            "payload": payload,
        }
    payload = getattr(event, "payload", None) or {}
    if not payload:
        detail = getattr(event, "detail", None)
        if detail:
            try:
                payload = (json.loads(detail) or {}).get("payload") or {}
            except Exception:
                payload = {}
    return {
        "id": str(getattr(event, "id", "") or ""),
        "kind": str(
            getattr(event, "kind", None) or getattr(event, "type", "") or ""
        ),
        "entity_type": str(getattr(event, "entity_type", "") or ""),
        "entity_id": str(getattr(event, "entity_id", "") or ""),
        "payload": payload,
    }


def index_events(events: Iterable[Any] | None) -> dict[str, dict[str, Any]]:
    """event_id -> normalized fields, for the events supplied."""
    out: dict[str, dict[str, Any]] = {}
    for event in events or ():
        fields = _event_fields(event)
        if fields["id"]:
            out[fields["id"]] = fields
    return out


def resolve_event(
    event_id: str, events_by_id: dict[str, dict[str, Any]]
) -> dict[str, Any] | None:
    return events_by_id.get(event_id)


# ---------------------------------------------------------------- exchanges

@dataclass
class ExchangeResolution:
    """The exchange behind one cited conversation-turn event."""

    event_id: str
    conversation_id: str
    seat_archetype_id: str
    anchor_message_id: str
    segments: list[ExchangeSegment] = field(default_factory=list)

    @property
    def visitor_segments(self) -> list[ExchangeSegment]:
        return [s for s in self.segments if s.typing == VISITOR_WORDS]

    @property
    def seat_segments(self) -> list[ExchangeSegment]:
        return [s for s in self.segments if s.typing == SEAT_EXPRESSION]

    def visitor_entity_refs(self) -> tuple[str, ...]:
        """Refs in the visitor's OWN words here — Tier E material.

        Deduped by message id by construction: each message is one
        segment, scanned once, so resolving to the store read can
        never double-count the event layer's copy of the same words.
        Seat text is never scanned.
        """
        seen: list[str] = []
        for seg in self.visitor_segments:
            for ref in entity_refs_in_visitor_words(seg.body):
                if ref not in seen:
                    seen.append(ref)
        return tuple(seen)


def _window(
    history: list[dict[str, Any]], anchor_id: str
) -> list[dict[str, Any]]:
    for idx, message in enumerate(history):
        if str(message.get("id") or "") == anchor_id:
            start = max(0, idx - WINDOW_BEFORE)
            return history[start : idx + WINDOW_AFTER + 1]
    return []


def resolve_exchange(
    conversation_store: Any,
    user_id: str,
    event: dict[str, Any],
    *,
    full_history: bool = False,
) -> ExchangeResolution | None:
    """Resolve one conversation-turn event to its retained exchange.

    Reads ConversationStore in place: the event names the
    conversation (``entity_id``) and the visitor message
    (``payload.message_id``); the seat is ``payload.archetype_id``.
    Returns None when the event is not a conversation turn or the
    anchored message is no longer retained.
    """
    if event.get("entity_type") != "conversation":
        return None
    payload = event.get("payload") or {}
    conversation_id = str(event.get("entity_id") or "")
    anchor_id = str(payload.get("message_id") or "")
    if not conversation_id or not anchor_id:
        return None
    history = conversation_store.history(user_id, conversation_id, limit=200)
    if not any(str(m.get("id") or "") == anchor_id for m in history):
        return None
    rows = history if full_history else _window(history, anchor_id)
    return ExchangeResolution(
        event_id=str(event.get("id") or ""),
        conversation_id=conversation_id,
        seat_archetype_id=str(payload.get("archetype_id") or ""),
        anchor_message_id=anchor_id,
        segments=[segment_from_message(m) for m in rows],
    )


def thread_event_rows(store: Any, user_id: str, thread_id: str) -> list:
    return [
        row
        for row in store.evidence_for(user_id, thread_id)
        if row.ref_kind == "event"
    ]


def resolve_thread_exchanges(
    store: Any,
    user_id: str,
    thread_id: str,
    conversation_store: Any,
    events: Iterable[Any] | None,
) -> list[ExchangeResolution]:
    """All exchanges behind a thread's cited conversation events."""
    by_id = index_events(events)
    out: list[ExchangeResolution] = []
    for row in thread_event_rows(store, user_id, thread_id):
        event = resolve_event(row.ref_id, by_id)
        if event is None:
            continue
        resolution = resolve_exchange(conversation_store, user_id, event)
        if resolution is not None:
            out.append(resolution)
    return out


@dataclass(frozen=True)
class SeatExpressionContext:
    """A seat's expression about a shared ref — CONTEXT ONLY.

    Recorded on a discovery candidate to say which seat expressed
    what about the shared ref. It carries ids and the ref, never
    transcript text, and it is never evidence: it does not enter
    ``evidence_keys``, does not affect any score, and its typing is
    ``seat_expression`` wherever it is recorded.
    """

    entity_ref: str
    seat_archetype_id: str
    message_id: str
    conversation_id: str
    source_event_id: str
    typing: str = SEAT_EXPRESSION
    exchange_resolved: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "entity_ref": self.entity_ref,
            "seat_archetype_id": self.seat_archetype_id,
            "message_id": self.message_id,
            "conversation_id": self.conversation_id,
            "source_event_id": self.source_event_id,
            "typing": self.typing,
            "exchange_resolved": self.exchange_resolved,
        }


def seat_expression_context(
    resolutions: Iterable[ExchangeResolution], refs: Iterable[str]
) -> tuple[SeatExpressionContext, ...]:
    """Seat segments mentioning any of ``refs``, as context entries."""
    wanted = set(refs)
    out: list[SeatExpressionContext] = []
    for resolution in resolutions:
        for seg in resolution.seat_segments:
            mentioned = wanted & set(_ENTITY_REF_RE.findall(seg.body or ""))
            for ref in sorted(mentioned):
                out.append(
                    SeatExpressionContext(
                        entity_ref=ref,
                        seat_archetype_id=seg.speaker,
                        message_id=seg.message_id,
                        conversation_id=seg.conversation_id,
                        source_event_id=resolution.event_id,
                    )
                )
    return tuple(out)


# ---------------------------------------------------------------- meetings

def _parse_meeting_key(agent_or_conversation_id: str) -> tuple[str, int] | None:
    """``"meeting-{seat}-{keystone}"`` -> (seat, keystone)."""
    value = (agent_or_conversation_id or "").strip()
    if not value.startswith("meeting-"):
        return None
    rest = value[len("meeting-"):]
    seat, sep, index = rest.rpartition("-")
    if not sep or not seat or not index.isdigit():
        return None
    return seat, int(index)


def _segments_from_detail(
    detail: dict[str, Any], conversation_id: str
) -> list[ExchangeSegment]:
    segments: list[ExchangeSegment] = []
    for message in detail.get("messages") or []:
        if not isinstance(message, dict):
            continue
        row = dict(message)
        row.setdefault("conversation_id", conversation_id)
        segments.append(segment_from_message(row))
    return segments


def resolve_meeting_segments(
    user_id: str,
    *,
    meeting_service: Any,
    claim_ref_id: str | None = None,
    event: dict[str, Any] | None = None,
) -> list[ExchangeSegment]:
    """Transcript segments for a thread-cited meeting, read in place.

    Two existing ref paths reach an encounter — no new joint was
    needed:

    - a meeting-impression CLAIM ref: the claim id is
      ``"{agent_id}:impression:{strands}:{run_key}"`` and
      ``agent_id`` IS the meeting's transcript id
      (``"meeting-{seat}-{keystone}"``, built by
      ``build_meeting_impression_claim``), which names the
      encounter lineage to read;
    - a ``meeting_completed`` EVENT: its ``entity_id`` is the
      encounter's conversation id, which identifies the encounter
      row directly.

    Either way the transcript itself is read through
    ``MeetingService.get_encounter_detail`` — live encounters page
    from the conversation store, archives from their own
    ``transcript_json`` — in place, never copied.
    """
    if meeting_service is None:
        return []
    encounters: list[dict[str, Any]] = []
    if claim_ref_id:
        agent_id = claim_ref_id.split(":impression:")[0]
        parsed = _parse_meeting_key(agent_id)
        if parsed is None:
            return []
        seat, keystone = parsed
        encounters = meeting_service.meetings.list_encounters(
            user_id, seat, keystone
        )
    elif event is not None:
        conversation_id = str(event.get("entity_id") or "")
        payload = event.get("payload") or {}
        seat = str(payload.get("archetype_id") or "")
        keystone = payload.get("keystone_index")
        if not seat or keystone is None:
            parsed = _parse_meeting_key(conversation_id)
            if parsed is None:
                return []
            seat, keystone = parsed
        encounters = [
            enc
            for enc in meeting_service.meetings.list_encounters(
                user_id, seat, int(keystone)
            )
            if enc.get("conversation_id") == conversation_id
        ] or meeting_service.meetings.list_encounters(
            user_id, seat, int(keystone)
        )
    segments: list[ExchangeSegment] = []
    for enc in encounters:
        detail = meeting_service.get_encounter_detail(
            user_id, enc["run_id"], limit=200
        )
        if detail is None:
            continue
        segments.extend(
            _segments_from_detail(detail, str(enc.get("conversation_id") or ""))
        )
    return segments


def resolve_thread_meeting_segments(
    store: Any,
    user_id: str,
    thread_id: str,
    *,
    meeting_service: Any,
    events: Iterable[Any] | None = None,
) -> list[ExchangeSegment]:
    """Meeting segments behind a thread's claim / event evidence."""
    by_id = index_events(events)
    segments: list[ExchangeSegment] = []
    for row in store.evidence_for(user_id, thread_id):
        if row.ref_kind == "claim" and ":impression:" in row.ref_id:
            segments.extend(
                resolve_meeting_segments(
                    user_id,
                    meeting_service=meeting_service,
                    claim_ref_id=row.ref_id,
                )
            )
        elif row.ref_kind == "event":
            event = resolve_event(row.ref_id, by_id)
            if event is not None and event.get("kind") == "meeting_completed":
                segments.extend(
                    resolve_meeting_segments(
                        user_id, meeting_service=meeting_service, event=event
                    )
                )
    return segments


# ---------------------------------------------------------------- the chain

@dataclass(frozen=True)
class ChainBeat:
    """One beat of the developmental chain (or its honest absence)."""

    beat: int
    name: str
    absent: bool
    typing: str | None = None
    speaker: str | None = None
    message_id: str | None = None
    conversation_id: str | None = None
    created_at: str | None = None
    body: str | None = None
    source_ref: dict[str, str] | None = None
    reading_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "beat": self.beat,
            "name": self.name,
            "absent": self.absent,
            "typing": self.typing,
            "speaker": self.speaker,
            "message_id": self.message_id,
            "conversation_id": self.conversation_id,
            "created_at": self.created_at,
            "body": self.body,
            "source_ref": self.source_ref,
            "reading_id": self.reading_id,
        }


def _absent(beat: int, name: str) -> ChainBeat:
    return ChainBeat(beat=beat, name=name, absent=True)


def _message_beat(
    beat: int, name: str, seg: ExchangeSegment, event_id: str, reading_id: str
) -> ChainBeat:
    return ChainBeat(
        beat=beat,
        name=name,
        absent=False,
        typing=seg.typing,
        speaker=seg.speaker,
        message_id=seg.message_id,
        conversation_id=seg.conversation_id,
        created_at=seg.created_at,
        body=seg.body,
        # The beat cites the fellowship EVENT (Tier E) that anchors
        # the exchange — for visitor and seat beats alike the ref
        # names the retained turn record; the beat's own typing
        # (never the ref) is what keeps a seat beat from being
        # evidence about the visitor.
        source_ref=SourceRef(
            kind="event", ref_id=event_id, evidence_kind="quote"
        ).to_dict(),
        reading_id=reading_id,
    )


def _correction_beat(
    store: Any,
    user_id: str,
    thread_id: str,
    claims_by_id: dict[str, dict[str, Any]],
    reading_id: str,
) -> ChainBeat:
    """Beat 3: ONLY an existing correction record marks it.

    The records friction's O2 reads: claims attached to the thread
    (thread_evidence rows of kind ``claim``) whose stored status is
    ``"corrected"``. A thread change record also qualifies. Absent
    both, the beat is absent — never inferred.
    """
    for row in store.evidence_for(user_id, thread_id):
        if row.ref_kind != "claim":
            continue
        claim = claims_by_id.get(row.ref_id)
        if claim is not None and claim.get("status") == "corrected":
            claim_id = str(claim.get("id") or claim.get("claim_id") or row.ref_id)
            return ChainBeat(
                beat=3,
                name="correction",
                absent=False,
                typing=CORRECTION_RECORD,
                speaker="visitor",
                created_at=str(
                    claim.get("updated_at") or claim.get("created_at") or ""
                ),
                source_ref=SourceRef(
                    kind="claim", ref_id=claim_id, evidence_kind="quote"
                ).to_dict(),
                reading_id=reading_id,
            )
    for change in store.changes_for(user_id, thread_id):
        if change.kind == "contradicted":
            return ChainBeat(
                beat=3,
                name="correction",
                absent=False,
                typing=CORRECTION_RECORD,
                speaker="visitor",
                created_at=change.created_at,
                source_ref={
                    "kind": "change",
                    "ref_id": change.id,
                    "evidence_kind": "entity_ref",
                },
                reading_id=reading_id,
            )
    return _absent(3, "correction")


def traverse_developmental_chain(
    store: Any,
    user_id: str,
    thread_id: str,
    reading_id: str,
    conversation_store: Any,
    events: Iterable[Any] | None,
    *,
    claims: Iterable[dict[str, Any]] | None = None,
) -> list[ChainBeat]:
    """The four-beat developmental chain behind one reading. READ ONLY.

    (1) the seat's expression of the interpretation — the seat reply
    in the exchange behind the reading's evidence; (2) the visitor's
    response — their next turn in that conversation; (3) a
    correction — only where a record marks one (see
    :func:`_correction_beat`), else explicitly absent; (4) the seat's
    subsequent expression — the next seat turn after the response.
    The reading itself is Tier I interpretation: cited as context
    (``reading_id`` on every beat), never as a beat's evidence.
    Writes nothing, proposes nothing, changes no standing.
    """
    readings = {r.id: r for r in store.readings_for(user_id, thread_id)}
    reading = readings.get(reading_id)
    if reading is None:
        return [
            _absent(1, "seat_expression_of_interpretation"),
            _absent(2, "visitor_response"),
            _absent(3, "correction"),
            _absent(4, "seat_subsequent_expression"),
        ]
    evidence_rows = {row.id: row for row in store.evidence_for(user_id, thread_id)}
    by_id = index_events(events)
    claims_by_id: dict[str, dict[str, Any]] = {}
    for claim in claims or ():
        cid = claim.get("id") or claim.get("claim_id")
        if cid:
            claims_by_id[str(cid)] = claim

    beat1 = beat2 = beat4 = None
    for row_id in reading.evidence_refs or []:
        row = evidence_rows.get(row_id)
        if row is None or row.ref_kind != "event":
            continue
        event = resolve_event(row.ref_id, by_id)
        if event is None:
            continue
        resolution = resolve_exchange(
            conversation_store, user_id, event, full_history=True
        )
        if resolution is None:
            continue
        segs = resolution.segments
        anchor_idx = next(
            (i for i, s in enumerate(segs) if s.message_id == resolution.anchor_message_id),
            None,
        )
        if anchor_idx is None:
            continue
        reply_idx = next(
            (i for i in range(anchor_idx + 1, len(segs)) if segs[i].typing == SEAT_EXPRESSION),
            None,
        )
        if reply_idx is None:
            continue
        beat1 = _message_beat(
            1, "seat_expression_of_interpretation", segs[reply_idx],
            resolution.event_id, reading_id,
        )
        response_idx = next(
            (i for i in range(reply_idx + 1, len(segs)) if segs[i].typing == VISITOR_WORDS),
            None,
        )
        if response_idx is not None:
            beat2 = _message_beat(
                2, "visitor_response", segs[response_idx],
                resolution.event_id, reading_id,
            )
            subsequent_idx = next(
                (i for i in range(response_idx + 1, len(segs)) if segs[i].typing == SEAT_EXPRESSION),
                None,
            )
            if subsequent_idx is not None:
                beat4 = _message_beat(
                    4, "seat_subsequent_expression", segs[subsequent_idx],
                    resolution.event_id, reading_id,
                )
        break

    beat3 = _correction_beat(store, user_id, thread_id, claims_by_id, reading_id)
    return [
        beat1 or _absent(1, "seat_expression_of_interpretation"),
        beat2 or _absent(2, "visitor_response"),
        beat3,
        beat4 or _absent(4, "seat_subsequent_expression"),
    ]

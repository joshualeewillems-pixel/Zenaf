"""V1 — the noting capture writer: encounter scope, held material,
seat-authored readings (narrative architecture governing §§2, 4, 6).

The ConversationService seam hands this writer the validated notes
parsed from a capture-enabled seat's reply (citations already
validated against the conversation's own messages by the service).
The writer is seat-general Fellowship infrastructure: it serves any
archetype id it is handed and contains no seat-specific logic.

What a capture turn writes, in order:

- **Encounter scope.** The encounter arc is an ordinary narrative
  thread (origin ``steward_proposal`` — the closed THREAD_ORIGINS
  vocabulary gains no new member), marked as encounter scope in
  ``encounter_scopes`` with the Talk keying of governing §4: the
  container key (user, conversation, seat) plus the message span.
  An encounter opens at the feed's first write for its container key
  when no open encounter exists; its span start is that turn's user
  message. ``close_encounter`` fixes the span end; since the A5
  ruling (2026-12-07) the archive disposition is its production
  driver, via ``close_conversation_encounters``.
- **Verbatim capture by reference.** The visitor's turn is cited as
  Tier E evidence on the encounter thread via the existing evidence
  machinery: the turn's ``conversation_turn`` fellowship event —
  whose evidence text is the visitor's verbatim message and whose
  payload carries the message id — addressed as
  ``SourceRef(kind="event", evidence_kind="quote")``, exactly as
  derivation and candidate capture already cite it. The closed
  ref-kind tables in refs.py are untouched: no kind addresses a raw
  conversation message, and the conversation-turn event is the
  record that does.
- **Held material.** Every note lands as a proposal in
  ``held_notes`` — encounter-scope, held pending comparison,
  hard-bounded by :data:`HELD_NOTE_BOUND_DAYS`. Reads exclude
  past-bound rows and the store's expiry function flips them to
  expired; expiry is not behind a flag.
- **Seat-authored readings.** A recognition note additionally writes
  a ThreadReading on the encounter thread, author = the seat's
  archetype id, standing ``proposed``, content = the seat's
  recognition statement in its own words. A later recognition
  supersedes an earlier one through the existing change machinery
  (a ``ThreadChange`` in the derivation-canonical order — change
  first, because the anti-manufacture invariant requires the change
  to carry newly attached evidence; then the new reading). Readings
  are never edited.
- **Objections.** The cited visitor message's conversation-turn
  event is attached to the thread as Tier E evidence, able to
  ground changes per the existing rules.
- **Dismissal memory (founder ruling 2026-12-07).** Before a
  note lands, the writer consults dismissal memory: a note whose
  kind + statement over the evidence it would cite matches a
  dismissal the visitor recorded on this encounter thread is
  suppressed (counted in the summary's ``suppressed_notes``) —
  the equivalent interpretation is not reproposed on unchanged
  grounds. New evidence, or a different statement, lands
  normally. The consultation never manufactures a note and
  never blocks capture on failure.

Fail-closed throughout: an unresolvable event citation drops that
note's evidence attach (the held record still names the cited
message id); a recognition with no evidence available on the thread
lands as held material only — no reading is ever fabricated without
evidence (store Invariant 1). Every failure is the caller's to
guard: this writer may raise on store errors, and the service seam
treats any failure as "no capture this turn", never a broken turn.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

from local_ai.narrative.derivation import note_signature_from_fields
from local_ai.narrative.refs import SourceRef
from local_ai.narrative.store import NarrativeStore
from local_ai.narrative.synopsis import production_synopsis_generator

logger = logging.getLogger(__name__)

#: The §6 holding bound: held material is compared at the first
#: comparison opportunity and in no case held past this bound;
#: material that reaches it unexamined expires unexamined. Seven
#: days matches the slice's encounter-scale cadence (a sitting's
#: material is either taken up within the week or honestly gone);
#: the value is an implementation detail — its existence in the
#: data path is the design point.
HELD_NOTE_BOUND_DAYS = 7

#: How the writer resolves a cited visitor message to the id of its
#: conversation_turn fellowship event. Signature:
#: (user_id, conversation_id, message_id) -> event id | None.
EventResolver = Callable[[str, str, str], str | None]

#: How the writer learns a conversation's authoritative disposition
#: (observability correction, founder ruling 2026-12-07). The
#: narrative package never imports the conversation store, so the
#: assembly injects this reader — the ``_noting_span_messages``
#: discipline. Signature:
#: (user_id, conversation_id, before_message_id | None)
#:   -> span-end message id | "" | None.
#: ``None`` means the conversation is NOT under an archive
#: disposition (nothing is owed for it). A message id means it IS
#: archived, and the id is the span end a still-open scope must be
#: closed with: the conversation's latest message, or — when
#: ``before_message_id`` names the current turn's visitor message —
#: the latest message strictly before it. ``""`` means archived but
#: no earlier message exists; the writer then falls back to the
#: scope's own span start, which is always inside the span.
ArchivedSpanEnd = Callable[[str, str, str | None], str | None]


def resolve_turn_event_id(
    user_id: str, conversation_id: str, message_id: str
) -> str | None:
    """Find a visitor message's conversation_turn event id.

    Scans the activity log (newest first) for the fellowship
    ``conversation_turn`` event whose payload names this message —
    the event the conversation service emitted for that turn, whose
    evidence text is the message verbatim. Fail-closed: any read
    failure or non-match returns None and the caller drops the
    evidence attach for that citation only.
    """
    if not (user_id and conversation_id and message_id):
        return None
    try:
        from local_ai import activity as _activity

        events = _activity.get_recent_activity(limit=100_000)
    except Exception:
        logger.exception("noting: activity log scan failed")
        return None
    for event in events:
        if getattr(event, "source", "") != "fellowship":
            continue
        if getattr(event, "type", "") != "conversation_turn":
            continue
        if getattr(event, "actor", "") != user_id:
            continue
        if getattr(event, "entity_id", "") != conversation_id:
            continue
        try:
            detail = json.loads(getattr(event, "detail", "") or "{}")
        except (json.JSONDecodeError, TypeError):
            continue
        payload = detail.get("payload") or {}
        if payload.get("message_id") == message_id:
            return getattr(event, "id", "") or None
    return None


class NotingCaptureWriter:
    """Writes one capture-enabled turn's notes into the steward store."""

    def __init__(
        self,
        store: NarrativeStore | None = None,
        *,
        event_resolver: EventResolver | None = None,
        synopsis_generator: Callable | None = None,
        archived_span_end: ArchivedSpanEnd | None = None,
    ) -> None:
        self._store = store
        self._event_resolver = event_resolver or resolve_turn_event_id
        # The synopsis floor's close-out locus (governing §4):
        # invoked, failure-isolated, after an encounter scope
        # closes. None disables the close-out attempt entirely —
        # the encounter then owes its synopsis to the sweep, which
        # is the design's own fallback, not a gap.
        self._synopsis_generator = synopsis_generator
        # The disposition reader (observability correction): how
        # capture learns that an open scope's conversation stands
        # under an archive disposition whose close is still owed.
        # None — every test and non-route assembly — leaves
        # capture's scope resolution exactly as it was: an open
        # scope is reused. Production wiring supplies the reader.
        self._archived_span_end = archived_span_end

    def _narrative_store(self) -> NarrativeStore:
        if self._store is None:
            self._store = NarrativeStore()
        return self._store

    # -- the per-turn capture ---------------------------------------------------

    def capture_turn(
        self,
        *,
        user_id: str,
        conversation_id: str,
        archetype_id: str,
        notes: list[dict[str, Any]],
        user_message_id: str,
        reply_message_id: str,
        turn_event_id: str | None,
        privacy_mode: str | None = None,
    ) -> dict[str, Any]:
        """Land one turn's validated notes. ``notes`` are plain dicts
        ({"kind", "statement", "message_id"}) — citation validity was
        established by the service against the conversation store;
        event resolution and all steward writes happen here.

        ``privacy_mode`` is the per-request mode this turn was held
        under, when the caller presents one. Its material
        restriction state (local_ai/policy/material_restrictions)
        now LANDS on the material the turn originates — the
        encounter scope, this turn's evidence, and (through the
        store's inheritance) every note and reading the capture
        writes — closing drop point D1: a conversation held under
        ``local_only`` leaves its restriction on its records, not
        just on the one request. The mode's per-request routing
        behaviour is unchanged. No mode presented attests nothing:
        a fresh scope is established-unrestricted (ordinary use),
        and a standing scope is left exactly as it stands."""
        from local_ai.policy.material_restrictions import (
            restrictions_for_privacy_mode,
        )

        mode_state = restrictions_for_privacy_mode(privacy_mode)
        store = self._narrative_store()
        summary: dict[str, Any] = {
            "encounter_thread_id": None,
            "held_note_ids": [],
            "reading_ids": [],
            "change_ids": [],
            "evidence_attached": 0,
            "suppressed_notes": 0,
        }
        turn_ref = (
            SourceRef(
                kind="event",
                ref_id=turn_event_id,
                evidence_kind="quote",
                restrictions=mode_state,
            )
            if turn_event_id
            else None
        )
        if not notes and turn_ref is None:
            return summary

        scope = store.open_encounter_for(user_id, conversation_id, archetype_id)
        if scope is not None and self._archived_span_end is not None:
            # Observability correction (founder ruling, 2026-12-07):
            # an open scope under a conversation whose authoritative
            # disposition is archive is a STALE scope — the ordering
            # act's close failed or never ran, and the close is
            # still owed. Capture must respect the disposition:
            # complete the owed close (recorded as a recovery) and
            # fall through to open the new encounter the A5
            # reopening clause prescribes. It must never continue
            # writing into the scope the disposition ordered closed.
            try:
                owed_span_end = self._archived_span_end(
                    user_id, conversation_id, user_message_id
                )
            except Exception:
                # The disposition is authoritative and unreadable
                # right now. Reusing the scope risks the forbidden
                # write; inventing a new encounter for a conversation
                # that may not be archived would split a live one.
                # Skip this turn's capture instead — capture is
                # bookkeeping, the turn is unaffected, the failure
                # is logged, and the close stays owed for the sweep
                # discharge and the next capture to retry.
                logger.exception(
                    "noting: disposition read failed for conversation "
                    "%s; capture skipped, close left owed",
                    conversation_id,
                )
                return summary
            if owed_span_end is not None:
                closed = store.close_encounter_scope(
                    user_id,
                    scope["thread_id"],
                    span_end_message_id=(
                        owed_span_end or scope["span_start_message_id"]
                    ),
                    recovered=True,
                )
                if closed is not None:
                    self._run_synopsis_hook(store, user_id, closed)
                scope = None
        if scope is not None and mode_state is not None:
            # A standing scope meets this turn's attested mode: the
            # merge is tighten-only, so a sitting that turns
            # local-only restricts its material from here on, and a
            # later permissive turn never loosens what an earlier
            # restricted turn established.
            merged_scope = store.merge_encounter_scope_restrictions(
                user_id, scope["thread_id"], mode_state
            )
            if merged_scope is not None:
                scope = merged_scope
        if scope is None:
            thread = store.create_thread(
                user_id,
                origin="steward_proposal",
                title=f"Encounter — {archetype_id} — {conversation_id}",
                evidence_refs=[turn_ref] if turn_ref is not None else (),
            )
            scope = store.open_encounter_scope(
                user_id,
                thread.id,
                conversation_id=conversation_id,
                archetype_id=archetype_id,
                span_start_message_id=user_message_id,
                restrictions=mode_state,
            )
        thread_id = scope["thread_id"]
        summary["encounter_thread_id"] = thread_id

        attached: set[tuple[str, str]] = {
            (row.ref_kind, row.ref_id)
            for row in store.evidence_for(user_id, thread_id)
        }

        def attach(ref: SourceRef) -> bool:
            key = (ref.kind, ref.ref_id)
            if key in attached:
                return False
            store.add_evidence(user_id, thread_id, ref)
            attached.add(key)
            summary["evidence_attached"] += 1
            return True

        def latest_ref() -> SourceRef | None:
            rows = store.evidence_for(user_id, thread_id)
            if not rows:
                return None
            row = rows[-1]
            return SourceRef(
                kind=row.ref_kind,
                ref_id=row.ref_id,
                evidence_kind=row.evidence_kind or "quote",
            )

        def note_dismissed(
            kind: str, statement: str, ref: SourceRef | None
        ) -> bool:
            """Dismissal-memory consultation (founder ruling
            2026-12-07): the equivalent interpretation — same
            kind + statement over the same cited evidence, on
            this encounter thread — was dismissed by the visitor
            and is not reproposed on unchanged grounds. New
            evidence produces a new signature and re-opens
            eligibility. No evidence ref, no fingerprint: nothing
            was ever recordable against the note, so it lands. A
            failed consultation never blocks capture — the note
            lands and the failure is logged (capture is the
            conservative side: a note is only a proposal)."""
            if ref is None:
                return False
            try:
                return store.is_dismissed(
                    user_id,
                    kind="note",
                    signature=note_signature_from_fields(
                        thread_id,
                        kind,
                        statement,
                        [f"{ref.kind}:{ref.ref_id}"],
                    ),
                )
            except Exception:
                logger.exception(
                    "noting: dismissal consultation failed; note lands"
                )
                return False

        expires_at = (
            datetime.now(timezone.utc) + timedelta(days=HELD_NOTE_BOUND_DAYS)
        ).isoformat()

        for note in notes:
            kind = note.get("kind")
            if kind == "objection":
                cited = str(note.get("message_id") or "")
                event_id = self._event_resolver(
                    user_id, conversation_id, cited
                )
                ref = (
                    SourceRef(
                        kind="event", ref_id=event_id, evidence_kind="quote"
                    )
                    if event_id
                    else None
                )
                if note_dismissed("objection", "", ref):
                    # The visitor dismissed this objection (this
                    # cited message, on this thread): it is not
                    # re-noted on unchanged grounds.
                    summary["suppressed_notes"] += 1
                    continue
                if ref is not None:
                    attach(ref)
                held = store.add_held_note(
                    user_id,
                    thread_id,
                    conversation_id=conversation_id,
                    archetype_id=archetype_id,
                    kind="objection",
                    cited_message_id=cited or None,
                    evidence_ref=ref,
                    source_user_message_id=user_message_id,
                    source_reply_message_id=reply_message_id,
                    author=archetype_id,
                    expires_at=expires_at,
                )
                summary["held_note_ids"].append(held["id"])
            elif kind == "recognition":
                statement = str(note.get("statement") or "")
                evidence = turn_ref or latest_ref()
                prior = self._latest_recognition_reading(
                    store, user_id, thread_id, archetype_id
                )
                will_extend = (
                    prior is not None
                    and turn_ref is not None
                    and (turn_ref.kind, turn_ref.ref_id) not in attached
                )
                # Dismissal-memory consultation BEFORE any side
                # effect (founder ruling 2026-12-07): the note's
                # grounds are the evidence it will cite — the new
                # turn ref when this note would extend the prior
                # recognition, else the evidence it would carry.
                # The equivalent dismissed interpretation is not
                # reproposed; a different statement, or the same
                # statement on new evidence, lands normally.
                note_evidence = turn_ref if will_extend else evidence
                if note_dismissed("recognition", statement, note_evidence):
                    summary["suppressed_notes"] += 1
                    continue
                # Supersession through the change machinery, in the
                # derivation-canonical order: the change lands first
                # because its anti-manufacture invariant requires a
                # ref newly attached by the change itself — this
                # turn's visitor-turn event, when it is new here.
                if will_extend:
                    change = store.record_change(
                        user_id,
                        thread_id,
                        kind="extended",
                        evidence_refs=[turn_ref],
                        prior_reading_id=prior.id,
                    )
                    attached.add((turn_ref.kind, turn_ref.ref_id))
                    summary["change_ids"].append(change.id)
                    evidence = turn_ref
                reading_id = None
                if evidence is not None:
                    reading = store.propose_reading(
                        user_id,
                        thread_id,
                        author=archetype_id,
                        reading={"recognition": statement},
                        evidence_refs=[evidence],
                    )
                    reading_id = reading.id
                    summary["reading_ids"].append(reading.id)
                    attached.add((evidence.kind, evidence.ref_id))
                held = store.add_held_note(
                    user_id,
                    thread_id,
                    conversation_id=conversation_id,
                    archetype_id=archetype_id,
                    kind="recognition",
                    statement=statement,
                    evidence_ref=evidence,
                    source_user_message_id=user_message_id,
                    source_reply_message_id=reply_message_id,
                    author=archetype_id,
                    reading_id=reading_id,
                    expires_at=expires_at,
                )
                summary["held_note_ids"].append(held["id"])

        # Verbatim capture by reference: this turn's visitor message
        # is encounter evidence whether or not the seat noted
        # anything — the arc's evidence layer is the encounter's own
        # words, cited, never copied.
        if turn_ref is not None:
            attach(turn_ref)
        return summary

    @staticmethod
    def _latest_recognition_reading(store, user_id, thread_id, archetype_id):
        prior = None
        for reading in store.readings_for(user_id, thread_id):
            if reading.author != archetype_id:
                continue
            if reading.status not in ("proposed", "accepted"):
                continue
            if "recognition" in (reading.reading or {}):
                prior = reading
        return prior

    # -- encounter close (explicit; the archive disposition drives it) --------

    def _run_synopsis_hook(
        self, store: NarrativeStore, user_id: str, scope: dict[str, Any]
    ) -> None:
        """Attempt the just-closed encounter's synopsis (governing §4).

        Failure-isolated, on this module's established convention
        for narrative side paths: the close stands whatever the
        synopsis attempt does, and a declined or failed generation
        leaves no record — the encounter owes its synopsis to the
        sweep, whose standing query re-derives the debt each pass.
        """
        if self._synopsis_generator is None:
            return
        try:
            self._synopsis_generator(store, user_id, scope)
        except Exception:
            logger.exception(
                "noting: synopsis generation failed for encounter %s; "
                "the close stands and the sweep is owed the synopsis",
                scope.get("thread_id"),
            )

    def close_encounter(
        self,
        *,
        user_id: str,
        conversation_id: str,
        archetype_id: str,
        span_end_message_id: str,
    ) -> dict[str, Any] | None:
        """Fix the open encounter's span end for a container key."""
        store = self._narrative_store()
        scope = store.open_encounter_for(user_id, conversation_id, archetype_id)
        if scope is None:
            return None
        closed = store.close_encounter_scope(
            user_id, scope["thread_id"], span_end_message_id=span_end_message_id
        )
        if closed is not None:
            self._run_synopsis_hook(store, user_id, closed)
        return closed

    def close_conversation_encounters(
        self,
        *,
        user_id: str,
        conversation_id: str,
        span_end_message_id: str,
        recovered: bool = False,
    ) -> list[dict[str, Any]]:
        """Close every open encounter a conversation holds (A5).

        The archive disposition is per-conversation while encounter
        scopes are per-(conversation, seat), so the disposition
        closes ALL seats' open scopes for the conversation — each
        through the existing ``close_encounter_scope``, never a
        parallel close path. The close fixes each scope's span end
        at the conversation's latest message and touches nothing
        else: the relationship (the continuing narrative) is not
        closed, unresolved material stays unresolved, no acceptance
        is established, and longer-lived threads stay live. A later
        capture for the conversation opens a NEW encounter within
        the same narrative (founder ruling, 2026-12-07).

        ``recovered`` is the caller's truth about this drive: True
        when it completes a close an earlier disposition act left
        owed (a re-drive of an already-archived conversation, the
        sweep's closeout discharge), False for the ordering act's
        own close. It is recorded on each scope this drive actually
        closes; scopes already closed are returned untouched, so a
        repeated drive changes nothing.
        """
        store = self._narrative_store()
        closed: list[dict[str, Any]] = []
        for scope in store.open_encounter_scopes_for_conversation(
            user_id, conversation_id
        ):
            row = store.close_encounter_scope(
                user_id,
                scope["thread_id"],
                span_end_message_id=span_end_message_id,
                recovered=recovered,
            )
            if row is not None:
                closed.append(row)
                self._run_synopsis_hook(store, user_id, row)
        return closed


@dataclass
class CloseoutPassResult:
    """What one closeout pass found and did (observability
    correction, founder ruling 2026-12-07)."""

    #: Conversations whose archive-ordered close was incomplete
    #: when the pass began, oldest debt first.
    owed: list[str] = field(default_factory=list)
    #: Encounter scopes this pass closed.
    closed_scopes: int = 0
    #: Conversations still owed when the pass ended.
    owed_remaining: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "owed": list(self.owed),
            "closed_scopes": self.closed_scopes,
            "owed_remaining": list(self.owed_remaining),
        }


def owed_closeout_conversations(
    store: NarrativeStore,
    user_id: str,
    archived_span_end: ArchivedSpanEnd,
) -> list[str]:
    """The standing owed set for encounter close-out.

    Derived fresh from authoritative state on every call — the
    synopsis owed-set pattern (``closed_scopes_without_synopsis``):
    the narrative store's open scopes crossed with the conversation
    store's archived dispositions, the latter read through the
    injected ``archived_span_end`` reader (the narrative package
    never imports the conversation store). A conversation is owed
    exactly when it stands archived and still holds an open
    encounter scope. Nothing is recorded to maintain this set; a
    completed close removes the conversation from it by the same
    derivation that found it.
    """
    owed: list[str] = []
    for conversation_id in store.open_encounter_scope_conversations(
        user_id
    ):
        if archived_span_end(user_id, conversation_id, None) is not None:
            owed.append(conversation_id)
    return owed


def run_closeout_pass(
    store: NarrativeStore,
    user_id: str,
    *,
    archived_span_end: ArchivedSpanEnd,
) -> CloseoutPassResult:
    """Discharge the user's owed encounter closes (observability
    correction, founder ruling 2026-12-07).

    The sweep's discharge of the closeout debt, on the synopsis
    discharge's pattern: the owed set is re-derived from the
    records, each owed conversation's open scopes are closed
    through the existing writer mechanism (span end at the
    conversation's latest message, as the ordering act's own close
    fixes it), and every scope closed here is recorded as a
    recovery — the disposition act that ordered it is an earlier,
    separate operation. Scopes closed by this pass owe their
    synopses to the synopsis stage in the usual way. A
    conversation whose span end cannot be read stays owed; the
    pass reports it in ``owed_remaining`` rather than closing it
    on a guessed span.
    """
    result = CloseoutPassResult()
    result.owed = owed_closeout_conversations(
        store, user_id, archived_span_end
    )
    writer = NotingCaptureWriter(store)
    for conversation_id in result.owed:
        span_end = archived_span_end(user_id, conversation_id, None)
        if not span_end:
            continue
        closed = writer.close_conversation_encounters(
            user_id=user_id,
            conversation_id=conversation_id,
            span_end_message_id=span_end,
            recovered=True,
        )
        result.closed_scopes += len(closed)
    result.owed_remaining = owed_closeout_conversations(
        store, user_id, archived_span_end
    )
    return result


def default_noting_writer(
    *,
    span_messages: Callable | None = None,
    archived_span_end: ArchivedSpanEnd | None = None,
) -> NotingCaptureWriter:
    """The production writer: a lazily-built NarrativeStore (the
    weaver_context_provider pattern — constructing the service never
    touches the narrative DB; the store opens on first capture).
    The synopsis floor's close-out locus is wired here when the
    assembly supplies a span reader (the narrative package never
    imports the conversation store, so the reader is injected —
    the sweep's provider discipline): the production generator
    checks consent itself and declines quietly when it cannot
    generate, leaving the sweep owed. Without a reader the
    close-out attempt is simply not wired and every encounter
    owes its synopsis to the sweep. The disposition reader
    (observability correction) is injected the same way: with it,
    capture completes an owed close before writing; without it,
    capture's scope resolution is unchanged."""
    generator = None
    if span_messages is not None:

        def generator(store, user_id, scope):  # noqa: F811
            return production_synopsis_generator(
                store, user_id, scope, span_messages=span_messages
            )

    return NotingCaptureWriter(
        synopsis_generator=generator,
        archived_span_end=archived_span_end,
    )


__all__ = [
    "HELD_NOTE_BOUND_DAYS",
    "ArchivedSpanEnd",
    "CloseoutPassResult",
    "NotingCaptureWriter",
    "default_noting_writer",
    "owed_closeout_conversations",
    "resolve_turn_event_id",
    "run_closeout_pass",
]

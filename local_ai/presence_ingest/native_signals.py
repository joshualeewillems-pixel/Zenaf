"""Native developmental signal preparation (founder ruling 2026-12-07 §5).

The ruling: "The restriction of personality-signal preparation to
imported exports is contrary to the long-term developmental purpose.
Connect native conversational and developmental material to the
existing governed signal-preparation mechanisms. Preserve original
evidence, author attribution, corrections, rejected interpretations,
unsuccessful expressions and longitudinal trajectories. Retention,
establishment, prompt-layer personality development and
weight-training eligibility remain independent. Do not initiate
weight training or presume additional consent."

What this module is: a governed path from the visitor's NATIVE
material — the narrative record their live conversations produced
(threads, readings, review verdicts, held notes) — into the SAME
TrainingSignal preparation the import path feeds. Prepared signals
are ordinary rows of the canonical store (kind
``native_development``), indistinguishable in shape and governance
from import-derived ones except that their provenance records their
native origin accurately. They are session-less first-party signals
(``session_id == ""``, ``actor`` is the owner) — the exact shape the
candidate-derivation sweep's ownership rule already scopes to a
user ("session-less first-party signals must carry the user as
their actor", personality/sweep.py).

What this module is NOT:

- Not distillation. No model is called and nothing is inferred:
  every signal restates one developmental event already on the
  narrative record (an interpretation proposed, endorsed, rejected,
  corrected; a seat's note held, kept, dismissed, corrected), with
  its evidence carried BY REFERENCE (the thread-evidence rows'
  SourceRefs, the note's evidence ref and cited message), never
  copied into a parallel store.
- Not establishment. Every prepared signal lands ``pending`` — the
  canonical review record is untouched. The machinery models five
  INDEPENDENT properties, never collapsed (founder directions
  2026-12-07 13:20 + 13:28 PT, autonomy-gates audit §6):
  (1) authorization to prepare/use material for personal
  development — the development authorization this module checks;
  (2) evidential support & provisional usefulness — the machinery's
  own structural bars; (3) explicit visitor confirmation — the
  per-signal pending/approved/rejected RECORD, not a gate on (4);
  (4) prompt-layer personalization eligibility = (1) + (2), NOT
  (3) — candidates may be proposed from pending or approved signals
  by the seed mechanism, which this module never calls; and
  (5) model-weight-training eligibility — separately authorized,
  conferred/marked by NOTHING here. Preparation itself requires
  only (1) and confers none of the others: retention (the material
  was already retained by the narrative store) and establishment
  (a reading's standing is whatever the review lifecycle says it
  is; preparing a signal from a merely proposed reading changes
  nothing) are likewise untouched.
- Not training, not publishing. Nothing here trains weights,
  proposes personality candidates, or publishes a profile. The
  signal -> candidate -> publish chain's later stages are governed
  separately and are not touched.

Consent — the development authorization (property (1) of the
five-property model above), read through the machinery's own
reader and failing closed:

- ``development_authorization_allowed`` (narrative consent leaf) —
  the ``steward_derivation`` flag AND a stored consent version of
  "permissions-v3", the revised authorization whose disclosure
  expressly covers preparation and prompt-layer personalization
  from native material. Grants recorded under permissions-v1/v2
  do NOT unlock preparation — fail-closed, never stretch an old
  grant by code alone. A closed authorization raises
  :class:`NativePreparationRefused` before any narrative record
  is read, and nothing is written. No consent is presumed,
  widened, or backfilled. (Before the 13:28 reconciliation this
  gate was the ``train:self`` identity scope; that scope remains
  the standing authorization for property (5), model-weight
  training eligibility, which preparation neither confers nor
  marks.)

Developmental events prepared, per thread (the ruling's fidelity
list, mapped onto the records that carry them):

- interpretation proposed — a reading in any status yields a
  ``reading_proposed`` signal (valence ``observed``): retained,
  un-established material is preparable exactly as established
  material is.
- interpretation endorsed / rejected — the visitor's verdict on a
  reading (its accepted / rejected status, keyed to the verdict-log
  row when one exists). A rejection prepares a signal ABOUT the
  rejection — the visitor's pushback is developmental data — with
  the rejected content carried labelled as rejected; it gains no
  standing (the signal is pending, its valence is ``rejected``).
- interpretation corrected — a superseded reading yields a
  ``reading_corrected`` signal (valence ``corrected``) whose
  correction_diff and context name the successor reading (via the
  change record that links them, when one exists), and whose
  ``supersedes`` points at the corrected reading's own proposed
  signal in the signal lineage.
- unsuccessful expressions — interpretations that never gained
  standing (readings still merely proposed; held notes the visitor
  dismissed) are prepared as themselves, above: offered-and-not-
  taken-up is a developmental fact, recorded, not laundered into
  endorsement.
- held notes — a seat's noted recognition or objection yields a
  ``note_recorded`` signal, plus its disposition when one exists:
  kept (``note_kept``, valence ``observed`` — keeping a note does
  not endorse its linked reading, per the noting modality ruling),
  dismissed (``note_dismissed``, valence ``rejected`` — a signal
  about the dismissal), corrected (``note_corrected``, valence
  ``corrected``, successor note named where the record resolves
  it).

Longitudinal trajectory: every signal's context carries its source
record's position in its thread's ordered developmental history
(readings + changes + notes by creation time — event_index of
event_total), the thread's identity and status, and the record's
own timestamps. A signal knows where in the story it sits, not
just the story's final state.

Idempotence: signal ids are deterministic
(``native:<record kind>:<record id>:<event key>``), and preparation
never rewrites an existing row — a signal id already in the store,
in ANY status, is skipped. Re-running preparation after a signal
was reviewed therefore cannot reset its status or rewrite its
content; new developmental events prepare as new signals.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from local_ai.identity.store import IdentityStore
from local_ai.narrative.consent import development_authorization_allowed
from local_ai.narrative.refs import SourceRef
from local_ai.narrative.store import NarrativeStore

from .schema import TrainingSignal
from .store import PresenceStore

#: The typed channel this preparation writes (schema.SignalKind).
NATIVE_SIGNAL_KIND = "native_development"

_ADAPTER = "presence_ingest.native_signals"

_SUMMARY_CAP = 500  # distill.py's summary discipline
_PAYLOAD_CAP = 2000  # distill.py's detail discipline


class NativePreparationRefused(RuntimeError):
    """The development authorization for native preparation is closed.

    Raised before any narrative material is read: the preparation
    fails closed and writes nothing.
    """


@dataclass
class NativePreparationResult:
    """The outcome of one preparation pass for one user."""

    user_id: str
    #: Signal ids newly written by this pass.
    prepared: list[str] = field(default_factory=list)
    #: Deterministic ids already present in the store (any status) —
    #: preparation never rewrites an existing signal.
    already_prepared: int = 0
    #: The consent gates consulted, as observed for this user.
    gates: dict[str, bool] = field(default_factory=dict)
    #: Source events withheld by the material-restriction gate
    #: (bounded C3+C4 carrier): material carrying ``no_training``
    #: is excluded from preparation regardless of the development
    #: authorization. Counted, never silent.
    restricted_exclusions: int = 0


# -- small helpers -----------------------------------------------------


def _ts_ms(iso: str | None, fallback_ms: int) -> int:
    """ISO timestamp -> epoch ms; unparseable falls back, never raises."""
    if not iso:
        return fallback_ms
    try:
        dt = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    except ValueError:
        return fallback_ms
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return int(dt.timestamp() * 1000)


def _author_role(author: str) -> str:
    """Attribution role for a narrative author value.

    Readings name their author as a seat id, "steward", or "user";
    held notes carry the seat's author/archetype the same way. A
    seat's statement is evidence of the SEAT's expression — the role
    is recorded so no downstream consumer can mistake it for the
    visitor's own words.
    """
    if author == "user":
        return "visitor"
    if author == "steward":
        return "steward"
    return "seat"


def _author_label(author: str) -> str:
    role = _author_role(author)
    if role == "visitor":
        return "The visitor"
    if role == "steward":
        return "The Steward"
    return f"Seat '{author}'"


def _reading_statement(reading: dict[str, Any] | None) -> str:
    """A one-line human statement of a structured reading.

    Readings are structured state (tensions / open_questions /
    milestones, plus free keys like a recognition note's
    "recognition" text). Prefer an explicit statement key; otherwise
    compose from the structured fields. Never invents content.
    """
    data = reading or {}
    for key in ("recognition", "statement", "summary", "text"):
        value = data.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    parts: list[str] = []
    for key, label in (
        ("tensions", "tension"),
        ("open_questions", "open question"),
        ("milestones", "milestone"),
    ):
        for item in data.get(key) or []:
            if isinstance(item, str) and item.strip():
                parts.append(f"{label}: {item.strip()}")
    return "; ".join(parts)


def _zone_for_thread(thread) -> str:
    """The signal zone for a thread's material.

    The thread's dominant strand (its recorded strand weights are
    the narrative layer's own topical placement, in the same strand
    vocabulary the seed mechanism maps zones from), else the
    thread's broad scope label, else "general".
    """
    weights = thread.strand_weights or {}
    if weights:
        # Deterministic: highest weight, ties broken by strand key.
        return sorted(weights.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]
    if thread.scope:
        return str(thread.scope)
    return "general"


def _truncate(text: str, cap: int) -> str:
    return text[:cap] if len(text) > cap else text


# -- signal construction -------------------------------------------------


@dataclass
class _Event:
    """One developmental event selected for preparation."""

    signal_id: str
    ts_ms: int
    layer: str
    valence: str
    summary: str
    payload: str = ""
    correction_diff: str | None = None
    supersedes: str | None = None
    context_ref: dict[str, Any] = field(default_factory=dict)
    provenance: dict[str, Any] = field(default_factory=dict)


def _thread_events(
    store: NarrativeStore,
    user_id: str,
    thread,
    *,
    now_ms: int,
) -> list[_Event]:
    """All preparable developmental events on one thread, in order."""
    readings = store.readings_for(user_id, thread.id)
    changes = store.changes_for(user_id, thread.id)
    notes = store.held_notes_for(user_id, thread.id, include_expired=True)
    evidence_rows = {row.id: row for row in store.evidence_for(user_id, thread.id)}
    verdicts = store.verdicts_for(user_id)

    # The thread's ordered developmental history — the trajectory
    # every signal is positioned within.
    history: list[tuple[str, str, str]] = sorted(
        [(r.created_at, "reading", r.id) for r in readings]
        + [(c.created_at, "change", c.id) for c in changes]
        + [(str(n.get("created_at") or ""), "note", str(n["id"])) for n in notes],
        key=lambda t: (t[0], t[1], t[2]),
    )
    position = {rid: i + 1 for i, (_, _, rid) in enumerate(history)}
    total = len(history)

    def verdict_for(kind: str, item_id: str, verdict: str):
        """The latest matching verdict-log row, or None."""
        matches = [
            v
            for v in verdicts
            if v.item_kind == kind and v.item_id == item_id and v.verdict == verdict
        ]
        return matches[-1] if matches else None

    def base_context(record_kind: str, record_id: str, record_created: str):
        return {
            "record_ref": {
                "store": "narrative",
                "kind": record_kind,
                "id": record_id,
            },
            "thread_id": thread.id,
            "thread_title": thread.title,
            "thread_status": thread.status,
            "trajectory": {
                "event_index": position.get(record_id),
                "event_total": total,
                "thread_created_at": thread.created_at,
                "record_created_at": record_created,
            },
        }

    def base_provenance(record_kind: str, record_id: str, author: str, event: str):
        return {
            "source": "native",
            "adapter": _ADAPTER,
            "origin": "native_conversation",
            "record_kind": record_kind,
            "record_id": record_id,
            "thread_id": thread.id,
            "author": author,
            "author_role": _author_role(author),
            "developmental_event": event,
            "gates": {
                "development_authorization": True,
                "steward_derivation": True,
            },
            "prepared_at_ms": now_ms,
        }

    events: list[_Event] = []

    # -- readings ------------------------------------------------------
    changes_by_prior = {c.prior_reading_id: c for c in changes if c.prior_reading_id}
    for reading in readings:
        statement = _reading_statement(reading.reading)
        payload = _truncate(json.dumps(reading.reading or {}, sort_keys=True), _PAYLOAD_CAP)
        source_refs = [
            {
                "kind": evidence_rows[row_id].ref_kind,
                "ref_id": evidence_rows[row_id].ref_id,
                "evidence_kind": evidence_rows[row_id].evidence_kind,
            }
            for row_id in (reading.evidence_refs or [])
            if row_id in evidence_rows
        ]
        label = _author_label(reading.author)
        title = thread.title or thread.id

        ctx = base_context("reading", reading.id, reading.created_at)
        ctx["source_refs"] = source_refs
        prov = base_provenance("reading", reading.id, reading.author, "reading_proposed")
        prov["record_status"] = reading.status
        events.append(
            _Event(
                signal_id=f"native:reading:{reading.id}:proposed",
                ts_ms=_ts_ms(reading.created_at, now_ms),
                layer="behavior",
                valence="observed",
                summary=_truncate(
                    f"{label} proposed an interpretation of '{title}'"
                    + (f": {statement}" if statement else ""),
                    _SUMMARY_CAP,
                ),
                payload=payload,
                context_ref=ctx,
                provenance=prov,
            )
        )

        if reading.status in ("accepted", "rejected"):
            verdict_name = "accepted" if reading.status == "accepted" else "rejected"
            row = verdict_for("reading", reading.id, verdict_name)
            event_key = f"verdict:{row.id}" if row else f"status:{reading.status}"
            ev_ctx = base_context("reading", reading.id, reading.created_at)
            ev_ctx["source_refs"] = source_refs
            if row:
                ev_ctx["verdict_id"] = row.id
            if reading.status == "accepted":
                ev_prov = base_provenance(
                    "reading", reading.id, reading.author, "reading_endorsed"
                )
                ev_prov["record_status"] = reading.status
                events.append(
                    _Event(
                        signal_id=f"native:reading:{reading.id}:{event_key}",
                        ts_ms=_ts_ms(row.created_at if row else reading.created_at, now_ms),
                        layer="behavior",
                        valence="endorsed",
                        summary=_truncate(
                            f"The visitor endorsed {label}'s interpretation "
                            f"of '{title}'"
                            + (f": {statement}" if statement else ""),
                            _SUMMARY_CAP,
                        ),
                        payload=payload,
                        context_ref=ev_ctx,
                        provenance=ev_prov,
                    )
                )
            else:
                ev_prov = base_provenance(
                    "reading", reading.id, reading.author, "reading_rejected"
                )
                ev_prov["record_status"] = reading.status
                events.append(
                    _Event(
                        signal_id=f"native:reading:{reading.id}:{event_key}",
                        ts_ms=_ts_ms(row.created_at if row else reading.created_at, now_ms),
                        layer="behavior",
                        valence="rejected",
                        # A signal ABOUT the rejection: the rejection is
                        # the developmental data. The rejected content
                        # is carried labelled, in the payload, and
                        # gains no standing — this signal is pending
                        # and its valence is the rejection itself.
                        summary=_truncate(
                            f"The visitor rejected {label}'s interpretation "
                            f"of '{title}'; the rejection is recorded as "
                            f"developmental data and the interpretation "
                            f"carries no standing",
                            _SUMMARY_CAP,
                        ),
                        payload=_truncate(
                            "Rejected interpretation (no standing): " + payload,
                            _PAYLOAD_CAP,
                        ),
                        context_ref=ev_ctx,
                        provenance=ev_prov,
                    )
                )

        if reading.status == "superseded":
            change = changes_by_prior.get(reading.id)
            successor_id = change.new_reading_id if change else None
            event_key = f"superseded:{change.id}" if change else "superseded:unlinked"
            ev_ctx = base_context("reading", reading.id, reading.created_at)
            ev_ctx["source_refs"] = source_refs
            ev_ctx["successor_reading_id"] = successor_id
            if change:
                ev_ctx["change_id"] = change.id
                ev_ctx["change_kind"] = change.kind
            ev_prov = base_provenance(
                "reading", reading.id, reading.author, "reading_corrected"
            )
            ev_prov["record_status"] = reading.status
            diff = {
                "prior_reading_id": reading.id,
                "successor_reading_id": successor_id,
                "change_id": change.id if change else None,
                "change_kind": change.kind if change else None,
            }
            events.append(
                _Event(
                    signal_id=f"native:reading:{reading.id}:{event_key}",
                    ts_ms=_ts_ms(change.created_at if change else reading.created_at, now_ms),
                    layer="guidance",
                    valence="corrected",
                    summary=_truncate(
                        f"{label}'s interpretation of '{title}' was "
                        f"corrected; the successor reading carries the "
                        f"trajectory forward"
                        + (f": {statement}" if statement else ""),
                        _SUMMARY_CAP,
                    ),
                    payload=payload,
                    correction_diff=json.dumps(diff, sort_keys=True),
                    # The signal-lineage link: this correction signal
                    # supersedes the corrected reading's own proposed
                    # signal — the same `supersedes` field the
                    # envelope already carries.
                    supersedes=f"native:reading:{reading.id}:proposed",
                    context_ref=ev_ctx,
                    provenance=ev_prov,
                )
            )

    # -- held notes ------------------------------------------------------
    for note in notes:
        note_id = str(note["id"])
        author = str(note.get("author") or note.get("archetype_id") or "steward")
        statement = str(note.get("statement") or "")
        status = str(note.get("status") or "held")
        kind = str(note.get("kind") or "")
        label = _author_label(author)
        title = thread.title or thread.id

        note_refs: list[dict[str, str]] = []
        if note.get("evidence_ref_kind") and note.get("evidence_ref_id"):
            # The held-note row keeps the ref's kind and id (its
            # evidence_kind is not a stored column); reconstruct
            # through SourceRef itself so the carried dict is a
            # well-formed ref or is not carried at all.
            try:
                note_refs.append(
                    SourceRef(
                        kind=str(note["evidence_ref_kind"]),
                        ref_id=str(note["evidence_ref_id"]),
                    ).to_dict()
                )
            except ValueError:
                pass

        def note_context() -> dict[str, Any]:
            ctx = base_context("note", note_id, str(note.get("created_at") or ""))
            ctx["source_refs"] = note_refs
            if note.get("conversation_id"):
                ctx["conversation_ref"] = {
                    "conversation_id": note.get("conversation_id"),
                    "message_id": note.get("cited_message_id"),
                    "source_user_message_id": note.get("source_user_message_id"),
                    "source_reply_message_id": note.get("source_reply_message_id"),
                }
            if note.get("reading_id"):
                ctx["linked_reading_id"] = note["reading_id"]
            return ctx

        def note_provenance(event: str) -> dict[str, Any]:
            prov = base_provenance("note", note_id, author, event)
            prov["record_status"] = status
            prov["note_kind"] = kind
            return prov

        events.append(
            _Event(
                signal_id=f"native:note:{note_id}:noted",
                ts_ms=_ts_ms(str(note.get("created_at") or ""), now_ms),
                layer="behavior",
                valence="observed",
                summary=_truncate(
                    f"{label} noted a {kind or 'point'} on '{title}'"
                    + (f": {statement}" if statement else ""),
                    _SUMMARY_CAP,
                ),
                payload=_truncate(statement, _PAYLOAD_CAP),
                context_ref=note_context(),
                provenance=note_provenance("note_recorded"),
            )
        )

        if status == "kept":
            row = verdict_for("note", note_id, "accepted")
            event_key = f"verdict:{row.id}" if row else "status:kept"
            prov = note_provenance("note_kept")
            events.append(
                _Event(
                    signal_id=f"native:note:{note_id}:{event_key}",
                    ts_ms=_ts_ms(row.created_at if row else str(note.get("created_at") or ""), now_ms),
                    layer="behavior",
                    # Kept is retention of the material, NOT endorsement
                    # of its interpretation (noting modality ruling):
                    # the linked reading keeps its own standing, and
                    # this signal records the keeping as observed.
                    valence="observed",
                    summary=_truncate(
                        f"The visitor kept {label}'s noted {kind or 'point'} "
                        f"on '{title}' as material; the note's "
                        f"interpretation keeps its own standing"
                        + (f": {statement}" if statement else ""),
                        _SUMMARY_CAP,
                    ),
                    payload=_truncate(statement, _PAYLOAD_CAP),
                    context_ref=note_context(),
                    provenance=prov,
                )
            )
        elif status == "dismissed":
            row = verdict_for("note", note_id, "rejected")
            event_key = f"verdict:{row.id}" if row else "status:dismissed"
            prov = note_provenance("note_dismissed")
            events.append(
                _Event(
                    signal_id=f"native:note:{note_id}:{event_key}",
                    ts_ms=_ts_ms(row.created_at if row else str(note.get("created_at") or ""), now_ms),
                    layer="behavior",
                    valence="rejected",
                    summary=_truncate(
                        f"The visitor dismissed {label}'s noted "
                        f"{kind or 'point'} on '{title}'; the dismissal "
                        f"is recorded as developmental data and the "
                        f"interpretation is withdrawn",
                        _SUMMARY_CAP,
                    ),
                    payload=_truncate(
                        "Dismissed note (interpretation withdrawn): " + statement,
                        _PAYLOAD_CAP,
                    ),
                    context_ref=note_context(),
                    provenance=prov,
                )
            )
        elif status == "superseded":
            row = verdict_for("note", note_id, "corrected")
            event_key = f"verdict:{row.id}" if row else "status:superseded"
            # The successor note: same encounter thread, same cited
            # message, created after the original (correct_held_note
            # carries the cited message and evidence ref forward).
            successors = [
                n
                for n in notes
                if str(n["id"]) != note_id
                and n.get("cited_message_id") == note.get("cited_message_id")
                and str(n.get("created_at") or "") > str(note.get("created_at") or "")
            ]
            successor = (
                sorted(successors, key=lambda n: (str(n.get("created_at") or ""), str(n["id"])))[
                    0
                ]
                if successors
                else None
            )
            successor_id = str(successor["id"]) if successor else None
            ctx = note_context()
            ctx["successor_note_id"] = successor_id
            if successor is not None and successor.get("reading_id"):
                ctx["successor_reading_id"] = successor["reading_id"]
            prov = note_provenance("note_corrected")
            diff = {
                "prior_note_id": note_id,
                "successor_note_id": successor_id,
                "prior_statement": statement,
                "corrected_statement": (
                    str(successor.get("statement") or "") if successor else None
                ),
            }
            events.append(
                _Event(
                    signal_id=f"native:note:{note_id}:{event_key}",
                    ts_ms=_ts_ms(row.created_at if row else str(note.get("created_at") or ""), now_ms),
                    layer="guidance",
                    valence="corrected",
                    summary=_truncate(
                        f"{label}'s noted {kind or 'point'} on '{title}' "
                        f"was corrected; the successor note carries "
                        f"the trajectory forward",
                        _SUMMARY_CAP,
                    ),
                    payload=_truncate(statement, _PAYLOAD_CAP),
                    correction_diff=json.dumps(diff, sort_keys=True),
                    supersedes=f"native:note:{note_id}:noted",
                    context_ref=ctx,
                    provenance=prov,
                )
            )

    return events


# -- the preparation pass ---------------------------------------------------


def prepare_native_signals(
    user_id: str,
    *,
    narrative_store: NarrativeStore | None = None,
    signals_store: PresenceStore | None = None,
    identity_store: IdentityStore | None = None,
    consent_connection=None,
) -> NativePreparationResult:
    """Prepare TrainingSignals from one user's native narrative record.

    Gate: the development authorization (property (1)), fail-closed
    through the consent leaf's own reader
    (``development_authorization_allowed`` — steward_derivation flag
    AND consent version "permissions-v3", account not closing).
    Closed raises NativePreparationRefused before any narrative
    record is read, and nothing is written. Prepared signals land
    ``pending`` in the canonical store; ids already present (any
    status) are never rewritten.

    ``consent_connection`` is the injectable permissions connection
    the consent readers accept (tests pass a tmp permissions
    database); production omits it and the reader uses the
    vision-execution connection, exactly as everywhere else.
    ``identity_store`` is accepted for signature compatibility with
    pre-reconciliation callers and is no longer consulted: the
    ``train:self`` scope no longer gates preparation (it remains
    the property-(5) weight-training authorization).
    """
    if not user_id:
        raise NativePreparationRefused("native preparation needs a user id")

    # The development authorization — the consent under which the
    # narrative material was derived AND whose v3 disclosure covers
    # preparing it into signals. Read-only, fail-closed; closed
    # means no read at all.
    if not development_authorization_allowed(
        user_id, connection=consent_connection
    ):
        raise NativePreparationRefused(
            "development authorization is closed for this user; "
            "native preparation reads no narrative material"
        )

    nstore = narrative_store or NarrativeStore()
    sstore = signals_store or PresenceStore()
    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)

    result = NativePreparationResult(
        user_id=user_id,
        gates={
            "development_authorization": True,
            "steward_derivation": True,
        },
    )
    fresh: list[TrainingSignal] = []
    for thread in nstore.threads_for(user_id, limit=None):
        # Material-restriction gate (bounded C3+C4 carrier): the
        # thread's standing restriction state is the composition of
        # its material's restrictions. Material carrying
        # ``no_training`` is excluded from preparation REGARDLESS
        # of the development authorization above — the user's
        # general grant governs whether preparation may run for
        # them at all; the material's own restriction governs
        # whether THIS material may be prepared. Exclusions are
        # counted on the result, never silent. (``train:self``
        # remains the separate property-(5) weight-training
        # authorization and is neither consulted nor conferred
        # here, exactly as before.)
        thread_state = nstore.thread_restriction_state(user_id, thread.id)
        thread_events = _thread_events(nstore, user_id, thread, now_ms=now_ms)
        if thread_state.blocks_training:
            result.restricted_exclusions += len(thread_events)
            continue
        for event in thread_events:
            if sstore.get_signal(event.signal_id) is not None:
                result.already_prepared += 1
                continue
            fresh.append(
                TrainingSignal(
                    signal_id=event.signal_id,
                    ts_ms=event.ts_ms,
                    layer=event.layer,  # type: ignore[arg-type]
                    zone=_zone_for_thread(thread),
                    actor=user_id,
                    summary=event.summary,
                    context_ref=event.context_ref,
                    payload_redacted=event.payload,
                    valence=event.valence,  # type: ignore[arg-type]
                    correction_diff=event.correction_diff,
                    kind=NATIVE_SIGNAL_KIND,
                    provenance=event.provenance,
                    supersedes=event.supersedes,
                    # The signal inherits its source material's
                    # restriction state: restrictions follow the
                    # material into the signal store.
                    restrictions=thread_state.to_envelope(),
                    # Preparation is not approval: the canonical
                    # review gate decides standing, later, as its
                    # own act — exactly as distilled candidates land.
                    status="pending",
                    session_id="",
                )
            )
            result.prepared.append(event.signal_id)
    if fresh:
        sstore.save_candidate_signals(fresh)
    return result

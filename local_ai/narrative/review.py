"""Steward-proposal review items + verdicts (addendum §4.1).

The review layer's discipline, extended — not a parallel system.
Claim verdicts (agent routes) use the vocabulary accepted /
corrected / explained / rejected / unresolved, mutate a standing
record, and log a feedback signal. Steward review verdicts use the
same shape: accepted / rejected / unresolved, mutate the proposal
row through the store's existing transitions, and append to the
verdict log (the audit trail and the proposal-precision source).

Review surfaces (base plan §6.1 default — audit recommendation
(c)): queue cards for births and fittings, thread notes for
changes. Readings, as proposal items needing an explicit verdict
like births and fittings, surface as queue cards.

Verdict mapping (existing store transitions only, nothing new):

- birth (nascent thread, origin ``steward_proposal``):
  accept → ``active``; reject → ``archived`` (terminal; retired
  requires a retirement reason a verdict rejection does not
  supply); unresolved → no transition, verdict logged.
- reading (``proposed``, author ``steward``):
  accept → ``accept_reading`` (supersedes sibling proposals per
  existing behavior); reject → ``reject_reading``.
- change (``proposed``; changes are steward-recorded by
  construction, no author field): accept → ``confirmed``;
  reject → ``dismissed``.
- fitting (``proposed``/``offered``, ``proposed_by`` steward):
  accept → ``accepted``; reject → ``rejected``.
- revision (Phase 6 schedule version, ``in_review``):
  accept → ``accepted`` (prior accepted version, if any, becomes
  ``superseded``; the accepted version is the artifact's
  deliverable); reject → ``rejected`` (terminal; the row stays).
  Unresolved → no transition, version stays in review.
- oversight (Phase 7 oversight proposal, ``proposed``):
  accept → ``confirmed`` (a confirmed OBSERVATION — no thread,
  reading, or branch state changes, because oversight never
  commands); reject → ``dismissed``.
- correspondence (Phase 7 correspondence, ``proposed``):
  accept → ``user_accepted`` (the user alone accepts; seat
  responses never move this status); reject → ``rejected``.
- reconsideration (Phase 7 reading reconsideration, ``proposed``):
  accept → ``affirmed`` (the reading stays accepted and is
  open for revision; the reading row itself is never edited);
  reject → ``dismissed`` (candidacy cleared, reading stands).
  Unresolved → no transition for all three new kinds.
- diagnosis (Stage 2; a Vision Execution temporal diagnosis
  proposal, latest version per project, in state ``pending``
  or ``approved`` — NOT a narrative proposal row):
  accept → the diagnosis lifecycle's own transitions
  (``pending`` → approve; ``approved`` → establish);
  reject → withdraw (pending/approved only, which is exactly
  why ``partially_established`` never appears in this queue:
  it has no withdraw path, so a reject could not be honoured);
  unresolved → no transition. Verdicts dispatch to
  ``local_ai/vision_execution/temporal_diagnosis``; the
  narrative rejection-dismissal write does not apply (it
  targets narrative thread proposals), but the verdict log
  records diagnosis verdicts like every other kind.
- note (noting -> inbox, audit Domain 2 C3; a held note from
  ``NarrativeStore.held_notes``, status ``held`` and unexpired —
  NOT a steward-authored proposal row): the ruled
  noting-producer hybrid lands every note as a proposal in this
  queue, never auto-kept, with the seat's interpretation
  (``statement``) and the visitor's verbatim words
  (``evidence_quote``, resolved live from the note's evidence
  ref) as SEPARATE payload fields. DISPOSITION SEMANTICS
  (founder ruling 2026-12-07, answering consensus sitting Q2 —
  a verdict must have a functional consequence for subsequent
  intelligence, not merely change the note's label):

  * accepted → the note becomes ``kept`` and stays ELIGIBLE for
    the existing expression paths that consume comparable
    material (the pencil reads held+kept notes; the obligation
    gate gathers held+kept note subjects), gated by the same
    consent/provenance/standing checks those paths already
    apply. Acceptance does NOT accept the linked reading: the
    reading stays a seat-authored PROPOSAL, because acceptance
    preserves the material's nature — a kept recognition is
    still the seat's own words, a kept question still a
    question, an acknowledged objection still an objection,
    never an established conclusion.
  * rejected → the note becomes ``dismissed`` AND the dismissal
    has consequences: the note's linked reading, if still
    proposed, is rejected through the existing transition (so
    every currency-based expression path — pencil, facts layer,
    obligation gate — withdraws the interpretation from
    affirmative conversational use), and a ``note`` dismissal is
    recorded in dismissal memory over the note's kind +
    statement on its cited evidence, so the equivalent
    interpretation is not reproposed on unchanged grounds
    (capture consults it). Dismissal erases nothing: the
    verbatim evidence rows stay, and unrelated readings/notes
    on other grounds are untouched.
  * unresolved → back to ``held`` (recorded, no other
    transition); the material remains unresolved and
    reconsideration stays available — a verdicted-held note is
    exempt from the expiry bound (see the store).
  * corrected (notes only, via ``correct_note``): a successor
    note (and, for a recognition, a successor reading) is
    established over the same evidence; the original becomes
    ``superseded`` and stays in the trajectory; the verdict log
    records ``corrected`` against the original.

Durability note, stated honestly: a decided proposal never
reappears as pending — rejected/accepted statuses are terminal in
the store — and the verdict log is durable. Rejections ALSO write
derivation dismissal memory where a dismissal kind exists for the
proposal (the later-phase wiring, built 2026-11-25 under the
founder's durable-rejection standard): a rejected birth records a
``thread_birth`` dismissal and a rejected change records an
``extension`` dismissal, each over the proposal's own evidence
fingerprint — the same content-addressed signature derivation
consults before proposing (``is_dismissed`` in derive_batch). So
the identical evidence cannot be re-proposed as an equivalent
birth/extension after rejection, while genuinely new evidence
produces a different signature and is never barred, and
visitor-initiated paths consult no dismissal state at all.
Correspondences and fittings gained dismissal kinds in the
coverage increment (2026-11-25, Consultation 1 disposition): a
rejected correspondence records a ``correspondence`` dismissal
over the relation it proposed between its threads on its cited
evidence, and a rejected fitting records a ``fitting`` dismissal
over its lens placement on its cited evidence — the signatures
recognition consults at its proposal-write path (``is_dismissed``
in propose_all). Notes gained a dismissal kind under the
founder's noting disposition ruling (2026-12-07): a rejected
note records a ``note`` dismissal over the note's kind +
statement on its cited evidence, consulted by the noting
capture writer before a note lands (see ``_apply_note_verdict``
and ``note_signature_from_fields``). Readings (deferred — interpretation-equivalence
is not reliable in the current representation), revisions,
oversight proposals (no interpretive dismissal kind — a system
condition, not an interpretation), and reconsiderations have no
dismissal kind in DISMISSAL_KINDS and write nothing. The
dismissal write is failure-isolated: it runs after the transition
and the verdict log, and a failure is logged, never raised — the
verdict has landed either way.

Point-in-time preservation (non-foreclosure, Phase 1 only):
this module implements NO snapshot capture and NO abstention
storage. What it preserves is the ABILITY to attach an
immutable, point-in-time evidence manifest to a proposal later,
without changing any Phase 1 contract:

* Proposals carry stable identities (store id) and creation
  timestamps, and their content — including their generation-
  time evidence_refs — is immutable. Evidence rows themselves
  are insert-only (only the entity_ref annotation is ever
  updated, and it records identity, not content), so a
  proposal's evidence_refs are the set available when it was
  generated, while those rows are retained.
* Timestamps + references alone do NOT reproduce what was
  seen: evidence rows cascade away when their thread is
  deleted. A future manifest must therefore store frozen
  evidence CONTENT, not references. The attachment point is
  the proposal's (item_kind, item_id) pair, which is stable
  and already the verdict log's key; manifest rows would be
  append-only (never updated — a correction is a new row)
  and would follow their proposal on deletion, exactly as
  verdict rows do (store.py delete_thread / clear cascades).
  Immutable here means unchanged while retained, NOT
  undeletable: deleting the proposal deletes its manifest.
* Verdicts remain separate from proposal content (the verdict
  log references proposals; it never embeds or edits them),
  so a manifest attached to a proposal stays readable
  regardless of later verdicts.
* Abstention needs no proposal: decline writes nothing in
  Phase 1, and non-proposal records already exist
  (assessments, flags, verdicts, dismissals), so a future
  abstention event can be its own record keyed by thread or
  assessment without ever becoming a narrative proposal —
  and it would never appear in this review surface unless
  explicitly wired.
* Deletion and consent revocation stay enforceable: verdict
  rows follow their items, assessments and flags follow
  their threads (delete_thread cascades; clear sweeps
  verdict rows for directly-deleted readings), and consent
  is re-validated on every coordination call, so no stored
  record grants future access.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from .currency import derive_currency
from .derivation import (
    birth_signature_from_keys,
    correspondence_signature_from_fields,
    dismiss_proposal,
    extension_signature_from_keys,
    fitting_signature_from_keys,
    note_signature_from_fields,
)
from .noting import HELD_NOTE_BOUND_DAYS
from .store import NarrativeStore

logger = logging.getLogger(__name__)

# Phase 6: schedule revisions are review items too — a version in
# review is a steward proposal awaiting a verdict, exactly like a
# birth, reading, change, or fitting. This is the schedule's
# review step running through the Phase 1 wiring, not a parallel
# system: revisions appear in GET /steward/review and take verdicts
# through the existing routes. No other Phase 1 semantics change.
# Phase 7: oversight proposals, correspondences, and reading
# reconsiderations route through the same machinery (store.py
# record_review_verdict's kind tuple must match ITEM_KINDS).
ITEM_KINDS: tuple[str, ...] = (
    "birth", "reading", "change", "fitting", "revision",
    "oversight", "correspondence", "reconsideration", "diagnosis",
    "note",
)
VERDICTS: tuple[str, ...] = ("accepted", "rejected", "unresolved")

#: Review surface per item kind (base plan §6.1 default).
SURFACE_BY_KIND: dict[str, str] = {
    "birth": "queue_card",
    "reading": "queue_card",
    "fitting": "queue_card",
    "change": "thread_note",
    "revision": "queue_card",
    "oversight": "queue_card",
    "correspondence": "queue_card",
    "reconsideration": "queue_card",
    "diagnosis": "queue_card",
    "note": "queue_card",
}


@dataclass(frozen=True)
class ReviewItem:
    """One steward proposal as a review item."""

    item_id: str  # "birth:<thread_id>" etc.
    item_kind: str
    thread_id: str
    surface: str  # queue_card | thread_note
    status: str
    title: str
    payload: dict


def _item_id(kind: str, row_id: str) -> str:
    return f"{kind}:{row_id}"


def _parse_item_id(item_id: str) -> tuple[str, str]:
    kind, sep, row_id = item_id.partition(":")
    if not sep or kind not in ITEM_KINDS or not row_id:
        raise ValueError(f"unknown review item: {item_id!r}")
    return kind, row_id


def _note_evidence_quote(note: dict) -> str | None:
    """Resolve one held note's verbatim evidence quote, or None.

    The note row carries only a reference (``evidence_ref_kind`` /
    ``evidence_ref_id``) to the visitor's words — never a copy.
    Resolution reuses the existing evidence machinery: the pencil
    channel's event resolver (``_resolve_event_evidence_text`` in
    context.py) as the live fetch, and ``evidence_access``'
    durability determination + :class:`EvidenceEnvelope` as the
    carrier shape. Only ``event`` refs have a live resolver; any
    other ref kind, an unresolvable event, or any failure yields
    None (fail-soft: the proposal still enumerates, with no quote
    field content) — evidence is never invented.
    """
    ref_kind = note.get("evidence_ref_kind")
    ref_id = note.get("evidence_ref_id")
    if ref_kind != "event" or not ref_id:
        return None
    try:
        from .context import _resolve_event_evidence_text
        from .evidence_access import EvidenceEnvelope, determine_durability

        outcome = determine_durability(
            source_ids=(str(ref_id),),
            live_fetch=lambda: _resolve_event_evidence_text(str(ref_id)),
        )
        if outcome.content is None:
            return None
        envelope = EvidenceEnvelope(
            source_system=f"narrative:{ref_kind}",
            source_ids=outcome.source_ids,
            speaker_or_author="user",
            timestamp=str(note.get("created_at") or ""),
            form=(
                "verbatim"
                if outcome.durability == "RETRIEVABLE"
                else "quoted"
            ),
            durability=outcome.durability,
            content=outcome.content,
            stored_type_text=None,
            about_target=str(
                note.get("thread_id") or note.get("conversation_id") or ""
            ),
        )
        return envelope.content
    except Exception:
        logger.exception(
            "review: held-note evidence resolution failed for note %s",
            note.get("id"),
        )
        return None


def pending_review_items(store: NarrativeStore, user_id: str) -> list[ReviewItem]:
    """All undecided steward proposals for a user, oldest first
    within each kind.

    Only steward proposals appear: births with origin
    ``steward_proposal``, readings authored by ``steward``,
    steward-recorded changes, and fittings proposed by
    ``steward``. User-declared threads and user/seat-authored
    readings never appear here — they are not steward proposals
    awaiting a verdict. Phase 7 kinds (oversight,
    correspondence, reconsideration) append after the
    thread-scoped items, oldest first within each kind.
    """
    items: list[ReviewItem] = []
    threads = store.threads_for(user_id, status="nascent", limit=None)
    for thread in threads:
        if thread.origin != "steward_proposal":
            continue
        items.append(
            ReviewItem(
                item_id=_item_id("birth", thread.id),
                item_kind="birth",
                thread_id=thread.id,
                surface=SURFACE_BY_KIND["birth"],
                status=thread.status,
                title=thread.title,
                payload={
                    "scope": thread.scope,
                    "origin": thread.origin,
                    "strand_weights": thread.strand_weights or {},
                },
            )
        )
    # All threads (not just nascent): a live thread can carry new
    # proposed readings, changes, and fittings.
    for thread in store.threads_for(user_id, limit=None):
        # Phase 1A (organic currency): reading items carry their
        # derived currency so a retired interpretation is labeled
        # as history in the queue, never silently actionable as if
        # current. Verdict behavior is unchanged.
        thread_changes = store.changes_for(user_id, thread.id)
        currency = derive_currency(
            thread, store.readings_for(user_id, thread.id), thread_changes
        )
        for reading in store.readings_for(
            user_id, thread.id, status="proposed"
        ):
            if reading.author != "steward":
                continue
            items.append(
                ReviewItem(
                    item_id=_item_id("reading", reading.id),
                    item_kind="reading",
                    thread_id=thread.id,
                    surface=SURFACE_BY_KIND["reading"],
                    status=reading.status,
                    title=thread.title,
                    payload={
                        "reading": reading.reading or {},
                        "scales": reading.scales or [],
                        "evidence_refs": reading.evidence_refs or [],
                        "currency": currency[reading.id].to_dict(),
                    },
                )
            )
        for change in thread_changes:
            if change.status != "proposed":
                continue
            items.append(
                ReviewItem(
                    item_id=_item_id("change", change.id),
                    item_kind="change",
                    thread_id=thread.id,
                    surface=SURFACE_BY_KIND["change"],
                    status=change.status,
                    title=thread.title,
                    payload={
                        "kind": change.kind,
                        "prior_reading_id": change.prior_reading_id,
                        "new_reading_id": change.new_reading_id,
                        "evidence_refs": change.evidence_refs or [],
                        # Phase 3: retirement basis travels with
                        # the proposal so the verdict surface shows
                        # WHY the story is proposed to end.
                        "reason": change.reason,
                        "successor_thread_id": change.successor_thread_id,
                        "absence_window_days": change.absence_window_days,
                        "absence_last_evidence_at": (
                            change.absence_last_evidence_at
                        ),
                    },
                )
            )
        for fitting in store.fittings_for(user_id, thread.id):
            if fitting.status not in ("proposed", "offered"):
                continue
            if fitting.proposed_by != "steward":
                continue
            items.append(
                ReviewItem(
                    item_id=_item_id("fitting", fitting.id),
                    item_kind="fitting",
                    thread_id=thread.id,
                    surface=SURFACE_BY_KIND["fitting"],
                    status=fitting.status,
                    title=thread.title,
                    payload={
                        "lens_id": fitting.lens_id,
                        "proposed_by": fitting.proposed_by,
                        "evidence_refs": fitting.evidence_refs or [],
                    },
                )
            )
        # Phase 6: schedule revisions in review. Only versions
        # with status "in_review" are pending: a merely proposed
        # version has not entered the review step yet, and the
        # submit gate (store.submit_artifact_version_for_review)
        # is what moves it here. Accepted, rejected, and
        # superseded versions are terminal history, never pending.
        for artifact in store.artifacts_for(user_id, thread_id=thread.id):
            for version in store.artifact_versions(
                user_id, artifact.id
            ):
                if version.status != "in_review":
                    continue
                items.append(
                    ReviewItem(
                        item_id=_item_id("revision", version.id),
                        item_kind="revision",
                        thread_id=thread.id,
                        surface=SURFACE_BY_KIND["revision"],
                        status=version.status,
                        title=artifact.title,
                        payload={
                            "artifact_id": artifact.id,
                            "version_no": version.version_no,
                            "content": dict(version.content),
                            "evidence_refs": version.evidence_refs or [],
                            "reading_ids": version.reading_ids or [],
                            "lens_id": version.lens_id,
                            "created_by": version.created_by,
                            "involvement": {
                                "user_authored_units": (
                                    version.user_authored_units
                                ),
                                "user_edited_units": (
                                    version.user_edited_units
                                ),
                                "synthesized_units": (
                                    version.synthesized_units
                                ),
                                "user_share": version.user_share,
                            },
                        },
                    )
                )
    # Phase 7: oversight proposals, correspondences, and
    # reconsiderations are review items through this same
    # enumeration — no parallel surface. Oversight items are
    # thread-scoped; correspondences cite threads (listed
    # under their first cited thread for display; the item
    # itself carries all cited threads); reconsiderations
    # are thread-scoped via their reading's thread.
    for proposal in store.oversight_proposals_for(
        user_id, status="proposed"
    ):
        thread = store.get_thread(user_id, proposal.thread_id)
        items.append(
            ReviewItem(
                item_id=_item_id("oversight", proposal.id),
                item_kind="oversight",
                thread_id=proposal.thread_id,
                surface=SURFACE_BY_KIND["oversight"],
                status=proposal.status,
                title=thread.title if thread else "",
                payload={
                    "kind": proposal.kind,
                    "reason": proposal.reason,
                    "detail": dict(proposal.detail or {}),
                },
            )
        )
    for corr in store.correspondences_for(user_id, status="proposed"):
        first_thread = corr.thread_ids[0] if corr.thread_ids else ""
        thread = (
            store.get_thread(user_id, first_thread)
            if first_thread
            else None
        )
        items.append(
            ReviewItem(
                item_id=_item_id("correspondence", corr.id),
                item_kind="correspondence",
                thread_id=first_thread,
                surface=SURFACE_BY_KIND["correspondence"],
                status=corr.status,
                title=thread.title if thread else "",
                payload={
                    "thread_ids": list(corr.thread_ids or []),
                    "evidence_refs": list(corr.evidence_refs or []),
                    "structural_tension": corr.structural_tension,
                    "proposed_relationship": corr.proposed_relationship,
                    "candidate_metaphor": corr.candidate_metaphor,
                    "mapping": dict(corr.mapping or {}),
                    "limitations": corr.limitations,
                },
            )
        )
    for item_row in store.reconsiderations_for(
        user_id, status="proposed"
    ):
        thread = store.get_thread(user_id, item_row.thread_id)
        items.append(
            ReviewItem(
                item_id=_item_id("reconsideration", item_row.id),
                item_kind="reconsideration",
                thread_id=item_row.thread_id,
                surface=SURFACE_BY_KIND["reconsideration"],
                status=item_row.status,
                title=thread.title if thread else "",
                payload={
                    "reading_id": item_row.reading_id,
                    "reason": item_row.reason,
                },
            )
        )
    # Stage 2: temporal diagnosis proposals (Vision Execution)
    # append after the narrative items — the latest proposal per
    # project, in a state a verdict can act on (pending /
    # approved). The VE read is fail-soft: a failure there must
    # never take down the narrative queue, which is this
    # surface's primary content, so the whole block is isolated
    # and logged, following this module's failure-isolation
    # convention for secondary writes (the dismissal write).
    try:
        from local_ai.vision_execution import temporal_diagnosis

        proposals = (
            temporal_diagnosis.list_reviewable_diagnosis_proposals(user_id)
        )
    except Exception:
        logger.exception(
            "review: diagnosis enumeration failed for user %s; "
            "returning the narrative queue alone",
            user_id,
        )
        proposals = []
    for proposal in proposals:
        diagnosis = proposal.get("diagnosis") or {}
        project_id = str(proposal.get("project_id") or "")
        project_title = str(
            (diagnosis.get("goal") or {}).get("title") or ""
        )
        items.append(
            ReviewItem(
                item_id=_item_id("diagnosis", str(proposal["id"])),
                item_kind="diagnosis",
                thread_id=project_id,
                surface=SURFACE_BY_KIND["diagnosis"],
                status=str(proposal.get("state") or ""),
                title=(
                    f"Diagnosis for {project_title}"
                    if project_title
                    else "Diagnosis"
                ),
                payload={
                    "project_id": project_id,
                    "project_title": project_title,
                    "version": proposal.get("version"),
                    "state": proposal.get("state"),
                    "diagnosis_kind": diagnosis.get("kind"),
                    "has_arrangement": bool(proposal.get("arrangement")),
                },
            )
        )
    # Noting -> inbox (audit Domain 2 C3): live held notes append
    # after the diagnosis items as "note" proposals. The held-note
    # read is fail-soft, like the diagnosis read above: a failure
    # there must never take down the rest of the queue.
    # ``held_notes_for`` already excludes decided and past-bound
    # rows by default, so expired notes never enumerate and
    # decided notes leave the queue. The payload keeps the seat's
    # interpretation (``statement``) and the visitor's verbatim
    # words (``evidence_quote``) as SEPARATE fields, mirroring
    # the store's separation — the quote is resolved live from
    # the note's evidence ref, never copied into the note row.
    try:
        held_notes = store.held_notes_for(user_id)
    except Exception:
        logger.exception(
            "review: held-note enumeration failed for user %s; "
            "returning the rest of the queue alone",
            user_id,
        )
        held_notes = []
    for note in held_notes:
        thread = store.get_thread(user_id, str(note.get("thread_id") or ""))
        items.append(
            ReviewItem(
                item_id=_item_id("note", str(note["id"])),
                item_kind="note",
                thread_id=str(note.get("thread_id") or ""),
                surface=SURFACE_BY_KIND["note"],
                status=str(note.get("status") or "held"),
                title=thread.title if thread else "Noted moment",
                payload={
                    "kind": note.get("kind"),
                    "statement": note.get("statement") or "",
                    "evidence_quote": _note_evidence_quote(note),
                    "author": note.get("author") or "",
                    "archetype_id": note.get("archetype_id") or "",
                    "conversation_id": note.get("conversation_id") or "",
                    "cited_message_id": note.get("cited_message_id"),
                    "reading_id": note.get("reading_id"),
                    "created_at": note.get("created_at"),
                    "expires_at": note.get("expires_at"),
                },
            )
        )
    return items


def _find_pending(
    store: NarrativeStore, user_id: str, kind: str, row_id: str
) -> ReviewItem:
    """Locate one pending item, or raise ValueError."""
    for item in pending_review_items(store, user_id):
        if item.item_kind == kind and item.item_id == _item_id(kind, row_id):
            return item
    raise ValueError(f"no pending review item: {kind}:{row_id}")


def _birth_dismissal_signature(
    store: NarrativeStore, user_id: str, thread_id: str
) -> str | None:
    """The founding evidence fingerprint of a birth proposal.

    Sources, in exactness order — each is the fingerprint
    derivation itself proposed over:

    1. The thread's records-first deferred-prose row for the
       birth, which stores the exact ``evidence_signature``
       derivation computed over the founding cluster.
    2. The earliest steward-authored reading's cited evidence:
       a generation-born birth's reading cites exactly the
       founding refs, even if an extension later attached more
       evidence to the nascent thread.
    3. The thread's evidence rows as they stand (exact whenever
       nothing further has attached since the birth).

    None when the thread carries no evidence at all — no
    fingerprint exists to record, and none is invented.
    """
    for row in store.deferred_prose_for_thread(user_id, thread_id):
        if row.get("kind") == "birth" and row.get("evidence_signature"):
            return str(row["evidence_signature"])
    rows = store.evidence_for(user_id, thread_id)
    keys_by_row_id = {
        row.id: f"{row.ref_kind}:{row.ref_id}" for row in rows
    }
    for reading in store.readings_for(user_id, thread_id):
        if reading.author != "steward":
            continue
        keys = [
            keys_by_row_id[row_id]
            for row_id in (reading.evidence_refs or [])
            if row_id in keys_by_row_id
        ]
        if keys:
            return birth_signature_from_keys(keys)
        break
    if rows:
        return birth_signature_from_keys(keys_by_row_id.values())
    return None


def _correspondence_evidence_keys(
    store: NarrativeStore, user_id: str, corr
) -> list[str]:
    """The cited evidence's content keys ("<kind>:<id>") for a
    correspondence, whose refs span threads.

    Scans the correspondence's own threads first; a ref that does
    not resolve there is looked for across the user's threads
    (the same full scan correspondence._resolve_evidence_threads
    performs). Unresolvable refs (evidence since deleted) are
    simply absent from the grounds — never invented.
    """
    wanted = set(corr.evidence_refs or [])
    keys_by_row_id: dict[str, str] = {}

    def _scan(thread_id: str) -> None:
        for row in store.evidence_for(user_id, thread_id):
            if row.id in wanted:
                keys_by_row_id[row.id] = (
                    f"{row.ref_kind}:{row.ref_id}"
                )

    for thread_id in corr.thread_ids or []:
        _scan(thread_id)
    if len(keys_by_row_id) < len(wanted):
        for thread in store.threads_for(user_id, limit=None):
            if len(keys_by_row_id) >= len(wanted):
                break
            if thread.id in (corr.thread_ids or []):
                continue
            _scan(thread.id)
    return [
        keys_by_row_id[cited_id]
        for cited_id in (corr.evidence_refs or [])
        if cited_id in keys_by_row_id
    ]


def _record_rejection_dismissal(
    store: NarrativeStore,
    user_id: str,
    item: ReviewItem,
    kind: str,
    row_id: str,
) -> None:
    """Write derivation dismissal memory for a rejected proposal,
    where a dismissal kind exists for it (see the module
    docstring's durability note).

    A birth maps to ``thread_birth``; a change — the movement
    record of an extension proposal — maps to ``extension`` over
    exactly the evidence rows the change cites, which is the set
    derivation's extension check fingerprints. A fitting maps to
    ``fitting`` over its lens placement (thread + lens) on the
    evidence it cites; a correspondence maps to
    ``correspondence`` over the relation it proposed between its
    threads on the evidence it cites — in both cases the
    signature recognition's proposal-write check rebuilds.
    Every other review kind has no dismissal kind and writes
    nothing.

    Failure-isolated by design: this runs after the verdict's
    transition and log entry have landed, and a dismissal-write
    failure is logged, never raised — the decided proposal cannot
    return either way (its status is terminal); dismissal memory
    is the second layer, against re-derivation.
    """
    try:
        if kind == "birth":
            signature = _birth_dismissal_signature(store, user_id, row_id)
            if signature is None:
                return
            dismiss_proposal(
                store, user_id, kind="thread_birth", signature=signature
            )
        elif kind == "change":
            change = next(
                (
                    row
                    for row in store.changes_for(user_id, item.thread_id)
                    if row.id == row_id
                ),
                None,
            )
            if change is None or not change.evidence_refs:
                return
            keys_by_row_id = {
                row.id: f"{row.ref_kind}:{row.ref_id}"
                for row in store.evidence_for(user_id, item.thread_id)
            }
            keys = [
                keys_by_row_id[cited_id]
                for cited_id in change.evidence_refs
                if cited_id in keys_by_row_id
            ]
            if not keys:
                return
            dismiss_proposal(
                store,
                user_id,
                kind="extension",
                signature=extension_signature_from_keys(
                    item.thread_id, keys
                ),
            )
        elif kind == "fitting":
            fitting = next(
                (
                    row
                    for row in store.fittings_for(
                        user_id, item.thread_id
                    )
                    if row.id == row_id
                ),
                None,
            )
            if fitting is None or not fitting.evidence_refs:
                return
            keys_by_row_id = {
                row.id: f"{row.ref_kind}:{row.ref_id}"
                for row in store.evidence_for(user_id, item.thread_id)
            }
            keys = [
                keys_by_row_id[cited_id]
                for cited_id in fitting.evidence_refs
                if cited_id in keys_by_row_id
            ]
            if not keys:
                return
            dismiss_proposal(
                store,
                user_id,
                kind="fitting",
                signature=fitting_signature_from_keys(
                    item.thread_id, fitting.lens_id, keys
                ),
            )
        elif kind == "correspondence":
            corr = store.get_correspondence(user_id, row_id)
            if corr is None or not corr.evidence_refs:
                return
            keys = _correspondence_evidence_keys(store, user_id, corr)
            if not keys:
                return
            dismiss_proposal(
                store,
                user_id,
                kind="correspondence",
                signature=correspondence_signature_from_fields(
                    corr.thread_ids,
                    corr.proposed_relationship,
                    corr.mapping,
                    keys,
                ),
            )
    except Exception:
        logger.exception(
            "narrative: dismissal write failed for rejected %s %s",
            kind,
            row_id,
        )


def _apply_diagnosis_verdict(
    store: NarrativeStore,
    user_id: str,
    proposal_id: str,
    verdict: str,
    *,
    provenance: dict | None = None,
) -> ReviewItem:
    """Apply one verdict to one temporal diagnosis proposal.

    Diagnosis proposals are NOT narrative rows: their lifecycle
    lives in ``local_ai/vision_execution/temporal_diagnosis``
    (which records its own VE decisions for approval, withdrawal,
    and establishment), so the verdict dispatches there instead
    of through the narrative transition machinery:

    - accepted: ``pending`` → approve; ``approved`` → establish.
    - rejected: withdraw (the reviewable states are exactly the
      withdrawable ones — pending and approved).
    - unresolved: no transition.

    The steward verdict log still records the verdict
    (``store.record_review_verdict``), like every other kind.
    The narrative rejection-dismissal write is skipped: it
    targets narrative thread proposals and their evidence
    fingerprints, which a diagnosis proposal does not have.

    Error mapping follows the narrative path's signals so the
    route needs no new semantics: a missing/foreign proposal is
    the same ``no pending review item`` ValueError (the route's
    indistinguishable 404), and a state conflict is a plain
    ValueError carrying the library's message (the route's 400).
    """
    from local_ai.vision_execution import temporal_diagnosis as td

    item = _find_pending(store, user_id, "diagnosis", proposal_id)
    try:
        if verdict == "accepted":
            if item.status == "pending":
                td.approve_diagnosis_proposal(user_id, proposal_id)
            else:  # approved — the only other reviewable state
                td.establish_diagnosis_proposal(user_id, proposal_id)
        elif verdict == "rejected":
            td.withdraw_diagnosis_proposal(user_id, proposal_id)
    except td.DiagnosisNotFound as exc:
        raise ValueError(
            f"no pending review item: diagnosis:{proposal_id}"
        ) from exc
    except td.DiagnosisConflict as exc:
        raise ValueError(str(exc)) from exc
    store.record_review_verdict(
        user_id, "diagnosis", proposal_id, verdict, provenance=provenance
    )
    if verdict == "unresolved":
        return item
    proposal = td.get_diagnosis_proposal(user_id, proposal_id)
    status = str(proposal["state"]) if proposal else "unknown"
    return ReviewItem(
        item_id=item.item_id,
        item_kind="diagnosis",
        thread_id=item.thread_id,
        surface=item.surface,
        status=status,
        title=item.title,
        payload=item.payload,
    )


def _record_note_dismissal(
    store: NarrativeStore, user_id: str, item: ReviewItem, note: dict
) -> None:
    """Dismissal memory for a rejected note (ruling 2026-12-07).

    The dismissal is content-addressed over the note's own
    commitment — its kind and statement on the evidence it cites,
    on its encounter thread (``note_signature_from_fields``) — and
    the noting capture writer consults it before landing a note,
    so the equivalent interpretation is not reproposed on
    unchanged grounds while new evidence re-opens eligibility.
    A note with no evidence ref has no fingerprint: no row is
    written (mirroring the birth/extension rule — no fingerprint
    exists, none is invented). Failure-isolated like every
    dismissal write: it runs after the transition and the verdict
    log, and a failure is logged, never raised.
    """
    try:
        ref_kind = note.get("evidence_ref_kind")
        ref_id = note.get("evidence_ref_id")
        if not ref_kind or not ref_id:
            return
        dismiss_proposal(
            store,
            user_id,
            kind="note",
            signature=note_signature_from_fields(
                item.thread_id,
                str(note.get("kind") or ""),
                str(note.get("statement") or ""),
                [f"{ref_kind}:{ref_id}"],
            ),
        )
    except Exception:
        logger.exception(
            "narrative: note dismissal write failed for %s",
            note.get("id"),
        )


def _apply_note_verdict(
    store: NarrativeStore,
    user_id: str,
    held_note_id: str,
    verdict: str,
    *,
    provenance: dict | None = None,
) -> ReviewItem:
    """Apply one verdict to one held note (noting -> inbox).

    DISPOSITION SEMANTICS (founder ruling 2026-12-07 — see the
    module docstring): the verdict is recorded through the
    generic verdict log plus the held-note status transition,
    and it carries functional consequences for subsequent
    intelligence:

    - accepted → the note's status becomes ``kept``. Kept
      material stays eligible for the existing expression paths
      (pencil, obligation gate) through their ``statuses``
      reads. The linked reading is deliberately NOT accepted:
      acceptance preserves the material's nature — the reading
      remains the seat's proposal, rendered as the seat's own
      words, its questions still questions.
    - rejected → the note's status becomes ``dismissed``; then,
      failure-isolated (the verdict has landed): the note's
      linked reading, if still proposed, is rejected through
      the existing transition — withdrawing the interpretation
      from every currency-based expression path — and a
      ``note`` dismissal is recorded so the equivalent
      interpretation is not reproposed on unchanged grounds.
      The verbatim evidence rows and unrelated understandings
      are untouched.
    - unresolved → the note is (returned) to ``held``; explicit
      not-deciding, recorded like every other kind. A
      verdicted-held note is exempt from the expiry bound, so
      reconsideration remains available.

    Error mapping follows the narrative path's signals: a
    missing/foreign/expired note is the same ``no pending review
    item`` ValueError (the route's indistinguishable 404),
    because ``_find_pending`` only enumerates live held notes.
    """
    item = _find_pending(store, user_id, "note", held_note_id)
    note = next(
        (
            row
            for row in store.held_notes_for(user_id, item.thread_id)
            if row["id"] == held_note_id
        ),
        None,
    )
    if verdict == "accepted":
        store.set_held_note_status(user_id, held_note_id, "kept")
        status = "kept"
    elif verdict == "rejected":
        store.set_held_note_status(user_id, held_note_id, "dismissed")
        status = "dismissed"
    else:  # unresolved — back to held, no other transition
        store.set_held_note_status(user_id, held_note_id, "held")
        status = "held"
    store.record_review_verdict(
        user_id, "note", held_note_id, verdict, provenance=provenance
    )
    if verdict == "rejected" and note is not None:
        # Downstream consequences of the dismissal, failure-
        # isolated like the dismissal writes above: the verdict
        # has landed either way.
        reading_id = note.get("reading_id")
        if reading_id:
            try:
                reading = next(
                    (
                        r
                        for r in store.readings_for(user_id, item.thread_id)
                        if r.id == reading_id
                    ),
                    None,
                )
                if reading is not None and reading.status == "proposed":
                    store.reject_reading(user_id, reading_id)
            except Exception:
                logger.exception(
                    "narrative: linked-reading rejection failed "
                    "for dismissed note %s",
                    held_note_id,
                )
        _record_note_dismissal(store, user_id, item, note)
    return ReviewItem(
        item_id=item.item_id,
        item_kind="note",
        thread_id=item.thread_id,
        surface=item.surface,
        status=status,
        title=item.title,
        payload=item.payload,
    )


def correct_note(
    store: NarrativeStore,
    user_id: str,
    held_note_id: str,
    *,
    corrected_statement: str,
    provenance: dict | None = None,
) -> ReviewItem:
    """Correct one held note (founder ruling 2026-12-07).

    Correction is the notes' form of the successor machinery the
    review lifecycle already gives readings: the store
    establishes a successor note (and, for a recognition, a
    successor reading over the same evidence) and marks the
    original ``superseded`` — the developmental trajectory is
    preserved in the record, never edited away. The verdict log
    records ``corrected`` against the ORIGINAL note; the
    successor lands as a fresh pending proposal (status
    ``held``) with a fresh bound, and subsequent expression uses
    the successor.

    Returns the successor's review item. A missing / foreign /
    expired note is the same ``no pending review item``
    ValueError as every other verdict path (the route's
    indistinguishable 404); an empty corrected statement is a
    plain ValueError (the route's 400).
    """
    item = _find_pending(store, user_id, "note", held_note_id)
    statement = (corrected_statement or "").strip()
    if not statement:
        raise ValueError("a correction needs a corrected statement")
    expires_at = (
        datetime.now(timezone.utc) + timedelta(days=HELD_NOTE_BOUND_DAYS)
    ).isoformat()
    successor = store.correct_held_note(
        user_id,
        held_note_id,
        corrected_statement=statement,
        expires_at=expires_at,
    )
    store.record_review_verdict(
        user_id, "note", held_note_id, "corrected", provenance=provenance
    )
    successor_item = _find_pending(store, user_id, "note", successor["id"])
    return ReviewItem(
        item_id=successor_item.item_id,
        item_kind="note",
        thread_id=successor_item.thread_id,
        surface=successor_item.surface,
        status="held",
        title=successor_item.title,
        payload=successor_item.payload,
    )


def apply_verdict(
    store: NarrativeStore,
    user_id: str,
    item_id: str,
    verdict: str,
    *,
    correction: str | None = None,
    provenance: dict | None = None,
) -> ReviewItem:
    """Apply one verdict to one pending steward proposal.

    Order: transition first (proposal state is authoritative),
    verdict log second (audit trail). A log failure surfaces as
    an error and never silently reverts state; the client re-lists
    to see the new state. Unresolved validates the item is pending
    and records the verdict without transitioning anything —
    explicit not-deciding, first-class.

    ``provenance`` (A6, 2026-12-07) is carried into the verdict
    log row only — it changes no transition. The review routes
    pass nothing; the conversational verdict path passes its
    conversation + turn so a spoken verdict audits identically
    to a clicked one, plus where it was spoken.

    ``corrected`` is a notes-only verdict (founder ruling
    2026-12-07): it requires ``correction`` — the corrected
    statement the successor note carries — and dispatches to
    :func:`correct_note`. Every other kind keeps the
    accepted / rejected / unresolved vocabulary.
    """
    if verdict not in VERDICTS and verdict != "corrected":
        raise ValueError(f"unknown review verdict: {verdict!r}")
    kind, row_id = _parse_item_id(item_id)
    if kind == "note":
        # Held notes dispatch to their own disposition machinery
        # before the narrative transition machinery (see
        # _apply_note_verdict and correct_note).
        if verdict == "corrected":
            return correct_note(
                store,
                user_id,
                row_id,
                corrected_statement=correction or "",
                provenance=provenance,
            )
        return _apply_note_verdict(
            store, user_id, row_id, verdict, provenance=provenance
        )
    if verdict == "corrected":
        raise ValueError(f"unknown review verdict: {verdict!r}")
    if kind == "diagnosis":
        # Diagnosis proposals dispatch to the VE lifecycle
        # library before the narrative transition machinery
        # (see _apply_diagnosis_verdict).
        return _apply_diagnosis_verdict(
            store, user_id, row_id, verdict, provenance=provenance
        )
    item = _find_pending(store, user_id, kind, row_id)
    if verdict == "accepted":
        if kind == "birth":
            store.set_thread_status(user_id, row_id, "active")
        elif kind == "reading":
            store.accept_reading(user_id, row_id)
        elif kind == "change":
            store.set_change_status(user_id, row_id, "confirmed")
            # Phase 3: accepting a retirement retires the thread
            # itself (status "retired", reason + successor from
            # the proposal). A retired thread keeps its evidence
            # and readings, leaves fast-path context (standing =
            # active/dormant only), and is never quietly revived.
            # No retired change can predate Phase 3 (no caller
            # recorded one), so a missing reason is a data error
            # and surfaces loudly instead of defaulting.
            change = next(
                (
                    row
                    for row in store.changes_for(
                        user_id, item.thread_id
                    )
                    if row.id == row_id
                ),
                None,
            )
            if change is not None and change.kind == "retired":
                if change.reason is None:
                    raise ValueError(
                        "retired change without a reason cannot "
                        "retire its thread"
                    )
                store.set_thread_status(
                    user_id,
                    item.thread_id,
                    "retired",
                    retirement_reason=change.reason,
                    successor_thread_id=change.successor_thread_id,
                )
        elif kind == "fitting":
            store.set_fitting_status(user_id, row_id, "accepted")
        elif kind == "revision":
            store.accept_artifact_version(user_id, row_id)
        elif kind == "oversight":
            # Confirmed observation only: no thread, reading,
            # or branch state changes, by construction — the
            # store has no transition for it. Oversight never
            # commands.
            store.set_oversight_status(user_id, row_id, "confirmed")
        elif kind == "correspondence":
            # The user alone accepts: seat responses never
            # move this status (three-layer framing, §3).
            store.set_correspondence_status(
                user_id, row_id, "user_accepted"
            )
        elif kind == "reconsideration":
            # Affirmed candidacy: the reading stays accepted
            # and untouched; only the candidacy moves.
            store.set_reconsideration_status(
                user_id, row_id, "affirmed"
            )
    elif verdict == "rejected":
        if kind == "birth":
            store.set_thread_status(user_id, row_id, "archived")
        elif kind == "reading":
            store.reject_reading(user_id, row_id)
        elif kind == "change":
            store.set_change_status(user_id, row_id, "dismissed")
        elif kind == "fitting":
            store.set_fitting_status(user_id, row_id, "rejected")
        elif kind == "revision":
            store.reject_artifact_version(user_id, row_id)
        elif kind == "oversight":
            store.set_oversight_status(user_id, row_id, "dismissed")
        elif kind == "correspondence":
            store.set_correspondence_status(user_id, row_id, "rejected")
        elif kind == "reconsideration":
            store.set_reconsideration_status(
                user_id, row_id, "dismissed"
            )
    store.record_review_verdict(
        user_id, kind, row_id, verdict, provenance=provenance
    )
    if verdict == "rejected":
        _record_rejection_dismissal(store, user_id, item, kind, row_id)
    if verdict == "unresolved":
        return item
    # Decided items leave the pending list, so report the terminal
    # state instead of pretending the item is still pending.
    if kind == "birth":
        thread = store.get_thread(user_id, row_id)
        status = thread.status if thread else "unknown"
    elif kind == "reading":
        status = "accepted" if verdict == "accepted" else "rejected"
    elif kind == "change":
        status = "confirmed" if verdict == "accepted" else "dismissed"
    elif kind == "revision":
        status = "accepted" if verdict == "accepted" else "rejected"
    elif kind == "oversight":
        status = "confirmed" if verdict == "accepted" else "dismissed"
    elif kind == "correspondence":
        status = "user_accepted" if verdict == "accepted" else "rejected"
    elif kind == "reconsideration":
        status = "affirmed" if verdict == "accepted" else "dismissed"
    else:
        status = "accepted" if verdict == "accepted" else "rejected"
    return ReviewItem(
        item_id=item.item_id,
        item_kind=kind,
        thread_id=item.thread_id,
        surface=item.surface,
        status=status,
        title=item.title,
        payload=item.payload,
    )

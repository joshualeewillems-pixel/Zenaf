"""Steward sweep (increment A §3.2, §4): recovery + births from the log.

The sweep reconstructs fellowship events from the append-only JSONL
activity log and derives them into the narrative store, sharing one
store instance with the install path (§3.3). It exists because the
install path alone is incomplete: it cannot recover crashed
processes, failed scheduling, or pre-install events, and a single
event can only extend — never birth — a thread, so births need
multi-event batches.

Design decisions, stated so review can challenge them:

- ROLLOUT (proposal §2/§10, lifted in Phase 3): increment A
  derived ``meeting_completed`` events ONLY. Other fellowship kinds
  in the segment were consumed-and-skipped (the offset advances
  past them): widening later does NOT backfill pre-widening events
  of other kinds, because the offset has already passed them.
  Phase 3 widens to all kinds once its fixture criteria pass
  (§6.8 default); the live-divergence check (sweep vs live
  agreement in production) is NOT established by fixtures and
  remains a deploy-time consideration.
- GATE-CLOSED CONSUME-SKIP: when the consent gate is closed for a
  batch, the batch is NOT derived and the offset still advances
  past it. Derivation covers activity from opt-in forward; it
  never retroactively derives pre-consent activity, and a stalled
  offset would re-read (and, on later opt-in, backfill) events
  from before consent. The gate is re-checked before EVERY batch,
  so withdrawal stops derivation at the next batch boundary and
  re-enablement resumes from the current position.
- WORKER GATING: the deferred worker is gated the same way —
  withdrawal pauses rendering owed prose too (rendering creates
  a reading, which is future derivation). Rows persist and resume
  on re-enablement.
- EXPIRY IS NOT GATED: the ~month ignored-retention prune is
  standing policy, not withdrawal-triggered, so it runs
  regardless of gate state. It only ever touches steward-proposal
  nascent threads (never user-declared threads) with no
  visitor-engaged reading and no owed prose, and it logs every
  deletion loudly — nothing here erases silently.
- PER-USER LOCK: one lock wraps a user's whole pass
  (read → batches → offset advance → worker → expiry). The
  install path does not take it (its derives are offset-free and
  idempotency makes interleave benign); the shared store
  instance + this lock cover the sweep's derive → advance
  sequence.
"""

from __future__ import annotations

import json
import logging
import threading
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

from local_ai.activity import _activity_log_path
from local_ai.fellowship.events import (
    EVENT_KINDS,
    FELLOWSHIP_ACTIVITY_SOURCE,
    FellowshipEvent,
)

from .candidates import capture_event_mentions
from .consent import steward_consent_allowed
from .derivation import (
    STEWARD_DEFERRED_LEASE_SECONDS,
    DeferredWorkResult,
    _resolve_completion_generate_fn,
    derive_batch,
    event_to_item,
    work_deferred_prose,
)
from .discovery import run_discovery_pass
from .eligibility import check_barrier_integrity, resolver_from_verdict
from .friction import run_friction_pass
from .noting import run_closeout_pass
from .recognition import recognition_enabled, run_recognition_pass
from .store import NarrativeStore
from .synopsis import SpanMessages, run_synopsis_pass

logger = logging.getLogger(__name__)

#: Max fellowship events for one user per batch (proposal §4.3).
STEWARD_SWEEP_BATCH_MAX = 50
#: Sweep cadence. Fellowship has no scheduler interval (it schedules
#: per event on daemon threads), so this is an implementation
#: choice for review: a modest operational interval, no
#: philosophical significance. The loop also runs once immediately
#: at start (startup-after-crash recovery).
STEWARD_SWEEP_INTERVAL_SECONDS = 60
#: Ignored-retention window (proposal §1.8, ruled by Joshua).
#: PROVISIONAL — he marked the month with "?"; a named constant
#: so the window is adjustable without a code hunt. The clock is
#: last activity (thread updated_at): recurring material refreshes
#: it and never expires while it still recurs. Whether surfacing
#: a pattern resets the clock is an open detail for increment E,
#: which owns surfacing.
STEWARD_IGNORED_RETENTION_WINDOW = timedelta(days=30)
#: Phase 3: all fellowship event kinds (was meeting-completed
#: only under increment A). See the ROLLOUT note above for the
#: no-backfill consequence.
STEWARD_SWEEP_KINDS: tuple[str, ...] = EVENT_KINDS

_USER_LOCKS: dict[str, threading.Lock] = {}
_USER_LOCKS_GUARD = threading.Lock()


def _user_lock(user_id: str) -> threading.Lock:
    with _USER_LOCKS_GUARD:
        return _USER_LOCKS.setdefault(user_id, threading.Lock())


def _file_identity(stat_result) -> str:
    return f"{stat_result.st_dev}:{stat_result.st_ino}"


def reconstruct_event(record: Any) -> FellowshipEvent | None:
    """An activity-log line dict → FellowshipEvent, or None.

    None means "not a fellowship event line": wrong source, unknown
    kind, missing actor, or unparseable detail. Such lines are
    consumed (the offset advances past them) but never derived.
    """
    if not isinstance(record, dict):
        return None
    if record.get("source") != FELLOWSHIP_ACTIVITY_SOURCE:
        return None
    kind = record.get("type", "")
    if kind not in EVENT_KINDS:
        return None
    actor = record.get("actor") or ""
    if not actor:
        return None
    detail = record.get("detail") or ""
    try:
        detail_obj = json.loads(detail) if isinstance(detail, str) else {}
    except json.JSONDecodeError:
        return None
    if not isinstance(detail_obj, dict):
        return None
    return FellowshipEvent(
        id=record.get("id", ""),
        kind=kind,
        user_id=actor,
        entity_type=record.get("entity_type", ""),
        entity_id=record.get("entity_id", ""),
        evidence_text=detail_obj.get("evidence", "") or "",
        summary=detail_obj.get("summary", "") or "",
        payload=detail_obj.get("payload") or {},
        created_at=record.get("created_at", ""),
    )


@dataclass
class SweepResult:
    """What one user's sweep pass did."""

    user_id: str = ""
    offset_before: int = 0
    offset_after: int = 0
    rescanned: bool = False
    batches: int = 0
    events_derived: int = 0
    events_gate_skipped: int = 0
    #: Steward D2 (§§8.1/9.3): events consumed-skipped because their
    #: provenance resolves to at-or-before the erasure boundary (or
    #: cannot be established). Counted separately from gate skips:
    #: the gate is consent; this is the erasure boundary.
    events_erasure_skipped: int = 0
    #: Steward D2 (§9.4): the barrier-integrity verdict for this
    #: pass (BarrierVerdict.to_dict()), and how many holds it has
    #: produced (0 or 1 per pass — a hold ends the pass).
    barrier: dict | None = None
    barrier_holds: int = 0
    lines_consumed: int = 0
    has_partial_trailing_line: bool = False
    log_missing: bool = False
    deferred: dict | None = None
    friction: dict | None = None
    recognition: dict | None = None
    discovery: dict | None = None
    closeout: dict | None = None
    synopsis: dict | None = None
    pruned: list[str] = field(default_factory=list)
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "user_id": self.user_id,
            "offset_before": self.offset_before,
            "offset_after": self.offset_after,
            "rescanned": self.rescanned,
            "batches": self.batches,
            "events_derived": self.events_derived,
            "events_gate_skipped": self.events_gate_skipped,
            "events_erasure_skipped": self.events_erasure_skipped,
            "barrier": self.barrier,
            "barrier_holds": self.barrier_holds,
            "lines_consumed": self.lines_consumed,
            "has_partial_trailing_line": self.has_partial_trailing_line,
            "log_missing": self.log_missing,
            "deferred": self.deferred,
            "friction": self.friction,
            "recognition": self.recognition,
            "discovery": self.discovery,
            "closeout": self.closeout,
            "synopsis": self.synopsis,
            "pruned": list(self.pruned),
            "error": self.error,
        }


def _read_complete_lines(
    log_path: Path, offset: int
) -> tuple[list[tuple[int, Any]], bool]:
    """Complete lines from ``offset`` to EOF.

    Returns ([(end_offset, parsed_or_None)], has_partial_trailing).
    A trailing fragment without a newline is NEVER returned and
    never advanced past: the next pass re-reads it complete. A
    complete line that fails to parse is returned as None and IS
    consumed (it cannot be recovered by re-reading).
    """
    with log_path.open("rb") as f:
        f.seek(offset)
        data = f.read()
    if data == b"":
        return [], False
    chunks = data.split(b"\n")
    if data.endswith(b"\n"):
        complete, has_partial = chunks[:-1], False
    else:
        complete, has_partial = chunks[:-1], True
    out: list[tuple[int, Any]] = []
    pos = offset
    for chunk in complete:
        pos += len(chunk) + 1
        if not chunk.strip():
            out.append((pos, None))
            continue
        try:
            parsed = json.loads(chunk.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            parsed = None
        out.append((pos, parsed))
    return out, has_partial


def _resolve_generate_fn(
    generate_fn: Callable | None,
) -> Callable | None:
    """The recognition hand-off's resolution seam — the name
    the hand-off's suite pins, kept as the single patch point.

    An injected function wins untouched; with none injected, the
    production backend resolves — in its COMPLETION-AWARE form
    (derivation's ``_resolve_completion_generate_fn``, founder
    correction 2026-12-07), because recognition's abstention
    classification reads the provider's finish reason off the
    return value: a genuine abstention is an explicit decline
    from a normally completed generation, and the plain text
    face of the dispatch discards the one signal that proves
    the completion. Derivation's own resolution (its
    ``_resolve_generate_fn``) is untouched — this seam serves
    the recognition hand-off alone.
    """
    if generate_fn is not None:
        return generate_fn
    return _resolve_completion_generate_fn()


def _recognition_generate_fn(
    generate_fn: Callable | None,
) -> Callable | None:
    """The recognition generation hand-off (founder ruling
    2026-12-07, accumulation §3).

    Derivation resolves its own backend when the sweep's injected
    ``generate_fn`` is None (``derivation._resolve_generate_fn``);
    recognition, by its module boundary, resolves none and simply
    abstains — so in production its generation outlets starved
    while derivation generated beside them. The hand-off belongs
    to the caller: an injected function wins untouched; otherwise
    derivation's resolver supplies the production backend (or None
    when no backend is available, in which case the outlets
    abstain exactly as before). Resolution happens only inside
    the recognition block below — master switch on, consent gate
    open — so no backend is resolved for a visitor the pass will
    not run for.

    The production resolution is the dispatch's COMPLETION-AWARE
    face (``_resolve_completion_generate_fn``, founder correction
    2026-12-07): recognition's abstention classification depends
    on how a generation ended — an explicit decline from a
    normally completed generation is a genuine abstention; a
    truncation or a refusal is a technical failure — and only
    the finish reason the wire already carried distinguishes
    them. The completion-aware return is a str carrying that
    metadata, so every other consumer of this hand-off reads
    text exactly as before; an injected function likewise wins
    untouched, and one that carries no metadata simply leaves
    its completions unverified (never classifiable as genuine
    abstentions — the safe direction).

    Expenditure discipline (named, and binding on this hand-off):
    **gates first, signature-deduped, per-pass capped.** The
    deterministic gates (progression G1–G4, correspondence C1,
    card-section S1–S3) run every pass for free and abstain before
    any spend; G4's window signature means a progression already
    proposed, standing, or rejected on a thread's evidence is
    never re-spent on that window — new evidence changes the
    signature and re-opens eligibility; and
    ``run_recognition_pass`` caps generation calls per pass
    (progressions ≤2, correspondences ≤1, card sections ≤1, the
    latter two additionally behind their own switches). A sweep
    is an opportunity to process eligible material, not an
    obligation to generate on every interval: a pass with no
    newly eligible material spends nothing.
    """
    return _resolve_generate_fn(generate_fn)


def _gate_open(
    user_id: str,
    consent_reader: Callable[[str], bool] | None,
) -> bool:
    reader = consent_reader or steward_consent_allowed
    try:
        return bool(reader(user_id))
    except Exception:
        logger.exception(
            "steward sweep: consent read failed for user %r; failing closed",
            user_id,
        )
        return False


def run_sweep_for_user(
    store: NarrativeStore,
    user_id: str,
    *,
    log_path: Path | str | None = None,
    generate_fn: Callable | None = None,
    consent_reader: Callable[[str], bool] | None = None,
    batch_max: int = STEWARD_SWEEP_BATCH_MAX,
    meeting_provider: Callable[[str], Any] | None = None,
    claims_provider: Callable[[str], Any] | None = None,
    operation_reader: Callable[[str], Any] | None = None,
    observation_store: Any = None,
    conversation_span_provider: Callable[[str], Any] | None = None,
    discovery_context_provider: Callable[[str], Any] | None = None,
    archived_conversations_provider: Callable[[str], Any] | None = None,
) -> SweepResult:
    """Sweep the activity log for one user (increment A §3.2/§4).

    Reads from the user's stored byte offset, derives fellowship
    events in batches of ≤ ``batch_max``, advances
    the offset only past successfully consumed batches (cursor-last,
    §7), runs the deferred worker, runs the friction pass
    (increment C: after the deferred worker so it sees freshly
    rendered readings, before prune so it can observe quiet threads
    before they die), runs the recognition pass, runs the
    discovery pass (Phase 3: consent-gated like recognition,
    pairing settled threads for relationships no single
    conversation contains), and prunes ignored threads.
    A failed batch leaves the offset unmoved so the next pass
    retries the same segment; reprocessing is a no-op by attach /
    coverage / dismissal idempotency, and deferred-row dedup
    prevents a second owed-prose row. Never raises for a single
    user's failure (the error is recorded on the result).
    ``meeting_provider`` / ``claims_provider`` supply the friction
    pass's meeting and claim rows for the user (callables taking
    user_id); when absent, O1/O2 have no source rows and only
    O3/O4 derive — the app assembly wires the real stores.
    ``discovery_context_provider`` supplies the discovery pass's
    conversational context for the user (a callable taking user_id
    and returning ``(conversation_store, activity_events)`` — the
    §2 resolver inputs); it is invoked only inside the discovery
    pass's consent gate, so no exchange reads occur for a user
    whose gate is closed. When absent, discovery runs on the
    event layer alone, exactly as before.
    ``archived_conversations_provider`` supplies the closeout
    pass's disposition reader for the user (a callable taking
    user_id and returning an ``ArchivedSpanEnd`` reader over the
    conversation store); it is invoked only inside the closeout
    pass's consent gate. When absent, the closeout stage does not
    run — the owed derivation needs the conversation store's
    authoritative dispositions, which the narrative package never
    reads directly.
    """
    result = SweepResult(user_id=user_id)
    path = Path(log_path) if log_path is not None else _activity_log_path()
    try:
        stat = path.stat()
    except OSError:
        logger.info("steward sweep: activity log missing at %s", path)
        result.log_missing = True
        return result
    identity = _file_identity(stat)
    position = store.get_processing_position(user_id)
    if position is None:
        start_offset, result.rescanned = 0, False
    elif (
        position["file_identity"] != identity
        or position["byte_offset"] > stat.st_size
    ):
        # Rotation / truncation guard (§4.2): never trust a stale
        # offset. Bounded full rescan; idempotency makes it safe.
        logger.warning(
            "steward sweep: log identity/size changed for user %r "
            "(stored offset %s, size %s); full rescan",
            user_id,
            position["byte_offset"],
            stat.st_size,
        )
        start_offset, result.rescanned = 0, True
    else:
        start_offset = position["byte_offset"]
    result.offset_before = start_offset
    try:
        lines, has_partial = _read_complete_lines(path, start_offset)
    except OSError:
        logger.exception("steward sweep: could not read log at %s", path)
        result.error = "log read failed"
        return result
    result.has_partial_trailing_line = has_partial
    try:
        with _user_lock(user_id):
            # Steward D2 (§9.4 Rev 4): the barrier-integrity check
            # runs inside the per-user lock, before any batch is
            # processed and before the processing position can
            # advance. On hold, nothing is consumed — no batch, no
            # worker, no friction, no prune, no cursor movement —
            # and derivation resumes on a later pass. On proceed,
            # the pass derives only from eligible post-erasure
            # sources (the founder's state-machine interpretation:
            # barrier integrity is not deletion completion).
            verdict = check_barrier_integrity(
                user_id,
                narrative_store=store,
                observation_store=observation_store,
                operation_reader=operation_reader,
            )
            result.barrier = verdict.to_dict()
            if verdict.state == "hold":
                result.barrier_holds += 1
                result.offset_after = start_offset
                logger.info(
                    "steward sweep: erasure barrier holds derivation "
                    "for user %r: %s",
                    user_id,
                    verdict.reason,
                )
                return result
            resolver = resolver_from_verdict(
                user_id,
                verdict,
                narrative_store=store,
                observation_store=observation_store,
                log_path=path,
                meeting_rows=(
                    meeting_provider(user_id)
                    if meeting_provider is not None
                    else None
                ),
            )
            committed = start_offset
            batch: list[FellowshipEvent] = []
            failed = False
            for end_offset, parsed in lines:
                event = reconstruct_event(parsed)
                if (
                    event is not None
                    and event.user_id == user_id
                    and event.kind in STEWARD_SWEEP_KINDS
                ):
                    batch.append(event)
                if len(batch) >= batch_max:
                    ok = _process_batch(
                        store, user_id, batch, generate_fn,
                        consent_reader, result, resolver,
                    )
                    if not ok:
                        failed = True
                        break
                    committed = end_offset
                    batch = []
            if not failed:
                if batch:
                    ok = _process_batch(
                        store, user_id, batch, generate_fn,
                        consent_reader, result, resolver,
                    )
                    if ok:
                        committed = lines[-1][0] if lines else start_offset
                    else:
                        failed = True
                else:
                    # Tail of skips only: all consumed.
                    committed = lines[-1][0] if lines else start_offset
            # Lines actually advanced past (a failed batch's lines
            # stay unconsumed for the next pass).
            result.lines_consumed = sum(
                1 for end_offset, _ in lines if end_offset <= committed
            )
            # Deferred worker and prune run even when a batch
            # failed: they are independent of the failed batch, and
            # the cursor commit below still lands last.
            if _gate_open(user_id, consent_reader):
                # Deferred worker (gated: withdrawal pauses rendering
                # too — a rendered reading is future derivation).
                try:
                    worked = work_deferred_prose(
                        store, user_id, generate_fn=generate_fn,
                        erasure_resolver=resolver,
                    )
                    result.deferred = worked.to_dict()
                except Exception:
                    logger.exception(
                        "steward sweep: deferred work failed for %r",
                        user_id,
                    )
            else:
                logger.info(
                    "steward sweep: consent closed for %r; "
                    "deferred work paused",
                    user_id,
                )
            # Friction pass (increment C, gated per thread inside
            # the pass — withdrawal pauses at the next thread
            # boundary, committed thread transactions stand).
            try:
                result.friction = run_friction_pass(
                    store,
                    user_id,
                    meetings=(
                        meeting_provider(user_id)
                        if meeting_provider is not None
                        else None
                    ),
                    claims=(
                        claims_provider(user_id)
                        if claims_provider is not None
                        else None
                    ),
                    gate_open=lambda: _gate_open(
                        user_id, consent_reader
                    ),
                    erasure_resolver=resolver,
                ).to_dict()
            except Exception:
                logger.exception(
                    "steward sweep: friction pass failed for %r",
                    user_id,
                )
                result.friction = {"error": "friction pass failed"}
            # Recognition pass (Gate B): after friction (sees
            # freshly rendered state), before prune (observes
            # threads before they die) — friction's own placement
            # rationale. Gated on the ZENAF_RECOGNITION master
            # switch AND this pass's consent state; failure-isolated
            # like the friction pass, because recognition can never
            # break the sweep that produced its evidence. The
            # generation hand-off (accumulation §3, 2026-12-07)
            # resolves the backend here, at the caller — see
            # _recognition_generate_fn for the discipline that
            # keeps the spend opportunistic rather than per-sweep.
            if recognition_enabled() and _gate_open(
                user_id, consent_reader
            ):
                try:
                    result.recognition = run_recognition_pass(
                        store,
                        user_id,
                        generate_fn=_recognition_generate_fn(
                            generate_fn
                        ),
                    ).to_dict()
                except Exception:
                    logger.exception(
                        "steward sweep: recognition pass failed for %r",
                        user_id,
                    )
                    result.recognition = {
                        "error": "recognition pass failed"
                    }
            # Discovery pass (Phase 3): after recognition (it
            # pairs the threads the earlier passes have settled),
            # before prune (recognition's placement rationale — a
            # proposal born this pass is observed by the same pass
            # structure that produced its evidence). Gated on this
            # pass's consent state exactly like recognition:
            # discovery derives new proposals from accumulated
            # material, so withdrawal pauses it at the same
            # boundary. Deterministic and generation-free — no
            # generate_fn is involved, and no separate switch
            # exists; it runs under the same consent discipline as
            # derivation itself. Failure-isolated like the passes
            # above: discovery can never break the sweep.
            if _gate_open(user_id, consent_reader):
                try:
                    # Conversational context (§2): when the
                    # assembly supplied a context provider, the
                    # discovery pass resolves retained exchanges
                    # behind the threads' cited events — read in
                    # place from the conversation store, typed as
                    # conversational_context prescribes. The
                    # provider is invoked here, inside the gate,
                    # so a closed gate means no exchange reads at
                    # all; a provider failure lands in the same
                    # isolation as a pass failure below.
                    conversation_store = None
                    activity_events = None
                    if discovery_context_provider is not None:
                        conversation_store, activity_events = (
                            discovery_context_provider(user_id)
                        )
                    result.discovery = run_discovery_pass(
                        store,
                        user_id,
                        conversation_store=conversation_store,
                        activity_events=activity_events,
                    ).to_dict()
                except Exception:
                    logger.exception(
                        "steward sweep: discovery pass failed for %r",
                        user_id,
                    )
                    result.discovery = {
                        "error": "discovery pass failed"
                    }
            # Closeout pass (observability correction, founder
            # ruling 2026-12-07): after discovery, before the
            # synopsis stage — a close this pass discharges joins
            # the synopsis stage's owed set in the SAME pass, the
            # close-out attempt's own fallback ordering. The pass
            # completes encounter closes an archive disposition
            # ordered but whose own close failed or never ran: the
            # owed set is derived from authoritative state (open
            # scopes × archived dispositions, the latter read
            # through the injected provider — the narrative package
            # never imports the conversation store), never from a
            # maintained debt record. Gated on this pass's consent
            # state exactly like the synopsis stage beside it, and
            # failure-isolated the same way: a closeout failure can
            # never break the sweep, and the debt simply stands for
            # the next pass. Every scope closed here is recorded
            # as a recovery on its row.
            if _gate_open(user_id, consent_reader):
                try:
                    archived_span_end = None
                    if archived_conversations_provider is not None:
                        archived_span_end = (
                            archived_conversations_provider(user_id)
                        )
                    if archived_span_end is not None:
                        result.closeout = run_closeout_pass(
                            store,
                            user_id,
                            archived_span_end=archived_span_end,
                        ).to_dict()
                except Exception:
                    logger.exception(
                        "steward sweep: closeout pass failed for %r",
                        user_id,
                    )
                    result.closeout = {
                        "error": "closeout pass failed"
                    }
            # Synopsis pass (governing §4): after discovery (it
            # pairs what earlier passes settled; the synopsis stage
            # consumes its own records the same way), before prune.
            # Gated on this pass's consent state exactly like the
            # passes above: synopsis generation rides
            # steward_derivation (Tier 2 ruling), so withdrawal
            # pauses generation, marker refresh, and consumption
            # alike. The stage discharges owed synopses and reads
            # retained conversations only when the assembly supplied
            # a span provider; consumption of standing records runs
            # regardless. Failure-isolated like the passes above:
            # the synopsis stage can never break the sweep.
            if _gate_open(user_id, consent_reader):
                try:
                    span_messages: SpanMessages | None = None
                    if conversation_span_provider is not None:
                        span_messages = conversation_span_provider(
                            user_id
                        )
                    result.synopsis = run_synopsis_pass(
                        store,
                        user_id,
                        span_messages=span_messages,
                        generate_fn=generate_fn,
                    ).to_dict()
                except Exception:
                    logger.exception(
                        "steward sweep: synopsis pass failed for %r",
                        user_id,
                    )
                    result.synopsis = {
                        "error": "synopsis pass failed"
                    }
            # Ignored-retention prune (standing policy, ungated).
            try:
                result.pruned = prune_ignored_threads(store, user_id)
            except Exception:
                logger.exception(
                    "steward sweep: prune failed for %r", user_id
                )
            # Cursor-last (§7): separate commit, after all writes.
            store.set_processing_position(user_id, committed, identity)
            result.offset_after = committed
    except Exception as e:
        logger.exception("steward sweep: pass failed for user %r", user_id)
        result.error = str(e)
    return result


def _process_batch(
    store: NarrativeStore,
    user_id: str,
    batch: list[FellowshipEvent],
    generate_fn: Callable | None,
    consent_reader: Callable[[str], bool] | None,
    result: SweepResult,
    resolver: Any = None,
) -> bool:
    """Derive one batch, or consume-skip it when the gate is closed.

    Returns True when the batch was consumed (derived or
    gate-skipped — the offset may advance past it) and False on
    derive failure (the offset must NOT advance past it).

    With a D2 ``resolver`` (an erasure boundary stands), eligibility
    is evaluated per event BEFORE change detection and clustering
    (§§8.1/9.3): an ineligible event is consumed-skipped (counted
    in ``events_erasure_skipped``) and reaches neither the
    detectors nor derivation; an eligible event's detectors and
    funnel writes carry its admitted manifest entry.
    """
    result.batches += 1
    if not _gate_open(user_id, consent_reader):
        logger.info(
            "steward sweep: consent closed for %r; batch of %d "
            "consume-skipped (no retroactive derivation)",
            user_id,
            len(batch),
        )
        result.events_gate_skipped += len(batch)
        return True
    try:
        # Phase 3: detectors run before derivation, same ordering
        # as the live path — a change proposal attaches the
        # event's evidence first, so derivation finds it already
        # attached and proposes nothing twice. Detector failure
        # never fails the batch (derivation still runs).
        from local_ai.narrative.changes import detect_changes_for_event

        items: list = []
        for event in batch:
            admitted: list | None = None
            source_time: str | None = None
            if resolver is not None:
                entry = resolver.admitted_for_event(event)
                if entry is None:
                    result.events_erasure_skipped += 1
                    continue
                admitted = [entry]
                source_time = entry[2]
            # Steward D1 (packet §5.2 as revised): candidate-
            # mention capture, once per eligible event, over the
            # same event list the batch's items are built from —
            # independent of thread admission (the derive_batch
            # outcome below is never consulted) and idempotent
            # against the live path via the sighting row's
            # uniqueness key. Capture failure never fails the
            # batch (the detectors' discipline); the sighting
            # row is capture's coverage record, so an event the
            # live path already captured is a no-op here.
            try:
                capture_event_mentions(
                    store, event, admitted_sources=admitted
                )
            except Exception:
                logger.exception(
                    "steward sweep: candidate capture failed for "
                    "event %s",
                    event.id,
                )
            try:
                detect_changes_for_event(
                    store, user_id, event, admitted_sources=admitted
                )
            except Exception:
                logger.exception(
                    "steward sweep: change detection failed for "
                    "event %s",
                    event.id,
                )
            item = event_to_item(event)
            if source_time:
                item = replace(item, source_time=source_time)
            items.append(item)
        derive_batch(
            user_id,
            items,
            store,
            generate_fn=generate_fn,
        )
    except Exception:
        logger.exception(
            "steward sweep: batch failed for user %r; offset unmoved",
            user_id,
        )
        return False
    result.events_derived += len(items)
    return True


def prune_ignored_threads(
    store: NarrativeStore,
    user_id: str,
    *,
    window: timedelta = STEWARD_IGNORED_RETENTION_WINDOW,
    now: datetime | None = None,
) -> list[str]:
    """Hard-delete steward threads stored and ignored past the window.

    A thread is ignored when: it is a steward-proposal nascent
    thread, its last activity predates the window, every reading on
    it is still merely ``proposed`` (no visitor verdict of any
    kind), and it has no pending/rendering deferred prose (owed
    prose is an live obligation, not ignored material). Recurring
    material refreshes updated_at on extension, so it never expires
    while it still recurs. User-declared threads are NEVER pruned:
    they are not the steward's records. Deletions are logged
    loudly: nothing here erases silently.
    """
    cutoff = ((now or datetime.now(timezone.utc)) - window).isoformat()
    deleted: list[str] = []
    for thread in store.threads_for(user_id, status="nascent"):
        if thread.origin != "steward_proposal":
            continue
        if (thread.updated_at or "") >= cutoff:
            continue
        readings = store.readings_for(user_id, thread.id)
        if any(reading.status != "proposed" for reading in readings):
            continue
        owed = store.deferred_prose_for_thread(
            user_id, thread.id, statuses=("pending", "rendering")
        )
        if owed:
            continue
        if store.delete_thread(user_id, thread.id):
            logger.warning(
                "steward sweep: pruned ignored thread %s for user %r "
                "(no activity since %s)",
                thread.id,
                user_id,
                thread.updated_at,
            )
            deleted.append(thread.id)
    return deleted


def enumerate_sweep_users(store: NarrativeStore) -> list[str]:
    """User ids to sweep: permissions rows ∪ cursor rows.

    A user with neither a permissions row nor a cursor position is
    never visited (fail closed, nothing to do). Permissions
    enumeration failure falls back to cursor users only.
    """
    users = {
        u for u in store.processing_position_users()
        if isinstance(u, str) and u.strip()
    }
    try:
        from local_ai.vision_execution.storage import get_connection

        conn = get_connection()
        rows = conn.execute(
            "SELECT DISTINCT user_id FROM user_permissions_settings"
        ).fetchall()
        users.update(
            row[0] for row in rows
            if isinstance(row[0], str) and row[0].strip()
        )
    except Exception:
        logger.exception(
            "steward sweep: permissions enumeration failed; "
            "using cursor users only"
        )
    return sorted(users)


def run_sweep(
    store: NarrativeStore,
    *,
    log_path: Path | str | None = None,
    user_ids: list[str] | None = None,
    generate_fn: Callable | None = None,
    consent_reader: Callable[[str], bool] | None = None,
    batch_max: int = STEWARD_SWEEP_BATCH_MAX,
    meeting_provider: Callable[[str], Any] | None = None,
    claims_provider: Callable[[str], Any] | None = None,
    operation_reader: Callable[[str], Any] | None = None,
    observation_store: Any = None,
    conversation_span_provider: Callable[[str], Any] | None = None,
    discovery_context_provider: Callable[[str], Any] | None = None,
    archived_conversations_provider: Callable[[str], Any] | None = None,
) -> dict[str, SweepResult]:
    """One sweep pass over users (shared store instance, §3.3)."""
    if user_ids is None:
        user_ids = enumerate_sweep_users(store)
    results: dict[str, SweepResult] = {}
    for user_id in user_ids:
        results[user_id] = run_sweep_for_user(
            store,
            user_id,
            log_path=log_path,
            generate_fn=generate_fn,
            consent_reader=consent_reader,
            batch_max=batch_max,
            meeting_provider=meeting_provider,
            claims_provider=claims_provider,
            operation_reader=operation_reader,
            observation_store=observation_store,
            conversation_span_provider=conversation_span_provider,
            discovery_context_provider=discovery_context_provider,
            archived_conversations_provider=archived_conversations_provider,
        )
    return results


def start_sweep_loop(
    store: NarrativeStore,
    *,
    log_path: Path | str | None = None,
    interval_seconds: int = STEWARD_SWEEP_INTERVAL_SECONDS,
    generate_fn: Callable | None = None,
    consent_reader: Callable[[str], bool] | None = None,
    batch_max: int = STEWARD_SWEEP_BATCH_MAX,
    meeting_provider: Callable[[str], Any] | None = None,
    claims_provider: Callable[[str], Any] | None = None,
    operation_reader: Callable[[str], Any] | None = None,
    observation_store: Any = None,
    conversation_span_provider: Callable[[str], Any] | None = None,
    discovery_context_provider: Callable[[str], Any] | None = None,
    archived_conversations_provider: Callable[[str], Any] | None = None,
) -> tuple[threading.Thread, threading.Event]:
    """Start the daemon sweep loop (app assembly, guarded).

    Runs once immediately (startup-after-crash recovery does not
    wait for the next interval), then every interval. A failed pass
    is logged and never kills the loop. The loop shares the
    caller's store instance with the install path (§3.3).
    """
    stop = threading.Event()

    def _loop() -> None:
        while not stop.is_set():
            try:
                run_sweep(
                    store,
                    log_path=log_path,
                    generate_fn=generate_fn,
                    consent_reader=consent_reader,
                    batch_max=batch_max,
                    meeting_provider=meeting_provider,
                    claims_provider=claims_provider,
                    operation_reader=operation_reader,
                    observation_store=observation_store,
                    conversation_span_provider=conversation_span_provider,
                    discovery_context_provider=discovery_context_provider,
                    archived_conversations_provider=archived_conversations_provider,
                )
            except Exception:
                logger.exception("steward sweep: pass failed")
            stop.wait(interval_seconds)

    thread = threading.Thread(target=_loop, name="steward-sweep", daemon=True)
    thread.start()
    return thread, stop

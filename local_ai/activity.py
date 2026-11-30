"""
Layer 1: Universal ActivityEvent primitive.

Lightweight, append-only activity/event log for important system events.
This is NOT full event sourcing; it simply creates a causal timeline that
other modules (signals, radar, tasks) can reference.

Architecture: Views must not become models. Activity records events about
canonical entities (meeting, signal, task, etc.); it is not the storage for those entities.
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# JSONL ``ActivityEvent.source`` for coordination checkpoints (distinct from judgment ``evidence_source`` strings).
COORDINATION_ACTIVITY_SOURCE_SERVER_EXECUTION = "server-execution"
COORDINATION_ACTIVITY_SOURCE_CLIENT_TRACE = "zenaf-client-trace"


class ActivityType(str, Enum):
    """Event type: what happened. Use .value when logging."""

    MEETING_PROCESSED = "meeting_processed"
    SIGNAL_CREATED = "signal_created"
    SIGNAL_ACKNOWLEDGED = "signal_acknowledged"
    SIGNAL_LINKED = "signal_linked"
    SIGNAL_RESOLVED = "signal_resolved"
    SIGNAL_DISMISSED = "signal_dismissed"
    TASK_CREATED = "task_created"
    TASK_COMPLETED = "task_completed"
    TASK_UPDATED = "task_updated"
    TASK_DELETED = "task_deleted"
    # Entry-seat correction (O-I-5, C-3): an explicit visitor-initiated
    # waiver ("I already know") of a seat's keystone-1 task, recorded at
    # the waiver operation itself — never inferred from a bare task flip.
    KEYSTONE_WAIVED = "keystone_waived"
    INITIATIVE_CREATED = "initiative_created"
    INITIATIVE_UPDATED = "initiative_updated"
    INITIATIVE_DELETED = "initiative_deleted"
    PROJECT_CREATED = "project_created"
    PROJECT_UPDATED = "project_updated"
    PROJECT_DELETED = "project_deleted"
    IDEA_CREATED = "idea_created"
    IDEA_UPDATED = "idea_updated"
    IDEA_DELETED = "idea_deleted"
    # Coordination layer (execution checkpoints; pointers for execution_flow_reading judgments)
    EXECUTION_STEP_MATERIALIZED = "execution_step_materialized"
    AI_SUGGESTION_APPLIED = "ai_suggestion_applied"
    VE_EVALUATE_APPLIED = "ve_evaluate_applied"
    AI_ACTION_USER_TRACE = "ai_action_user_trace"
    # Server-emitted AiActionTrace lineage (routes with no client pushAiActionTrace)
    SERVER_AI_ACTION_TRACE = "server_ai_action_trace"


class ActivityEntityType(str, Enum):
    """Entity type: what the event refers to. Use .value when logging."""

    MEETING = "meeting"
    SIGNAL = "signal"
    TASK = "task"
    PROJECT = "project"
    INITIATIVE = "initiative"
    IDEA = "idea"


@dataclass
class ActivityEvent:
    id: str
    type: str  # ActivityType.value
    entity_type: str  # ActivityEntityType.value
    entity_id: str
    related_entity_id: str | None
    actor: str | None  # "system" or user id/email/name when available
    source: str  # e.g. "meeting-extraction", "inbox-triage", "doc-parse"
    detail: str | None
    created_at: str


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _new_id() -> str:
    try:
        from local_ai.vision_execution import models as M
        return M.new_id()
    except Exception:
        return f"act-{datetime.now(timezone.utc).timestamp()}"


def new_id() -> str:
    """Generate a new unique id (e.g. for a processed meeting). Use when you need to refer back later."""
    return _new_id()


def _activity_log_path() -> Path:
    """The durable activity record's home (A2, founder's ruling
    2026-11-29: COVER).

    The log lives under the canonical data directory — the same
    volume every store anchors to via ``hosted_config.data_dir()``
    — in its own ``activity`` store directory, following the
    /app/data stores' pattern. It is the ONE write path's single
    home: this function is the seam every writer and reader
    resolves, so the record survives machine replacement with its
    identity, chronology, and format unchanged. Before the ruling
    the path resolved to the machine-local repo root, and the
    record died with each machine; events from that era are gone
    and are not reconstructed — the durable record starts at this
    cutover.
    """
    from local_ai.hosted_config import data_dir

    return data_dir() / "activity" / "activity.log"


def log_activity(event: ActivityEvent) -> None:
    """Append an ActivityEvent to the JSONL log."""
    path = _activity_log_path()
    line = json.dumps(asdict(event), ensure_ascii=False)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception as e:
        logger.warning("Failed to write activity event %s: %s", event.id, e)


def log_activity_simple(
    *,
    type: str,
    entity_type: str,
    entity_id: str,
    related_entity_id: str | None = None,
    actor: str | None = "system",
    source: str,
    detail: str | None = None,
    created_at: str | None = None,
) -> str:
    """Convenience wrapper to create and log an ActivityEvent. Prefer ActivityType/ActivityEntityType .value for type/entity_type. Returns event id.

    ``created_at`` may be supplied by a caller that must know the
    record's timestamp (see log_activity_simple_dated); the log
    record carries exactly the supplied value.
    """
    ev = ActivityEvent(
        id=_new_id(),
        type=type,
        entity_type=entity_type,
        entity_id=entity_id,
        related_entity_id=related_entity_id,
        actor=actor,
        source=source,
        detail=detail,
        created_at=created_at or _now_iso(),
    )
    log_activity(ev)
    return ev.id


def log_activity_simple_dated(
    *,
    type: str,
    entity_type: str,
    entity_id: str,
    related_entity_id: str | None = None,
    actor: str | None = "system",
    source: str,
    detail: str | None = None,
) -> tuple[str, str]:
    """log_activity_simple, also returning the record's created_at.

    Steward D2 (packet §9.3): the log line is the origin record for
    an ordinary event, and derivation eligibility is established
    from its timestamp — the emitter's in-memory event must carry
    the same timestamp the log record was written with, so the
    live path never has to re-read the log to learn it.

    Implemented over log_activity_simple (resolved through the
    module namespace at call time) so the established call seam —
    including test doubles patched onto this module — is honored.
    """
    created_at = _now_iso()
    event_id = log_activity_simple(
        type=type,
        entity_type=entity_type,
        entity_id=entity_id,
        related_entity_id=related_entity_id,
        actor=actor,
        source=source,
        detail=detail,
        created_at=created_at,
    )
    return event_id, created_at


def get_recent_activity(limit: int = 100) -> list[ActivityEvent]:
    """Read activity.log and return parsed events in reverse chronological order (newest first)."""
    path = _activity_log_path()
    if not path.exists():
        return []
    events: list[ActivityEvent] = []
    try:
        with path.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    d = json.loads(line)
                    events.append(
                        ActivityEvent(
                            id=d.get("id", ""),
                            type=d.get("type", ""),
                            entity_type=d.get("entity_type", ""),
                            entity_id=d.get("entity_id", ""),
                            related_entity_id=d.get("related_entity_id"),
                            actor=d.get("actor"),
                            source=d.get("source", ""),
                            detail=d.get("detail"),
                            created_at=d.get("created_at", ""),
                        )
                    )
                except (json.JSONDecodeError, TypeError):
                    continue
    except OSError as e:
        logger.warning("Failed to read activity log: %s", e)
        return []
    # Reverse so newest first
    events.reverse()
    return events[:limit]


# ---------------------------------------------------------------------------
# Scope S store primitives (A2 durable transport, founder's ruling
# 2026-11-29: COVER — coverage/3). The activity record is a covered
# store under the erasure protocol: these are its census / wipe /
# recount / survivor-audit / export primitives, composed by
# local_ai/identity/erasure.py and service.build_takeout exactly
# like the other stores' primitives. Ownership of an event is its
# ``actor``: every writer records the acting user's id there (or
# "system" for installation-level events, which belong to no user
# and are never a user erasure's target). Retention follows the
# Memory Economics and Compression Contract — no expiry is imposed
# here; erasure under coverage/3 is the governance action that
# removes a user's events, and durability alone grants no reader
# any new access: every reader keeps the semantics it already had.
# ---------------------------------------------------------------------------


def _parse_activity_line(line: str) -> ActivityEvent | None:
    """Parse one log line; None for blank/unparseable lines."""
    line = line.strip()
    if not line:
        return None
    try:
        d = json.loads(line)
    except (json.JSONDecodeError, TypeError):
        return None
    if not isinstance(d, dict):
        return None
    return ActivityEvent(
        id=d.get("id", ""),
        type=d.get("type", ""),
        entity_type=d.get("entity_type", ""),
        entity_id=d.get("entity_id", ""),
        related_entity_id=d.get("related_entity_id"),
        actor=d.get("actor"),
        source=d.get("source", ""),
        detail=d.get("detail"),
        created_at=d.get("created_at", ""),
    )


def _resolve_activity_path(path: Path | str | None) -> Path:
    return Path(path) if path is not None else _activity_log_path()


def read_activity_events(
    path: Path | str | None = None,
) -> list[ActivityEvent]:
    """All parseable events in file order (chronology). Read-only:
    a missing file is an empty record, never created by reading."""
    resolved = _resolve_activity_path(path)
    if not resolved.exists():
        return []
    events: list[ActivityEvent] = []
    try:
        with resolved.open("r", encoding="utf-8") as f:
            for line in f:
                event = _parse_activity_line(line)
                if event is not None:
                    events.append(event)
    except OSError as e:
        logger.warning("Failed to read activity log: %s", e)
        return []
    return events


def activity_events_for_actor(
    actor: str, path: Path | str | None = None
) -> list[ActivityEvent]:
    """The events one user owns (actor == user id), in file order.
    The activity store's census/read set for erasure and its
    export source for takeout."""
    return [e for e in read_activity_events(path) if e.actor == actor]


def activity_event_count_for_actor(
    actor: str, path: Path | str | None = None
) -> int:
    """The activity store's recount for one user."""
    return len(activity_events_for_actor(actor, path))


def _rewrite_activity_log(
    path: Path,
    keep: Any,
) -> int:
    """Rewrite the log keeping the lines ``keep(raw, event)``
    accepts; returns the number of lines removed.

    Survivors are preserved byte-for-byte and in order — the
    record's chronology is load-bearing for replay. The rewrite is
    atomic (temp file in the same directory + os.replace), so a
    failure leaves either the old record or the new one, never a
    partial one. Unparseable lines parse to None and are kept
    unless ``keep`` decides otherwise: they are attributable to no
    one and no erasure may claim them.
    """
    if not path.exists():
        return 0
    raw_lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    kept: list[str] = []
    removed = 0
    for raw in raw_lines:
        event = _parse_activity_line(raw)
        if keep(raw, event):
            kept.append(raw)
        else:
            removed += 1
    if removed == 0:
        return 0
    import os

    tmp = path.with_name(path.name + ".rewrite-tmp")
    try:
        with tmp.open("w", encoding="utf-8") as f:
            f.writelines(kept)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except Exception:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    return removed


def activity_erase_for_actor(
    actor: str, path: Path | str | None = None
) -> int:
    """The activity store's wipe: remove exactly the given user's
    event lines. Every other line — other users' events, system
    events, unparseable lines — survives byte-for-byte, in order.
    Returns the number of lines removed."""
    resolved = _resolve_activity_path(path)
    return _rewrite_activity_log(
        resolved,
        lambda raw, event: event is None or event.actor != actor,
    )


def activity_audit_survivors(
    actor: str,
    erased_entity_ids: set[str],
    path: Path | str | None = None,
) -> dict[str, Any]:
    """The activity store's provenance audit of the survivors
    (the VE audit's semantics, one store over): no surviving event
    may be the erased user's own, and no surviving event scoped to
    the user or unscoped (system) may reference an erased entity
    id — such a survivor is a derivative the wipe missed and is
    removed here (the bounded mop-up the flow drives). A surviving
    event scoped to ANOTHER user that references an erased entity
    is reported as a failure and never deleted: owner scoping is
    absolute, and the honest outcome is an incomplete erasure, not
    another user's data destroyed.
    """
    resolved = _resolve_activity_path(path)
    events = read_activity_events(resolved)
    checked = len(events)
    failures: list[str] = []
    doomed: set[str] = set()
    for event in events:
        if event.actor == actor:
            doomed.add(event.id)
            continue
        references_erased = bool(
            erased_entity_ids
            and (
                event.entity_id in erased_entity_ids
                or (
                    event.related_entity_id is not None
                    and event.related_entity_id in erased_entity_ids
                )
            )
        )
        if not references_erased:
            continue
        if event.actor is None or event.actor == "system":
            doomed.add(event.id)
        else:
            failures.append(
                f"activity event {event.id} is scoped to another "
                "user but references an erased entity"
            )
    removed = 0
    if doomed:
        removed = _rewrite_activity_log(
            resolved,
            lambda raw, event: event is None or event.id not in doomed,
        )
    return {"checked": checked, "removed": removed, "failures": failures}


def activity_export_for_actor(
    actor: str, path: Path | str | None = None
) -> list[dict[str, Any]]:
    """The takeout section source: the user's events as plain
    dicts, in file order (chronology preserved)."""
    return [asdict(e) for e in activity_events_for_actor(actor, path)]



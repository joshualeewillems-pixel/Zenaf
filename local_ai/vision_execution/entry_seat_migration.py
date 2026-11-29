"""Entry-seat migration: preserve every visitor's open-door set (O-I-5).

One-time migration tooling for the Guardian entry-seat correction. The
backfill is DERIVED from each visitor's pre-change open-door set
(implementation addendum §2), not from any single seat's status:

    P = pre-change open-door set   (entry seat = the OLD entry seat)
    Q = post-change open-door set without backfill (entry = Guardian)
    backfill rows = P ∖ Q, minus the one exempted door below

Definitions (the gate's own, meeting.py + keystone_seeding.seat_unlocked):
a seat's keystone-1 door is open iff the seat is the entry seat, or the
entry seat's keystone-1 is Done, or the seat is recorded in seat_unlocks.
Door sets are computed over seats whose keystone-1 is NOT Done — a
completed seat needs no door.

The exemption: the OLD entry seat's own door is exempt from the superset
invariant only for a visitor who never completed the old entry
keystone-1 — evidenced by NEITHER seat_unlocks rows NOR a TASK_COMPLETED
activity entry for that keystone-1 task. For such a visitor the old
entry door was merely the default door, never earned, and its closure
is the correction working as intended. If either evidence exists, the
door was earned (the meeting happened; a later reopen is a re-begin)
and it is preserved like any other.

Rollback: rows recorded here are NEVER deleted — seat_unlocks is
append-only and earned unlocks are preserved; rollback is a code
revert only.

This module is not imported by any route and runs nothing on import.
Running the backfill against a live store writes visitor data and
requires its own explicit authorization (brief §7.4 / §10).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Collection, Mapping

from local_ai.council import keystones as KD
from local_ai.vision_execution import keystone_seeding
from local_ai.vision_execution import service as S

#: The entry seat before this correction (seed data at the pre-change
#: commit). Named here because the post-change seed data no longer
#: records which seat used to be the entry seat.
OLD_ENTRY_SEAT_REF = "conductor"

#: The entry seat after this correction.
NEW_ENTRY_SEAT_REF = keystone_seeding.ENTRY_SEAT_REF

_ALL_SEATS = tuple(s["seat_ref"] for s in KD.SEATS)


def open_door_set(
    k1_done: Mapping[str, bool],
    unlocks: Collection[str],
    entry_ref: str,
) -> set[str]:
    """Seats whose keystone-1 door is open under the given entry seat.

    Computed over seats whose keystone-1 is not Done: the entry seat's
    own door is always open; every other undone seat's door is open
    iff the entry seat's keystone-1 is Done or the seat is recorded
    in `unlocks`.
    """
    unlock_set = set(unlocks)
    entry_done = bool(k1_done.get(entry_ref))
    doors: set[str] = set()
    for ref in _ALL_SEATS:
        if k1_done.get(ref):
            continue  # completed — needs no door
        if ref == entry_ref or entry_done or ref in unlock_set:
            doors.add(ref)
    return doors


@dataclass
class VisitorDoorState:
    """One visitor's pre-change state, as the census reads it."""

    user_id: str
    #: seat_ref -> keystone-1 Done?
    k1_done: dict[str, bool] = field(default_factory=dict)
    #: seat_unlocks rows currently recorded for the visitor.
    unlocks: set[str] = field(default_factory=set)
    #: Whether the visitor has a keystone initiative at all.
    has_initiative: bool = True
    #: Evidence the OLD entry keystone-1 was ever completed: a
    #: TASK_COMPLETED activity entry exists for that task (seat_unlocks
    #: rows are the other evidence, read from `unlocks` directly).
    old_entry_completed_in_activity: bool = False


def old_entry_door_exempt(state: VisitorDoorState) -> bool:
    """Whether the old entry seat's door is exempt from preservation.

    Exempt only when the visitor never completed the old entry
    keystone-1: no seat_unlocks rows (rows are written only on an
    entry completion) and no TASK_COMPLETED activity evidence.
    """
    return not state.unlocks and not state.old_entry_completed_in_activity


def derive_backfill(state: VisitorDoorState) -> set[str]:
    """The seat_unlocks rows to record for one visitor: P ∖ Q, exempted.

    After recording these rows, the visitor's post-change open-door
    set is P ∪ Q ⊇ P, up to the exempted old-entry door.
    """
    pre = open_door_set(state.k1_done, state.unlocks, OLD_ENTRY_SEAT_REF)
    post = open_door_set(state.k1_done, state.unlocks, NEW_ENTRY_SEAT_REF)
    rows = pre - post
    if old_entry_door_exempt(state):
        rows.discard(OLD_ENTRY_SEAT_REF)
    return rows


def post_change_door_set(
    state: VisitorDoorState, backfill_rows: Collection[str]
) -> set[str]:
    """The visitor's open-door set after the given rows are recorded."""
    return open_door_set(
        state.k1_done,
        set(state.unlocks) | set(backfill_rows),
        NEW_ENTRY_SEAT_REF,
    )


def verify_preservation(state: VisitorDoorState) -> bool:
    """Superset check for one visitor, under the §2.2 exemption.

    True iff the post-change door set (after the derived backfill)
    contains the pre-change set, excepting the old entry seat's door
    when it is exempt.
    """
    pre = open_door_set(state.k1_done, state.unlocks, OLD_ENTRY_SEAT_REF)
    if old_entry_door_exempt(state):
        pre.discard(OLD_ENTRY_SEAT_REF)
    return post_change_door_set(state, derive_backfill(state)) >= pre


def classify_census_state(state: VisitorDoorState) -> list[str]:
    """Stop-class findings for one visitor's pre-change census state.

    Returns a list of stop reasons (empty = expected migration state).
    Stop classes (brief §7.3, as corrected): a row whose seat_ref is
    outside the seven canonical seats; rows for a user with no
    keystone initiative; a PARTIAL unlock set — under the pre-change
    code the only writer records all six non-entry seats at once, so
    any other non-empty set cannot be explained by a past entry
    completion. Unlock rows for unfinished seats are expected and are
    NOT a stop class.
    """
    stops: list[str] = []
    unknown = set(state.unlocks) - set(_ALL_SEATS)
    if unknown:
        stops.append(
            f"seat_unlocks rows with unknown seat_ref(s): {sorted(unknown)}"
        )
    if state.unlocks and not state.has_initiative:
        stops.append("seat_unlocks rows for a user with no keystone initiative")
    full_old_set = set(_ALL_SEATS) - {OLD_ENTRY_SEAT_REF}
    if state.unlocks and not unknown and set(state.unlocks) != full_old_set:
        stops.append(
            "partial seat_unlocks set "
            f"({sorted(state.unlocks)}): no pre-change writer produces "
            "a partial set, so it cannot be explained by a past entry "
            "completion"
        )
    return stops


# ---------------------------------------------------------------------------
# Live-state reading + the backfill runner (NOT run by this change)
# ---------------------------------------------------------------------------


def read_visitor_state(user_id: str) -> VisitorDoorState:
    """Read one visitor's pre-change state from the live stores.

    Read-only. The activity evidence scans the existing activity log
    for a TASK_COMPLETED entry naming the old entry seat's keystone-1
    task.
    """
    from local_ai.activity import ActivityType, get_recent_activity
    from local_ai.vision_execution import storage

    initiative = keystone_seeding.find_keystone_initiative(user_id)
    k1_done: dict[str, bool] = {}
    old_entry_k1_task_id: str | None = None
    if initiative is not None:
        project_ids = {
            p["id"]
            for p in S.list_projects(user_id)
            if p.get("initiative_id") == initiative["id"]
        }
        tasks_by_seat: dict[str, list[dict[str, Any]]] = {}
        for task in S.list_tasks(user_id):
            if task.get("project_id") in project_ids:
                ref = (task.get("seat_ref") or "").strip()
                if ref:
                    tasks_by_seat.setdefault(ref, []).append(task)
        for ref, seat_tasks in tasks_by_seat.items():
            ordered = keystone_seeding._chain_order(seat_tasks)
            if ordered:
                k1_done[ref] = ordered[0].get("status") == "Done"
                if ref == OLD_ENTRY_SEAT_REF:
                    old_entry_k1_task_id = ordered[0].get("id")
    completed_in_activity = False
    if old_entry_k1_task_id:
        for event in get_recent_activity(limit=100000):
            if (
                event.type == ActivityType.TASK_COMPLETED.value
                and event.entity_id == old_entry_k1_task_id
                and (event.actor or "") == str(user_id)
            ):
                completed_in_activity = True
                break
    return VisitorDoorState(
        user_id=user_id,
        k1_done=k1_done,
        unlocks=storage.get_seat_unlocks(user_id),
        has_initiative=initiative is not None,
        old_entry_completed_in_activity=completed_in_activity,
    )


def run_backfill_for_user(user_id: str) -> set[str]:
    """Record one visitor's derived backfill rows. Returns the rows.

    Raises ValueError on a census stop-class state — the migration
    stops and returns the finding for review rather than inventing a
    rule for it. Idempotent: record_seat_unlocks ignores duplicates,
    and re-deriving after a run yields no further rows.
    """
    state = read_visitor_state(user_id)
    stops = classify_census_state(state)
    if stops:
        raise ValueError(
            f"migration stop for user {user_id}: " + "; ".join(stops)
        )
    rows = derive_backfill(state)
    if rows:
        S.record_seat_unlocks(user_id, sorted(rows))
    return rows

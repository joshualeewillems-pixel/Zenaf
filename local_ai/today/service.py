"""Today aggregate: the ranked morning briefing.

Consumes the follow-through engine's nudge feed server-side (same process,
no HTTP loop) and applies the decided ranking policy (2026-10-18):

- must-see = cost-of-waiting, not importance
- tiers: must / should / could
- within-tier sort: the context envelope (Stakes x Reversibility x Time
  pressure); the envelope is derived conservatively from what the engine
  feed honestly carries, unknown elsewhere (never guessed)
- "someone waiting on you" outranks "due today"
- deck, not list: 3 cards + an opaque cursor (the "next" button)
- mode discovery is bottom-up and session-stateless: the client sends
  dismissed_ids / engaged_id / mode on each request; the server re-ranks
  from that alone. No server-side briefing session in v1.

ADHD rule (load-bearing): this API returns no counts, no totals, no badges.
The client must not render red dots off this feed.

Integration points (documented, not built in v1):
- open persona / unlock threads ("the seat wants to talk" — unlock
  mechanic not built yet)
- review-queue aging (unconfirmed proposals have no server-side home yet)
- per-seat live tensions (not built yet)
- the council's "stance" line for the day (heuristic or later)
- the "closing windows" must-tier member (no engine kind emits it yet)
"""

from __future__ import annotations

import base64
import binascii
import json
from datetime import datetime, timezone
from typing import Any

from local_ai.followthrough.service import seat_role_for_kind

#: Cards per deck page (the "next" button pages the rest).
DECK_SIZE = 3

TIER_MUST = "must"
TIER_SHOULD = "should"
TIER_COULD = "could"
TIER_ORDER = {TIER_MUST: 0, TIER_SHOULD: 1, TIER_COULD: 2}

#: Engine nudge kind -> base briefing tier. date_approaching is upgraded to
#: must when the due date is today (checked against the entity, not parsed
#: out of the why-text).
KIND_TIER = {
    "date_overdue": TIER_MUST,
    "date_approaching": TIER_SHOULD,
    "stalled": TIER_SHOULD,
    "commitment_open": TIER_SHOULD,
    "growth_stall": TIER_COULD,
}

#: W3 §7: the internal kind-based ranking hint. The kind IS the seat hint
#: for ranking/dismissal — it never leaves the server as an assigned
#: responsibility. The public `suggested_seat` on the nudge is null for
#: unassigned provenance tasks (W3 §2.9), so ranking, dismissal
#: weighting, the people-waiting lens, and the sort key read the hint
#: derived from the kind, never the public seat.
#:
#: Stage 2 §2: the hint is no longer a private copy of the mapping.
#: It derives from follow-through's ONE shared derivation,
#: ``seat_role_for_kind`` (SEAT_ROLE_BY_KIND in
#: local_ai/followthrough/service.py), and the buckets are keyed by
#: seat ROLE ID (champion for dates, guardian for stalled/commitments,
#: mentor for growth stalls) — this module previously keyed them by
#: display name (Conductor/Guardian/Gardener), a second, divergent
#: copy of the same mapping. The derived value lives only on the
#: enriched dict inside this module; it is never serialized in
#: `_public_item`, never sent to the client as a ranking field, and
#: never stored as a new column.

#: Exactly one pre-chewed next action per nudge kind. The briefing minimizes
#: decisions, not just items.
NEXT_ACTIONS: dict[str, tuple[str, str]] = {
    "date_overdue": ("done", "Mark done"),
    "date_approaching": ("open", "Open it"),
    "stalled": ("open", "Open it"),
    "commitment_open": ("make_task", "Make it a task"),
    "growth_stall": ("snooze", "Let it rest"),
}

#: Envelope level -> sort weight. Unknown is neutral (ties the lowest known
#: level): honest gaps neither boost nor sink an item.
_LEVEL_SCORE = {
    "stakes": {"life-altering": 3, "significant": 2, "low": 1, "unknown": 1},
    "reversibility": {"irreversible": 3, "costly": 2, "easily": 1, "unknown": 1},
    "time_pressure": {"urgent": 3, "deliberative": 2, "open-ended": 1, "unknown": 1},
}


def envelope_score(stakes: str, reversibility: str, time_pressure: str) -> int:
    """Within-tier sort weight from the context envelope.

    Only the three decided dimensions participate (Stakes x Reversibility x
    Time pressure). Unknown levels are neutral, never penalized.
    """
    s = _LEVEL_SCORE["stakes"].get(stakes, 1)
    r = _LEVEL_SCORE["reversibility"].get(reversibility, 1)
    t = _LEVEL_SCORE["time_pressure"].get(time_pressure, 1)
    return s + r + t


def _encode_cursor(offset: int) -> str:
    raw = json.dumps({"o": offset}).encode()
    return base64.urlsafe_b64encode(raw).decode()


def _decode_cursor(raw: str | None) -> int:
    if not raw:
        return 0
    try:
        data = json.loads(base64.urlsafe_b64decode(raw.encode()).decode())
        offset = int(data.get("o", 0))
        return max(0, offset)
    except (ValueError, binascii.Error, AttributeError, KeyError):
        return 0  # forgiving: a bad cursor restarts the deck


def _parse_day(raw: str | None):
    if not raw or not str(raw).strip():
        return None
    try:
        dt = datetime.fromisoformat(str(raw).strip())
    except ValueError:
        return None
    return dt.date()


class TodayService:
    """The briefing. ``ft`` is the follow-through service, ``ve`` the VE
    service module — both injectable for tests."""

    def __init__(self, ft: Any = None, ve: Any = None) -> None:
        if ft is None:
            from local_ai.followthrough.service import FollowthroughService
            from local_ai.followthrough.store import FollowthroughStore
            ft = FollowthroughService(FollowthroughStore())
        self.ft = ft
        if ve is None:
            from local_ai.vision_execution import service as ve_service
            ve = ve_service
        self.ve = ve

    # -- public API -----------------------------------------------------------
    def briefing(
        self,
        user_id: str,
        cursor: str | None = None,
        dismissed_ids: tuple[str, ...] | list[str] = (),
        engaged_id: str | None = None,
        mode: str | None = None,
    ) -> dict[str, Any]:
        """Rank the engine feed into a 3-card deck.

        Session-stateless: every interaction signal (dismissed_ids,
        engaged_id, mode) arrives on the request. A dismissed id is out of
        *this* briefing only ("not now"); the dismissal *pattern* down-weights
        that seat live ("not my mode").
        """
        feed = self.ft.compute_nudges(user_id) or []
        by_id = {n["id"]: n for n in feed if n.get("id")}

        dismissed = {d for d in (dismissed_ids or ()) if d}
        if engaged_id in dismissed:
            dismissed.discard(engaged_id)  # engaged wins a contradiction

        enriched = []
        for n in feed:
            if n["id"] in dismissed:
                continue
            enriched.append(self._enrich(user_id, n))

        # Dismissal pattern -> live seat down-weighting ("not my mode").
        # W3 §7: keyed by the INTERNAL kind hint, never the public seat
        # (null for unassigned provenance tasks).
        seat_dismissals: dict[str, int] = {}
        for did in dismissed:
            n = by_id.get(did)
            seat = seat_role_for_kind((n or {}).get("kind"))
            if seat:
                seat_dismissals[seat] = seat_dismissals.get(seat, 0) + 1

        engaged = by_id.get(engaged_id) if engaged_id else None
        suggested_mode = (engaged or {}).get("suggested_seat")
        mode_norm = (mode or "").strip().lower() or None

        # People-waiting promotion (see _enrich): unconditional in the
        # council briefing; inside a seat's lens, only the lens seat's own
        # people-waiting items promote to must. W3 §7: the lens reads the
        # INTERNAL kind hint, never the public seat.
        for e in enriched:
            if e["people_waiting"] and e["tier"] == TIER_SHOULD:
                seat = (e.get("ranking_seat") or "").strip().lower()
                if not mode_norm or seat == mode_norm:
                    e["tier"] = TIER_MUST

        def sort_key(e: dict[str, Any]):
            n = e["nudge"]
            # W3 §7: the sort-key lens reads the internal kind hint.
            seat = e.get("ranking_seat") or ""
            return (
                TIER_ORDER[e["tier"]],
                # The lens (Joshua, 2026-10-23): inside a tier, the mode
                # seat's own cards lead. Mode used to sit below
                # people-waiting as a third-place tiebreak, which made
                # every seat's deck identical in practice — a seat's
                # Today is now visibly its own, while must-tier urgency
                # still breaks through globally.
                -int(bool(mode_norm) and seat.strip().lower() == mode_norm),
                -int(e["people_waiting"]),
                seat_dismissals.get(seat, 0),
                -e["envelope_score"],
                n.get("created_at", ""),
            )

        enriched.sort(key=sort_key)

        # Deck dedupe: never the identical card twice. Duplicate
        # entities (same title, same why) arise when mining created a
        # project twice, and the store can race the same nudge in twice;
        # both render as the same card, so the deck collapses them.
        # Distinct nudges about one entity (different kinds, different
        # why) are legitimate and stay. Sorted order means the
        # best-ranked representative survives.
        seen_texts: set[tuple[str, str]] = set()
        deduped: list[dict[str, Any]] = []
        for e in enriched:
            n = e["nudge"]
            tkey = (
                (n.get("entity_title") or "").strip().lower(),
                (n.get("why") or "").strip().lower(),
            )
            if tkey[0] and tkey in seen_texts:
                continue
            seen_texts.add(tkey)
            deduped.append(e)
        enriched = deduped

        offset = _decode_cursor(cursor)
        page = enriched[offset : offset + DECK_SIZE]
        has_more = offset + DECK_SIZE < len(enriched)

        return {
            "items": [self._public_item(e) for e in page],
            "has_more": has_more,
            "cursor": _encode_cursor(offset + DECK_SIZE) if has_more else None,
            "suggested_mode": suggested_mode,
        }

    # -- enrichment -----------------------------------------------------------
    def _enrich(self, user_id: str, n: dict[str, Any]) -> dict[str, Any]:
        kind = n.get("kind")
        tier = KIND_TIER.get(kind, TIER_SHOULD)
        people_waiting = self._people_waiting(user_id, n)

        due_today = False
        if kind == "date_approaching":
            due_today = self._due_today(user_id, n)
            if due_today:
                tier = TIER_MUST

        # "Someone waiting on you" promotes a should-tier item to must —
        # applied in briefing(), not here, because the lens conditions it:
        # in a seat's own briefing only that seat's people-waiting items
        # promote (another seat's waiting person is the council view's
        # urgency, not this seat's).

        time_pressure = self._time_pressure(kind, due_today)
        score = envelope_score("unknown", "unknown", time_pressure)
        code, label = NEXT_ACTIONS.get(kind, ("open", "Open it"))
        return {
            "nudge": n,
            "tier": tier,
            "people_waiting": people_waiting,
            "envelope_score": score,
            "next_action": {"code": code, "label": label},
            # W3 §7: the internal ranking seat — the kind hint, read
            # from the kind, never from the public suggested_seat
            # (which is null for unassigned provenance tasks).
            "ranking_seat": seat_role_for_kind(kind),
        }

    def _people_waiting(self, user_id: str, n: dict[str, Any]) -> bool:
        """V1 heuristic: the entity links a person. Tasks via assignee_id;
        projects via supporting_owner_ids. Commitments carry no person link
        in v1. A missing entity (None) is not waiting — False. A storage
        exception propagates (W3 §2.6): an error must fail visibly, never
        masquerade as 'nobody waiting'."""
        etype, eid = n.get("entity_type"), n.get("entity_id")
        if etype == "task":
            t = self.ve.get_task(eid, user_id)
            return bool(t and (t.get("assignee_id") or "").strip())
        if etype == "project":
            p = self.ve.get_project(eid, user_id)
            if not p:
                return False
            raw = p.get("supporting_owner_ids") or "[]"
            try:
                ids = json.loads(raw) if isinstance(raw, str) else raw
            except (ValueError, TypeError):
                return False
            return bool(ids)
        return False

    def _due_today(self, user_id: str, n: dict[str, Any]) -> bool:
        """A missing entity (None) is not due today — False. A storage
        exception propagates (W3 §2.6)."""
        if n.get("entity_type") != "task":
            return False
        t = self.ve.get_task(n.get("entity_id"), user_id)
        due = _parse_day((t or {}).get("due_date"))
        return due is not None and due == datetime.now(timezone.utc).date()

    @staticmethod
    def _time_pressure(kind: str | None, due_today: bool) -> str:
        if kind == "date_overdue":
            return "urgent"
        if kind == "date_approaching":
            return "urgent" if due_today else "deliberative"
        return "unknown"

    # -- response shaping (stable contract for the frontend) -------------------
    @staticmethod
    def _public_item(e: dict[str, Any]) -> dict[str, Any]:
        n = e["nudge"]
        item = {
            "id": n["id"],
            "kind": n.get("kind"),
            "tier": e["tier"],
            "entity_type": n.get("entity_type"),
            "entity_id": n.get("entity_id"),
            "entity_title": n.get("entity_title", ""),
            "why": n.get("why", ""),
            "suggested_seat": n.get("suggested_seat"),
            "people_waiting": e["people_waiting"],
            "next_action": e["next_action"],
        }
        # W3 §4.3 / Q1: both surfaces carry the origin identically.
        # The key is present only when the nudge carries provenance
        # (and the kill switch is ON) — a legacy/manual task carries
        # no origin key at all, byte-identical to today's shape.
        if "origin" in n:
            item["origin"] = n["origin"]
        return item

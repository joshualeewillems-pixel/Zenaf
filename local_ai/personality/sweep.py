"""Candidate-derivation sweep (A4, 2026-11-29).

The candidate-derivation mechanism (`seed_from_signals`) existed for
weeks behind a manual endpoint nobody invoked in production: eligible
approved signals sat idle from 2026-10-15 and `profile_candidates`
stayed at zero. This sweep replaces that dormant manual dependency
with the codebase's standing sweep rhythm — a service-level pass on
the same 60-second daemon cadence as the steward sweep and the
encounter-recovery sweep, installed the same guarded way in
api/main.py. It is not a new scheduler subsystem.

What a pass does, per user with eligible material:

- RE-CHECKS every gate at sweep time, fail-closed: an active identity
  license (the seed route's requirement), the user's development
  authorization (the seed route's requirement — steward_derivation
  flag AND consent version "permissions-v3"; founder directions
  2026-12-07 13:20 + 13:28 PT, audit §6), signal ownership
  scope (import-session signals must belong to the active license —
  the seed route's scoping rule; session-less first-party signals
  must carry the user as their actor), and eligibility state (the
  signal's canonical status is read fresh and must be "pending" or
  "approved" — visitor confirmation is a record, not a gate on
  prompt-layer eligibility; rejected signals are never eligible).
- Excludes flagged rows STRUCTURALLY: the historical manual-retrofit
  cohort and any row whose provenance asserts an approval its
  canonical status does not record are never touched, promoted, or
  consumed — they are counted and reported, nothing more.
- Derives through the EXISTING mechanism (`seed_from_signals`),
  which proposes candidates only: no auto-approval, no publication,
  nothing renders from a sweep product without the existing
  review/publication path. Idempotence is the mechanism's own
  (candidate `source` markers), so a second pass over the same
  eligible set proposes nothing new.
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass, field
from typing import Callable

from local_ai.personality.seed import RETROFIT_SOURCE, derivation_block_reason

logger = logging.getLogger(__name__)

#: Sweep cadence — the same 60s rhythm as the steward sweep and the
#: encounter-recovery sweep. The loop also runs once immediately at
#: start (startup-after-crash recovery), like both of them.
SWEEP_INTERVAL_SECONDS = 60

#: Bounds: a pass never enumerates more users than this, and the seed
#: mechanism's own per-user limit (200 signals) applies unchanged.
MAX_USERS_PER_PASS = 50

_SIGNAL_STATUSES = ("approved", "pending", "rejected")


@dataclass
class SweepUserResult:
    user_id: str
    proposed: int = 0
    candidate_ids: list[str] = field(default_factory=list)
    eligible_signal_ids: list[str] = field(default_factory=list)
    flagged_excluded: int = 0
    skipped_reason: str | None = None
    error: str | None = None


def _is_flagged(sig) -> bool:
    """The founder-flagged cohort: manual-retrofit rows and any row
    whose provenance asserts an approval its status does not record."""
    prov = sig.provenance or {}
    if prov.get("source") == RETROFIT_SOURCE:
        return True
    return "approved_by" in prov and sig.status != "approved"


def _all_signals(signals_store) -> list:
    out: list = []
    for status in _SIGNAL_STATUSES:
        out.extend(signals_store.list_signals(status=status))
    return out


def _owned(sig, sessions: dict, license_id: str, user_id: str) -> bool:
    """Scope re-check: whose material is this signal?

    Import-session signals belong to the user only when their session
    is anchored under the active license (the seed route's rule,
    default-deny for unknown sessions). Session-less signals are
    first-party product records (reviews, claim verdicts); their
    schema-level ownership is the actor field ("owner user id").
    """
    if sig.session_id:
        sess = sessions.get(sig.session_id)
        if sess is None:
            return False
        prov = (sess.provenance if sess else {}) or {}
        return prov.get("license_id") == license_id
    return sig.actor == user_id


class _EligibleSignalsView:
    """The scoped signals view handed to the seed mechanism — the
    same shape as the seed route's wrapper, narrowed further to the
    sweep's re-checked eligible set."""

    def __init__(self, eligible: list) -> None:
        self._eligible = eligible

    def list_signals(self, status: str = "approved") -> list:
        if status not in ("pending", "approved"):
            return []
        return [s for s in self._eligible if s.status == status]


def collect_user_material(signals_store, user_id: str, license_id: str):
    """One user's (eligible, flagged_count) under a fresh read.

    Eligible = owned by the user, canonically pending or approved
    right now, and not barred from derivation. Flagged rows are
    counted for the user's owned material only and are never
    returned as eligible, whatever their status.
    """
    sessions = {s.session_id: s for s in signals_store.list_sessions()}
    eligible: list = []
    flagged = 0
    for sig in _all_signals(signals_store):
        if not _owned(sig, sessions, license_id, user_id):
            continue
        if _is_flagged(sig):
            flagged += 1
            continue
        if sig.status not in ("pending", "approved"):
            continue
        if derivation_block_reason(sig) is not None:
            continue
        eligible.append(sig)
    return eligible, flagged


def run_sweep_for_user(
    user_id: str,
    *,
    personality_store,
    signals_store,
    identity_store=None,
    consent_connection=None,
) -> SweepUserResult:
    """One user's derivation pass. Gates re-checked, fail-closed;
    a closed gate is a skip with a named reason, never an error.

    ``consent_connection`` is the injectable permissions connection
    the consent readers accept (tests pass a tmp permissions
    database); production omits it.
    """
    from local_ai.identity.service import get_license
    from local_ai.narrative.consent import development_authorization_allowed

    result = SweepUserResult(user_id=user_id)

    lic = get_license(store=identity_store)
    if lic is None or lic.status != "active":
        result.skipped_reason = "no_active_license"
        return result
    if not development_authorization_allowed(
        user_id, connection=consent_connection
    ):
        result.skipped_reason = "development_authorization_not_granted"
        return result

    eligible, flagged = collect_user_material(signals_store, user_id, lic.license_id)
    result.eligible_signal_ids = [s.signal_id for s in eligible]
    result.flagged_excluded = flagged
    if not eligible:
        return result

    from local_ai.personality.seed import seed_from_signals

    made = seed_from_signals(personality_store, _EligibleSignalsView(eligible), user_id)
    result.proposed = len(made)
    result.candidate_ids = [c.candidate_id for c in made]
    return result


def enumerate_sweep_users(signals_store) -> list[str]:
    """Users with potentially eligible material: the distinct actors
    of canonically pending or approved signals, bounded per pass.
    The per-user gates still decide; enumeration only bounds the work."""
    actors: list[str] = []
    seen: set[str] = set()
    for status in ("pending", "approved"):
        for sig in signals_store.list_signals(status=status):
            actor = (sig.actor or "").strip()
            if actor and actor not in seen:
                seen.add(actor)
                actors.append(actor)
                if len(actors) >= MAX_USERS_PER_PASS:
                    return actors
    return actors


def run_candidate_derivation_sweep(
    *,
    signals_store=None,
    identity_store=None,
    personality_store_factory: Callable[[str], object] | None = None,
    consent_connection=None,
) -> list[SweepUserResult]:
    """One full pass over every user with eligible material.

    A failure for one user never loses the rest (the sweep idiom);
    it is recorded on that user's result instead of raised.
    """
    if signals_store is None:
        from local_ai.presence_ingest.store import shared_presence_store

        signals_store = shared_presence_store()
    if personality_store_factory is None:
        from local_ai.personality.store import PersonalityStore

        personality_store_factory = lambda uid: PersonalityStore(user_id=uid)  # noqa: E731

    results: list[SweepUserResult] = []
    for user_id in enumerate_sweep_users(signals_store):
        try:
            results.append(
                run_sweep_for_user(
                    user_id,
                    personality_store=personality_store_factory(user_id),
                    signals_store=signals_store,
                    identity_store=identity_store,
                    consent_connection=consent_connection,
                )
            )
        except Exception as exc:  # noqa: BLE001 — one user never loses the rest
            logger.exception("candidate-derivation sweep failed for user %s", user_id)
            results.append(SweepUserResult(user_id=user_id, error=str(exc)))
    return results


def start_sweep_loop(
    interval_seconds: int = SWEEP_INTERVAL_SECONDS,
) -> threading.Event:
    """Install the recurring pass: once immediately, then on the
    codebase's 60s sweep cadence, on a daemon thread. Returns the
    stop event. A failed pass never kills the loop."""
    stop = threading.Event()

    def _loop() -> None:
        while not stop.is_set():
            try:
                results = run_candidate_derivation_sweep()
                for r in results:
                    if r.proposed:
                        print(
                            "  candidate-derivation sweep: "
                            f"user {r.user_id} +{r.proposed} candidate(s)"
                        )
            except Exception as exc:  # noqa: BLE001 — the sweep never dies
                print(f"  candidate-derivation sweep FAILED: {exc}")
            stop.wait(interval_seconds)

    threading.Thread(
        target=_loop, daemon=True, name="candidate-derivation-sweep"
    ).start()
    return stop

"""Account closure — Governance Completion Step 6 (DEC-5 (i-a) +
(ii-b), founder-ruled 2026-12-07).

Closure is erasure-plus-teardown built THROUGH the existing
governed erasure machinery — no parallel deletion system:

  (a) initiation + write freeze — a signed closure operation
      record (a DISTINCT operation kind in the identity store's
      operation machinery; the erasure phase below keeps binding
      the standing delete:execute/1.5 generation — closure mints
      no erasure generation) and the VE account row's state set
      to 'closing', which the freeze choke points enforce;
  (b) the governed erasure phase — run_erasure_flow under its
      standing /1.5 binding, exactly as POST /identity/delete
      runs it. Held cells A3/A4/P2 are never written by that
      flow, and closure adds no path that writes them;
  (c) teardown — the account infrastructure every coverage
      statement excluded by name ("remain until account
      closure"): the VE account row, sessions, the LLM profile
      and provider credentials, notification settings, and the
      consent row user_permissions_settings (+ stance history)
      disposed AT CLOSURE (the DEC-1 consent-preservation
      amendment is not adopted and does not apply here — the
      closure path and the selective-erasure path stay distinct),
      plus invite records naming the user;
  (d) identity residue disposition per (ii-b) — historical
      receipts and the consent history are DESTROYED; a single
      content-free closure receipt survives (see store.py's
      residue definition);
  (e) completion verification — a post-closure census re-read
      from the stores, recorded in the operation record; nothing
      is assumed from the phases' own reports.

Successful account TERMINATION is distinguished from complete
ERASURE throughout: a closure whose erasure phase is incomplete
solely because jointly held provenance records were held
(A3/A4/P2) still terminates the account, and its outcome reports
``erasure_complete == False`` with the incomplete-by-hold
disposition stated explicitly. No string in this module
describes such an outcome as comprehensive or complete deletion.
An erasure incomplete for any OTHER reason refuses closure
before teardown: the account stays frozen, the operation stays
standing, and invoking closure again resumes it.

Recovery: the operation record's phase is the resume cursor.
Every phase after initiation is idempotent (the erasure flow
resumes its own standing operation; teardown deletes zero rows
on a re-run; residue destruction is a delete of what remains).
Abandonment exists only before teardown (after teardown the
account row and sessions are gone and there is nothing to
un-freeze): abandoning lifts the freeze and leaves the account
infrastructure intact; a completed erasure phase is NOT undone
by abandonment — it stands as the selective erasure it was.

Freeze coverage (honest bounds): while 'closing' stands,
  * every authenticated HTTP route except POST
    /identity/close-account is refused at get_current_user (the
    choke point all authenticated routes share) — this covers
    HTTP writes and HTTP derivation entry points;
  * the steward derivation gates (narrative/consent.py) resolve
    to False, so derivation and candidate capture do not run;
  * VE storage refuses new sessions and profile writes.
In-process callers that bypass HTTP and call store primitives
directly are NOT covered by the freeze; the freeze is an
account-state guard at the system's entry choke points, not a
database lock. That limit is stated, not papered over.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any
from uuid import uuid4

from .erasure import ErasureRefused, _resolve_ve_connection, run_erasure_flow
from .signing import sign_mapping
from .store import IdentityStore

logger = logging.getLogger(__name__)

#: The typed confirmation the closure route/service require.
CLOSURE_CONFIRMATION = "CLOSE ACCOUNT"

#: Operation kind recorded on every closure operation row —
#: distinct from the erasure operation token (delete:execute/1.5),
#: which governs only the erasure phase's manifest.
CLOSURE_OPERATION_KIND = "account_closure"

_PHASES = ("initiated", "erasure_done", "teardown_done", "residue_done", "completed")


class ClosureRefused(ErasureRefused):
    """The closure flow refused; the account state is exactly
    determinable from the closure operation record (or, when
    refusal precedes initiation, nothing was changed at all)."""


class ClosureInterrupted(Exception):
    """Test seam: raised after a phase is durably recorded when
    the caller asked to interrupt there, simulating a crash
    between phases. Never raised in production paths."""

    def __init__(self, phase: str) -> None:
        super().__init__(f"closure interrupted after phase: {phase}")
        self.phase = phase


def _utcnow() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).isoformat()


def _save_op(store: IdentityStore, payload: dict[str, Any]) -> dict[str, Any]:
    payload = dict(payload)
    payload["updated_at"] = _utcnow()
    store.save_closure_operation(
        payload["operation_id"], payload, sign_mapping(payload)
    )
    return payload


def _outcome(payload: dict[str, Any]) -> dict[str, Any]:
    """The closure outcome in the ruling's terms: termination
    distinct from erasure completeness, with the
    incomplete-by-hold disposition stated when it applies."""
    erasure = payload.get("erasure") or {}
    incomplete_by_hold = bool(erasure.get("incomplete_by_hold"))
    terminated = payload.get("status") == "completed"
    if incomplete_by_hold:
        detail = (
            "Account terminated. The governed erasure is "
            "INCOMPLETE for jointly held material: "
            f"{erasure.get('held_records', 0)} registered records "
            "were held because they are shared with, or belong in "
            "part to, another user; they were not deleted and "
            "remain standing. This closure is not a comprehensive "
            "deletion of that held material. Backups, snapshots, "
            "and provider-side records are outside this action's "
            "reach."
        )
    elif terminated:
        detail = (
            "Account terminated, and the governed erasure "
            "completed and verified under its bound coverage "
            "statement. Backups, snapshots, and provider-side "
            "records are outside this action's reach."
        )
    else:
        detail = (
            "Account closure has not completed; the account state "
            "is recorded on the closure operation and closure can "
            "be resumed or abandoned."
        )
    return {
        "operation_id": payload.get("operation_id"),
        "status": payload.get("status"),
        "phase": payload.get("phase"),
        "account_terminated": terminated,
        "erasure_complete": bool(erasure.get("complete")),
        "incomplete_by_hold": incomplete_by_hold,
        "provenance_held_records": int(erasure.get("held_records") or 0),
        "teardown_counts": dict(payload.get("teardown_counts") or {}),
        "invites_deleted": int(payload.get("invites_deleted") or 0),
        "closure_receipt_id": payload.get("closure_receipt_id"),
        "detail": detail,
    }


def _resolve_invite_store(invite_store: Any, invite_db_path: Any):
    """The invite store for teardown: an explicit store wins, then
    an explicit path, then the auth routes' own store — only when
    its database file already exists (counting must not create
    one). Returns None when there is no invite database."""
    if invite_store is not None:
        return invite_store
    from api.routes.auth_routes import InviteStore, _INVITE_DB

    if invite_db_path is not None:
        path = Path(invite_db_path)
        if not path.exists():
            return None
        return InviteStore(path)
    if not _INVITE_DB.exists():
        return None
    from api.routes.auth_routes import _get_invite_store

    return _get_invite_store()


def run_account_closure(
    *,
    requesting_user_id: str,
    identity_store: IdentityStore,
    narrative_store: Any = None,
    observation_store: Any = None,
    presence_store: Any = None,
    presence_upload_root: Path | None = None,
    presence_db_path: Path | None = None,
    ve_connection: Any = None,
    ve_db_path: Path | None = None,
    development_store: Any = None,
    development_db_path: Path | None = None,
    provenance_store: Any = None,
    provenance_db_path: Path | None = None,
    invite_store: Any = None,
    invite_db_path: Path | None = None,
    owner_resolver: Any = None,
    log_path: Path | str | None = None,
    _interrupt_after: str | None = None,
) -> dict[str, Any]:
    """Run (or resume) the account closure for the resolved owner.

    The caller (service.close_account) has already verified the
    typed confirmation. Returns the outcome dict (see _outcome).
    Raises ClosureRefused for the fail-closed states; on any
    refusal after initiation the operation record states exactly
    which phase stands, and the account remains frozen until the
    closure completes or is abandoned.
    """
    from local_ai.vision_execution import storage as ve_storage

    resolver_fn = owner_resolver
    if resolver_fn is None:
        from .erasure import _default_owner_resolver

        resolver_fn = _default_owner_resolver
    owner_id = resolver_fn()
    if not owner_id or requesting_user_id != owner_id:
        raise ClosureRefused(
            "Account closure refused: the authenticated session "
            "does not resolve to this installation's owner record. "
            "Nothing was changed."
        )
    user = owner_id

    ve_conn = ve_connection
    if ve_conn is None:
        ve_conn = _resolve_ve_connection(ve_db_path)

    # -- Standing operation: resume, report, or conflict. ---------
    payload, verified = identity_store.latest_closure_operation(user)
    if payload is not None and not verified:
        raise ClosureRefused(
            "Account closure refused: the standing closure "
            "operation record does not verify against its "
            "signature. Nothing was changed."
        )
    if payload is not None and payload.get("status") == "completed":
        return _outcome(payload)
    if payload is not None and payload.get("status") == "closing":
        pass  # resume below from the recorded phase
    else:
        # Fresh initiation (no operation, or the last one was
        # abandoned). A surviving closure receipt with no standing
        # operation is a state this protocol cannot produce.
        if identity_store.get_closure_receipt(user) is not None:
            raise ClosureRefused(
                "Account closure refused: a closure receipt "
                "already stands for this account with no closure "
                "operation record. Nothing was changed."
            )
        payload = {
            "operation_id": f"cls-op-{uuid4().hex[:12]}",
            "kind": CLOSURE_OPERATION_KIND,
            "user_id": user,
            "status": "closing",
            "phase": "initiated",
            "created_at": _utcnow(),
            "erasure": {},
            "teardown_counts": {},
            "invites_deleted": 0,
            "destroyed_counts": {},
            "census": {},
            "closure_receipt_id": None,
        }
        payload = _save_op(identity_store, payload)
        # (a) The write freeze stands from initiation.
        if ve_conn is not None:
            ve_storage.set_account_state(ve_conn, user, "closing")
            ve_conn.commit()
        if _interrupt_after == "initiated":
            raise ClosureInterrupted("initiated")

    phase = payload.get("phase") or "initiated"

    # -- (b) The governed erasure phase (standing /1.5 binding). --
    if phase in ("initiated", "erasure"):
        try:
            receipt = run_erasure_flow(
                requesting_user_id=user,
                identity_store=identity_store,
                narrative_store=narrative_store,
                observation_store=observation_store,
                presence_store=presence_store,
                presence_upload_root=presence_upload_root,
                presence_db_path=presence_db_path,
                ve_connection=ve_conn,
                ve_db_path=ve_db_path,
                development_store=development_store,
                development_db_path=development_db_path,
                provenance_store=provenance_store,
                provenance_db_path=provenance_db_path,
                owner_resolver=resolver_fn,
                log_path=log_path,
            )
        except ErasureRefused as exc:
            payload["phase"] = "erasure"
            payload = _save_op(identity_store, payload)
            raise ClosureRefused(str(exc)) from exc
        stores = dict(receipt.summary.get("stores") or {})
        held = int(receipt.summary.get("provenance_held_records") or 0)
        complete = bool(stores) and all(
            status == "verified" for status in stores.values()
        )
        incomplete_by_hold = (
            not complete
            and held > 0
            and stores.get("provenance") == "incomplete"
            and all(
                status == "verified"
                for name, status in stores.items()
                if name != "provenance"
            )
        )
        payload["erasure"] = {
            "complete": complete,
            "incomplete_by_hold": incomplete_by_hold,
            "held_records": held,
            "stores": stores,
        }
        if not complete and not incomplete_by_hold:
            # Incomplete beyond the hold: closure does NOT proceed
            # to teardown. The operation stays standing and
            # resumable; the account stays frozen.
            payload["phase"] = "erasure"
            payload = _save_op(identity_store, payload)
            raise ClosureRefused(
                "Account closure refused at the erasure phase: "
                "the governed erasure is incomplete for reasons "
                "other than jointly held material, so the account "
                "has not been torn down. The closure operation "
                "remains standing; invoking closure again resumes "
                "it under its original boundary."
            )
        payload["phase"] = "erasure_done"
        payload = _save_op(identity_store, payload)
        if _interrupt_after == "erasure_done":
            raise ClosureInterrupted("erasure_done")
        phase = "erasure_done"

    # -- (c) Teardown of the account infrastructure. --------------
    if phase == "erasure_done":
        email = ""
        display_name = ""
        teardown_counts: dict[str, int] = {}
        if ve_conn is not None:
            row = ve_conn.execute(
                "SELECT email, display_name FROM users WHERE id = ?",
                (user,),
            ).fetchone()
            if row is not None:
                email = str(row["email"] or "")
                display_name = str(row["display_name"] or "")
            teardown_counts = ve_storage.ve_closure_teardown(ve_conn, user)
            ve_conn.commit()
        # Only hashes of the email / display name are recorded:
        # the operation record survives closure, and it must not
        # become a retained copy of the identity it closed. The
        # hashes are enough for the verification recount of the
        # invites teardown (InviteStore.count_naming_hashed).
        import hashlib

        payload["account_email_sha256"] = (
            hashlib.sha256(email.strip().lower().encode("utf-8")).hexdigest()
            if email
            else ""
        )
        payload["account_display_name_sha256"] = (
            hashlib.sha256(display_name.strip().encode("utf-8")).hexdigest()
            if display_name
            else ""
        )
        payload["teardown_counts"] = teardown_counts
        invites = _resolve_invite_store(invite_store, invite_db_path)
        if invites is not None:
            payload["invites_deleted"] = int(
                payload.get("invites_deleted") or 0
            ) + invites.delete_naming(email=email, display_name=display_name)
        payload["phase"] = "teardown_done"
        payload = _save_op(identity_store, payload)
        if _interrupt_after == "teardown_done":
            raise ClosureInterrupted("teardown_done")
        phase = "teardown_done"

    # -- (d) Identity residue disposition (DEC-5 (ii-b)). ---------
    if phase == "teardown_done":
        payload["destroyed_counts"] = (
            identity_store.destroy_history_for_closure()
        )
        closed_at = payload.get("closed_at") or _utcnow()
        receipt_id = payload.get("closure_receipt_id") or (
            f"cls-{uuid4().hex[:12]}"
        )
        identity_store.save_closure_receipt(
            receipt_id=receipt_id,
            user_id=user,
            closed_at=closed_at,
            operation_id=payload["operation_id"],
            signature=sign_mapping(
                {
                    "receipt_id": receipt_id,
                    "user_id": user,
                    "closed_at": closed_at,
                    "operation_id": payload["operation_id"],
                }
            ),
        )
        payload["closed_at"] = closed_at
        payload["closure_receipt_id"] = receipt_id
        payload["phase"] = "residue_done"
        payload = _save_op(identity_store, payload)
        if _interrupt_after == "residue_done":
            raise ClosureInterrupted("residue_done")
        phase = "residue_done"

    # -- (e) Completion verification: re-read the stores. ---------
    if phase == "residue_done":
        problems: list[str] = []
        census: dict[str, Any] = {}
        if ve_conn is not None:
            census["vision_execution"] = ve_storage.ve_closure_census(
                ve_conn, user
            )
            if any(census["vision_execution"].values()):
                problems.append(
                    "account infrastructure rows remain after teardown"
                )
        census["identity_receipts_remaining"] = len(
            identity_store.list_receipts()
        )
        if census["identity_receipts_remaining"]:
            problems.append("historical receipts remain after closure")
        census["identity_scope_events_remaining"] = len(
            identity_store.list_scope_events()
        )
        if census["identity_scope_events_remaining"]:
            problems.append("consent history remains after closure")
        if identity_store.get_closure_receipt(user) is None:
            problems.append("the closure receipt does not stand")
        lic = identity_store.get_license()
        census["license_status"] = lic.status if lic else "absent"
        if lic is not None and lic.status != "terminated":
            problems.append("the license is not tombstoned")
        invites = _resolve_invite_store(invite_store, invite_db_path)
        if invites is not None:
            remaining = invites.count_naming_hashed(
                email_sha256=str(payload.get("account_email_sha256") or ""),
                display_name_sha256=str(
                    payload.get("account_display_name_sha256") or ""
                ),
            )
            census["invites_naming_user_remaining"] = remaining
            if remaining:
                problems.append("invite records naming the user remain")
        payload["census"] = census
        if problems:
            payload["phase"] = "verification_failed"
            payload = _save_op(identity_store, payload)
            raise ClosureRefused(
                "Account closure verification failed: "
                + "; ".join(problems)
                + ". The closure operation remains standing and "
                "can be resumed; the account state is exactly as "
                "recorded on the operation."
            )
        payload["status"] = "completed"
        payload["phase"] = "completed"
        payload = _save_op(identity_store, payload)
    return _outcome(payload)


def abandon_account_closure(
    *,
    requesting_user_id: str,
    identity_store: IdentityStore,
    ve_connection: Any = None,
    ve_db_path: Path | None = None,
    owner_resolver: Any = None,
) -> dict[str, Any]:
    """Abandon a standing closure before teardown.

    Lifts the write freeze (the VE account state returns to
    'active') and marks the operation abandoned. A completed
    erasure phase is NOT undone — it stands as the selective
    erasure it was; only the closure is abandoned. From
    teardown_done onward abandonment does not exist: the account
    row and sessions are already destroyed, and the only exit is
    completion (resume)."""
    from local_ai.vision_execution import storage as ve_storage

    resolver_fn = owner_resolver
    if resolver_fn is None:
        from .erasure import _default_owner_resolver

        resolver_fn = _default_owner_resolver
    owner_id = resolver_fn()
    if not owner_id or requesting_user_id != owner_id:
        raise ClosureRefused(
            "Closure abandonment refused: the authenticated "
            "session does not resolve to this installation's "
            "owner record. Nothing was changed."
        )
    payload, verified = identity_store.latest_closure_operation(owner_id)
    if payload is None or payload.get("status") != "closing":
        raise ClosureRefused(
            "Closure abandonment refused: no closure operation "
            "stands open for the covered user. Nothing was changed."
        )
    if not verified:
        raise ClosureRefused(
            "Closure abandonment refused: the standing closure "
            "operation record does not verify. Nothing was changed."
        )
    if payload.get("phase") not in ("initiated", "erasure", "erasure_done"):
        raise ClosureRefused(
            "Closure abandonment refused: the standing closure "
            f"is at phase {payload.get('phase')}; teardown has "
            "already run, so the only exit is completion by "
            "resuming the closure. Nothing was changed."
        )
    ve_conn = ve_connection
    if ve_conn is None:
        ve_conn = _resolve_ve_connection(ve_db_path)
    if ve_conn is not None:
        ve_storage.set_account_state(ve_conn, owner_id, "active")
        ve_conn.commit()
    payload["status"] = "abandoned"
    payload = _save_op(identity_store, payload)
    return _outcome(payload)

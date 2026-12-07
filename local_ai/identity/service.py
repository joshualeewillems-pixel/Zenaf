"""Identity-license service: issue/verify, consent ledger, takeout, deletion.

Ownership model:
- issue_license() is idempotent and must precede any import of the user's
  presence — the license is what makes imported data *theirs*.
- Every use is gated by scopes (default-deny, revocable).
- build_takeout() exports everything; delete_all() deletes the owner's
  deletable footprint and returns a signed receipt. The wired
  (route) path runs the Steward D2 Scope S erasure — presence data,
  the narrative steward record, fellowship observations, the owner's
  vision execution record (five-store generation, S4 governance
  completion), the owner's activity record (six-store
  generation, A2 durable transport, coverage/3), and the owner's
  character development record (seven-store generation, the
  character-development join, coverage/4), and the owner's
  registered works in the provenance registry (eight-store
  generation, Foundation A, coverage/5), each verified by
  recount and — where the store keeps provenance — a provenance
  check. Scope S is a partial-footprint
  erasure: it does not reach conversations, meetings, claims,
  account infrastructure (until account closure), backups, or
  snapshots, and no surface may describe it as deleting everything
  Zenaf retains (packet §8.5).

What persists after delete_all, and why:
- The tombstoned license row (status='terminated'): proof a license existed
  and was ended — prevents silent re-issuance confusion and keeps the audit
  trail coherent.
- The signed deletion receipt: the user's proof of exactly what was removed.
- On the wired path: the signed operation rows (internal audit
  residue) and the content-free erasure tombstones in the narrative
  and observations stores.
Everything else in scope — uploads, events, signals, consent ledger,
the narrative record, fellowship observations — is gone.
"""
from __future__ import annotations

import os
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from . import LicenseRequired, ScopeDenied, identity_data_dir
from .models import DeletionReceipt, IdentityLicense, ScopeEvent
from .scopes import check_scope, require_scope, validate_scope
from .signing import sign_mapping, verify_mapping
from .store import IdentityStore

RIGHTS_TEXT = """\
Identity License — Zenaf

All training signals, profiles, snapshots, and other data derived from the
owner's digital presence and interactions within Zenaf are the exclusive
property of the owner. Zenaf acts solely as custodian: it may process this
data only within the consent scopes the owner has explicitly granted, and
every grant is revocable at any time.

Nothing derived from the owner may be used to train third-party models,
sold, or shared with any party. The owner may export everything at any time
(takeout) and may demand complete deletion, for which a signed receipt is
issued. Data imported from other services is re-anchored under this license
on import: it becomes the owner's property here, regardless of where it
came from.
"""

DEFAULT_TERMS: dict[str, Any] = {
    "third_party_training": False,
    "sale_of_data": False,
    "rental_default": "deny",
    "data_residency": "local",
}


def _license_payload(lic: IdentityLicense) -> dict[str, Any]:
    return {
        "license_id": lic.license_id,
        "owner_id": lic.owner_id,
        "issued_at": lic.issued_at.isoformat(),
        "rights": lic.rights,
        "terms": lic.terms,
    }


def _receipt_payload(receipt: DeletionReceipt) -> dict[str, Any]:
    return {
        "receipt_id": receipt.receipt_id,
        "ts": receipt.ts.isoformat(),
        "license_id": receipt.license_id,
        "summary": receipt.summary,
    }


def _presence_data_dir() -> Path:
    """Presence-ingest data dir, honoring ZENAF_DATA_DIR like identity does."""
    override = os.environ.get("ZENAF_DATA_DIR")
    if override:
        return Path(override) / "presence_ingest"
    repo_root = Path(__file__).resolve().parent.parent.parent
    return repo_root / "data" / "presence_ingest"


# -- license -----------------------------------------------------------


def issue_license(
    owner_id: str = "local-owner", *, store: IdentityStore | None = None
) -> IdentityLicense:
    """Issue the identity license. Idempotent: returns the existing one."""
    store = store or IdentityStore()
    existing = store.get_license()
    if existing is not None and existing.status == "active":
        return existing
    # Anti-restoration safeguard (account closure, DEC-5 (ii-b)):
    # when a content-free closure receipt stands for this owner,
    # the identity was closed — re-issuing a license would be a
    # silent resurrection. It is refused here so re-provisioning
    # requires the deliberate, visible act of destroying the
    # closure receipt first.
    if store.get_closure_receipt((owner_id or "").strip()) is not None:
        raise ValueError(
            "This identity's account was closed; its closure "
            "receipt stands, and a license is not re-issued over "
            "a closed account."
        )
    lic = IdentityLicense(
        license_id=f"lic-{uuid4().hex[:12]}",
        owner_id=(owner_id or "local-owner").strip() or "local-owner",
        issued_at=datetime.now(timezone.utc),
        version=1,
        rights=RIGHTS_TEXT,
        terms=dict(DEFAULT_TERMS),
    )
    lic.signature = sign_mapping(_license_payload(lic))
    store.save_license(lic)
    return lic


def get_license(*, store: IdentityStore | None = None) -> IdentityLicense | None:
    store = store or IdentityStore()
    return store.get_license()


def verify_license(*, store: IdentityStore | None = None) -> bool:
    """True iff an active license exists and its signature verifies."""
    store = store or IdentityStore()
    lic = store.get_license()
    if lic is None or lic.status != "active":
        return False
    return verify_mapping(_license_payload(lic), lic.signature)


# -- consent ledger ----------------------------------------------------


def grant_scope(
    scope: str, note: str = "", *, store: IdentityStore | None = None, user_id: str | None = None
) -> list[str]:
    """Grant a scope. Raises ValueError for unknown scope strings."""
    store = store or IdentityStore()
    s = validate_scope(scope)
    uid = (user_id or "").strip()
    store.append_scope_event(
        ScopeEvent(
            event_id=f"se-{uuid4().hex[:12]}",
            scope=s,
            action="grant",
            ts=datetime.now(timezone.utc),
            note=note or "",
            user_id=uid,
        )
    )
    return sorted(store.active_scopes(user_id=user_id))


def revoke_scope(
    scope: str, note: str = "", *, store: IdentityStore | None = None, user_id: str | None = None
) -> list[str]:
    """Revoke a scope. Raises ValueError for unknown scope strings."""
    store = store or IdentityStore()
    s = validate_scope(scope)
    uid = (user_id or "").strip()
    store.append_scope_event(
        ScopeEvent(
            event_id=f"se-{uuid4().hex[:12]}",
            scope=s,
            action="revoke",
            ts=datetime.now(timezone.utc),
            note=note or "",
            user_id=uid,
        )
    )
    return sorted(store.active_scopes(user_id=user_id))


# -- takeout -----------------------------------------------------------


def legacy_scope_inventory(
    *, store: IdentityStore | None = None
) -> dict[str, Any]:
    """Inventory the legacy global (user_id="") tier of the ledger.

    Provenance and effective state of the historical global events —
    written before the scopes route required the installation owner
    (security correction D-6), so their provenance is unattributable:
    they may record the owner's own grants through the old UI, but
    nothing distinguishes those from grants written by an
    unauthenticated caller. They are therefore preserved as the
    owner's effective permissions WITHOUT being legitimized as
    verified owner consent, and they never fold for another account.

    Returns counts by action, the global tier's own effective fold,
    the scopes effective for the owner solely via this tier, the
    event time range, and how many events carry a note.
    """
    store = store or IdentityStore()
    events = store.list_scope_events()
    global_events = [e for e in events if not e.user_id]
    from .store import _resolve_installation_owner_id

    owner_id = _resolve_installation_owner_id()
    return {
        "total_events": len(events),
        "global_events": len(global_events),
        "global_grants": sum(1 for e in global_events if e.action == "grant"),
        "global_revokes": sum(1 for e in global_events if e.action == "revoke"),
        "global_events_with_note": sum(1 for e in global_events if e.note),
        "global_first_ts": (
            global_events[0].ts.isoformat() if global_events else None
        ),
        "global_last_ts": (
            global_events[-1].ts.isoformat() if global_events else None
        ),
        "global_effective_scopes": sorted(
            IdentityStore._fold_scope_events(
                global_events, "", include_global=True
            )
        ),
        "owner_id": owner_id,
        "owner_scopes_effective_only_via_global": (
            sorted(store.legacy_global_scopes(owner_id)) if owner_id else []
        ),
        "per_user_event_counts": {
            uid: sum(1 for e in events if e.user_id == uid)
            for uid in sorted({e.user_id for e in events if e.user_id})
        },
    }


def _empty_ve_takeout_section(owner_id: str | None) -> dict[str, Any]:
    """The takeout v2 vision_execution section with no VE material:
    the shape is stable whether or not a VE database exists."""
    return {
        "owner_id": owner_id,
        "initiatives": [],
        "initiative_seats": [],
        "projects": [],
        "tasks": [],
        "checklist_items": [],
        "checklist_item_dependencies": [],
        "persons": [],
        "capacity_profiles": [],
        "assets": [],
        "ideas": [],
        "decisions": [],
        "diagnosis_proposals": [],
        "temporal_standing": {"fold_seq": 0, "standing": None},
        "node_vitality": [],
        "node_judgment_history": [],
        "arc_detection_candidates": [],
        "council_stream_runs": [],
        "user_council_workspace": [],
    }


def _ve_takeout_section(owner_id: str) -> dict[str, Any]:
    """The owner's Vision Execution material for takeout v2 (S4
    governance completion, founder's ruling 2026-11-28: the
    visitor's accumulated intelligence remains portable).

    Entities carry their ids and relationships; the decisions log
    is exported in full, in seq order (the provenance spine);
    diagnosis proposals carry their complete version history,
    authorship, and basis; the temporal standing snapshot is the
    fold at export time with its fold_seq, so a re-import can
    verify standing against the exported log. Developmental
    trajectories (vitality, judgment history, arc candidates) and
    the council material ride along. Export eligibility is
    independent of training eligibility: VE material is included
    regardless of training-signal approval — portability is the
    takeout right; training stays governed by the signal path.
    """
    import json as _json

    from local_ai.vision_execution import storage as ve_storage
    from local_ai.vision_execution import temporal_standing as TS

    conn = ve_storage.get_connection()

    def rows(sql: str, params: tuple = ()) -> list[dict[str, Any]]:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]

    section = _empty_ve_takeout_section(owner_id)
    section["initiatives"] = rows(
        "SELECT * FROM initiatives WHERE user_id = ? ORDER BY created_at, id",
        (owner_id,),
    )
    initiative_ids = [r["id"] for r in section["initiatives"]]
    if initiative_ids:
        marks = ",".join("?" for _ in initiative_ids)
        section["initiative_seats"] = rows(
            f"SELECT * FROM initiative_seats WHERE initiative_id IN ({marks}) "
            "ORDER BY initiative_id, created_at, id",
            tuple(initiative_ids),
        )
    section["projects"] = rows(
        "SELECT * FROM projects WHERE user_id = ? ORDER BY created_at, id",
        (owner_id,),
    )
    section["tasks"] = rows(
        "SELECT * FROM tasks WHERE user_id = ? ORDER BY created_at, id",
        (owner_id,),
    )
    section["ideas"] = rows(
        "SELECT * FROM ideas WHERE user_id = ? ORDER BY created_at, id",
        (owner_id,),
    )
    # Checklist structure hangs off the owner's ideas: items are
    # exported by idea as well as by user stamp, so a legacy
    # NULL-stamped item on the owner's idea is not orphaned from
    # its own checklist.
    idea_ids = [r["id"] for r in section["ideas"]]
    if idea_ids:
        marks = ",".join("?" for _ in idea_ids)
        section["checklist_items"] = rows(
            "SELECT * FROM checklist_items WHERE user_id = ? "
            f"OR idea_id IN ({marks}) ORDER BY created_at, id",
            (owner_id, *idea_ids),
        )
    else:
        section["checklist_items"] = rows(
            "SELECT * FROM checklist_items WHERE user_id = ? "
            "ORDER BY created_at, id",
            (owner_id,),
        )
    item_ids = [r["id"] for r in section["checklist_items"]]
    if item_ids:
        marks = ",".join("?" for _ in item_ids)
        section["checklist_item_dependencies"] = rows(
            "SELECT * FROM checklist_item_dependencies "
            f"WHERE item_id IN ({marks}) ORDER BY item_id, depends_on_item_id",
            tuple(item_ids),
        )
    section["persons"] = rows(
        "SELECT * FROM persons WHERE user_id = ? ORDER BY created_at, id",
        (owner_id,),
    )
    person_ids = [r["id"] for r in section["persons"]]
    if person_ids:
        marks = ",".join("?" for _ in person_ids)
        section["capacity_profiles"] = rows(
            f"SELECT * FROM capacity_profiles WHERE person_id IN ({marks}) "
            "ORDER BY person_id",
            tuple(person_ids),
        )
    section["assets"] = rows(
        "SELECT * FROM assets WHERE user_id = ? ORDER BY created_at, id",
        (owner_id,),
    )
    # The decisions log in full, in seq order: rowid IS the fold's
    # sequence stamp, exported as ``seq`` so the log and the
    # standing snapshot below speak the same numbering.
    decisions = rows(
        "SELECT rowid AS seq, * FROM decisions WHERE user_id = ? "
        "ORDER BY rowid",
        (owner_id,),
    )
    section["decisions"] = decisions
    # Diagnosis proposals: complete version history. The stored
    # JSON fields are parsed back into structures — authorship
    # rides inside the diagnosis payload (remediation S5), the
    # basis fingerprint is its own field.
    proposals = rows(
        "SELECT * FROM diagnosis_proposals WHERE user_id = ? "
        "ORDER BY project_id, version",
        (owner_id,),
    )
    for proposal in proposals:
        for field in (
            "diagnosis",
            "arrangement",
            "basis",
            "approved_subset",
            "external_gates",
            "establishment",
        ):
            raw = proposal.get(field)
            if isinstance(raw, str) and raw:
                try:
                    proposal[field] = _json.loads(raw)
                except ValueError:
                    pass
    section["diagnosis_proposals"] = proposals
    standing = TS.derive_temporal_standing(owner_id)
    section["temporal_standing"] = {
        "fold_seq": standing.get("fold_seq", 0),
        "standing": standing,
    }
    section["node_vitality"] = rows(
        "SELECT * FROM node_vitality WHERE user_id = ? "
        "ORDER BY entity_type, entity_id",
        (owner_id,),
    )
    section["node_judgment_history"] = rows(
        "SELECT * FROM node_judgment_history WHERE user_id = ? "
        "ORDER BY created_at, id",
        (owner_id,),
    )
    section["arc_detection_candidates"] = rows(
        "SELECT * FROM arc_detection_candidates WHERE user_id = ? "
        "ORDER BY created_at, id",
        (owner_id,),
    )
    section["council_stream_runs"] = rows(
        "SELECT * FROM council_stream_runs WHERE user_id = ? "
        "ORDER BY created_at, id",
        (owner_id,),
    )
    section["user_council_workspace"] = rows(
        "SELECT * FROM user_council_workspace WHERE user_id = ?",
        (owner_id,),
    )
    return section


def _empty_development_takeout_section(
    owner_id: str | None,
) -> dict[str, Any]:
    """The takeout development section with no developmental
    material: the shape is stable whether or not a development
    database exists. Family names are the store's own erasure
    enumeration, in its order."""
    from local_ai.development.store import DEV_ERASURE_USER_TABLES

    section: dict[str, Any] = {"owner_id": owner_id}
    for table in DEV_ERASURE_USER_TABLES:
        section[table] = []
    return section


def _development_takeout_section(
    owner_id: str,
    *,
    development_store: Any = None,
    development_db_path: Path | None = None,
) -> dict[str, Any]:
    """The owner's character development material for takeout
    (the character-development join, founder's ruling 2026-11-29:
    the developmental record is portable on the same terms as the
    vision execution record; the section joins the bundle's
    current v3 form additively).

    The section's source is the developmental store's own export:
    every record family in its erasure enumeration, in the
    store's shaped form, scoped to the owner only. Export
    eligibility is independent of the loop's activation flag —
    portability is the takeout right, and an export must never
    create the database: when no development database exists the
    section is the stable empty shape.
    """
    from .erasure import _resolve_development_store

    dev_store = development_store
    if dev_store is None:
        dev_store = _resolve_development_store(development_db_path)
    if dev_store is None:
        return _empty_development_takeout_section(owner_id)
    section: dict[str, Any] = {"owner_id": owner_id}
    section.update(dev_store.export_user_material(owner_id))
    return section


def build_takeout(
    *,
    store: IdentityStore | None = None,
    presence_store: Any = None,
    requesting_user_id: str | None = None,
    owner_resolver: Any = None,
    log_path: Path | str | None = None,
    development_store: Any = None,
    development_db_path: Path | None = None,
) -> dict[str, Any]:
    """Export everything Zenaf holds about the owner.

    Takeout is a right, not a privilege: no scope is required, but a license
    must exist. The bundle includes the signed license, the full consent
    ledger, all approved training signals, and import-session summaries.

    Takeout v2 (S4 governance completion) adds the owner's Vision
    Execution material as a ``vision_execution`` section —
    entities, the full decisions log, diagnosis version history,
    a temporal standing snapshot, and developmental trajectories.
    The v1 sections are unchanged. VE material is exported
    regardless of training-signal approval: export eligibility and
    training eligibility are independent axes.

    Takeout v3 (A2 durable transport, coverage/3) adds the owner's
    ``activity`` section — their event timeline from the durable
    activity record, in chronology — composed for the resolved
    owner only, from the same ownership rule the erasure census
    uses (actor == owner). Another user's events are never in the
    bundle, and an export never creates the record file.

    The character-development join (2026-11-29) adds the owner's
    developmental record as a ``development`` section in the same
    v3 bundle — every record family in the store's erasure
    enumeration, for the owner only, in the store's shaped forms;
    the v3 sections are unchanged and ``takeout_version`` stays 3.

    When ``requesting_user_id`` is given (the wired route path), it
    must resolve to the installation owner (§9.1, security
    correction D-14): the bundle is by construction the owner's, so
    any other requester is refused with ErasureRefused before any
    bundle is composed. No scope requirement is introduced — the
    check is ownership, not permission. Bundle contents are
    unchanged by the check.
    """
    store = store or IdentityStore()
    owner_id: str | None = None
    if requesting_user_id is not None:
        from .erasure import ErasureRefused, _default_owner_resolver

        resolver_fn = owner_resolver or _default_owner_resolver
        owner_id = resolver_fn()
        if not owner_id or requesting_user_id != owner_id:
            raise ErasureRefused(
                "Takeout refused: the authenticated session does not "
                "resolve to this installation's owner record. No "
                "export was produced."
            )
    lic = store.get_license()
    if lic is None:
        raise LicenseRequired()

    if owner_id is None:
        # Direct (unwired) calls: the bundle is the license owner's,
        # and the VE section is composed for the installation owner
        # resolved from the VE store — but only when a VE database
        # already exists. An export must never create one.
        from .erasure import _default_owner_resolver
        from local_ai.vision_execution import storage as _ve_storage

        if owner_resolver is not None:
            owner_id = owner_resolver()
        elif _ve_storage.resolved_vision_execution_db_path().exists():
            owner_id = _default_owner_resolver()

    # Lazy import: presence_ingest must never import identity at module level
    # in a way that cycles back. identity -> presence_ingest stays one-way
    # and lazy.
    if presence_store is None:
        from local_ai.presence_ingest.store import PresenceStore

        presence_store = PresenceStore()
        _close_pstore = True
    else:
        _close_pstore = False
    try:
        signals = presence_store.list_signals(status="approved")
        sessions = presence_store.list_sessions()
    finally:
        if _close_pstore:
            presence_store.close()

    ve_section = (
        _ve_takeout_section(owner_id)
        if owner_id
        else _empty_ve_takeout_section(None)
    )
    ve_counts = {
        key: len(value)
        for key, value in ve_section.items()
        if isinstance(value, list)
    }

    if owner_id:
        from local_ai import activity as _activity_mod

        activity_events = _activity_mod.activity_export_for_actor(
            owner_id, log_path
        )
    else:
        activity_events = []

    development_section = (
        _development_takeout_section(
            owner_id,
            development_store=development_store,
            development_db_path=development_db_path,
        )
        if owner_id
        else _empty_development_takeout_section(None)
    )
    development_counts = {
        key: len(value)
        for key, value in development_section.items()
        if isinstance(value, list)
    }

    return {
        "takeout_version": 3,
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "license": lic.model_dump(mode="json"),
        "signature_valid": verify_mapping(_license_payload(lic), lic.signature),
        "scope_ledger": [e.model_dump(mode="json") for e in store.list_scope_events()],
        "training_signals": [s.model_dump(mode="json") for s in signals],
        "import_sessions": [s.model_dump(mode="json") for s in sessions],
        "vision_execution": ve_section,
        "activity": activity_events,
        "development": development_section,
        "counts": {
            "scope_events": len(store.list_scope_events()),
            "approved_signals": len(signals),
            "import_sessions": len(sessions),
            "vision_execution": ve_counts,
            "activity_events": len(activity_events),
            "development": development_counts,
        },
    }


# -- deletion ----------------------------------------------------------


def _wipe_presence(
    *,
    presence_store: Any = None,
    presence_upload_root: Path | None = None,
    presence_db_path: Path | None = None,
) -> dict[str, int]:
    """Count, then remove, the presence-ingest footprint.

    Shared by the legacy delete_all path and the Steward D2 wired
    flow (§8.2 step 3, presence first). Counts are taken BEFORE
    removal; the uploads tree and the signals database are then
    deleted. The identity ledger and license are NOT touched here —
    each caller orders those itself.
    """
    pdata = _presence_data_dir()
    db_path = Path(presence_db_path) if presence_db_path else pdata / "signals.db"
    upload_root = (
        Path(presence_upload_root) if presence_upload_root else pdata / "uploads"
    )

    pstore = presence_store
    _close_pstore = False
    if pstore is None:
        from local_ai.presence_ingest.store import PresenceStore

        # Tolerate a missing DB (nothing imported yet).
        pstore = PresenceStore(db_path=db_path)
        _close_pstore = True
    try:
        sessions = pstore.list_sessions()
        n_events = sum(pstore.count_events(s.session_id) for s in sessions)
        n_signals = sum(
            pstore.count_signals(s.session_id) for s in sessions
        )
    finally:
        if _close_pstore:
            pstore.close()

    shutil.rmtree(upload_root, ignore_errors=True)
    try:
        db_path.unlink(missing_ok=True)
    except OSError:
        pass
    return {
        "import_sessions": len(sessions),
        "presence_events": n_events,
        "training_signals": n_signals,
    }


def _presence_census(
    *,
    presence_store: Any = None,
    presence_upload_root: Path | None = None,
    presence_db_path: Path | None = None,
) -> dict[str, int]:
    """Read-only twin of :func:`_wipe_presence`'s counting phase.

    Performs exactly the counts the wipe takes before removal —
    sessions, events, signals — and removes nothing (Gate B
    Increment 1): the erasure flow's classification phase captures
    presence's read set from this census, since presence's
    disposition is a total wipe and the counts are its classifier's
    read set. The uploads tree and the signals database are left
    exactly as found.
    """
    pdata = _presence_data_dir()
    db_path = Path(presence_db_path) if presence_db_path else pdata / "signals.db"

    pstore = presence_store
    _close_pstore = False
    if pstore is None:
        from local_ai.presence_ingest.store import PresenceStore

        # Tolerate a missing DB (nothing imported yet).
        pstore = PresenceStore(db_path=db_path)
        _close_pstore = True
    try:
        sessions = pstore.list_sessions()
        n_events = sum(pstore.count_events(s.session_id) for s in sessions)
        n_signals = sum(
            pstore.count_signals(s.session_id) for s in sessions
        )
    finally:
        if _close_pstore:
            pstore.close()

    return {
        "import_sessions": len(sessions),
        "presence_events": n_events,
        "training_signals": n_signals,
    }


def delete_all(
    confirmation: str,
    *,
    store: IdentityStore | None = None,
    presence_store: Any = None,
    presence_upload_root: Path | None = None,
    presence_db_path: Path | None = None,
    requesting_user_id: str | None = None,
    narrative_store: Any = None,
    observation_store: Any = None,
    ve_connection: Any = None,
    ve_db_path: Path | None = None,
    development_store: Any = None,
    development_db_path: Path | None = None,
    log_path: Path | str | None = None,
    owner_resolver: Any = None,
) -> DeletionReceipt:
    """Delete the owner's deletable footprint. Returns a signed receipt.

    Requires confirmation == "DELETE" (exactly) and the delete:execute scope.

    Two paths:

    - The WIRED path (``requesting_user_id`` given — the
      ``POST /identity/delete`` route always passes the
      authenticated session user): the Steward D2 erasure flow
      (packet §§8.2/9.1/9.4/9.5). The session user must resolve to
      the bootstrapped owner; a signed operation record fixes the
      boundary before anything is deleted; presence data, the
      narrative steward record, fellowship observations, and —
      under the five-store generation (S4 governance completion,
      coverage/2) — the owner's vision execution record are erased
      in that order; under the six-store generation (A2 durable
      transport, coverage/3) the owner's activity record is erased
      after it, and under the seven-store generation (the
      character-development join, coverage/4) the owner's
      character development record after that, and under the
      eight-store generation (Foundation A, coverage/5) the
      owner's registered works in the provenance registry after
      that, then the consent
      ledger is cleared and the license tombstoned; each store is
      verified by independent recount and — where the store keeps
      provenance — by a provenance check of what remains, and the
      receipt is composed from those verifications. Partial failure
      produces a signed incomplete receipt, and a later invocation
      resumes the same operation under its original boundary.
    - The legacy path (no requesting user; direct service calls):
      presence-ingest uploads, the presence-ingest database, and
      the consent ledger only — the behavior this function has
      always had, preserved for its existing callers.

    What persists after deletion, and why:
    - The tombstoned license row (status='terminated'): proof a license existed
      and was ended — prevents silent re-issuance confusion and keeps the audit
      trail coherent.
    - The signed deletion receipt: the user's proof of exactly what was removed.
    - On the wired path, the signed operation rows (internal audit
      residue binding the operation to its covered user) and the
      content-free erasure tombstones in the narrative and
      observations stores, so erased material cannot be silently
      re-derived from older records.
    """
    if confirmation != "DELETE":
        raise ValueError('Deletion requires confirmation == "DELETE".')
    store = store or IdentityStore()
    if requesting_user_id is not None:
        from .erasure import run_erasure_flow

        return run_erasure_flow(
            requesting_user_id=requesting_user_id,
            identity_store=store,
            narrative_store=narrative_store,
            observation_store=observation_store,
            presence_store=presence_store,
            presence_upload_root=presence_upload_root,
            presence_db_path=presence_db_path,
            ve_connection=ve_connection,
            ve_db_path=ve_db_path,
            development_store=development_store,
            development_db_path=development_db_path,
            log_path=log_path,
            owner_resolver=owner_resolver,
        )
    require_scope("delete:execute", store=store)

    counts = _wipe_presence(
        presence_store=presence_store,
        presence_upload_root=presence_upload_root,
        presence_db_path=presence_db_path,
    )
    n_scope_events = len(store.list_scope_events())
    lic = store.get_license()
    license_id = lic.license_id if lic else "none"

    store.clear_scope_events()
    if lic is not None:
        store.terminate_license()

    receipt = DeletionReceipt(
        receipt_id=f"del-{uuid4().hex[:12]}",
        ts=datetime.now(timezone.utc),
        license_id=license_id,
        summary={
            **counts,
            "scope_events": n_scope_events,
        },
    )
    receipt.signature = sign_mapping(_receipt_payload(receipt))
    store.save_receipt(receipt)
    return receipt


def close_account(
    confirmation: str,
    *,
    store: IdentityStore | None = None,
    requesting_user_id: str | None = None,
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
    log_path: Path | str | None = None,
    owner_resolver: Any = None,
) -> dict[str, Any]:
    """Close the owner's account (Governance Completion Step 6,
    DEC-5): the governed Scope S erasure run to completion, then
    teardown of the account infrastructure, then the (ii-b)
    residue disposition. Requires confirmation == "CLOSE ACCOUNT"
    (exactly). Returns the closure outcome dict — account
    termination reported distinctly from erasure completeness,
    with the incomplete-by-hold disposition stated when jointly
    held material survives. See local_ai/identity/closure.py."""
    from .closure import CLOSURE_CONFIRMATION, run_account_closure

    if confirmation != CLOSURE_CONFIRMATION:
        raise ValueError(
            'Account closure requires confirmation == "CLOSE ACCOUNT".'
        )
    store = store or IdentityStore()
    return run_account_closure(
        requesting_user_id=requesting_user_id or "",
        identity_store=store,
        narrative_store=narrative_store,
        observation_store=observation_store,
        presence_store=presence_store,
        presence_upload_root=presence_upload_root,
        presence_db_path=presence_db_path,
        ve_connection=ve_connection,
        ve_db_path=ve_db_path,
        development_store=development_store,
        development_db_path=development_db_path,
        provenance_store=provenance_store,
        provenance_db_path=provenance_db_path,
        invite_store=invite_store,
        invite_db_path=invite_db_path,
        log_path=log_path,
        owner_resolver=owner_resolver,
    )

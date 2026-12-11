"""Steward D2: provenance eligibility, barrier integrity, audits.

Implements the packet's §§8.1/9.3 (source eligibility by provenance
resolution), §9.4 as corrected through Revision 4 (the barrier-
integrity check, record-first), and §9.5 (independent recount +
full-set provenance verification of survivors).

Eligibility rule (§9.3): for a user with a standing erasure
boundary T, a source is admissible only when its provenance
resolves to an origin record whose chronology is strictly after
T. The governing chronology is the ORIGIN record's, never a
derivative's own timestamps:

- ordinary log events: the activity-log line is the origin;
- culminations (``meeting_completed``, ``claim_decided``): the
  event resolves through its entity reference to the origin record
  (the meeting row). Claims are governed by the founder's Option B
  election (2026-11-15): claim rows carry no field dating their
  underlying evidence, so claims are excluded as post-erasure
  sources entirely — no exception for assimilation timestamps —
  and a ``claim_decided`` event is ineligible (consumed-skipped);
- deferred-prose rows at completion: every ref the row cites
  resolves through its family's rule; the row's own ``created_at``
  is only a sanity bound;
- observations: the event they derive from, resolved as an event;
- anything whose provenance cannot be established (missing,
  unparseable, conflicting, or a family with no origin record
  reachable from here — journal entries, commitments, VE entities)
  fails closed: ineligible.

Barrier integrity (§9.4 Rev 4): the check reads the signed
operation record FIRST. A standing opened/incomplete record holds
derivation for the pass while either barrier is missing or
unreconciled — whatever the tombstones say, including neither
tombstone existing; missing barriers are recovered at the record's
original T (a barrier write, permitted during the hold), and
derivation resumes on the NEXT pass. Once both barriers
independently verify against the record, derivation may proceed
under the eligibility + manifest rules even though the operation
is still incomplete: barrier integrity is not a claim of deletion
completion. A record that fails signature verification, or a
tombstone that conflicts with the record, fails closed: hold, no
barrier written, nothing proceeds.

This module holds no store of its own. Stores arrive as duck-typed
parameters; identity/vision/meeting access is function-local
imports, the codebase's cycle-avoidance pattern.
"""

from __future__ import annotations

import hashlib
import json
import logging
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable

logger = logging.getLogger(__name__)

#: One attested source: (source_kind, source_id, source_time) with
#: source_time a canonical UTC ISO timestamp strictly after the
#: boundary it was evaluated against.
AdmittedSource = tuple[str, str, str]

#: The authorized scope the operation record binds (§9.4 Rev 4).
OPERATION_SCOPE = "delete:execute"

#: Protocol generations the record reader binds (Gate B
#: Increment 1, footprint §3.5): token ↔ scope_version ↔ signed
#: store set, cross-checked, fail-closed as ``conflict``. The
#: legacy token is preserved for historical records only; new
#: four-store operations open under ``delete:execute/1.1`` — the
#: same four-store manifest, a new protocol generation, so a
#: legacy binary REFUSES a new operation as an unbound token
#: instead of resuming it while ignoring its classification, work
#: record, and transaction requirements. The S4 governance
#: completion (founder's ruling 2026-11-28) adds the five-store
#: generation ``delete:execute/1.2``: the vision_execution store
#: joins the manifest (fourth, before identity) under coverage/2.
#: The A2 durable-transport ruling (founder, 2026-11-29: COVER)
#: adds the six-store generation ``delete:execute/1.3``: the
#: activity record joins the manifest (fifth, before identity)
#: under coverage/3. The character-development join (founder's
#: ruling 2026-11-29) adds the seven-store generation
#: ``delete:execute/1.4``: the development store joins the
#: manifest (sixth, before identity) under coverage/4.
#: Foundation A (Gate B authorized 2026-11-29) composes the
#: eight-store generation ``delete:execute/1.5``: the provenance
#: registry joins the manifest (seventh, before identity)
#: under coverage/5, alongside the activity and development
#: records — the two same-day builds took distinct generation
#: numbers because one token never names two manifests, and
#: the join landed first, so the registry composition is the
#: successor generation. Governance Completion Step 2
#: (2026-12-07, DEC-2/DEC-3/DEC-4) adds the twelve-store
#: generation ``delete:execute/1.6``: conversations, meetings,
#: personality and agent_intake join the manifest under
#: coverage/6. Governance Completion Step 2's derivative
#: closure (2026-12-07, DEC-2's derivative clause) adds the
#: fifteen-store generation ``delete:execute/1.7``: chalk,
#: followthrough and feedback — the conversation-derivative
#: stores — join the manifest under coverage/7. The
#: consent-preservation amendment (founder's ruling 2026-12-07)
#: binds the amended fifteen-store generation
#: ``delete:execute/1.8`` over the SAME manifest under
#: coverage/8: the sole change is inside the VE step's
#: classification, where the permission state and its receipts
#: are preserved through a selective erasure. The ISP workspace
#: join (founder's ruling 2026-12-10 §VII) adds the
#: sixteen-store generation ``delete:execute/1.9``: the
#: isp_docgen workspace store joins the manifest under
#: coverage/9. The consolidated erasure correction (founder's
#: consolidated determinations 2026-12-10 §I, with the Build
#: Room inclusion directed by §§IV–VI of the founder's
#: determinations on its classification) adds the
#: twenty-one-store generation ``delete:execute/1.10``:
#: palace_layout, twigs, you_profile, pipeline, and build_room
#: join the manifest under coverage/10. Each generation keeps classifying,
#: executing, resuming, and replaying under its OWN binding; a
#: token/version/store-set disagreement is a conflict, never a
#: reinterpretation. Still later tokens fail closed here: this
#: build cannot open them and binds no record under them.
_SCOPE_S_STORE_NAMES = frozenset(
    ("presence", "narrative", "observations", "identity")
)
_FIVE_STORE_NAMES = frozenset(
    (
        "presence",
        "narrative",
        "observations",
        "vision_execution",
        "identity",
    )
)
_SIX_STORE_NAMES = frozenset(
    (
        "presence",
        "narrative",
        "observations",
        "vision_execution",
        "activity",
        "identity",
    )
)
_SEVEN_STORE_NAMES = frozenset(
    (
        "presence",
        "narrative",
        "observations",
        "vision_execution",
        "activity",
        "development",
        "identity",
    )
)
_EIGHT_STORE_NAMES = frozenset(
    (
        "presence",
        "narrative",
        "observations",
        "vision_execution",
        "activity",
        "development",
        "provenance",
        "identity",
    )
)
_TWELVE_STORE_NAMES = frozenset(
    (
        "presence",
        "narrative",
        "observations",
        "conversations",
        "meetings",
        "vision_execution",
        "activity",
        "development",
        "personality",
        "agent_intake",
        "provenance",
        "identity",
    )
)
_FIFTEEN_STORE_NAMES = frozenset(
    (
        "presence",
        "narrative",
        "observations",
        "conversations",
        "meetings",
        "chalk",
        "followthrough",
        "feedback",
        "vision_execution",
        "activity",
        "development",
        "personality",
        "agent_intake",
        "provenance",
        "identity",
    )
)
_SIXTEEN_STORE_NAMES = frozenset(
    (
        "presence",
        "narrative",
        "observations",
        "conversations",
        "meetings",
        "chalk",
        "followthrough",
        "feedback",
        "vision_execution",
        "activity",
        "development",
        "personality",
        "agent_intake",
        "isp_docgen",
        "provenance",
        "identity",
    )
)
_TWENTY_ONE_STORE_NAMES = frozenset(
    (
        "presence",
        "narrative",
        "observations",
        "conversations",
        "meetings",
        "chalk",
        "followthrough",
        "feedback",
        "vision_execution",
        "activity",
        "development",
        "personality",
        "agent_intake",
        "isp_docgen",
        "palace_layout",
        "twigs",
        "you_profile",
        "pipeline",
        "build_room",
        "provenance",
        "identity",
    )
)
_GENERATION_TOKENS: dict[str, dict[str, Any]] = {
    "delete:execute": {"scope_version": None, "stores": _SCOPE_S_STORE_NAMES},
    "delete:execute/1.1": {
        "scope_version": "1.1",
        "stores": _SCOPE_S_STORE_NAMES,
    },
    "delete:execute/1.2": {
        "scope_version": "1.2",
        "stores": _FIVE_STORE_NAMES,
    },
    "delete:execute/1.3": {
        "scope_version": "1.3",
        "stores": _SIX_STORE_NAMES,
    },
    "delete:execute/1.4": {
        "scope_version": "1.4",
        "stores": _SEVEN_STORE_NAMES,
    },
    "delete:execute/1.5": {
        "scope_version": "1.5",
        "stores": _EIGHT_STORE_NAMES,
    },
    "delete:execute/1.6": {
        "scope_version": "1.6",
        "stores": _TWELVE_STORE_NAMES,
    },
    "delete:execute/1.7": {
        "scope_version": "1.7",
        "stores": _FIFTEEN_STORE_NAMES,
    },
    "delete:execute/1.8": {
        "scope_version": "1.8",
        "stores": _FIFTEEN_STORE_NAMES,
    },
    "delete:execute/1.9": {
        "scope_version": "1.9",
        "stores": _SIXTEEN_STORE_NAMES,
    },
    "delete:execute/1.10": {
        "scope_version": "1.10",
        "stores": _TWENTY_ONE_STORE_NAMES,
    },
}

#: Latest-row statuses under which an operation is still open
#: (its standing record governs resumes and barrier integrity).
_STANDING_STATUSES = ("opened", "incomplete", "classified", "executing")


def render_bound_coverage(
    coverage_id: Any, coverage_sha256: Any
) -> str | None:
    """Render a coverage statement BY ID, with hash verification
    (amendment §4; footprint §3.6).

    Returns the registry text only when the registry holds the id
    AND the text's SHA-256 equals the hash the operation record
    binds. Unknown id or hash mismatch → ``None``: fail closed —
    no coverage language is issued for that operation at all, and
    no binary paraphrases a statement it does not hold.
    """
    if not isinstance(coverage_id, str) or not isinstance(coverage_sha256, str):
        return None
    try:
        from local_ai.identity.erasure import COVERAGE_STATEMENTS
    except Exception:  # noqa: BLE001 — fail closed, never paraphrase
        return None
    text = COVERAGE_STATEMENTS.get(coverage_id)
    if text is None:
        return None
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    if digest != coverage_sha256:
        return None
    return text


def parse_time(value: Any) -> datetime | None:
    """An ISO timestamp → aware datetime, or None (unestablishable)."""
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _canon(moment: datetime) -> str:
    """Canonical UTC ISO form — the shape every timestamp this
    system writes already takes (``_utcnow`` discipline), so the
    manifest's text comparisons in the §9.2 triggers order the
    same way the parsed comparisons here do."""
    return moment.astimezone(timezone.utc).isoformat()


# ---------------------------------------------------------------------------
# Signed operation records (§9.4 Rev 3 + Rev 4 Correction B)
# ---------------------------------------------------------------------------


@dataclass
class OperationRecord:
    """A signature-verified operation record for one operation."""

    operation_id: str
    covered_user: str
    erased_at: str
    scope: str
    status: str  # latest transition: opened | incomplete | completed
    # (Gate B Increment 1 adds: classified | executing | abandoned)
    license_id: str = ""
    counts: dict[str, Any] = field(default_factory=dict)
    # Gate B Increment 1 bound fields (absent — None / empty — on
    # legacy records, which are grandfathered per FPC §7: no
    # binding is invented for them).
    scope_version: str | None = None
    coverage_id: str | None = None
    coverage_sha256: str | None = None
    source_fingerprint: dict[str, Any] = field(default_factory=dict)
    classification_sha256: str | None = None
    stores: dict[str, Any] = field(default_factory=dict)
    statuses: list[str] = field(default_factory=list)  # chronological

    def derive_lifecycle(self, work_present: bool | None = None) -> str:
        """The FPC §1 lifecycle state, derived from the verified
        record chain plus work-row presence — never a stored flag.

        ``work_present`` is the caller's knowledge of the
        operation's work row (True / False); None means unknown
        (a read-only consumer), in which case a completed chain
        derives ``completed`` rather than claiming ``sealed``.
        """
        statuses = self.statuses or [self.status]
        latest = statuses[-1]
        if latest == "abandoned":
            return "abandoned"
        if latest == "completed":
            return "sealed" if work_present is False else "completed"
        if "executing" in statuses:
            return "executing"
        if "classified" in statuses:
            return "classified"
        return "opened-unclassified"

    def derive_coverage_standing(
        self, work_present: bool | None = None
    ) -> str | None:
        """The closure note §2 coverage standing, where the landed
        record chain can carry it. Incomplete-by-hold is NOT
        derivable from a landed chain (no hold classes are ever
        counted there) and is therefore never claimed here."""
        statuses = self.statuses or [self.status]
        latest = statuses[-1]
        if latest == "abandoned" and "executing" not in statuses:
            return "abandoned-in-preparation"
        if latest == "completed":
            return "complete-sealed"
        if "executing" in statuses:
            return "interrupted-resumable"
        return None


@dataclass
class OperationRecords:
    """The operation-record state for one user."""

    standing: OperationRecord | None = None  # opened / incomplete
    completed: OperationRecord | None = None
    abandoned: OperationRecord | None = None
    conflict: str | None = None

    def _primary_record(self) -> OperationRecord | None:
        return self.standing or self.completed or self.abandoned

    def lifecycle_state(self, work_present: bool | None = None) -> str | None:
        """FPC §1 lifecycle state of the user's primary operation
        (standing first, then completed, then abandoned)."""
        record = self._primary_record()
        if record is None:
            return None
        return record.derive_lifecycle(work_present)

    def coverage_standing(
        self, work_present: bool | None = None
    ) -> str | None:
        """Closure note §2 standing pair, second element."""
        record = self._primary_record()
        if record is None:
            return None
        return record.derive_coverage_standing(work_present)


def read_operation_records(identity_store: Any, user_id: str) -> OperationRecords:
    """Read and verify the signed operation rows bound to a user.

    Operation rows live in the identity store's existing
    ``deletion_receipts`` table (§9.4): a row is an operation row
    when its summary carries the bound field set. Verification is
    the one procedure used at retry and at autonomous recovery:
    recompute the HMAC over the row's payload and compare each
    bound element against ground truth. Any signature failure on
    any operation row fails closed (``conflict`` set, nothing
    trusted) — the bound set is inside the signed payload, so
    substituting a bound element (covered_user included) is a
    signature failure. Signature-valid rows binding a different
    user are that user's records and are skipped: this reader is
    always scoped to one consumer's user.
    """
    from local_ai.identity.service import _receipt_payload
    from local_ai.identity.signing import verify_mapping

    out = OperationRecords()
    by_operation: dict[str, OperationRecord] = {}
    order: list[str] = []
    for row in identity_store.list_receipts():  # rowid DESC: latest first
        summary = row.summary if isinstance(row.summary, dict) else {}
        operation_id = summary.get("operation_id")
        status = summary.get("op_status")
        if not operation_id or not status:
            continue  # a plain receipt, not an operation row
        if not verify_mapping(_receipt_payload(row), row.signature):
            out.conflict = (
                f"operation record {row.receipt_id} for operation "
                f"{operation_id} failed signature verification"
            )
            return out
        # A signature-valid record binding a DIFFERENT user is that
        # user's record, not this consumer's evidence — skip it.
        # (Substitution of the binding itself breaks the signature,
        # handled above: the bound set is inside the signed payload,
        # so a forged covered_user never reaches this line.)
        if summary.get("covered_user") != user_id:
            continue
        erased_at = summary.get("erased_at")
        scope = summary.get("scope")
        if not isinstance(erased_at, str) or not erased_at.strip():
            out.conflict = (
                f"operation record {row.receipt_id} carries no "
                "erased_at in its signed binding"
            )
            return out
        # Generation map (Gate B Increment 1, footprint §3.5):
        # token ↔ scope_version ↔ signed store set, cross-checked,
        # fail-closed as conflict. An unbound token — a later
        # generation's (/2, /3), a foreign scope, or a token this
        # binary does not bind — is refused here, so a legacy
        # binary refuses a delete:execute/1.1 operation outright
        # rather than resuming it under landed semantics.
        generation = _GENERATION_TOKENS.get(scope) if isinstance(scope, str) else None
        if generation is None:
            out.conflict = (
                f"operation record {row.receipt_id} binds scope "
                f"{scope!r}, which this reader does not bind (the "
                f"authorized generations are "
                f"{sorted(_GENERATION_TOKENS)!r})"
            )
            return out
        scope_version = summary.get("scope_version")
        if scope_version != generation["scope_version"]:
            out.conflict = (
                f"operation record {row.receipt_id} binds scope "
                f"{scope!r} with scope_version {scope_version!r}; "
                "the token and the version disagree"
            )
            return out
        stores_field = summary.get("stores")
        if isinstance(stores_field, dict) and stores_field:
            if set(stores_field) != generation["stores"]:
                out.conflict = (
                    f"operation record {row.receipt_id} binds a "
                    f"store set {sorted(stores_field)!r} wider or "
                    f"other than its generation's manifest "
                    f"{sorted(generation['stores'])!r}"
                )
                return out
        # Coverage binding (amendment §4): a record carrying a
        # coverage id must render by id against the registry —
        # unknown id or hash mismatch fails closed.
        coverage_id = summary.get("coverage_id")
        if coverage_id is not None and render_bound_coverage(
            coverage_id, summary.get("coverage_sha256")
        ) is None:
            out.conflict = (
                f"operation record {row.receipt_id} binds coverage "
                f"{coverage_id!r}, which does not verify against "
                "the coverage registry"
            )
            return out
        if operation_id not in by_operation:
            counts = summary.get("counts")
            fingerprint = summary.get("source_fingerprint")
            by_operation[operation_id] = OperationRecord(
                operation_id=str(operation_id),
                covered_user=user_id,
                erased_at=erased_at,
                scope=str(scope),
                status=str(status),
                license_id=row.license_id,
                counts=dict(counts) if isinstance(counts, dict) else {},
                scope_version=(
                    scope_version if isinstance(scope_version, str) else None
                ),
                coverage_id=(
                    coverage_id if isinstance(coverage_id, str) else None
                ),
                coverage_sha256=(
                    summary.get("coverage_sha256")
                    if isinstance(summary.get("coverage_sha256"), str)
                    else None
                ),
                source_fingerprint=(
                    dict(fingerprint) if isinstance(fingerprint, dict) else {}
                ),
                classification_sha256=(
                    summary.get("classification_sha256")
                    if isinstance(summary.get("classification_sha256"), str)
                    else None
                ),
                stores=(
                    dict(stores_field) if isinstance(stores_field, dict) else {}
                ),
                statuses=[str(status)],
            )
            order.append(operation_id)
        else:
            standing_row = by_operation[operation_id]
            if standing_row.erased_at != erased_at:
                out.conflict = (
                    f"operation {operation_id} rows disagree on the "
                    "boundary they bind"
                )
                return out
            if standing_row.scope != scope:
                out.conflict = (
                    f"operation {operation_id} rows disagree on the "
                    "scope token they bind"
                )
                return out
            standing_row.statuses.append(str(status))
            if standing_row.classification_sha256 is None and isinstance(
                summary.get("classification_sha256"), str
            ):
                standing_row.classification_sha256 = summary[
                    "classification_sha256"
                ]
    for operation_id in order:
        record = by_operation[operation_id]
        record.statuses.reverse()  # rows arrived latest-first
        if record.status in _STANDING_STATUSES:
            if out.standing is None:
                out.standing = record
        elif record.status == "completed":
            if out.completed is None:
                out.completed = record
        elif record.status == "abandoned":
            if out.abandoned is None:
                out.abandoned = record
    return out


def default_operation_reader(user_id: str) -> OperationRecords:
    """The production operation-record reader (identity store).

    Used by derivation entry points that were not handed an
    explicit reader (the sweep's ``consent_reader`` precedent:
    injection for tests, this default for production). A read
    failure is a conflict — fail closed, never "no record".

    Deliberately a read-only SELECT, not an IdentityStore
    construction: this runs at the head of derivation entry points,
    and constructing the store per call would run its schema DDL
    (writes) against the identity database on every event. The
    default path is resolved at call time, exactly as the store
    resolves it, so ZENAF_DATA_DIR redirection stays effective.
    A missing database or receipts table means no operation has
    ever been recorded — an empty result, not a conflict.

    The read-only connection is cached per resolved path (opened
    once, reused) and rolled back before each SELECT, releasing
    any read snapshot a previous fetch left pinned, so newly
    committed records are visible immediately; the cache exists so
    the hot path pays one SELECT per event, not a file open.
    """
    import sqlite3 as _sqlite3

    try:
        from local_ai.identity import identity_data_dir
        from local_ai.identity.store import _receipt_from_row

        db_path = identity_data_dir() / "identity.db"
        if not db_path.exists():
            return OperationRecords()
        conn = _reader_connection(str(db_path))
        try:
            # Serialized: one cached connection serves every
            # derivation thread; the SELECT itself is sub-ms.
            with _READER_CONNECTIONS_LOCK:
                # Release any read snapshot a previous fetch left
                # pinned on the cached connection, so this SELECT
                # sees the latest committed records. The connection
                # is read-only — there is never a write to lose.
                conn.rollback()
                rows = conn.execute(
                    "SELECT * FROM deletion_receipts ORDER BY rowid DESC"
                ).fetchall()
        except _sqlite3.OperationalError:
            return OperationRecords()  # table not created yet
        receipts = [_receipt_from_row(r) for r in rows]

        class _ReadOnlyReceipts:
            def list_receipts(self):
                return receipts

        return read_operation_records(_ReadOnlyReceipts(), user_id)
    except Exception:
        logger.exception(
            "erasure: operation-record read failed for user %r", user_id
        )
        return OperationRecords(
            conflict="operation records could not be read"
        )


_READER_CONNECTIONS: dict[str, Any] = {}
_READER_CONNECTIONS_LOCK = threading.Lock()


def _reader_connection(db_path: str):
    """The cached read-only connection for one identity database.

    Keyed by the resolved path so a ZENAF_DATA_DIR change opens a
    fresh connection for the new location. A path's connection is
    opened once and kept for the life of the process — it is never
    dropped and reopened, so if the database file at a path is
    replaced, the cached connection keeps reading the file it
    originally opened (whole-directory restore is the packet's
    documented residual risk, not something this reader can
    detect). Staleness within the file is the caller's side of
    the bargain: default_operation_reader rolls the connection
    back before each SELECT, releasing any pinned read snapshot.
    """
    import sqlite3 as _sqlite3

    with _READER_CONNECTIONS_LOCK:
        conn = _READER_CONNECTIONS.get(db_path)
        if conn is None:
            conn = _sqlite3.connect(
                f"file:{db_path}?mode=ro", uri=True, check_same_thread=False
            )
            conn.row_factory = _sqlite3.Row
            _READER_CONNECTIONS[db_path] = conn
        return conn


# ---------------------------------------------------------------------------
# Barrier integrity (§9.4 Rev 4)
# ---------------------------------------------------------------------------


@dataclass
class BarrierVerdict:
    """The barrier-integrity check's outcome for one user."""

    state: str  # "clear" | "proceed" | "hold"
    reason: str = ""
    erased_at: str | None = None
    operation_id: str | None = None
    recovered: list[str] = field(default_factory=list)
    conflict: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "state": self.state,
            "reason": self.reason,
            "erased_at": self.erased_at,
            "operation_id": self.operation_id,
            "recovered": list(self.recovered),
            "conflict": self.conflict,
        }


def check_barrier_integrity(
    user_id: str,
    *,
    narrative_store: Any = None,
    observation_store: Any = None,
    operation_reader: Callable[[str], OperationRecords] | None = None,
) -> BarrierVerdict:
    """The record-first barrier-integrity check (§9.4 Rev 4).

    Runs at the head of every derivation entry point. Stores not
    supplied are constructed on their production paths ONLY when a
    signal exists (a record, or a tombstone on the supplied side):
    the states the lazy path cannot see (a lone tombstone on the
    unsupplied side with no record anywhere) are unreachable in
    this implementation — the operation record is written before
    either tombstone exists — and whenever any signal exists the
    full three-read classification runs.
    """
    reader = operation_reader or default_operation_reader
    try:
        records = reader(user_id)
    except Exception:
        logger.exception(
            "erasure: operation reader failed for user %r", user_id
        )
        return BarrierVerdict(
            state="hold",
            reason="operation-record read failed; failing closed",
            conflict="operation-record read failed",
        )
    if records.conflict:
        return BarrierVerdict(
            state="hold",
            reason=(
                "the signed operation record failed verification; "
                "derivation holds and no barrier is written"
            ),
            conflict=records.conflict,
        )
    record = records.standing or records.completed
    try:
        n_tomb = (
            narrative_store.get_erasure_tombstone(user_id)
            if narrative_store is not None
            else None
        )
        o_tomb = (
            observation_store.get_erasure_tombstone(user_id)
            if observation_store is not None
            else None
        )
        if record is not None or n_tomb is not None or o_tomb is not None:
            if narrative_store is None:
                from .store import NarrativeStore

                narrative_store = NarrativeStore()
                n_tomb = narrative_store.get_erasure_tombstone(user_id)
            if observation_store is None:
                from local_ai.fellowship.observations import ObservationStore

                observation_store = ObservationStore()
                o_tomb = observation_store.get_erasure_tombstone(user_id)
    except Exception:
        logger.exception(
            "erasure: tombstone read failed for user %r", user_id
        )
        return BarrierVerdict(
            state="hold",
            reason="barrier state could not be read; failing closed",
            conflict="barrier state could not be read",
        )
    if record is None and n_tomb is None and o_tomb is None:
        return BarrierVerdict(state="clear")
    if record is None:
        # Tombstones with no authoritative record: hold and report.
        # No boundary is invented, ever (§9.4).
        if n_tomb is not None and o_tomb is not None:
            if n_tomb["erased_at"] != o_tomb["erased_at"]:
                return BarrierVerdict(
                    state="hold",
                    reason=(
                        "the two erasure tombstones disagree and no "
                        "operation record stands to reconcile them"
                    ),
                    conflict=(
                        f"narrative tombstone at {n_tomb['erased_at']}, "
                        f"observations tombstone at {o_tomb['erased_at']}, "
                        "no operation record"
                    ),
                )
            return BarrierVerdict(
                state="hold",
                reason=(
                    "erasure tombstones stand but no operation record "
                    "exists; derivation holds and no boundary is invented"
                ),
                conflict="tombstones without an operation record",
            )
        return BarrierVerdict(
            state="hold",
            reason=(
                "exactly one erasure tombstone stands and no operation "
                "record exists to reconcile from; derivation holds"
            ),
            conflict="one tombstone without an operation record",
        )
    # A verified record governs. A tombstone conflicting with it
    # fails closed: hold, no barrier written (§9.4 Correction A).
    boundary = record.erased_at
    for tomb, name in ((n_tomb, "narrative"), (o_tomb, "observations")):
        if tomb is not None and tomb["erased_at"] != boundary:
            return BarrierVerdict(
                state="hold",
                reason=(
                    f"the {name} tombstone conflicts with the signed "
                    "operation record; derivation holds, no barrier "
                    "is written, and the conflict is reported"
                ),
                operation_id=record.operation_id,
                erased_at=boundary,
                conflict=(
                    f"{name} tombstone at {tomb['erased_at']} vs "
                    f"operation record {record.operation_id} at {boundary}"
                ),
            )
    missing: list[str] = []
    try:
        if n_tomb is None:
            narrative_store.write_erasure_tombstone(
                user_id, boundary, record.operation_id
            )
            missing.append("narrative")
        if o_tomb is None:
            observation_store.write_erasure_tombstone(
                user_id, boundary, record.operation_id
            )
            missing.append("observations")
    except Exception:
        logger.exception(
            "erasure: barrier recovery write failed for user %r", user_id
        )
        return BarrierVerdict(
            state="hold",
            reason="barrier recovery failed; failing closed",
            operation_id=record.operation_id,
            erased_at=boundary,
            conflict="barrier recovery write failed",
        )
    if missing:
        # Recovery happened during this hold; derivation resumes on
        # the NEXT pass, not the reconciling one (§9.4).
        return BarrierVerdict(
            state="hold",
            reason=(
                "barrier integrity was missing and has been recovered "
                f"at the operation record's boundary ({', '.join(missing)} "
                "barrier written); derivation resumes on the next pass"
            ),
            operation_id=record.operation_id,
            erased_at=boundary,
            recovered=missing,
        )
    return BarrierVerdict(
        state="proceed",
        reason=(
            "both barriers verify against the signed operation record; "
            "derivation proceeds from eligible post-erasure sources "
            "only"
            + (
                " (the operation is still incomplete — barrier "
                "integrity is not deletion completion)"
                if records.standing is not None
                else ""
            )
        ),
        operation_id=record.operation_id,
        erased_at=boundary,
    )


# ---------------------------------------------------------------------------
# Provenance resolution (§9.3)
# ---------------------------------------------------------------------------


class ProvenanceResolver:
    """Resolves sources to their origin records' chronology.

    One resolver is built per derivation pass (or per audit) for a
    user with a verified boundary. All origin lookups fail closed:
    a source whose provenance cannot be established resolves to
    None and is ineligible.
    """

    def __init__(
        self,
        user_id: str,
        erased_at: str,
        *,
        narrative_store: Any = None,
        observation_store: Any = None,
        log_path: str | Path | None = None,
        meeting_rows: Iterable[dict] | None = None,
    ) -> None:
        self.user_id = user_id
        self.erased_at = erased_at
        self._boundary = parse_time(erased_at)
        self._narrative = narrative_store
        self._observations = observation_store
        self._log_path = Path(log_path) if log_path is not None else None
        self._meeting_rows = (
            [dict(r) for r in meeting_rows] if meeting_rows is not None else None
        )
        self._log_index: dict[str, dict] | None = None
        self._meetings_cache: list[dict] | None = None

    # -- time discipline ----------------------------------------------------

    def eligible_time(self, value: Any) -> str | None:
        """``value`` canonicalized, iff it parses and is strictly
        after the boundary; otherwise None (equality fails, §9.3)."""
        moment = parse_time(value)
        if moment is None or self._boundary is None:
            return None
        if moment <= self._boundary:
            return None
        return _canon(moment)

    # -- origin access ------------------------------------------------------

    def _narrative_store(self) -> Any:
        if self._narrative is None:
            from .store import NarrativeStore

            self._narrative = NarrativeStore()
        return self._narrative

    def _observation_store(self) -> Any:
        if self._observations is None:
            from local_ai.fellowship.observations import ObservationStore

            self._observations = ObservationStore()
        return self._observations

    def _log_line(self, event_id: str) -> dict | None:
        if self._log_index is None:
            self._log_index = {}
            try:
                from local_ai.activity import _activity_log_path

                path = self._log_path or _activity_log_path()
                with Path(path).open("r", encoding="utf-8") as handle:
                    for line in handle:
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            record = json.loads(line)
                        except (json.JSONDecodeError, TypeError):
                            continue
                        if isinstance(record, dict) and record.get("id"):
                            self._log_index[record["id"]] = record
            except OSError:
                logger.warning(
                    "erasure: activity log unreadable for provenance "
                    "resolution; event origins fail closed"
                )
        return self._log_index.get(event_id)

    def _meetings(self) -> list[dict]:
        # Meeting rows come only from injection (the sweep's
        # meeting_provider, friction's resolved rows, the delete
        # flow). The narrative package does not import the
        # conversation package (S0 separation pin); uninjected,
        # meeting origins are unresolvable and fail closed (§9.3).
        if self._meeting_rows is not None:
            return self._meeting_rows
        return []

    def _meeting_by_key(self, meeting_key: str) -> dict | None:
        for row in self._meetings():
            key = (
                f"meeting-{row.get('archetype_id')}-"
                f"{row.get('keystone_index')}"
            )
            if key == meeting_key:
                return row
        return None

    def _meeting_for_event(self, entity_id: str) -> dict | None:
        for row in self._meetings():
            conversation_id = row.get("conversation_id")
            if not conversation_id:
                # The stored column is authoritative; the fallback
                # is the deterministic id format (the same format
                # friction's _meeting_key replicates — the narrative
                # package does not import the conversation package,
                # S0 separation pin).
                conversation_id = (
                    f"meeting-{row.get('archetype_id')}-"
                    f"{row.get('keystone_index')}"
                )
            if conversation_id and conversation_id == entity_id:
                return row
        return None

    # -- resolution ---------------------------------------------------------

    def _event_origin(self, event_id: str) -> tuple[str, list[str]] | None:
        """(origin time, [corroborating times]) for a log event id.

        None when the origin cannot be established or the event is
        excluded by rule. Culminations resolve to their origin
        record; the culmination event's own timestamp corroborates
        (both must postdate the boundary — a backdated culmination
        row or a pre-boundary culmination event each fail, §9.3).
        """
        line = self._log_line(event_id)
        if line is None:
            return None
        kind = line.get("type", "")
        if kind == "claim_decided":
            # Founder election, Option B: claims carry no evidence
            # chronology, so a claim culmination is excluded as a
            # post-erasure source. No assimilation exception.
            return None
        if kind == "meeting_completed":
            meeting = self._meeting_for_event(line.get("entity_id", ""))
            if meeting is None:
                return None
            origin = meeting.get("created_at")
            own = line.get("created_at")
            if not origin or not own:
                return None
            return (str(origin), [str(own)])
        created = line.get("created_at")
        if not created:
            return None
        return (str(created), [])

    def _checked_origin(
        self, origin: tuple[str, list[str]] | None
    ) -> str | None:
        if origin is None:
            return None
        head, corroborating = origin
        resolved = self.eligible_time(head)
        if resolved is None:
            return None
        for other in corroborating:
            if self.eligible_time(other) is None:
                return None
        return resolved

    def origin_time_for_event(self, event: Any) -> str | None:
        """The event's governing provenance time, or None.

        The log line is the origin record; when no line exists, an
        ordinary event may still establish its time by carriage
        (the ``created_at`` emit_event now sets from the same log
        record). A culmination without its origin record fails
        closed — its own timestamp never governs.
        """
        resolved = self._checked_origin(self._event_origin(event.id))
        if resolved is not None:
            return resolved
        if event.kind in ("meeting_completed", "claim_decided"):
            return None
        if self._log_line(event.id) is not None:
            # A line exists but its chronology failed (or the event
            # is a culmination handled above): carriage cannot
            # rescue a failed origin.
            return None
        return self.eligible_time(getattr(event, "created_at", ""))

    def origin_time_for_ref(
        self, kind: str, ref_id: str, *, _depth: int = 0
    ) -> str | None:
        """The origin time for one source reference, or None."""
        if kind == "event":
            return self._checked_origin(self._event_origin(ref_id))
        if kind == "claim":
            # Option B: claims are excluded as post-erasure sources.
            return None
        if kind == "observation":
            if _depth > 0:
                return None
            try:
                obs = self._observation_store().get(self.user_id, ref_id)
            except Exception:
                return None
            if obs is None or not obs.event_ref:
                return None
            return self.origin_time_for_ref(
                "event", obs.event_ref, _depth=_depth + 1
            )
        if kind == "thread":
            try:
                thread = self._narrative_store().get_thread(
                    self.user_id, ref_id
                )
            except Exception:
                return None
            if thread is None:
                return None
            return self.eligible_time(thread.created_at)
        if kind == "meeting":
            row = self._meeting_by_key(ref_id)
            if row is None:
                return None
            return self.eligible_time(row.get("created_at"))
        if kind == "deferred_prose":
            if _depth > 0:
                return None
            try:
                rows = self._narrative_store().deferred_prose_for(self.user_id)
            except Exception:
                return None
            row = next((r for r in rows if r.get("id") == ref_id), None)
            if row is None:
                return None
            # The row's own created_at is only a sanity bound: a
            # row born at or before the boundary cannot complete,
            # whatever its refs say (§9.3).
            if self.eligible_time(row.get("created_at")) is None:
                return None
            try:
                keys = json.loads(row.get("evidence_refs_json") or "[]")
            except (json.JSONDecodeError, TypeError):
                return None
            times: list[str] = []
            for key in keys:
                ref_kind, _, sub_id = str(key).partition(":")
                resolved = self.origin_time_for_ref(
                    ref_kind, sub_id, _depth=_depth + 1
                )
                if resolved is None:
                    return None
                times.append(resolved)
            if not times:
                return None
            # The weakest link governs: min > T iff every ref > T.
            return min(times)
        # journal_entry, commitment, ve_entity, and any other family
        # have no origin record reachable from here: fail closed.
        return None

    # -- admitted sets --------------------------------------------------------

    def admitted_entry(self, kind: str, ref_id: str) -> AdmittedSource | None:
        resolved = self.origin_time_for_ref(kind, ref_id)
        if resolved is None:
            return None
        return (kind, ref_id, resolved)

    def admitted_for_refs(
        self, refs: Iterable[Any]
    ) -> list[AdmittedSource] | None:
        """The admitted set for a set of SourceRefs, or None when
        ANY ref is ineligible (a write's dependencies bind jointly)."""
        out: list[AdmittedSource] = []
        for ref in refs:
            entry = self.admitted_entry(ref.kind, ref.ref_id)
            if entry is None:
                return None
            out.append(entry)
        return out

    def admitted_for_event(self, event: Any) -> AdmittedSource | None:
        resolved = self.origin_time_for_event(event)
        if resolved is None:
            return None
        return ("event", event.id, resolved)


def resolver_from_verdict(
    user_id: str,
    verdict: BarrierVerdict,
    *,
    narrative_store: Any = None,
    observation_store: Any = None,
    log_path: str | Path | None = None,
    meeting_rows: Iterable[dict] | None = None,
) -> ProvenanceResolver | None:
    """A resolver for a "proceed" verdict; None for any other state."""
    if verdict.state != "proceed" or not verdict.erased_at:
        return None
    return ProvenanceResolver(
        user_id,
        verdict.erased_at,
        narrative_store=narrative_store,
        observation_store=observation_store,
        log_path=log_path,
        meeting_rows=meeting_rows,
    )


# ---------------------------------------------------------------------------
# Provenance verification of survivors (§9.5)
# ---------------------------------------------------------------------------


def audit_narrative_store(
    store: Any, user_id: str, resolver: ProvenanceResolver
) -> dict[str, Any]:
    """Full-set provenance audit of the narrative store.

    Every surviving record of the user is verified the way §9.5
    requires: each thread through every evidence row it carries
    (resolved to its origin record — a thread whose founding
    evidence resolves to at-or-before the boundary, or that
    predates the boundary itself, is deleted whole); each reading
    and change through its cited evidence rows (dangling ids fail
    closed), with the structural bases checked for outgrown and
    reinterpreted changes; each deferred row through its refs; each
    observable through its cited ids (evidence rows, thread
    dependencies, meeting dependencies — a claim citation can
    never resolve, so claim-citing survivors fail mechanically);
    each candidate-mention sighting through its event ref, and
    each candidate through its linked sightings (Steward D1).

    The audit derives eligibility HERE, from the origin records —
    never from the erasure operation's own filter. Returns counts
    plus the (family, id) failure list for the operation's report;
    receipts carry the counts only.
    """
    checked = 0
    removed = 0
    failures: list[tuple[str, str]] = []

    threads = store.threads_for(user_id, limit=None)
    surviving = []
    for thread in threads:
        checked += 1
        ok = resolver.eligible_time(thread.created_at) is not None
        if ok:
            for evidence in store.evidence_for(user_id, thread.id):
                if (
                    resolver.origin_time_for_ref(
                        evidence.ref_kind, evidence.ref_id
                    )
                    is None
                ):
                    ok = False
                    break
        if ok:
            surviving.append(thread)
        else:
            failures.append(("thread", thread.id))
            if store.delete_thread(user_id, thread.id):
                removed += 1

    evidence_by_thread: dict[str, dict[str, Any]] = {}

    def _evidence_map(thread_id: str) -> dict[str, Any]:
        if thread_id not in evidence_by_thread:
            evidence_by_thread[thread_id] = {
                row.id: row
                for row in store.evidence_for(user_id, thread_id)
            }
        return evidence_by_thread[thread_id]

    def _cited_ok(thread_id: str, cited_ids: Iterable[str]) -> bool:
        rows = _evidence_map(thread_id)
        for cited in cited_ids:
            row = rows.get(cited)
            if row is None:
                return False  # dangling citation: fail closed
            if (
                resolver.origin_time_for_ref(row.ref_kind, row.ref_id)
                is None
            ):
                return False
        return True

    bad_readings: list[str] = []
    bad_changes: list[str] = []
    surviving_ids = {t.id for t in surviving}
    for thread in surviving:
        for reading in store.readings_for(user_id, thread.id):
            checked += 1
            if not _cited_ok(thread.id, reading.evidence_refs or []):
                bad_readings.append(reading.id)
                failures.append(("reading", reading.id))
        for change in store.changes_for(user_id, thread.id):
            checked += 1
            bad = not _cited_ok(thread.id, change.evidence_refs or [])
            if not bad and change.reason == "outgrown":
                basis = change.absence_last_evidence_at
                if basis:
                    for evidence in store.evidence_for(user_id, thread.id):
                        if evidence.created_at != basis:
                            continue
                        if (
                            resolver.origin_time_for_ref(
                                evidence.ref_kind, evidence.ref_id
                            )
                            is None
                        ):
                            bad = True
                            break
            if not bad and change.reason == "reinterpreted":
                successor = (
                    store.get_thread(user_id, change.successor_thread_id)
                    if change.successor_thread_id
                    else None
                )
                if (
                    successor is None
                    or successor.id not in surviving_ids
                    or resolver.eligible_time(successor.created_at) is None
                ):
                    bad = True
            if bad:
                bad_changes.append(change.id)
                failures.append(("change", change.id))

    bad_deferred: list[str] = []
    for row in store.deferred_prose_for(user_id):
        checked += 1
        if (
            resolver.origin_time_for_ref("deferred_prose", row["id"])
            is None
        ):
            bad_deferred.append(row["id"])
            failures.append(("deferred_prose", row["id"]))

    bad_observables: list[str] = []
    for observable in store.observables_for(user_id):
        checked += 1
        bad = False
        for cited in observable.evidence_refs or []:
            if cited in surviving_ids:
                if resolver.origin_time_for_ref("thread", cited) is None:
                    bad = True
                    break
                continue
            found = None
            for thread in surviving:
                rows = _evidence_map(thread.id)
                if cited in rows:
                    found = rows[cited]
                    break
            if found is None or (
                resolver.origin_time_for_ref(found.ref_kind, found.ref_id)
                is None
            ):
                bad = True
                break
        if not bad and observable.thread_id is None:
            meeting_key = (observable.detail or {}).get("meeting_key")
            if not meeting_key or (
                resolver.origin_time_for_ref("meeting", str(meeting_key))
                is None
            ):
                bad = True
        if bad:
            bad_observables.append(observable.id)
            failures.append(("observable", observable.id))

    if bad_readings or bad_changes or bad_deferred or bad_observables:
        outcome = store.delete_rows_for_audit(
            user_id,
            reading_ids=bad_readings,
            change_ids=bad_changes,
            deferred_ids=bad_deferred,
            observable_ids=bad_observables,
        )
        removed += sum(outcome.values())

    # Steward D1 (packet §8.2 point 3): the audit reaches the
    # candidate-mention family with the same standard — every
    # surviving sighting's event ref is resolved to its origin
    # and must be eligible there; a candidate survives only on
    # at least one currently-linked eligible sighting (a
    # candidate all of whose sightings fail is removed, with its
    # links and the acts that name it).
    bad_sightings: list[str] = []
    for sighting in store.sightings_for(user_id):
        checked += 1
        if (
            resolver.origin_time_for_ref(sighting.ref_kind, sighting.ref_id)
            is None
        ):
            bad_sightings.append(sighting.id)
            failures.append(("candidate_sighting", sighting.id))
    bad_sighting_set = set(bad_sightings)
    bad_candidates: list[str] = []
    for candidate in store.candidates_for(user_id):
        checked += 1
        linked = store.sightings_for_candidate(user_id, candidate.id)
        if not any(s.id not in bad_sighting_set for s in linked):
            bad_candidates.append(candidate.id)
            failures.append(("candidate_mention", candidate.id))
    if bad_sightings or bad_candidates:
        outcome = store.delete_candidates_for_audit(
            user_id,
            sighting_ids=bad_sightings,
            candidate_ids=bad_candidates,
        )
        removed += sum(outcome.values())
    return {"checked": checked, "removed": removed, "failures": failures}


def audit_observation_store(
    store: Any, user_id: str, resolver: ProvenanceResolver
) -> dict[str, Any]:
    """Full-set provenance audit of the fellowship observations:
    every surviving observation's event resolves to its origin
    record and must postdate the boundary (§9.5)."""
    checked = 0
    removed = 0
    failures: list[tuple[str, str]] = []
    for observation in store.list_for_user(user_id, limit=1_000_000):
        checked += 1
        if (
            resolver.origin_time_for_ref("observation", observation.id)
            is None
        ):
            failures.append(("observation", observation.id))
            if store.delete_observation(user_id, observation.id):
                removed += 1
    return {"checked": checked, "removed": removed, "failures": failures}


def audit_provenance_store(
    store: Any,
    user_id: str,
    *,
    erased_ids: Iterable[str] = (),
    erased_hashes: Iterable[str] = (),
    held_ids: Iterable[str] = (),
) -> dict[str, Any]:
    """Post-erasure audit of the provenance registry (Foundation A,
    packet §5.3(b) / N4).

    Verifies, from the registry's own surviving records — never
    from the erasure step's report:

    - the §2 invariant: no surviving non-held row references an
      erased artifact id through any channel (link endpoint,
      variation_of, JSON value at any depth, opaque-text substring,
      source_hash equality), and no dispute survives on an erased
      artifact;
    - the §4.3 reach invariant: every surviving non-held artifact's
      cached reach equals a fresh computation from the surviving
      records, the dispute freeze ignored — a cache that disagrees
      is a finding whether the step touched the artifact or not;
    - determinate-class absence: a fresh classification of the
      current registry finds nothing left for this user to erase,
      sever, detach, or recompute.

    Held rows are counted as checked but their own fields are held
    material — references FROM a held row are not findings (they
    resolve with the held cell, and the store reports incomplete
    on the hold regardless). The audit removes nothing; residue is
    the flow's mop-up problem. Returns counts plus the (family,
    id) failure list; receipts carry the counts only.
    """
    from local_ai.provenance.reach import DECAY, WEIGHTS, downstream_distances
    from local_ai.provenance.store import _json_leaf_strings

    erased = set(erased_ids)
    hashes = set(erased_hashes)
    held = set(held_ids)
    checked = 0
    failures: list[tuple[str, str]] = []

    artifacts = store.list_artifacts()
    # Raw reads for events and links: an unparseable context is
    # itself audit material (packet §1.3 unknown-payload rule),
    # so the audit never routes event reads through the parsed
    # accessors that would raise on it.
    snapshot = store.registry_snapshot()
    events_by_artifact: dict[str, list[dict[str, Any]]] = {}
    for event in snapshot["events"]:
        events_by_artifact.setdefault(event["artifact_id"], []).append(event)

    def _references(text: Any) -> bool:
        if not isinstance(text, str) or not text:
            return False
        return any(eid in text for eid in erased)

    for art in artifacts:
        checked += 1
        aid = art["artifact_id"]
        if aid in held:
            continue
        if art.get("variation_of") in erased:
            failures.append(("variation_of", aid))
        if art.get("source_hash") in hashes:
            failures.append(("source_hash", aid))
        if _references(art.get("title")) or _references(art.get("styled_by")):
            failures.append(("reference", aid))
        description = art.get("description") or ""
        desc_hit = False
        try:
            doc = json.loads(description)
        except (ValueError, TypeError):
            doc = None
        if isinstance(doc, (dict, list)):
            desc_hit = any(
                leaf in erased or _references(leaf)
                for leaf in _json_leaf_strings(doc)
            )
        else:
            desc_hit = _references(description)
        cast_hit = any(
            isinstance(c, str) and (c in erased or _references(c))
            for c in (art.get("archetype_cast") or [])
        )
        if desc_hit or cast_hit:
            failures.append(("reference", aid))
        # §4.3: cached reach equals fresh computation, freeze ignored.
        distances = downstream_distances(store, aid)
        total = 0.0
        for node_id, dist in distances.items():
            for event in events_by_artifact.get(node_id, []):
                total += WEIGHTS.get(event["type"], 0.0) * (DECAY ** dist)
        if total != float(art["reach_cached"]):
            failures.append(("reach", aid))

    for link in snapshot["links"]:
        checked += 1
        if link["child_id"] in erased or link["parent_id"] in erased:
            failures.append(
                ("link", f"{link['child_id']}>{link['parent_id']}")
            )
    for event in snapshot["events"]:
        checked += 1
        raw_context = event.get("context") or "{}"
        try:
            doc = json.loads(raw_context)
        except (ValueError, TypeError):
            doc = None
        if isinstance(doc, (dict, list)):
            hit = any(
                leaf in erased or _references(leaf)
                for leaf in _json_leaf_strings(doc)
            )
        else:
            hit = _references(raw_context)
        if hit:
            failures.append(("event_context", event["event_id"]))

    for dispute in store.list_disputes():
        checked += 1
        if dispute["artifact_id"] in erased:
            failures.append(("dispute", dispute["dispute_id"]))
            continue
        if dispute["dispute_id"] in held:
            continue
        if _references(dispute.get("evidence")) or _references(
            dispute.get("resolution_note")
        ):
            failures.append(("dispute_text", dispute["dispute_id"]))

    plan = store.classify_for_erasure(user_id)
    for entry in plan["entries"]:
        if entry["disposition"] in ("erase", "sever", "detach", "recompute"):
            failures.append(("classification", entry["id"]))

    return {"checked": checked, "removed": 0, "failures": failures}


__all__ = [
    "AdmittedSource",
    "BarrierVerdict",
    "OPERATION_SCOPE",
    "OperationRecord",
    "OperationRecords",
    "ProvenanceResolver",
    "audit_narrative_store",
    "audit_observation_store",
    "audit_provenance_store",
    "check_barrier_integrity",
    "default_operation_reader",
    "parse_time",
    "read_operation_records",
    "resolver_from_verdict",
]

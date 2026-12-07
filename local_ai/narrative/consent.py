"""Narrative Steward consent gate (increment A).

One rule, enforced the same way on the install path and the sweep
path: steward derivation runs for a visitor only when that visitor
holds the dedicated, default-off steward permission flag.

The flag is a permissions-v1 flag, not a scope (proposal §1.8):
``steward_derivation`` in ``permissions_json``, default ``False``,
added to the frontend defaults and the backend key list so existing
rows read ``False`` for it until the visitor turns it on. The
approved wording for the toggle is: "Can Zenaf connect our talks
into ongoing threads and note what they might mean? The notes are
kept in your narrative record. You can turn this off at any time —
that stops new notes. If you mention someone who isn't in your
records yet, Zenaf may keep a provisional note of their name and
where they came up. The note isn't a person record, and it doesn't
claim anything about who they are. Its only use is to ask — when
coordination is also on — whether you'd like them tracked properly.
These notes clear and erase with the rest of your narrative record."
(Wording revised 2026-11-15 twice: first by the D2 interim
disclosure correction, which removed an erasure promise no surface
could yet perform; then by the Steward D1 candidate-retention
disclosure — founder ruling Q3: retaining people's names as
candidate records is NOT covered by implication and required this
explicit revision. The same revision retired the interim erasure
clause, which D2's verified Scope S erasure had made false, and
replaced it with the clear-and-erase statement D1's own coverage
expansion makes true of the whole narrative record. Consent text
changes by explicit revision, never by reinterpretation: every
carrier of this text — the capability registry's R2 entry, the
onboarding gate, and the settings Permissions section — carries
the identical sentence, pinned by
tests/test_steward_disclosure_wording.py.)

The noting capture feed reads this same flag (deployment-
configuration reconciliation, 2026-12-07): the disclosure above
is the wording that covers notes kept in the narrative record
("note what they might mean... The notes are kept in your
narrative record... that stops new notes"), so the
ConversationService noting seam composes its per-seat env switch
with ``steward_consent_allowed`` for the turn's visitor — the env
switch alone never captures for a visitor whose consent is
closed. The reader is wired into the service by the routes, in
the same injection pattern as the noting writer.

Revision note (2026-12-07, founder ruling "Autonomy Without
Administrative Burden", PR-1): the consent version became
"permissions-v3". The v3 entry authorization is the single
informed authorization for personalized intelligence
development: it discloses retains / derives / associates /
interprets / synthesizes / personalizes, plus its limitations
(never model-weight training, never sharing outside the
account, never spending, publishing as the visitor, or acting
outside Zenaf), and carries the permissions-v2 steward
paragraph verbatim — so every v2 disclosure, including
candidate name retention, remains true under v3. Candidate
capture therefore accepts both disclosure-carrying versions
(``CANDIDATE_DISCLOSURE_VERSIONS``); "permissions-v1" stays
excluded, per Q3. Consent text changes by explicit revision,
never by reinterpretation — this paragraph records that
revision.

Candidate capture is gated on this disclosure standing FOR THE
CONSENTING USER (D1 packet §§8.1/15.5): a consent recorded under
an earlier consent version was given under wording that did not
disclose name retention, and is not read as covering it — no
grandfathering. ``candidate_capture_disclosed`` below is that
gate: the derivation flag AND a stored ``consent_version`` in
``CANDIDATE_DISCLOSURE_VERSIONS``. It is read-only and fail-closed
exactly like the flag reads, and never touches the settings
helper.

This module is deliberately a leaf: it imports nothing from
narrative derivation or the narrative store, so derivation can
import it without a cycle. Since the founder's Q4 ruling
(2026-11-15, Packet C1 Slice A Revision 2), the conversation turn
path also reads it — at turn-event emission, where it gates
subject carriage into the fellowship activity log (and, since
the 2026-12-07 reconciliation, at the noting capture seam, where
it gates capture itself): conversation
working state is maintained independently of consent, but no
subject metadata enters the persistent log for a visitor whose
derivation flag is off, and never retrospectively. The read
remains read-only and fail-closed, and this module still imports
nothing from the conversation layer. The read mirrors the
capability registry's ``resolve_visitor_state``:
a direct read-only SELECT on the permissions row. It must NEVER
use the settings helper (``get_user_permissions_settings``) — that
helper INSERTs a row for unknown users, a write that does not
belong on a derivation gate. Any failure, any missing row, any
missing or non-boolean flag resolves to ``False``: unknown fails
closed, and no derivation runs.
"""

from __future__ import annotations

import json
import logging

logger = logging.getLogger(__name__)

#: permissions-v1 flag key for Narrative Steward derivation.
STEWARD_PERMISSION_KEY = "steward_derivation"

#: The consent-text version that carries the D1 candidate-
#: retention disclosure (Steward D1, packet §§8.1/15.5). The
#: frontend records this string in ``consent_version`` when a
#: visitor consents (or re-saves permissions) under the revised
#: toggle wording; both frontend carriers of the constant
#: (ConsentOnboardingGate, PermissionsSection) hold the same
#: value. A stored version from before the disclosure —
#: "permissions-v1" — means the consent on record was given
#: under wording that never mentioned name retention, and
#: candidate capture must not run for that visitor until they
#: consent under the revised text.
DISCLOSURE_CONSENT_VERSION = "permissions-v3"

#: Every consent version whose standing text carries the D1
#: candidate-retention disclosure. v3 carries the v2 sentences
#: verbatim (see the revision note in the module docstring), so
#: both cover name retention; "permissions-v1" stays excluded.
CANDIDATE_DISCLOSURE_VERSIONS = ("permissions-v2", "permissions-v3")

#: The consent-text version that carries the development
#: authorization disclosure (founder directions 2026-12-07 13:20 +
#: 13:28 PT, autonomy-gates audit §6): preparation and prompt-layer
#: personalization from the visitor's retained material. A sibling
#: surface change puts the permissions-v3 text on the entry/Settings
#: consent surface; a consent recorded under permissions-v1 or
#: permissions-v2 was given under wording that did not disclose
#: this behaviour, and is NOT read as covering it — no stretching
#: an old grant by code alone. See
#: ``development_authorization_allowed`` below.
DEVELOPMENT_CONSENT_VERSION = "permissions-v3"

#: permissions-v1 flag key for Narrative Steward cross-branch
#: coordination (Phase 1, addendum §4.5 / §7(c)). Distinct from
#: derivation by design: a visitor may want patterns recognized
#: within individual conversations without distributing those
#: observations to other branches. Default ``False`` like the
#: derivation flag; missing, malformed, or unavailable state fails
#: closed. This flag never expands the derivation flag's meaning,
#: and neither flag overrides aspiration permissions or evidence
#: restrictions — those are enforced by their own paths, not here.
STEWARD_COORDINATION_KEY = "steward_coordination"


def _account_closing(connection, user_id: str) -> bool:
    """Account-closure freeze (Governance Completion Step 6,
    DEC-5): while a closure operation stands, the account's state
    on the VE users row is 'closing' (or 'closed'), and NO
    derivation may run for it — derivations are writes the freeze
    prevents, and every derivation gate in this module funnels
    through the reads below. A database that predates the closure
    build (no users table / no account_state column) is not
    closing; any other failure resolves to not-closing HERE only
    because the flag reads themselves fail closed on error."""
    try:
        row = connection.execute(
            "SELECT account_state FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
    except Exception:
        return False
    if row is None:
        return False
    return row[0] in ("closing", "closed")


def steward_consent_allowed(
    user_id: str | None,
    *,
    connection=None,
) -> bool:
    """Does this visitor hold the steward derivation flag?

    Read-only: a single SELECT of ``permissions_json`` for the user.
    ``connection`` is an injectable SQLite connection (tests pass a
    connection to a tmp permissions database); when omitted, the
    vision-execution storage connection is used, exactly as
    ``resolve_visitor_state`` does. Never inserts, never updates,
    never calls the settings helper.
    """
    if not user_id:
        return False
    try:
        if connection is None:
            from local_ai.vision_execution.storage import get_connection

            connection = get_connection()
        if _account_closing(connection, user_id):
            return False
        row = connection.execute(
            "SELECT permissions_json FROM user_permissions_settings "
            "WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        if row is None:
            return False
        try:
            parsed = json.loads(row[0] or "{}")
        except (json.JSONDecodeError, TypeError):
            return False
        if not isinstance(parsed, dict):
            return False
        return parsed.get(STEWARD_PERMISSION_KEY) is True
    except Exception:
        logger.exception(
            "narrative: steward consent check failed for user %r; "
            "failing closed",
            user_id,
        )
        return False


def _flag_allowed(
    user_id: str | None,
    flag_key: str,
    *,
    connection=None,
) -> bool:
    """Shared fail-closed flag read (derivation + coordination).

    Same discipline as ``steward_consent_allowed``: a direct
    read-only SELECT on the permissions row, never the settings
    helper (which INSERTs). Any failure, missing row, or non-``True``
    value resolves to ``False``.
    """
    if not user_id:
        return False
    try:
        if connection is None:
            from local_ai.vision_execution.storage import get_connection

            connection = get_connection()
        if _account_closing(connection, user_id):
            return False
        row = connection.execute(
            "SELECT permissions_json FROM user_permissions_settings "
            "WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        if row is None:
            return False
        try:
            parsed = json.loads(row[0] or "{}")
        except (json.JSONDecodeError, TypeError):
            return False
        if not isinstance(parsed, dict):
            return False
        return parsed.get(flag_key) is True
    except Exception:
        logger.exception(
            "narrative: steward consent check failed for user %r; "
            "failing closed",
            user_id,
        )
        return False


def candidate_capture_disclosed(
    user_id: str | None,
    *,
    connection=None,
) -> bool:
    """May candidate-mention capture run for this visitor?

    The D1 disclosure gate (packet §§8.1/15.5, founder ruling
    Q3): capture is lawful only under a derivation consent whose
    standing text discloses name retention, and a consent given
    under the pre-disclosure wording is not read as covering it.
    True exactly when the derivation flag is on AND the stored
    ``consent_version`` is one of ``CANDIDATE_DISCLOSURE_VERSIONS``
    — the versions whose standing text carries the candidate-
    retention disclosure (v3 carries the v2 sentences verbatim).

    Read-only and fail-closed, the leaf's standing discipline: a
    single SELECT, never the settings helper, and any failure —
    missing row, missing column (a minimal permissions table),
    malformed JSON, a non-boolean flag, an unreadable database —
    resolves to False. This gate governs CAPTURE only; derivation
    itself continues under the flag alone, exactly as before D1.
    """
    if not user_id:
        return False
    try:
        if connection is None:
            from local_ai.vision_execution.storage import get_connection

            connection = get_connection()
        if _account_closing(connection, user_id):
            return False
        row = connection.execute(
            "SELECT permissions_json, consent_version FROM "
            "user_permissions_settings WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        if row is None:
            return False
        try:
            parsed = json.loads(row[0] or "{}")
        except (json.JSONDecodeError, TypeError):
            return False
        if not isinstance(parsed, dict):
            return False
        if parsed.get(STEWARD_PERMISSION_KEY) is not True:
            return False
        return row[1] in CANDIDATE_DISCLOSURE_VERSIONS
    except Exception:
        logger.exception(
            "narrative: candidate disclosure check failed for user "
            "%r; failing closed",
            user_id,
        )
        return False


def development_authorization_allowed(
    user_id: str | None,
    *,
    connection=None,
) -> bool:
    """Has this visitor granted the development authorization?

    Founder directions 2026-12-07 13:20 PT ("Autonomy Without
    Administrative Burden") and 13:28 PT ("Native Developmental
    Signals — Authority Reconciliation"), autonomy-gates audit §6.
    The signal/personality machinery models five INDEPENDENT
    properties, never collapsed into one another: (1) authorization
    to prepare/use material for personal development; (2) evidential
    support & provisional usefulness; (3) explicit visitor
    confirmation (per-signal pending/approved/rejected — a RECORD,
    not a gate on (4)); (4) prompt-layer personalization eligibility
    = (1) + (2), NOT (3); (5) model-weight-training eligibility —
    separately authorized, conferred/marked by nothing in this work.

    This reader is property (1) for the reconciled behaviours
    (native signal preparation, import distillation, candidate
    derivation, prompt-layer profile writes): True exactly when the
    ``steward_derivation`` flag is True AND the stored
    ``consent_version`` equals ``DEVELOPMENT_CONSENT_VERSION``
    ("permissions-v3") AND the account is not closing/closed. The
    v3 disclosure is what covers preparation + prompt-layer
    personalization from native material; grants recorded under
    permissions-v1/v2 do NOT unlock it — fail-closed, never stretch
    an old grant by code alone.

    Read-only and fail-closed, mirroring
    ``candidate_capture_disclosed``'s discipline exactly: a single
    SELECT, never the settings helper (which INSERTs), and any
    failure — missing row, missing column, malformed JSON, a
    non-boolean flag, an unreadable database — resolves to False.
    This reader confers and marks NOTHING about property (5):
    ``train:self`` remains the standing authorization for
    weight-training eligibility, untouched by this gate.
    """
    if not user_id:
        return False
    try:
        if connection is None:
            from local_ai.vision_execution.storage import get_connection

            connection = get_connection()
        if _account_closing(connection, user_id):
            return False
        row = connection.execute(
            "SELECT permissions_json, consent_version FROM "
            "user_permissions_settings WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        if row is None:
            return False
        try:
            parsed = json.loads(row[0] or "{}")
        except (json.JSONDecodeError, TypeError):
            return False
        if not isinstance(parsed, dict):
            return False
        if parsed.get(STEWARD_PERMISSION_KEY) is not True:
            return False
        return row[1] == DEVELOPMENT_CONSENT_VERSION
    except Exception:
        logger.exception(
            "narrative: development authorization check failed for "
            "user %r; failing closed",
            user_id,
        )
        return False


def steward_coordination_allowed(
    user_id: str | None,
    *,
    connection=None,
) -> bool:
    """Does this visitor hold the coordination flag?

    Default-off ``steward_coordination`` in ``permissions_json``.
    Fail-closed exactly like the derivation flag. This flag
    authorizes eligible narrative context to cross branch
    boundaries; it does not authorize derivation, and derivation
    does not authorize coordination.
    """
    return _flag_allowed(user_id, STEWARD_COORDINATION_KEY, connection=connection)


def coordination_allowed(
    user_id: str | None,
    *,
    connection=None,
) -> bool:
    """Are BOTH coordination prerequisites satisfied?

    Derived cross-branch coordination requires the derivation flag
    AND the coordination flag, alongside relevance assessment
    (which this function does not perform — see relevance.py and
    coordination.py). Either flag off, missing, malformed, or
    unreadable closes coordination. The check is re-run at every
    context preparation; prior eligibility never permanently
    authorizes subsequent disclosure.
    """
    return steward_consent_allowed(
        user_id, connection=connection
    ) and steward_coordination_allowed(user_id, connection=connection)

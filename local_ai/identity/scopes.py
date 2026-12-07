"""Granular, revocable consent scopes. Default-deny.

Scopes gate every use of the owner's identity-derived data:
- train:self      — distill imported presence into training signals
- rent:zone:*     — rental prefix; the rental layer will check rent:zone:<name>

The ledger is append-only; active_scopes() folds grants/revokes.
"""
from __future__ import annotations

import re
from typing import TYPE_CHECKING

from . import ScopeDenied

if TYPE_CHECKING:
    from .store import IdentityStore

KNOWN_SCOPES: dict[str, str] = {
    "train:self": (
        "Use my data to train my doppelganger. Gates distillation of "
        "imported presence into candidate training signals."
    ),
    "rent:zone:*": (
        "Allow rental of my doppelganger in a zone. Prefix pattern — the "
        "rental layer checks rent:zone:<name>; a rent:zone:* grant covers "
        "all zones, a rent:zone:<name> grant covers one."
    ),
    # Retired (founder ruling 2026-12-07, Autonomy Q1): the standing
    # "delete:execute" pre-grant. The visitor does not grant Zenaf
    # standing permission to exercise the visitor's own authority
    # over their information — the erasure act itself (informed,
    # explicit typed-DELETE confirmation of scope and consequences,
    # under the authenticated owner session) is the authorization.
    # Historical delete:execute ledger events remain readable as
    # history: active_scopes() folds raw events without validating
    # against this table. The erasure protocol's operation TOKENS
    # (delete:execute/1.1 … /1.7, in narrative/eligibility.py) are
    # generation bindings, not this consent scope, and are unchanged.
    # Native character development (N1, item 6 as restated by R-6):
    # the vocabulary for DIRECT DESIGNATION of an author's own
    # material. Designation is the author's own act, recorded in the
    # developmental store's ledger; neither entry confers training
    # eligibility or training authorization — those remain separate,
    # future, purpose-specific rulings (T-6).
    "designate:native_development": (
        "Designate my own material for native development of "
        "characters I author. A designation records intent only; it "
        "confers no training eligibility or authorization."
    ),
    "designate:future_model_adaptation": (
        "Designate my own material for potential future model "
        "adaptation of characters I author. A designation records "
        "intent only; it confers no training eligibility or "
        "authorization, and no training follows from it."
    ),
}

_ZONE_GRANT_RE = re.compile(r"rent:zone:([A-Za-z0-9][A-Za-z0-9_-]*)")


def validate_scope(scope: str) -> str:
    """Normalize and validate a scope string. Raises ValueError if unknown."""
    s = (scope or "").strip()
    if not s:
        raise ValueError("Scope must be a non-empty string.")
    if s in KNOWN_SCOPES:
        return s
    if _ZONE_GRANT_RE.fullmatch(s):
        return s
    raise ValueError(
        f"Unknown scope '{s}'. Known scopes: {', '.join(sorted(KNOWN_SCOPES))} "
        "or rent:zone:<name>."
    )


def check_scope(
    scope: str, *, store: IdentityStore | None = None, user_id: str | None = None
) -> bool:
    """True iff `scope` is currently granted. Default-deny.

    A rent:zone:<name> check also passes on an active rent:zone:* grant.
    Unknown scope strings simply return False — deny, don't crash.
    Per-user when user_id is given (that user's grants + global grants).
    """
    s = (scope or "").strip()
    if not s:
        return False
    from .store import IdentityStore as _Store

    store = store or _Store()
    active = store.active_scopes(user_id=user_id)
    if s in active:
        return True
    if s.startswith("rent:zone:") and "rent:zone:*" in active:
        return True
    return False


def require_scope(
    scope: str, *, store: IdentityStore | None = None, user_id: str | None = None
) -> None:
    """Raise ScopeDenied unless `scope` is currently granted."""
    if not check_scope(scope, store=store, user_id=user_id):
        raise ScopeDenied(scope)

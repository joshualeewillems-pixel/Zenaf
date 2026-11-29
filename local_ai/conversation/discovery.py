"""Shared deterministic reference resolution — the Shared Faculty
of Discovery (founder direction + audit, 2026-11-29).

The live-encounter forensic of 2026-11-29 found the missing
faculty: a seat could address a temporal capability only by a
record's machine id, and ids reach seat-readable context only
inside subject-gated blocks — so in an ordinary, subject-less
conversation the project-scoped calls were unformable and the
seat fell back to the portfolio form and to prose. This module is
the shared fix, deliberately small: ONE deterministic resolver
that turns a human reference (the undertaking's name as the
visitor calls it) into a record of the CALLER's own, beneath the
invocation seam, so every capability addressed by a project
reference shares the same resolution semantics.

Matching stays simple, per the founder's clarification — exact
identifiers, normalized titles, unique token-based containment,
candidate suggestions; nothing cleverer:

1. the reference IS a record id (the owner-scoped get succeeds)
   -> resolved, via "id";
2. normalized-title equality -> resolved, via "title" (two
   records sharing the normalized title -> ambiguous);
3. unique token containment — the reference's token set is a
   subset of exactly one title's token set -> resolved, via
   "containment"; a subset of several -> ambiguous with those
   candidates. Token boundaries are real: token "2" never
   matches token "20";
4. otherwise not_found, with up to three near titles by sequence
   similarity offered as SUGGESTIONS — presented to the seat as
   questions it may put to the visitor, never bound.

Ambiguity is a correct outcome, not a failure: it is resolved
through ordinary conversation, not by machinery. There is no
ranking engine and no inference layer here.

Ownership is structural: the corpus is the caller's records only,
read through the storage layer's user-scoped getters (the PR
#409 discipline) — another account's records are never listed,
never matched, and never named in candidates or suggestions.
Resolution reads only; it writes nothing and touches no subject
machinery: discovered material is per-invocation, and the
conversation's selected subject is never changed by it.

Never raises: a storage failure degrades to not_found with no
suggestions (fail-closed, no leak).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Callable

logger = logging.getLogger(__name__)

#: The suggestion bound and similarity floor: near titles above
#: this sequence-similarity ratio (on normalized text) are
#: offered as suggestions — marked as suggestions, never bound.
SUGGESTION_SIMILARITY_THRESHOLD = 0.5
MAX_SUGGESTIONS = 3

#: The ambiguity list bound, on the MAX_IDENTITIES precedent:
#: candidates beyond it are counted in prose, never dropped
#: silently.
MAX_CANDIDATES = 12


@dataclass
class Resolution:
    """One reference's resolution outcome.

    ``status`` is "resolved" | "ambiguous" | "not_found". A
    resolved outcome carries ``record_id``, ``title`` and
    ``via`` ("id" | "title" | "containment"); an ambiguous one
    carries ``candidates`` (the records the reference could
    name, as ``{id, title}`` pairs, bounded and deterministically
    ordered); a not-found one carries ``suggestions`` (near
    titles, as ``{id, title}`` pairs — questions for the visitor,
    never bindings)."""

    status: str
    record_id: str | None = None
    title: str | None = None
    via: str | None = None
    candidates: list[dict[str, str]] = field(default_factory=list)
    suggestions: list[dict[str, str]] = field(default_factory=list)


# ---------------------------------------------------------------------------
# normalization — one idiom for reference and titles alike
# ---------------------------------------------------------------------------


def _normalize(text: str) -> str:
    """Casefold, replace every non-alphanumeric character
    (punctuation, dashes, symbols) with a space, collapse
    whitespace. "Tier 2 — Validation trials" and "tier 2
    validation trials" normalize identically."""
    folded = str(text or "").casefold()
    return " ".join(
        "".join(ch if ch.isalnum() else " " for ch in folded).split()
    )


def _tokens(normalized: str) -> frozenset[str]:
    return frozenset(normalized.split())


# ---------------------------------------------------------------------------
# the kind registry — owner-scoped corpus access per record kind
# ---------------------------------------------------------------------------


def _project_get(user_id: str, record_id: str) -> dict[str, Any] | None:
    from local_ai.vision_execution import storage as S

    return S.get_project(record_id, user_id)


def _project_list(user_id: str) -> list[dict[str, Any]]:
    from local_ai.vision_execution import storage as S

    return S.list_projects(user_id)


#: kind -> the owner-scoped get/list pair + the row's title key.
#: Later kinds plug in here without new resolution semantics.
_KINDS: dict[str, dict[str, Any]] = {
    "project": {
        "get": _project_get,
        "list": _project_list,
        "title_key": "title",
    },
}


def _identity(row: dict[str, Any], title_key: str) -> dict[str, str]:
    return {
        "id": str(row.get("id") or ""),
        "title": str(row.get(title_key) or ""),
    }


def _ordered(identities: list[dict[str, str]]) -> list[dict[str, str]]:
    """Deterministic candidate order: by title, then id."""
    return sorted(identities, key=lambda i: (i["title"], i["id"]))


# ---------------------------------------------------------------------------
# the resolver
# ---------------------------------------------------------------------------


def resolve_reference(
    user_id: str,
    reference: str,
    kind: str = "project",
) -> Resolution:
    """Resolve one human reference against the caller's own
    records of ``kind``, by the simple matching order in the
    module docstring. Never raises."""
    ref = reference.strip() if isinstance(reference, str) else ""
    entry = _KINDS.get(kind)
    if not ref or entry is None:
        return Resolution(status="not_found")
    get_one: Callable[[str, str], dict[str, Any] | None] = entry["get"]
    list_all: Callable[[str], list[dict[str, Any]]] = entry["list"]
    title_key: str = entry["title_key"]
    try:
        # 1. the reference IS a record id.
        row = get_one(user_id, ref)
        if row is not None:
            ident = _identity(row, title_key)
            return Resolution(
                status="resolved",
                record_id=ident["id"],
                title=ident["title"],
                via="id",
            )
        rows = list_all(user_id)
        corpus: list[tuple[dict[str, str], str, frozenset[str]]] = []
        for raw in rows:
            ident = _identity(raw, title_key)
            normalized = _normalize(ident["title"])
            corpus.append((ident, normalized, _tokens(normalized)))
        ref_normalized = _normalize(ref)
        if not ref_normalized:
            return Resolution(status="not_found")
        # 2. normalized-title equality.
        exact = [ident for ident, normalized, _ in corpus
                 if normalized == ref_normalized]
        if len(exact) == 1:
            return Resolution(
                status="resolved",
                record_id=exact[0]["id"],
                title=exact[0]["title"],
                via="title",
            )
        if len(exact) > 1:
            return Resolution(
                status="ambiguous",
                candidates=_ordered(exact)[:MAX_CANDIDATES],
            )
        # 3. unique token containment (token boundaries real).
        ref_tokens = _tokens(ref_normalized)
        contained = [
            ident
            for ident, _, title_tokens in corpus
            if ref_tokens and ref_tokens <= title_tokens
        ]
        if len(contained) == 1:
            return Resolution(
                status="resolved",
                record_id=contained[0]["id"],
                title=contained[0]["title"],
                via="containment",
            )
        if len(contained) > 1:
            return Resolution(
                status="ambiguous",
                candidates=_ordered(contained)[:MAX_CANDIDATES],
            )
        # 4. not found — near titles as suggestions only.
        from local_ai.vision_execution.entity_judgment_primitives import (
            sequence_similarity,
        )

        scored = [
            (sequence_similarity(ref_normalized, normalized), ident)
            for ident, normalized, _ in corpus
        ]
        near = [
            ident
            for ratio, ident in sorted(
                scored, key=lambda pair: (-pair[0], pair[1]["title"], pair[1]["id"])
            )
            if ratio >= SUGGESTION_SIMILARITY_THRESHOLD
        ]
        return Resolution(
            status="not_found",
            suggestions=near[:MAX_SUGGESTIONS],
        )
    except Exception:
        logger.exception(
            "discovery: reference resolution failed (kind=%s)", kind
        )
        return Resolution(status="not_found")


__all__ = [
    "MAX_CANDIDATES",
    "MAX_SUGGESTIONS",
    "SUGGESTION_SIMILARITY_THRESHOLD",
    "Resolution",
    "resolve_reference",
]

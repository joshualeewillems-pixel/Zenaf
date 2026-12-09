"""
Document-scoped presentation of washed payloads (presentation helper).

Founder authorization (2026-12-08 §II): a SMALL presentation helper beside
the token machinery — not a context-rendering refactor, and no consumer is
rewired by this module. The representations investigation (2026-12-08)
measured that the canonical opaque tokens (``[[WASH_REF:<class>:<hex>]]``)
are a confusion surface for generative inference at smaller model sizes —
reproduced verbatim in bulk, stripped to bare class:digest strings used as
pseudo-names, swapped between entities — while short document-scoped
aliases were reproduced complete in every measured cell and role phrases
drawn from the source's own vocabulary gave the most faithful fact
carriage. This helper renders a washed payload's tokens into such a
presentation, from the held :class:`OpaqueTokenMap`, at the boundary,
per document.

Machine identity and intellectual presentation need not be identical
(founder principle, 2026-12-08): the canonical opaque mapping and its
occurrence records are preserved untouched underneath — this module reads
the map's local records and never mutates them, and occurrence-aware
restoration (:meth:`OpaqueTokenMap.restore`) round-trips through the
canonical map exactly as before. The presentation is a rendering, not a
new mapping. The private identity map is never transmitted and never
included in any model input; the assignments this module returns are
local records of the same standing as the map itself. Numbering restarts
on every call: there are NO cross-document identifiers.

Forms, per token, in order of preference:

- ``role`` — a meaningful role description ("the clinic director"),
  preferred where supported and appropriate. The helper NEVER invents a
  role: one is used only when the caller supplies it (``roles``, keyed by
  token) from the material's own role vocabulary, only for entity classes
  (person, patient, organization, location, entity — temporal and numeric
  classes have no role phrase in a source's vocabulary, and inventing one
  would add information the wash removed), and only when it passes the
  disclosure rule below.
- ``role_alias`` — role + disambiguating short reference
  ("the receptionist [PERSON-4]"). Two DISTINCT map entities are never
  merged merely because they share a role: when two tokens would render
  to the same role phrase, each keeps the role and gains its own alias,
  so the entities remain distinguishable and an uncertain identity
  relationship (e.g. the wash's unresolved split of one person across two
  tokens) stays visibly split — presentation never silently resolves it.
- ``alias`` — a short unambiguous per-class numbered reference
  (``[PERSON-1]``), assigned per document in order of first appearance.
  The fallback whenever no role is supplied or the role fails a rule.

THE ROLE-DISCLOSURE RULE (implemented in :func:`_role_rejection`): a role
description can itself be identifying, so a supplied role renders only
when the presentation would disclose nothing the washed payload does not
already carry:

1. Shape: the phrase is a single line of plain prose — no brackets, not
   token-shaped, not alias-shaped (a "role" must not smuggle a reference
   form of its own).
2. Presence: the phrase already appears, verbatim (case-insensitive,
   word-boundary), in the washed payload's own surviving prose (tokens
   masked out). The presentation only re-uses vocabulary the released
   payload already contains — a name cannot pass this check, because
   names are exactly what the wash removed from the prose.
3. Non-disclosure: the phrase does not contain any mapped original or
   recorded occurrence surface (word-boundary, case-insensitive). This is
   the belt-and-braces form of the rule for the case where an original
   survives in prose through a wash-stage miss: even then, presentation
   must not re-attach it as an entity's description.

Failure of any check renders the alias form instead, with the reason
recorded on the entry. Role renderings remain subject to every
applicable restriction, policy and destination discipline that governs
the payload itself: this module relaxes none of them, and the existing
independent verification of actual outbound material (the capability's
fail-closed gate) is unchanged and untouched.

CONTRACT — what this presentation does and does not protect against.
Renderer-side guarantees (mechanical, pinned by tests): every reference
in the rendered payload is complete (substitution replaces whole tokens
exactly; the renderer introduces no fragments); distinct tokens render
to pairwise-distinct presentation strings; split entities remain split;
no original identifier text appears in the rendered payload beyond what
the underlying washed payload itself carries; the canonical map and its
occurrence records are not mutated. NOT protected against — these are
MODEL-side behaviours the investigation measured, which no presentation
can prevent: a model inventing references of its own, fragmenting or
mangling references in its OUTPUT, substituting or swapping references
between entities, re-deriving classes from alias labels, inverting
relations between symmetric references, and attribute migration. The
helper is a presentation, never enforcement, and never privacy
clearance: recognition, pseudonymization and semantic transformation do
not establish release eligibility, under any presentation.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Mapping, Optional

from .tokens import OpaqueTokenMap, WASH_TOKEN_RE

PRESENTATION_VERSION = "wash_presentation_v1"

#: Alias label per washing class. Temporal/numeric classes are present
#: because they always render in alias form.
_ALIAS_LABELS = {
    "person_name": "PERSON",
    "patient_name": "PERSON",
    "organization": "ORG",
    "location": "LOC",
    "entity": "ENTITY",
    "general_date": "DATE",
    "dob_labelled_date": "DATE",
    "email": "EMAIL",
    "phone": "PHONE",
    "ssn": "SSN",
    "mrn_labelled": "MRN",
    "long_digit_run": "NUMBER",
}

#: Classes for which a role description can be supported and appropriate.
#: Temporal and numeric classes are excluded by design (see module
#: docstring): a date has no role phrase in the source's vocabulary.
_ROLE_ELIGIBLE_CLASSES = frozenset({
    "person_name",
    "patient_name",
    "organization",
    "location",
    "entity",
})

_ALIAS_SHAPE_RE = re.compile(r"\[[A-Z][A-Z0-9_]*-\d+\]")

# Fallback / form reasons recorded on entries (stable strings).
REASON_NO_ROLE_SUPPLIED = "no_role_supplied"
REASON_CLASS_NOT_ROLE_ELIGIBLE = "class_not_role_eligible"
REASON_ROLE_SHAPE_INVALID = "role_shape_invalid"
REASON_ROLE_NOT_IN_PAYLOAD_PROSE = "role_not_in_payload_prose"
REASON_ROLE_DISCLOSES_ORIGINAL = "role_discloses_mapped_original"
REASON_ROLE_SHARED = "role_shared_by_multiple_entities"


@dataclass(frozen=True)
class PresentationEntry:
    """One token's presentation assignment. A local record, held with the
    same discipline as the token map itself — never transmitted."""

    token: str
    class_name: str
    alias: str  # the short alias assigned to this token regardless of form
    form: str  # "role" | "role_alias" | "alias"
    rendered: str  # the exact string substituted into the payload
    occurrences: int  # occurrences of the token in the payload
    fallback_reason: Optional[str] = None  # why the bare role was not used


@dataclass(frozen=True)
class PresentationResult:
    payload: str
    version: str = PRESENTATION_VERSION
    entries: tuple[PresentationEntry, ...] = ()
    # Token-shaped strings in the payload that are not in the map: left
    # untouched (never guessed, mirroring the rebind discipline) and
    # accounted here.
    unknown_tokens: tuple[str, ...] = ()


def _alias_label(class_name: str) -> str:
    label = _ALIAS_LABELS.get(class_name)
    if label is not None:
        return label
    cleaned = re.sub(r"[^a-z0-9]+", "_", class_name.lower()).strip("_").upper()
    return cleaned or "REF"


def _contains_phrase(haystack_lower: str, phrase_lower: str) -> bool:
    """Word-boundary, case-insensitive phrase containment."""
    return (
        re.search(
            r"(?<!\w)" + re.escape(phrase_lower) + r"(?!\w)", haystack_lower
        )
        is not None
    )


def _role_rejection(
    role: str,
    *,
    class_name: str,
    prose_lower: str,
    originals_lower: list[str],
) -> Optional[str]:
    """The role-disclosure rule: None means the role may render bare."""
    if class_name not in _ROLE_ELIGIBLE_CLASSES:
        return REASON_CLASS_NOT_ROLE_ELIGIBLE
    phrase = role.strip()
    if (
        not phrase
        or "\n" in phrase
        or "[" in phrase
        or "]" in phrase
        or WASH_TOKEN_RE.search(phrase)
        or _ALIAS_SHAPE_RE.search(phrase)
    ):
        return REASON_ROLE_SHAPE_INVALID
    lowered = phrase.lower()
    if not _contains_phrase(prose_lower, lowered):
        return REASON_ROLE_NOT_IN_PAYLOAD_PROSE
    for original in originals_lower:
        if original and _contains_phrase(lowered, original):
            return REASON_ROLE_DISCLOSES_ORIGINAL
    return None


def render_presentation(
    payload: str,
    token_map: OpaqueTokenMap,
    roles: Optional[Mapping[str, str]] = None,
) -> PresentationResult:
    """
    Render ``payload``'s opaque wash tokens into a document-scoped,
    intelligible presentation, from the held ``token_map``.

    ``roles`` maps TOKEN -> role description, supplied by the caller from
    the material's own role vocabulary; tokens without a supplied role
    render in alias form. The map is read, never mutated; numbering
    restarts on every call (one call = one document).
    """
    roles = roles or {}
    # Same-package read of the map's local records (token -> (original,
    # class)); the map itself is never written here.
    by_token = dict(token_map._by_token)

    # First-appearance scan: assignment order and occurrence counts.
    order: list[str] = []
    occurrences: dict[str, int] = {}
    unknown: list[str] = []
    for m in WASH_TOKEN_RE.finditer(payload or ""):
        tok = m.group(0)
        if tok not in by_token:
            if tok not in unknown:
                unknown.append(tok)
            continue
        if tok not in occurrences:
            order.append(tok)
            occurrences[tok] = 0
        occurrences[tok] += 1

    # Aliases: per class label, first-appearance order, this document only.
    counters: dict[str, int] = {}
    alias_of: dict[str, str] = {}
    for tok in order:
        label = _alias_label(by_token[tok][1])
        counters[label] = counters.get(label, 0) + 1
        alias_of[tok] = f"[{label}-{counters[label]}]"

    # Role validation. The prose baseline is the payload with its tokens
    # masked out — what the released payload already carries as text.
    prose_lower = WASH_TOKEN_RE.sub(" ", payload or "").lower()
    originals_lower = sorted(
        {original.lower() for original, _cls in by_token.values() if original}
        | {
            surface.lower()
            for surfaces in token_map._occurrences.values()
            for surface in surfaces
            if surface
        }
    )
    bare_role: dict[str, str] = {}
    rejection: dict[str, str] = {}
    for tok in order:
        supplied = roles.get(tok)
        if supplied is None:
            rejection[tok] = REASON_NO_ROLE_SUPPLIED
            continue
        reason = _role_rejection(
            supplied,
            class_name=by_token[tok][1],
            prose_lower=prose_lower,
            originals_lower=originals_lower,
        )
        if reason is None:
            bare_role[tok] = supplied.strip()
        else:
            rejection[tok] = reason

    # Shared roles never merge distinct entities: each token sharing a
    # normalized role phrase renders role + its own alias.
    role_groups: dict[str, list[str]] = {}
    for tok, phrase in bare_role.items():
        role_groups.setdefault(" ".join(phrase.lower().split()), []).append(tok)
    shared = {key for key, toks in role_groups.items() if len(toks) > 1}

    entries: list[PresentationEntry] = []
    rendered_of: dict[str, str] = {}
    for tok in order:
        _original, class_name = by_token[tok]
        alias = alias_of[tok]
        phrase = bare_role.get(tok)
        if phrase is not None and " ".join(phrase.lower().split()) in shared:
            form, rendered = "role_alias", f"{phrase} {alias}"
            reason: Optional[str] = REASON_ROLE_SHARED
        elif phrase is not None:
            form, rendered = "role", phrase
            reason = None
        else:
            form, rendered = "alias", alias
            reason = rejection.get(tok)
        rendered_of[tok] = rendered
        entries.append(
            PresentationEntry(
                token=tok,
                class_name=class_name,
                alias=alias,
                form=form,
                rendered=rendered,
                occurrences=occurrences[tok],
                fallback_reason=reason,
            )
        )

    def _repl(m: re.Match[str]) -> str:
        return rendered_of.get(m.group(0), m.group(0))

    rendered_payload = WASH_TOKEN_RE.sub(_repl, payload or "")
    # Renderer-side invariant: no known token may survive substitution.
    if any(tok in rendered_payload for tok in rendered_of):
        raise RuntimeError("presentation renderer left a known token in place")

    return PresentationResult(
        payload=rendered_payload,
        entries=tuple(entries),
        unknown_tokens=tuple(unknown),
    )

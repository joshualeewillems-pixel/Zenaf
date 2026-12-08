"""Material-carried confidentiality restrictions (founder principle,
2026-12-07 21:15 PT; bounded C3+C4 implementation accepted 21:38 PT).

"Confidentiality restrictions follow the material, not merely the
interface or capability through which it enters."

Before this module, every confidentiality control in the system was
born per-call (execution-policy privacy input), per-request (client
privacy mode), per-user (consent rows re-read at each gate), or
per-deployment (washing boundary policy) — material records carried
lineage everywhere and restrictions nowhere (see the examination:
``restrictions-follow-material-examination-2026-12-07.md``, drop
points D1–D5). This module is the bounded carrier the examination's
§4 named: a closed vocabulary of independently composable
constraints, recorded on the records that originate material,
inherited by derivations through the lineage refs those derivations
already record, and read through the existing execution-policy
funnel and the existing preparation/context gates. No new store, no
new policy engine, no change to per-user consent, and no change to
ordinary personal-use defaults: absent a restriction on the
material, every flow behaves exactly as it did before.

Vocabulary — three INDEPENDENT constraints (a set, never a single
mutually-exclusive sensitivity label):

- ``local_only``: the material may be processed only by local
  providers; it must never ride a cloud-bound payload.
- ``no_external``: the material must not be transferred to external
  inference or services at all. At the execution-policy funnel this
  composes to the same local-only tightening as ``local_only``; it
  is kept distinct because it also speaks to non-model external
  transfers, which ``local_only`` (a processing-locality statement)
  does not.
- ``no_training``: the material is excluded from training-signal
  preparation and weight-training pipelines, regardless of the
  user's general development authorization. (``train:self`` remains
  the separate property-(5) weight-training authorization; this
  constraint is a property of the material, not of the user.)

Provenance — a restriction state is one of:

- ``established``: the record's restriction provenance is known —
  the constraints present (possibly none) are the whole truth.
  An established state with no constraints is ESTABLISHED
  UNRESTRICTED material.
- ``partial``: some lineage is known and some is not (a derivation
  citing both established and unknown sources). The constraints
  present are binding; the state is NOT affirmatively cleared for
  external inference, because an unknown source may have carried a
  restriction this record does not show.
- ``unknown``: no restriction state was ever recorded (every
  pre-existing record; the column is NULL). Unknown is NOT
  unrestricted: silence is not clearance.

The gate rule for unknown/partial provenance, stated once here and
applied by every reader: **unknown or partial material is not
affirmatively cleared for external inference** — at the
execution-policy funnel it composes to require-local (so the call
is localized or blocked, never silently cloud-bound), while
ordinary internal/local use is undisturbed. Established material is
governed by its constraints exactly as written.

Inheritance: a derivation (reading, change, synopsis, signal,
summary, interpretation, compression — the operation does not
matter) inherits the UNION of its cited sources' constraints.
Summarization, interpretation, and compression are ordinary
derivations: they inherit, they never declassify. The ONLY
relaxation path is an authorized privacy transformation (the
washing capability's governed operations): a record produced by
one carries the transformation's resulting state with the
transformation named in ``via`` — distinguishable in the record
from an ordinary derivation, which never carries a ``via``.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import TYPE_CHECKING, Iterable, Optional

if TYPE_CHECKING:  # import cycle guard: privacy_apply never imports this module
    from ..execution_policy.privacy_apply import PrivacyPolicyInput

LOCAL_ONLY = "local_only"
NO_EXTERNAL = "no_external"
NO_TRAINING = "no_training"

ALL_CONSTRAINTS: frozenset[str] = frozenset({LOCAL_ONLY, NO_EXTERNAL, NO_TRAINING})

#: Constraints that bar the material from external inference.
EXTERNAL_BAR_CONSTRAINTS: frozenset[str] = frozenset({LOCAL_ONLY, NO_EXTERNAL})

PROVENANCE_ESTABLISHED = "established"
PROVENANCE_PARTIAL = "partial"
PROVENANCE_UNKNOWN = "unknown"

_ENVELOPE_VERSION = 1


@dataclass(frozen=True)
class RestrictionState:
    """One record's material restriction state.

    ``constraints`` are binding in every provenance. ``via`` names
    the authorized privacy transformation that produced this state
    (e.g. ``"washing:identity_washing"``); it is None for every
    ordinary record and every ordinary derivation, and store write
    paths refuse a caller-supplied relaxation that does not carry
    one.
    """

    provenance: str = PROVENANCE_UNKNOWN
    constraints: frozenset[str] = frozenset()
    via: Optional[str] = None

    def __post_init__(self) -> None:
        if self.provenance not in (
            PROVENANCE_ESTABLISHED,
            PROVENANCE_PARTIAL,
            PROVENANCE_UNKNOWN,
        ):
            raise ValueError(f"unknown restriction provenance: {self.provenance!r}")
        unknown = set(self.constraints) - ALL_CONSTRAINTS
        if unknown:
            raise ValueError(f"unknown material constraints: {sorted(unknown)!r}")
        object.__setattr__(self, "constraints", frozenset(self.constraints))

    # -- constructors ------------------------------------------------------

    @classmethod
    def unknown(cls) -> "RestrictionState":
        """No restriction state was ever recorded for this material."""
        return cls(provenance=PROVENANCE_UNKNOWN)

    @classmethod
    def unrestricted(cls) -> "RestrictionState":
        """Established unrestricted: provenance known, no constraints."""
        return cls(provenance=PROVENANCE_ESTABLISHED)

    @classmethod
    def established(cls, constraints: Iterable[str] = ()) -> "RestrictionState":
        return cls(
            provenance=PROVENANCE_ESTABLISHED,
            constraints=frozenset(constraints),
        )

    # -- gate predicates -----------------------------------------------------

    @property
    def blocks_external(self) -> bool:
        """A recorded constraint bars external inference outright."""
        return bool(self.constraints & EXTERNAL_BAR_CONSTRAINTS)

    @property
    def blocks_training(self) -> bool:
        return NO_TRAINING in self.constraints

    @property
    def affirmatively_cleared_for_external(self) -> bool:
        """True only when external inference is affirmatively clear:
        provenance established AND no external-bar constraint. Unknown
        and partial provenance are never clearance (the stated rule:
        silence is not clearance)."""
        return self.provenance == PROVENANCE_ESTABLISHED and not self.blocks_external

    # -- envelope (the stored form) ------------------------------------------

    def to_envelope(self) -> dict:
        return {
            "v": _ENVELOPE_VERSION,
            "provenance": self.provenance,
            "constraints": sorted(self.constraints),
            "via": self.via,
        }

    def serialize(self) -> str:
        return json.dumps(self.to_envelope(), ensure_ascii=False, sort_keys=True)

    @classmethod
    def from_envelope(cls, data: object) -> "RestrictionState":
        """Parse a stored envelope (dict form, as presence records
        carry it). Anything malformed reads as UNKNOWN — never as
        unrestricted."""
        if not isinstance(data, dict):
            return cls.unknown()
        provenance = data.get("provenance")
        if provenance not in (
            PROVENANCE_ESTABLISHED,
            PROVENANCE_PARTIAL,
            PROVENANCE_UNKNOWN,
        ):
            return cls.unknown()
        raw = data.get("constraints") or []
        if not isinstance(raw, (list, tuple)):
            return cls.unknown()
        constraints = frozenset(str(c) for c in raw) & ALL_CONSTRAINTS
        via = data.get("via")
        return cls(
            provenance=provenance,
            constraints=constraints,
            via=str(via) if via else None,
        )

    @classmethod
    def parse(cls, raw: Optional[str]) -> "RestrictionState":
        """Parse the stored column form. NULL (never recorded) and
        malformed values both read as UNKNOWN provenance."""
        if raw is None:
            return cls.unknown()
        try:
            data = json.loads(raw)
        except (TypeError, ValueError):
            return cls.unknown()
        return cls.from_envelope(data)


#: The standing unknown state (no restriction ever recorded).
UNKNOWN = RestrictionState.unknown()
#: The standing established-unrestricted state.
UNRESTRICTED = RestrictionState.unrestricted()


def inherit(states: Iterable[RestrictionState]) -> RestrictionState:
    """The restriction state of a derivation citing ``states``.

    Union of constraints (the tightest composition); provenance is
    established only when EVERY source is established — one unknown
    source makes the derivation partial (its known constraints
    still bind), and all-unknown sources make it unknown. An empty
    source list is unknown (no lineage was cited, so nothing about
    the material's provenance is established). Inheritance is an
    ordinary derivation: the result never carries a ``via``.
    """
    states = list(states)
    if not states:
        return RestrictionState.unknown()
    constraints = frozenset().union(*(s.constraints for s in states))
    if all(s.provenance == PROVENANCE_ESTABLISHED for s in states):
        provenance = PROVENANCE_ESTABLISHED
    elif all(s.provenance == PROVENANCE_UNKNOWN for s in states):
        provenance = PROVENANCE_UNKNOWN
    else:
        provenance = PROVENANCE_PARTIAL
    return RestrictionState(provenance=provenance, constraints=constraints)


def merge_attestation(
    existing: RestrictionState, attested: RestrictionState
) -> RestrictionState:
    """Merge a later attestation about the SAME material into its
    recorded state (an evidence row re-attached by a caller who
    knows its origin; an encounter scope re-presented with a mode).

    Constraints union (tighten-only: an attestation can add a
    restriction, never remove one). Provenance: an established
    attestation establishes previously-unknown material; an
    established record stays established; partial stays partial
    unless the attestation is itself about the whole material and
    established, which no caller here claims — partial is left
    alone.
    """
    constraints = existing.constraints | attested.constraints
    if existing.provenance == PROVENANCE_ESTABLISHED:
        provenance = PROVENANCE_ESTABLISHED
    elif attested.provenance == PROVENANCE_ESTABLISHED:
        provenance = (
            PROVENANCE_ESTABLISHED
            if existing.provenance == PROVENANCE_UNKNOWN
            else existing.provenance
        )
    else:
        provenance = existing.provenance
    return RestrictionState(provenance=provenance, constraints=constraints)


def after_authorized_transformation(
    state: RestrictionState,
    *,
    operation: str,
    discharged: Iterable[str],
) -> RestrictionState:
    """The restriction state of material produced by an AUTHORIZED
    PRIVACY TRANSFORMATION (a governed washing-capability
    operation). The transformation — and only the transformation —
    may discharge constraints; the result is established (the
    transformation knows what it produced) and carries the
    operation in ``via`` so the record itself distinguishes it
    from an ordinary derivation, which can never relax a
    restriction. Constraints the transformation does not speak to
    (e.g. ``no_training`` under an identity wash) survive."""
    discharged_set = frozenset(discharged)
    unknown = discharged_set - ALL_CONSTRAINTS
    if unknown:
        raise ValueError(f"unknown material constraints: {sorted(unknown)!r}")
    op = (operation or "").strip()
    if not op:
        raise ValueError("an authorized transformation must name its operation")
    return RestrictionState(
        provenance=PROVENANCE_ESTABLISHED,
        constraints=frozenset(state.constraints) - discharged_set,
        via=f"washing:{op}",
    )


def restrictions_for_privacy_mode(mode: Optional[str]) -> Optional[RestrictionState]:
    """The material restriction a per-request privacy mode attests.

    Mirrors :func:`privacy_mode_to_partial`'s discipline: unknown /
    empty modes attest nothing (None). ``local_only`` is the one
    mode that is a material restriction — the visitor said this
    conversation stays local — and it lands as established
    {local_only, no_external}. ``normal`` is affirmatively
    ordinary: established, no constraints. ``protected`` and
    ``restricted`` constrain per-call ROUTING (allowlists, fallback)
    without barring external inference, so as material attestations
    they are established with no constraints; their routing effect
    stays where it has always lived, in the per-call policy input.
    """
    m = (mode or "").strip().lower()
    if not m:
        return None
    if m == "local_only":
        return RestrictionState.established({LOCAL_ONLY, NO_EXTERNAL})
    if m in ("normal", "protected", "restricted"):
        return RestrictionState.unrestricted()
    return None


def privacy_input_for_material(state: Optional[RestrictionState]):
    """The execution-policy tightening a material state composes
    into the funnel (reader (i)).

    - No material state presented → None (the funnel behaves
      exactly as it did before this carrier existed).
    - Established material barred from external inference
      (``local_only`` / ``no_external``) → require-local, no cloud
      fallback.
    - Unknown or partial provenance → require-local, no cloud
      fallback: the stated conservative rule — such material is
      not affirmatively cleared for external inference by its
      silence. Internal/local execution is undisturbed.
    - Established material with no external bar (including
      established-unrestricted and ``no_training``-only material —
      training is not inference locality) → an empty input, which
      tightens nothing.
    """
    if state is None:
        return None
    from ..execution_policy.privacy_apply import PrivacyPolicyInput

    if state.blocks_external or state.provenance != PROVENANCE_ESTABLISHED:
        return PrivacyPolicyInput(require_local=True, allow_cloud_fallback=False)
    return PrivacyPolicyInput()

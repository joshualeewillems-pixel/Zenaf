"""Typed source references and the evidence tiers (Steward S0).

Every fact the Narrative Steward keeps hangs off a *reference* to a
record owned by another store: a fellowship event, a review claim, a
journal entry, a commitment, a pipeline artifact. References are typed
by *kind*, and every kind belongs to exactly one of the evidence
tiers (audit Part II §7, extended by the governing direction of
2026-11-23, §5.1):

  E — Evidence        the user's verbatim words; system records of
                      what happened. Never generated. The ONLY tier
                      anything may cite as direct evidence.
  V — Derivative      a generated account *of an encounter* (the
                      encounter synopsis, governing §4/§5.1):
                      evidences that the encounter occurred and what
                      it contained at compressed fidelity. Admissible
                      AS DERIVATIVE through graded admission
                      (:func:`require_admissible_evidence`) — its
                      grade travels with the citation, it is never
                      direct evidence, and it may never be quoted as
                      the visitor's words. It is NOT interpretation:
                      its purpose is an account of an encounter, not
                      a claim about significance, and its jurisdiction
                      is evidentiary, which is exactly what the
                      interpretation tier's bar would deny it.
  I — Interpretation  attributable readings of evidence (a thread
                      reading, an observation, an inference). Citable
                      as context, never as evidence: an interpretation
                      cannot ground another interpretation.
  D — Dramatization   stories, scenes, packs, quote cards — tellings
                      shaped for effect. Inadmissible as evidence,
                      mechanically, not by convention.

The store (store.py) resolves every evidence citation through the
choke points in this module: :func:`require_evidence_tier` admits
Tier E only (the strict, original gate — derivation's evidence and
every claim about what someone actually said pass through it), and
:func:`require_admissible_evidence` admits Tier E and Tier V at
their grades (the graded gate the synopsis floor cites through).
A caller holding a dramatization or interpretation ref and asking
to attach it as evidence gets a refusal from this module under
either gate, so the tier boundary cannot be crossed by prompt
wording, surface code, or a future caller being careless.

Kinds are deliberately a closed vocabulary. An unknown kind is a
programming error and raises, mirroring the fellowship event
vocabulary's discipline (events.py).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from local_ai.policy.material_restrictions import RestrictionState


class RefTier(str, Enum):
    """The evidence tiers (audit Part II §7; the derivative grade
    added by the governing direction of 2026-11-23, §5.1)."""

    EVIDENCE = "evidence"
    DERIVATIVE = "derivative"
    INTERPRETATION = "interpretation"
    DRAMATIZATION = "dramatization"


class InadmissibleEvidenceError(ValueError):
    """A non-Evidence-tier ref was offered where evidence is required.

    Subclasses ValueError so store-level validation handling catches
    it with the store's other loud failures, while tests and callers
    can still name the tier violation specifically.
    """


#: Ref kinds whose records are Tier E — evidence. These are exactly
#: the ref_kind values ``thread_evidence`` may carry (audit Part II
#: §2): records owned by stores with verbatim-evidence discipline.
EVIDENCE_REF_KINDS: tuple[str, ...] = (
    "event",          # fellowship event (local_ai/fellowship/events.py)
    "claim",          # review claim (local_ai/agent_intake/review_claims.py)
    "observation",    # fellowship observation — its evidence is a
                      # verbatim quote or entity ref by construction
    "journal_entry",  # pipeline journal entry (user's own text)
    "ve_entity",      # vision-execution entity (initiative/project/task)
    "commitment",     # follow-through commitment (carries source_quote)
)

#: Ref kinds whose records are Tier V — derivative evidence
#: (governing direction §5.1): generated accounts *of an encounter*,
#: admissible as evidence at the derivative grade only, through
#: graded admission. The encounter synopsis is the first and, for
#: now, only kind: the synopsis record lives in this package's
#: store (encounter_synopses), and an evidence row citing one is an
#: ordinary evidence row whose lineage resolves through the record
#: to the conversation it summarizes (governing §5.2).
DERIVATIVE_REF_KINDS: tuple[str, ...] = (
    "synopsis",       # encounter synopsis record (governing §4)
)

#: Ref kinds whose records are Tier I — interpretations. A reading may
#: be *referenced* (a change can supersede one, a fitting can answer
#: one) but can never serve as the evidence for another reading.
INTERPRETATION_REF_KINDS: tuple[str, ...] = (
    "reading",        # a thread reading (this package)
)

#: Ref kinds whose records are Tier D — dramatizations.
DRAMATIZATION_REF_KINDS: tuple[str, ...] = (
    "story_artifact",  # pipeline provenance artifact: story / pack /
                       # quote card (local_ai/pipeline/, provenance)
    "scene_render",    # journal scene renderer output (retired in
                       # Phase 4 — kind retained so any old rows stay
                       # Tier D, inadmissible as evidence)
                       # (local_ai/journal/story.py)
)

REF_KIND_TIERS: dict[str, RefTier] = {
    **{kind: RefTier.EVIDENCE for kind in EVIDENCE_REF_KINDS},
    **{kind: RefTier.DERIVATIVE for kind in DERIVATIVE_REF_KINDS},
    **{kind: RefTier.INTERPRETATION for kind in INTERPRETATION_REF_KINDS},
    **{kind: RefTier.DRAMATIZATION for kind in DRAMATIZATION_REF_KINDS},
}

#: How a piece of evidence anchors, in the fellowship observations'
#: vocabulary (observations.py): the verbatim quote itself, or the
#: entity reference "<entity_type>:<entity_id>".
EVIDENCE_KINDS: tuple[str, ...] = ("quote", "entity_ref")


def tier_of(ref_kind: str) -> RefTier:
    """The tier a ref kind belongs to. Raises ValueError if unknown."""
    try:
        return REF_KIND_TIERS[ref_kind]
    except KeyError:
        raise ValueError(f"unknown narrative ref kind: {ref_kind!r}") from None


@dataclass(frozen=True)
class SourceRef:
    """A typed pointer to a record owned by another store.

    ``evidence_kind`` says how the referenced record anchors as
    evidence: ``"quote"`` when the record carries the user's verbatim
    words, ``"entity_ref"`` when it is referenced as an entity. It is
    validated but never reinterpreted by this package — the owning
    store's discipline is what makes a quote verbatim.

    ``restrictions`` is the material restriction state the ATTACHING
    caller attests for the referenced material (local_ai/policy/
    material_restrictions): the store records it on the evidence
    row, where derivations inherit it through this citation. None
    (the default) attests nothing — the row's standing state, if
    any, is untouched, and a fresh row records no state (NULL,
    which reads back as unknown provenance, never as unrestricted).
    """

    kind: str
    ref_id: str
    evidence_kind: str = "entity_ref"
    restrictions: "RestrictionState | None" = None

    def __post_init__(self) -> None:
        tier_of(self.kind)  # raises for unknown kinds
        if self.evidence_kind not in EVIDENCE_KINDS:
            raise ValueError(f"unknown evidence_kind: {self.evidence_kind!r}")
        if not str(self.ref_id):
            raise ValueError("a source ref needs a non-empty ref_id")

    @property
    def tier(self) -> RefTier:
        return REF_KIND_TIERS[self.kind]

    def to_dict(self) -> dict:
        out: dict = {
            "kind": self.kind,
            "ref_id": self.ref_id,
            "evidence_kind": self.evidence_kind,
        }
        if self.restrictions is not None:
            out["restrictions"] = self.restrictions.to_envelope()
        return out

    @classmethod
    def from_dict(cls, data: dict) -> "SourceRef":
        restrictions = None
        if data.get("restrictions") is not None:
            from local_ai.policy.material_restrictions import RestrictionState

            restrictions = RestrictionState.from_envelope(data["restrictions"])
        return cls(
            kind=str(data["kind"]),
            ref_id=str(data["ref_id"]),
            evidence_kind=str(data.get("evidence_kind") or "entity_ref"),
            restrictions=restrictions,
        )


def require_evidence_tier(ref: SourceRef) -> SourceRef:
    """Return ``ref`` if it may serve as DIRECT evidence; refuse
    otherwise.

    This is the tier boundary made mechanical: Tier V, Tier I, and
    Tier D refs raise :class:`InadmissibleEvidenceError` here.
    Callers that require direct evidence — derivation's evidence
    items, and anything grounding a claim about what the visitor or
    a seat actually said — pass through this strict gate, so a
    derivative account can never be silently elevated to direct
    evidence by any path (governing §5.1, §5.4).
    """
    if ref.tier is not RefTier.EVIDENCE:
        raise InadmissibleEvidenceError(
            f"ref kind {ref.kind!r} is tier {ref.tier.value!r}; only "
            f"evidence-tier refs {list(EVIDENCE_REF_KINDS)} may be "
            "cited as direct evidence"
        )
    return ref


def require_admissible_evidence(ref: SourceRef) -> SourceRef:
    """Return ``ref`` if it is admissible as evidence at its grade.

    Graded admission (governing §5.1): Tier E refs are admitted as
    direct evidence and Tier V (derivative) refs are admitted AS
    DERIVATIVE — the grade is a property of the kind, resolved at
    read time wherever the citation surfaces, never upgraded by
    admission. Tier I and Tier D refs raise
    :class:`InadmissibleEvidenceError`: an interpretation cannot
    ground another interpretation, and a dramatization is
    inadmissible, under either gate.
    """
    if ref.tier not in (RefTier.EVIDENCE, RefTier.DERIVATIVE):
        raise InadmissibleEvidenceError(
            f"ref kind {ref.kind!r} is tier {ref.tier.value!r}; only "
            f"evidence-tier refs {list(EVIDENCE_REF_KINDS)} and "
            f"derivative-tier refs {list(DERIVATIVE_REF_KINDS)} are "
            "admissible as evidence"
        )
    return ref

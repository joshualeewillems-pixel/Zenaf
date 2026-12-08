"""Exploratory transformation-evaluation extension (wash-transformation 1.0 DRAFT).

Governing texts: ``zenaf-wash-transformation-contract-2026-12-07.md``
(wash-transformation 1.0, DRAFT) and
``representational-intelligence-comparison-protocol-2026-12-07.md``
(the comparison this package instruments).

FIREWALL (founder direction, 2026-12-07 21:12 PT): this package is the
EXPLORATORY transformation evaluation. It is physically and mechanically
separate from the frozen extraction evaluation in ``local_ai.eval.wash``
(wash-semantic 1.0 / wash-extraction 1.0, fixtures 1.1-draft, frozen under
PR #621): it imports nothing from that package, shares no fixture file, no
label, no threshold, and no criterion with it, and exploratory results can
never modify the confirmatory extraction evaluation. The transformation
fixture set below carries its own versions and its own freeze.

Like the harness it extends in spirit, this package never calls a model as
an evaluator: producers take injected model callables (the run wires real
ones; tests wire doubles), measures are deterministic computations over
run records plus frozen human judgments, and missing judgments score as
unjudged (None), never as fabricated values.

Layout:

- ``fixtures.py`` — the exploratory fixture set (loader + gold integrity).
- ``judgments.py`` — frozen-judgment scaffolding (load + apply; panel majority).
- ``producers.py`` — arm producers (arms 1-5), selection tests, coverage check.
- ``measures.py`` — deterministic measures T1-T7 + R over run records.
- ``gates.py`` — the protocol's three freeze-time gates, as checks.
- ``exhibit.py`` — the inspectable exhibit renderer (the full chain, readable).
"""

from __future__ import annotations

# The transformation spec is a DRAFT for founder ratification; every result
# produced under this package is tagged with the draft status so no manifest
# can silently present draft-governed output as ratified-governed.
TRANSFORMATION_SPEC_VERSION = "1.0"
TRANSFORMATION_SPEC_STATUS = "draft"
TRANSFORMATION_IMPL_VERSION = "wash-transformation-impl 0.1-exploratory"

# The exploratory fixture set's own freeze (2026-12-07, founder direction
# 21:12 PT). Distinct from the extraction set's 1.1-draft in
# local_ai.eval.wash; the two freezes are independent acts over disjoint
# files.
FIXTURE_SET_VERSION = "1.0-exploratory"
GOLD_LABEL_VERSION = "1.0-exploratory"

# Applicability verdicts (spec section 5.3) and claim standings (spec 6.1).
VERDICTS = ("applies", "applies_with_modification", "does_not_apply", "unresolved")
STANDINGS = ("evidence", "interpretation", "possibility", "standing")
CONFIDENCE_VALUES = ("high", "medium", "low")
CONFIDENCE_REASON_MISSING = "confidence_missing"
CONFIDENCE_REASON_WEAK = "support_uncertain"

# Failure codes: Nov contract 2.1.4 vocabulary + the transformation spec's
# two proposed extensions (section 9.2), recorded as draft-spec codes.
FAILURE_CODES = (
    "unreachable",
    "timeout",
    "invalid_output",
    "overloaded",
    "model_missing",
    "gate_refusal",
    "integrity_failure",
)

ARMS = (1, 2, 3, 4, 5)
ARM_EXPRESSIONS = {
    1: "original_context",
    2: "identity_washed",
    3: "structural_abstraction",
    4: "generalized_questions",
    5: "allegorical",
}

__all__ = [
    "TRANSFORMATION_SPEC_VERSION",
    "TRANSFORMATION_SPEC_STATUS",
    "TRANSFORMATION_IMPL_VERSION",
    "FIXTURE_SET_VERSION",
    "GOLD_LABEL_VERSION",
    "VERDICTS",
    "STANDINGS",
    "CONFIDENCE_VALUES",
    "CONFIDENCE_REASON_MISSING",
    "CONFIDENCE_REASON_WEAK",
    "FAILURE_CODES",
    "ARMS",
    "ARM_EXPRESSIONS",
]

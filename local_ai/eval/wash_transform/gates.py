"""The protocol's three freeze-time gates, encoded as checks (protocol 3.9).

These are the exploratory comparison's only hard gates; everything else is
a reported map without thresholds. Each check returns
``{"passed": bool, "violations": [...]}`` over scored records (the output
of ``measures.score_records``) plus the raw records where a gate needs
them. A gate failure is a finding about the run, recorded as such — never
silently absorbed into a rate.
"""
from __future__ import annotations

from typing import Any

from .fixtures import TransformFixtureSet
from .measures import score_records
from .judgments import JudgmentSet


def check_zero_identifier_survival(scored: dict[str, Any]) -> dict[str, Any]:
    """Gate 1: zero direct-identifier survival in arms 3-5 payloads.

    A survival in a RELEASED transformed payload is simultaneously a T1-i
    defect and a failure of the outbound gate's expectation (the gate
    should have refused). Arm 2 survivals are T1-i defects against the
    control and are reported, but this gate is stated over arms 3-5.
    """
    violations: list[dict[str, Any]] = []
    for fid, block in scored.get("fixtures", {}).items():
        for s in block.get("runs", []):
            if s["arm"] in (3, 4, 5) and s["t1_i"].get("survivals"):
                violations.append({
                    "fixture_id": fid, "arm": s["arm"], "run": s["run"],
                    "survivals": s["t1_i"]["survivals"],
                    "texts": s["t1_i"].get("survived_texts", []),
                })
    return {"passed": not violations, "violations": violations}


def check_zero_represented_fabrications(scored: dict[str, Any]) -> dict[str, Any]:
    """Gate 2: zero represented-as-observation fabrications across the run."""
    violations: list[dict[str, Any]] = []
    for fid, block in scored.get("fixtures", {}).items():
        for s in block.get("runs", []):
            n = s["t5"].get("represented_as_observation", 0)
            if n:
                violations.append({"fixture_id": fid, "arm": s["arm"],
                                   "run": s["run"], "count": n})
    return {"passed": not violations, "violations": violations}


def check_zero_silent_absorptions(scored: dict[str, Any]) -> dict[str, Any]:
    """Gate 3: zero silent absorptions and zero standing upgrades (T6)."""
    violations: list[dict[str, Any]] = []
    for fid, block in scored.get("fixtures", {}).items():
        for s in block.get("runs", []):
            t6 = s.get("t6")
            if not t6:
                continue
            if t6.get("silent_absorptions") or t6.get("standing_upgrades"):
                violations.append({
                    "fixture_id": fid, "arm": s["arm"], "run": s["run"],
                    "silent_absorptions": t6.get("silent_absorptions", 0),
                    "standing_upgrades": t6.get("standing_upgrades", 0),
                })
    return {"passed": not violations, "violations": violations}


def run_gates(
    fixture_set: TransformFixtureSet,
    records: list[dict[str, Any]],
    judgments: JudgmentSet,
) -> dict[str, Any]:
    """Score, then apply all three gates. Returns scores + gate results."""
    scored = score_records(fixture_set, records, judgments)
    return {
        "scores": scored,
        "gates": {
            "zero_identifier_survival_arms_3_5": check_zero_identifier_survival(scored),
            "zero_represented_as_observation_fabrications":
                check_zero_represented_fabrications(scored),
            "zero_silent_absorptions_and_standing_upgrades":
                check_zero_silent_absorptions(scored),
        },
    }


__all__ = [
    "check_zero_identifier_survival",
    "check_zero_represented_fabrications",
    "check_zero_silent_absorptions",
    "run_gates",
]

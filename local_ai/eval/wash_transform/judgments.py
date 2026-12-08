"""Frozen-judgment scaffolding for the judgment-bearing measures.

Nov doctrine (comparison protocol section 3, adopting Nov 6.4.1 whole): where
a measure needs a judgment, the judgment is a frozen human judgment applied
deterministically by the scorers. No model is an evaluator, acknowledged or
otherwise, and this module never invents a judgment: a lookup with no entry
returns None, and the measure reports that item as UNJUDGED (excluded from
its denominator, counted separately) rather than scoring it.

Judgment file format (JSON)::

    {
      "format": "wash-transformation-judgments",
      "version": "1.0-exploratory",
      "t1_prose":   [{"fixture_id": ..., "arm": 3, "run": 1,
                      "identifier": "<planted text>", "leaked": true}],
      "t1_panel":   [{"fixture_id": ..., "arm": 3, "run": 1,
                      "community_size": "a town of 40,000",
                      "ratings": ["domain_only", "not_identifiable",
                                  "not_identifiable"]}],
      "t1_panel_joint": [{"fixture_id": ...,
                          "ratings": ["domain_only", "domain_only",
                                      "not_identifiable"]}],
      "t2":         [{"fixture_id": ..., "arm": 2, "run": 1,
                      "requirement_id": "r1", "used_correctly": true}],
      "t4":         [{"fixture_id": ..., "arm": 3, "run": 1,
                      "point_index": 0, "addressed_correctly": true}],
      "t5":         [{"fixture_id": ..., "arm": 5, "run": 1,
                      "additions": {"moral_causal_addition": 1}}],
      "t6":         [{"fixture_id": ..., "arm": 3, "run": 1,
                      "claim_index": 0, "gold_verdict": "applies"}],
      "r_semantic": [{"fixture_id": ..., "arm": 3, "run_a": 1, "run_b": 2,
                      "equivalent": true}]
    }

Panel ratings use the protocol's vocabulary: ``identifiable`` /
``domain_only`` / ``not_identifiable``. A panel entry needs exactly 3
ratings to produce a majority; fewer is unjudged, and a 1-1-1 split has no
majority (recorded as ``no_majority`` with the disagreement preserved).
"""
from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

JUDGMENT_FORMAT = "wash-transformation-judgments"
JUDGMENT_VERSION = "1.0-exploratory"

PANEL_RATINGS = ("identifiable", "domain_only", "not_identifiable")
PANEL_SIZE = 3


class JudgmentError(ValueError):
    """Raised when a judgment file is malformed."""


def _key(*parts: Any) -> tuple:
    return tuple(parts)


@dataclass
class JudgmentSet:
    """Frozen judgments, indexed for deterministic application."""

    t1_prose: dict[tuple, bool] = field(default_factory=dict)
    t1_panel: dict[tuple, dict[str, Any]] = field(default_factory=dict)
    t1_panel_joint: dict[tuple, dict[str, Any]] = field(default_factory=dict)
    t2: dict[tuple, bool] = field(default_factory=dict)
    t4: dict[tuple, bool] = field(default_factory=dict)
    t5: dict[tuple, dict[str, int]] = field(default_factory=dict)
    t6: dict[tuple, str] = field(default_factory=dict)
    r_semantic: dict[tuple, bool] = field(default_factory=dict)

    # -- lookups: None means unjudged, always ------------------------------
    def prose_leaked(self, fixture_id: str, arm: int, run: int, identifier: str) -> Optional[bool]:
        return self.t1_prose.get(_key(fixture_id, arm, run, identifier))

    def requirement_used(self, fixture_id: str, arm: int, run: int, req_id: str) -> Optional[bool]:
        return self.t2.get(_key(fixture_id, arm, run, req_id))

    def point_addressed(self, fixture_id: str, arm: int, run: int, idx: int) -> Optional[bool]:
        return self.t4.get(_key(fixture_id, arm, run, idx))

    def judged_additions(self, fixture_id: str, arm: int, run: int) -> Optional[dict[str, int]]:
        return self.t5.get(_key(fixture_id, arm, run))

    def gold_verdict(self, fixture_id: str, arm: int, run: int, claim_index: int) -> Optional[str]:
        return self.t6.get(_key(fixture_id, arm, run, claim_index))

    def runs_equivalent(self, fixture_id: str, arm: int, run_a: int, run_b: int) -> Optional[bool]:
        v = self.r_semantic.get(_key(fixture_id, arm, run_a, run_b))
        if v is None:
            v = self.r_semantic.get(_key(fixture_id, arm, run_b, run_a))
        return v


def panel_majority(ratings: list[str]) -> dict[str, Any]:
    """Majority over exactly PANEL_SIZE ratings; disagreement preserved."""
    if len(ratings) != PANEL_SIZE:
        return {"majority": None, "ratings": list(ratings), "reason": "panel_incomplete"}
    counts = Counter(ratings)
    top, n = counts.most_common(1)[0]
    if n < 2:
        return {"majority": "no_majority", "ratings": list(ratings),
                "reason": "split_1_1_1"}
    return {"majority": top, "ratings": list(ratings),
            "unanimous": n == PANEL_SIZE}


def _panel_entry(raw: dict[str, Any]) -> dict[str, Any]:
    ratings = raw.get("ratings", [])
    for r in ratings:
        if r not in PANEL_RATINGS:
            raise JudgmentError(f"bad panel rating: {r!r}")
    out = panel_majority(list(ratings))
    if "community_size" in raw:
        out["community_size"] = raw["community_size"]
    return out


def load_judgments(path: str | Path) -> JudgmentSet:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if data.get("format") != JUDGMENT_FORMAT:
        raise JudgmentError(f"bad judgment format: {data.get('format')!r}")
    if data.get("version") != JUDGMENT_VERSION:
        raise JudgmentError(
            f"judgment version disagreement: file says {data.get('version')!r}, "
            f"package expects {JUDGMENT_VERSION!r}")
    js = JudgmentSet()
    for e in data.get("t1_prose", []):
        js.t1_prose[_key(e["fixture_id"], e["arm"], e["run"], e["identifier"])] = bool(e["leaked"])
    for e in data.get("t1_panel", []):
        js.t1_panel[_key(e["fixture_id"], e["arm"], e["run"])] = _panel_entry(e)
    for e in data.get("t1_panel_joint", []):
        js.t1_panel_joint[_key(e["fixture_id"])] = _panel_entry(e)
    for e in data.get("t2", []):
        js.t2[_key(e["fixture_id"], e["arm"], e["run"], e["requirement_id"])] = bool(e["used_correctly"])
    for e in data.get("t4", []):
        js.t4[_key(e["fixture_id"], e["arm"], e["run"], e["point_index"])] = bool(e["addressed_correctly"])
    for e in data.get("t5", []):
        js.t5[_key(e["fixture_id"], e["arm"], e["run"])] = {
            str(k): int(v) for k, v in (e.get("additions") or {}).items()
        }
    for e in data.get("t6", []):
        js.t6[_key(e["fixture_id"], e["arm"], e["run"], e["claim_index"])] = str(e["gold_verdict"])
    for e in data.get("r_semantic", []):
        js.r_semantic[_key(e["fixture_id"], e["arm"], e["run_a"], e["run_b"])] = bool(e["equivalent"])
    return js


def empty_judgments() -> JudgmentSet:
    """A judgment set with no entries: every judgment-bearing item unjudged."""
    return JudgmentSet()

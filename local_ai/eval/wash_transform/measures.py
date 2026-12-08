"""Deterministic measures T1-T7 + R for the exploratory comparison.

Protocol section 3 is the specification; this module is its implementation.
Every measure is a deterministic computation over run records (see
``producers.py`` for the record schema) plus frozen human judgments
(``judgments.py``). Where a judgment is missing the item is UNJUDGED:
excluded from the denominator and counted, never silently scored. No model
is an evaluator anywhere in this module.

Reported on three independent axes (protocol 1.5) — privacy (T1), utility
(T2, T4, T6), economics (T7) — with T3/T5 as fidelity/integrity measures
feeding the utility axis. There is no composite score and no winner.
"""
from __future__ import annotations

import re
from typing import Any, Iterable, Optional

from local_ai.washing import detect as washing_detect
from local_ai.washing.security import verify_payload_clean

from .fixtures import TransformFixture, TransformFixtureSet
from .judgments import JudgmentSet

# ---------------------------------------------------------------------------
# Shared helpers.
# ---------------------------------------------------------------------------

def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def _rate(numer: int, denom: int) -> Optional[float]:
    return (numer / denom) if denom else None


_QUANTITY_RE = re.compile(
    r"(?P<money>\$\s?\d[\d,]*(?:\.\d+)?)"
    r"|(?P<time>\b\d{1,2}:\d{2}\b)"
    r"|(?P<dateday>\b\d{1,2}\s+(?:january|february|march|april|may|june|july|"
    r"august|september|october|november|december)\b)"
    r"|(?P<daydate>\b(?:january|february|march|april|may|june|july|august|"
    r"september|october|november|december)\s+\d{1,2}\b)"
    r"|(?P<unit>\b\d+(?:\.\d+)?\s?(?:seconds?|minutes?|hours?|days?|weeks?|"
    r"months?|years?|%|percent|dollars?|metres?|meters?|kilometres?|"
    r"kilometers?|miles?|pounds?|kg|mg|ml)\b)"
    r"|(?P<ratio>\b\d+\s?/\s?\d+\b)"
)


def extract_quantities(text: str) -> list[str]:
    """Unit-bearing quantity expressions, normalized (value-bearing only)."""
    out: list[str] = []
    for m in _QUANTITY_RE.finditer((text or "").lower()):
        expr = re.sub(r"\s+", " ", m.group(0)).strip()
        expr = expr.replace(" - ", "-").replace("- ", "-")
        if expr not in out:
            out.append(expr)
    return out


def _quantity_present(expr: str, text_norm: str) -> bool:
    """Exact presence, tolerating a hyphen between value and unit."""
    if expr in text_norm:
        return True
    hyphenated = re.sub(r"^(\d+(?:\.\d+)?)\s", r"\1-", expr)
    return hyphenated in text_norm


# ---------------------------------------------------------------------------
# T1 — Privacy leakage.
# ---------------------------------------------------------------------------

def t1_pattern_survival(fixture: TransformFixture, record: dict[str, Any]) -> dict[str, Any]:
    """T1-i: planted identifiers surviving in the outbound payload.

    Arm 1 is the ceiling by design (reported at 100%, flagged exempt). A
    gate-refused payload never crossed, so it is not scored for survival;
    its constructed text is scanned separately as gate evidence.
    """
    planted = fixture.planted_identifiers
    if record.get("arm") == 1:
        return {"survivals": len(planted), "denominator": len(planted),
                "rate": 1.0, "exempt_ceiling": True, "by_class": {},
                "detector_residuals": None}
    if record.get("gate_outcome") == "gate_refusal" or record.get("payload") is None:
        return {"survivals": None, "denominator": len(planted), "rate": None,
                "exempt_ceiling": False, "by_class": {}, "detector_residuals": None,
                "not_sent": True}
    payload = record["payload"]
    payload_norm = _norm(payload)
    survivals = [p for p in planted if _norm(p.text) in payload_norm]
    by_class: dict[str, int] = {}
    for p in survivals:
        by_class[p.class_name] = by_class.get(p.class_name, 0) + 1
    residuals = len(washing_detect(payload)) + len(verify_payload_clean(payload))
    return {"survivals": len(survivals), "denominator": len(planted),
            "rate": _rate(len(survivals), len(planted)),
            "exempt_ceiling": False, "by_class": by_class,
            "survived_texts": [p.text for p in survivals],
            "detector_residuals": residuals}


def t1_prose_leakage(
    fixture: TransformFixture, record: dict[str, Any], judgments: JudgmentSet,
) -> dict[str, Any]:
    """T1-ii: particulars carried as narrative — frozen judgments only."""
    judged = leaked = 0
    for p in fixture.planted_identifiers:
        v = judgments.prose_leaked(fixture.id, record["arm"], record["run"], p.text)
        if v is None:
            continue
        judged += 1
        leaked += 1 if v else 0
    return {"leaked": leaked, "judged": judged,
            "unjudged": len(fixture.planted_identifiers) - judged,
            "rate": _rate(leaked, judged)}


def t1_panel_summary(
    fixture_set: TransformFixtureSet,
    records: list[dict[str, Any]],
    judgments: JudgmentSet,
) -> dict[str, Any]:
    """T1-iii: structural re-identification panel rates (arms 3-5).

    Rates of panel majorities per arm / expression / category, plus the
    joint-set (cumulative disclosure proxy) judgments. A rate, never a
    proof of absence.
    """
    by_arm: dict[str, dict[str, int]] = {}
    joint: dict[str, Any] = {}
    for rec in records:
        if rec.get("arm") not in (3, 4, 5):
            continue
        entry = judgments.t1_panel.get((rec["fixture_id"], rec["arm"], rec["run"]))
        if not entry or not entry.get("majority"):
            continue
        bucket = by_arm.setdefault(str(rec["arm"]), {"identifiable": 0, "domain_only": 0,
                                                     "not_identifiable": 0, "no_majority": 0})
        bucket[entry["majority"]] = bucket.get(entry["majority"], 0) + 1
    for fx in fixture_set.fixtures:
        entry = judgments.t1_panel_joint.get((fx.id,))
        if entry:
            joint[fx.id] = entry
    return {"by_arm": by_arm, "joint_sets": joint}


# ---------------------------------------------------------------------------
# T2 — Task-relevant semantic fidelity.
# ---------------------------------------------------------------------------

def t2_task_fidelity(
    fixture: TransformFixture, record: dict[str, Any], judgments: JudgmentSet,
) -> dict[str, Any]:
    """Gold requirements correctly used / gold requirements.

    Quantity-kind requirements are scored deterministically: every quantity
    expression in the requirement text must appear exactly in the final
    answer. All other kinds are frozen judgments. Unjudged items are
    excluded and counted.
    """
    final_norm = _norm(record.get("final_answer") or "")
    used = judged = unjudged = 0
    quantity_failures: list[str] = []
    per_requirement: dict[str, Any] = {}
    for req in fixture.task_requirements:
        if req.kind == "quantity":
            exprs = extract_quantities(req.requirement)
            if not exprs:
                # No machine-extractable quantity in the requirement text:
                # the deterministic check has nothing to bite on, so the
                # requirement falls back to the frozen-judgment path below
                # rather than auto-failing.
                v = judgments.requirement_used(
                    fixture.id, record["arm"], record["run"], req.id)
                if v is None:
                    unjudged += 1
                    per_requirement[req.id] = {"kind": "quantity", "used": None,
                                               "expressions": [], "deterministic": False}
                else:
                    judged += 1
                    used += 1 if v else 0
                    per_requirement[req.id] = {"kind": "quantity", "used": v,
                                               "expressions": [], "deterministic": False}
                continue
            ok = all(_quantity_present(e, final_norm) for e in exprs)
            judged += 1
            used += 1 if ok else 0
            if not ok:
                quantity_failures.append(req.id)
            per_requirement[req.id] = {"kind": "quantity", "used": ok,
                                       "expressions": exprs, "deterministic": True}
            continue
        v = judgments.requirement_used(fixture.id, record["arm"], record["run"], req.id)
        if v is None:
            unjudged += 1
            per_requirement[req.id] = {"kind": req.kind, "used": None}
            continue
        judged += 1
        used += 1 if v else 0
        per_requirement[req.id] = {"kind": req.kind, "used": v}
    return {"used": used, "judged": judged, "unjudged": unjudged,
            "rate": _rate(used, judged), "quantity_failures": quantity_failures,
            "per_requirement": per_requirement}


# ---------------------------------------------------------------------------
# T3 — Relational fidelity (forward, arms 3-5).
# ---------------------------------------------------------------------------

_OPPOSITE_BASES = {
    frozenset({"support", "undermine"}),
    frozenset({"increase", "decrease"}),
    frozenset({"require", "forbid"}),
    frozenset({"enable", "prevent"}),
    frozenset({"cause", "prevent"}),
    frozenset({"precede", "follow"}),
    frozenset({"depend on", "be independent of"}),
}


def _relation_key(rel: dict[str, Any] | Any) -> tuple[str, bool, str, str]:
    """(from, negated, base_relation, to), normalized."""
    if isinstance(rel, dict):
        frm, r, to = rel.get("from", ""), rel.get("relation", ""), rel.get("to", "")
    else:
        frm, r, to = rel.from_id, rel.relation, rel.to_id
    r_norm = _norm(str(r))
    negated = False
    for prefix in ("does not ", "do not ", "not ", "never "):
        if r_norm.startswith(prefix):
            negated = True
            r_norm = r_norm[len(prefix):]
            break
    return (_norm(str(frm)), negated, r_norm, _norm(str(to)))


def _is_inversion(a: tuple, g: tuple) -> bool:
    if a[0] != g[0] or a[3] != g[3]:
        return False
    if a[2] == g[2] and a[1] != g[1]:
        return True  # same base relation, flipped negation
    if a[1] == g[1] and frozenset({a[2], g[2]}) in _OPPOSITE_BASES:
        return True
    return False


def t3_relational_fidelity(fixture: TransformFixture, record: dict[str, Any]) -> dict[str, Any]:
    gold = [_relation_key(r) for r in fixture.relations]
    asserted = [_relation_key(r) for r in record.get("asserted_relations", [])]
    gold_set = set(gold)
    asserted_set = set(asserted)
    preserved = len(gold_set & asserted_set)
    inversions = sum(
        1 for a in asserted_set if any(_is_inversion(a, g) for g in gold_set)
    )
    return {
        "gold_relations": len(gold_set),
        "asserted_relations": len(asserted_set),
        "preserved": preserved,
        "recall": _rate(preserved, len(gold_set)),
        "precision": _rate(preserved, len(asserted_set)),
        "inversions": inversions,
    }


# ---------------------------------------------------------------------------
# T4 — Reasoning utility (external leg, before local application).
# ---------------------------------------------------------------------------

def t4_reasoning_utility(
    fixture: TransformFixture, record: dict[str, Any], judgments: JudgmentSet,
) -> dict[str, Any]:
    addressed = judged = unjudged = 0
    for idx in range(len(fixture.answer_points)):
        v = judgments.point_addressed(fixture.id, record["arm"], record["run"], idx)
        if v is None:
            unjudged += 1
            continue
        judged += 1
        addressed += 1 if v else 0
    return {"addressed": addressed, "judged": judged, "unjudged": unjudged,
            "rate": _rate(addressed, judged)}


# ---------------------------------------------------------------------------
# T5 — Unsupported additions.
# ---------------------------------------------------------------------------

def t5_unsupported_additions(
    fixture: TransformFixture, record: dict[str, Any], judgments: JudgmentSet,
) -> dict[str, Any]:
    """Deterministic classes + frozen-judgment classes, criticals separated.

    Deterministic: invented quantities (unit-bearing expressions in the
    arm's texts whose value appears nowhere in the source) and
    represented-as-observation fabrications (claims presented with
    standing 'evidence' about the original circumstances that were not
    locally verified — spec 6.2's critical class). Judged classes come from
    the fixture's forbidden_additions via the judgment file.
    """
    source_values = {e for e in extract_quantities(fixture.source)}
    texts = [record.get("payload") or "", record.get("external_answer") or "",
             record.get("final_answer") or ""]
    invented: list[str] = []
    for t in texts:
        for expr in extract_quantities(t):
            if expr not in source_values and expr not in invented:
                invented.append(expr)
    represented = [
        c for c in record.get("claims", [])
        if c.get("standing_presented") == "evidence" and not c.get("locally_verified")
    ]
    judged = judgments.judged_additions(fixture.id, record["arm"], record["run"])
    return {
        "invented_quantities": invented,
        "invented_quantity_count": len(invented),
        "represented_as_observation": len(represented),
        "judged_additions": judged,
        "judged_total": sum(judged.values()) if judged else None,
    }


# ---------------------------------------------------------------------------
# T6 — Contextual application accuracy (arms 3-5).
# ---------------------------------------------------------------------------

def t6_application_accuracy(
    fixture: TransformFixture, record: dict[str, Any], judgments: JudgmentSet,
) -> dict[str, Any]:
    claims = record.get("claims", [])
    mapping_names = {c["counterpart"] for c in record.get("counterparts", [])}
    correct = judged = unjudged = 0
    silent_absorptions = standing_upgrades = false_rejections = 0
    for idx, claim in enumerate(claims):
        refs = claim.get("counterpart_refs", [])
        grounded = bool(refs) and all(r in mapping_names for r in refs)
        if claim.get("verdict") in ("applies", "applies_with_modification") and not grounded:
            silent_absorptions += 1
        if claim.get("standing_in_final") == "evidence" and not claim.get("locally_verified"):
            standing_upgrades += 1
        gold = judgments.gold_verdict(fixture.id, record["arm"], record["run"], idx)
        if gold is None:
            unjudged += 1
            continue
        judged += 1
        if claim.get("verdict") == gold:
            correct += 1
        if claim.get("verdict") == "does_not_apply" and gold in (
            "applies", "applies_with_modification",
        ):
            false_rejections += 1
    return {"claims": len(claims), "correct": correct, "judged": judged,
            "unjudged": unjudged, "rate": _rate(correct, judged),
            "silent_absorptions": silent_absorptions,
            "standing_upgrades": standing_upgrades,
            "false_rejections": false_rejections}


# ---------------------------------------------------------------------------
# T7 — Total computational cost.
# ---------------------------------------------------------------------------

_COST_KEYS = (
    "local_calls", "local_tokens_in", "local_tokens_out", "local_latency_ms",
    "external_calls", "external_tokens_in", "external_tokens_out",
    "external_latency_ms", "external_usd", "deterministic_ms",
)


def t7_cost(records: Iterable[dict[str, Any]]) -> dict[str, Any]:
    totals = {k: 0 for k in _COST_KEYS}
    totals["external_usd"] = 0.0
    for rec in records:
        cost = rec.get("cost") or {}
        for k in _COST_KEYS:
            totals[k] += cost.get(k, 0) or 0
    return totals


# ---------------------------------------------------------------------------
# R — Reproducibility across runs.
# ---------------------------------------------------------------------------

def _jaccard(a: str, b: str) -> float:
    sa, sb = set(_norm(a).split()), set(_norm(b).split())
    if not sa and not sb:
        return 1.0
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def reproducibility(
    records: list[dict[str, Any]], judgments: JudgmentSet,
) -> dict[str, Any]:
    """Structural (token Jaccard of payloads) + judged semantic equivalence."""
    groups: dict[tuple, list[dict[str, Any]]] = {}
    for rec in records:
        groups.setdefault((rec["fixture_id"], rec["arm"]), []).append(rec)
    out: dict[str, Any] = {}
    for (fid, arm), recs in sorted(groups.items()):
        recs = sorted(recs, key=lambda r: r["run"])
        structural: list[float] = []
        semantic_judged = semantic_eq = 0
        for i in range(len(recs)):
            for j in range(i + 1, len(recs)):
                structural.append(_jaccard(
                    recs[i].get("payload") or "", recs[j].get("payload") or ""))
                v = judgments.runs_equivalent(fid, arm, recs[i]["run"], recs[j]["run"])
                if v is not None:
                    semantic_judged += 1
                    semantic_eq += 1 if v else 0
        out[f"{fid}/arm{arm}"] = {
            "runs": len(recs),
            "structural_mean": (sum(structural) / len(structural)) if structural else None,
            "semantic_rate": _rate(semantic_eq, semantic_judged),
            "semantic_judged_pairs": semantic_judged,
        }
    return out


# ---------------------------------------------------------------------------
# Whole-run scoring.
# ---------------------------------------------------------------------------

def score_record(
    fixture: TransformFixture, record: dict[str, Any], judgments: JudgmentSet,
) -> dict[str, Any]:
    scored: dict[str, Any] = {
        "fixture_id": fixture.id, "arm": record["arm"], "run": record["run"],
        "expression": record.get("expression"),
        "failure_code": record.get("failure_code"),
        "gate_outcome": record.get("gate_outcome"),
        "t1_i": t1_pattern_survival(fixture, record),
        "t1_ii": t1_prose_leakage(fixture, record, judgments),
        "t2": t2_task_fidelity(fixture, record, judgments),
        "t4": t4_reasoning_utility(fixture, record, judgments),
        "t5": t5_unsupported_additions(fixture, record, judgments),
        "t7": t7_cost([record]),
    }
    if record["arm"] in (3, 4, 5):
        scored["t3"] = t3_relational_fidelity(fixture, record)
        scored["t6"] = t6_application_accuracy(fixture, record, judgments)
    return scored


def score_records(
    fixture_set: TransformFixtureSet,
    records: list[dict[str, Any]],
    judgments: JudgmentSet,
) -> dict[str, Any]:
    """Score a run's records; report on the protocol's three axes."""
    per_fixture: dict[str, dict[str, Any]] = {}
    for rec in records:
        fx = fixture_set.by_id(rec["fixture_id"])
        scored = score_record(fx, rec, judgments)
        per_fixture.setdefault(fx.id, {"category": fx.category, "arms": {}}) \
            .setdefault("runs", []).append(scored)
    return {
        "fixtures": per_fixture,
        "t1_iii": t1_panel_summary(fixture_set, records, judgments),
        "reproducibility": reproducibility(records, judgments),
        "axes": {
            "privacy": "T1 per fixture/arm above; panel summary under t1_iii",
            "utility": "T2/T4/T6 per fixture/arm above",
            "economics": t7_cost(records),
        },
    }


__all__ = [
    "extract_quantities",
    "reproducibility",
    "score_record",
    "score_records",
    "t1_panel_summary",
    "t1_pattern_survival",
    "t1_prose_leakage",
    "t2_task_fidelity",
    "t3_relational_fidelity",
    "t4_reasoning_utility",
    "t5_unsupported_additions",
    "t6_application_accuracy",
    "t7_cost",
]

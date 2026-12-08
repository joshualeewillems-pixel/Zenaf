"""The inspectable exhibit: the full transformation chain, readable.

The founder examines the actual intellectual transformations alongside the
quantitative measures (direction 2026-12-07 21:12 PT). For each fixture the
exhibit renders, per arm: the outbound payload, the gate outcome, the
external reasoning, the local contextual application with its per-claim
verdicts, and the final locally stated answer — the whole chain
original -> washed -> abstract -> allegorical -> external reasoning ->
contextual application, in one document, from run records alone.
"""
from __future__ import annotations

from typing import Any, Iterable, Optional

from .fixtures import TransformFixture, TransformFixtureSet

_ARM_TITLES = {
    1: "Arm 1 — Reference (original context)",
    2: "Arm 2 — Identity-washed control",
    3: "Arm 3 — Structural abstraction",
    4: "Arm 4 — Generalized questions",
    5: "Arm 5 — Allegorical expression",
}


def _cost_line(cost: dict[str, Any]) -> str:
    return (
        f"local {cost.get('local_calls', 0)} calls / "
        f"{cost.get('local_tokens_in', 0)}+{cost.get('local_tokens_out', 0)} tok · "
        f"external {cost.get('external_calls', 0)} calls / "
        f"{cost.get('external_tokens_in', 0)}+{cost.get('external_tokens_out', 0)} tok · "
        f"deterministic {cost.get('deterministic_ms', 0)} ms"
    )


def render_fixture_exhibit(
    fixture: TransformFixture, records: Iterable[dict[str, Any]],
) -> str:
    recs = sorted(
        (r for r in records if r["fixture_id"] == fixture.id),
        key=lambda r: (r["arm"], r["run"]),
    )
    lines: list[str] = [
        f"## {fixture.id} — {fixture.title}",
        "",
        f"**Category:** {fixture.category} · **Task kind:** {fixture.task_kind} · "
        f"**Arm-3 form:** {fixture.arm3_form} · **Arm-5 domain:** {fixture.arm5_domain}",
        "",
        "### Original synthetic material",
        "",
        fixture.source,
        "",
        f"**Task:** {fixture.task}",
        "",
        f"**Reference answer (gold):** {fixture.reference_summary}",
        "",
    ]
    for rec in recs:
        title = _ARM_TITLES[rec["arm"]]
        expr = rec.get("expression_domain") or rec.get("expression_form") or rec.get("expression")
        lines += [
            f"### {title} — run {rec['run']} ({expr}, role: {rec.get('candidate_role')})",
            "",
        ]
        sel = rec.get("selection") or {}
        if sel:
            lines.append(
                f"**Selection:** eligible={sel.get('eligible')} "
                f"tests_failed={sel.get('tests_failed')} — "
                f"{'; '.join(sel.get('notes', [])) or 'no notes'}"
            )
            lines.append("")
        if rec.get("failure_code"):
            lines.append(f"**Outcome:** failure — `{rec['failure_code']}`")
            lines.append("")
        lines.append("**Payload sent:**")
        lines.append("")
        lines.append(rec.get("payload") or "_(none — refused or failed before send)_")
        lines.append("")
        lines.append(
            f"**Gate:** {rec.get('gate_outcome')}"
            + (f" — reasons: {', '.join(rec.get('gate_reasons', []))}" if rec.get("gate_reasons") else "")
        )
        if rec.get("counterparts"):
            lines.append("")
            lines.append("**Counterpart mapping (local record):**")
            for c in rec["counterparts"]:
                lines.append(f"- {c['source_role']} -> {c['counterpart']}")
        if rec.get("constructed_elements"):
            lines.append("")
            lines.append(
                "**Declared constructed elements:** "
                + "; ".join(rec["constructed_elements"])
            )
        if rec.get("external_answer"):
            lines += ["", "**External reasoning:**", "", rec["external_answer"]]
        if rec.get("unmapped_candidates"):
            lines.append("")
            lines.append(
                "**Coverage — unmapped candidates in the reply:** "
                + "; ".join(rec["unmapped_candidates"])
            )
        if rec.get("claims"):
            lines += ["", "**Contextual application (local verdicts):**", ""]
            for claim in rec["claims"]:
                lines.append(
                    f"- [{claim.get('verdict')}] ({claim.get('standing_presented')}"
                    f"{', verified' if claim.get('locally_verified') else ''}) "
                    f"{claim.get('text')}"
                )
        if rec.get("rebind"):
            rb = rec["rebind"]
            lines.append("")
            lines.append(
                f"**Rebind:** integrity_ok={rb['integrity_ok']} "
                f"unresolved={rb['unresolved']} invalid={rb['invalid']}"
            )
        if rec.get("final_answer"):
            lines += ["", "**Final locally stated answer:**", "", rec["final_answer"]]
        lines += ["", f"_Cost: {_cost_line(rec.get('cost') or {})}_", ""]
    return "\n".join(lines)


def render_exhibit(
    fixture_set: TransformFixtureSet,
    records: list[dict[str, Any]],
    *,
    title: Optional[str] = None,
) -> str:
    head = [
        f"# {title or 'Exploratory transformation comparison — inspectable exhibit'}",
        "",
        "Every chain below is synthetic material only. Scores live in the "
        "run report; this exhibit exists so the transformations themselves "
        "can be read, not just measured.",
        "",
    ]
    body = [
        render_fixture_exhibit(fx, records) for fx in fixture_set.fixtures
    ]
    return "\n".join(head + body)


__all__ = ["render_exhibit", "render_fixture_exhibit"]

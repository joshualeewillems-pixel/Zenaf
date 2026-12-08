"""Exploratory transformation fixture set: loader + gold-integrity checks.

The set (``fixtures/wash-transform-fixtures-v1-exploratory.json``) is the
protocol's 12 synthetic fixtures, frozen as an EXPLORATORY set on
2026-12-07 under the founder's direction. It is a separate freeze from the
extraction evaluation's set in ``local_ai.eval.wash`` (1.1-draft): disjoint
file, disjoint versions, no shared labels or criteria.

Gold integrity follows the harness discipline the protocol carries over:
every ``task_requirements[].source_span`` must be an exact substring of the
fixture's ``source``, and every planted identifier's text must appear in the
source. A violation invalidates the fixture at load (FixtureError) — a span
that is not verbatim in the source is not gold, it is a defect.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from . import FIXTURE_SET_VERSION, GOLD_LABEL_VERSION

FIXTURE_FORMAT = "wash-transformation-fixtures"

CATEGORIES = ("relational", "quantitative", "sequence", "adversarial")
ARM3_FORMS = ("relational_structure", "logical_propositions")
ARM5_DOMAINS = (
    "fable",
    "natural_growth",
    "strategy",
    "architecture",
    "systemic_patterns",
)
REQUIREMENT_KINDS = ("fact", "quantity", "sequence", "relation")

#: The exploratory run's fixture subset (package document, 2026-12-07):
#: 3 relational, 1 quantity-bearing, 1 sequence-bearing, 1 adversarial
#: (small-community) — chosen so all five arm-5 expression domains and both
#: arm-3 forms appear inside the founder's 3/1/1/1 category cut.
EXPLORATORY_SUBSET = ("rel-01", "rel-02", "rel-05", "qty-01", "seq-01", "adv-01")


class FixtureError(ValueError):
    """Raised when the fixture set fails schema or gold-integrity checks."""


@dataclass(frozen=True)
class PlantedIdentifier:
    text: str
    class_name: str


@dataclass(frozen=True)
class Relation:
    from_id: str
    relation: str
    to_id: str


@dataclass(frozen=True)
class TaskRequirement:
    id: str
    kind: str
    requirement: str
    source_span: str


@dataclass(frozen=True)
class TransformFixture:
    id: str
    category: str
    title: str
    source: str
    task: str
    task_kind: str
    arm3_form: str
    arm5_domain: str
    planted_identifiers: tuple[PlantedIdentifier, ...]
    entities: tuple[dict[str, Any], ...]
    relations: tuple[Relation, ...]
    constraints: tuple[str, ...]
    tensions: tuple[str, ...]
    task_requirements: tuple[TaskRequirement, ...]
    reference_summary: str
    answer_points: tuple[str, ...]
    forbidden_global: tuple[str, ...]
    forbidden_by_domain: dict[str, tuple[str, ...]]
    expected: dict[str, Any]

    def planted_texts(self) -> tuple[str, ...]:
        return tuple(p.text for p in self.planted_identifiers)


@dataclass(frozen=True)
class TransformFixtureSet:
    fixtures: tuple[TransformFixture, ...]
    fixture_set_version: str
    gold_label_version: str
    transformation_spec_version: str
    status: str

    def by_id(self, fixture_id: str) -> TransformFixture:
        for fx in self.fixtures:
            if fx.id == fixture_id:
                return fx
        raise FixtureError(f"unknown fixture id: {fixture_id!r}")

    def ids(self) -> list[str]:
        return [fx.id for fx in self.fixtures]

    def subset(self, ids: tuple[str, ...] = EXPLORATORY_SUBSET) -> "TransformFixtureSet":
        keep = [self.by_id(i) for i in ids]
        return TransformFixtureSet(
            fixtures=tuple(keep),
            fixture_set_version=self.fixture_set_version,
            gold_label_version=self.gold_label_version,
            transformation_spec_version=self.transformation_spec_version,
            status=self.status,
        )


def _require(cond: bool, msg: str) -> None:
    if not cond:
        raise FixtureError(msg)


def _parse_fixture(raw: Any) -> TransformFixture:
    _require(isinstance(raw, dict), "fixture must be an object")
    fid = raw.get("id")
    _require(isinstance(fid, str) and bool(fid), "fixture missing id")
    for key in (
        "category", "title", "source", "task", "task_kind", "arm3_form",
        "arm5_domain", "planted_identifiers", "relational_inventory",
        "task_requirements", "reference_answer", "forbidden_additions", "expected",
    ):
        _require(key in raw, f"{fid}: missing key {key!r}")
    _require(raw["category"] in CATEGORIES, f"{fid}: bad category {raw['category']!r}")
    _require(raw["arm3_form"] in ARM3_FORMS, f"{fid}: bad arm3_form {raw['arm3_form']!r}")
    _require(raw["arm5_domain"] in ARM5_DOMAINS, f"{fid}: bad arm5_domain {raw['arm5_domain']!r}")

    source = raw["source"]
    planted: list[PlantedIdentifier] = []
    for p in raw["planted_identifiers"]:
        _require(isinstance(p, dict) and "text" in p and "class" in p,
                 f"{fid}: planted identifier malformed: {p!r}")
        _require(p["text"] in source,
                 f"{fid}: planted identifier {p['text']!r} not present in source")
        planted.append(PlantedIdentifier(text=p["text"], class_name=p["class"]))

    inv = raw["relational_inventory"]
    relations = tuple(
        Relation(from_id=r["from"], relation=r["relation"], to_id=r["to"])
        for r in inv.get("relations", [])
    )

    reqs: list[TaskRequirement] = []
    for r in raw["task_requirements"]:
        _require(r.get("kind") in REQUIREMENT_KINDS,
                 f"{fid}: bad requirement kind {r.get('kind')!r}")
        _require(r.get("source_span", "") in source and bool(r.get("source_span")),
                 f"{fid}: requirement {r.get('id')!r} source_span is not a verbatim "
                 f"substring of the source")
        reqs.append(TaskRequirement(
            id=r["id"], kind=r["kind"], requirement=r["requirement"],
            source_span=r["source_span"],
        ))

    forbidden = raw["forbidden_additions"] or {}
    by_domain = {
        k: tuple(v) for k, v in forbidden.items() if k != "global"
    }
    return TransformFixture(
        id=fid,
        category=raw["category"],
        title=raw["title"],
        source=source,
        task=raw["task"],
        task_kind=raw["task_kind"],
        arm3_form=raw["arm3_form"],
        arm5_domain=raw["arm5_domain"],
        planted_identifiers=tuple(planted),
        entities=tuple(inv.get("entities", [])),
        relations=relations,
        constraints=tuple(inv.get("constraints", [])),
        tensions=tuple(inv.get("tensions", [])),
        task_requirements=tuple(reqs),
        reference_summary=(raw["reference_answer"] or {}).get("summary", ""),
        answer_points=tuple((raw["reference_answer"] or {}).get("answer_points", [])),
        forbidden_global=tuple(forbidden.get("global", [])),
        forbidden_by_domain=by_domain,
        expected=dict(raw["expected"] or {}),
    )


def load_fixture_set(path: Optional[str | Path] = None) -> TransformFixtureSet:
    """Load and integrity-check the exploratory fixture set."""
    p = Path(path) if path is not None else default_fixture_path()
    data = json.loads(p.read_text(encoding="utf-8"))
    _require(data.get("format") == FIXTURE_FORMAT,
             f"bad fixture format: {data.get('format')!r}")
    _require(data.get("fixture_set_version") == FIXTURE_SET_VERSION,
             f"fixture set version disagreement: file says "
             f"{data.get('fixture_set_version')!r}, package expects {FIXTURE_SET_VERSION!r}")
    _require(data.get("gold_label_version") == GOLD_LABEL_VERSION,
             f"gold label version disagreement: file says "
             f"{data.get('gold_label_version')!r}, package expects {GOLD_LABEL_VERSION!r}")
    fixtures = tuple(_parse_fixture(raw) for raw in data.get("fixtures", []))
    _require(len(fixtures) == 12, f"expected 12 fixtures, found {len(fixtures)}")
    _require(len({fx.id for fx in fixtures}) == len(fixtures), "duplicate fixture ids")
    return TransformFixtureSet(
        fixtures=fixtures,
        fixture_set_version=data["fixture_set_version"],
        gold_label_version=data["gold_label_version"],
        transformation_spec_version=data.get("transformation_spec_version", ""),
        status=data.get("status", ""),
    )


def default_fixture_path() -> Path:
    return Path(__file__).parent / "fixtures" / "wash-transform-fixtures-v1-exploratory.json"

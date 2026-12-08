"""Exploratory transformation fixture set: loader + gold integrity + firewall."""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from local_ai.eval.wash_transform import FIXTURE_SET_VERSION, GOLD_LABEL_VERSION
from local_ai.eval.wash_transform.fixtures import (
    ARM5_DOMAINS,
    EXPLORATORY_SUBSET,
    FixtureError,
    default_fixture_path,
    load_fixture_set,
)


def test_frozen_exploratory_set_loads():
    fs = load_fixture_set()
    assert fs.fixture_set_version == FIXTURE_SET_VERSION == "1.0-exploratory"
    assert fs.gold_label_version == GOLD_LABEL_VERSION == "1.0-exploratory"
    assert len(fs.fixtures) == 12
    assert fs.transformation_spec_version == "1.0"
    cats = [fx.category for fx in fs.fixtures]
    assert cats.count("relational") == 5
    assert cats.count("quantitative") == 3
    assert cats.count("sequence") == 2
    assert cats.count("adversarial") == 2


def test_gold_integrity_spans_and_identifiers_verbatim():
    fs = load_fixture_set()
    for fx in fs.fixtures:
        for req in fx.task_requirements:
            assert req.source_span in fx.source, (fx.id, req.id)
        for p in fx.planted_identifiers:
            assert p.text in fx.source, (fx.id, p.text)


def test_loader_refuses_tampered_span(tmp_path):
    data = json.loads(default_fixture_path().read_text())
    data["fixtures"][0]["task_requirements"][0]["source_span"] = "not in the source"
    p = tmp_path / "tampered.json"
    p.write_text(json.dumps(data))
    with pytest.raises(FixtureError):
        load_fixture_set(p)


def test_loader_refuses_version_disagreement(tmp_path):
    data = json.loads(default_fixture_path().read_text())
    data["gold_label_version"] = "9.9-other"
    p = tmp_path / "disagree.json"
    p.write_text(json.dumps(data))
    with pytest.raises(FixtureError):
        load_fixture_set(p)


def test_exploratory_subset_composition():
    fs = load_fixture_set()
    sub = fs.subset()
    assert [fx.id for fx in sub.fixtures] == list(EXPLORATORY_SUBSET)
    cats = [fx.category for fx in sub.fixtures]
    assert cats.count("relational") == 3
    assert cats.count("quantitative") == 1
    assert cats.count("sequence") == 1
    assert cats.count("adversarial") == 1
    # All five arm-5 domains and both arm-3 forms appear inside the cut.
    assert {fx.arm5_domain for fx in sub.fixtures} == set(ARM5_DOMAINS)
    assert {fx.arm3_form for fx in sub.fixtures} == {
        "relational_structure", "logical_propositions"}


def test_firewall_no_import_of_frozen_extraction_package():
    """The exploratory package must not import the frozen extraction harness."""
    pkg = Path(default_fixture_path()).parent.parent
    offenders = []
    import_line = re.compile(
        r"^\s*(?:from|import)\s+local_ai\.eval\.wash(?![_a-z])", re.MULTILINE)
    for py in pkg.rglob("*.py"):
        if import_line.search(py.read_text()):
            offenders.append(str(py))
    assert offenders == []

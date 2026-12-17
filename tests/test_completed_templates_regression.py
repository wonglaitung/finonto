from __future__ import annotations

from pathlib import Path

import pytest
from scripts.repair_spreadsheet_template import apply_repair, load_repair

from finonto.document import load_document
from finonto.ontology import load_ontology
from finonto.pipeline import analyze
from finonto.rules import load_rules
from finonto.spreading import coverage_preflight, fill_template, load_template_profile
from finonto.spreadsheet import validate_workbook

ROOT = Path(__file__).resolve().parents[1]
ONTOLOGY = ROOT / "ontology" / "credit_core.yaml"
RULES = ROOT / "rules" / "rules.yaml"
PROFILE = ROOT / "spreading" / "profiles" / "rating_spreading_template_v1.yaml"
REPAIR = ROOT / "spreading" / "template_repairs" / "rating_spreading_template_v2.yaml"
BLANK_TEMPLATE = ROOT / "fixtures" / "spreading" / "rating_spreading_template_v1_blank.xlsx"
RECONCILIATION = ROOT / "spreading/template_rules/rating_spreading_template_v1.reconciliation.yaml"
COMPLETE_FIXTURES = sorted((ROOT / "fixtures" / "real").glob("*_complete.txt"))


def test_has_completed_fixtures_for_regression() -> None:
    assert len(COMPLETE_FIXTURES) >= 6


@pytest.mark.parametrize("fixture", COMPLETE_FIXTURES, ids=lambda path: path.stem)
def test_completed_real_report_template_fills_to_zero_checks(fixture: Path, tmp_path: Path) -> None:
    repaired = tmp_path / "repaired.xlsx"
    apply_repair(BLANK_TEMPLATE, load_repair(REPAIR), repaired)

    ontology = load_ontology(ONTOLOGY)
    rules = load_rules(RULES)
    profile = load_template_profile(PROFILE)
    payload = analyze(load_document(str(fixture)), ontology, rules).to_dict()
    preflight = coverage_preflight(payload, profile)
    assert preflight["ok"], preflight

    output = tmp_path / "filled.xlsx"
    fill_template(payload, profile, repaired, output)
    validation = validate_workbook(
        output,
        auto_checks=True,
        template_path=repaired,
        parsed=payload,
        reconciliation=RECONCILIATION,
    )
    failed = [
        (check.sheet, check.cell, check.actual) for check in validation.checks if not check.passed
    ]
    assert not validation.formula_issues
    assert not validation.formula_diffs
    assert all(item.passed for item in validation.reconciliations)
    assert not validation.source_issues
    assert failed == []
    assert validation.ok

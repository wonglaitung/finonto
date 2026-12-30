from __future__ import annotations

import json
from pathlib import Path

import pytest
from scripts.repair_spreadsheet_template import apply_repair, load_repair

from finonto.periods import DEFAULT_PERIOD_SLOTS, parse_period_map, resolve_period
from finonto.spreading import (
    coverage_preflight,
    fill_template,
    load_template_profile,
)
from finonto.spreadsheet import validate_workbook

ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT / "spreading/profiles/rating_spreading_template_v1.yaml"
REPAIR = ROOT / "spreading/template_repairs/rating_spreading_template_v2.yaml"
RECON = ROOT / "spreading/template_rules/rating_spreading_template_v1.reconciliation.yaml"
BLANK = ROOT / "fixtures/spreading/rating_spreading_template_v1_blank.xlsx"
FIXTURE = ROOT / "fixtures/real/HLP_2025_Annual_Report_complete.txt"


def test_parse_period_map_defaults_and_explicit_binding() -> None:
    assert parse_period_map(None) == DEFAULT_PERIOD_SLOTS
    assert parse_period_map(["current=2026-12-31", "prior=2025-12-31"]) == {
        "current": "2026-12-31",
        "prior": "2025-12-31",
    }
    assert parse_period_map(["current=2026-12-31"]) == {
        "current": "2026-12-31",
        "prior": DEFAULT_PERIOD_SLOTS["prior"],
    }
    with pytest.raises(ValueError, match="非法 --period-map"):
        parse_period_map(["current=2026-12-31", "prior"])
    assert resolve_period("current", {"current": "2026-12-31"}) == "2026-12-31"
    assert resolve_period("2025-12-31", {"current": "2026-12-31"}) == "2025-12-31"


def _shift_periods(payload: dict, mapping: dict[str, str]) -> dict:
    text = json.dumps(payload, ensure_ascii=False)
    for old, new in mapping.items():
        text = text.replace(old, new)
    return json.loads(text)


def test_2026_period_binding_fills_and_reconciles(tmp_path: Path) -> None:
    from finonto.document import load_document
    from finonto.ontology import load_ontology
    from finonto.pipeline import analyze
    from finonto.rules import load_rules

    payload = analyze(
        load_document(FIXTURE),
        load_ontology(ROOT / "ontology/credit_core.yaml"),
        load_rules(ROOT / "rules/rules.yaml"),
    ).to_dict()
    shifted = _shift_periods(payload, {"2025-12-31": "2026-12-31", "2024-12-31": "2025-12-31"})
    period_map = {"current": "2026-12-31", "prior": "2025-12-31"}
    profile = load_template_profile(PROFILE)

    assert not coverage_preflight(shifted, profile)["ok"]
    assert coverage_preflight(shifted, profile, period_map)["ok"]

    repaired = tmp_path / "repaired.xlsx"
    apply_repair(BLANK, load_repair(REPAIR), repaired)
    filled = tmp_path / "filled.xlsx"
    fill_template(shifted, profile, repaired, filled, period_map)
    validation = validate_workbook(
        filled,
        auto_checks=True,
        template_path=repaired,
        parsed=shifted,
        reconciliation=RECON,
        period_map=period_map,
    )
    assert not validation.formula_issues
    assert not validation.formula_diffs
    assert not validation.source_issues
    assert all(item.passed for item in validation.reconciliations)
    assert all(check.passed for check in validation.checks)
    assert validation.ok

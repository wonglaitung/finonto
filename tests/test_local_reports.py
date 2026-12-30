from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from scripts.repair_spreadsheet_template import apply_repair, load_repair

from finonto.document import load_document
from finonto.ontology import load_ontology
from finonto.periods import resolve_profile_periods, resolve_reconciliation_periods
from finonto.pipeline import analyze
from finonto.rules import load_rules
from finonto.spreading import coverage_preflight, fill_template, load_template_profile
from finonto.spreadsheet import SpreadsheetBalanceError, require_balanced, validate_workbook

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "spreading/template_rules/local_reports.yaml"
BLANK = ROOT / "fixtures/spreading/rating_spreading_template_v1_blank.xlsx"
REPAIR = ROOT / "spreading/template_repairs/rating_spreading_template_v2.yaml"


def _specs() -> list[dict]:
    data = yaml.safe_load(SPEC.read_text(encoding="utf-8"))
    assert data["version"] == 1
    return list(data["reports"])


def test_local_report_spec_valid() -> None:
    specs = _specs()
    assert {item["id"] for item in specs} == {
        "guangdong_water_spread",
        "china_dongxiang_2026_spread",
        "jidong_haidebao_2025_spread",
    }


@pytest.mark.parametrize("spec", _specs(), ids=lambda item: item["id"])
def test_local_report_balances(spec: dict, tmp_path: Path) -> None:
    fixture = ROOT / spec["fixture"]
    if not fixture.exists():
        pytest.skip(f"本地報告夾具不存在（新 cloned 倉庫）: {fixture}")
    data = yaml.safe_load(SPEC.read_text(encoding="utf-8"))
    period_map = {"current": "2025-12-31", "prior": "2024-12-31", **spec.get("period_map", {})}
    profile = load_template_profile(ROOT / data["base_profile"])
    profile = resolve_profile_periods(profile, period_map)
    object.__setattr__(profile, "value_scale", float(spec["value_scale"]))
    recon = resolve_reconciliation_periods(
        yaml.safe_load((ROOT / data["base_reconciliation"]).read_text(encoding="utf-8")),
        period_map,
    )
    recon = {**recon, "value_scale": float(spec["value_scale"])}
    recon_path = tmp_path / "recon.yaml"
    recon_path.write_text(yaml.safe_dump(recon, allow_unicode=True), encoding="utf-8")

    payload = analyze(
        load_document(fixture),
        load_ontology(ROOT / "ontology/credit_core.yaml"),
        load_rules(ROOT / "rules/rules.yaml"),
    ).to_dict()
    preflight = coverage_preflight(payload, profile, period_map)
    assert preflight["ok"], preflight

    repaired = tmp_path / "repaired.xlsx"
    apply_repair(BLANK, load_repair(REPAIR), repaired)
    output = tmp_path / "filled.xlsx"
    fill_template(payload, profile, repaired, output, period_map)
    validation = validate_workbook(
        output,
        auto_checks=True,
        template_path=repaired,
        parsed=payload,
        reconciliation=recon_path,
        value_scale=float(spec["value_scale"]),
        period_map=period_map,
    )
    pending = spec.get("pending")
    if pending is None:
        require_balanced(validation)
        assert validation.ok
    else:
        assert pending["reason"]
        actual_check = {f"{c.sheet}!{c.cell}": c.actual for c in validation.checks if not c.passed}
        actual_recon = {
            item.id: item.actual for item in validation.reconciliations if not item.passed
        }
        assert not validation.formula_issues
        assert not validation.formula_diffs
        assert not validation.source_issues
        assert set(actual_check) == set(pending["expected_check_failures"]), actual_check
        assert set(actual_recon) == set(pending["expected_recon_failures"]), actual_recon
        for key, expected in pending["expected_check_failures"].items():
            assert abs(actual_check[key] - expected) <= 1e-6 * max(1.0, abs(expected))
        for key, expected in pending["expected_recon_failures"].items():
            assert abs(actual_recon[key] - expected) <= 1e-6 * max(1.0, abs(expected))


def test_require_balanced_rejects_unbalanced() -> None:
    from finonto.spreadsheet import CheckResult, ValidationResult

    result = ValidationResult(
        workbook="dummy.xlsx",
        checks=(CheckResult("BSinput", "D1", 0.0, 42.0, False, "expected 0, got 42"),),
        formula_issues=(),
        formula_diffs=(),
        formula_count=0,
        evaluated_formula_count=0,
    )
    with pytest.raises(SpreadsheetBalanceError, match="checking BSinput!D1"):
        require_balanced(result)

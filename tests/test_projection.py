from pathlib import Path

import pytest

from finonto.document import load_document
from finonto.ontology import load_ontology
from finonto.pipeline import analyze
from finonto.projection import ProjectionParams, project, project_scenarios, sensitivity
from finonto.rules import load_rules

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "fixtures" / "real" / "byd_2025.txt"
ONTOLOGY = load_ontology(ROOT / "ontology" / "credit_core.yaml")
RULES = load_rules(ROOT / "rules" / "rules.yaml")


def _report():
    return analyze(load_document(FIXTURE), ONTOLOGY, RULES)


def test_projection_uses_explicit_parameters():
    params = ProjectionParams(growth=0.1, capex_ratio=0.1, debt_repayment=1_000_000_000, years=3)
    rows = project(_report(), params)
    assert len(rows) == 3
    assert [row["year"] for row in rows] == [1, 2, 3]
    assert rows[0]["revenue"] == 884_361_453_800.0
    assert rows[0]["operating_cash_flow"] == 65_049_098_400.0
    assert rows[0]["capex"] == 88_436_145_380.0
    assert rows[0]["free_cash_flow"] == -23_387_046_980.0
    assert rows[0]["debt_repayment"] == 1_000_000_000
    assert rows == project(_report(), params)


def test_projection_with_working_capital_interest_and_revolver():
    params = ProjectionParams(
        growth=0.05,
        capex_ratio=0.1,
        debt_repayment=1_000_000_000,
        years=2,
        gross_margin=0.2,
        ar_days=30,
        inventory_days=45,
        ap_days=40,
        interest_rate=0.05,
        opening_debt=50_000_000_000,
        min_cash=100_000_000_000,
        revolver_capacity=50_000_000_000,
    )
    rows = project(_report(), params)
    assert len(rows) == 2
    first = rows[0]
    assert first["cost_of_sales"] > 0
    assert first["receivables"] > 0
    assert first["delta_working_capital"] is not None
    assert first["interest"] is not None
    assert first["closing_debt"] is not None
    assert first["cash_before_revolver"] is not None
    assert first["revolver_draw"] >= 0
    assert first["shortfall"] >= 0
    assert rows == project(_report(), params)


def test_scenarios_and_sensitivity_are_deterministic():
    base = ProjectionParams(growth=0.05, capex_ratio=0.1, debt_repayment=1_000_000_000)
    scenarios = {
        "base": base,
        "upside": ProjectionParams(growth=0.1, capex_ratio=0.08, debt_repayment=1_000_000_000),
    }
    result = project_scenarios(_report(), scenarios)
    assert list(result) == ["base", "upside"]
    assert all(len(rows) == 3 for rows in result.values())
    matrix = sensitivity(_report(), base, [0.03, 0.05], [0.08, 0.1])
    assert [row["growth"] for row in matrix] == [0.03, 0.03, 0.05, 0.05]
    assert matrix == sensitivity(_report(), base, [0.03, 0.05], [0.08, 0.1])


def test_working_capital_parameters_must_be_complete():
    with pytest.raises(ValueError, match="营运资本参数"):
        ProjectionParams(
            growth=0.05, capex_ratio=0.1, debt_repayment=0, gross_margin=0.2
        ).validate()


def test_projection_validates_parameters():
    with pytest.raises(ValueError):
        ProjectionParams(growth=-1, capex_ratio=0.1, debt_repayment=0).validate()
    with pytest.raises(ValueError):
        ProjectionParams(growth=0.1, capex_ratio=-0.1, debt_repayment=0).validate()
    with pytest.raises(ValueError):
        ProjectionParams(growth=0.1, capex_ratio=0.1, debt_repayment=-1).validate()
    with pytest.raises(ValueError):
        ProjectionParams(growth=0.1, capex_ratio=0.1, debt_repayment=0, years=0).validate()

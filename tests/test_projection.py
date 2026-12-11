from pathlib import Path

import pytest

from finonto.document import load_document
from finonto.ontology import load_ontology
from finonto.pipeline import analyze
from finonto.projection import ProjectionParams, project
from finonto.rules import load_soul

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "fixtures" / "real" / "byd_2025.txt"
ONTOLOGY = load_ontology(ROOT / "ontology" / "credit_core.yaml")
SOUL = load_soul(ROOT / "soul" / "soul.yaml")


def _report():
    return analyze(load_document(FIXTURE), ONTOLOGY, SOUL)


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


def test_projection_validates_parameters():
    with pytest.raises(ValueError):
        ProjectionParams(growth=-1, capex_ratio=0.1, debt_repayment=0).validate()
    with pytest.raises(ValueError):
        ProjectionParams(growth=0.1, capex_ratio=-0.1, debt_repayment=0).validate()
    with pytest.raises(ValueError):
        ProjectionParams(growth=0.1, capex_ratio=0.1, debt_repayment=-1).validate()
    with pytest.raises(ValueError):
        ProjectionParams(growth=0.1, capex_ratio=0.1, debt_repayment=0, years=0).validate()

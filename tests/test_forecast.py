from pathlib import Path

from finonto.document import load_document
from finonto.forecast import forecast_input
from finonto.ontology import load_ontology
from finonto.pipeline import analyze
from finonto.rules import load_rules

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "fixtures"
REAL = FIXTURES / "real"
ONTOLOGY = load_ontology(ROOT / "ontology" / "credit_core.yaml")
RULES = load_rules(ROOT / "rules" / "rules.yaml")


def _forecast(path):
    return forecast_input(analyze(load_document(path), ONTOLOGY, RULES))


def test_forecast_input_from_real_fixture():
    payload = _forecast(REAL / "byd_2025.txt")
    assert payload["period"] == "2025-12-31"
    assert payload["scope"] == "consolidated"
    assert payload["currency"] == "CNY"
    assert payload["operating_cash_flow"] == 59_135_544_000
    assert payload["capex"] == 156_807_853_000
    assert payload["free_cash_flow"] == -97_672_309_000
    assert payload["ending_cash"] == 68_395_197_000
    assert payload["debt_repaid"] == 69_220_472_000
    assert "S012" not in payload["findings"]


def test_forecast_input_all_missing_when_source_guard_drops_values():
    payload = _forecast(FIXTURES / "no_source.txt")
    assert payload["operating_cash_flow"] is None
    assert payload["free_cash_flow"] is None
    assert payload["period"] == ""


def test_forecast_input_preserves_parent_scope(tmp_path):
    fixture = tmp_path / "parent.txt"
    fixture.write_text(
        "\n".join(
            [
                "@market A_SHARE",
                "@unit 1",
                "@currency CNY",
                "@period 2025-12-31",
                "@scope parent",
                "@page 1",
                "营业收入 | 1,000",
                "经营活动产生的现金流量净额 | 200",
                "购建固定资产、无形资产和其他长期资产支付的现金 | 50",
                "期末现金及现金等价物余额 | 300",
            ]
        ),
        encoding="utf-8",
    )
    payload = _forecast(fixture)
    assert payload["scope"] == "parent"
    assert payload["revenue"] == 1_000
    assert payload["operating_cash_flow"] == 200
    assert payload["capex"] == 50
    assert payload["free_cash_flow"] == 150
    assert payload["ending_cash"] == 300

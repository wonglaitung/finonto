from pathlib import Path

from finonto.document import load_document
from finonto.forecast import forecast_input
from finonto.ontology import load_ontology
from finonto.pipeline import analyze
from finonto.projection import ProjectionParams, project
from finonto.reporting import render_forecast_report
from finonto.rules import load_rules

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "fixtures" / "real" / "byd_2025.txt"
ONTOLOGY = load_ontology(ROOT / "ontology" / "credit_core.yaml")
RULES = load_rules(ROOT / "rules" / "rules.yaml")


def test_render_forecast_report():
    report = analyze(load_document(FIXTURE), ONTOLOGY, RULES)
    base = forecast_input(report)
    params = ProjectionParams(growth=0.05, capex_ratio=0.1, debt_repayment=1_000_000_000)
    rows = project(report, params)
    text = render_forecast_report(
        source=str(FIXTURE),
        market=report.market,
        period=base["period"],
        currency=base["currency"],
        base=base,
        params=params,
        rows=rows,
        findings=report.findings,
        source_check={"ok": 22, "rows": 22, "passed": True},
    )
    assert "# 现金流预测报告" in text
    assert "原文校验：22/22 行通过 check-source" in text
    assert "## 3. 基准情景" in text
    assert "free_cash_flow" in text
    assert "S003" in text
    assert "## 7. 分析师复核清单" in text
    assert "原文核验" in text

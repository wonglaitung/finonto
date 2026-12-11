from pathlib import Path

from finonto.document import load_document
from finonto.evaluation import evaluate_all
from finonto.mapper import map_rows
from finonto.ontology import load_ontology
from finonto.rules import load_soul

ROOT = Path(__file__).resolve().parents[1]
REAL = ROOT / "fixtures" / "real"
ONTOLOGY = load_ontology(ROOT / "ontology" / "credit_core.yaml")
SOUL = load_soul(ROOT / "soul" / "soul.yaml")


def test_real_cases_pass_gate():
    report = evaluate_all(REAL, ONTOLOGY, SOUL)
    assert report["meta"]["sample_count"] == 46
    assert report["metrics"]["extraction_accuracy"] == 1.0
    assert report["metrics"]["traceability"] == 1.0
    assert report["metrics"]["trap_recall"] == 1.0
    assert report["gate"]["passed"] is True, report["gate"]["failures"]


def test_hkex_traditional_aliases_map():
    result = map_rows(load_document(REAL / "china_mobile_2025.txt"), ONTOLOGY)
    assert result.unmapped == []
    assert set(result.nodes) == {
        "inventories",
        "notes_and_accounts_receivable",
        "other_receivables",
        "cash_and_equivalents",
        "notes_and_accounts_payable",
        "lease_liabilities_current",
        "revenue",
        "net_profit_total",
        "operating_cash_flow",
        "capex",
    }

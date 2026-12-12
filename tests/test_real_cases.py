from pathlib import Path

import yaml

from finonto.document import load_document
from finonto.evaluation import evaluate_all
from finonto.mapper import map_rows
from finonto.ontology import load_ontology
from finonto.rules import load_rules

ROOT = Path(__file__).resolve().parents[1]
REAL = ROOT / "fixtures" / "real"
ONTOLOGY = load_ontology(ROOT / "ontology" / "credit_core.yaml")
RULES = load_rules(ROOT / "rules" / "rules.yaml")


def test_real_fixtures_have_committed_evidence():
    evidence_dir = REAL / "evidence"
    for fixture in REAL.glob("*.txt"):
        evidence = evidence_dir / f"{fixture.stem}_dump.txt"
        assert evidence.exists(), f"{fixture.name} has no committed evidence"
        assert evidence.stat().st_size > 0, f"{fixture.name} evidence is empty"


def test_real_goldens_are_not_vacuously_empty():
    for golden_path in REAL.glob("*.golden.yaml"):
        data = yaml.safe_load(golden_path.read_text(encoding="utf-8")) or {}
        expected = data.get("expected", [])
        assert expected, f"{golden_path.name} has no golden expectations"


def test_real_cases_pass_gate():
    report = evaluate_all(REAL, ONTOLOGY, RULES)
    assert report["meta"]["sample_count"] == 42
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

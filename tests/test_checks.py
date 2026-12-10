from pathlib import Path

from finonto.checks import run_checks
from finonto.document import load_document
from finonto.mapper import map_rows
from finonto.models import NodeValue
from finonto.ontology import load_ontology

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "fixtures"
ONTOLOGY = load_ontology(ROOT / "ontology" / "credit_core.yaml")


def _checks(name):
    doc = load_document(FIXTURES / name)
    mapped = map_rows(doc, ONTOLOGY)
    checks, derived = run_checks(mapped.nodes, ONTOLOGY)
    return {c.relation_id: c for c in checks}, derived


def test_standard_relations():
    checks, derived = _checks("standard_a.txt")
    assert checks["usable_cash"].status == "computed"
    assert checks["usable_cash"].value == 900_000_000
    assert checks["short_term_debt"].value == 450_000_000
    assert checks["cash_conversion"].value == 1.25
    assert checks["usable_cash_guard"].status == "matched"
    assert checks["profit_scope_guard"].status == "matched"
    assert derived["usable_cash@2024-12-31@consolidated@CNY"] == 900_000_000


def test_missing_lease_makes_debt_incomplete():
    checks, _ = _checks("cross_page_alias.txt")
    assert checks["short_term_debt"].status == "missing_node"
    assert checks["short_term_debt"].missing == ["lease_liabilities_current"]


def test_negative_usable_cash_discrepancy():
    checks, _ = _checks("negative_cash.txt")
    assert checks["usable_cash"].value == -50_000_000
    assert checks["usable_cash_guard"].status == "discrepancy"


def test_currency_isolated():
    nodes = {
        "cash_and_equivalents": [
            NodeValue(
                node_id="cash_and_equivalents",
                label="货币资金",
                value_base=100.0,
                raw_value=100.0,
                unit=1,
                currency="CNY",
                period="2024-12-31",
                scope="consolidated",
                page=1,
                quote="货币资金 | 100",
            )
        ],
        "restricted_cash": [
            NodeValue(
                node_id="restricted_cash",
                label="受限资金",
                value_base=10.0,
                raw_value=10.0,
                unit=1,
                currency="HKD",
                period="2024-12-31",
                scope="consolidated",
                page=1,
                quote="受限资金 | 10",
            )
        ],
    }
    checks, _ = run_checks(nodes, ONTOLOGY)
    usable = [c for c in checks if c.relation_id == "usable_cash"]
    assert {c.currency for c in usable} == {"CNY", "HKD"}
    assert all(c.status == "missing_node" for c in usable)

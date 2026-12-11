from pathlib import Path

from finonto.checks import run_checks
from finonto.models import NodeValue
from finonto.ontology import load_ontology

ROOT = Path(__file__).resolve().parents[1]
ONTOLOGY = load_ontology(ROOT / "ontology" / "credit_core.yaml")


def _value(node_id: str, value: float, currency: str = "CNY") -> NodeValue:
    return NodeValue(
        node_id=node_id,
        label=node_id,
        value_base=value,
        raw_value=value,
        unit=1,
        currency=currency,
        period="2025-12-31",
        scope="consolidated",
        page=1,
        quote=f"{node_id} | {value}",
    )


def _status(checks) -> dict[str, str]:
    return {check.relation_id: check.status for check in checks}


def test_bank_aliases_map_in_both_markets():
    a_share = ONTOLOGY.alias_index("A_SHARE")
    hkex = ONTOLOGY.alias_index("HKEX")
    assert a_share["客户存款"] == "deposits_from_customers"
    assert a_share["发放贷款和垫款"] == "loans_and_advances"
    assert hkex["客戶存款"] == "deposits_from_customers"
    assert hkex["證券投資"] == "financial_investments"
    assert hkex["後償負債"] == "subordinated_liabilities"
    assert a_share["Totalassets"] == "total_assets"
    assert a_share["Premiumincome"] == "premium_income"


def test_balance_sheet_identity_matched():
    nodes = {
        "total_assets": [_value("total_assets", 1000)],
        "total_liabilities": [_value("total_liabilities", 600)],
        "total_equity": [_value("total_equity", 400)],
    }
    checks, _ = run_checks(nodes, ONTOLOGY)
    assert _status(checks)["balance_sheet_identity"] == "matched"


def test_balance_sheet_identity_discrepancy():
    nodes = {
        "total_assets": [_value("total_assets", 1000)],
        "total_liabilities": [_value("total_liabilities", 600)],
        "total_equity": [_value("total_equity", 300)],
    }
    checks, _ = run_checks(nodes, ONTOLOGY)
    assert _status(checks)["balance_sheet_identity"] == "discrepancy"


def test_balance_sheet_identity_missing_dependency():
    checks, _ = run_checks({"total_assets": [_value("total_assets", 1000)]}, ONTOLOGY)
    assert _status(checks)["balance_sheet_identity"] == "missing_node"

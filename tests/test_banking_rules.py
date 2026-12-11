from pathlib import Path

from finonto.checks import run_checks
from finonto.models import CheckResult, NodeValue
from finonto.ontology import load_ontology
from finonto.rules import RuleContext, apply_rules, load_rules

ROOT = Path(__file__).resolve().parents[1]
ONTOLOGY = load_ontology(ROOT / "ontology" / "credit_core.yaml")
RULES = load_rules(ROOT / "rules" / "rules.yaml")


def _value(node_id: str, value: float) -> NodeValue:
    return NodeValue(
        node_id=node_id,
        label=node_id,
        value_base=value,
        raw_value=value,
        unit=1,
        currency="CNY",
        period="2025-12-31",
        scope="consolidated",
        page=1,
        quote=f"{node_id} | {value}",
    )


def _status(nodes: dict[str, list[NodeValue]], relation_id: str) -> str:
    checks, _ = run_checks(nodes, ONTOLOGY)
    return next(check.status for check in checks if check.relation_id == relation_id)


def _fired(rule_id: str, relation_id: str, status: str) -> bool:
    check = CheckResult(
        relation_id=relation_id,
        kind="constraint",
        status=status,
        period="2025-12-31",
        scope="consolidated",
        currency="CNY",
    )
    ctx = RuleContext(market="A_SHARE", nodes={}, checks=[check], text="", flags=set(), unmapped=[])
    return rule_id in {finding.rule_id for finding in apply_rules(RULES, ctx)}


def test_ldr_guard_boundary():
    equal = {
        "loans_and_advances": [_value("loans_and_advances", 120)],
        "deposits_from_customers": [_value("deposits_from_customers", 100)],
    }
    high = {
        "loans_and_advances": [_value("loans_and_advances", 121)],
        "deposits_from_customers": [_value("deposits_from_customers", 100)],
    }
    assert _status(equal, "ldr_guard") == "matched"
    assert _status(high, "ldr_guard") == "discrepancy"


def test_interest_spread_and_reserve_coverage_boundary():
    balanced = {
        "interest_income": [_value("interest_income", 100)],
        "interest_expense": [_value("interest_expense", 100)],
        "insurance_reserves": [_value("insurance_reserves", 10)],
        "premium_income": [_value("premium_income", 20)],
    }
    inverted = dict(balanced)
    inverted["interest_expense"] = [_value("interest_expense", 101)]
    inverted["insurance_reserves"] = [_value("insurance_reserves", 0)]
    assert _status(balanced, "interest_spread_guard") == "matched"
    assert _status(inverted, "interest_spread_guard") == "discrepancy"
    assert _status(balanced, "insurance_reserve_coverage") == "matched"
    assert _status(inverted, "insurance_reserve_coverage") == "discrepancy"


def test_new_rules_hit_only_on_discrepancy():
    cases = [
        ("S017", "balance_sheet_identity"),
        ("S018", "ldr_guard"),
        ("S019", "interest_spread_guard"),
        ("S020", "insurance_reserve_coverage"),
    ]
    for rule_id, relation_id in cases:
        assert _fired(rule_id, relation_id, "discrepancy") is True
        assert _fired(rule_id, relation_id, "matched") is False
        assert _fired(rule_id, relation_id, "missing_node") is False

from pathlib import Path

from finonto.checks import run_checks
from finonto.document import load_document
from finonto.mapper import map_rows
from finonto.models import CheckResult, NodeValue
from finonto.ontology import load_ontology
from finonto.pipeline import analyze
from finonto.rules import RuleContext, apply_rules, load_rules

ROOT = Path(__file__).resolve().parents[1]
REAL = ROOT / "fixtures" / "real"
ONTOLOGY = load_ontology(ROOT / "ontology" / "credit_core.yaml")
RULES = load_rules(ROOT / "rules" / "rules.yaml")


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


def _check_map(checks: list[CheckResult]) -> dict[str, CheckResult]:
    return {check.relation_id: check for check in checks}


def test_byd_cash_bridge_and_rollforward_match():
    report = analyze(load_document(REAL / "byd_2025.txt"), ONTOLOGY, RULES)
    checks = _check_map(report.checks)
    assert checks["cash_bridge"].status == "matched"
    assert checks["cash_rollforward"].status == "matched"
    assert checks["profit_identity"].status == "matched"
    assert report.derived["free_cash_flow@2025-12-31@consolidated@CNY"] == -97_672_309_000
    fired = {finding.rule_id for finding in report.findings}
    assert {"S003", "S011", "S013", "S015"} <= fired
    assert "S004" not in fired
    assert "S012" not in fired


def test_huahong_minority_loss_does_not_fire_scope_rule():
    report = analyze(load_document(REAL / "huahong_2025.txt"), ONTOLOGY, RULES)
    checks = _check_map(report.checks)
    assert checks["profit_identity"].status == "matched"
    assert checks["cash_bridge"].status == "matched"
    fired = {finding.rule_id for finding in report.findings}
    assert "S004" not in fired
    assert {"S011", "S013", "S015"} <= fired


def test_cnooc_fx_presentation_makes_bridge_discrepancy():
    report = analyze(load_document(REAL / "cnooc_2025.txt"), ONTOLOGY, RULES)
    checks = _check_map(report.checks)
    assert checks["cash_bridge"].status == "discrepancy"
    assert "S012" in {finding.rule_id for finding in report.findings}


def test_china_telecom_short_term_debt_is_complete():
    report = analyze(load_document(REAL / "china_telecom_2025.txt"), ONTOLOGY, RULES)
    checks = _check_map(report.checks)
    assert checks["short_term_debt"].status == "computed"
    assert checks["cash_bridge"].status == "discrepancy"
    assert "S012" in {finding.rule_id for finding in report.findings}


def test_cash_bridge_mismatch_is_discrepancy():
    nodes = {
        "operating_cash_flow": [_value("operating_cash_flow", 100)],
        "investing_cash_flow": [_value("investing_cash_flow", -20)],
        "financing_cash_flow": [_value("financing_cash_flow", 30)],
        "fx_effect": [_value("fx_effect", -5)],
        "net_change_in_cash": [_value("net_change_in_cash", 200)],
    }
    checks, _ = run_checks(nodes, ONTOLOGY)
    assert _check_map(checks)["cash_bridge"].status == "discrepancy"


def test_cash_bridge_missing_dependency():
    nodes = {"operating_cash_flow": [_value("operating_cash_flow", 100)]}
    checks, _ = run_checks(nodes, ONTOLOGY)
    check = _check_map(checks)["cash_bridge"]
    assert check.status == "missing_node"
    assert "investing_cash_flow" in check.missing
    assert "net_change_in_cash" in check.missing


def test_cash_bridge_currency_isolated():
    nodes = {
        "operating_cash_flow": [_value("operating_cash_flow", 100)],
        "investing_cash_flow": [_value("investing_cash_flow", -20, "HKD")],
        "financing_cash_flow": [_value("financing_cash_flow", 30)],
        "fx_effect": [_value("fx_effect", -5)],
        "net_change_in_cash": [_value("net_change_in_cash", 105)],
    }
    checks, _ = run_checks(nodes, ONTOLOGY)
    assert _check_map(checks)["cash_bridge"].status == "missing_node"


def _rule_fired(rule_id: str, *, status: str, text: str = "") -> bool:
    check = CheckResult(
        relation_id="cash_bridge",
        kind="constraint",
        status=status,
        period="2025-12-31",
        scope="consolidated",
        currency="CNY",
    )
    ctx = RuleContext(
        market="A_SHARE",
        nodes={},
        checks=[check],
        text=text,
        flags=set(),
        unmapped=[],
    )
    return rule_id in {finding.rule_id for finding in apply_rules(RULES, ctx)}


def test_cash_bridge_rule_hit_and_no_hit():
    assert _rule_fired("S012", status="discrepancy") is True
    assert _rule_fired("S012", status="matched") is False
    assert _rule_fired("S012", status="missing_node") is False


def test_missing_cash_flow_lines_rule_bounds():
    ctx_missing = RuleContext(
        market="A_SHARE",
        nodes={},
        checks=[],
        text="原文提及投资活动和筹资活动",
        flags=set(),
        unmapped=[],
    )
    ctx_quiet = RuleContext(
        market="A_SHARE",
        nodes={},
        checks=[],
        text="仅披露经营活动现金流量净额",
        flags=set(),
        unmapped=[],
    )
    assert "S016" in {f.rule_id for f in apply_rules(RULES, ctx_missing)}
    assert "S016" not in {f.rule_id for f in apply_rules(RULES, ctx_quiet)}


def test_new_cash_flow_aliases_map():
    result = map_rows(load_document(REAL / "byd_2025.txt"), ONTOLOGY)
    assert {"investing_cash_flow", "financing_cash_flow", "net_change_in_cash"} <= set(result.nodes)

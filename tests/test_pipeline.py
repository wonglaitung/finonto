import json
from pathlib import Path

import pytest

from finonto.document import load_document
from finonto.models import NodeValue, Report
from finonto.ontology import load_ontology
from finonto.pipeline import analyze
from finonto.rules import RuleContext, apply_rules, load_rules

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "fixtures"
ONTOLOGY = load_ontology(ROOT / "ontology" / "credit_core.yaml")
RULES = load_rules(ROOT / "rules" / "rules.yaml")

CASES = {
    "standard_a.txt": set(),
    "multi_period_hk.txt": {"S008"},
    "cross_page_alias.txt": {"S003", "S006"},
    "restatement.txt": {"S005"},
    "hidden_risk.txt": {"S001"},
    "negative_cash.txt": {"S002"},
    "profit_scope.txt": {"S004"},
    "no_source.txt": {"G001"},
    "ontology_gap.txt": {"S009"},
}


@pytest.mark.parametrize(("name", "expected"), CASES.items())
def test_findings_per_fixture(name, expected):
    report = analyze(load_document(FIXTURES / name), ONTOLOGY, RULES)
    assert {f.rule_id for f in report.findings} == expected


def test_source_guard_nulls_unsourced_values():
    report = analyze(load_document(FIXTURES / "no_source.txt"), ONTOLOGY, RULES)
    assert report.nodes == {}
    assert [f.rule_id for f in report.findings] == ["G001"]
    assert all(c.status == "missing_node" for c in report.checks)


def test_parent_only_scope_rule():
    value = NodeValue(
        node_id="cash_and_equivalents",
        label="货币资金",
        value_base=100.0,
        raw_value=100.0,
        unit=1,
        currency="CNY",
        period="2024-12-31",
        scope="parent",
        page=1,
        quote="货币资金 | 100",
    )
    findings = apply_rules(
        RULES,
        RuleContext(
            market="A_SHARE",
            nodes={"cash_and_equivalents": [value]},
            checks=[],
            text="",
            flags=set(),
            unmapped=[],
        ),
    )
    assert [f.rule_id for f in findings] == ["S007"]


def test_report_is_deterministic():
    first = analyze(load_document(FIXTURES / "multi_period_hk.txt"), ONTOLOGY, RULES)
    second = analyze(load_document(FIXTURES / "multi_period_hk.txt"), ONTOLOGY, RULES)
    assert json.dumps(first.to_dict(), ensure_ascii=False, sort_keys=True) == json.dumps(
        second.to_dict(), ensure_ascii=False, sort_keys=True
    )


def test_report_round_trips_from_dict():
    report = analyze(load_document(FIXTURES / "standard_a.txt"), ONTOLOGY, RULES)
    payload = report.to_dict()
    round_trip = Report.from_dict(payload).to_dict()
    assert round_trip == payload


def test_report_exposes_raw_rows_and_period_coverage():
    report = analyze(load_document(FIXTURES / "standard_a.txt"), ONTOLOGY, RULES)
    payload = report.to_dict()
    assert payload["summary"]["raw_row_count"] == 17
    assert payload["summary"]["periods"] == ["2024-12-31"]
    assert payload["summary"]["scopes"] == ["consolidated"]
    assert payload["summary"]["currencies"] == ["CNY"]
    first = payload["raw_rows"][0]
    assert first["label"] == "货币资金"
    assert first["raw_values"] == ["1,000,000"]
    assert first["page"] == 42
    assert first["quote"] == "货币资金 | 1,000,000"
    assert first["unit"] == 1000


def test_template_adjustments_sidecar_emits_sourced_values(tmp_path):
    fixture = tmp_path / "sample.txt"
    fixture.write_text(
        "\n".join(
            [
                "@market A_SHARE",
                "@unit 1000",
                "@currency CNY",
                "@period 2025-12-31",
                "@scope consolidated",
                "@page 7",
                "Raw component | 100",
            ]
        ),
        encoding="utf-8",
    )
    fixture.with_suffix(".adjustments.yaml").write_text(
        "\n".join(
            [
                "template_adjustments:",
                "  agg_component:",
                "    - {label: Raw component, page: 7, occurrence: 1, transform: abs, sign: -1}",
            ]
        ),
        encoding="utf-8",
    )
    report = analyze(load_document(fixture), ONTOLOGY, RULES)
    adjustment = report.to_dict()["template_adjustments"]["agg_component"][0]
    assert adjustment["value"] == -100000
    assert adjustment["page"] == "7"
    assert "Raw component | 100" in adjustment["quote"]

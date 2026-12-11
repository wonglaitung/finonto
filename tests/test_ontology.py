from pathlib import Path

import pytest
import yaml

from finonto.ontology import OntologyError, load_ontology
from finonto.units import normalize_label

ROOT = Path(__file__).resolve().parents[1]
ONTOLOGY = ROOT / "ontology" / "credit_core.yaml"


def _base_doc(nodes, relations=None):
    return {
        "version": "test",
        "domain": "test",
        "markets": ["A_SHARE"],
        "required_attributes": [
            "value",
            "unit",
            "currency",
            "period",
            "scope",
            "source_page",
            "quote",
        ],
        "nodes": nodes,
        "relations": relations or [],
    }


def _write(tmp_path, data):
    path = tmp_path / "ontology.yaml"
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    return path


def _node(node_id, aliases):
    return {"id": node_id, "name_zh": node_id, "statement": "BS", "aliases": {"A_SHARE": aliases}}


def test_load_real_ontology():
    ontology = load_ontology(ONTOLOGY)
    assert ontology.version == "0.1"
    assert "cash_and_equivalents" in ontology.nodes
    assert ontology.result_node_ids() == [
        "cash_conversion",
        "cash_reconciliation_gap",
        "free_cash_flow",
        "interest_bearing_debt",
        "loan_deposit_ratio",
        "net_interest_balance",
        "short_term_debt",
        "usable_cash",
    ]


def test_alias_index():
    ontology = load_ontology(ONTOLOGY)
    a_share = ontology.alias_index("A_SHARE")
    hkex = ontology.alias_index("HKEX")
    assert a_share["货币资金"] == "cash_and_equivalents"
    assert a_share["租赁负债"] == "lease_liabilities_current"
    assert hkex["银行结余及现金"] == "cash_and_equivalents"
    assert hkex["受限制现金"] == "restricted_cash"


def test_alibaba_interim_cash_flow_aliases():
    index = load_ontology(ONTOLOGY).alias_index("HKEX")
    assert (
        index[normalize_label("Acquisitions of land use rights, property and equipment")] == "capex"
    )
    assert (
        index[
            normalize_label(
                "Decrease Increase in cash and cash equivalents, restricted cash and escrow receivables"
            )
        ]
        == "net_change_in_cash"
    )
    assert (
        index[
            normalize_label(
                "Cash and cash equivalents, restricted cash and escrow receivables at beginning of period"
            )
        ]
        == "beginning_cash"
    )


def test_duplicate_alias_rejected(tmp_path):
    data = _base_doc([_node("a", ["货币资金"]), _node("b", ["货币资金"])])
    with pytest.raises(OntologyError, match="别名冲突"):
        load_ontology(_write(tmp_path, data))


def test_duplicate_node_rejected(tmp_path):
    data = _base_doc([_node("a", ["现金"]), _node("a", ["银行存款"])])
    with pytest.raises(OntologyError, match="重复节点"):
        load_ontology(_write(tmp_path, data))


def test_unknown_relation_symbol_rejected(tmp_path):
    relation = {"id": "r", "kind": "formula", "expr": "a + missing", "result_node": "d"}
    data = _base_doc([_node("a", ["现金"])], [relation])
    with pytest.raises(OntologyError, match="未知节点"):
        load_ontology(_write(tmp_path, data))


def test_unknown_market_rejected(tmp_path):
    ontology = load_ontology(_write(tmp_path, _base_doc([_node("a", ["现金"])])))
    with pytest.raises(OntologyError, match="未知市场"):
        ontology.alias_index("HKEX")

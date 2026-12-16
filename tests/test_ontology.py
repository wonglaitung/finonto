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
    assert ontology.version == "0.41"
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


def test_normalize_chinese_enumerated_labels():
    assert normalize_label("一、 营业收入") == "营业收入"
    assert normalize_label("四、 净利润") == "净利润"
    assert normalize_label("六、 年末现金及现金等价物余额") == "年末现金及现金等价物余额"
    assert normalize_label("（一）营业收入") == "营业收入"


def test_standard_statement_line_aliases():
    ontology = load_ontology(ONTOLOGY)
    a_share = ontology.alias_index("A_SHARE")
    hkex = ontology.alias_index("HKEX")
    assert a_share[normalize_label("固定资产")] == "property_plant_and_equipment"
    assert hkex[normalize_label("投資物業")] == "investment_properties"
    assert hkex[normalize_label("使用權資產")] == "right_of_use_assets"
    assert a_share[normalize_label("无形资产")] == "other_intangible_assets"
    assert hkex[normalize_label("商譽")] == "goodwill"
    assert a_share[normalize_label("营业成本")] == "cost_of_sales"
    assert hkex[normalize_label("銷售成本")] == "cost_of_sales"
    assert a_share[normalize_label("财务费用")] == "finance_costs"
    assert hkex[normalize_label("財務費用")] == "finance_costs"
    assert a_share[normalize_label("所得税费用")] == "income_tax_expense"
    assert a_share[normalize_label("短期借款")] == "short_term_borrowings"
    assert (
        ontology.section_alias_index("HKEX")[
            ("non_current_liabilities", normalize_label("銀行及其他借款"))
        ]
        == "long_term_borrowings"
    )
    assert (
        ontology.section_alias_index("HKEX")[
            ("equity", normalize_label("Non-controlling interests"))
        ]
        == "non_controlling_interests_equity"
    )
    assert hkex[normalize_label("本公司股東")] == "net_profit_attributable"
    assert hkex[normalize_label("除稅前利潤")] == "profit_before_tax"
    assert hkex[normalize_label("非控制性權益")] == "minority_interest"
    assert hkex[normalize_label("按權益法核算的投資")] == "investments_in_associates"
    assert hkex[normalize_label("Properties for sale")] == "inventories"
    assert (
        hkex[normalize_label("Investment properties under development")]
        == "investment_properties_under_development"
    )
    assert hkex[normalize_label("Interests in joint ventures")] == "investments_in_joint_ventures"
    assert a_share[normalize_label("在建投资性房地产")] == "investment_properties_under_development"
    assert a_share[normalize_label("合营企业投资")] == "investments_in_joint_ventures"
    assert a_share[normalize_label("研发费用")] == "research_and_development_expenses"
    assert hkex[normalize_label("銷售產品成本")] == "cost_of_products_sold"
    assert a_share[normalize_label("其他资产")] == "other_assets"
    assert hkex[normalize_label("Other assets")] == "other_assets"
    assert (
        hkex[normalize_label("Decrease in fair value of properties")]
        == "decrease_in_fair_value_of_properties"
    )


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


def test_hkex_bank_annual_report_aliases():
    index = load_ontology(ONTOLOGY).alias_index("HKEX")
    aliases = {
        "營業收入": "revenue",
        "經營活動產生的現金流量淨額": "operating_cash_flow",
        "購建物業和設備及其他資產所支付的現金": "capex",
        "償還債務證券所支付的現金": "debt_repaid",
        "淨利潤": "net_profit_total",
        "歸屬於母公司股東的淨利潤": "net_profit_attributable",
        "現金及現金等價物淨減少": "net_change_in_cash",
        "金融投資": "financial_investments",
        "投資活動產生的現金流量淨額": "investing_cash_flow",
        "籌資活動產生的現金流量淨額": "financing_cash_flow",
    }
    for label, node_id in aliases.items():
        assert index[normalize_label(label)] == node_id


def test_cmb_annual_report_aliases():
    index = load_ontology(ONTOLOGY).alias_index("A_SHARE")
    aliases = {
        "本行股东的净利润": "net_profit_attributable",
        "购建固定资产和其他资产所支付的现金": "capex",
        "汇率变动对现金及现金等价物的影响额": "fx_effect",
        "现金及现金等价物净（减少）/增加额": "net_change_in_cash",
        "偿还债券支付的现金": "debt_repaid",
        "贷款和垫款总额": "loans_and_advances",
    }
    for label, node_id in aliases.items():
        assert index[normalize_label(label)] == node_id


def test_abc_annual_report_aliases():
    index = load_ontology(ONTOLOGY).alias_index("HKEX")
    aliases = {
        "購入物業、設備和其他資產所付現金": "capex",
        "投資活動所用現金淨額": "investing_cash_flow",
        "籌資活動所得現金淨額": "financing_cash_flow",
        "償付已發行債務證券支付的現金": "debt_repaid",
        "吸收存款": "deposits_from_customers",
    }
    for label, node_id in aliases.items():
        assert index[normalize_label(label)] == node_id


def test_ccb_annual_report_aliases():
    index = load_ontology(ONTOLOGY).alias_index("HKEX")
    aliases = {
        "經營收入": "revenue",
        "歸屬於本行股東的淨利潤": "net_profit_attributable",
        "發放貸款和墊款": "loans_and_advances",
        "購建固定資產和其他長期資產支付的現金": "capex",
        "投資活動所用的現金流量淨額": "investing_cash_flow",
        "籌資活動產生╱（所用）的現金流量淨額": "financing_cash_flow",
        "現金及現金等價物淨增加╱（減少）額": "net_change_in_cash",
    }
    for label, node_id in aliases.items():
        assert index[normalize_label(label)] == node_id


def test_bochk_annual_report_aliases():
    index = load_ontology(ONTOLOGY).alias_index("HKEX")
    aliases = {
        "經營收入": "revenue",
        "年度溢利": "net_profit_total",
        "本銀行股東 Equity holders of the Bank": "net_profit_attributable",
        "經營業務之現金（流出）／流入淨額": "operating_cash_flow",
        "增置物業、器材及設備": "capex",
        "投資業務之現金流出淨額": "investing_cash_flow",
        "融資業務之現金流出淨額": "financing_cash_flow",
        "贖回後償負債所付款項": "debt_repaid",
        "匯率變動對現金及等同現金項目的影響": "fx_effect",
        "匯率變動對現金及等同現金項目的": "fx_effect",
        "現金及等同現金項目減少": "net_change_in_cash",
        "於1月1日之現金及等同現金項目": "beginning_cash",
        "於12月31日之現金及等同現金項目": "ending_cash",
        "現金及等同現金項目": "cash_and_equivalents",
    }
    for label, node_id in aliases.items():
        assert index[normalize_label(label)] == node_id


def test_hsbc_annual_report_aliases():
    index = load_ontology(ONTOLOGY).alias_index("HKEX")
    aliases = {
        "Revenue": "revenue",
        "Profit for the year": "net_profit_total",
        "Profit attributable to shareholders of company": "net_profit_attributable",
        "Net cash from operating activities": "operating_cash_flow",
        "Net cash flows from the purchase and sale of property, plant and equipment": "capex",
        "Net cash from investing activities": "investing_cash_flow",
        "Net cash from financing activities": "financing_cash_flow",
        "Subordinated loan capital repaid": "debt_repaid",
        "Net decrease in cash and cash equivalents": "net_change_in_cash",
        "Cash and cash equivalents at 1 Jan": "beginning_cash",
        "Exchange differences in respect of cash and cash equivalents": "fx_effect",
        "Cash and cash equivalents at 31 Dec": "ending_cash",
        "Cash and cash equivalents": "cash_and_equivalents",
        "Customer accounts": "deposits_from_customers",
        "Loans and advances to customers": "loans_and_advances",
        "Financial investments": "financial_investments",
    }
    for label, node_id in aliases.items():
        assert index[normalize_label(label)] == node_id


def test_guangdong_water_report_aliases():
    index = load_ontology(ONTOLOGY).alias_index("HKEX")
    aliases = {
        "REVENUE": "revenue",
        "PROFIT FOR THE YEAR": "net_profit_total",
        "Owner of the Company": "net_profit_attributable",
        "Net cash flows used in financing activities": "financing_cash_flow",
        "NET INCREASE/(DECREASE) IN CASH AND CASH EQUIVALENTS": "net_change_in_cash",
        "Cash and cash equivalents at the beginning of year": "beginning_cash",
        "CASH AND CASH EQUIVALENTS AT THE END OF YEAR": "ending_cash",
        "Effect of foreign exchange rate changes, net": "fx_effect",
        "Repayments of bank and other borrowings": "debt_repaid",
    }
    for label, node_id in aliases.items():
        assert index[normalize_label(label)] == node_id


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

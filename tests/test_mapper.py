from pathlib import Path

from finonto.document import load_document
from finonto.mapper import map_rows
from finonto.ontology import load_ontology

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "fixtures"
ONTOLOGY = load_ontology(ROOT / "ontology" / "credit_core.yaml")


def test_map_standard():
    doc = load_document(FIXTURES / "standard_a.txt")
    result = map_rows(doc, ONTOLOGY)
    assert len(result.nodes) == 17
    assert result.unmapped == []
    cash = result.nodes["cash_and_equivalents"][0]
    assert cash.value_base == 1_000_000_000
    assert cash.raw_value == 1_000_000
    assert cash.unit == 1000
    assert cash.currency == "CNY"
    assert cash.period == "2024-12-31"
    assert cash.scope == "consolidated"
    assert cash.page == 42
    assert cash.quote.startswith("货币资金")


def test_map_unit_normalization():
    doc = load_document(FIXTURES / "cross_page_alias.txt")
    result = map_rows(doc, ONTOLOGY)
    assert result.nodes["cash_and_equivalents"][0].value_base == 1_000_000_000


def test_unmapped_recorded():
    doc = load_document(FIXTURES / "ontology_gap.txt")
    result = map_rows(doc, ONTOLOGY)
    assert [row.label for row in result.unmapped] == ["合同资产"]


def test_multi_period_values():
    doc = load_document(FIXTURES / "multi_period_hk.txt")
    result = map_rows(doc, ONTOLOGY)
    cash = result.nodes["cash_and_equivalents"]
    assert [v.value_base for v in cash] == [900_000_000, 1_000_000_000]
    assert [v.period for v in cash] == ["2023-12-31", "2024-12-31"]


def test_restated_preferred():
    doc = load_document(FIXTURES / "restatement.txt")
    result = map_rows(doc, ONTOLOGY)
    assert result.nodes["cash_and_equivalents"][0].restated is False


def test_traditional_chinese_aliases(tmp_path):
    path = tmp_path / "trad_hk.txt"
    path.write_text(
        "@market HKEX\n"
        "@page 5\n"
        "@unit 千元\n"
        "@currency HKD\n"
        "@period 2024-12-31\n"
        "現金及現金等價物 | 1,000\n"
        "受限制現金 | 100\n"
        "貿易應收款項 | 300\n"
        "本公司擁有人應佔溢利 | 200\n"
        "年內溢利 | 220\n",
        encoding="utf-8",
    )
    result = map_rows(load_document(path), ONTOLOGY)
    assert set(result.nodes) == {
        "cash_and_equivalents",
        "restricted_cash",
        "notes_and_accounts_receivable",
        "net_profit_attributable",
        "net_profit_total",
    }


def test_duplicate_values_record_conflict(tmp_path):
    path = tmp_path / "dup.txt"
    path.write_text(
        "@market A_SHARE\n@page 1\n@unit 元\n@period 2024-12-31\n货币资金 | 100\n货币资金 | 200\n",
        encoding="utf-8",
    )
    result = map_rows(load_document(path), ONTOLOGY)
    assert result.nodes["cash_and_equivalents"][0].value_base == 100
    assert result.conflicts


def test_section_aliases_disambiguate_same_label(tmp_path):
    path = tmp_path / "sections.txt"
    path.write_text(
        "@market HKEX\n@page 10\n@unit 千元\n@currency HKD\n@period 2025-12-31\n"
        "@section current_liabilities\n"
        "Bank and other borrowings | 100\n"
        "@section non_current_liabilities\n"
        "Bank and other borrowings | 900\n"
        "@section equity\n"
        "Non-controlling interests | 50\n",
        encoding="utf-8",
    )
    result = map_rows(load_document(path), ONTOLOGY)
    assert result.nodes["short_term_borrowings"][0].value_base == 100_000
    assert result.nodes["long_term_borrowings"][0].value_base == 900_000
    assert result.nodes["non_controlling_interests_equity"][0].value_base == 50_000


def test_section_also_adds_secondary_node_without_diverting_primary(tmp_path):
    path = tmp_path / "also.txt"
    path.write_text(
        "@market A_SHARE\n@page 10\n@unit 元\n@currency CNY\n@period 2025-12-31\n"
        "@section-also 22\n"
        "投资收益 | 1000\n",
        encoding="utf-8",
    )
    result = map_rows(load_document(path), ONTOLOGY)
    assert [v.value_base for v in result.nodes["investment_income"]] == [1000.0]
    assert [v.value_base for v in result.nodes["cf22_term_029"]] == [1000.0]


def test_equity_rollforward_closing_retained_earnings(tmp_path):
    path = tmp_path / "equity.txt"
    path.write_text(
        "@market A_SHARE\n@page 9\n@unit 元\n@currency CNY\n@period 2025-12-31\n"
        "@section equity_rollforward\n"
        "未分配利润 | 118404029\n"
        "@section\n",
        encoding="utf-8",
    )
    result = map_rows(load_document(path), ONTOLOGY)
    assert result.nodes["retained_earnings_closing_equity_rollforward"][0].value_base == 118404029.0

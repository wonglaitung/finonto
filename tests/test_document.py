from pathlib import Path

import pytest

from finonto.document import load_document, load_text

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "fixtures"


def test_parse_standard_fixture():
    doc = load_document(FIXTURES / "standard_a.txt")
    assert doc.market == "A_SHARE"
    assert doc.flags == set()
    assert len(doc.rows) == 16
    first = doc.rows[0]
    assert first.label == "货币资金"
    assert first.unit == 1000
    assert first.currency == "CNY"
    assert first.periods == ["2024-12-31"]
    assert first.scope == "consolidated"
    assert first.quote == "货币资金 | 1,000,000"
    assert first.page == 42


def test_parse_multi_period_and_unit_switch():
    doc = load_document(FIXTURES / "multi_period_hk.txt")
    assert doc.market == "HKEX"
    assert "multi_period" in doc.flags
    assert "unit_switch" in doc.flags
    first = doc.rows[0]
    assert first.periods == ["2023-12-31", "2024-12-31"]
    assert first.raw_values == ["900,000", "1,000,000"]
    assert doc.rows[-1].page == 120
    assert doc.rows[-1].unit == 1_000_000


def test_cross_page_flag_derived():
    doc = load_document(FIXTURES / "cross_page_alias.txt")
    assert "cross_page" in doc.flags


def test_strip_source_clears_quote():
    doc = load_document(FIXTURES / "no_source.txt")
    assert doc.strip_source is True
    assert all(row.quote == "" for row in doc.rows)


def test_invalid_value_arity(tmp_path):
    path = tmp_path / "bad.txt"
    path.write_text("@period 2024-12-31\n货币资金 | 1 | 2\n", encoding="utf-8")
    with pytest.raises(ValueError, match="不一致"):
        load_text(path)


def test_missing_period(tmp_path):
    path = tmp_path / "bad.txt"
    path.write_text("货币资金 | 1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="@period"):
        load_text(path)


def test_unknown_directive(tmp_path):
    path = tmp_path / "bad.txt"
    path.write_text("@bogus x\n", encoding="utf-8")
    with pytest.raises(ValueError, match="未知指令"):
        load_text(path)

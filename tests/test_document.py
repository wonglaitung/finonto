from pathlib import Path

import pytest

from finonto.document import load_document, load_text

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "fixtures"


def test_parse_standard_fixture():
    doc = load_document(FIXTURES / "standard_a.txt")
    assert doc.market == "A_SHARE"
    assert doc.flags == set()
    assert len(doc.rows) == 17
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


def test_dump_pdf_text_ocr_fallback_for_scanned_pages(tmp_path, monkeypatch):
    import pdfplumber

    from finonto import document

    class FakePage:
        def extract_text(self):
            return ""

    class FakePdf:
        def __init__(self):
            self.pages = [FakePage()]

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

    path = tmp_path / "scan.pdf"
    path.write_bytes(b"%PDF")
    monkeypatch.setattr(pdfplumber, "open", lambda _: FakePdf())
    monkeypatch.setattr(document, "_ocr_page_texts", lambda _p, pages: {1: "OCR line"})
    assert document.dump_pdf_text(path) == [(1, "OCR line")]
    assert document.dump_pdf_text(path, ocr="off") == [(1, "")]


def test_dump_pdf_text_rejects_unknown_ocr_mode(tmp_path):
    from finonto import document

    with pytest.raises(ValueError, match="未知 OCR 模式"):
        document.dump_pdf_text(tmp_path / "x.pdf", ocr="bogus")


def test_section_also_directive_resets_after_row(tmp_path):
    from finonto.document import load_document

    path = tmp_path / "also.txt"
    path.write_text(
        "@market A_SHARE\n@page 10\n@unit 元\n@currency CNY\n@period 2025-12-31\n"
        "@section-also 22\n"
        "投资收益 | 1000\n"
        "@section-also\n"
        "投资收益 | 500\n",
        encoding="utf-8",
    )
    rows = load_document(path).rows
    assert rows[0].extra_sections == ("22",)
    assert rows[1].extra_sections == ()

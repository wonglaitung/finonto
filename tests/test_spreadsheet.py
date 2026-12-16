from pathlib import Path

import openpyxl
import pytest

from finonto.spreadsheet import (
    auto_check_cells,
    parse_check_spec,
    validate_workbook,
)


def _clean_workbook(path: Path) -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "BSinput"
    ws["B1"] = "Checking"
    ws["D2"] = 10
    ws["D3"] = 10
    ws["D1"] = "=D2-D3"
    cf = wb.create_sheet("CFinput")
    cf["B1"] = "Error check"
    cf["E3"] = 5
    cf["E4"] = 5
    cf["E2"] = "=SUM(E3:E4)"
    cf["E1"] = "=E2-E3-E4"
    wb.save(path)


def test_auto_check_and_validate_clean_workbook(tmp_path):
    path = tmp_path / "filled.xlsx"
    _clean_workbook(path)
    assert auto_check_cells(path) == (
        ("BSinput", "D1", 0.0),
        ("CFinput", "E1", 0.0),
    )
    result = validate_workbook(path, auto_checks=True)
    assert result.ok is True
    assert result.formula_count == 3
    assert all(check.passed for check in result.checks)
    assert result.formula_issues == ()


def test_validate_reports_formula_issue_and_formula_diff(tmp_path):
    template = tmp_path / "template.xlsx"
    filled = tmp_path / "filled.xlsx"
    _clean_workbook(template)
    _clean_workbook(filled)
    wb = openpyxl.load_workbook(filled, data_only=False)
    wb["BSinput"]["D1"] = "=D2-D2"
    wb["BSinput"]["D5"] = "=1+#REF!"
    wb.save(filled)

    result = validate_workbook(
        filled,
        (("BSinput", "D1", 0.0),),
        template_path=template,
    )
    assert result.ok is False
    assert any(diff.sheet == "BSinput" and diff.cell == "D1" for diff in result.formula_diffs)
    assert any(issue.sheet == "BSinput" and issue.cell == "D5" for issue in result.formula_issues)


def test_parse_check_spec():
    assert parse_check_spec("BSinput!D1") == ("BSinput", "D1", 0.0)
    assert parse_check_spec("BSinput!$D$1=0.5") == ("BSinput", "D1", 0.5)
    with pytest.raises(ValueError, match="check 格式"):
        parse_check_spec("D1")

from __future__ import annotations

from pathlib import Path

import openpyxl
import yaml

from finonto.spreadsheet import validate_workbook

SPEC: dict[str, object] = {
    "template_id": "test",
    "version": "1",
    "value_scale": 1.0,
    "tolerance": {"absolute": 1.0, "relative": 0.0},
    "reconciliations": [
        {
            "id": "R001",
            "kind": "node",
            "sheet": "BSinput",
            "cell": "D85",
            "node": "total_assets",
            "period": "2025-12-31",
        },
        {
            "id": "A001",
            "kind": "cells",
            "sheet": "BSinput",
            "cell": "D85",
            "other_sheet": "CFinput",
            "other_cell": "E82",
        },
    ],
    "source": {
        "required_nodes": ["cash_and_equivalents"],
        "duplicate_nodes": ["cash_and_equivalents"],
        "duplicate_allowlist": [],
    },
}


def _write_spec(path: Path) -> Path:
    path.write_text(yaml.safe_dump(SPEC, allow_unicode=True), encoding="utf-8")
    return path


def _write_workbook(path: Path, total_assets: float = 100.0, ending_cash: float = 100.0) -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "BSinput"
    ws["D85"] = total_assets
    ws["D80"] = 100.0
    ws["D80"].comment = openpyxl.comments.Comment(
        "FINONTO SOURCE\nnode=cash_and_equivalents\npage=9", "FinOnto"
    )
    cf = wb.create_sheet("CFinput")
    cf["E82"] = ending_cash
    wb.save(path)


def _parsed(total_assets: float = 100.0) -> dict[str, object]:
    return {
        "nodes": {
            "total_assets": [
                {"period": "2025-12-31", "value": total_assets, "page": 9, "quote": "TOTAL ASSETS"}
            ],
            "cash_and_equivalents": [
                {"period": "2025-12-31", "value": 100.0, "page": 9, "quote": "CASH"}
            ],
        },
        "raw_rows": [],
    }


def test_reconciliation_passes_when_values_tie(tmp_path):
    spec = _write_spec(tmp_path / "spec.yaml")
    wb = tmp_path / "filled.xlsx"
    _write_workbook(wb)
    result = validate_workbook(wb, parsed=_parsed(), reconciliation=spec)
    assert result.ok
    assert all(item.passed for item in result.reconciliations)
    assert not result.source_issues


def test_reconciliation_fails_when_total_assets_differs(tmp_path):
    spec = _write_spec(tmp_path / "spec.yaml")
    wb = tmp_path / "filled.xlsx"
    _write_workbook(wb, total_assets=120.0)
    result = validate_workbook(wb, parsed=_parsed(), reconciliation=spec)
    assert not result.ok
    assert any(item.id == "R001" and not item.passed for item in result.reconciliations)


def test_reconciliation_fails_when_articulation_differs(tmp_path):
    spec = _write_spec(tmp_path / "spec.yaml")
    wb = tmp_path / "filled.xlsx"
    _write_workbook(wb, ending_cash=90.0)
    result = validate_workbook(wb, parsed=_parsed(), reconciliation=spec)
    assert not result.ok
    assert any(item.id == "A001" and not item.passed for item in result.reconciliations)


def test_source_completeness_fails_when_comment_missing(tmp_path):
    spec = _write_spec(tmp_path / "spec.yaml")
    wb = tmp_path / "filled.xlsx"
    _write_workbook(wb)
    book = openpyxl.load_workbook(wb)
    book["BSinput"]["D80"].comment = None
    book.save(wb)
    result = validate_workbook(wb, parsed=_parsed(), reconciliation=spec)
    assert not result.ok
    assert any(issue.kind == "missing_source" for issue in result.source_issues)


def test_source_duplicate_guard_fails_when_node_reused(tmp_path):
    spec = _write_spec(tmp_path / "spec.yaml")
    wb = tmp_path / "filled.xlsx"
    _write_workbook(wb)
    book = openpyxl.load_workbook(wb)
    book["CFinput"]["E82"].comment = openpyxl.comments.Comment(
        "FINONTO SOURCE\nnode=cash_and_equivalents\npage=9", "FinOnto"
    )
    book.save(wb)
    result = validate_workbook(wb, parsed=_parsed(), reconciliation=spec)
    assert not result.ok
    assert any(issue.kind == "duplicate_source" for issue in result.source_issues)

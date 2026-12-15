from pathlib import Path

import pytest
import yaml

from finonto.spreading import (
    SpreadingFillError,
    SpreadingProfileError,
    coverage_preflight,
    fill_template,
    load_template_profile,
)

PROFILE = {
    "template_id": "demo_spreading",
    "version": "1",
    "period_columns": {"2025-12-31": {"BSinput": "D", "CFinput": "E"}},
    "required_nodes": ["revenue", "total_equity"],
    "required_raw_labels": [
        {"label": "Receivables under service concession arrangements", "period": "2025-12-31"}
    ],
    "cells": [
        {
            "sheet": "BSinput",
            "cell": "D7",
            "kind": "node",
            "source": "revenue",
            "period": "2025-12-31",
        },
        {
            "sheet": "BSinput",
            "cell": "D8",
            "kind": "raw_label",
            "source": "Receivables under service concession arrangements",
            "period": "2025-12-31",
        },
        {"sheet": "BSinput", "cell": "D9", "kind": "formula", "expr": "revenue - total_equity"},
        {"sheet": "BSinput", "cell": "D10", "kind": "constant", "value": 1},
        {"sheet": "BSinput", "cell": "D11", "kind": "ignore"},
    ],
}


def _write_profile(tmp_path: Path, data: dict) -> Path:
    path = tmp_path / "profile.yaml"
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    return path


def test_load_profile_and_coverage_preflight(tmp_path):
    profile = load_template_profile(_write_profile(tmp_path, PROFILE))
    assert profile.template_id == "demo_spreading"
    assert profile.version == "1"
    assert profile.period_columns["2025-12-31"]["BSinput"] == "D"
    assert profile.required_nodes == ("revenue", "total_equity")

    parsed = {
        "nodes": {
            "revenue": [{"period": "2025-12-31", "value": 100}],
            "total_equity": [{"period": "2025-12-31", "value": 50}],
        },
        "raw_rows": [
            {
                "label": "Receivables under service concession arrangements",
                "periods": ["2025-12-31"],
                "scope": "consolidated",
                "currency": "HKD",
            }
        ],
    }
    result = coverage_preflight(parsed, profile)
    assert result["ok"] is True
    assert result["missing_nodes"] == []
    assert result["missing_raw_labels"] == []
    assert result["missing_cells"] == []


def test_coverage_preflight_reports_missing_fields(tmp_path):
    profile = load_template_profile(_write_profile(tmp_path, PROFILE))
    parsed = {
        "nodes": {"revenue": [{"period": "2024-12-31", "value": 100}]},
        "raw_rows": [],
    }
    result = coverage_preflight(parsed, profile)
    assert result["ok"] is False
    assert "total_equity" in result["missing_nodes"]
    assert result["missing_raw_labels"] == [
        "Receivables under service concession arrangements | 2025-12-31"
    ]
    assert "BSinput!D7" in result["missing_cells"]
    assert "BSinput!D8" in result["missing_cells"]


def test_profile_rejects_duplicate_cell_and_unknown_kind(tmp_path):
    duplicate = dict(PROFILE)
    duplicate["cells"] = [*PROFILE["cells"], dict(PROFILE["cells"][0])]
    with pytest.raises(SpreadingProfileError, match="重复 cell"):
        load_template_profile(_write_profile(tmp_path, duplicate))

    unknown = dict(PROFILE)
    unknown["cells"] = [{"sheet": "BSinput", "cell": "D7", "kind": "unknown"}]
    with pytest.raises(SpreadingProfileError, match="未知 cell kind"):
        load_template_profile(_write_profile(tmp_path, unknown))

    missing_source = dict(PROFILE)
    missing_source["cells"] = [{"sheet": "BSinput", "cell": "D7", "kind": "node"}]
    with pytest.raises(SpreadingProfileError, match="缺少 source"):
        load_template_profile(_write_profile(tmp_path, missing_source))


def test_fill_template_nodes_raw_labels_formulas_constants_and_ignore(tmp_path):
    import openpyxl

    profile_data = {
        "template_id": "demo_fill",
        "version": "1",
        "value_scale": 0.5,
        "required_nodes": ["revenue", "total_equity"],
        "required_raw_labels": [
            {"label": "Receivables under service concession arrangements", "period": "2025-12-31"}
        ],
        "cells": [
            {
                "sheet": "Data",
                "cell": "A1",
                "kind": "node",
                "source": "revenue",
                "period": "2025-12-31",
            },
            {
                "sheet": "Data",
                "cell": "A2",
                "kind": "node",
                "source": "total_equity",
                "period": "2025-12-31",
            },
            {
                "sheet": "Data",
                "cell": "A3",
                "kind": "raw_label",
                "source": "Receivables under service concession arrangements",
                "period": "2025-12-31",
            },
            {
                "sheet": "Data",
                "cell": "A4",
                "kind": "formula",
                "expr": "revenue - total_equity",
                "period": "2025-12-31",
            },
            {"sheet": "Data", "cell": "A5", "kind": "constant", "value": 7},
            {"sheet": "Data", "cell": "A6", "kind": "ignore"},
        ],
    }
    profile = load_template_profile(_write_profile(tmp_path, profile_data))
    template = tmp_path / "template.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Data"
    ws["A6"] = "keep-me"
    wb.save(template)

    parsed = {
        "nodes": {
            "revenue": [
                {"period": "2025-12-31", "scope": "consolidated", "currency": "HKD", "value": 100}
            ],
            "total_equity": [
                {"period": "2025-12-31", "scope": "consolidated", "currency": "HKD", "value": 50}
            ],
        },
        "raw_rows": [
            {
                "label": "Receivables under service concession arrangements",
                "raw_values": ["1,000"],
                "periods": ["2025-12-31"],
                "scope": "consolidated",
                "currency": "HKD",
                "unit": 1,
            }
        ],
    }
    out = tmp_path / "filled.xlsx"
    result = fill_template(parsed, profile, template, out)
    assert result["output"] == str(out)
    assert result["filled_cells"] == ["Data!A1", "Data!A2", "Data!A3", "Data!A4", "Data!A5"]

    filled = openpyxl.load_workbook(out, data_only=False)["Data"]
    assert filled["A1"].value == 50
    assert filled["A2"].value == 25
    assert filled["A3"].value == 500
    assert filled["A4"].value == 25
    assert filled["A5"].value == 7
    assert filled["A6"].value == "keep-me"


def test_fill_template_refuses_failed_preflight(tmp_path):
    profile = load_template_profile(_write_profile(tmp_path, PROFILE))
    template = tmp_path / "template.xlsx"
    template.write_bytes(b"not-used")
    out = tmp_path / "filled.xlsx"
    with pytest.raises(SpreadingFillError, match="覆盖检查失败"):
        fill_template({"nodes": {}, "raw_rows": []}, profile, template, out)
    assert not out.exists()

from pathlib import Path

import pytest
import yaml

from finonto.spreading import (
    SpreadingProfileError,
    coverage_preflight,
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

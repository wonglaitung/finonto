import json
from pathlib import Path

import openpyxl
import yaml

from finonto.cli import main
from finonto.document import load_document
from finonto.ontology import load_ontology
from finonto.pipeline import analyze
from finonto.rules import load_rules

ROOT = Path(__file__).resolve().parents[1]


def test_fill_template_cli(tmp_path, capsys):
    profile = tmp_path / "profile.yaml"
    profile.write_text(
        yaml.safe_dump(
            {
                "template_id": "cli_demo",
                "version": "1",
                "required_nodes": ["revenue"],
                "cells": [
                    {
                        "sheet": "Data",
                        "cell": "A1",
                        "kind": "node",
                        "source": "revenue",
                        "period": "2025-12-31",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    template = tmp_path / "template.xlsx"
    wb = openpyxl.Workbook()
    wb.active.title = "Data"
    wb.save(template)
    parsed = tmp_path / "parsed.json"
    parsed.write_text(
        json.dumps(
            {
                "nodes": {
                    "revenue": [
                        {
                            "period": "2025-12-31",
                            "scope": "consolidated",
                            "currency": "HKD",
                            "value": 123,
                        }
                    ]
                },
                "raw_rows": [],
            }
        ),
        encoding="utf-8",
    )
    out = tmp_path / "filled.xlsx"
    code = main(
        [
            "fill-template",
            str(parsed),
            "--profile",
            str(profile),
            "--template",
            str(template),
            "--out",
            str(out),
            "--json",
        ]
    )
    assert code == 0
    assert json.loads(capsys.readouterr().out)["filled_cells"] == ["Data!A1"]
    assert openpyxl.load_workbook(out, data_only=False)["Data"]["A1"].value == 123


def test_fill_template_check_cli_reports_missing_node(tmp_path, capsys):
    profile = tmp_path / "profile.yaml"
    profile.write_text(
        yaml.safe_dump(
            {
                "template_id": "cli_check",
                "version": "1",
                "required_nodes": ["revenue"],
                "cells": [
                    {
                        "sheet": "Data",
                        "cell": "A1",
                        "kind": "node",
                        "source": "revenue",
                        "period": "2025-12-31",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    parsed = tmp_path / "parsed.json"
    parsed.write_text(json.dumps({"nodes": {}, "raw_rows": []}), encoding="utf-8")
    code = main(
        [
            "fill-template",
            str(parsed),
            "--profile",
            str(profile),
            "--check",
            "--json",
        ]
    )
    assert code == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is False
    assert "revenue" in payload["missing_nodes"]


def test_forecast_report_cli_uses_parsed_json(tmp_path, capsys):
    report = analyze(
        load_document(ROOT / "fixtures" / "real" / "china_mobile_2025.txt"),
        load_ontology(ROOT / "ontology" / "credit_core.yaml"),
        load_rules(ROOT / "rules" / "rules.yaml"),
    )
    parsed = tmp_path / "parsed.json"
    parsed.write_text(json.dumps(report.to_dict()), encoding="utf-8")
    assumptions = tmp_path / "assumptions.json"
    assumptions.write_text(
        json.dumps({"growth": 0.05, "capex_ratio": 0.1, "debt_repayment": 0, "years": 2}),
        encoding="utf-8",
    )
    out = tmp_path / "forecast"
    code = main(
        [
            "forecast-report",
            str(parsed),
            "--assumptions",
            str(assumptions),
            "--out",
            str(out),
        ]
    )
    assert code == 0
    text = (out / "report.md").read_text(encoding="utf-8")
    assert "# 现金流预测报告" in text
    assert "未附带" in text
    assert str(out / "report.md") in capsys.readouterr().out

import json

import openpyxl
import yaml

from finonto.cli import main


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

import re
from pathlib import Path

import pytest
import yaml

from finonto.expr import referenced_names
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
            "note": "因模板冻结且无专用行，按正确小节归入自订行（非专用科目行）",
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


def test_fill_template_negative_transform_filters_signs(tmp_path):
    import openpyxl

    from finonto.spreading import fill_template

    profile_path = tmp_path / "profile.yaml"
    profile_path.write_text(
        """template_id: t
version: "1"
value_scale: 1
period_columns:
  "2025-12-31": {S: A}
required_nodes: [v]
variables:
  v_neg: {kind: node, source: "v", transform: "negative"}
cells:
  - {sheet: S, cell: A1, kind: formula, expr: "v_neg", period: "2025-12-31"}
""",
        encoding="utf-8",
    )
    parsed = {
        "nodes": {
            "v": [
                {"period": "2025-12-31", "scope": "consolidated", "currency": "HKD", "value": -5.0}
            ]
        },
        "raw_rows": [],
    }
    wb = openpyxl.Workbook()
    wb.active.title = "S"
    template = tmp_path / "t.xlsx"
    wb.save(template)
    out = tmp_path / "out.xlsx"
    fill_template(parsed, load_template_profile(profile_path), template, out)
    assert openpyxl.load_workbook(out)["S"]["A1"].value == -5.0


@pytest.mark.parametrize("value,expected", [(-5.0, -5.0), (5.0, 0.0)])
def test_fill_template_negative_transform_excludes_positive(tmp_path, value, expected):
    import openpyxl

    from finonto.spreading import fill_template

    profile_path = tmp_path / "profile.yaml"
    profile_path.write_text(
        """template_id: t
version: "1"
value_scale: 1
period_columns:
  "2025-12-31": {S: A}
required_nodes: [v]
variables:
  v_neg: {kind: node, source: "v", transform: "negative"}
cells:
  - {sheet: S, cell: A1, kind: formula, expr: "v_neg", period: "2025-12-31"}
""",
        encoding="utf-8",
    )
    parsed = {
        "nodes": {
            "v": [
                {"period": "2025-12-31", "scope": "consolidated", "currency": "HKD", "value": value}
            ]
        },
        "raw_rows": [],
    }
    wb = openpyxl.Workbook()
    wb.active.title = "S"
    template = tmp_path / "t.xlsx"
    wb.save(template)
    out = tmp_path / "out.xlsx"
    fill_template(parsed, load_template_profile(profile_path), template, out)
    assert openpyxl.load_workbook(out)["S"]["A1"].value == expected


def test_profile_rejects_invalid_transform_and_optional_type(tmp_path):
    bad_transform = dict(PROFILE)
    bad_transform["cells"] = [
        {
            "sheet": "BSinput",
            "cell": "D7",
            "kind": "node",
            "source": "revenue",
            "transform": "unknown",
        }
    ]
    with pytest.raises(SpreadingProfileError, match="transform"):
        load_template_profile(_write_profile(tmp_path, bad_transform))

    bad_optional = dict(PROFILE)
    bad_optional["cells"] = [
        {
            "sheet": "BSinput",
            "cell": "D7",
            "kind": "node",
            "source": "revenue",
            "optional": "yes",
        }
    ]
    with pytest.raises(SpreadingProfileError, match="布尔值"):
        load_template_profile(_write_profile(tmp_path, bad_optional))


def test_fill_template_transform_qualifiers_variables_and_optional(tmp_path):
    import openpyxl

    profile_data = {
        "template_id": "demo_advanced",
        "version": "1",
        "value_scale": 0.1,
        "variables": {
            "cost": {"kind": "raw_label", "source": "Cost of sales", "transform": "abs"},
            "other": {"kind": "raw_label", "source": "Other adjustments", "optional": True},
        },
        "cells": [
            {
                "sheet": "Data",
                "cell": "A1",
                "kind": "raw_label",
                "source": "Finance costs",
                "page": 7,
                "occurrence": 1,
                "transform": "negate",
                "period": "2025-12-31",
            },
            {
                "sheet": "Data",
                "cell": "A2",
                "kind": "raw_label",
                "source": "Finance costs",
                "page": 14,
                "occurrence": 1,
                "period": "2025-12-31",
            },
            {
                "sheet": "Data",
                "cell": "A3",
                "kind": "formula",
                "expr": "cost + other",
                "period": "2025-12-31",
            },
            {
                "sheet": "Data",
                "cell": "A4",
                "kind": "raw_label",
                "source": "Missing line",
                "optional": True,
                "period": "2025-12-31",
            },
        ],
    }
    profile = load_template_profile(_write_profile(tmp_path, profile_data))
    template = tmp_path / "template.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Data"
    ws["A4"] = "keep-me"
    wb.save(template)

    base = {"periods": ["2025-12-31"], "scope": "consolidated", "currency": "HKD", "unit": 1}
    parsed = {
        "nodes": {},
        "raw_rows": [
            {**base, "label": "Finance costs", "raw_values": ["(501,206)"], "page": 7},
            {**base, "label": "Finance costs", "raw_values": ["501,206"], "page": 14},
            {**base, "label": "Cost of sales", "raw_values": ["(4,884,339)"], "page": 7},
        ],
    }
    out = tmp_path / "filled.xlsx"
    result = fill_template(parsed, profile, template, out)
    assert result["filled_cells"] == ["Data!A1", "Data!A2", "Data!A3"]

    filled = openpyxl.load_workbook(out, data_only=False)["Data"]
    assert filled["A1"].value == pytest.approx(50120.6)
    assert filled["A2"].value == pytest.approx(50120.6)
    assert filled["A3"].value == pytest.approx(488433.9)
    assert filled["A4"].value == "keep-me"


def test_raw_label_duplicate_without_qualifier_is_rejected(tmp_path):
    import openpyxl

    profile_data = {
        "template_id": "demo_duplicate",
        "version": "1",
        "cells": [
            {
                "sheet": "Data",
                "cell": "A1",
                "kind": "raw_label",
                "source": "Finance costs",
                "period": "2025-12-31",
            }
        ],
    }
    profile = load_template_profile(_write_profile(tmp_path, profile_data))
    template = tmp_path / "template.xlsx"
    wb = openpyxl.Workbook()
    wb.active.title = "Data"
    wb.save(template)
    base = {"periods": ["2025-12-31"], "scope": "consolidated", "currency": "HKD", "unit": 1}
    parsed = {
        "nodes": {},
        "raw_rows": [
            {**base, "label": "Finance costs", "raw_values": ["(501,206)"], "page": 7},
            {**base, "label": "Finance costs", "raw_values": ["501,206"], "page": 14},
        ],
    }
    with pytest.raises(SpreadingFillError, match="不唯一"):
        fill_template(parsed, profile, template, tmp_path / "out.xlsx")


def test_rating_spreading_profile_loads():
    path = (
        Path(__file__).resolve().parents[1] / "spreading/profiles/rating_spreading_template_v1.yaml"
    )
    profile = load_template_profile(path)
    assert profile.template_id == "rating_spreading_template_v1"
    assert profile.version == "1"
    assert profile.value_scale == 0.001
    assert len(profile.cells) == 384
    assert len(profile.variables) == 446
    assert sum(1 for cell in profile.cells if cell.kind == "ignore") == 142
    import re

    for cell in profile.cells:
        if cell.kind == "formula":
            symbols = set(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", cell.expr or ""))
            assert symbols <= set(profile.variables), (
                cell.sheet,
                cell.cell,
                symbols - set(profile.variables),
            )
    assert sum(1 for cell in profile.cells if cell.kind == "raw_label") == 0
    assert sum(1 for spec in profile.variables.values() if spec.kind == "raw_label") == 0
    company_prefix = re.compile(r"(^|_)(gz|cd|jd|mtr|hld|crl|byd|boc|ccb)(_|$)")
    assert not [name for name in profile.variables if company_prefix.search(name)]
    for spec in profile.variables.values():
        assert spec.kind == "node"
        assert spec.page is None and spec.occurrence is None
    assert profile.variables["capex_abs"].source == "capex"
    assert profile.variables["capex_abs"].transform == "abs"
    cells = {(cell.sheet, cell.cell): cell for cell in profile.cells}
    assert "due_from_ultimate_holding_company" in (cells[("BSinput", "D28")].expr or "")
    assert cells[("BSinput", "D65")].kind == "ignore"
    assert cells[("BSinput", "D66")].kind == "ignore"
    assert "provisions_opt" not in (cells[("BSinput", "D106")].expr or "")
    assert "provisions_opt" in (cells[("BSinput", "D123")].expr or "")
    assert cells[("BSinput", "D36")].kind == "ignore"
    assert "amortized_cost_financial_assets_non_current_opt" in (
        cells[("BSinput", "D38")].expr or ""
    )
    assert "financial_assets_fvtp_non_current_opt" in (cells[("BSinput", "D39")].expr or "")
    assert "service_concession_receivables_opt" in (cells[("BSinput", "D43")].expr or "")
    assert "prepayments_and_other_receivables_opt" in (cells[("BSinput", "D45")].expr or "")
    assert "service_concession_receivables_current_opt" in (cells[("BSinput", "D56")].expr or "")
    assert "receivables_financing_opt" in (cells[("BSinput", "D56")].expr or "")
    assert cells[("BSinput", "D59")].kind == "ignore"
    assert cells[("BSinput", "D70")].kind == "ignore"
    assert "financial_assets_fvtp_current_opt" in (cells[("BSinput", "D71")].expr or "")
    assert "amortized_cost_financial_assets_current_opt" in (cells[("BSinput", "D72")].expr or "")
    assert "assets_held_for_sale_opt" not in (cells[("BSinput", "D75")].expr or "")
    assert "prepayments_opt" in (cells[("BSinput", "D76")].expr or "")
    assert "receivables_prepayments_and_other_receivables" in (cells[("BSinput", "D77")].expr or "")
    assert "assets_held_for_sale_opt" in (cells[("BSinput", "D78")].expr or "")
    assert "bank_borrowings_current_abs" in (cells[("BSinput", "D88")].expr or "")
    assert "lease_liabilities_current_abs" not in (cells[("BSinput", "D90")].expr or "")
    assert "lease_liabilities_current_abs" in (cells[("BSinput", "D91")].expr or "")
    assert "non_current_liab_due_1y_abs" in (cells[("BSinput", "D91")].expr or "")
    assert "other_payables_opt" in (cells[("BSinput", "D100")].expr or "")
    assert cells[("BSinput", "D104")].kind == "node"
    assert cells[("BSinput", "D104")].source == "accruals_and_other_payables"

    raw_label_vars = {name for name, spec in profile.variables.items() if spec.kind == "raw_label"}
    for coordinate in (
        "D43",
        "F43",
        "D45",
        "F45",
        "D76",
        "F76",
        "D77",
        "F77",
        "D88",
        "F88",
        "D90",
        "F90",
        "D91",
        "F91",
        "D100",
        "F100",
        "D104",
        "F104",
    ):
        cell = cells[("BSinput", coordinate)]
        if cell.kind == "formula":
            refs = set(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", cell.expr or ""))
        else:
            refs = {str(cell.source)} if cell.source else set()
        assert not (refs & raw_label_vars), (
            coordinate,
            sorted(refs & raw_label_vars),
        )


def test_rating_spreading_profile_fills_synthetic_inputs(tmp_path):
    import openpyxl

    path = (
        Path(__file__).resolve().parents[1] / "spreading/profiles/rating_spreading_template_v1.yaml"
    )
    profile = load_template_profile(path)
    template = tmp_path / "template.xlsx"
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for sheet in sorted({cell.sheet for cell in profile.cells}):
        wb.create_sheet(sheet)
    wb.save(template)

    node_ids = set(profile.required_nodes)
    for cell in profile.cells:
        if cell.kind == "node":
            node_ids.add(str(cell.source))
    for spec in profile.variables.values():
        if spec.kind == "node":
            node_ids.add(spec.source)
    for cell in profile.cells:
        if cell.kind == "formula":
            for name in referenced_names(cell.expr or str(cell.source)):
                if name not in profile.variables:
                    node_ids.add(name)
    nodes = {
        node_id: [
            {
                "period": period,
                "scope": "consolidated",
                "currency": "HKD",
                "value": 1_000_000,
            }
            for period in ("2025-12-31", "2024-12-31")
        ]
        for node_id in sorted(node_ids)
    }
    occurrences: dict[tuple[str, int], int] = {}
    for cell in profile.cells:
        if cell.kind == "raw_label" and not cell.optional:
            key = (str(cell.source), cell.page or 1)
            occurrences[key] = max(occurrences.get(key, 0), cell.occurrence or 1)
    for spec in profile.variables.values():
        if spec.kind == "raw_label" and not spec.optional:
            key = (spec.source, spec.page or 1)
            occurrences[key] = max(occurrences.get(key, 0), spec.occurrence or 1)

    raw_rows = []
    for (label, page), count in sorted(occurrences.items()):
        for index in range(count):
            raw_rows.append(
                {
                    "label": label,
                    "raw_values": ["1,000", "1,000"],
                    "periods": ["2025-12-31", "2024-12-31"],
                    "scope": "consolidated",
                    "currency": "HKD",
                    "unit": 1,
                    "page": page,
                    "line_no": index + 1,
                }
            )
    parsed = {"nodes": nodes, "raw_rows": raw_rows}
    result = fill_template(parsed, profile, template, tmp_path / "filled.xlsx")
    filled_cells = set(result["filled_cells"])
    assert "BSinput!D13" in filled_cells
    assert "BSinput!D101" in filled_cells
    assert "CFinput!E31" in filled_cells
    assert "BSinput!D7" not in filled_cells

    filled = openpyxl.load_workbook(tmp_path / "filled.xlsx", data_only=False)
    assert filled["BSinput"]["D13"].value == pytest.approx(2000.0)
    assert filled["BSinput"]["D65"].value is None
    assert filled["BSinput"]["D28"].value == pytest.approx(7000.0)
    assert filled["CFinput"]["E31"].value == pytest.approx(6000.0)


def test_rating_profile_rejects_misrouted_standard_row(tmp_path: Path) -> None:
    from finonto.spreading import SpreadingProfileError, load_template_profile

    path = (
        Path(__file__).resolve().parents[1] / "spreading/profiles/rating_spreading_template_v1.yaml"
    )
    bad = tmp_path / "profile.yaml"
    text = path.read_text(encoding="utf-8")
    text = text.replace(
        "{sheet: BSinput, cell: D21, kind: ignore, period: current}",
        '{sheet: BSinput, cell: D21, kind: node, source: "right_of_use_assets", period: current, optional: true}',
    )
    bad.write_text(text, encoding="utf-8")
    with pytest.raises(SpreadingProfileError, match="T001"):
        load_template_profile(bad)

    def with_expr(coordinate: str, expr: str) -> str:
        pattern = rf'(cell: {coordinate}, kind: formula, expr: ")[^"]*(")'
        return re.sub(pattern, lambda m: f"{m.group(1)}{expr}{m.group(2)}", text, count=1)

    text = path.read_text(encoding="utf-8")
    bad.write_text(with_expr("D34", "right_of_use_assets_opt"), encoding="utf-8")
    with pytest.raises(SpreadingProfileError, match="T011"):
        load_template_profile(bad)

    bad.write_text(with_expr("D72", "other_current_assets_opt"), encoding="utf-8")
    with pytest.raises(SpreadingProfileError, match="T012"):
        load_template_profile(bad)

    bad.write_text(with_expr("D88", "lease_liabilities_current_abs"), encoding="utf-8")
    with pytest.raises(SpreadingProfileError, match="T013"):
        load_template_profile(bad)

    bad.write_text(with_expr("D56", "other_current_assets_opt"), encoding="utf-8")
    with pytest.raises(SpreadingProfileError, match="T014"):
        load_template_profile(bad)

    bad.write_text(
        with_expr("D45", "amortized_cost_financial_assets_non_current_opt"), encoding="utf-8"
    )
    with pytest.raises(SpreadingProfileError, match="T015"):
        load_template_profile(bad)

    bad.write_text(with_expr("D45", "right_of_use_assets_opt"), encoding="utf-8")
    with pytest.raises(SpreadingProfileError, match="T016"):
        load_template_profile(bad)

    bad.write_text(with_expr("D38", "operating_concession_rights_opt"), encoding="utf-8")
    with pytest.raises(SpreadingProfileError, match="T017"):
        load_template_profile(bad)

    text = text.replace(
        "variables:\n",
        'variables:\n  raw_foo: {kind: raw_label, source: "Some Raw Label"}\n',
        1,
    )
    bad.write_text(with_expr("D43", "raw_foo"), encoding="utf-8")
    with pytest.raises(SpreadingProfileError, match="standard row 不得使用 raw_label"):
        load_template_profile(bad)


def test_profile_rejects_adjustment_variable(tmp_path):
    from finonto.spreading import SpreadingProfileError, load_template_profile

    data = {
        "template_id": "demo_spreading",
        "version": "1",
        "variables": {
            "agg_cost_opt": {"kind": "adjustment", "source": "agg_cost", "optional": True}
        },
        "cells": [
            {"sheet": "BSinput", "cell": "D7", "kind": "formula", "expr": "revenue + agg_cost_opt"},
        ],
    }
    with pytest.raises(SpreadingProfileError, match="模板 profile variable kind 非法"):
        load_template_profile(_write_profile(tmp_path, data))

    data["variables"] = {}
    data["cells"] = [
        {"sheet": "BSinput", "cell": "D7", "kind": "adjustment", "source": "agg_cost"},
    ]
    with pytest.raises(SpreadingProfileError, match="模板 profile 未知 cell kind"):
        load_template_profile(_write_profile(tmp_path, data))


def test_fill_template_adds_source_comment(tmp_path):
    import openpyxl

    profile = load_template_profile(_write_profile(tmp_path, PROFILE))
    template = tmp_path / "template.xlsx"
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    wb.create_sheet("BSinput")
    wb.save(template)
    parsed = {
        "nodes": {
            "revenue": [
                {
                    "period": "2025-12-31",
                    "scope": "consolidated",
                    "currency": "HKD",
                    "page": 42,
                    "quote": "REVENUE | 1,000",
                    "value": 1000,
                }
            ],
            "total_equity": [
                {
                    "period": "2025-12-31",
                    "scope": "consolidated",
                    "currency": "HKD",
                    "page": 43,
                    "quote": "EQUITY | 500",
                    "value": 500,
                }
            ],
        },
        "raw_rows": [
            {
                "label": "Receivables under service concession arrangements",
                "raw_values": ["100"],
                "periods": ["2025-12-31"],
                "scope": "consolidated",
                "currency": "HKD",
                "unit": 1,
                "page": 44,
                "quote": "Receivables under service concession arrangements | 100",
            }
        ],
    }
    out = tmp_path / "filled.xlsx"
    fill_template(parsed, profile, template, out)
    filled = openpyxl.load_workbook(out)["BSinput"]
    comment = filled["D7"].comment.text
    assert "node=revenue" in comment
    assert "page=42" in comment
    assert "REVENUE | 1,000" in comment
    assert "raw_label=" in filled["D8"].comment.text
    assert "TEMPLATE NOTE=" in filled["D8"].comment.text


def test_rating_profile_taxonomy_rejects_wrong_section_source(tmp_path: Path) -> None:
    from finonto.spreading import SpreadingProfileError, load_template_profile

    path = (
        Path(__file__).resolve().parents[1] / "spreading/profiles/rating_spreading_template_v1.yaml"
    )
    bad = tmp_path / "profile.yaml"
    text = path.read_text(encoding="utf-8")
    text = re.sub(
        r'(cell: D38, kind: formula, expr: ")[^"]*(")',
        r"\1restricted_cash\2",
        text,
        count=1,
    )
    bad.write_text(text, encoding="utf-8")
    with pytest.raises(SpreadingProfileError, match="模板分類本體"):
        load_template_profile(bad)

    text = path.read_text(encoding="utf-8").replace(
        'optional: true, note: "因模板冻结且无专用行，按正确小节归入自订行（非专用科目行）"',
        "optional: true",
        1,
    )
    bad.write_text(text, encoding="utf-8")
    with pytest.raises(SpreadingProfileError, match="缺少 note"):
        load_template_profile(bad)


def test_provenance_comment_summarizes_source_pages(tmp_path):
    import openpyxl

    data = {
        "template_id": "demo_spreading",
        "version": "1",
        "cells": [
            {"sheet": "BSinput", "cell": "D7", "kind": "formula", "expr": "revenue + total_equity"},
        ],
    }
    profile = load_template_profile(_write_profile(tmp_path, data))
    template = tmp_path / "template.xlsx"
    wb = openpyxl.Workbook()
    wb.active.title = "BSinput"
    wb.save(template)
    parsed = {
        "nodes": {
            "revenue": [
                {
                    "period": "2025-12-31",
                    "scope": "consolidated",
                    "currency": "HKD",
                    "page": 42,
                    "quote": "REVENUE | 1,000",
                    "value": 1000,
                }
            ],
            "total_equity": [
                {
                    "period": "2025-12-31",
                    "scope": "consolidated",
                    "currency": "HKD",
                    "page": 43,
                    "quote": "EQUITY | 500",
                    "value": 500,
                }
            ],
        }
    }
    out = tmp_path / "filled.xlsx"
    fill_template(parsed, profile, template, out)
    comment = openpyxl.load_workbook(out)["BSinput"]["D7"].comment.text
    assert comment.startswith("FINONTO SOURCE\nsource_pages=42,43\n")
    assert "node=revenue" in comment and "node=total_equity" in comment


def test_optional_zero_without_sources_has_no_comment(tmp_path):
    import openpyxl

    data = {
        "template_id": "demo_spreading",
        "version": "1",
        "variables": {
            "missing_opt": {"kind": "node", "source": "missing_node", "optional": True},
        },
        "cells": [
            {
                "sheet": "BSinput",
                "cell": "D7",
                "kind": "formula",
                "expr": "missing_opt + 0",
                "optional": True,
                "note": "自订行",
            },
            {
                "sheet": "BSinput",
                "cell": "D8",
                "kind": "formula",
                "expr": "zero_node_opt + 0",
                "optional": True,
                "note": "自订行",
            },
        ],
    }
    profile = load_template_profile(_write_profile(tmp_path, data))
    template = tmp_path / "template.xlsx"
    wb = openpyxl.Workbook()
    wb.active.title = "BSinput"
    wb.save(template)
    parsed = {
        "nodes": {
            "zero_node": [
                {
                    "period": "2025-12-31",
                    "scope": "consolidated",
                    "currency": "HKD",
                    "page": 42,
                    "quote": "ZERO | 0",
                    "value": 0,
                }
            ]
        }
    }
    data["variables"]["zero_node_opt"] = {"kind": "node", "source": "zero_node", "optional": True}
    profile = load_template_profile(_write_profile(tmp_path, data))
    out = tmp_path / "filled.xlsx"
    fill_template(parsed, profile, template, out)
    filled = openpyxl.load_workbook(out)["BSinput"]
    assert filled["D7"].value == 0
    assert filled["D7"].comment is None
    assert filled["D8"].comment is not None
    assert "TEMPLATE NOTE=" in filled["D8"].comment.text

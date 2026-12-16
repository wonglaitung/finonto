from __future__ import annotations

import argparse
import sys
from contextlib import suppress
from pathlib import Path
from typing import Any

import openpyxl
import yaml
from openpyxl.utils import get_column_letter, range_boundaries

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _coordinates(item: dict[str, Any]) -> list[str]:
    if "cell" in item:
        return [str(item["cell"]).replace("$", "").upper()]
    if "range" in item:
        ref = str(item["range"]).replace("$", "").upper()
        min_col, min_row, max_col, max_row = range_boundaries(ref)
        min_col = min_col or 1
        min_row = min_row or 1
        max_col = max_col or min_col
        max_row = max_row or min_row
        return [
            f"{get_column_letter(col)}{row}"
            for row in range(min_row, max_row + 1)
            for col in range(min_col, max_col + 1)
        ]
    raise ValueError("repair 条目需要 cell 或 range")


def load_repair(path: str | Path) -> dict[str, Any]:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("overrides"), list):
        raise ValueError("repair profile 需要 overrides 列表")
    return data


def apply_repair(workbook: str | Path, repair: dict[str, Any], out: str | Path) -> int:
    wb = openpyxl.load_workbook(workbook)
    changed = 0
    for item in repair["overrides"]:
        sheet = str(item["sheet"])
        if sheet not in wb.sheetnames:
            raise ValueError(f"repair 引用了不存在的 sheet: {sheet}")
        for coordinate in _coordinates(item):
            wb[sheet][coordinate] = item.get("formula")
            changed += 1
    with suppress(AttributeError):
        wb.calculation.fullCalcOnLoad = True
    out_path = Path(out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out_path)
    return changed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="从空白模板生成修复版 Spreading 模板")
    parser.add_argument("workbook", help="原始空白 xlsx 模板")
    parser.add_argument("--repair", required=True, help="模板修复 profile YAML")
    parser.add_argument("--out", required=True, help="修复后 xlsx 输出路径")
    args = parser.parse_args(argv)
    try:
        repair = load_repair(args.repair)
        changed = apply_repair(args.workbook, repair, args.out)
    except (OSError, ValueError) as exc:
        print(f"repair-template FAIL: {exc}", file=sys.stderr)
        return 1
    print(f"repair: {repair['template_id']} -> {args.out} ({changed} cells)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

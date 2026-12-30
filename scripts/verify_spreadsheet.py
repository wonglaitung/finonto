from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from finonto.periods import parse_period_map  # noqa: E402
from finonto.spreadsheet import (  # noqa: E402
    parse_check_spec,
    require_balanced,
    validate_workbook,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="独立验证 Excel 模板公式、checking 行和公式保留情况"
    )
    parser.add_argument("workbook", help="待验证的 xlsx 文件")
    parser.add_argument(
        "--check",
        action="append",
        default=[],
        help="checking cell，格式 SHEET!CELL[=EXPECTED]；可重复",
    )
    parser.add_argument(
        "--auto-check",
        action="store_true",
        help="未提供 --check 时自动扫描前 10 行含 check 标签的 checking 行",
    )
    parser.add_argument("--template", help="原始模板 xlsx，用于比较公式是否被覆盖")
    parser.add_argument("--parsed", help="parsed.json，用于外部总额/跨表对账")
    parser.add_argument("--reconciliation", help="reconciliation spec YAML")
    parser.add_argument("--value-scale", type=float, help="覆盖 spec 的 value_scale")
    parser.add_argument(
        "--period-map", nargs="*", help="期间槽绑定，如 current=2026-12-31 prior=2025-12-31"
    )
    parser.add_argument(
        "--require-ok", action="store_true", help="未平帐/稽核失败时以非零退出码拒绝交付"
    )
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    args = parser.parse_args(argv)

    checks = tuple(parse_check_spec(item) for item in args.check)
    result = validate_workbook(
        args.workbook,
        checks,
        template_path=args.template,
        auto_checks=args.auto_check or not checks,
        parsed=json.loads(Path(args.parsed).read_text(encoding="utf-8")) if args.parsed else None,
        reconciliation=args.reconciliation,
        value_scale=args.value_scale,
        period_map=parse_period_map(args.period_map),
    )
    if args.require_ok:
        require_balanced(result)
    if args.json:
        print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2, sort_keys=True))
    else:
        print(f"workbook: {result.workbook}")
        print(f"formulas: {result.formula_count} (evaluated {result.evaluated_formula_count})")
        for check in result.checks:
            status = "PASS" if check.passed else "FAIL"
            print(f"  [{status}] {check.sheet}!{check.cell}: {check.detail}")
        for issue in result.formula_issues:
            print(
                f"  [FORMULA:{issue.category}] {issue.sheet}!{issue.cell}: {issue.formula} -> {issue.error}"
            )
        for diff in result.formula_diffs:
            print(
                f"  [DIFF] {diff.sheet}!{diff.cell}: {diff.template_formula!r} -> "
                f"{diff.workbook_formula!r}"
            )
        for item in result.reconciliations:
            status = "PASS" if item.passed else "FAIL"
            print(f"  [{status}] {item.id} {item.sheet}!{item.cell}: {item.detail}")
        for source_issue in result.source_issues:
            print(f"  [SOURCE:{source_issue.kind}] {source_issue.node}: {source_issue.detail}")
        print("OK" if result.ok else "NOT OK")
    return 0 if result.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

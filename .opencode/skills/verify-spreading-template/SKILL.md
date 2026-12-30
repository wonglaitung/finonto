---
name: verify-spreading-template
description: "独立验证已填写的 Spreading Excel 模板：重算公式、检查 checking 行、发现公式错误和被覆盖的模板公式。Use when 模板填写后需要单独验数，或随时检查任意 filled.xlsx 的模板公式与 checking 行。"
---

# Verify a Spreading Template Workbook

Goal: **filled workbook → independent check of formulas, checking rows, and formula preservation**.

This skill is read-only: it never edits the workbook, never re-parses PDFs, and never changes the template profile.

## Hard rules

- Do not trust cached formula values from `openpyxl`; evaluate formula cells recursively.
- Do not overwrite or silently fix template formulas. Report changed/missing formulas separately.
- Any non-zero checking cell or failed reconciliation is a failure. Do not call a workbook validated just because it opens. Run with `--require-ok` whenever the result gates a delivery: `require_balanced()` raises `SpreadsheetBalanceError` listing the exact failing checks/reconciliations and returns a non-zero exit code.
- Distinguish **template/data issues** from **fill issues**: missing inputs, blank required rows, legacy `[1]` external links, `#REF!`, and unsupported formulas are all reported as issues.
- Treat `validation.ok=false` as a stop signal; report exact sheet/cell values before proceeding.
- Passing template checks only proves arithmetic/formula integrity, not line/section classification. A reference Checking workbook's H annotations are review aids, not automatic truth; inconsistent notes/formulas must be reported as pending, not silently copied or patched.
- Pending classification items must be explained in Chinese (current placement reason, difference/impact, confirmation question/options) rather than forced into the template.

## Command

From repository root:

```bash
python scripts/verify_spreadsheet.py <filled.xlsx> \
  --template <original_template.xlsx> \
  --auto-check --require-ok --json
```

`--require-ok` refuses delivery when any checking cell, reconciliation, formula issue/diff or source issue fails. `--auto-check` scans the first 10 rows for cells containing `check` in the label and evaluates formula cells in that row. For explicit checks:

```bash
python scripts/verify_spreadsheet.py <filled.xlsx> \
  --template <original_template.xlsx> \
  --check BSinput!D1=0 --check BSinput!F1=0 \
  --check PLinput!D1=0 --check PLinput!F1=0 \
  --check CFinput!E1=0 --check CFinput!G1=0 --json
```

Arguments:

- `workbook`: filled `.xlsx`.
- `--template`: original/blank template `.xlsx`; compares all formula cells for missing or changed formulas.
- `--check SHEET!CELL[=EXPECTED]`: explicit checking cells; repeatable; default expected `0`.
- `--auto-check`: discover checking rows automatically when no `--check` is provided.
- `--require-ok`: exit non-zero via `require_balanced()` when the workbook is not balanced (any failed checking, reconciliation, formula issue/diff or source issue); use it as the delivery gate before producing a confirmation draft.
- `--json`: machine-readable output.
- `--parsed <parsed.json>` + `--reconciliation <spec.yaml>`: run external total tie-out, cross-statement articulation and source completeness/duplicate checks. Use `--value-scale` when the report template uses a different scale than the spec default, and `--period-map current=... prior=...` matching `fill-template` when the report uses non-default fiscal-year period slots.

Exit code `0` only when all checks pass, no formula issues occur, and no template formulas were changed or removed.

## What is checked

- Recursive formula evaluation for the template formula subset: cell/range references, arithmetic, comparisons, `SUM`, `IF`, `ISBLANK`, `CONCATENATE`, `CONCAT`, `LEN`, `LEFT`, `ROUND`, `MAX`, `MIN`, and basic date functions.
- External workbook prefix handling: `[1]` is treated as a local sheet reference when possible; formulas that still fail are reported.
- Formula issue categories: `ref_error`, `external_ref`, `unsupported_name`, `division_zero`, `unsupported_formula`, `formula_eval`.
- Formula cells count and evaluated count.
- Formula diffs against `--template`: any template formula missing or changed in the filled workbook.
- Checking cell results against expected values.
- Reconciliation results: cell-to-parsed-node tie-out, cell-to-cell articulation, missing source comments and duplicate source usage.

For formulas outside the supported subset, report the formula issue and fall back to manual Excel/LibreOffice inspection; do not silently mark it passed.

## Report to the user

Report:

1. Workbook path and whether a template baseline was supplied.
2. Each checking cell: actual value and pass/fail.
3. Count and details of formula errors.
4. Count and details of formula diffs (if template supplied).
5. Verdict: validated or blocked; identify whether failures are caused by missing inputs, template formula issues, or fill/profile issues.

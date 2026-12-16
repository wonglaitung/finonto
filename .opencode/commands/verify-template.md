---
description: Independently verify a filled Spreading Excel template's formulas, checking rows and formula preservation.
agent: build
---

Use the `verify-spreading-template` skill. Inputs: $ARGUMENTS

1. If arguments are empty, ask for the filled `.xlsx` and optionally the original/blank template `.xlsx`.
2. Run:
   ```bash
   python scripts/verify_spreadsheet.py <filled.xlsx> --template <template.xlsx> --auto-check --json
   ```
3. If the workbook has known checking cells, run explicit `--check SHEET!CELL=0` arguments instead of/in addition to auto-check.
4. Report every non-zero checking cell, formula issue, and formula diff. State whether each failure is due to missing inputs, template formula problems (e.g. `#REF!`/legacy external links), or profile/fill issues.
5. Do not edit the workbook or profile in this command; stop with a clear verdict.

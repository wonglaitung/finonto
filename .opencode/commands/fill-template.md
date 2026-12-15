---
description: Fill a Spreading Excel template from a parsed report and template profile via the fill-spreading-template skill.
agent: build
---

Use the `fill-spreading-template` skill. Inputs: $ARGUMENTS

1. If arguments are empty, ask for `parsed.json`, template profile YAML and empty `.xlsx` template.
2. Run `fill-template ... --check --json` first. Show missing nodes/raw labels/cells and stop at the coverage gate; never parse the PDF again or modify ontology.
3. If preflight passes, fill the workbook with `fill-template ... --template ... --out ...` after the profile gate. Keep template formulas and `value_scale`.
4. Use the `question` tool for profile, coverage and output gates. If fields are missing, return to `parse-financial-report` or fix the profile; do not reuse old template values.
5. Report: input parsed JSON, template/profile IDs, preflight result, output workbook path, filled cells, gates confirmed, and any formula/check issues.

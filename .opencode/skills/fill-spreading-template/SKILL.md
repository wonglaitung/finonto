---
name: fill-spreading-template
description: "消费 FinOnto parsed.json、模板 profile 与空 Excel 模板，填写 Spreading 工作簿并做覆盖/公式检查。Use when 已经有解析后的财报 JSON，需要填充模板、检查缺失字段或自定义模板映射。"
---

# Fill a Spreading Template

Goal: **parsed.json + template profile + empty workbook → filled workbook + fill report**. This skill never parses PDFs and never modifies ontology.

Run from the repository root.

## Hard rules

- Do not re-parse PDFs or re-extract numbers here; consume `parsed.json` only.
- Do not guess missing values, reuse old template numbers, or silently overwrite formulas.
- The current shared profile has **0 `raw_label` variables/cells and 0 `required_raw_labels`**; it uses only `node`/`formula`/`constant`/`ignore` and maps template-specific CF terms as ontology nodes via `@section-also` + formulas. `raw_label` remains an engine capability only for `custom`/`aggregate` rows and must not be reintroduced for standard rows. Template-specific sheet/row/cell layout lives only in the template profile; never put it in ontology. Profiles are keyed by template/version and reused across issuers; issuer differences stay in `parsed.json` and explicit coverage items.
- **No issuer/company-specific overrides in profiles**: never add `gz_`/`cd_`/`jd_`-style report-specific variables, page-isolated overrides, or report-specific `raw_label` mappings for standard statement rows. `kind: standard` rows must use ontology node sources only; only `kind: custom` rows and explicit `kind: aggregate` template-specific splits/aggregations may use `raw_label`/formula mappings, and aggregate rows require a note. `load_template_profile` hard-rejects raw_label sources on standard rows. If a colleague's H-column convention conflicts with the generic mapping, record it as `pending` in the confirmation copy rather than forcing it through profile `raw_label`.
- `load_template_profile` hard-checks template classification from `spreading/template_taxonomy/*.yaml` and standard-row/section semantics from `spreading/template_rules/*.yaml`; a forbidden mapping is a profile error, not a reason to change ontology or `rules/rules.yaml`. Move the node to an appropriate custom/dedicated row.
- Template taxonomy/rules are maintained human/AI configuration, not self-proving ground truth: loader PASS only means profile matches the taxonomy. A human must review taxonomy sections/rows against template labels or colleague golden before treating it as approved.
- Profile uses `current`/`prior` period slots (`DEFAULT_PERIOD_SLOTS` = 2025-12-31/2024-12-31). For a different fiscal year (e.g. 2026), bind explicitly with `--period-map current=2026-12-31 prior=2025-12-31` on both `fill-template` and `verify_spreadsheet.py`. Do not silently reuse default periods; if the template unit differs, confirm a profile with matching `value_scale`.
- Run coverage preflight before filling. If it fails, stop and ask; do not produce a partially filled file as final.
- `optional` is only for genuinely absent industry-specific/optional rows; never mark unmapped standard statement rows optional just to pass coverage. After filling, run `verify-spreading-template` with `--require-ok` on the production filled workbook (`require_balanced` raises `SpreadsheetBalanceError` with the exact failing checks/reconciliations). Any non-zero checking cell or failed reconciliation is a stop signal: never produce a confirmation draft from an unbalanced fill. Known unresolved local convention differences must be declared with `pending` in `spreading/template_rules/local_reports.yaml` (locking the exact expected failure set against regressions), never silently shipped. Coverage passing is not proof that the template balances.
- Keep existing template formulas and set full recalculation on open.
- Stop and ask at each human gate with `question`; never infer approval from silence.

## Mandatory human gates

1. **Profile gate** — show `template_id`, `version`, `value_scale`, period columns, `required_nodes`, `required_raw_labels` and cell kinds; confirm the `--period-map` binding for the report's fiscal years (and `value_scale` if unit differs), then ask the user to confirm the template/profile/period-map triple.
2. **Taxonomy gate** — show taxonomy file/version and the rows/custom rows used by this report; state that AI-drafted taxonomy is not ground truth, ask the user to confirm its section/row semantics against the template labels or colleague golden; keep unconfirmed rows `pending` rather than forcing a mapping.
3. **Coverage gate** — run preflight and show `missing_nodes`, `missing_raw_labels`, `missing_cells`. Ask: `back to A / edit profile / cancel`. If missing fields are real gaps, return to `parse-financial-report`; do not fill blanks or old values.
4. **Output gate** — after filling, show output path and filled cell count; ask the user to inspect template formulas/checking rows and confirm whether any formula failure is a profile mapping issue or a source-data issue.

## Main flow

1. Confirm three inputs: `reports/<issuer>_parsed/parsed.json`, template profile YAML, and empty `.xlsx` template. If the blank workbook has legacy external links, `#REF!`, unused third-period or ratio-sheet formulas, generate a repaired copy first with `python scripts/repair_spreadsheet_template.py <blank.xlsx> --repair spreading/template_repairs/rating_spreading_template_v2.yaml --out <repaired.xlsx>` and use that copy as the template for both fill and verification. Run **Profile gate** and **Taxonomy gate**.
2. Check coverage without writing:
   ```bash
   python -m finonto fill-template reports/<issuer>_parsed/parsed.json \
     --profile spreading/profiles/<template>.yaml --check \
     --period-map current=2026-12-31 prior=2025-12-31 --json
   ```
   If `ok=false`, run **Coverage gate** and stop.
3. Fill the workbook:
   ```bash
   mkdir -p reports/<issuer>_spread
   python -m finonto fill-template reports/<issuer>_parsed/parsed.json \
     --profile spreading/profiles/<template>.yaml \
     --template <template.xlsx> \
     --period-map current=2026-12-31 prior=2025-12-31 \
     --out reports/<issuer>_spread/filled.xlsx
   ```
   `fill-template` accepts `--period-map current=... prior=...` and resolves period slots in both cells and `period_columns`; `verify_spreadsheet.py` must use the same `--period-map` for reconciliation. The engine writes `node` / `raw_label` / `formula` / `constant` cells, skips `ignore`, applies `value_scale`, and refuses when preflight fails. `.adjustments.yaml` sidecars and `kind: adjustment` variables are hard-rejected by `load_document` / `load_template_profile`; template-specific CF aggregates must be modeled as ontology nodes bound via `@section-also <sec>` on fixture rows and referenced by profile formulas (see `spreading/template_rules/cf_context.yaml`).
Every filled cell carries an Excel comment starting with `FINONTO SOURCE` (page, node/raw label, quote) for manual review. Do not remove or overwrite these comments.

4. Run reconciliation with `verify_spreadsheet.py <filled.xlsx> --template <template.xlsx> --parsed <parsed.json> --reconciliation spreading/template_rules/rating_spreading_template_v1.reconciliation.yaml --period-map current=2026-12-31 prior=2025-12-31 --auto-check --json` (use the same `--period-map` as fill; add `--value-scale` when the template unit differs). It must show external totals, articulation and source completeness/duplicates passing. Then run the independent verification skill `verify-spreading-template` (`python scripts/verify_spreadsheet.py <filled.xlsx> --template <template.xlsx> --auto-check --json`) to check checking rows, formula errors and formula preservation. If a check fails because of missing inputs, return to `parse-financial-report`, fix the profile mapping, or record template formula issues; never patch ontology for a template-only row.
5. Write `fill-report.md` recording template/profile IDs, value_scale, preflight result, filled cells, verification result and unresolved formula checks.

## Reference checking workbook and pending confirmations

- When the user supplies a colleague/reference Checking workbook, copy its annotation column (including the H column on matching sheets) into a separate confirmation copy only; never overwrite a production-filled workbook. Keep the original source comments/formulas.
- When a reference `H` cell says `OK`, append the confirmed/checked number from the adjacent checked value column (for example `OK 1,492,702`). Convert reference formulas and notes to readable text (for example prefix `FORMULA: `) so they do not create reciprocal Excel formula errors.
- Reference Checking files are review aids, not ground truth. If their formulas/annotations are partial or inconsistent with a source statement, mark the item `pending` rather than copying blindly.
- For each pending item write a Chinese analysis: the current placement and why, the difference/impact, the question/options to confirm, and source evidence. Put it in a `Confirmation` sheet and append concise Chinese notes to affected cell comments; mark affected cells for visibility.
- Do not move classification/splitting conventions into AGENTS or shared rules as company-specific facts; generalize the lesson into taxonomy/reconciliation rules and keep case-specific rows/values in `reports/`.

## Profile shape reminder

```yaml
template_id: example
version: "1"
value_scale: 0.001
required_nodes: [revenue, total_equity]
required_raw_labels:
  - {label: "Receivables under service concession arrangements", period: "2025-12-31"}
variables:
  cost_of_sales: {kind: raw_label, source: "Cost of sales", page: 7, transform: "abs"}
  other_adjustment: {kind: raw_label, source: "Other adjustments", optional: true}
cells:
  - {sheet: BSinput, cell: D7, kind: node, source: revenue, period: "2025-12-31"}
  - {sheet: BSinput, cell: D8, kind: raw_label, source: "Receivables under service concession arrangements", period: "2025-12-31", page: 9, occurrence: 1}
  - {sheet: BSinput, cell: D13, kind: node, source: property_plant_and_equipment, period: "2025-12-31", note: "因模板冻结且无专用行，按正确小节归入自订行（非专用科目行）"}
  - {sheet: CFinput, cell: E4, kind: formula, expr: "operating_cash_flow - capex", period: "2025-12-31"}
  - {sheet: CFinput, cell: E5, kind: formula, expr: "cost_of_sales + other_adjustment", period: "2025-12-31"}
  - {sheet: CFinput, cell: E6, kind: constant, value: 7}
  - {sheet: CFinput, cell: E7, kind: raw_label, source: "Missing line", optional: true}
  - {sheet: CFinput, cell: E8, kind: ignore}
```

`page`/`occurrence` disambiguate duplicate raw labels; `transform` is `none`/`negate`/`abs`/`positive`/`negative`/`negative_abs`; `optional` cells skip writing when missing. Formula symbols may reference ontology nodes or profile `variables`. `note` is rendered into the filled cell comment as `TEMPLATE NOTE=...`; use it whenever a frozen template has no dedicated row and the value must sit in a custom row within the correct section.

## Report to the user

State: parsed input, template/profile IDs, preflight result, output workbook path, filled cells, gate confirmations, and any missing fields/formula issues. Do not claim ontology changes.

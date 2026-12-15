---
name: analyze-cash-flow
description: "基于 A 产出的 parsed.json 与显式假设生成现金流预测报告；不重新解析 PDF、不读 Spreading 模板、不改 ontology。Use when 已有 parsed.json，需要现金流情景、敏感性或 report.md。"
---

# Analyze Cash Flow

Goal: **parsed.json + explicit assumptions → one cash-flow forecast report folder** (`report.md` + scenario output). Consume A's parsed result; never re-parse PDF or touch a template.

Run from the repository root.

## Hard rules

- Do not re-extract numbers from PDFs; use `parsed.json`.
- Assumptions come from the user; the model must not choose or change `growth`, `capex_ratio`, `debt_repayment`, `years` or optional parameters.
- Do not read Spreading templates or modify ontology here.
- Report only arithmetic over the parsed history; missing fields stay missing and are shown, not guessed.
- Stop and ask at human gates with `question`; never infer approval from silence.

## Mandatory human gates

1. **Assumptions gate** — show the assumption values from the JSON and ask the user to confirm before generating. If the user chooses `修改`, ask for new values; do not infer them.
2. **Finding gate** — after generation, show fired rules/missing fields and ask whether each is `extraction artifact` (return to A) or `issuer disclosure` (keep/explain). Do not edit source data in this skill.

## Main flow

1. Copy/edit the assumptions JSON and run **Assumptions gate**:
   ```bash
   mkdir -p reports
   cp .opencode/skills/analyze-cash-flow/assumptions.example.json reports/assumptions.json
   ```
2. Generate the report from A's `parsed.json`:
   ```bash
   python -m finonto forecast-report reports/<issuer>_parsed/parsed.json \
     --assumptions reports/assumptions.json \
     --out reports/<issuer>_forecast
   ```
   If A saved a check-source JSON, add `--source-check reports/<issuer>_parsed/source_check.json`; otherwise the report marks source verification as not attached.
3. Read `reports/<issuer>_forecast/report.md`: historical base, assumptions, scenarios, sensitivity, findings, analyst checklist.
4. Run **Finding gate**. If the user classifies a finding as an extraction problem, return to `parse-financial-report`; if it is an issuer disclosure, keep and explain it.
5. Report to the user: parsed input, assumptions, report folder, key cash-flow numbers, fired rules and classifications, and that no template/ontology changes were made.

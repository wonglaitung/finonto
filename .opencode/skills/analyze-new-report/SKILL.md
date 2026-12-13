---
name: analyze-new-report
description: "Use when analyzing one financial report PDF as a personal cash-flow tool. Produces a verified report folder with page-quoted evidence and explicit assumptions. Triggers: 分析年报, 季报, 现金流预测, finonto report, 新财报."
---

# Analyze a New Financial Report

Run from the repository root. Goal: **one PDF + explicit assumptions → one folder containing a verified cash-flow forecast report**. The tool is personal and local; do not modify `../financial_analysis`.

## Hard rules

- Never invent a number. Every row needs `@page` and a quote line; without them `G001` drops the value.
- Assumptions come from the user, not from the model. Use the template; edit values explicitly.
- One report = one output folder. Keep drafts and evidence there, not in the repo.
- Do not combine currencies or apply FX conversion.
- Do not promote a report into `fixtures/real/` unless the user explicitly asks.

## Mandatory human decision gates

This skill is AI-in-the-loop, not autonomous. A passing `check-source` verifies **what was transcribed**, not **what should have been transcribed**. Stop and ask the user at every gate with the `question` tool (plain chat only as fallback) and wait; never infer approval from silence.

1. **Assumptions gate** — before generating anything, show the assumption values (`growth`, `capex_ratio`, `debt_repayment`, `years`, optional fields) and ask the user to confirm. The model must not choose or change them.
2. **Coverage gate** — after drafting the fixture, show a coverage table for `finonto.forecast.NODE_FIELDS` plus derived fields (`free_cash_flow`, `interest_bearing_debt`, `cash_reconciliation_gap`). Mark each as `present` / `missing` / `not disclosed in this report`. Ask the user whether to add missing lines. Do **not** finalize a cash-flow-only fixture without explicit confirmation.
3. **Finding gate** — for every fired rule or missing critical field, classify it as `extraction artifact` or `issuer disclosure` and ask the user to choose `fix fixture` or `keep finding`. Never edit the fixture merely to silence a finding without approval.
4. **Promotion gate** — never write to `fixtures/real/`, change shared ontology/rules, or rebuild the baseline without a separate explicit user request.

If the user is not available, stop after the gate and deliver the draft; do not continue autonomously.

## Gate question templates

Use `question` at every gate. Put the evidence in the question text; make the options the concrete decisions. When the user picks `修改` / `指定补充`, ask a follow-up instead of inventing values.

Gate 1 — assumptions:

```json
{
  "questions": [{
    "question": "确认本次使用这组假设吗？growth=…, capex_ratio=…, debt_repayment=…, years=…",
    "header": "Gate 1 假设",
    "options": [
      {"label": "确认", "description": "按这组值生成报告"},
      {"label": "修改", "description": "我来给新值"},
      {"label": "取消", "description": "停止本次分析"}
    ]
  }]
}
```

Gate 2 — coverage (attach the coverage table above the question):

```json
{
  "questions": [{
    "question": "关键字段覆盖见表：missing=…, not disclosed=…。缺失项怎么处理？",
    "header": "Gate 2 覆盖",
    "options": [
      {"label": "按建议补齐", "description": "补表中可补的 missing 行后重跑"},
      {"label": "指定补充", "description": "我指定要补的字段或行"},
      {"label": "保持现状", "description": "接受不完整报告，继续生成"},
      {"label": "取消", "description": "停止本次分析"}
    ]
  }]
}
```

Gate 3 — finding (ask once per finding or missing critical field):

```json
{
  "questions": [{
    "question": "finding X：这是抽取问题还是发行人披露问题？",
    "header": "Gate 3 发现",
    "options": [
      {"label": "修夹具", "description": "确认是抄错/列错/汇率重复，修后重跑"},
      {"label": "保留发现", "description": "确认是真实披露或口径风险"},
      {"label": "我来定论", "description": "我写结论，你照此处理"}
    ]
  }]
}
```

Gate 4 — promotion:

```json
{
  "questions": [{
    "question": "是否把这份夹具晋升为共享资产（fixtures/real + golden + 测试）？",
    "header": "Gate 4 入库",
    "options": [
      {"label": "否，只交付报告", "description": "留在本地目录，不改仓库"},
      {"label": "是，走 /change", "description": "按错题回流流程改共享资产"},
      {"label": "取消", "description": "不交付也不入库"}
    ]
  }]
}
```

## Main flow

1. Copy the assumptions template and edit it, then run **Gate 1**:
   ```bash
   mkdir -p reports
   cp .opencode/skills/analyze-new-report/assumptions.example.json reports/assumptions.json
   ```
   Required: `growth`, `capex_ratio`, `debt_repayment`, `years`. Optional fields are enabled only when present. Show the values and get user confirmation before continuing.
2. If the report has a matching `../financial_analysis/specs` JSON, pass it with `--spec` for correct `currency/unit`. Otherwise check the report header before trusting defaults.
3. Generate the report:
   ```bash
   python -m finonto report <pdf> \
     --assumptions reports/assumptions.json \
     --spec ../financial_analysis/specs/<issuer>/<file>.json \
     --out reports/<issuer>_report
   ```
   Omit `--out` to write to `reports/<pdf文件名>`. Use `--fixture <已修订夹具>` to skip auto-extraction and reuse a curated fixture. The command runs `check-source` first; it fails if any row cannot be verified against the dump. Treat the output as a **draft** until Gate 2 and Gate 3 are completed.
4. The output folder contains `report.md`, the draft fixture, golden, dump and evidence. The Markdown report contains: source/口径, historical base, user assumptions, base 3-year scenario, optional scenarios/sensitivity, fired rules, and boundary notes.
5. Inspect findings and run **Gate 3**. If the user confirms a finding is caused by candidate extraction (wrong column, summary page, FX double-count), fix the fixture in that folder and re-run `finonto report`. If the user confirms it is a real issuer disclosure issue, keep the finding and explain it.
6. Only if the user explicitly requests a regression corpus (**Gate 4**): promote the fixture into `fixtures/real/`, add golden evidence, update `tests/test_real_cases.py`, then run `python scripts/verify.py --determinism`.

## Manual curation quick reference

If auto-extraction misses lines, edit the fixture in the output folder:

```text
@market HKEX
@unit 1000000
@currency CNY
@period 2026Q3-YTD
@scope consolidated
@page 24
Net cash flows generated from operating activities | 156,713
```

Then verify:

```bash
python -m finonto check-source <fixture> --dump <dump>   # every row must pass
python -m finonto run <fixture>
```

Use `@period 2026-09-30` for balance-sheet points and `2026Q3-YTD` for flow items; never mix them in one check group.

## Report to the user

State: report folder path, `check-source` count, key cash-flow numbers, fired rules and whether each was extraction or issuer-related, which human gates were confirmed, and whether anything was promoted/changed in the repo. Keep it short.

---
name: analyze-new-report
description: "Use when analyzing one financial report PDF as a personal cash-flow tool. Produces a verified report folder with page-quoted evidence and explicit assumptions. Triggers: 分析年报, 季报, 现金流预测, finonto report, 新财报."
---

# Analyze a New Financial Report

Run from `/data/finonto`. Goal: **one PDF + explicit assumptions → one folder containing a verified cash-flow forecast report**. The tool is personal and local; do not modify `/data/financial_analysis`.

## Hard rules

- Never invent a number. Every row needs `@page` and a quote line; without them `G001` drops the value.
- Assumptions come from the user, not from the model. Use the template; edit values explicitly.
- One report = one output folder. Keep drafts and evidence there, not in the repo.
- Do not combine currencies or apply FX conversion.
- Do not promote a report into `fixtures/real/` unless the user explicitly asks.

## Main flow

1. Copy the assumptions template and edit it:
   ```bash
   cp .opencode/skills/analyze-new-report/assumptions.example.json /tmp/opencode/assumptions.json
   ```
   Required: `growth`, `capex_ratio`, `debt_repayment`, `years`. Optional fields are enabled only when present.
2. If the report has a matching `financial_analysis/specs` JSON, pass it with `--spec` for correct `currency/unit`. Otherwise check the report header before trusting defaults.
3. Generate the report:
   ```bash
   python -m finonto report <pdf> \
     --assumptions /tmp/opencode/assumptions.json \
     --spec /data/financial_analysis/specs/<issuer>/<file>.json \
     --out /tmp/opencode/<issuer>_report
   ```
   Omit `--out` to write to `reports/<pdf文件名>`. Use `--fixture <已修订夹具>` to skip auto-extraction and reuse a curated fixture. The command runs `check-source` first; it fails if any row cannot be verified against the dump.
4. The output folder contains `report.md`, the draft fixture, golden, dump and evidence. The Markdown report contains: source/口径, historical base, user assumptions, base 3-year scenario, optional scenarios/sensitivity, fired rules, and boundary notes.
5. Inspect findings. If a finding is caused by candidate extraction (wrong column, summary page, FX double-count), fix the fixture in that folder and re-run `finonto report`. If it is a real issuer disclosure issue, keep the finding and explain it.
6. Only if the user wants a regression corpus: promote the fixture into `fixtures/real/`, add golden evidence, update `tests/test_real_cases.py`, then run `python scripts/verify.py --determinism`.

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

State: report folder path, `check-source` count, key cash-flow numbers, fired rules and whether each was extraction or issuer-related, and whether anything was promoted/changed in the repo. Keep it short.

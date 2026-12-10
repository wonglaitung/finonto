---
name: analyze-new-report
description: Use when analyzing a financial report PDF that is not in FinOnto's fixtures, to turn it into a page-quoted FinOnto report and optionally promote it into fixtures/real. Triggers: 新财报, 真实年报, 不在测试案例中, 分析某某年度报告, dump-pdf, 实测, 试跑年报.
---

# Analyze a New Financial Report

Run from `/data/finonto`. Goal: turn a real annual report into a page-quoted FinOnto report, then decide whether it becomes a regression fixture. Do not modify `/data/financial_analysis`.

## Hard rules

- Never invent a number. Every row needs `@page` and a quote line; without them `G001` nulls the value.
- Keep PDF dumps and drafts in `/tmp/opencode/`, never in the repo.
- No cross-currency merging; no汇率换算. `CNY`/`HKD`/`USD` stay isolated.
- Do not edit `eval/baseline.json` by hand.

## 1. Export the report text

```bash
python -m finonto dump-pdf /data/financial_analysis/raw/<name>.pdf \
  --out /tmp/opencode/<name>_dump.txt
```

For a quick first look, `--pages N` limits to the first N pages. The dump inserts `===== PAGE n =====` markers; use that `n` as `@page`. Spec JSON page numbers from `financial_analysis` are often printed page numbers and can be off by a few pages — trust the dump marker.

## 2. Locate the statements

Use the Grep tool on the dump. Search both simplified and traditional labels:

| Market | Balance sheet | Income statement | Cash flow | Unit marker |
|---|---|---|---|---|
| A_SHARE | 合并资产负债表 / 资产总计 | 合并利润表 / 营业收入 | 合并现金流量表 / 经营活动产生的现金流量净额 | 单位：元 / 千元 / 百万元 |
| HKEX | 綜合財務狀況表 / 合併資產負債表 / 資產總額 | 綜合損益表 / 本年度盈利 / 收入 | 綜合現金流量表 / 營運活動所得的現金淨額 | 港幣百萬元 / 人民幣百萬元 |
| English HKEX | consolidated statement of financial position | income statement | cash flow statement | HK$ million / US$ million |

Also grep for the specific ontology labels you want: 货币资金, 存貨, 現金及銀行結餘, 短期借款, 租賃負債, 經營活動..., 購建固定資產... etc.

## 3. Decide directives

- `@market A_SHARE|HKEX` from the issuer/report style.
- `@unit 元|千元|百万元|亿元|'000|1000` from the statement unit line. Golden values are converted to base units (元/港币元).
- `@currency CNY|HKD|USD` from the report currency, not from a spec JSON that may be wrong.
- `@period 2025-12-31` (flow and stock items share the same period key in FinOnto).
- `@scope consolidated|parent`.
- `@page N` before each block.
- Use `@columns` only when every row has the same number of values; otherwise take one column (usually the current year) per row.
- Skip placeholders such as `-`, `-*`, `–`; write negatives as `(123)`.

## 4. Draft a scratch fixture

Write `/tmp/opencode/<name>.txt` with only rows you can quote:

```text
@market A_SHARE
@unit 百万元
@currency CNY
@period 2025-12-31
@scope consolidated
@page 147
货币资金 | 96,772
存货 | 11,850
...
```

Then run the pipeline:

```bash
python -m finonto check-source /tmp/opencode/<name>.txt --dump /tmp/opencode/<name>_dump.txt
python -m finonto run /tmp/opencode/<name>.txt --json
```

`check-source` is the independent verification layer: every fixture row's label and value must be found on its declared page in the dump. Fix any `label_missing` / `value_missing` / `page_missing` before continuing — do not rely only on the golden you wrote yourself.

Inspect `nodes`, `unmapped`, `derived`, `checks`, `findings`, `flags`.

## 5. Fix gaps by layer

| Symptom | Action |
|---|---|
| `unmapped` label is an existing concept with a missing alias | Load `extend-finonto` skill; add the simplified/traditional alias to `ontology/credit_core.yaml`. |
| `unmapped` label is a new concept | Load `extend-finonto` skill; add node + aliases (+ relation if it participates in checks). |
| `G001` finding | Restore `page`/`quote`; never relax the source guard. |
| `missing_node` check | A dependency is absent; add the real disclosed row if present, otherwise report the gap. |
| `discrepancy` check | Re-read the page and re-extract; do not change golden to hide it. |
| Rule fires unexpectedly | Check `when` tokens; narrow the condition, add a negative test. |

If you change ontology/soul, bump the relevant version and add tests per AGENTS.md.

## 6. Promote to a regression fixture (optional)

Only when the user wants this report in the test set:

1. Copy the draft to `fixtures/real/<name>.txt`.
2. Write `fixtures/real/<name>.golden.yaml`: base-unit `value`, `currency`, `period`, `scope`, `page` for each expected node; `value: null` for intentionally absent nodes; `traps` only for rules that must fire.
3. Run:
   ```bash
   python -m finonto run fixtures/real/<name>.txt
   python -m finonto eval --fixtures fixtures/real --baseline ""
   ```
4. Update `tests/test_real_cases.py` sample count and add any needed rule/alias tests.
5. If promoting into the main `fixtures/` directory instead, regenerate the baseline explicitly with `python -m finonto eval --write-baseline` and report the digest change.

## 7. Attribute and verify

```bash
python -m finonto attribute --fixtures fixtures/real
python scripts/verify.py --determinism
```

`eval/error_log.json` is a generated artifact and must not be committed. Load `verify-finonto` skill to interpret gate failures.

## Final report to the user

State: source PDF path, market/period/unit/currency, extracted nodes and values, unmapped labels, fired rules, whether promoted to `fixtures/real`, any ontology/soul changes, and verify result. After saving any config/skill change, tell the user to quit and restart opencode for it to take effect.

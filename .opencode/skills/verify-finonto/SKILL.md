---
name: verify-finonto
description: Use when verifying changes in /data/finonto, running or interpreting pytest, ruff, mypy, the eval gate, baseline regression, or cross-process determinism. Triggers include 验证, 检查, 跑测试, 提交前, lint, typecheck, eval 回退, 回归, determinism.
---

# Verify FinOnto

Run from `/data/finonto`. Do not weaken a test or edit `eval/baseline.json` to make a check pass. Before committing, also run `/review` to invoke the read-only `reviewer` agent on the current diff; it must not edit code or regenerate the baseline.

## Full Gate

```bash
python scripts/verify.py --determinism
```

It runs, in order: `ruff check`, `ruff format --check`, `mypy finonto scripts`, `pytest`, the eval gate, and a `PYTHONHASHSEED=1/2/3` output-hash comparison.

Expected current state:

- ruff: `All checks passed!`
- mypy: `Success: no issues found in 20 source files`
- pytest: all tests pass
- eval: 9/9 samples, `extraction_accuracy=1.0`, `hallucination_rate=0.0`, `traceability=1.0`, `trap_recall=1.0`, `gate=PASS`
- source-check: 46/46 real fixtures verified, `skipped 0`

## Interpreting Failures

| Symptom | First place to look |
|---|---|
| ruff F401 / I001 | import hygiene; run `ruff check --fix` |
| mypy strict error | missing annotation, `Any` leak, or optional handling |
| mapping_miss | `finonto/mapper.py`, ontology aliases, or fixture label |
| value_error | unit multiplier, column alignment, or wrong label |
| currency_error / scope_error / period_error | document directives, header handling, or candidate picking |
| hallucination | `_source_guard` in `finonto/pipeline.py` |
| missed_trap | rule `when` condition in `rules/rules.yaml` or missing rule |
| ontology_gap | add alias/node only if the subject is analysis-relevant |
| dataset_digest gate failure | fixtures changed; baseline is stale |

## Baseline Discipline

- Fixture or expected-value change -> baseline digest changes -> the old baseline is invalid.
- Regenerate only after reviewing the dataset change: `python -m finonto eval --write-baseline`, then re-run the gate.
- Never regenerate to hide a regression. Fix extraction, ontology, or the rule first.
- Report whether the baseline was regenerated and why.

## Determinism

When ordering, scores, or set membership changed:

```bash
for seed in 1 2 3; do
  PYTHONHASHSEED=$seed python -m finonto eval --json --baseline eval/baseline.json | sha256sum
done
```

All three hashes must match. Output lists/dicts must be explicitly sorted; never rely on `set` iteration order.

## Adversarial Checklist

1. Input variants: simplified/traditional Chinese, full-width punctuation, unit tokens (`千元`, `百万元`, `'000`), parentheses negatives, missing values (`-`, `—`).
2. Period/scope variants: multi-period columns, consolidated vs parent, restated blocks.
3. Cross-currency: formulas must never combine CNY with HKD/USD.
4. Time: no `date.today()` or wall-clock-dependent assertions.
5. Downstream: `Report.to_dict`, eval, attribution, CLI, README, `eval/gate.yaml` all agree.

## Report Format

Return:

1. Command results table.
2. Eval metrics and gate status.
3. Baseline status: unchanged / regenerated (why) / stale.
4. Blocking issues with `file:line`.
5. One-line verdict: ready to commit or not.

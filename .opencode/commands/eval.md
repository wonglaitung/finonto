---
description: Run FinOnto eval against baseline and attribute any regression.
agent: evaluator
---

Use the `verify-finonto` skill's evaluation section.

1. Run `python -m finonto eval --baseline eval/baseline.json`.
2. If the gate fails or a sample dropped, run `python -m finonto attribute`.
3. Classify each failure using the attribution types.
4. Identify the smallest deterministic fix and the regression test/fixture that should be added.
5. If ordering or scores changed, verify cross-process determinism with `PYTHONHASHSEED=1/2/3`.

Return the gate result, five metrics, per-sample status, root causes, and whether the baseline is stale. Do not edit the baseline.

---
description: Intentionally regenerate eval/baseline.json after a reviewed fixture or metric change.
agent: build
---

Only proceed if the user explicitly wants a new baseline and the reason is a reviewed dataset or metric change, not a hidden regression. Use `question` to confirm: "`dataset_digest` changed: `…`. Is this intentional?" → `确认重建` / `先查回归` / `不重建`. Stop until the user selects.

1. State the dataset change and why the old baseline is invalid.
2. Run `python -m finonto eval --write-baseline` (or `make baseline` if make is installed).
3. Run `python -m finonto eval --baseline eval/baseline.json`.
4. Show the diff of `eval/baseline.json` and the new metrics.
5. Confirm `dataset_digest` matches the current fixtures.

Never regenerate the baseline to make a failing sample pass without fixing the underlying extraction, ontology, or rule issue.

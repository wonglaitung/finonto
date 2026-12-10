---
description: Run the full FinOnto quality gate and report pass/fail.
agent: build
---

Run the complete verification for the current working tree:

```bash
python scripts/verify.py --determinism
```

This runs ruff, format check, mypy, pytest, the eval gate, and cross-seed determinism.

If the dataset digest changed because fixtures were intentionally edited, stop and ask whether to regenerate the baseline with `python -m finonto eval --write-baseline`; never edit `eval/baseline.json` by hand.

Report:
- command -> pass/fail
- for failures: exact file:line and suggested fix
- the five eval metrics and gate status
- whether the change is ready to commit

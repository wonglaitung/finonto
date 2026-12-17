---
name: verify-finonto
description: "Use when changing FinOnto code, ontology, rules or fixtures. For a single personal report, `finonto report` already runs check-source; use this skill for the full regression gate. Triggers: 验证, 检查, 跑测试, 提交前, lint, typecheck, eval 回退, 回归, determinism."
---

# Verify FinOnto

Run from the repository root. Do not weaken a test or edit `eval/baseline.json` to make a check pass.

For a single report, `finonto report` already verifies every row with `check-source`. Run this full gate only when changing code, ontology, rules, or fixtures.

## Full gate

```bash
python scripts/verify.py --determinism
```

It runs ruff, format check, mypy, pytest (including template taxonomy + semantic rules loaded by `load_template_profile` and the completed-template fill regression over every `fixtures/real/*_complete.txt`: BS/PL/CF checking rows 0/0, formula issues 0, formula diffs 0, reconciliation and source checks pass), the eval gate, source-check against committed evidence, and cross-process determinism.

Important: a passing gate proves the profile conforms to the checked-in taxonomy/rules; it does **not** prove an AI-drafted taxonomy is semantically correct. During review, sample section/row mappings against template labels or colleague golden before treating taxonomy as approved.

Expected current state:

- ruff / format / mypy: pass
- pytest: all tests pass
- eval: 57/57, all metrics 1.0, gate PASS
- source-check: 48/48 verified, skipped 0
- determinism: three identical hashes

## Failure shortcuts

| Symptom | First place |
|---|---|
| ruff F401 / I001 | import hygiene; `ruff check --fix` |
| mypy strict error | missing annotation or `Any` leak |
| `mapping_miss` | ontology alias or fixture label |
| `value_error` | unit multiplier, column alignment, wrong label |
| `currency/period/scope_error` | document directives or candidate picking |
| hallucination | `G001` source guard |
| `missed_trap` | rule condition or missing rule |
| digest failure | fixtures changed; baseline stale |

## Baseline discipline

- Fixture or golden change → digest changes → regenerate only after review:
  ```bash
  python -m finonto eval --write-baseline
  python scripts/verify.py --determinism
  ```
- Never regenerate to hide a regression. Fix the underlying extraction, ontology, or rule first.
- Ask with `question` before rebuilding: "`dataset_digest` changed: `…`. Is this an intentional fixture/metric change?" → `确认重建` / `先查回归` / `不重建`. Stop until the user selects.
- Before committing, run `/review` for a read-only falsification pass. It must not edit code or regenerate the baseline.

## Verdict

Return: command results, eval/source-check status, baseline unchanged or regenerated with reason, and one line — ready to commit or blocked.

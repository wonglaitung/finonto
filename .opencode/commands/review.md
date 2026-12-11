---
description: Run the read-only reviewer agent to falsify the current FinOnto diff before commit.
agent: reviewer
---

Use the `reviewer` agent on the current working tree. Target: $ARGUMENTS

1. Read `git status` and `git diff` first. Do not edit files; do not regenerate `eval/baseline.json`.
2. Check the FinOnto invariants: source guard (`G001`), currency isolation, deterministic sorting, alias uniqueness, explicit scope/period.
3. Verify new behavior has tests, including failure paths; check for missing negative tests on new soul rules.
4. Run `python scripts/verify.py --determinism` and report failures with exact file:line and suggested fix.
5. Report verdict: ready to commit / blocked, with concrete blockers. The job is to falsify the change, not to approve it.

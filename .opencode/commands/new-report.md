---
description: Analyze a real financial report not in FinOnto fixtures via the analyze-new-report skill.
agent: build
---

Use the `analyze-new-report` skill. Target report: $ARGUMENTS

1. If $ARGUMENTS is empty, ask which PDF to use; default location is `/data/financial_analysis/raw/`.
2. Follow the skill workflow: `dump-pdf` → locate statement pages → draft a page-quoted fixture in `/tmp/opencode/` → `python -m finonto check-source <fixture> --dump <dump>` (all rows must pass) → `python -m finonto run` → fix gaps by layer → optionally promote to `fixtures/real/`.
   Enforce the skill's human gates with the `question` tool and the skill's question templates: confirm assumptions, confirm field coverage (not just check-source), and confirm each finding's classification before changing the fixture. Stop and wait for the selected option; do not infer approval.
3. Never invent a number. Every row must have `@page` and a quote line. No runtime LLM mapping; AI only helps transcribe and map labels to ontology aliases, which must be added with tests.
4. If promoting, write `<name>.golden.yaml`, update `tests/test_real_cases.py`, run `python -m finonto eval --fixtures fixtures/real --baseline ""`, then `python scripts/verify.py`.
5. Report: source PDF, market/period/unit/currency, extracted nodes, unmapped labels, fired rules, which human gates were confirmed, whether promoted, and verify result.

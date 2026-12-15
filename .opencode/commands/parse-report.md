---
description: Parse a real financial report PDF into a page-quoted parsed report via the parse-financial-report skill.
agent: build
---

Use the `parse-financial-report` skill. Target report: $ARGUMENTS

1. If $ARGUMENTS is empty, ask which PDF to use; default source is `../financial_analysis/raw/`.
2. Follow the skill workflow: `dump-pdf` → draft a page-quoted fixture in `reports/<issuer>_parsed/` → `check-source` → `run --out parsed.json` → coverage/finding gates.
3. Never invent a number. Every row needs `@page` and a quote line. Do not read or modify a Spreading template here.
4. Use the `question` tool for coverage, finding and ontology-gap gates; stop and wait for the user. Never put template layout in ontology.
5. Report: output folder, `check-source` count, raw/node counts, periods/scopes/currencies, unmapped fields, fired rules, gates confirmed, and whether any shared asset changed.

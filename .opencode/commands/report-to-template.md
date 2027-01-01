---
description: Chain parse-financial-report then fill-spreading-template from one PDF to a verified filled Spreading workbook.
agent: build
---

Inputs: $ARGUMENTS (PDF path, optional profile/template).

1. Use the `parse-financial-report` skill on the PDF: produce `reports/<issuer>_parsed/parsed.json` through its coverage/finding/ontology-gap gates (`question` tool).
2. Without asking the user to re-attach anything, continue with the `fill-spreading-template` skill using the just-produced `parsed.json`: confirm profile/taxonomy and period-map, run coverage preflight, fill, and run `verify_spreadsheet.py --require-ok`.
3. Stop at every human gate and if checking/reconciliation is non-zero (归因後才可繼續)；never deliver an unbalanced workbook or guess numbers.
4. Report the parsed JSON, filled workbook path, verification result, and any pending items.

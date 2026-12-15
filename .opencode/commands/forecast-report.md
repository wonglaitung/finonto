---
description: Generate a cash-flow forecast report from a parsed report JSON and explicit assumptions via analyze-cash-flow.
agent: build
---

Use the `analyze-cash-flow` skill. Inputs: $ARGUMENTS

1. If arguments are empty, ask for `parsed.json` and the assumptions JSON. Do not parse a PDF again here.
2. Confirm assumptions with the `question` tool; never infer new values from the model.
3. Run `python -m finonto forecast-report <parsed.json> --assumptions <assumptions.json> --out reports/<issuer>_forecast`; pass `--source-check` if A produced it.
4. Inspect findings and ask the finding gate: extraction issue → return to `parse-financial-report`; issuer disclosure → keep and explain. Do not touch templates or ontology.
5. Report: report folder, parsed input, assumptions, key cash-flow numbers, fired rules and classifications, gates confirmed.

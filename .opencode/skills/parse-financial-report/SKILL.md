---
name: parse-financial-report
description: "用 FinOnto ontology 解析单份财报 PDF/夹具，产出带页码证据的 parsed.json。Use when 需要解析财报、提取报表科目录入 parsed.json、检查字段覆盖或 finding；不用于填 Spreading 模板或做增长预测。"
---

# Parse a Financial Report

Goal: **one PDF + ontology → one parsed report folder** containing `fixture.txt`, `dump.txt`, `parsed.json` and a human-confirmed coverage/finding summary.

Run from the repository root. Never read or modify a Spreading template here.

## Hard rules

- Never invent a number. Every row needs `@page` and an original quote line; `G001` drops unsourced values.
- Use ontology aliases and standard `node_id` keys; do not put template sheet/row/cell or company-specific custom rows into ontology.
- No growth assumptions, projection, or template filling in this skill.
- Keep both report periods when the source has comparatives; preserve `(period, scope, currency)`.
- Do not modify shared ontology/rules unless a generic gap is confirmed through the separate `/change` flow.
- One report = one folder: `reports/<issuer>_parsed/`.
- Stop and ask at every human gate with `question`; never infer approval from silence.

## Mandatory human gates

1. **Coverage gate** — show `summary` (raw rows, periods/scopes/currencies, node values), `unmapped`, and which standard statement fields are missing. Mark fields as `present` / `missing` / `not disclosed in this report`. Ask whether to add rows or accept the gap.
2. **Finding gate** — for each fired rule or missing field, classify `extraction artifact` or `issuer disclosure` and ask `fix fixture` or `keep finding`. Never edit a fixture just to silence a finding without approval.
3. **Ontology-gap gate** — if a label is a generic missing alias/node, stop and route to `/change` with evidence and tests; do not patch ontology as part of extraction. Template-specific labels stay in `raw_rows`, not ontology.

If the user is unavailable, stop and leave the draft; do not continue to template filling.

## Main flow

1. Create the output folder and export the PDF text (scanned pages are auto-OCR with RapidOCR; use `--ocr auto|force|off` if needed):
   ```bash
   mkdir -p reports/<issuer>_parsed
   python -m finonto dump-pdf <pdf> --out reports/<issuer>_parsed/dump.txt
   ```
2. Write `reports/<issuer>_parsed/fixture.txt` with directives (`@market`, `@unit`, `@currency`, `@period`/`@columns`, `@scope`) and page-quoted rows:
   ```text
   @market HKEX
   @unit 1000
   @currency HKD
   @period 2025-12-31
   @scope consolidated
   @page 7
   REVENUE | 7,736,199
   ```
3. Verify every row against the dump:
   ```bash
   python -m finonto check-source reports/<issuer>_parsed/fixture.txt \
     --dump reports/<issuer>_parsed/dump.txt
   ```
   Fix or remove rows until all pass; never fabricate a quote.
4. Generate the standard parsed report:
   ```bash
   python -m finonto run reports/<issuer>_parsed/fixture.txt \
     --out reports/<issuer>_parsed/parsed.json
   ```
   The JSON includes `raw_rows`, `nodes`, `derived`, `checks`, `findings`, `unmapped` and `summary` with periods/scopes/currencies.
5. Run **Coverage gate** and **Finding gate**. Fix extraction/fixture issues and rerun `run`; if a generic ontology gap exists, stop and use `/change`.
6. Write a short `coverage.md` summary of present/missing/disclosed fields, findings and gate decisions. Do not fill any template here.

## Report to the user

State: output folder, `check-source` count, `raw_rows`/node counts, periods/scopes/currencies, unmapped fields, fired rules and classification, gates confirmed, and whether any shared asset was changed.

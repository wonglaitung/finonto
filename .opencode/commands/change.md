---
description: Extend FinOnto with an ontology node, relation, rule, or trap fixture, including tests and eval.
agent: build
---

Use the `extend-finonto` skill. Requested change: $ARGUMENTS

Follow the matching workflow:

- New ontology node: aliases for every market, duplicate-alias check, mapping test, README count update if needed.
- New relation: safe expression only, referenced symbols exist, unit tests for computed/missing/discrepancy.
- New rule: unique id, allowed `when` keys only (`nodes_present`, `nodes_missing`, `check_status`, `text_mentions_any`, `doc_flags_all`, `doc_flags_any`, `unmapped_at_least`, `all_nodes_restated`, `nodes_with_scope`, `any_missing_source`, `market`), `do.action: flag`, fixture or direct rule test.
- New fixture: text format, golden annotation in base units, expected traps, then eval.

Use the `question` tool for the skill's layer, semantics, review and baseline gates; stop until the user selects an option. Finish with `python scripts/verify.py`. If fixtures changed, explain why the baseline must be regenerated and ask before running `python -m finonto eval --write-baseline`.

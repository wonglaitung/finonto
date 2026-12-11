---
name: extend-finonto
description: Use when adding or changing FinOnto ontology nodes, aliases, formulas, constraints, soul rules, or trap fixtures. Triggers include ontology, credit_core.yaml, soul.yaml, new rule, new node, alias, fixture, golden, trap, 本体, 规则, 夹具, 新增科目.
---

# Extend FinOnto

FinOnto is intentional about boundaries: ontology = concepts/aliases/relations; soul = executable checks; fixtures = ground truth; eval = regression gate. Put the change in the right layer.

## Data Model

- `ontology/credit_core.yaml`: `version`, `markets`, `required_attributes`, `nodes`, `relations`.
- Node: `id`, `name_zh`, `statement`, `aliases` keyed by market. Every declared market needs aliases.
- Relation: `kind: formula | constraint`, safe expression, `result_node` for formulas, optional `severity`.
- `soul/soul.yaml`: `version`, `rules`. Each rule: `id`, `title`, `when`, `do: {action: flag, severity, message}`.
- Allowed `when` keys: `market`, `nodes_present`, `nodes_missing`, `check_status`, `text_mentions_any`, `doc_flags_all`, `doc_flags_any`, `unmapped_at_least`, `all_nodes_restated`, `nodes_with_scope`, `any_missing_source`.
- Fixture: `.txt` with `@market`, `@page`, `@unit`, `@currency`, `@period` or `@columns`, `@scope`, optional `@restated`, `@flag`, `@strip_source`; rows use `label | value...`.
- Golden: `<sample>.golden.yaml` with `name`, `market`, `expected` entries (value in base units), `traps`.

## Workflow A: New Node

1. Add the node with aliases for each market; include simplified and traditional variants where real filings use them.
2. Validate: `python -m finonto run fixtures/standard_a.txt` must still load; alias conflicts raise at load.
3. Add a mapper test with at least one alias variant.
4. If the node participates in analysis, add a fixture value + golden entry.
5. Update the node count in `README.md` if it changed.

## Workflow B: New Relation

1. Use only safe expression syntax: numbers, node names, `+ - * /`, comparisons, `and/or/not`.
2. Formula needs `result_node`; constraint needs `severity`.
3. All referenced names must be existing nodes or formula result nodes.
4. Add tests for: computed, missing dependency -> `missing_node`, false constraint -> `discrepancy`, cross-currency isolation.
5. If a soul rule keys on it, add the rule and a fixture trap.

## Workflow C: New Soul Rule

1. Pick an unused id and bump `soul/soul.yaml` `version`.
2. Write `when` using only allowed keys; keep it observable and testable.
3. `do.action` must be `flag`; provide `severity` and a concrete `message`.
4. Add either a fixture whose `traps` includes the id, or a direct `apply_rules` test with a constructed `RuleContext`.
5. Prefer a rule that catches a class of traps, not a single company's typo.

## Workflow D: New Fixture

1. Create `fixtures/<name>.txt` and `fixtures/<name>.golden.yaml`.
2. Golden values are normalized to base units (e.g. 千元 value 1,000 -> `1000000`).
3. Include `currency`, `period`, `scope`, and `page` for non-null expectations; use `value: null` for expected missing nodes.
4. Set `traps` to the exact rule ids that must fire.
5. Run `python -m finonto run fixtures/<name>.txt`, then `python -m finonto eval --baseline eval/baseline.json`.
6. Fixtures changed -> dataset digest changed -> ask before regenerating the baseline.

## Workflow E: New Trap Type

1. Reproduce it in a fixture first.
2. Decide the layer: alias gap -> ontology; arithmetic/period/scope -> checks; judgment/guard -> soul.
3. Add the smallest rule/condition that generalizes.
4. Add the fixture trap and a negative case proving the rule does not over-fire.

## Rules

- No duplicate alias within a market; the loader hard-fails.
- Do not infer a value without `page` and `quote`; `G001` will null it.
- Do not combine currencies in checks.
- Do not edit `eval/baseline.json` by hand.
- Do not add an LLM call for something deterministic.
- Do not weaken a golden expectation to make a sample pass.

## Finish

Run `python scripts/verify.py`, then `/review` to let the read-only `reviewer` agent falsify the change before commit. Report node/rule/fixture changes, new tests, eval metrics, and whether the baseline must be regenerated.

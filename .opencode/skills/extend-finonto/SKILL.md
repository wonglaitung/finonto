---
name: extend-finonto
description: Use when adding or changing FinOnto ontology nodes, aliases, formulas, constraints, rules, or trap fixtures. Triggers include ontology, credit_core.yaml, rules.yaml, new rule, new node, alias, fixture, golden, trap, 本体, 规则, 夹具, 新增科目.
---

# Extend FinOnto

Use this **only when report analysis reveals a real gap**. Otherwise leave the shared assets alone. Finish with the smallest change that fixes the gap.

## Boundaries

- ontology = concepts, aliases, relations (formulas/constraints).
- rules = executable flag conditions over observable states.
- fixtures + evidence = ground truth for regression.
- eval = gate that prevents old samples from breaking.

## Minimal change steps

1. **Locate the layer**: alias gap → ontology alias; new concept → node; arithmetic/period/scope → relation; judgment/guard → rule.
2. **Make the smallest edit** in `ontology/credit_core.yaml` or `rules/rules.yaml`. Bump the relevant version.
3. **Add one focused test**: alias mapping, relation computed/missing/discrepancy, or rule hit + no-hit.
4. **Run the gate**: `python scripts/verify.py --determinism`.
5. If the fixture set changed, explain why the baseline must be regenerated; do not edit `eval/baseline.json` by hand.
6. Before committing, run `/review` so the read-only `reviewer` agent falsifies the change.

## Gate question templates

Use the `question` tool at every human decision point. Put the evidence in the question; make the options concrete actions. Do not infer approval from silence or from a passing gate.

- **Layer gate**: "初判改 `X` 层（别名/节点/关系/规则），依据 `…`。确认吗？" → `确认` / `改层` / `取消`
- **Semantics gate**: "改动 `…`；测试覆盖命中/不命中/缺依赖。确认语义与负例吗？" → `确认` / `重写` / `取消`
- **Review gate**: "`/review` 结论 `blocked`：`…`。怎么处理？" → `修正后复跑` / `再查` / `确认 ready`
- **Baseline gate**: "`dataset_digest` 变了，原因 `…`。确认是有意数据集变更吗？" → `确认重建` / `先查回归` / `不重建`

If the user picks `改层` / `重写` / `先查回归`, stop and follow up instead of proceeding.

## Hard rules

- No duplicate alias within a market; loader hard-fails.
- Every value needs `page` and `quote`; `G001` drops it otherwise.
- No cross-currency merge; no FX conversion.
- No LLM call for something deterministic.
- Do not weaken a golden expectation to make a sample pass.
- Rule messages state: what was observed, likely false-positive cause, and what a human should check.

## Report

State which layer changed, the test added, gate result, and whether the baseline is stale. Keep it short.

from __future__ import annotations

from typing import Any

from .expr import ExprError, MissingSymbol, evaluate, referenced_names
from .models import CheckResult, NodeValue
from .ontology import Ontology, Relation


def run_checks(
    nodes: dict[str, list[NodeValue]], ontology: Ontology
) -> tuple[list[CheckResult], dict[str, float]]:
    groups = _group_values(nodes)
    if not groups:
        groups[("", "", "")] = {}

    checks: list[CheckResult] = []
    derived: dict[str, float] = {}

    for group_key, env in sorted(groups.items()):
        period, scope, currency = group_key
        local_env: dict[str, Any] = dict(env)
        for relation in ontology.formulas():
            checks.append(_run_relation(relation, local_env, period, scope, currency, derived))
        for relation in ontology.constraints():
            checks.append(_run_relation(relation, local_env, period, scope, currency, derived))

    return checks, derived


def _group_values(
    nodes: dict[str, list[NodeValue]],
) -> dict[tuple[str, str, str], dict[str, float]]:
    groups: dict[tuple[str, str, str], dict[str, float]] = {}
    for node_id, values in sorted(nodes.items()):
        for value in values:
            if value.value_base is None:
                continue
            key = (value.period, value.scope, value.currency)
            groups.setdefault(key, {})[node_id] = float(value.value_base)
    return groups


def _run_relation(
    relation: Relation,
    env: dict[str, Any],
    period: str,
    scope: str,
    currency: str,
    derived: dict[str, float],
) -> CheckResult:
    deps = referenced_names(relation.expr)
    missing = sorted(dep for dep in deps if dep not in env)
    if missing:
        return CheckResult(
            relation_id=relation.id,
            kind=relation.kind,
            status="missing_node",
            period=period,
            scope=scope,
            currency=currency,
            missing=missing,
            detail=f"缺少 {', '.join(missing)}",
        )
    try:
        value = evaluate(relation.expr, env)
    except MissingSymbol as exc:
        return CheckResult(
            relation_id=relation.id,
            kind=relation.kind,
            status="missing_node",
            period=period,
            scope=scope,
            currency=currency,
            missing=[str(exc.args[0])],
            detail=f"缺少 {exc.args[0]}",
        )
    except ExprError as exc:
        return CheckResult(
            relation_id=relation.id,
            kind=relation.kind,
            status="error",
            period=period,
            scope=scope,
            currency=currency,
            detail=str(exc),
        )

    if relation.kind == "formula":
        result_value = float(value)
        if relation.result_node:
            env[relation.result_node] = result_value
            key = f"{relation.result_node}@{period}@{scope}@{currency}"
            derived[key] = result_value
        return CheckResult(
            relation_id=relation.id,
            kind=relation.kind,
            status="computed",
            value=result_value,
            period=period,
            scope=scope,
            currency=currency,
            detail=relation.description,
        )

    passed = bool(value)
    return CheckResult(
        relation_id=relation.id,
        kind=relation.kind,
        status="matched" if passed else "discrepancy",
        value=float(value),
        period=period,
        scope=scope,
        currency=currency,
        detail=relation.description,
    )

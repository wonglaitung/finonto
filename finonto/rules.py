from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from .models import CheckResult, Finding, NodeValue, UnmappedRow


class RuleError(ValueError):
    pass


_ALLOWED_WHEN = {
    "market",
    "nodes_present",
    "nodes_missing",
    "check_status",
    "text_mentions_any",
    "doc_flags_all",
    "doc_flags_any",
    "unmapped_at_least",
    "all_nodes_restated",
    "nodes_with_scope",
    "any_missing_source",
}


@dataclass
class RuleLibrary:
    version: str
    rules: list[dict[str, Any]]


@dataclass
class RuleContext:
    market: str
    nodes: dict[str, list[NodeValue]]
    checks: list[CheckResult]
    text: str
    flags: set[str]
    unmapped: list[UnmappedRow]


def load_rules(path: str | Path) -> RuleLibrary:
    path = Path(path)
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise RuleError(f"规则文件不存在: {path}") from exc
    except yaml.YAMLError as exc:
        raise RuleError(f"规则 YAML 解析失败: {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise RuleError(f"规则顶层必须为映射: {path}")
    version = str(data.get("version", ""))
    if not version:
        raise RuleError("规则库缺少 version")
    rules = data.get("rules")
    if not isinstance(rules, list):
        raise RuleError("规则库缺少 rules 列表")
    seen: set[str] = set()
    for rule in rules:
        for key in ("id", "title", "when", "do"):
            if key not in rule:
                raise RuleError(f"规则缺少字段 {key}: {rule}")
        rule_id = str(rule["id"])
        if rule_id in seen:
            raise RuleError(f"重复规则 id: {rule_id}")
        seen.add(rule_id)
        when = rule["when"]
        if not isinstance(when, dict) or not when:
            raise RuleError(f"规则 {rule_id} 的 when 必须为非空映射")
        unknown = sorted(set(when) - _ALLOWED_WHEN)
        if unknown:
            raise RuleError(f"规则 {rule_id} 含未知条件: {unknown}")
        action = rule["do"].get("action") if isinstance(rule["do"], dict) else None
        if action != "flag":
            raise RuleError(f"规则 {rule_id} 暂只支持 action=flag")
        if "severity" not in rule["do"] or "message" not in rule["do"]:
            raise RuleError(f"规则 {rule_id} 缺少 severity/message")
    return RuleLibrary(version=version, rules=rules)


def apply_rules(library: RuleLibrary, ctx: RuleContext) -> list[Finding]:
    findings: list[Finding] = []
    for rule in library.rules:
        if not _matches(rule["when"], ctx):
            continue
        action = rule["do"]
        findings.append(
            Finding(
                rule_id=str(rule["id"]),
                title=str(rule["title"]),
                severity=str(action["severity"]),
                message=str(action["message"]),
                nodes=_nodes_involved(rule["when"]),
            )
        )
    return findings


def _matches(when: dict[str, Any], ctx: RuleContext) -> bool:
    present = {node_id for node_id, values in ctx.nodes.items() if values}
    status_by_relation: dict[str, set[str]] = {}
    for check in ctx.checks:
        status_by_relation.setdefault(check.relation_id, set()).add(check.status)

    market = when.get("market")
    if market is not None and ctx.market not in _as_list(market):
        return False

    if "nodes_present" in when and not all(n in present for n in _as_list(when["nodes_present"])):
        return False

    if "nodes_missing" in when and not all(
        n not in present for n in _as_list(when["nodes_missing"])
    ):
        return False

    if "check_status" in when:
        for relation_id, statuses in when["check_status"].items():
            if not status_by_relation.get(relation_id, set()) & set(_as_list(statuses)):
                return False

    if "text_mentions_any" in when and not any(
        str(token) in ctx.text for token in _as_list(when["text_mentions_any"])
    ):
        return False

    if "doc_flags_all" in when and not set(_as_list(when["doc_flags_all"])) <= ctx.flags:
        return False

    if "doc_flags_any" in when and not set(_as_list(when["doc_flags_any"])) & ctx.flags:
        return False

    if "unmapped_at_least" in when and len(ctx.unmapped) < int(when["unmapped_at_least"]):
        return False

    if "all_nodes_restated" in when:
        non_null = [v for values in ctx.nodes.values() for v in values if v.value_base is not None]
        all_restated = bool(non_null) and all(v.restated for v in non_null)
        if bool(when["all_nodes_restated"]) != all_restated:
            return False

    if "nodes_with_scope" in when:
        for node_id, scope in when["nodes_with_scope"].items():
            values = ctx.nodes.get(node_id, [])
            if not values or any(v.scope != scope for v in values):
                return False

    if "any_missing_source" in when:
        missing = any(not v.page or not v.quote for values in ctx.nodes.values() for v in values)
        if bool(when["any_missing_source"]) != missing:
            return False

    return True


def _nodes_involved(when: dict[str, Any]) -> list[str]:
    nodes: list[str] = []
    for key in ("nodes_present", "nodes_missing"):
        nodes.extend(str(n) for n in _as_list(when.get(key, [])))
    if "check_status" in when:
        nodes.extend(str(n) for n in when["check_status"])
    if "nodes_with_scope" in when:
        nodes.extend(str(n) for n in when["nodes_with_scope"])
    return sorted(set(nodes))


def _as_list(value: Any) -> list[Any]:
    if isinstance(value, (list, tuple, set)):
        return list(value)
    return [value]

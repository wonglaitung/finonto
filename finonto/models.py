from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any


@dataclass
class RawRow:
    label: str
    raw_values: list[str]
    page: int
    unit: float
    currency: str
    periods: list[str]
    scope: str
    restated: bool
    quote: str
    line_no: int = 0
    section: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "label": self.label,
            "raw_values": list(self.raw_values),
            "periods": list(self.periods),
            "unit": self.unit,
            "currency": self.currency,
            "scope": self.scope,
            "restated": self.restated,
            "page": self.page,
            "quote": self.quote,
            "line_no": self.line_no,
            "section": self.section,
        }


@dataclass
class NodeValue:
    node_id: str
    label: str
    value_base: float
    raw_value: float
    unit: float
    currency: str
    period: str
    scope: str
    page: int
    quote: str
    restated: bool = False
    market: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "node_id": self.node_id,
            "label": self.label,
            "value": self.value_base,
            "raw_value": self.raw_value,
            "unit": self.unit,
            "currency": self.currency,
            "period": self.period,
            "scope": self.scope,
            "page": self.page,
            "quote": self.quote,
            "restated": self.restated,
            "market": self.market,
        }


@dataclass
class UnmappedRow:
    label: str
    page: int
    quote: str

    def to_dict(self) -> dict[str, Any]:
        return {"label": self.label, "page": self.page, "quote": self.quote}


@dataclass
class CheckResult:
    relation_id: str
    kind: str
    status: str
    value: float | None = None
    period: str = ""
    scope: str = ""
    currency: str = ""
    missing: list[str] = field(default_factory=list)
    detail: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "relation_id": self.relation_id,
            "kind": self.kind,
            "status": self.status,
            "value": self.value,
            "period": self.period,
            "scope": self.scope,
            "currency": self.currency,
            "missing": sorted(self.missing),
            "detail": self.detail,
        }


@dataclass
class Finding:
    rule_id: str
    title: str
    severity: str
    message: str
    nodes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "title": self.title,
            "severity": self.severity,
            "message": self.message,
            "nodes": sorted(self.nodes),
        }


@dataclass
class Document:
    source: str
    text: str
    rows: list[RawRow]
    market: str
    flags: set[str] = field(default_factory=set)
    strip_source: bool = False
    adjustment_rules: dict[str, list[dict[str, Any]]] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "market": self.market,
            "flags": sorted(self.flags),
            "row_count": len(self.rows),
        }


@dataclass
class Report:
    source: str
    market: str
    ontology_version: str
    rules_version: str
    nodes: dict[str, list[NodeValue]]
    derived: dict[str, float]
    checks: list[CheckResult]
    findings: list[Finding]
    unmapped: list[UnmappedRow]
    flags: list[str]
    raw_rows: list[RawRow] = field(default_factory=list)
    template_adjustments: dict[str, list[dict[str, Any]]] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Report:
        nodes = {
            str(node_id): [
                _node_from_dict(str(node_id), item)
                for item in (values or [])
                if isinstance(item, Mapping)
            ]
            for node_id, values in (data.get("nodes") or {}).items()
        }
        return cls(
            source=str(data.get("source", "")),
            market=str(data.get("market", "")),
            ontology_version=str(data.get("ontology_version", "")),
            rules_version=str(data.get("rules_version", "")),
            nodes=nodes,
            derived={str(k): float(v) for k, v in (data.get("derived") or {}).items()},
            checks=[
                _check_from_dict(item)
                for item in (data.get("checks") or [])
                if isinstance(item, Mapping)
            ],
            findings=[
                _finding_from_dict(item)
                for item in (data.get("findings") or [])
                if isinstance(item, Mapping)
            ],
            unmapped=[
                _unmapped_from_dict(item)
                for item in (data.get("unmapped") or [])
                if isinstance(item, Mapping)
            ],
            flags=[str(flag) for flag in (data.get("flags") or [])],
            raw_rows=[
                _raw_row_from_dict(item)
                for item in (data.get("raw_rows") or [])
                if isinstance(item, Mapping)
            ],
            template_adjustments={
                str(key): [dict(entry) for entry in (value or []) if isinstance(entry, Mapping)]
                for key, value in (data.get("template_adjustments") or {}).items()
            },
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "market": self.market,
            "ontology_version": self.ontology_version,
            "rules_version": self.rules_version,
            "flags": sorted(self.flags),
            "raw_rows": [row.to_dict() for row in sorted(self.raw_rows, key=_raw_row_sort_key)],
            "template_adjustments": {
                key: sorted(
                    values,
                    key=lambda e: (
                        str(e.get("period", "")),
                        str(e.get("page", "")),
                        str(e.get("quote", "")),
                    ),
                )
                for key, values in sorted(self.template_adjustments.items())
            },
            "nodes": {
                node_id: [v.to_dict() for v in sorted(values, key=_node_sort_key)]
                for node_id, values in sorted(self.nodes.items())
            },
            "derived": {k: self.derived[k] for k in sorted(self.derived)},
            "checks": [
                c.to_dict()
                for c in sorted(
                    self.checks, key=lambda c: (c.relation_id, c.period, c.scope, c.currency)
                )
            ],
            "findings": [
                f.to_dict()
                for f in sorted(
                    self.findings, key=lambda f: (_severity_rank(f.severity), f.rule_id)
                )
            ],
            "unmapped": [
                u.to_dict() for u in sorted(self.unmapped, key=lambda u: (u.page, u.label))
            ],
            "summary": self.summary(),
        }

    def summary(self) -> dict[str, Any]:
        non_null = [v for values in self.nodes.values() for v in values if v.value_base is not None]
        sourced = [v for v in non_null if v.page and v.quote]
        all_values = [v for values in self.nodes.values() for v in values]
        periods = {v.period for v in all_values} | {
            period for row in self.raw_rows for period in row.periods
        }
        scopes = {v.scope for v in all_values} | {row.scope for row in self.raw_rows}
        currencies = {v.currency for v in all_values} | {row.currency for row in self.raw_rows}
        return {
            "node_count": len(self.nodes),
            "value_count": len(non_null),
            "sourced_count": len(sourced),
            "raw_row_count": len(self.raw_rows),
            "unmapped_count": len(self.unmapped),
            "periods": sorted(periods),
            "scopes": sorted(scopes),
            "currencies": sorted(currencies),
            "discrepancy_count": sum(1 for c in self.checks if c.status == "discrepancy"),
            "finding_count": len(self.findings),
            "finding_ids": sorted(f.rule_id for f in self.findings),
        }


def _node_sort_key(v: NodeValue) -> tuple[Any, ...]:
    return (v.period, v.scope, v.currency, v.page, v.label)


def _raw_row_sort_key(row: RawRow) -> tuple[Any, ...]:
    return (row.page, row.line_no, row.label, tuple(row.periods), row.quote)


def _severity_rank(severity: str) -> int:
    order = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}
    return order.get(severity, 9)


def _node_from_dict(node_id: str, item: Mapping[str, Any]) -> NodeValue:
    value = float(item["value"])
    return NodeValue(
        node_id=str(item.get("node_id") or node_id),
        label=str(item.get("label", "")),
        value_base=value,
        raw_value=float(item.get("raw_value", value)),
        unit=float(item.get("unit", 1.0)),
        currency=str(item.get("currency", "")),
        period=str(item.get("period", "")),
        scope=str(item.get("scope", "")),
        page=int(item.get("page", 0)),
        quote=str(item.get("quote", "")),
        restated=bool(item.get("restated", False)),
        market=str(item.get("market", "")),
    )


def _check_from_dict(item: Mapping[str, Any]) -> CheckResult:
    raw_value = item.get("value")
    return CheckResult(
        relation_id=str(item.get("relation_id", "")),
        kind=str(item.get("kind", "")),
        status=str(item.get("status", "")),
        value=None if raw_value is None else float(raw_value),
        period=str(item.get("period", "")),
        scope=str(item.get("scope", "")),
        currency=str(item.get("currency", "")),
        missing=[str(name) for name in (item.get("missing") or [])],
        detail=str(item.get("detail", "")),
    )


def _finding_from_dict(item: Mapping[str, Any]) -> Finding:
    return Finding(
        rule_id=str(item.get("rule_id", "")),
        title=str(item.get("title", "")),
        severity=str(item.get("severity", "")),
        message=str(item.get("message", "")),
        nodes=[str(node) for node in (item.get("nodes") or [])],
    )


def _unmapped_from_dict(item: Mapping[str, Any]) -> UnmappedRow:
    return UnmappedRow(
        label=str(item.get("label", "")),
        page=int(item.get("page", 0)),
        quote=str(item.get("quote", "")),
    )


def _raw_row_from_dict(item: Mapping[str, Any]) -> RawRow:
    return RawRow(
        label=str(item.get("label", "")),
        raw_values=[str(value) for value in (item.get("raw_values") or [])],
        page=int(item.get("page", 0)),
        unit=float(item.get("unit", 1.0)),
        currency=str(item.get("currency", "")),
        periods=[str(period) for period in (item.get("periods") or [])],
        scope=str(item.get("scope", "")),
        restated=bool(item.get("restated", False)),
        quote=str(item.get("quote", "")),
        line_no=int(item.get("line_no", 0)),
        section=str(item["section"]) if item.get("section") is not None else None,
    )

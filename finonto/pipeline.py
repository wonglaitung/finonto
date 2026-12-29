from __future__ import annotations

from typing import Any

from .checks import run_checks
from .mapper import map_rows
from .models import Document, Finding, NodeValue, Report
from .ontology import Ontology
from .rules import RuleContext, RuleLibrary, apply_rules
from .units import normalize_label, parse_number


def analyze(doc: Document, ontology: Ontology, rules: RuleLibrary) -> Report:
    mapped = map_rows(doc, ontology)
    nodes, guard_findings = _source_guard(mapped.nodes)
    checks, derived = run_checks(nodes, ontology)
    rule_findings = apply_rules(
        rules,
        RuleContext(
            market=doc.market,
            nodes=nodes,
            checks=checks,
            text=doc.text,
            flags=doc.flags,
            unmapped=mapped.unmapped,
        ),
    )
    adjustments = _build_template_adjustments(doc)
    return Report(
        source=doc.source,
        market=doc.market,
        ontology_version=ontology.version,
        rules_version=rules.version,
        nodes=nodes,
        derived=derived,
        checks=checks,
        findings=guard_findings + rule_findings,
        unmapped=mapped.unmapped,
        flags=sorted(doc.flags),
        raw_rows=doc.rows,
        template_adjustments=adjustments,
    )


def _source_guard(
    nodes: dict[str, list[NodeValue]],
) -> tuple[dict[str, list[NodeValue]], list[Finding]]:
    kept: dict[str, list[NodeValue]] = {}
    dropped: list[str] = []
    for node_id, values in sorted(nodes.items()):
        valid = [v for v in values if v.page and v.quote]
        if len(valid) != len(values):
            dropped.extend(v.label for v in values if not (v.page and v.quote))
        if valid:
            kept[node_id] = valid
    findings: list[Finding] = []
    if dropped:
        findings.append(
            Finding(
                rule_id="G001",
                title="无依据数值强制置空",
                severity="critical",
                message="以下数值缺少 source_page 或 quote，已置空并标记待核对，禁止进入结论。",
                nodes=sorted(set(dropped)),
            )
        )
    return kept, findings


def _build_template_adjustments(doc: Document) -> dict[str, list[dict[str, Any]]]:
    result: dict[str, list[dict[str, Any]]] = {}
    for key, terms in sorted(doc.adjustment_rules.items()):
        buckets: dict[tuple[str, str, str], dict[str, Any]] = {}
        for term in terms:
            label = str(term["label"])
            page = term.get("page")
            occurrence = int(term.get("occurrence") or 1)
            transform = str(term.get("transform") or "none")
            sign = float(term.get("sign", 1))
            target_label = normalize_label(label)
            matches = [
                row
                for row in doc.rows
                if normalize_label(row.label) == target_label
                and (page is None or row.page == int(page))
            ]
            if len(matches) < occurrence:
                continue
            row = matches[occurrence - 1]
            for index, period in enumerate(row.periods):
                number = (
                    parse_number(row.raw_values[index]) if index < len(row.raw_values) else None
                )
                if number is None:
                    continue
                value = number * row.unit
                if transform == "abs":
                    value = abs(value)
                elif transform == "negate":
                    value = -value
                elif transform == "positive":
                    value = value if value > 0 else 0.0
                elif transform == "negative":
                    value = value if value < 0 else 0.0
                elif transform == "negative_abs":
                    value = -value if value < 0 else 0.0
                value *= sign
                bucket_key = (period, row.scope, row.currency)
                bucket = buckets.get(bucket_key)
                if bucket is None:
                    buckets[bucket_key] = {
                        "period": period,
                        "scope": row.scope,
                        "currency": row.currency,
                        "value": value,
                        "page": str(row.page),
                        "quote": str(row.quote),
                    }
                else:
                    bucket["value"] = float(bucket["value"]) + value
                    bucket["page"] = f"{bucket['page']},{row.page}"
                    bucket["quote"] = f"{bucket['quote']} || {row.quote}"
        if buckets:
            result[key] = [buckets[k] for k in sorted(buckets)]
    return result

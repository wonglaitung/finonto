from __future__ import annotations

from .checks import run_checks
from .mapper import map_rows
from .models import Document, Finding, NodeValue, Report
from .ontology import Ontology
from .rules import RuleContext, RuleLibrary, apply_rules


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

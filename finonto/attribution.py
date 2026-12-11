from __future__ import annotations

from pathlib import Path
from typing import Any

from .document import load_document
from .evaluation import evaluate_sample, load_golden
from .ontology import Ontology
from .pipeline import analyze
from .rules import RuleLibrary

_SUGGESTIONS = {
    "mapping_miss": "检查别名映射；若为真实新科目，补 ontology 别名而不是加提示词。",
    "value_error": "核对单位换算与列错位；确定性可修的问题不要退回 LLM 猜数。",
    "currency_error": "检查币种声明与原文导语，必要时在映射阶段锁定币种。",
    "period_error": "检查多期列头与期间声明，确认取到目标报告期。",
    "scope_error": "检查合并/母公司列，按分析口径选择并保留口径标记。",
    "hallucination": "source guard 未生效：确认数值必须带 page 与 quote，否则置空。",
    "missed_trap": "规则未触发：检查 when 条件是否过窄，或新增一条可触发规则。",
}


def attribute_all(
    fixtures_dir: str | Path, ontology: Ontology, rules: RuleLibrary
) -> dict[str, Any]:
    fixtures_dir = Path(fixtures_dir)
    samples: dict[str, Any] = {}
    totals: dict[str, int] = {}
    for fixture in sorted(fixtures_dir.glob("*.txt")):
        golden = load_golden(fixture.with_name(f"{fixture.stem}.golden.yaml"))
        doc = load_document(fixture, market=golden.market)
        report = analyze(doc, ontology, rules)
        result = evaluate_sample(report, golden)
        errors: list[dict[str, Any]] = []
        for error in result.errors:
            kind = str(error["type"])
            totals[kind] = totals.get(kind, 0) + 1
            errors.append({**error, "suggestion": _SUGGESTIONS.get(kind, "人工归因")})
        for unmapped in report.unmapped:
            errors.append(
                {
                    "type": "ontology_gap",
                    "node": None,
                    "expected": None,
                    "detail": f"未映射科目: {unmapped.label} (p{unmapped.page})",
                    "suggestion": "若是分析关心的科目，补 ontology 别名；否则忽略。",
                }
            )
            totals["ontology_gap"] = totals.get("ontology_gap", 0) + 1
        samples[golden.name] = {
            "market": golden.market,
            "passed": result.passed,
            "errors": errors,
        }
    return {
        "meta": {"ontology_version": ontology.version, "rules_version": rules.version},
        "totals": {k: totals[k] for k in sorted(totals)},
        "samples": samples,
    }

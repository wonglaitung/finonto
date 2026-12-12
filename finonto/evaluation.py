from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from .document import load_document
from .models import NodeValue, Report
from .ontology import Ontology
from .pipeline import analyze
from .rules import RuleLibrary

DEFAULT_GATE = {
    "min_extraction_accuracy": 0.92,
    "max_hallucination_rate": 0.0,
    "min_traceability": 0.95,
    "min_trap_recall": 0.85,
    "max_regression_rate": 0.02,
}


@dataclass
class GoldenSample:
    name: str
    market: str
    expected: list[dict[str, Any]]
    traps: list[str] = field(default_factory=list)


@dataclass
class SampleResult:
    name: str
    market: str
    expected_count: int
    correct_count: int
    extraction_accuracy: float
    null_count: int
    hallucination_count: int
    hallucination_rate: float
    trace_total: int
    trace_ok: int
    traceability: float
    expected_traps: list[str]
    fired: list[str]
    missed_traps: list[str]
    trap_recall: float
    passed: bool
    errors: list[dict[str, Any]]

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "market": self.market,
            "expected_count": self.expected_count,
            "correct_count": self.correct_count,
            "extraction_accuracy": round(self.extraction_accuracy, 6),
            "null_count": self.null_count,
            "hallucination_count": self.hallucination_count,
            "hallucination_rate": round(self.hallucination_rate, 6),
            "trace_total": self.trace_total,
            "trace_ok": self.trace_ok,
            "traceability": round(self.traceability, 6),
            "expected_traps": sorted(self.expected_traps),
            "fired": sorted(self.fired),
            "missed_traps": sorted(self.missed_traps),
            "trap_recall": round(self.trap_recall, 6),
            "passed": self.passed,
            "errors": self.errors,
        }


def load_golden(path: str | Path) -> GoldenSample:
    path = Path(path)
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    name = str(data.get("name") or path.name.split(".")[0])
    market = str(data.get("market", "A_SHARE"))
    expected = data.get("expected", [])
    traps = [str(t) for t in data.get("traps", [])]
    if not isinstance(expected, list):
        raise ValueError(f"{path} expected 必须为列表")
    for entry in expected:
        if "node" not in entry:
            raise ValueError(f"{path} expected 条目缺少 node")
        if "value" not in entry:
            raise ValueError(f"{path} expected 条目缺少 value")
    return GoldenSample(name=name, market=market, expected=expected, traps=traps)


def evaluate_sample(report: Report, golden: GoldenSample) -> SampleResult:
    extracted = report.nodes
    correct = 0
    null_count = 0
    hallucination = 0
    errors: list[dict[str, Any]] = []

    for entry in golden.expected:
        node_id = str(entry["node"])
        expected_value = entry["value"]
        candidates = extracted.get(node_id, [])
        if expected_value is None:
            null_count += 1
            if candidates:
                hallucination += 1
                errors.append(
                    _error(
                        "hallucination",
                        node_id,
                        expected_value,
                        candidates[0],
                        "期望 null 但提取到数值",
                    )
                )
            else:
                correct += 1
            continue
        if not candidates:
            errors.append(_error("mapping_miss", node_id, expected_value, None, "未提取到该科目"))
            continue
        candidate = _pick_candidate(candidates, entry)
        if candidate is None:
            errors.append(
                _error("mapping_miss", node_id, expected_value, None, "无匹配期间/口径的候选")
            )
            continue
        kind = _compare(candidate, entry)
        if kind is None:
            correct += 1
        else:
            errors.append(_error(kind, node_id, expected_value, candidate, _kind_detail(kind)))

    expected_count = len(golden.expected)
    extraction_accuracy = correct / expected_count if expected_count else 1.0
    hallucination_rate = hallucination / null_count if null_count else 0.0

    trace_total, trace_ok = _traceability(report, golden)
    traceability = trace_ok / trace_total if trace_total else 1.0

    expected_traps = sorted(set(golden.traps))
    fired = sorted({f.rule_id for f in report.findings})
    hits = sorted(set(expected_traps) & set(fired))
    missed = sorted(set(expected_traps) - set(fired))
    trap_recall = len(hits) / len(expected_traps) if expected_traps else 1.0

    for trap in missed:
        errors.append({"type": "missed_trap", "rule_id": trap, "detail": "期望规则未触发"})

    passed = (
        extraction_accuracy == 1.0
        and hallucination_rate == 0.0
        and traceability == 1.0
        and trap_recall == 1.0
    )
    return SampleResult(
        name=golden.name,
        market=report.market,
        expected_count=expected_count,
        correct_count=correct,
        extraction_accuracy=extraction_accuracy,
        null_count=null_count,
        hallucination_count=hallucination,
        hallucination_rate=hallucination_rate,
        trace_total=trace_total,
        trace_ok=trace_ok,
        traceability=traceability,
        expected_traps=expected_traps,
        fired=fired,
        missed_traps=missed,
        trap_recall=trap_recall,
        passed=passed,
        errors=errors,
    )


def evaluate_all(
    fixtures_dir: str | Path,
    ontology: Ontology,
    rules: RuleLibrary,
    baseline_path: str | Path | None = None,
    gate_path: str | Path | None = None,
) -> dict[str, Any]:
    fixtures_dir = Path(fixtures_dir)
    results: list[SampleResult] = []
    for fixture in _sample_fixtures(fixtures_dir):
        golden_path = fixture.with_name(f"{fixture.stem}.golden.yaml")
        if not golden_path.exists():
            raise FileNotFoundError(f"缺少标注文件: {golden_path}")
        golden = load_golden(golden_path)
        doc = load_document(fixture, market=golden.market)
        analysis = analyze(doc, ontology, rules)
        results.append(evaluate_sample(analysis, golden))

    metrics = _aggregate(results)
    baseline = _load_json(baseline_path) if baseline_path else None
    regressions = _regressions(results, baseline)
    regression_rate = len(regressions) / len(results) if results else 0.0
    gate = _load_gate(gate_path)
    failures = _gate_failures(metrics, regression_rate, gate)
    current_digest = dataset_digest(fixtures_dir)
    baseline_digest = (baseline or {}).get("meta", {}).get("dataset_digest")
    if baseline_digest and baseline_digest != current_digest:
        failures.append({"gate": "dataset_digest", "detail": "评测集已变化，基线需重新生成"})
    baseline_meta = (baseline or {}).get("meta", {})
    for key, current in (
        ("ontology_version", ontology.version),
        ("rules_version", rules.version),
    ):
        previous = baseline_meta.get(key)
        if previous and previous != current:
            failures.append(
                {"gate": f"{key}_stale", "detail": f"基线 {key}={previous}，当前={current}"}
            )

    payload: dict[str, Any] = {
        "meta": {
            "ontology_version": ontology.version,
            "rules_version": rules.version,
            "sample_count": len(results),
            "dataset_digest": current_digest,
        },
        "samples": {r.name: r.to_dict() for r in sorted(results, key=lambda r: r.name)},
        "metrics": metrics,
        "regressions": sorted(regressions),
        "regression_rate": round(regression_rate, 6),
        "gate": {"passed": not failures, "failures": failures, "thresholds": gate},
    }
    return payload


def baseline_payload(report: dict[str, Any]) -> dict[str, Any]:
    return {
        "meta": dict(report["meta"]),
        "samples": {
            name: {"passed": sample["passed"], "extraction_accuracy": sample["extraction_accuracy"]}
            for name, sample in report["samples"].items()
        },
        "metrics": dict(report["metrics"]),
    }


def write_json(path: str | Path, payload: dict[str, Any]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


def dataset_digest(fixtures_dir: str | Path) -> str:
    fixtures_dir = Path(fixtures_dir)
    digest = hashlib.sha256()
    for path in _sample_files(fixtures_dir):
        digest.update(path.relative_to(fixtures_dir).as_posix().encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()[:16]


def _sample_fixtures(fixtures_dir: Path) -> list[Path]:
    return sorted(
        path
        for path in fixtures_dir.rglob("*.txt")
        if "evidence" not in path.relative_to(fixtures_dir).parts
    )


def _sample_files(fixtures_dir: Path) -> list[Path]:
    fixtures = _sample_fixtures(fixtures_dir)
    goldens = sorted(
        path
        for path in fixtures_dir.rglob("*.golden.yaml")
        if "evidence" not in path.relative_to(fixtures_dir).parts
    )
    return sorted(fixtures + goldens)


def _pick_candidate(candidates: list[NodeValue], entry: dict[str, Any]) -> NodeValue | None:
    period = entry.get("period")
    scope = entry.get("scope")
    ordered = sorted(
        candidates,
        key=lambda v: (
            0 if period is None or v.period == period else 1,
            0 if scope is None or v.scope == scope else 1,
            v.page,
        ),
    )
    return ordered[0] if ordered else None


def _compare(candidate: NodeValue, entry: dict[str, Any]) -> str | None:
    if entry.get("currency") is not None and candidate.currency != entry["currency"]:
        return "currency_error"
    if entry.get("period") is not None and candidate.period != str(entry["period"]):
        return "period_error"
    if entry.get("scope") is not None and candidate.scope != entry["scope"]:
        return "scope_error"
    expected_value = float(entry["value"])
    if not _close(candidate.value_base, expected_value):
        return "value_error"
    return None


def _traceability(report: Report, golden: GoldenSample) -> tuple[int, int]:
    expected_pages: dict[tuple[str, str, str], int] = {}
    for entry in golden.expected:
        if entry.get("value") is None or entry.get("page") is None:
            continue
        key = (str(entry["node"]), str(entry.get("period")), str(entry.get("scope")))
        expected_pages[key] = int(entry["page"])

    total = 0
    ok = 0
    for node_id, values in sorted(report.nodes.items()):
        for value in values:
            total += 1
            if not value.page or not value.quote:
                continue
            key = (node_id, value.period, value.scope)
            if key in expected_pages and value.page != expected_pages[key]:
                continue
            ok += 1
    return total, ok


def _aggregate(results: list[SampleResult]) -> dict[str, Any]:
    expected = sum(r.expected_count for r in results)
    correct = sum(r.correct_count for r in results)
    nulls = sum(r.null_count for r in results)
    hallucinations = sum(r.hallucination_count for r in results)
    trace_total = sum(r.trace_total for r in results)
    trace_ok = sum(r.trace_ok for r in results)
    traps = sum(len(r.expected_traps) for r in results)
    missed = sum(len(r.missed_traps) for r in results)
    return {
        "extraction_accuracy": round(correct / expected, 6) if expected else 1.0,
        "hallucination_rate": round(hallucinations / nulls, 6) if nulls else 0.0,
        "traceability": round(trace_ok / trace_total, 6) if trace_total else 1.0,
        "trap_recall": round((traps - missed) / traps, 6) if traps else 1.0,
        "expected_values": expected,
        "correct_values": correct,
        "expected_nulls": nulls,
        "hallucinations": hallucinations,
        "expected_traps": traps,
        "missed_traps": missed,
        "passed_samples": sum(1 for r in results if r.passed),
    }


def _regressions(results: list[SampleResult], baseline: dict[str, Any] | None) -> list[str]:
    if not baseline:
        return []
    prior = baseline.get("samples", {})
    regressed: list[str] = []
    for result in results:
        was_passed = bool(prior.get(result.name, {}).get("passed"))
        if was_passed and not result.passed:
            regressed.append(result.name)
    return regressed


def _gate_failures(
    metrics: dict[str, Any], regression_rate: float, gate: dict[str, float]
) -> list[dict[str, Any]]:
    failures: list[dict[str, Any]] = []
    checks = [
        ("min_extraction_accuracy", metrics["extraction_accuracy"], ">="),
        ("max_hallucination_rate", metrics["hallucination_rate"], "<="),
        ("min_traceability", metrics["traceability"], ">="),
        ("min_trap_recall", metrics["trap_recall"], ">="),
        ("max_regression_rate", regression_rate, "<="),
    ]
    for name, actual, direction in checks:
        target = gate.get(name)
        if target is None:
            continue
        failed = actual < target if direction == ">=" else actual > target
        if failed:
            failures.append(
                {"gate": name, "actual": actual, "target": target, "direction": direction}
            )
    return failures


def _load_gate(path: str | Path | None) -> dict[str, float]:
    if not path:
        return dict(DEFAULT_GATE)
    path = Path(path)
    if not path.exists():
        return dict(DEFAULT_GATE)
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    gate = dict(DEFAULT_GATE)
    gate.update({k: float(v) for k, v in data.items()})
    return gate


def _load_json(path: str | Path | None) -> dict[str, Any] | None:
    if not path:
        return None
    path = Path(path)
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"基线必须为 JSON 对象: {path}")
    return data


def _error(
    kind: str, node_id: str, expected: Any, actual: NodeValue | None, detail: str
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "type": kind,
        "node": node_id,
        "expected": expected,
        "detail": detail,
    }
    if actual is not None:
        payload["actual"] = {
            "value": actual.value_base,
            "currency": actual.currency,
            "period": actual.period,
            "scope": actual.scope,
            "page": actual.page,
        }
    return payload


def _kind_detail(kind: str) -> str:
    return {
        "currency_error": "币种不一致",
        "period_error": "期间列错位",
        "scope_error": "合并/母公司口径混用",
        "value_error": "数值错误，疑似单位换算、串列或取错科目",
    }.get(kind, kind)


def _close(left: float, right: float) -> bool:
    scale = max(1.0, abs(left), abs(right))
    return abs(left - right) <= 1e-6 * scale

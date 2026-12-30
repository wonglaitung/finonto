from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from pathlib import Path
from typing import Any, cast

import yaml

from .attribution import attribute_all
from .candidate import best_candidate
from .document import dump_pdf_text, load_document
from .evaluation import baseline_payload, evaluate_all, write_json
from .forecast import forecast_input
from .models import Report
from .ontology import load_ontology
from .periods import parse_period_map
from .pipeline import analyze
from .projection import ProjectionParams, project, project_scenarios, sensitivity
from .reporting import render_forecast_report
from .rules import load_rules
from .spreading import (
    SpreadingFillError,
    SpreadingProfileError,
    coverage_preflight,
    fill_template,
    load_template_profile,
)
from .transcription import verify_transcription

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_ONTOLOGY = ROOT / "ontology" / "credit_core.yaml"
DEFAULT_RULES = ROOT / "rules" / "rules.yaml"
DEFAULT_FIXTURES = ROOT / "fixtures"
DEFAULT_BASELINE = ROOT / "eval" / "baseline.json"
DEFAULT_GATE = ROOT / "eval" / "gate.yaml"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="finonto", description="财报本体 + 规则库 MVP")
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="分析单个文档")
    run.add_argument("document", help="文本夹具或 PDF 路径")
    run.add_argument("--market", choices=["A_SHARE", "HKEX"])
    run.add_argument("--period", default="unknown")
    run.add_argument("--pages", type=int, help="PDF 最多读取页数")
    run.add_argument("--ontology", default=str(DEFAULT_ONTOLOGY))
    run.add_argument("--rules", default=str(DEFAULT_RULES))
    run.add_argument("--out", help="输出 JSON 路径")
    run.add_argument("--json", action="store_true", help="stdout 输出 JSON")

    evaluate = sub.add_parser("eval", help="在夹具上跑量化评测与门禁")
    evaluate.add_argument("--fixtures", default=str(DEFAULT_FIXTURES))
    evaluate.add_argument("--baseline", default=str(DEFAULT_BASELINE))
    evaluate.add_argument("--gate", default=str(DEFAULT_GATE))
    evaluate.add_argument("--write-baseline", action="store_true", help="把当前结果写为基线")
    evaluate.add_argument("--out", help="输出完整评测 JSON")
    evaluate.add_argument("--json", action="store_true", help="stdout 输出 JSON")

    attribute = sub.add_parser("attribute", help="错题归因：按类型定位并给出补别名/补规则建议")
    attribute.add_argument("--fixtures", default=str(DEFAULT_FIXTURES))
    attribute.add_argument("--out", default=str(ROOT / "eval" / "error_log.json"))

    dump = sub.add_parser("dump-pdf", help="导出 PDF 每页文本，便于人工制作夹具")
    dump.add_argument("pdf")
    dump.add_argument("--pages", type=int, help="最多导出页数")
    dump.add_argument(
        "--ocr",
        choices=("auto", "force", "off"),
        default="auto",
        help="无文本页自动 OCR（auto，默认）；force 强制全部 OCR；off 关闭",
    )
    dump.add_argument("--out")

    projection = sub.add_parser("project", help="用显式参数生成 3 年现金流情景表")
    projection.add_argument("fixture")
    projection.add_argument("--growth", type=float, required=True, help="收入/CFO 年增速，如 0.05")
    projection.add_argument(
        "--capex-ratio", type=float, required=True, help="capex 占收入比例，如 0.1"
    )
    projection.add_argument("--debt-repayment", type=float, required=True, help="每年偿债支付额")
    projection.add_argument("--years", type=int, default=3)
    projection.add_argument("--gross-margin", type=float)
    projection.add_argument("--ar-days", type=float)
    projection.add_argument("--inventory-days", type=float)
    projection.add_argument("--ap-days", type=float)
    projection.add_argument("--interest-rate", type=float)
    projection.add_argument("--opening-debt", type=float)
    projection.add_argument("--min-cash", type=float)
    projection.add_argument("--revolver-capacity", type=float)
    projection.add_argument(
        "--scenarios", help="JSON: {name: {growth, capex_ratio, debt_repayment, ...}}"
    )
    projection.add_argument("--sensitivity-growth", type=float, nargs="+")
    projection.add_argument("--sensitivity-capex", type=float, nargs="+")
    projection.add_argument("--json", action="store_true", help="stdout 输出 JSON")

    forecast = sub.add_parser("forecast-input", help="输出现金流预测所需的最小结构化输入")
    forecast.add_argument("fixture")
    forecast.add_argument("--json", action="store_true", help="stdout 输出 JSON")

    candidates = sub.add_parser("candidates", help="从年报 PDF 生成候选夹具（需人工复核）")
    candidates.add_argument("pdf")
    candidates.add_argument("--out", required=True, help="输出目录")
    candidates.add_argument("--spec", help="spec JSON，提供 currency/unit")

    end_to_end = sub.add_parser("report", help="输入财报 PDF 与假设，生成现金流预测报告")
    end_to_end.add_argument("pdf")
    end_to_end.add_argument("--assumptions", required=True, help="显式假设 JSON")
    end_to_end.add_argument("--spec", help="spec JSON，提供 currency/unit/market/period")
    end_to_end.add_argument("--fixture", help="使用已有夹具，跳过候选抽取")
    end_to_end.add_argument("--out", help="输出目录，默认 reports/<pdf文件名>")
    end_to_end.add_argument("--json", action="store_true", help="stdout 输出 JSON payload")

    check_source = sub.add_parser("check-source", help="校验夹具原文行是否来自 dump 文本")
    check_source.add_argument("fixture")
    check_source.add_argument("--dump", required=True, help="dump-pdf 导出的文本路径")
    check_source.add_argument("--json", action="store_true", help="stdout 输出 JSON")

    forecast_report = sub.add_parser(
        "forecast-report", help="基于 parsed.json 与显式假设生成现金流预测报告"
    )
    forecast_report.add_argument("parsed", help="A 产出的 parsed.json")
    forecast_report.add_argument("--assumptions", required=True, help="显式假设 JSON")
    forecast_report.add_argument("--out", help="输出目录，默认 reports/<issuer>_forecast")
    forecast_report.add_argument("--source-check", help="可选 check-source --json 输出")
    forecast_report.add_argument("--json", action="store_true", help="stdout 输出 JSON")

    fill = sub.add_parser("fill-template", help="用解析结果与模板 profile 填写 Excel 模板")
    fill.add_argument("parsed", help="run --json --out 生成的解析 JSON")
    fill.add_argument("--profile", required=True, help="模板 profile YAML")
    fill.add_argument("--template", help="空模板 xlsx（实际填表时必填）")
    fill.add_argument("--out", help="输出填充后的 xlsx（实际填表时必填）")
    fill.add_argument("--check", action="store_true", help="只做覆盖预检，不写文件")
    fill.add_argument(
        "--period-map",
        nargs="*",
        help="期间槽绑定，如 current=2026-12-31 prior=2025-12-31",
    )
    fill.add_argument("--json", action="store_true", help="stdout 输出 JSON")

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "run":
        return _cmd_run(args)
    if args.command == "eval":
        return _cmd_eval(args)
    if args.command == "attribute":
        return _cmd_attribute(args)
    if args.command == "dump-pdf":
        return _cmd_dump_pdf(args)
    if args.command == "report":
        return _cmd_report(args)
    if args.command == "candidates":
        return _cmd_candidates(args)
    if args.command == "check-source":
        return _cmd_check_source(args)
    if args.command == "project":
        return _cmd_project(args)
    if args.command == "forecast-input":
        return _cmd_forecast_input(args)
    if args.command == "fill-template":
        return _cmd_fill_template(args)
    if args.command == "forecast-report":
        return _cmd_forecast_report(args)
    return 2


def _cmd_run(args: argparse.Namespace) -> int:
    ontology = load_ontology(args.ontology)
    rules = load_rules(args.rules)
    doc = load_document(args.document, market=args.market, period=args.period, max_pages=args.pages)
    report = analyze(doc, ontology, rules)
    payload = report.to_dict()
    if args.out:
        write_json(args.out, payload)
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
    else:
        print(_format_report(payload))
    return 0


def _cmd_eval(args: argparse.Namespace) -> int:
    ontology = load_ontology(DEFAULT_ONTOLOGY)
    rules = load_rules(DEFAULT_RULES)
    report = evaluate_all(
        fixtures_dir=args.fixtures,
        ontology=ontology,
        rules=rules,
        baseline_path=args.baseline if not args.write_baseline else None,
        gate_path=args.gate,
    )
    if args.write_baseline:
        write_json(args.baseline, baseline_payload(report))
    if args.out:
        write_json(args.out, report)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    else:
        print(_format_eval(report))
    return 0 if report["gate"]["passed"] else 1


def _cmd_attribute(args: argparse.Namespace) -> int:
    ontology = load_ontology(DEFAULT_ONTOLOGY)
    rules = load_rules(DEFAULT_RULES)
    payload = attribute_all(args.fixtures, ontology, rules)
    write_json(args.out, payload)
    print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


def _cmd_forecast_report(args: argparse.Namespace) -> int:
    data = json.loads(Path(args.assumptions).read_text(encoding="utf-8"))
    parsed = json.loads(Path(args.parsed).read_text(encoding="utf-8"))
    report = Report.from_dict(parsed)
    source_check = None
    if args.source_check:
        source_check = json.loads(Path(args.source_check).read_text(encoding="utf-8"))
    params, base, rows, scenarios, sensitivity_rows = _forecast_payload(report, data)
    out_dir = (
        Path(args.out)
        if args.out
        else Path("reports")
        / (f"{Path(args.parsed).parent.name or Path(args.parsed).stem}_forecast")
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    text = render_forecast_report(
        source=report.source or str(args.parsed),
        market=report.market,
        period=base["period"],
        currency=base["currency"],
        base=base,
        params=params,
        rows=rows,
        findings=report.findings,
        source_check=source_check,
        checks=report.checks,
        scenarios=scenarios or None,
        sensitivity_rows=sensitivity_rows,
    )
    report_path = out_dir / "report.md"
    report_path.write_text(text, encoding="utf-8")
    if args.json:
        print(
            json.dumps(
                {
                    "report": text,
                    "source_check": source_check,
                    "base": base,
                    "rows": rows,
                    "scenarios": scenarios,
                    "sensitivity": sensitivity_rows,
                },
                ensure_ascii=False,
                indent=2,
                sort_keys=True,
            )
        )
    else:
        print(f"report: {report_path}")
    return 0


def _cmd_fill_template(args: argparse.Namespace) -> int:
    try:
        period_map = parse_period_map(args.period_map)
    except ValueError as exc:
        print(f"fill-template FAIL: {exc}", file=sys.stderr)
        return 2
    parsed = json.loads(Path(args.parsed).read_text(encoding="utf-8"))
    try:
        profile = load_template_profile(args.profile)
    except SpreadingProfileError as exc:
        print(f"fill-template FAIL: {exc}", file=sys.stderr)
        return 1
    if args.check:
        preflight = coverage_preflight(parsed, profile, period_map)
        if args.json:
            print(json.dumps(preflight, ensure_ascii=False, indent=2, sort_keys=True))
        else:
            print(
                f"template={preflight['template_id']} gate={'PASS' if preflight['ok'] else 'FAIL'}"
            )
            print(f"missing_nodes={preflight['missing_nodes']}")
            print(f"missing_raw_labels={preflight['missing_raw_labels']}")
            print(f"missing_cells={preflight['missing_cells']}")
        return 0 if preflight["ok"] else 1
    if not args.template or not args.out:
        print("fill-template FAIL: 实际填表需要 --template 和 --out", file=sys.stderr)
        return 2
    try:
        result = fill_template(parsed, profile, args.template, args.out, period_map)
    except SpreadingFillError as exc:
        print(f"fill-template FAIL: {exc}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    else:
        print(f"template: {result['template_id']}")
        print(f"output: {result['output']}")
        print(f"filled: {len(result['filled_cells'])} cells")
    return 0


def _cmd_dump_pdf(args: argparse.Namespace) -> int:
    pages = dump_pdf_text(args.pdf, max_pages=args.pages, ocr=args.ocr)
    chunks = [[f"===== PAGE {page} =====", text, ""] for page, text in pages]
    output = "\n".join(chunk for group in chunks for chunk in group)
    if args.out:
        Path(args.out).write_text(output, encoding="utf-8")
    else:
        print(output)
    return 0


def _write_candidates(
    pdf: str | Path, result: Any, spec: dict[str, Any], out: Path
) -> tuple[Path, Path, Path]:
    stem = Path(pdf).stem.replace(" ", "_")
    currency = str(spec.get("currency") or "CNY")
    unit = spec.get("unit") or 1
    if spec.get("period"):
        period = str(spec["period"])
    else:
        year_match = re.search(r"(20\d{2})", Path(pdf).name)
        period = f"{year_match.group(1)}-12-31" if year_match else "unknown"
    header = [
        f"@market {result.market}",
        f"@unit {unit}",
        f"@currency {currency}",
        f"@period {period}",
        "@scope consolidated",
    ]
    lines = list(header)
    expected: list[dict[str, Any]] = []
    for row in result.rows:
        if not lines or lines[-1] != f"@page {row.page}":
            lines.append(f"@page {row.page}")
        lines.append(f"{row.label} | {row.raw_value}")
        expected.append(
            {
                "node": row.node_id,
                "value": row.value_base,
                "currency": currency,
                "period": period,
                "scope": "consolidated",
                "page": row.page,
            }
        )
    out.mkdir(parents=True, exist_ok=True)
    fixture = out / f"{stem}.txt"
    golden = out / f"{stem}.golden.yaml"
    dump = out / f"{stem}_dump.txt"
    fixture.write_text("\n".join(lines) + "\n", encoding="utf-8")
    golden.write_text(
        yaml.safe_dump(
            {"name": stem, "market": result.market, "expected": expected, "traps": []},
            allow_unicode=True,
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    dump.write_text(result.dump, encoding="utf-8")
    return fixture, golden, dump


def _cmd_candidates(args: argparse.Namespace) -> int:
    spec = json.loads(Path(args.spec).read_text(encoding="utf-8")) if args.spec else {}
    result = best_candidate(args.pdf, load_ontology(DEFAULT_ONTOLOGY), spec)
    fixture, _, _ = _write_candidates(args.pdf, result, spec, Path(args.out))
    print(f"{fixture.stem}: {result.market}, {len(result.rows)} candidate rows")
    return 0


def _projection_params(args: argparse.Namespace, **overrides: Any) -> ProjectionParams:
    values: dict[str, Any] = {
        "growth": args.growth,
        "capex_ratio": args.capex_ratio,
        "debt_repayment": args.debt_repayment,
        "years": args.years,
        "gross_margin": args.gross_margin,
        "ar_days": args.ar_days,
        "inventory_days": args.inventory_days,
        "ap_days": args.ap_days,
        "interest_rate": args.interest_rate,
        "opening_debt": args.opening_debt,
        "min_cash": args.min_cash,
        "revolver_capacity": args.revolver_capacity,
    }
    values.update(overrides)
    return ProjectionParams(**values)


def _cmd_project(args: argparse.Namespace) -> int:
    if bool(args.sensitivity_growth) != bool(args.sensitivity_capex):
        print("--sensitivity-growth 与 --sensitivity-capex 必须同时给出", file=sys.stderr)
        return 2
    doc = load_document(args.fixture)
    report = analyze(doc, load_ontology(DEFAULT_ONTOLOGY), load_rules(DEFAULT_RULES))
    output: Any
    if args.scenarios:
        data = json.loads(Path(args.scenarios).read_text(encoding="utf-8"))
        scenarios = {
            str(name): _projection_params(args, **values) for name, values in sorted(data.items())
        }
        output = project_scenarios(report, scenarios)
    elif args.sensitivity_growth:
        output = sensitivity(
            report,
            _projection_params(args),
            args.sensitivity_growth,
            args.sensitivity_capex,
        )
    else:
        output = project(report, _projection_params(args))
    if args.json:
        print(json.dumps(output, ensure_ascii=False, indent=2, sort_keys=True))
    elif isinstance(output, dict):
        for name, rows in output.items():
            print(f"scenario {name}:")
            for row in rows:
                print(
                    f"  year {row['year']}: fcf={row['free_cash_flow']} cash={row['ending_cash']}"
                )
    else:
        for row in output:
            if "growth" in row:
                print(
                    f"growth={row['growth']} capex={row['capex_ratio']}: "
                    f"fcf={row['free_cash_flow']} cash={row['ending_cash']}"
                )
            else:
                print(
                    f"year {row['year']}: revenue={row['revenue']} cfo={row['operating_cash_flow']} "
                    f"capex={row['capex']} fcf={row['free_cash_flow']} cash={row['ending_cash']}"
                )
    return 0


def _forecast_payload(
    report: Report, data: dict[str, Any]
) -> tuple[
    ProjectionParams,
    dict[str, Any],
    list[dict[str, Any]],
    dict[str, list[dict[str, Any]]],
    list[dict[str, Any]] | None,
]:
    scenarios_cfg = data.get("scenarios") or {}
    sensitivity_cfg = data.get("sensitivity") or {}
    params_data = {
        key: value for key, value in data.items() if key not in {"scenarios", "sensitivity"}
    }
    params = ProjectionParams(**params_data)
    base = forecast_input(report)
    rows = project(report, params)
    scenarios = {
        str(name): project(report, ProjectionParams(**{**params_data, **values}))
        for name, values in sorted(scenarios_cfg.items())
    }
    sensitivity_rows = (
        sensitivity(
            report,
            params,
            sensitivity_cfg.get("growth", []),
            sensitivity_cfg.get("capex_ratio", []),
        )
        if sensitivity_cfg
        else None
    )
    return params, base, rows, scenarios, sensitivity_rows


def _cmd_report(args: argparse.Namespace) -> int:
    data = json.loads(Path(args.assumptions).read_text(encoding="utf-8"))
    spec = json.loads(Path(args.spec).read_text(encoding="utf-8")) if args.spec else {}
    out_dir = Path(args.out) if args.out else Path("reports") / Path(args.pdf).stem
    out_dir.mkdir(parents=True, exist_ok=True)
    ontology = load_ontology(DEFAULT_ONTOLOGY)
    rules = load_rules(DEFAULT_RULES)
    if args.fixture:
        source_fixture = Path(args.fixture)
        source_dump = source_fixture.with_name(f"{source_fixture.stem}_dump.txt")
        source_golden = source_fixture.with_suffix(".golden.yaml")
        if not source_dump.exists():
            print(f"missing dump: {source_dump}", file=sys.stderr)
            return 1
        fixture = out_dir / source_fixture.name
        dump = out_dir / source_dump.name
        shutil.copyfile(source_fixture, fixture)
        shutil.copyfile(source_dump, dump)
        if source_golden.exists():
            shutil.copyfile(source_golden, out_dir / source_golden.name)
    else:
        result = best_candidate(args.pdf, ontology, spec)
        fixture, _, dump = _write_candidates(args.pdf, result, spec, out_dir)
    source_check = cast(dict[str, Any], verify_transcription(fixture, dump))
    if not source_check["passed"]:
        for failure in source_check["failures"]:
            print(f"source-check FAIL: {failure}", file=sys.stderr)
        return 1
    report = analyze(load_document(fixture), ontology, rules)
    params, base, rows, scenarios, sensitivity_rows = _forecast_payload(report, data)
    text = render_forecast_report(
        source=str(args.pdf),
        market=report.market,
        period=base["period"],
        currency=base["currency"],
        base=base,
        params=params,
        rows=rows,
        findings=report.findings,
        source_check=source_check,
        checks=report.checks,
        scenarios=scenarios or None,
        sensitivity_rows=sensitivity_rows,
    )
    report_path = out_dir / "report.md"
    report_path.write_text(text, encoding="utf-8")
    if args.json:
        print(
            json.dumps(
                {
                    "report": text,
                    "source_check": source_check,
                    "base": base,
                    "rows": rows,
                    "scenarios": scenarios,
                    "sensitivity": sensitivity_rows,
                },
                ensure_ascii=False,
                indent=2,
                sort_keys=True,
            )
        )
    else:
        print(f"source-check: {source_check['ok']}/{source_check['rows']} passed")
        print(f"report: {report_path}")
    return 0


def _cmd_forecast_input(args: argparse.Namespace) -> int:
    ontology = load_ontology(DEFAULT_ONTOLOGY)
    rules = load_rules(DEFAULT_RULES)
    doc = load_document(args.fixture)
    payload = forecast_input(analyze(doc, ontology, rules))
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
    else:
        for key, value in payload.items():
            print(f"{key}: {value}")
    return 0


def _cmd_check_source(args: argparse.Namespace) -> int:
    result = cast(dict[str, Any], verify_transcription(args.fixture, args.dump))
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    else:
        print(
            f"check-source: {result['ok']}/{result['rows']} rows verified, "
            f"passed={result['passed']}"
        )
        for failure in result["failures"]:
            print(
                f"  FAIL p{failure['page']} {failure['label']} | {failure['value']}: "
                f"{failure['detail']}"
            )
    return 0 if result["passed"] else 1


def _format_report(payload: dict[str, Any]) -> str:
    summary = payload["summary"]
    lines = [
        f"FinOnto: {payload['source']}",
        f"market={payload['market']} ontology={payload['ontology_version']} rules={payload['rules_version']}",
        f"flags={payload['flags']}",
        f"nodes={summary['node_count']} values={summary['value_count']} unmapped={summary['unmapped_count']}",
        "",
        "科目:",
    ]
    for node_id, values in payload["nodes"].items():
        for value in values:
            lines.append(
                f"  {node_id} {value['period']} {value['scope']} {value['value']:,.0f} "
                f"{value['currency']} p{value['page']}"
            )
    if payload["derived"]:
        lines.append("")
        lines.append("派生指标:")
        for key, value in payload["derived"].items():
            lines.append(f"  {key} = {value:,.4f}")
    if payload["checks"]:
        lines.append("")
        lines.append("勾稽:")
        for check in payload["checks"]:
            extra = f" value={check['value']:,.4f}" if check["value"] is not None else ""
            lines.append(f"  {check['relation_id']} [{check['status']}]{extra}")
    if payload["unmapped"]:
        lines.append("")
        lines.append("未映射科目:")
        for item in payload["unmapped"]:
            lines.append(f"  {item['label']} (p{item['page']})")
    lines.append("")
    lines.append("发现:")
    if not payload["findings"]:
        lines.append("  (none)")
    for finding in payload["findings"]:
        lines.append(
            f"  [{finding['severity']}] {finding['rule_id']} {finding['title']}: {finding['message']}"
        )
    return "\n".join(lines)


def _format_eval(report: dict[str, Any]) -> str:
    metrics = report["metrics"]
    gate = report["gate"]
    samples = report["samples"]
    lines = [
        f"FinOnto eval: {len(samples)} samples, {metrics['passed_samples']} passed",
        f"extraction_accuracy={metrics['extraction_accuracy']:.4f} "
        f"hallucination_rate={metrics['hallucination_rate']:.4f} "
        f"traceability={metrics['traceability']:.4f} "
        f"trap_recall={metrics['trap_recall']:.4f}",
        f"regressions={report['regressions']}",
        f"gate={'PASS' if gate['passed'] else 'FAIL'}",
    ]
    for failure in gate["failures"]:
        lines.append(f"  FAIL {failure}")
    return "\n".join(lines)


if __name__ == "__main__":
    sys.exit(main())

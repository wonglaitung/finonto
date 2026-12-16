from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from finonto.document import load_document  # noqa: E402
from finonto.ontology import load_ontology  # noqa: E402
from finonto.pipeline import analyze  # noqa: E402
from finonto.rules import load_rules  # noqa: E402
from finonto.spreading import coverage_preflight, fill_template, load_template_profile  # noqa: E402
from finonto.spreadsheet import validate_workbook  # noqa: E402


def audit_fixtures(
    fixtures_dir: str | Path,
    profile_path: str | Path,
    *,
    ontology_path: str | Path = ROOT / "ontology" / "credit_core.yaml",
    rules_path: str | Path = ROOT / "rules" / "rules.yaml",
    template_path: str | Path | None = None,
    out_dir: str | Path | None = None,
) -> dict[str, Any]:
    ontology = load_ontology(ontology_path)
    rules = load_rules(rules_path)
    profile = load_template_profile(profile_path)
    fixtures = sorted(Path(fixtures_dir).glob("*.txt"))
    summary: dict[str, Any] = {
        "total": len(fixtures),
        "passed": [],
        "blocked": [],
        "errors": [],
    }
    missing_nodes: Counter[str] = Counter()
    for fixture in fixtures:
        try:
            report = analyze(load_document(str(fixture)), ontology, rules).to_dict()
            preflight = coverage_preflight(report, profile)
        except Exception as exc:
            summary["errors"].append({"fixture": fixture.name, "error": str(exc)})
            continue
        if not preflight["ok"]:
            for node_id in preflight["missing_nodes"]:
                missing_nodes[node_id] += 1
            summary["blocked"].append(
                {
                    "fixture": fixture.name,
                    "missing_nodes": preflight["missing_nodes"],
                    "missing_raw_labels": preflight["missing_raw_labels"],
                    "missing_cells": preflight["missing_cells"],
                }
            )
            continue
        entry: dict[str, Any] = {
            "fixture": fixture.name,
            "filled_cells": 0,
            "output": None,
            "checks": [],
            "formula_issues": 0,
            "formula_diffs": 0,
            "ok": None,
        }
        if template_path is not None and out_dir is not None:
            if not Path(template_path).exists():
                raise FileNotFoundError(f"模板不存在: {template_path}")
            output = Path(out_dir) / fixture.stem / "filled.xlsx"
            output.parent.mkdir(parents=True, exist_ok=True)
            result = fill_template(report, profile, template_path, output)
            validation = validate_workbook(output, auto_checks=True, template_path=template_path)
            entry.update(
                {
                    "filled_cells": len(result["filled_cells"]),
                    "output": str(output),
                    "checks": [
                        {
                            "sheet": check.sheet,
                            "cell": check.cell,
                            "actual": check.actual,
                            "passed": check.passed,
                        }
                        for check in validation.checks
                    ],
                    "formula_issues": len(validation.formula_issues),
                    "formula_diffs": len(validation.formula_diffs),
                    "ok": validation.ok,
                }
            )
        summary["passed"].append(entry)
    summary["top_missing_nodes"] = missing_nodes.most_common(10)
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="批量审计真实夹具的 run/coverage 与可选填表验证")
    parser.add_argument("--fixtures", default=str(ROOT / "fixtures" / "real"))
    parser.add_argument(
        "--profile",
        default=str(ROOT / "spreading" / "profiles" / "rating_spreading_template_v1.yaml"),
    )
    parser.add_argument("--template", help="修复版空白模板 xlsx；提供后对通过预检的夹具填表验证")
    parser.add_argument("--out-dir", default=str(ROOT / "reports" / "audit"))
    parser.add_argument("--out", default=str(ROOT / "reports" / "audit" / "summary.json"))
    args = parser.parse_args(argv)
    try:
        summary = audit_fixtures(
            args.fixtures,
            args.profile,
            template_path=args.template,
            out_dir=args.out_dir,
        )
    except (OSError, ValueError) as exc:
        print(f"audit-fixtures FAIL: {exc}", file=sys.stderr)
        return 1
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8"
    )
    print(
        f"total={summary['total']} passed={len(summary['passed'])} "
        f"blocked={len(summary['blocked'])} errors={len(summary['errors'])}"
    )
    print(f"summary: {out_path}")
    return 0 if not summary["errors"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

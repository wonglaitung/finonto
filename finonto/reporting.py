from __future__ import annotations

from typing import Any

from .models import CheckResult, Finding
from .projection import ProjectionParams

BASE_FIELDS = (
    "revenue",
    "operating_cash_flow",
    "capex",
    "free_cash_flow",
    "beginning_cash",
    "ending_cash",
    "net_change_in_cash",
    "debt_repaid",
    "interest_bearing_debt",
    "notes_and_accounts_receivable",
    "inventories",
    "notes_and_accounts_payable",
)
PARAM_FIELDS = (
    "growth",
    "capex_ratio",
    "debt_repayment",
    "years",
    "gross_margin",
    "ar_days",
    "inventory_days",
    "ap_days",
    "interest_rate",
    "opening_debt",
    "min_cash",
    "revolver_capacity",
)
SCENARIO_FIELDS = ("year", "free_cash_flow", "ending_cash", "revolver_draw", "shortfall")


def _fmt(value: Any) -> str:
    if value is None:
        return "—"
    if isinstance(value, float):
        return f"{value:,.2f}"
    return str(value)


def _table(headers: tuple[str, ...], rows: list[tuple[Any, ...]]) -> list[str]:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(_fmt(value) for value in row) + " |")
    return lines


STATUS_LABEL = {
    "matched": "通过",
    "discrepancy": "异常",
    "missing_node": "缺依赖",
    "computed": "已算",
    "error": "错误",
}


def _analyst_checklist(
    base: dict[str, Any],
    rows: list[dict[str, Any]],
    findings: list[Finding],
    source_check: dict[str, Any] | None,
    checks: list[CheckResult] | None,
) -> list[str]:
    status = {check.relation_id: check.status for check in checks or []}

    def _state(name: str) -> str:
        return STATUS_LABEL.get(status.get(name, ""), "未核")

    present = [field for field in BASE_FIELDS if base.get(field) is not None]
    missing = [field for field in BASE_FIELDS if base.get(field) is None]
    cfo = base.get("operating_cash_flow")
    capex = base.get("capex")
    fcf_value = None if cfo is None or capex is None else round(cfo - capex, 2)
    fcf = "未算（缺 CFO/capex）" if fcf_value is None else f"{fcf_value:,.2f}"
    last = rows[-1] if rows else {}
    ending = _fmt(last.get("ending_cash"))
    scenario_summary = (
        f"第 {last.get('year', '—')} 年期末现金 {ending}；"
        f"循环贷 {_fmt(last.get('revolver_draw', 0))}；缺口 {_fmt(last.get('shortfall', 0))}"
        if last
        else "未生成情景"
    )
    rule_ids = sorted({finding.rule_id for finding in findings})
    if source_check is None:
        source_state = "未附带（由 A 的 check-source 单独确认）"
    elif source_check.get("passed"):
        source_state = f"{source_check.get('ok', 0)}/{source_check.get('rows', 0)} 行通过"
    else:
        source_state = "失败"
    items = [
        (
            "原文核验",
            source_state,
            "check-source",
        ),
        (
            "期间/口径",
            f"{base.get('period') or '—'} / {base.get('scope') or '—'} / {base.get('currency') or '—'}",
            "夹具指令",
        ),
        (
            "关键字段",
            f"已取 {len(present)}/{len(BASE_FIELDS)}；缺 {', '.join(missing) or '无'}",
            "历史底座",
        ),
        ("现金桥", _state("cash_bridge"), "checks.cash_bridge"),
        ("滚动勾稽", _state("cash_rollforward"), "checks.cash_rollforward"),
        ("资产恒等", _state("balance_sheet_identity"), "checks.balance_sheet_identity"),
        ("盈利现金方向", _state("earnings_cash_alignment"), "checks.earnings_cash_alignment"),
        ("自由现金流", fcf, "forecast-input: CFO - capex"),
        ("偿债覆盖", _state("debt_service_coverage"), "checks.debt_service_coverage"),
        ("融资依赖", _state("financing_dependence"), "checks.financing_dependence"),
        ("情景现金", scenario_summary, "project"),
        ("规则发现", f"{len(findings)} 条：{', '.join(rule_ids) or '无'}", "rules"),
        ("未做", "OCR/字体修复、预测假设生成、跨币种换算、新准则判断", "边界"),
    ]
    return _table(("检查项", "结果", "依据"), items)


def render_forecast_report(
    *,
    source: str,
    market: str,
    period: str,
    currency: str,
    base: dict[str, Any],
    params: ProjectionParams,
    rows: list[dict[str, Any]],
    findings: list[Finding],
    source_check: dict[str, Any] | None,
    checks: list[CheckResult] | None = None,
    scenarios: dict[str, list[dict[str, Any]]] | None = None,
    sensitivity_rows: list[dict[str, Any]] | None = None,
) -> str:
    lines = [
        "# 现金流预测报告",
        "",
        f"- 来源：`{source}`",
        f"- 市场：{market}；期间：{period}；口径：{base.get('scope', '')}；币种：{currency}",
        "- 单位：基准单位（元/港币元）；假设由调用方显式给出，代码不做隐含预测。",
        (
            f"- 原文校验：{source_check.get('ok', 0)}/{source_check.get('rows', 0)} 行通过 check-source。"
            if source_check is not None
            else "- 原文校验：未附带（由 A 的 check-source 单独确认）。"
        ),
        "",
        "## 1. 历史底座",
        "",
    ]
    lines.extend(
        _table(
            ("字段", "值"),
            [(field, base.get(field)) for field in BASE_FIELDS],
        )
    )
    lines.extend(["", "## 2. 假设（用户提供）", ""])
    lines.extend(
        _table(
            ("参数", "值"),
            [(field, getattr(params, field)) for field in PARAM_FIELDS],
        )
    )
    lines.extend(["", "## 3. 基准情景", ""])
    lines.extend(
        _table(
            SCENARIO_FIELDS,
            [tuple(row.get(field) for field in SCENARIO_FIELDS) for row in rows],
        )
    )
    if scenarios:
        lines.extend(["", "## 4. 多情景对比", ""])
        for name, scenario_rows in sorted(scenarios.items()):
            lines.extend([f"### {name}", ""])
            lines.extend(
                _table(
                    SCENARIO_FIELDS,
                    [tuple(row.get(field) for field in SCENARIO_FIELDS) for row in scenario_rows],
                )
            )
            lines.append("")
    if sensitivity_rows:
        lines.extend(["## 5. 敏感性矩阵", ""])
        lines.extend(
            _table(
                ("growth", "capex_ratio", "free_cash_flow", "ending_cash"),
                [
                    (
                        row.get("growth"),
                        row.get("capex_ratio"),
                        row.get("free_cash_flow"),
                        row.get("ending_cash"),
                    )
                    for row in sensitivity_rows
                ],
            )
        )
        lines.append("")
    lines.extend(["## 6. 规则发现", ""])
    if findings:
        for finding in sorted(findings, key=lambda item: (item.severity, item.rule_id)):
            lines.append(
                f"- [{finding.severity}] {finding.rule_id} {finding.title}：{finding.message}"
            )
    else:
        lines.append("- 无")
    lines.extend(["", "## 7. 分析师复核清单", ""])
    lines.extend(_analyst_checklist(base, rows, findings, source_check, checks))
    lines.extend(
        [
            "",
            "## 8. 边界",
            "",
            "- 只提供历史底座上的算术情景；不含概率、折现、税务明细和完整营运资本融资结构。",
            "- 未抽取到的字段显示为空，不会用模型补数。",
            "- 情景结论须由人结合业务假设判断；本报告不替代信用审批或投资结论。",
            "",
        ]
    )
    return "\n".join(lines)

from __future__ import annotations

from typing import Any

from .models import Finding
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
    source_check: dict[str, Any],
    scenarios: dict[str, list[dict[str, Any]]] | None = None,
    sensitivity_rows: list[dict[str, Any]] | None = None,
) -> str:
    lines = [
        "# 现金流预测报告",
        "",
        f"- 来源：`{source}`",
        f"- 市场：{market}；期间：{period}；口径：consolidated；币种：{currency}",
        "- 单位：基准单位（元/港币元）；假设由调用方显式给出，代码不做隐含预测。",
        f"- 原文校验：{source_check.get('ok', 0)}/{source_check.get('rows', 0)} 行通过 check-source。",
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
    lines.extend(
        [
            "",
            "## 7. 边界",
            "",
            "- 只提供历史底座上的算术情景；不含概率、折现、税务明细和完整营运资本融资结构。",
            "- 未抽取到的字段显示为空，不会用模型补数。",
            "- 情景结论须由人结合业务假设判断；本报告不替代信用审批或投资结论。",
            "",
        ]
    )
    return "\n".join(lines)

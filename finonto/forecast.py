from __future__ import annotations

from typing import Any

from .models import Report

NODE_FIELDS = (
    "cash_and_equivalents",
    "restricted_cash",
    "operating_cash_flow",
    "capex",
    "investing_cash_flow",
    "financing_cash_flow",
    "net_change_in_cash",
    "beginning_cash",
    "ending_cash",
    "debt_repaid",
    "short_term_debt",
    "notes_and_accounts_receivable",
    "inventories",
    "notes_and_accounts_payable",
    "revenue",
    "net_profit_attributable",
    "net_profit_total",
)
DERIVED_FIELDS = (
    "usable_cash",
    "free_cash_flow",
    "cash_reconciliation_gap",
    "short_term_debt",
    "interest_bearing_debt",
)


def forecast_input(report: Report) -> dict[str, Any]:
    values = [value for group in report.nodes.values() for value in group]
    consolidated = [value for value in values if value.scope == "consolidated"]
    selected = consolidated or values
    scope = selected[0].scope if selected else ""
    period = max({value.period for value in selected}, default="")
    currencies = sorted({value.currency for value in selected if value.period == period})
    currency = currencies[0] if currencies else ""

    payload: dict[str, Any] = {
        "period": period,
        "scope": scope,
        "currency": currency,
        "source": report.source,
        "findings": sorted({finding.rule_id for finding in report.findings}),
    }
    for node_id in NODE_FIELDS:
        payload[node_id] = _pick(report, node_id, period, scope, currency)
    for name in DERIVED_FIELDS:
        key = f"{name}@{period}@{scope}@{currency}"
        payload[name] = report.derived.get(key)
    return dict(sorted(payload.items()))


def _pick(report: Report, node_id: str, period: str, scope: str, currency: str) -> float | None:
    for value in report.nodes.get(node_id, []):
        if value.period == period and value.scope == scope and value.currency == currency:
            return value.value_base
    return None

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

from .forecast import forecast_input
from .models import Report


@dataclass(frozen=True)
class ProjectionParams:
    growth: float
    capex_ratio: float
    debt_repayment: float
    years: int = 3
    gross_margin: float | None = None
    ar_days: float | None = None
    inventory_days: float | None = None
    ap_days: float | None = None
    interest_rate: float | None = None
    opening_debt: float | None = None
    min_cash: float | None = None
    revolver_capacity: float | None = None

    def validate(self) -> None:
        if self.growth <= -1:
            raise ValueError("growth 必须大于 -1")
        if self.capex_ratio < 0:
            raise ValueError("capex_ratio 不得为负")
        if self.debt_repayment < 0:
            raise ValueError("debt_repayment 不得为负")
        if self.years < 1:
            raise ValueError("years 必须至少为 1")
        working = (self.gross_margin, self.ar_days, self.inventory_days, self.ap_days)
        if any(value is not None for value in working) and any(value is None for value in working):
            raise ValueError("营运资本参数必须同时给出 gross_margin/ar_days/inventory_days/ap_days")
        if self.gross_margin is not None and not 0 <= self.gross_margin <= 1:
            raise ValueError("gross_margin 必须在 0 到 1 之间")
        for name in ("ar_days", "inventory_days", "ap_days"):
            value = getattr(self, name)
            if value is not None and value < 0:
                raise ValueError(f"{name} 不得为负")
        if self.interest_rate is not None and self.interest_rate < 0:
            raise ValueError("interest_rate 不得为负")
        if self.min_cash is not None and self.min_cash < 0:
            raise ValueError("min_cash 不得为负")
        if self.revolver_capacity is not None and self.revolver_capacity < 0:
            raise ValueError("revolver_capacity 不得为负")

    @property
    def working_capital_enabled(self) -> bool:
        return self.gross_margin is not None


def project(report: Report, params: ProjectionParams) -> list[dict[str, Any]]:
    params.validate()
    base = forecast_input(report)
    revenue = base.get("revenue")
    cfo = base.get("operating_cash_flow")
    cash = base.get("ending_cash")
    debt = (
        params.opening_debt
        if params.opening_debt is not None
        else base.get("interest_bearing_debt")
    )
    prior_receivables = base.get("notes_and_accounts_receivable")
    prior_inventory = base.get("inventories")
    prior_payables = base.get("notes_and_accounts_payable")
    prior_wc = (
        None
        if prior_receivables is None or prior_inventory is None or prior_payables is None
        else prior_receivables + prior_inventory - prior_payables
    )
    rows: list[dict[str, Any]] = []
    for year in range(1, params.years + 1):
        factor = (1 + params.growth) ** year
        revenue_y = None if revenue is None else round(revenue * factor, 2)
        cfo_y = None if cfo is None else round(cfo * factor, 2)
        capex_base = revenue_y if revenue_y is not None else cfo_y
        capex_y = None if capex_base is None else round(capex_base * params.capex_ratio, 2)
        cogs = (
            None
            if revenue_y is None or params.gross_margin is None
            else round(revenue_y * (1 - params.gross_margin), 2)
        )
        receivables = (
            None
            if revenue_y is None or params.ar_days is None
            else round(revenue_y * params.ar_days / 365, 2)
        )
        inventory = (
            None
            if cogs is None or params.inventory_days is None
            else round(cogs * params.inventory_days / 365, 2)
        )
        payables = (
            None
            if cogs is None or params.ap_days is None
            else round(cogs * params.ap_days / 365, 2)
        )
        working_capital = (
            None
            if receivables is None or inventory is None or payables is None
            else round(receivables + inventory - payables, 2)
        )
        delta_wc = (
            None
            if working_capital is None or prior_wc is None
            else round(working_capital - prior_wc, 2)
        )
        if working_capital is not None:
            prior_wc = working_capital
        opening_debt = debt
        interest = (
            None
            if debt is None or params.interest_rate is None
            else round(debt * params.interest_rate, 2)
        )
        closing_debt = None if debt is None else round(max(0.0, debt - params.debt_repayment), 2)
        debt = closing_debt
        adjustments = [value for value in (delta_wc, interest) if value is not None]
        fcf = (
            None
            if cfo_y is None or capex_y is None
            else round(cfo_y - capex_y - sum(adjustments), 2)
        )
        cash_before = (
            None if cash is None or fcf is None else round(cash + fcf - params.debt_repayment, 2)
        )
        revolver_draw = 0.0
        shortfall = 0.0
        if (
            cash_before is not None
            and params.min_cash is not None
            and cash_before < params.min_cash
        ):
            needed = round(params.min_cash - cash_before, 2)
            revolver_draw = (
                needed
                if params.revolver_capacity is None
                else round(min(needed, params.revolver_capacity), 2)
            )
            shortfall = round(needed - revolver_draw, 2)
        cash = None if cash_before is None else round(cash_before + revolver_draw, 2)
        row: dict[str, Any] = {
            "year": year,
            "revenue": revenue_y,
            "cost_of_sales": cogs,
            "operating_cash_flow": cfo_y,
            "capex": capex_y,
            "receivables": receivables,
            "inventories": inventory,
            "payables": payables,
            "working_capital": working_capital,
            "delta_working_capital": delta_wc,
            "opening_debt": opening_debt,
            "interest": interest,
            "closing_debt": closing_debt,
            "free_cash_flow": fcf,
            "debt_repayment": params.debt_repayment,
            "cash_before_revolver": cash_before,
            "revolver_draw": revolver_draw,
            "shortfall": shortfall,
            "ending_cash": cash,
        }
        rows.append(
            {
                key: value
                for key, value in row.items()
                if value is not None or key in ("year", "revolver_draw", "shortfall")
            }
        )
    return rows


def project_scenarios(
    report: Report, scenarios: Mapping[str, ProjectionParams]
) -> dict[str, list[dict[str, Any]]]:
    return {name: project(report, params) for name, params in sorted(scenarios.items())}


def sensitivity(
    report: Report,
    params: ProjectionParams,
    growth_values: Sequence[float],
    capex_values: Sequence[float],
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for growth in growth_values:
        for capex_ratio in capex_values:
            variant = replace(params, growth=growth, capex_ratio=capex_ratio)
            projected = project(report, variant)
            last = projected[-1]
            rows.append(
                {
                    "growth": growth,
                    "capex_ratio": capex_ratio,
                    "free_cash_flow": last.get("free_cash_flow"),
                    "ending_cash": last.get("ending_cash"),
                }
            )
    return rows

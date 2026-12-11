from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .forecast import forecast_input
from .models import Report


@dataclass(frozen=True)
class ProjectionParams:
    growth: float
    capex_ratio: float
    debt_repayment: float
    years: int = 3

    def validate(self) -> None:
        if self.growth <= -1:
            raise ValueError("growth 必须大于 -1")
        if self.capex_ratio < 0:
            raise ValueError("capex_ratio 不得为负")
        if self.debt_repayment < 0:
            raise ValueError("debt_repayment 不得为负")
        if self.years < 1:
            raise ValueError("years 必须至少为 1")


def project(report: Report, params: ProjectionParams) -> list[dict[str, Any]]:
    params.validate()
    base = forecast_input(report)
    revenue = base.get("revenue")
    cfo = base.get("operating_cash_flow")
    cash = base.get("ending_cash")
    rows: list[dict[str, Any]] = []
    for year in range(1, params.years + 1):
        factor = (1 + params.growth) ** year
        revenue_y = None if revenue is None else round(revenue * factor, 2)
        cfo_y = None if cfo is None else round(cfo * factor, 2)
        capex_base = revenue_y if revenue_y is not None else cfo_y
        capex_y = None if capex_base is None else round(capex_base * params.capex_ratio, 2)
        fcf = None if cfo_y is None or capex_y is None else round(cfo_y - capex_y, 2)
        cash = None if cash is None or fcf is None else round(cash + fcf - params.debt_repayment, 2)
        rows.append(
            {
                "year": year,
                "revenue": revenue_y,
                "operating_cash_flow": cfo_y,
                "capex": capex_y,
                "free_cash_flow": fcf,
                "debt_repayment": params.debt_repayment,
                "ending_cash": cash,
            }
        )
    return rows

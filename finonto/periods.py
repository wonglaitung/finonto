from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import replace
from typing import Any

DEFAULT_PERIOD_SLOTS: dict[str, str] = {
    "current": "2025-12-31",
    "prior": "2024-12-31",
}


def parse_period_map(items: Iterable[str] | None) -> dict[str, str]:
    result = dict(DEFAULT_PERIOD_SLOTS)
    for item in items or []:
        slot, sep, period = item.partition("=")
        if not sep or not slot.strip() or not period.strip():
            raise ValueError(f"非法 --period-map 参数 {item!r}，格式 slot=YYYY-MM-DD")
        result[slot.strip()] = period.strip()
    if set(result) != set(DEFAULT_PERIOD_SLOTS):
        raise ValueError("period_map 必须同时绑定 current 与 prior")
    return result


def resolve_period(period: str | None, period_map: Mapping[str, str]) -> str | None:
    if period is None:
        return None
    return str(period_map.get(period, period))


def resolve_profile_periods(profile: Any, period_map: Mapping[str, str]) -> Any:
    return replace(
        profile,
        cells=tuple(
            replace(cell, period=resolve_period(cell.period, period_map)) for cell in profile.cells
        ),
        period_columns={
            str(resolve_period(period, period_map)): columns
            for period, columns in profile.period_columns.items()
        },
    )


def resolve_reconciliation_periods(
    spec: Mapping[str, Any], period_map: Mapping[str, str]
) -> dict[str, Any]:
    data: dict[str, Any] = dict(spec)
    data["reconciliations"] = [
        {
            **item,
            "period": resolve_period(
                str(item.get("period")) if item.get("period") else None, period_map
            ),
        }
        if "period" in item
        else item
        for item in (spec.get("reconciliations") or [])
    ]
    source = spec.get("source") or {}
    if isinstance(source, dict):
        data["source"] = {
            **source,
            "duplicate_allowlist": [
                {
                    **entry,
                    "period": resolve_period(
                        str(entry.get("period")) if entry.get("period") else None, period_map
                    ),
                }
                if "period" in entry
                else entry
                for entry in (source.get("duplicate_allowlist") or [])
            ],
        }
    return data

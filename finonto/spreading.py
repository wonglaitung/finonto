from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from .units import normalize_label

CELL_KINDS = {"node", "formula", "raw_label", "constant", "ignore"}


class SpreadingProfileError(ValueError):
    pass


@dataclass(frozen=True)
class RawLabelRequirement:
    label: str
    period: str | None = None
    scope: str | None = None
    currency: str | None = None


@dataclass(frozen=True)
class CellMapping:
    sheet: str
    cell: str
    kind: str
    source: str | None = None
    expr: str | None = None
    period: str | None = None
    scope: str | None = None
    currency: str | None = None
    value: Any = None


@dataclass(frozen=True)
class TemplateProfile:
    template_id: str
    version: str
    cells: tuple[CellMapping, ...]
    period_columns: dict[str, dict[str, str]] = field(default_factory=dict)
    required_nodes: tuple[str, ...] = ()
    required_raw_labels: tuple[RawLabelRequirement, ...] = ()


def load_template_profile(path: str | Path) -> TemplateProfile:
    path = Path(path)
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise SpreadingProfileError(f"模板 profile 不存在: {path}") from exc
    except yaml.YAMLError as exc:
        raise SpreadingProfileError(f"模板 profile YAML 解析失败: {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise SpreadingProfileError(f"模板 profile 顶层必须为映射: {path}")

    template_id = _required_str(data, "template_id", path)
    version = _required_str(data, "version", path)
    raw_cells = data.get("cells")
    if not isinstance(raw_cells, list):
        raise SpreadingProfileError(f"模板 profile cells 必须为列表: {path}")

    cells: list[CellMapping] = []
    seen: set[tuple[str, str]] = set()
    for raw in raw_cells:
        if not isinstance(raw, dict):
            raise SpreadingProfileError(f"模板 profile cell 必须为映射: {path}")
        cell = CellMapping(
            sheet=_required_str(raw, "sheet", path),
            cell=_required_str(raw, "cell", path),
            kind=_required_str(raw, "kind", path),
            source=_optional_str(raw.get("source")),
            expr=_optional_str(raw.get("expr")),
            period=_optional_str(raw.get("period")),
            scope=_optional_str(raw.get("scope")),
            currency=_optional_str(raw.get("currency")),
            value=raw.get("value"),
        )
        if cell.kind not in CELL_KINDS:
            raise SpreadingProfileError(
                f"模板 profile 未知 cell kind={cell.kind!r}: {cell.sheet}!{cell.cell}"
            )
        if cell.kind in {"node", "raw_label"} and not cell.source:
            raise SpreadingProfileError(f"模板 profile cell 缺少 source: {cell.sheet}!{cell.cell}")
        if cell.kind == "formula" and not (cell.expr or cell.source):
            raise SpreadingProfileError(f"模板 profile formula 缺少 expr: {cell.sheet}!{cell.cell}")
        if cell.kind == "constant" and cell.value is None:
            raise SpreadingProfileError(
                f"模板 profile constant 缺少 value: {cell.sheet}!{cell.cell}"
            )
        key = (cell.sheet.upper(), cell.cell.upper())
        if key in seen:
            raise SpreadingProfileError(f"模板 profile 重复 cell: {cell.sheet}!{cell.cell}")
        seen.add(key)
        cells.append(cell)

    period_columns_raw = data.get("period_columns") or {}
    if not isinstance(period_columns_raw, dict):
        raise SpreadingProfileError(f"模板 profile period_columns 必须为映射: {path}")
    period_columns: dict[str, dict[str, str]] = {}
    for period, sheets in period_columns_raw.items():
        if not isinstance(sheets, dict):
            raise SpreadingProfileError(f"模板 profile period_columns[{period}] 必须为映射")
        period_columns[str(period)] = {str(k): str(v) for k, v in sheets.items()}

    required_nodes_raw = data.get("required_nodes") or []
    if not isinstance(required_nodes_raw, list):
        raise SpreadingProfileError(f"模板 profile required_nodes 必须为列表: {path}")
    required_nodes = tuple(str(node) for node in required_nodes_raw)

    required_raw_raw = data.get("required_raw_labels") or []
    if not isinstance(required_raw_raw, list):
        raise SpreadingProfileError(f"模板 profile required_raw_labels 必须为列表: {path}")
    required_raw_labels: list[RawLabelRequirement] = []
    for raw in required_raw_raw:
        if isinstance(raw, str):
            required_raw_labels.append(RawLabelRequirement(label=raw))
            continue
        if not isinstance(raw, dict):
            raise SpreadingProfileError(f"模板 profile required_raw_labels 条目必须为映射: {path}")
        required_raw_labels.append(
            RawLabelRequirement(
                label=_required_str(raw, "label", path),
                period=_optional_str(raw.get("period")),
                scope=_optional_str(raw.get("scope")),
                currency=_optional_str(raw.get("currency")),
            )
        )

    return TemplateProfile(
        template_id=template_id,
        version=version,
        cells=tuple(cells),
        period_columns=period_columns,
        required_nodes=required_nodes,
        required_raw_labels=tuple(required_raw_labels),
    )


def coverage_preflight(parsed: Mapping[str, Any], profile: TemplateProfile) -> dict[str, Any]:
    nodes = parsed.get("nodes") or {}
    raw_rows = parsed.get("raw_rows") or []

    missing_nodes: list[str] = []
    for node_id in profile.required_nodes:
        if not nodes.get(node_id):
            missing_nodes.append(node_id)

    missing_raw_labels: list[str] = []
    for requirement in profile.required_raw_labels:
        if not _has_raw_label(raw_rows, requirement):
            missing_raw_labels.append(_format_raw_requirement(requirement))

    missing_cells: list[str] = []
    for cell in profile.cells:
        if cell.kind == "node":
            values = nodes.get(str(cell.source)) or []
            if not values:
                missing_cells.append(f"{cell.sheet}!{cell.cell}")
                continue
            if cell.period and not any(
                str(value.get("period")) == cell.period
                for value in values
                if isinstance(value, Mapping)
            ):
                missing_cells.append(f"{cell.sheet}!{cell.cell}")
        elif cell.kind == "raw_label":
            requirement = RawLabelRequirement(
                label=str(cell.source),
                period=cell.period,
                scope=cell.scope,
                currency=cell.currency,
            )
            if not _has_raw_label(raw_rows, requirement):
                missing_cells.append(f"{cell.sheet}!{cell.cell}")

    return {
        "template_id": profile.template_id,
        "version": profile.version,
        "missing_nodes": sorted(missing_nodes),
        "missing_raw_labels": sorted(missing_raw_labels),
        "missing_cells": sorted(missing_cells),
        "ok": not (missing_nodes or missing_raw_labels or missing_cells),
    }


def _has_raw_label(raw_rows: list[Any], requirement: RawLabelRequirement) -> bool:
    target = normalize_label(requirement.label)
    for row in raw_rows:
        if not isinstance(row, Mapping):
            continue
        if normalize_label(str(row.get("label", ""))) != target:
            continue
        if requirement.scope and row.get("scope") != requirement.scope:
            continue
        if requirement.currency and row.get("currency") != requirement.currency:
            continue
        if requirement.period:
            periods = [str(period) for period in (row.get("periods") or [])]
            if requirement.period not in periods:
                continue
        return True
    return False


def _format_raw_requirement(requirement: RawLabelRequirement) -> str:
    parts = [requirement.label]
    if requirement.period:
        parts.append(requirement.period)
    if requirement.scope:
        parts.append(requirement.scope)
    if requirement.currency:
        parts.append(requirement.currency)
    return " | ".join(parts)


def _required_str(data: Mapping[str, Any], key: str, path: Path) -> str:
    value = data.get(key)
    if value is None or str(value).strip() == "":
        raise SpreadingProfileError(f"模板 profile 缺少字段 {key}: {path}")
    return str(value)


def _optional_str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None

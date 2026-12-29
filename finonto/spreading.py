from __future__ import annotations

from collections.abc import Mapping
from contextlib import suppress
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from .expr import ExprError, MissingSymbol, evaluate, referenced_names
from .units import normalize_label, parse_number

CELL_KINDS = {"node", "formula", "raw_label", "adjustment", "constant", "ignore"}
TRANSFORMS = {"none", "negate", "abs", "positive", "negative", "negative_abs"}
TEMPLATE_RULES_PATH = (
    Path(__file__).resolve().parents[1]
    / "spreading"
    / "template_rules"
    / "rating_spreading_template_v1.yaml"
)
TEMPLATE_TAXONOMY_PATH = (
    Path(__file__).resolve().parents[1]
    / "spreading"
    / "template_taxonomy"
    / "rating_spreading_template_v1.yaml"
)


class SpreadingProfileError(ValueError):
    pass


class SpreadingFillError(ValueError):
    pass


@dataclass(frozen=True)
class RawLabelRequirement:
    label: str
    period: str | None = None
    scope: str | None = None
    currency: str | None = None
    page: int | None = None
    occurrence: int | None = None


@dataclass(frozen=True)
class VariableSpec:
    kind: str
    source: str
    page: int | None = None
    occurrence: int | None = None
    transform: str = "none"
    optional: bool = False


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
    page: int | None = None
    occurrence: int | None = None
    transform: str = "none"
    optional: bool = False
    note: str | None = None


@dataclass(frozen=True)
class TemplateProfile:
    template_id: str
    version: str
    cells: tuple[CellMapping, ...]
    period_columns: dict[str, dict[str, str]] = field(default_factory=dict)
    required_nodes: tuple[str, ...] = ()
    required_raw_labels: tuple[RawLabelRequirement, ...] = ()
    value_scale: float = 1.0
    variables: dict[str, VariableSpec] = field(default_factory=dict)


def _cell_sources(cell: CellMapping, variables: Mapping[str, VariableSpec]) -> set[str]:
    if cell.kind in {"node", "raw_label", "adjustment"} and cell.source:
        return {str(cell.source)}
    if cell.kind == "formula":
        sources: set[str] = set()
        for name in referenced_names(cell.expr or ""):
            variable = variables.get(name)
            sources.add(variable.source if variable else name)
        return sources
    return set()


def validate_template_semantics(profile: TemplateProfile, rules_path: str | Path) -> None:
    path = Path(rules_path)
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise SpreadingProfileError(f"模板语义规则不存在: {path}") from exc
    except yaml.YAMLError as exc:
        raise SpreadingProfileError(f"模板语义规则 YAML 解析失败: {path}: {exc}") from exc
    if not isinstance(data, dict) or data.get("template_id") != profile.template_id:
        raise SpreadingProfileError(f"模板语义规则 template_id 不匹配: {path}")
    rules = data.get("rules")
    if not isinstance(rules, list):
        raise SpreadingProfileError(f"模板语义规则 rules 必须为列表: {path}")
    cells = {(cell.sheet.upper(), cell.cell.upper()): cell for cell in profile.cells}
    for rule in rules:
        if not isinstance(rule, dict):
            raise SpreadingProfileError(f"模板语义规则条目必须为映射: {path}")
        sheet = str(rule.get("sheet") or "").upper()
        forbidden = {str(item) for item in (rule.get("forbidden_sources") or [])}
        targets = {str(item).upper() for item in (rule.get("cells") or [])}
        if not sheet or not forbidden or not targets:
            raise SpreadingProfileError(f"模板语义规则字段不完整: {rule.get('id')}")
        for coordinate in targets:
            cell = cells.get((sheet, coordinate))
            if cell is None:
                continue
            overlap = _cell_sources(cell, profile.variables) & forbidden
            if overlap:
                raise SpreadingProfileError(
                    f"模板语义规则 {rule.get('id')} 违反: {sheet}!{coordinate} "
                    f"写入 {sorted(overlap)}；{rule.get('message') or ''}".rstrip()
                )


def _row_number(cell: str) -> int:
    digits = "".join(ch for ch in cell if ch.isdigit())
    if not digits:
        raise SpreadingProfileError(f"非法模板 cell: {cell}")
    return int(digits)


def _non_node_sources(cell: CellMapping, variables: Mapping[str, VariableSpec]) -> set[str]:
    if cell.kind in {"raw_label", "adjustment"} and cell.source:
        return {str(cell.source)}
    if cell.kind != "formula":
        return set()
    raw: set[str] = set()
    for name in referenced_names(cell.expr or ""):
        variable = variables.get(name)
        if variable is not None and variable.kind in {"raw_label", "adjustment"}:
            raw.add(str(variable.source))
    return raw


def validate_template_taxonomy(profile: TemplateProfile, taxonomy_path: str | Path) -> None:
    path = Path(taxonomy_path)
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise SpreadingProfileError(f"模板分類本體不存在: {path}") from exc
    except yaml.YAMLError as exc:
        raise SpreadingProfileError(f"模板分類本體 YAML 解析失敗: {path}: {exc}") from exc
    if not isinstance(data, dict) or data.get("template_id") != profile.template_id:
        raise SpreadingProfileError(f"模板分類本體 template_id 不匹配: {path}")
    sections_raw = data.get("sections")
    rows = data.get("rows")
    if not isinstance(sections_raw, list) or not isinstance(rows, dict):
        raise SpreadingProfileError(f"模板分類本體缺少 sections/rows: {path}")
    sections: dict[str, dict[str, Any]] = {}
    for section in sections_raw:
        if not isinstance(section, dict) or not section.get("id"):
            raise SpreadingProfileError(f"模板分類本體 section 非法: {path}")
        sections[str(section["id"])] = section
    for cell in profile.cells:
        if cell.kind == "ignore":
            continue
        key = f"{cell.sheet}!{_row_number(cell.cell)}"
        entry = rows.get(key)
        if not isinstance(entry, dict):
            raise SpreadingProfileError(f"模板分類本體缺少 row: {key}")
        section_id = str(entry.get("section") or "")
        section = sections.get(section_id)
        if section is None:
            raise SpreadingProfileError(f"模板分類本體 row {key} 引用未知 section: {section_id}")
        if str(section.get("sheet")) != cell.sheet:
            raise SpreadingProfileError(f"模板分類本體 row {key} section sheet 不一致")
        kind = str(entry.get("kind") or "")
        if kind not in {"standard", "custom", "aggregate"}:
            raise SpreadingProfileError(f"模板分類本體 row {key} 未知 kind: {kind!r}")
        if kind == "standard":
            raw_sources = _non_node_sources(cell, profile.variables)
            if raw_sources:
                raise SpreadingProfileError(
                    f"模板分類本體 {key} standard row 不得使用 raw_label/adjustment 來源 "
                    f"{sorted(raw_sources)}; 只有 custom/aggregate row 可用 raw_label"
                )
        if kind in {"custom", "aggregate"} and entry.get("note_required") and not cell.note:
            raise SpreadingProfileError(f"模板分類本體 {kind} row 缺少 note: {key}")
        sources = _cell_sources(cell, profile.variables)
        accepts = {str(item) for item in (entry.get("accepts") or [])}
        extra = sources - accepts
        if extra:
            raise SpreadingProfileError(
                f"模板分類本體 {key}（{section_id}）不接受來源 {sorted(extra)}；"
                f"允許 {sorted(accepts)}"
            )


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
            page=_optional_positive_int(raw.get("page"), "page", path, raw),
            occurrence=_optional_positive_int(raw.get("occurrence"), "occurrence", path, raw),
            transform=_transform(raw.get("transform"), path, raw),
            optional=_optional_bool(raw.get("optional"), "optional", path, raw),
            note=_optional_str(raw.get("note")),
        )
        if cell.kind not in CELL_KINDS:
            raise SpreadingProfileError(
                f"模板 profile 未知 cell kind={cell.kind!r}: {cell.sheet}!{cell.cell}"
            )
        if cell.kind in {"node", "raw_label", "adjustment"} and not cell.source:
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

    variables_raw = data.get("variables") or {}
    if not isinstance(variables_raw, dict):
        raise SpreadingProfileError(f"模板 profile variables 必须为映射: {path}")
    variables: dict[str, VariableSpec] = {}
    for name, item in variables_raw.items():
        if not str(name).strip():
            raise SpreadingProfileError(f"模板 profile variable 名称为空: {path}")
        if not isinstance(item, dict):
            raise SpreadingProfileError(f"模板 profile variable 必须为映射: {name}")
        kind = _required_str(item, "kind", path)
        if kind not in {"node", "raw_label", "adjustment"}:
            raise SpreadingProfileError(f"模板 profile variable kind 非法: {name}={kind!r}")
        variables[str(name)] = VariableSpec(
            kind=kind,
            source=_required_str(item, "source", path),
            page=_optional_positive_int(item.get("page"), "page", path, item),
            occurrence=_optional_positive_int(item.get("occurrence"), "occurrence", path, item),
            transform=_transform(item.get("transform"), path, item),
            optional=_optional_bool(item.get("optional"), "optional", path, item),
        )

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
                page=_optional_positive_int(raw.get("page"), "page", path, raw),
                occurrence=_optional_positive_int(raw.get("occurrence"), "occurrence", path, raw),
            )
        )

    try:
        value_scale = float(data.get("value_scale", 1.0))
    except (TypeError, ValueError) as exc:
        raise SpreadingProfileError(f"模板 profile value_scale 必须为数值: {path}") from exc
    if value_scale <= 0:
        raise SpreadingProfileError(f"模板 profile value_scale 必须大于 0: {path}")

    profile = TemplateProfile(
        template_id=template_id,
        version=version,
        cells=tuple(cells),
        period_columns=period_columns,
        required_nodes=required_nodes,
        required_raw_labels=tuple(required_raw_labels),
        value_scale=value_scale,
        variables=variables,
    )
    if template_id == "rating_spreading_template_v1":
        validate_template_semantics(profile, TEMPLATE_RULES_PATH)
        validate_template_taxonomy(profile, TEMPLATE_TAXONOMY_PATH)
    return profile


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
        if cell.kind == "ignore" or cell.kind == "constant":
            continue
        if cell.kind == "node":
            if (
                not cell.optional
                and _lookup_node(
                    parsed,
                    str(cell.source),
                    period=cell.period,
                    scope=cell.scope,
                    currency=cell.currency,
                    optional=True,
                )
                is None
            ):
                missing_cells.append(f"{cell.sheet}!{cell.cell}")
        elif cell.kind == "raw_label":
            requirement = RawLabelRequirement(
                label=str(cell.source),
                period=cell.period,
                scope=cell.scope,
                currency=cell.currency,
                page=cell.page,
                occurrence=cell.occurrence,
            )
            if not _has_raw_label(raw_rows, requirement) and not cell.optional:
                missing_cells.append(f"{cell.sheet}!{cell.cell}")
        elif cell.kind == "adjustment":
            if (
                not cell.optional
                and _lookup_adjustment(
                    parsed,
                    str(cell.source),
                    period=cell.period,
                    scope=cell.scope,
                    currency=cell.currency,
                    optional=True,
                )
                is None
            ):
                missing_cells.append(f"{cell.sheet}!{cell.cell}")
        elif cell.kind == "formula":
            expr = cell.expr or str(cell.source)
            try:
                names = referenced_names(expr)
            except ExprError:
                missing_cells.append(f"{cell.sheet}!{cell.cell}")
                continue
            missing_symbol = False
            for name in names:
                spec = profile.variables.get(name)
                if spec is not None:
                    if spec.optional:
                        continue
                    value = _lookup_variable(parsed, spec, cell)
                    if value is None:
                        missing_symbol = True
                        break
                elif (
                    _lookup_node(
                        parsed,
                        name,
                        period=cell.period,
                        scope=cell.scope,
                        currency=cell.currency,
                        optional=True,
                    )
                    is None
                ):
                    missing_symbol = True
                    break
            if missing_symbol and not cell.optional:
                missing_cells.append(f"{cell.sheet}!{cell.cell}")

    return {
        "template_id": profile.template_id,
        "version": profile.version,
        "missing_nodes": sorted(missing_nodes),
        "missing_raw_labels": sorted(missing_raw_labels),
        "missing_cells": sorted(missing_cells),
        "ok": not (missing_nodes or missing_raw_labels or missing_cells),
    }


def _raw_matches(
    raw_rows: list[Any],
    *,
    label: str,
    period: str | None,
    scope: str | None,
    currency: str | None,
    page: int | None,
) -> list[Mapping[str, Any]]:
    target = normalize_label(label)
    matches: list[Mapping[str, Any]] = []
    for row in raw_rows:
        if not isinstance(row, Mapping):
            continue
        if normalize_label(str(row.get("label", ""))) != target:
            continue
        if scope and row.get("scope") != scope:
            continue
        if currency and row.get("currency") != currency:
            continue
        if page is not None and _row_page(row) != page:
            continue
        if period:
            periods = [str(item) for item in (row.get("periods") or [])]
            if period not in periods:
                continue
        matches.append(row)
    return matches


def _has_raw_label(raw_rows: list[Any], requirement: RawLabelRequirement) -> bool:
    matches = _raw_matches(
        raw_rows,
        label=requirement.label,
        period=requirement.period,
        scope=requirement.scope,
        currency=requirement.currency,
        page=requirement.page,
    )
    if requirement.occurrence:
        return len(matches) >= requirement.occurrence
    return bool(matches)


def _row_page(row: Mapping[str, Any]) -> int | None:
    raw = row.get("page")
    if isinstance(raw, bool):
        return None
    try:
        return int(raw) if raw is not None else None
    except (TypeError, ValueError):
        return None


def _format_raw_requirement(requirement: RawLabelRequirement) -> str:
    parts = [requirement.label]
    if requirement.period:
        parts.append(requirement.period)
    if requirement.scope:
        parts.append(requirement.scope)
    if requirement.currency:
        parts.append(requirement.currency)
    if requirement.page is not None:
        parts.append(f"page={requirement.page}")
    if requirement.occurrence is not None:
        parts.append(f"occurrence={requirement.occurrence}")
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


def _optional_positive_int(value: Any, key: str, path: Path, raw: Mapping[str, Any]) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool):
        raise SpreadingProfileError(f"模板 profile {key} 必须为正整数: {path}: {raw!r}")
    if isinstance(value, float) and not value.is_integer():
        raise SpreadingProfileError(f"模板 profile {key} 必须为正整数: {path}: {raw!r}")
    try:
        number = int(value)
    except (TypeError, ValueError) as exc:
        raise SpreadingProfileError(f"模板 profile {key} 必须为正整数: {path}: {raw!r}") from exc
    if number <= 0:
        raise SpreadingProfileError(f"模板 profile {key} 必须为正整数: {path}: {raw!r}")
    return number


def _optional_bool(value: Any, key: str, path: Path, raw: Mapping[str, Any]) -> bool:
    if value is None:
        return False
    if not isinstance(value, bool):
        raise SpreadingProfileError(f"模板 profile {key} 必须为布尔值: {path}: {raw!r}")
    return value


def _transform(value: Any, path: Path, raw: Mapping[str, Any]) -> str:
    if value is None:
        return "none"
    text = str(value).strip()
    if text not in TRANSFORMS:
        raise SpreadingProfileError(
            f"模板 profile 未知 transform={text!r}: {path}: sheet={raw.get('sheet')}, "
            f"cell={raw.get('cell')}"
        )
    return text


def _provenance_records(
    parsed: Mapping[str, Any],
    profile: TemplateProfile,
    cell: CellMapping,
) -> list[dict[str, str]]:
    records: list[dict[str, str]] = []

    def add_node(node_id: str) -> None:
        for entry in (parsed.get("nodes") or {}).get(node_id) or []:
            if not isinstance(entry, Mapping):
                continue
            if cell.period and str(entry.get("period")) != cell.period:
                continue
            if cell.scope and entry.get("scope") != cell.scope:
                continue
            if cell.currency and entry.get("currency") != cell.currency:
                continue
            records.append(
                {
                    "kind": "node",
                    "source": node_id,
                    "page": str(_row_page(entry) or ""),
                    "period": str(entry.get("period") or ""),
                    "scope": str(entry.get("scope") or ""),
                    "currency": str(entry.get("currency") or ""),
                    "quote": str(entry.get("quote") or ""),
                }
            )

    def add_raw(label: str, page: int | None = None) -> None:
        for row in _raw_matches(
            list(parsed.get("raw_rows") or []),
            label=label,
            period=cell.period,
            scope=cell.scope,
            currency=cell.currency,
            page=page,
        ):
            records.append(
                {
                    "kind": "raw_label",
                    "source": label,
                    "page": str(_row_page(row) or ""),
                    "period": " | ".join(str(item) for item in (row.get("periods") or [])),
                    "scope": str(row.get("scope") or ""),
                    "currency": str(row.get("currency") or ""),
                    "quote": str(row.get("quote") or ""),
                }
            )

    def add_adjustment(adjustment_id: str) -> None:
        for entry in (parsed.get("template_adjustments") or {}).get(adjustment_id) or []:
            if not isinstance(entry, Mapping):
                continue
            if cell.period and str(entry.get("period")) != cell.period:
                continue
            if cell.scope and entry.get("scope") != cell.scope:
                continue
            if cell.currency and entry.get("currency") != cell.currency:
                continue
            records.append(
                {
                    "kind": "adjustment",
                    "source": adjustment_id,
                    "page": str(entry.get("page") or ""),
                    "period": str(entry.get("period") or ""),
                    "scope": str(entry.get("scope") or ""),
                    "currency": str(entry.get("currency") or ""),
                    "quote": str(entry.get("quote") or ""),
                }
            )

    if cell.kind == "node" and cell.source:
        add_node(str(cell.source))
    elif cell.kind == "raw_label" and cell.source:
        add_raw(str(cell.source), cell.page)
    elif cell.kind == "adjustment" and cell.source:
        add_adjustment(str(cell.source))
    elif cell.kind == "formula":
        for name in referenced_names(cell.expr or ""):
            spec = profile.variables.get(name)
            if spec is None:
                add_node(name)
            elif spec.kind == "node":
                add_node(spec.source)
            elif spec.kind == "adjustment":
                add_adjustment(spec.source)
            else:
                add_raw(spec.source, spec.page)
    return sorted(
        records,
        key=lambda item: (
            item["source"],
            item["period"],
            item["page"],
            item["quote"],
        ),
    )


def _provenance_comment(
    parsed: Mapping[str, Any],
    profile: TemplateProfile,
    cell: CellMapping,
) -> str | None:
    records = _provenance_records(parsed, profile, cell)
    parts: list[str] = []
    if records:
        parts.append("FINONTO SOURCE")
        for record in records:
            parts.extend(
                [
                    f"{record['kind']}={record['source']}",
                    f"page={record['page']} | period={record['period']} | "
                    f"scope={record['scope']} | currency={record['currency']}",
                    f"quote={record['quote']}",
                    "---",
                ]
            )
    if cell.note:
        parts.append(f"TEMPLATE NOTE={cell.note}")
    if not parts:
        return None
    return "\n".join(parts).rstrip("-\n")


def fill_template(
    parsed: Mapping[str, Any],
    profile: TemplateProfile,
    template_path: str | Path,
    out_path: str | Path,
) -> dict[str, Any]:
    preflight = coverage_preflight(parsed, profile)
    if not preflight["ok"]:
        raise SpreadingFillError(
            "覆盖检查失败: "
            f"missing_nodes={preflight['missing_nodes']}, "
            f"missing_raw_labels={preflight['missing_raw_labels']}, "
            f"missing_cells={preflight['missing_cells']}"
        )
    try:
        import openpyxl
    except ImportError as exc:
        raise SpreadingFillError("填写模板需要安装 openpyxl") from exc

    template_path = Path(template_path)
    out_path = Path(out_path)
    wb = openpyxl.load_workbook(template_path)
    filled: list[str] = []
    for cell in profile.cells:
        if cell.kind == "ignore":
            continue
        if cell.sheet not in wb.sheetnames:
            raise SpreadingFillError(f"模板缺少 sheet: {cell.sheet}")
        value = _mapping_value(parsed, profile, cell)
        if value is None:
            continue
        target = wb[cell.sheet][cell.cell]
        target.value = value
        comment_text = _provenance_comment(parsed, profile, cell)
        if comment_text is not None:
            from openpyxl.comments import Comment

            target.comment = Comment(comment_text, "FinOnto")
        filled.append(f"{cell.sheet}!{cell.cell}")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with suppress(AttributeError):
        wb.calculation.fullCalcOnLoad = True
    wb.save(out_path)
    return {
        "template_id": profile.template_id,
        "version": profile.version,
        "output": str(out_path),
        "filled_cells": sorted(filled),
        "preflight": preflight,
    }


def _mapping_value(parsed: Mapping[str, Any], profile: TemplateProfile, cell: CellMapping) -> Any:
    if cell.kind == "constant":
        return cell.value
    context = _cell_context(cell)
    if cell.kind == "node":
        value = _lookup_node(
            parsed,
            str(cell.source),
            period=cell.period,
            scope=cell.scope,
            currency=cell.currency,
            optional=cell.optional,
            context=context,
        )
        if value is None:
            return None
        return _apply_transform(value, cell.transform) * profile.value_scale
    if cell.kind == "adjustment":
        value = _lookup_adjustment(
            parsed,
            str(cell.source),
            period=cell.period,
            scope=cell.scope,
            currency=cell.currency,
            optional=cell.optional,
            context=context,
        )
        if value is None:
            return None
        return _apply_transform(value, cell.transform) * profile.value_scale
    if cell.kind == "raw_label":
        value = _lookup_raw(
            parsed,
            str(cell.source),
            period=cell.period,
            scope=cell.scope,
            currency=cell.currency,
            page=cell.page,
            occurrence=cell.occurrence,
            optional=cell.optional,
            context=context,
        )
        if value is None:
            return None
        return _apply_transform(value, cell.transform) * profile.value_scale
    if cell.kind == "formula":
        expr = cell.expr or str(cell.source)
        env: dict[str, float] = {}
        try:
            names = referenced_names(expr)
        except ExprError as exc:
            raise SpreadingFillError(f"公式非法 {context}: {expr}") from exc
        for name in names:
            spec = profile.variables.get(name)
            if spec is not None:
                value = _lookup_variable(parsed, spec, cell, context=context)
                if value is None:
                    if spec.optional:
                        env[name] = 0.0
                        continue
                    if cell.optional:
                        return None
                    raise SpreadingFillError(f"缺少 variable 值: {name} ({context})")
                env[name] = value
            else:
                value = _lookup_node(
                    parsed,
                    name,
                    period=cell.period,
                    scope=cell.scope,
                    currency=cell.currency,
                    optional=cell.optional,
                    context=context,
                )
                if value is None:
                    return None
                env[name] = value
        try:
            value = evaluate(expr, env)
        except (MissingSymbol, ExprError) as exc:
            raise SpreadingFillError(f"公式求值失败 {context}: {exc}") from exc
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise SpreadingFillError(f"公式结果不是数值 {context}: {value!r}")
        return _apply_transform(float(value), cell.transform) * profile.value_scale
    raise SpreadingFillError(f"未知 cell kind: {cell.kind}")


def _lookup_variable(
    parsed: Mapping[str, Any],
    spec: VariableSpec,
    cell: CellMapping,
    *,
    context: str = "",
) -> float | None:
    if spec.kind == "node":
        value = _lookup_node(
            parsed,
            spec.source,
            period=cell.period,
            scope=cell.scope,
            currency=cell.currency,
            optional=True,
            context=context,
        )
    elif spec.kind == "raw_label":
        value = _lookup_raw(
            parsed,
            spec.source,
            period=cell.period,
            scope=cell.scope,
            currency=cell.currency,
            page=spec.page,
            occurrence=spec.occurrence,
            optional=True,
            context=context,
        )
    else:
        value = _lookup_adjustment(
            parsed,
            spec.source,
            period=cell.period,
            scope=cell.scope,
            currency=cell.currency,
            optional=True,
            context=context,
        )
    if value is None:
        return None
    return _apply_transform(value, spec.transform)


def _lookup_node(
    parsed: Mapping[str, Any],
    node_id: str,
    *,
    period: str | None,
    scope: str | None,
    currency: str | None,
    optional: bool,
    context: str = "",
) -> float | None:
    nodes = parsed.get("nodes") or {}
    values = nodes.get(node_id) or []
    matches: list[float] = []
    for entry in values:
        if not isinstance(entry, Mapping):
            continue
        if period and str(entry.get("period")) != period:
            continue
        if scope and entry.get("scope") != scope:
            continue
        if currency and entry.get("currency") != currency:
            continue
        value = entry.get("value")
        if value is None:
            continue
        matches.append(float(value))
    if not matches:
        if optional:
            return None
        detail = f" ({context})" if context else ""
        raise SpreadingFillError(f"缺少 node 值: {node_id}{detail}")
    if not _all_close(matches):
        detail = f" ({context})" if context else ""
        raise SpreadingFillError(f"node 值不唯一: {node_id}{detail}")
    return matches[0]


def _lookup_adjustment(
    parsed: Mapping[str, Any],
    adjustment_id: str,
    *,
    period: str | None,
    scope: str | None,
    currency: str | None,
    optional: bool,
    context: str = "",
) -> float | None:
    values = (parsed.get("template_adjustments") or {}).get(adjustment_id) or []
    matches: list[float] = []
    for entry in values:
        if not isinstance(entry, Mapping):
            continue
        if period and str(entry.get("period")) != period:
            continue
        if scope and entry.get("scope") != scope:
            continue
        if currency and entry.get("currency") != currency:
            continue
        value = entry.get("value")
        if value is None:
            continue
        matches.append(float(value))
    if not matches:
        if optional:
            return None
        detail = f" ({context})" if context else ""
        raise SpreadingFillError(f"缺少 template_adjustment 值: {adjustment_id}{detail}")
    if not _all_close(matches):
        detail = f" ({context})" if context else ""
        raise SpreadingFillError(f"template_adjustment 值不唯一: {adjustment_id}{detail}")
    return matches[0]


def _lookup_raw(
    parsed: Mapping[str, Any],
    label: str,
    *,
    period: str | None,
    scope: str | None,
    currency: str | None,
    page: int | None,
    occurrence: int | None,
    optional: bool,
    context: str,
) -> float | None:
    raw_rows = parsed.get("raw_rows") or []
    matched_rows = _raw_matches(
        raw_rows,
        label=label,
        period=period,
        scope=scope,
        currency=currency,
        page=page,
    )
    if occurrence is not None:
        if len(matched_rows) < occurrence:
            if optional:
                return None
            raise SpreadingFillError(f"缺少 raw_label 第 {occurrence} 个匹配: {label} ({context})")
        selected_rows = [matched_rows[occurrence - 1]]
    else:
        if not matched_rows:
            if optional:
                return None
            raise SpreadingFillError(f"缺少 raw_label 值: {label} ({context})")
        selected_rows = matched_rows
    values: list[float] = []
    for row in selected_rows:
        value = _raw_row_value(row, period)
        if value is not None:
            values.append(value)
    if not values:
        if optional:
            return None
        raise SpreadingFillError(f"缺少 raw_label 值: {label} ({context})")
    if not _all_close(values):
        raise SpreadingFillError(f"raw_label 值不唯一: {label} ({context})")
    return values[0]


def _raw_row_value(row: Mapping[str, Any], period: str | None) -> float | None:
    periods = [str(item) for item in (row.get("periods") or [])]
    raw_values = list(row.get("raw_values") or [])
    if period:
        if period not in periods:
            return None
        index = periods.index(period)
    elif len(periods) == 1:
        index = 0
    else:
        return None
    if index >= len(raw_values):
        return None
    number = parse_number(str(raw_values[index]))
    if number is None:
        return None
    unit = row.get("unit")
    try:
        unit_value = float(unit if unit is not None else 1.0)
    except (TypeError, ValueError):
        unit_value = 1.0
    return number * unit_value


def _apply_transform(value: float, transform: str) -> float:
    if transform == "none":
        return value
    if transform == "negate":
        return -value
    if transform == "abs":
        return abs(value)
    if transform == "positive":
        return value if value > 0 else 0.0
    if transform == "negative":
        return value if value < 0 else 0.0
    if transform == "negative_abs":
        return -value if value < 0 else 0.0
    raise SpreadingFillError(f"未知 transform: {transform}")


def _all_close(values: list[float]) -> bool:
    first = values[0]
    for value in values[1:]:
        scale = max(1.0, abs(first), abs(value))
        if abs(first - value) > 1e-6 * scale:
            return False
    return True


def _cell_context(cell: CellMapping) -> str:
    parts = [f"{cell.sheet}!{cell.cell}"]
    if cell.period:
        parts.append(cell.period)
    if cell.scope:
        parts.append(cell.scope)
    if cell.currency:
        parts.append(cell.currency)
    return " ".join(parts)

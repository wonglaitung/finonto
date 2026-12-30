from __future__ import annotations

from dataclasses import dataclass, field

from .models import Document, NodeValue, UnmappedRow
from .ontology import Ontology
from .units import normalize_label, parse_number


@dataclass
class MapResult:
    nodes: dict[str, list[NodeValue]] = field(default_factory=dict)
    unmapped: list[UnmappedRow] = field(default_factory=list)
    conflicts: list[str] = field(default_factory=list)


def map_rows(doc: Document, ontology: Ontology) -> MapResult:
    index = ontology.alias_index(doc.market)
    section_index = ontology.section_alias_index(doc.market)
    statement_index = ontology.statement_alias_index(doc.market)
    result = MapResult()
    chosen: dict[tuple[str, str, str, str], NodeValue] = {}
    seen_unmapped: set[tuple[str, int]] = set()

    for row in doc.rows:
        normalized = normalize_label(row.label)
        node_id = index.get(normalized)
        if row.statement:
            node_id = statement_index.get((normalize_label(row.statement), normalized), node_id)
        if row.section:
            node_id = section_index.get((normalize_label(row.section), normalized), node_id)
        extra_nodes: list[str] = []
        for extra_section in row.extra_sections:
            extra = section_index.get((normalize_label(extra_section), normalized))
            if extra and extra != node_id and extra not in extra_nodes:
                extra_nodes.append(extra)
        node_ids = ([node_id] if node_id is not None else []) + extra_nodes
        if not node_ids:
            unmapped_key = (row.label, row.page)
            if unmapped_key not in seen_unmapped:
                seen_unmapped.add(unmapped_key)
                result.unmapped.append(UnmappedRow(label=row.label, page=row.page, quote=row.quote))
            continue
        for target in node_ids:
            for period, raw in zip(row.periods, row.raw_values, strict=True):
                number = parse_number(raw)
                if number is None:
                    continue
                value = NodeValue(
                    node_id=target,
                    label=row.label,
                    value_base=number * row.unit,
                    raw_value=number,
                    unit=row.unit,
                    currency=row.currency,
                    period=period,
                    scope=row.scope,
                    page=row.page,
                    quote=row.quote,
                    restated=row.restated,
                    market=doc.market,
                )
                key = (target, period, row.scope, row.currency)
                existing = chosen.get(key)
                if existing is None:
                    chosen[key] = value
                    continue
                if value.restated and not existing.restated:
                    chosen[key] = value
                    continue
                if value.restated and existing.restated:
                    chosen[key] = value
                    continue
                if not value.restated and existing.restated:
                    continue
                if not _close(existing.value_base, value.value_base):
                    result.conflicts.append(
                        f"{target} {period} {row.scope}: {existing.label}={existing.value_base} vs {value.label}={value.value_base}"
                    )
                if value.page < existing.page:
                    chosen[key] = value

    for value in chosen.values():
        result.nodes.setdefault(value.node_id, []).append(value)
    for values in result.nodes.values():
        values.sort(key=lambda v: (v.period, v.scope, v.currency, v.page, v.label))
    result.conflicts.sort()
    return result


def _close(left: float, right: float) -> bool:
    scale = max(1.0, abs(left), abs(right))
    return abs(left - right) <= 1e-6 * scale

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .ontology import Ontology
from .units import normalize_label, parse_number

NUM_RE = re.compile(r"\(?-?\d[\d,]*(?:\.\d+)?\)?")
LEAD_RE = re.compile(r"^(?:[一二三四五六七八九十]+、|\d+[.、)]|[－•\-]+)")


@dataclass(frozen=True)
class CandidateRow:
    node_id: str
    label: str
    raw_value: str
    page: int
    value_base: float


@dataclass(frozen=True)
class CandidateResult:
    market: str
    rows: list[CandidateRow]
    dump: str


def select_value(tokens: list[str]) -> str:
    for token in tokens:
        if len(re.sub(r"\D", "", token)) >= 3:
            return token
    return tokens[0] if tokens else ""


def match_alias(line: str, index: dict[str, str]) -> tuple[str, str] | None:
    normalized = LEAD_RE.sub("", normalize_label(line))
    best: tuple[int, str, str] | None = None
    for alias, node_id in index.items():
        alias_key = normalize_label(alias)
        if (
            alias_key
            and normalized.startswith(alias_key)
            and (best is None or len(alias_key) > best[0])
        ):
            best = (len(alias_key), node_id, alias)
    return (best[1], best[2]) if best else None


def dedupe_rows(rows: list[CandidateRow]) -> list[CandidateRow]:
    page_counts: dict[int, int] = {}
    for row in rows:
        page_counts[row.page] = page_counts.get(row.page, 0) + 1
    best: dict[str, CandidateRow] = {}
    for row in rows:
        score = (page_counts.get(row.page, 0), row.page)
        current = best.get(row.node_id)
        if current is None or score >= (page_counts.get(current.page, 0), current.page):
            best[row.node_id] = row
    return sorted(best.values(), key=lambda row: (row.page, row.label))


def extract_candidates(
    pdf_path: str | Path,
    ontology: Ontology,
    market: str,
    spec: dict[str, Any] | None = None,
    max_pages: int = 220,
) -> CandidateResult:
    import pdfplumber

    spec = spec or {}
    unit = float(spec.get("unit") or 1.0)
    index = ontology.alias_index(market)
    raw_rows: list[CandidateRow] = []
    dump: list[str] = []

    with pdfplumber.open(str(pdf_path)) as doc:
        for page_no, page in enumerate(doc.pages[:max_pages], start=1):
            text = page.extract_text() or ""
            dump.append(f"===== PAGE {page_no} =====\n{text}")
            for line in text.splitlines():
                match = match_alias(line, index)
                if match is None:
                    continue
                node_id, label = match
                if node_id == "fx_effect":
                    continue
                if node_id in {"total_assets", "total_liabilities", "total_equity"} and any(
                    token in text
                    for token in (
                        "財務摘要",
                        "财务摘要",
                        "財務概要",
                        "财务概要",
                        "Financial Summary",
                    )
                ):
                    continue
                raw = select_value(NUM_RE.findall(line))
                if not raw:
                    continue
                try:
                    value = parse_number(raw)
                except ValueError:
                    continue
                if value is None:
                    continue
                if node_id in {"capex", "debt_repaid"} and value < 0:
                    value = abs(value)
                    raw = raw.replace("(", "").replace(")", "").strip()
                raw_rows.append(CandidateRow(node_id, label, raw, page_no, value * unit))

    return CandidateResult(market=market, rows=dedupe_rows(raw_rows), dump="\n".join(dump))


def best_candidate(
    pdf_path: str | Path,
    ontology: Ontology,
    spec: dict[str, Any] | None = None,
) -> CandidateResult:
    markets = ("A_SHARE", "HKEX")
    spec = spec or {}
    if spec.get("market") in markets:
        return extract_candidates(pdf_path, ontology, str(spec["market"]), spec)
    results = [extract_candidates(pdf_path, ontology, market, spec) for market in markets]
    return max(results, key=lambda result: len(result.rows))

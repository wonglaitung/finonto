from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from .document import load_document
from .models import RawRow

_PAGE_RE = re.compile(r"^===== PAGE (\d+) =====$")
_PREFIX_RE = re.compile(r"^(?:[一二三四五六七八九十]+、|\d+[.、)]|（[一二三四五六七八九十\d]+）)")
_NOISE_RE = re.compile(r"[\s（）()\[\]【】：:，,、；;。\-–—]")


@dataclass
class RowCheck:
    label: str
    page: int
    value: str
    status: str
    detail: str

    def to_dict(self) -> dict[str, object]:
        return {
            "label": self.label,
            "page": self.page,
            "value": self.value,
            "status": self.status,
            "detail": self.detail,
        }


def verify_transcription(fixture: str | Path, dump: str | Path) -> dict[str, object]:
    doc = load_document(fixture)
    pages = _split_pages(Path(dump).read_text(encoding="utf-8"))
    checks = [_check_row(row, pages) for row in doc.rows]
    failures = [check for check in checks if check.status != "ok"]
    return {
        "fixture": str(fixture),
        "dump": str(dump),
        "rows": len(checks),
        "ok": len(checks) - len(failures),
        "failures": [check.to_dict() for check in failures],
        "passed": not failures,
    }


def _split_pages(text: str) -> dict[int, str]:
    pages: dict[int, str] = {}
    current: int | None = None
    lines: list[str] = []
    for line in text.splitlines():
        match = _PAGE_RE.match(line.strip())
        if match:
            if current is not None:
                pages[current] = "\n".join(lines)
            current = int(match.group(1))
            lines = []
        elif current is not None:
            lines.append(line)
    if current is not None:
        pages[current] = "\n".join(lines)
    return pages


def _check_row(row: RawRow, pages: dict[int, str]) -> RowCheck:
    value = row.raw_values[0] if row.raw_values else ""
    page_text = pages.get(row.page)
    if page_text is None:
        return RowCheck(row.label, row.page, value, "page_missing", "dump 无此页码")
    normalized_page = _normalize(page_text)
    normalized_label = _strip_numbers(_normalize(row.label))
    normalized_value = _digits(value)
    if not normalized_label or normalized_label not in _strip_numbers(normalized_page):
        return RowCheck(row.label, row.page, value, "label_missing", "原文未找到科目名")
    if normalized_value and normalized_value not in normalized_page:
        return RowCheck(row.label, row.page, value, "value_missing", "原文未找到数值")
    return RowCheck(row.label, row.page, value, "ok", "")


def _normalize(text: str) -> str:
    value = unicodedata.normalize("NFKC", text)
    value = _PREFIX_RE.sub("", value.strip())
    return _NOISE_RE.sub("", value).lower()


def _strip_numbers(text: str) -> str:
    return re.sub(r"[0-9.]+", "", text)


def _digits(token: str) -> str:
    return re.sub(r"[^0-9.]", "", unicodedata.normalize("NFKC", token)).strip(".")

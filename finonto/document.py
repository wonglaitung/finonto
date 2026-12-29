from __future__ import annotations

import re
from pathlib import Path

import yaml

from .models import Document, RawRow
from .units import detect_currency, detect_unit, parse_currency, parse_unit

_RESTATEMENT_MARKERS = ("追溯调整", "重述", "调整前", "调整后", "restated")
_CROSS_PAGE_MARKERS = ("续表", "承前页", "续下页", "接上页")
_ROW_RE = re.compile(
    r"^(?P<label>[^\d\s][^\d]{1,40}?)\s+(?P<values>(?:\(?-?\d[\d,]*(?:\.\d+)?\)?\s*)+)$"
)
_NUM_RE = re.compile(r"\(?-?\d[\d,]*(?:\.\d+)?\)?")


def load_document(
    path: str | Path,
    market: str | None = None,
    period: str = "unknown",
    max_pages: int | None = None,
) -> Document:
    path = Path(path)
    if path.suffix.lower() == ".pdf":
        return load_pdf(path, market=market, period=period, max_pages=max_pages)
    return load_text(path, market=market)


def load_text(path: str | Path, market: str | None = None) -> Document:
    path = Path(path)
    text = path.read_text(encoding="utf-8")
    rows: list[RawRow] = []
    flags: set[str] = set()
    explicit_market: str | None = None
    page = 0
    unit: float = 1.0
    currency = "CNY"
    periods: list[str] = []
    scope = "consolidated"
    restated = False
    strip_source = False
    section: str | None = None
    units_used: set[float] = set()
    scopes_used: set[str] = set()

    for line_no, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("#"):
            continue
        if line.startswith("@"):
            name, _, arg = line[1:].partition(" ")
            name = name.strip().lower()
            arg = arg.strip()
            if name == "market":
                explicit_market = arg.upper()
            elif name == "page":
                page = int(arg)
            elif name == "unit":
                unit = parse_unit(arg)
                units_used.add(unit)
            elif name == "currency":
                currency = parse_currency(arg)
            elif name == "period":
                periods = [arg]
            elif name == "columns":
                periods = [p for p in arg.split() if p]
            elif name == "scope":
                scope = _parse_scope(arg)
                scopes_used.add(scope)
            elif name == "restated":
                restated = arg.lower() not in {"false", "0", "no", "调整前"}
            elif name == "flag":
                flags.add(arg)
            elif name == "strip_source":
                strip_source = True
            elif name == "section":
                section = arg or None
            else:
                raise ValueError(f"{path}:{line_no} 未知指令 @{name}")
            continue

        parts = [part.strip() for part in line.split("|")]
        if len(parts) < 2:
            raise ValueError(f"{path}:{line_no} 行缺少 '|' 分隔: {line!r}")
        label = parts[0]
        raw_values = parts[1:]
        if not label:
            raise ValueError(f"{path}:{line_no} 科目名为空")
        if not periods:
            raise ValueError(f"{path}:{line_no} 未声明 @period 或 @columns")
        if len(raw_values) != len(periods):
            raise ValueError(
                f"{path}:{line_no} 数值列数 {len(raw_values)} 与期间数 {len(periods)} 不一致"
            )
        rows.append(
            RawRow(
                label=label,
                raw_values=raw_values,
                page=page,
                unit=unit,
                currency=currency,
                periods=list(periods),
                scope=scope,
                restated=restated,
                quote="" if strip_source else line,
                line_no=line_no,
                section=section,
            )
        )

    flags |= _derive_flags(text, rows, units_used, scopes_used)
    adjustment_rules: dict[str, list[dict[str, object]]] = {}
    sidecar = path.with_suffix(".adjustments.yaml")
    if sidecar.exists():
        raw = yaml.safe_load(sidecar.read_text(encoding="utf-8")) or {}
        adjustments = raw.get("template_adjustments") if isinstance(raw, dict) else None
        if isinstance(adjustments, dict):
            for key, terms in adjustments.items():
                if not isinstance(terms, list):
                    raise ValueError(f"{sidecar}: template_adjustments[{key}] 必须为列表")
                parsed_terms: list[dict[str, object]] = []
                for term in terms:
                    if not isinstance(term, dict) or not term.get("label"):
                        raise ValueError(f"{sidecar}: adjustment {key} term 必须含 label")
                    parsed_terms.append(
                        {
                            "label": str(term["label"]),
                            "page": int(term["page"]) if term.get("page") is not None else None,
                            "occurrence": int(term.get("occurrence") or 1),
                            "transform": str(term.get("transform") or "none"),
                            "sign": float(term.get("sign", 1)),
                        }
                    )
                adjustment_rules[str(key)] = parsed_terms
    return Document(
        source=str(path),
        text=text,
        rows=rows,
        market=(explicit_market or market or "A_SHARE"),
        flags=flags,
        strip_source=strip_source,
        adjustment_rules=adjustment_rules,
    )


def load_pdf(
    path: str | Path,
    market: str | None = None,
    period: str = "unknown",
    scope: str = "consolidated",
    max_pages: int | None = None,
) -> Document:
    try:
        import pdfplumber
    except ImportError as exc:
        raise RuntimeError(
            "读取 PDF 需要 pdfplumber，请先 pip install -r requirements.txt"
        ) from exc

    path = Path(path)
    rows: list[RawRow] = []
    page_texts: list[str] = []
    units_used: set[float] = set()
    default_unit = 1.0
    default_currency = "CNY"

    with pdfplumber.open(str(path)) as pdf:
        pages = pdf.pages[:max_pages] if max_pages else pdf.pages
        for page_index, page in enumerate(pages, start=1):
            page_text = page.extract_text() or ""
            page_texts.append(page_text)
            page_unit, page_currency = _detect_page_unit(page_text)
            if page_unit is not None:
                default_unit = page_unit
                units_used.add(page_unit)
            if page_currency is not None:
                default_currency = page_currency
            for line in page_text.splitlines():
                row = _parse_pdf_row(
                    line, page_index, default_unit, default_currency, period, scope
                )
                if row is not None:
                    rows.append(row)

    text = "\n".join(page_texts)
    flags = _derive_flags(text, rows, units_used, {scope})
    return Document(
        source=str(path),
        text=text,
        rows=rows,
        market=market or ("HKEX" if _looks_hkex(text) else "A_SHARE"),
        flags=flags,
    )


def _ocr_page_texts(path: str | Path, page_numbers: list[int]) -> dict[int, str]:
    try:
        import fitz
        import numpy as np
        from PIL import Image
        from rapidocr_onnxruntime import RapidOCR
    except ImportError as exc:
        raise RuntimeError(
            "PDF OCR 需要 PyMuPDF、Pillow、numpy 和 rapidocr-onnxruntime，"
            "请先 pip install -r requirements.txt"
        ) from exc

    if not page_numbers:
        return {}
    import io

    engine = RapidOCR()
    result: dict[int, str] = {}
    with fitz.open(str(path)) as pdf:
        for page_number in sorted(set(page_numbers)):
            if page_number < 1 or page_number > pdf.page_count:
                continue
            pixmap = pdf[page_number - 1].get_pixmap(dpi=220, colorspace=fitz.csRGB)
            image = Image.open(io.BytesIO(pixmap.tobytes("png")))
            lines, _ = engine(np.array(image))
            result[page_number] = "\n".join(str(line[1]) for line in (lines or []))
    return result


def dump_pdf_text(
    path: str | Path, max_pages: int | None = None, *, ocr: str = "auto"
) -> list[tuple[int, str]]:
    if ocr not in {"auto", "force", "off"}:
        raise ValueError(f"未知 OCR 模式: {ocr!r}，可选 auto/force/off")
    import pdfplumber

    out: list[tuple[int, str]] = []
    with pdfplumber.open(str(path)) as pdf:
        pages = pdf.pages[:max_pages] if max_pages else pdf.pages
        for page_index, page in enumerate(pages, start=1):
            out.append((page_index, page.extract_text() or ""))
    if ocr == "off":
        return out
    targets = (
        [page_index for page_index, _ in out]
        if ocr == "force"
        else [page_index for page_index, text in out if not text.strip()]
    )
    if targets:
        ocr_texts = _ocr_page_texts(path, targets)
        out = [(page_index, ocr_texts.get(page_index, text)) for page_index, text in out]
    return out


def _parse_scope(token: str) -> str:
    text = token.strip().lower()
    if text in {"parent", "母公司", "公司", "company"}:
        return "parent"
    if text in {"consolidated", "合并", "合并报表"}:
        return "consolidated"
    raise ValueError(f"未知口径: {token!r}")


def _detect_page_unit(text: str) -> tuple[float | None, str | None]:
    for line in text.splitlines():
        if "单位" in line or "千元" in line or "百万元" in line or "亿元" in line or "万元" in line:
            unit = detect_unit(line)
            currency = detect_currency(line)
            if unit is not None:
                return unit, currency
    return None, detect_currency(text)


def _parse_pdf_row(
    line: str, page: int, unit: float, currency: str, period: str, scope: str
) -> RawRow | None:
    text = line.strip()
    match = _ROW_RE.match(text)
    if match is None:
        return None
    label = match.group("label").strip()
    if "年" in label and "月" in label:
        return None
    values = _NUM_RE.findall(match.group("values"))
    if not values or len(values) > 6:
        return None
    return RawRow(
        label=label,
        raw_values=values,
        page=page,
        unit=unit,
        currency=currency,
        periods=[period],
        scope=scope,
        restated=False,
        quote=text,
    )


def _derive_flags(
    text: str, rows: list[RawRow], units_used: set[float], scopes_used: set[str]
) -> set[str]:
    flags: set[str] = set()
    if any(marker in text for marker in _RESTATEMENT_MARKERS):
        flags.add("restatement")
    if any(marker in text for marker in _CROSS_PAGE_MARKERS):
        flags.add("cross_page")
    if any(len(row.periods) > 1 for row in rows):
        flags.add("multi_period")
    if len(units_used) > 1:
        flags.add("unit_switch")
    if len(scopes_used) > 1:
        flags.add("scope_mix")
    replacement_ratio = text.count("\ufffd") / max(1, len(text))
    if replacement_ratio > 0.005:
        flags.add("ocr_noise")
    return flags


def _looks_hkex(text: str) -> bool:
    markers = ("港币", "港元", "HKD", "香港", "股份代号", "綜合", "財務報表")
    return any(marker in text for marker in markers)

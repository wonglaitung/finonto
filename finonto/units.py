from __future__ import annotations

import re
import unicodedata

UNIT_TOKENS: list[tuple[str, float]] = [
    ("亿元", 100_000_000),
    ("亿", 100_000_000),
    ("百万元", 1_000_000),
    ("百万", 1_000_000),
    ("million", 1_000_000),
    ("mn", 1_000_000),
    ("万元", 10_000),
    ("万", 10_000),
    ("千元", 1_000),
    ("千", 1_000),
    ("thousand", 1_000),
    ("'000", 1_000),
    ("k", 1_000),
    ("元", 1),
]

CURRENCY_TOKENS: dict[str, str] = {
    "CNY": "CNY",
    "RMB": "CNY",
    "人民币": "CNY",
    "人民币元": "CNY",
    "元": "CNY",
    "HKD": "HKD",
    "HK$": "HKD",
    "港币": "HKD",
    "港元": "HKD",
    "USD": "USD",
    "US$": "USD",
    "美元": "USD",
}

_MISSING = {"", "-", "--", "—", "–", "n/a", "na", "nil", "不适用"}


def parse_unit(token: object) -> float:
    if isinstance(token, bool):
        raise ValueError(f"非法单位: {token!r}")
    if isinstance(token, (int, float)):
        if token <= 0:
            raise ValueError(f"单位必须为正数: {token!r}")
        return float(token)
    text = unicodedata.normalize("NFKC", str(token)).strip().lower()
    if not text:
        raise ValueError("单位为空")
    try:
        value = float(text.replace(",", ""))
    except ValueError:
        value = None
    if value is not None:
        if value <= 0:
            raise ValueError(f"单位必须为正数: {token!r}")
        return value
    for suffix, multiplier in UNIT_TOKENS:
        if suffix in text:
            return float(multiplier)
    raise ValueError(f"无法识别单位: {token!r}")


def parse_currency(token: object | None) -> str:
    if token is None:
        return "CNY"
    text = unicodedata.normalize("NFKC", str(token)).strip().upper()
    if not text:
        return "CNY"
    if text in CURRENCY_TOKENS:
        return CURRENCY_TOKENS[text]
    normalized = text.replace(" ", "")
    if normalized in CURRENCY_TOKENS:
        return CURRENCY_TOKENS[normalized]
    raise ValueError(f"无法识别币种: {token!r}")


def detect_currency(text: str, default: str | None = None) -> str | None:
    for token in sorted(CURRENCY_TOKENS, key=len, reverse=True):
        if token in text:
            return CURRENCY_TOKENS[token]
    return default


def detect_unit(text: str) -> float | None:
    for token, multiplier in UNIT_TOKENS:
        if token in text.lower():
            return float(multiplier)
    return None


def parse_number(token: str) -> float | None:
    text = unicodedata.normalize("NFKC", str(token)).strip()
    if text.lower() in _MISSING:
        return None
    negative = False
    if text.startswith("(") and text.endswith(")"):
        negative = True
        text = text[1:-1].strip()
    text = text.replace(",", "").replace("，", "").replace(" ", "")
    text = re.sub(r"^(人民币|港币|港元|美元|CNY|HKD|USD)", "", text, flags=re.IGNORECASE)
    text = re.sub(r"(元|人民币|港币|港元|美元|CNY|HKD|USD)$", "", text, flags=re.IGNORECASE)
    if text in _MISSING:
        return None
    if not re.fullmatch(r"[+-]?\d+(?:\.\d+)?", text):
        raise ValueError(f"无法解析数值: {token!r}")
    value = float(text)
    return -value if negative else value


def normalize_label(label: str) -> str:
    text = unicodedata.normalize("NFKC", str(label)).strip()
    text = re.sub(r"\s+", "", text)
    text = re.sub(r"[（(]注[^）)]*[）)]$", "", text)
    text = re.sub(r"^(?:[（(][一二三四五六七八九十]+[）)]|[一二三四五六七八九十]+、)", "", text)
    for prefix in ("其中:", "其中：", "减:", "减：", "加:", "加："):
        if text.startswith(prefix):
            text = text[len(prefix) :]
            break
    return text.strip().strip("：:")

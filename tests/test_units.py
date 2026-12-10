import pytest

from finonto.units import (
    detect_currency,
    detect_unit,
    normalize_label,
    parse_currency,
    parse_number,
    parse_unit,
)


@pytest.mark.parametrize(
    ("token", "expected"),
    [
        ("元", 1.0),
        ("千元", 1_000.0),
        ("万元", 10_000.0),
        ("百万元", 1_000_000.0),
        ("亿元", 100_000_000.0),
        ("人民币千元", 1_000.0),
        ("'000", 1_000.0),
        ("million", 1_000_000.0),
        ("1000", 1_000.0),
        (1000, 1_000.0),
    ],
)
def test_parse_unit(token, expected):
    assert parse_unit(token) == expected


@pytest.mark.parametrize("token", ["", "abc", 0, -1, False])
def test_parse_unit_rejects_invalid(token):
    with pytest.raises(ValueError):
        parse_unit(token)


@pytest.mark.parametrize(
    ("token", "expected"),
    [
        ("人民币", "CNY"),
        ("RMB", "CNY"),
        ("CNY", "CNY"),
        ("港元", "HKD"),
        ("HKD", "HKD"),
        ("美元", "USD"),
    ],
)
def test_parse_currency(token, expected):
    assert parse_currency(token) == expected


def test_parse_currency_default_and_invalid():
    assert parse_currency(None) == "CNY"
    with pytest.raises(ValueError):
        parse_currency("XYZ")


@pytest.mark.parametrize(
    ("token", "expected"),
    [
        ("1,234", 1234.0),
        ("(1,234)", -1234.0),
        ("-1,234.5", -1234.5),
        ("人民币1,000", 1000.0),
        ("—", None),
        ("-", None),
        ("", None),
        ("n/a", None),
    ],
)
def test_parse_number(token, expected):
    assert parse_number(token) == expected


def test_parse_number_rejects_garbage():
    with pytest.raises(ValueError):
        parse_number("1,23x")


def test_normalize_label():
    assert normalize_label("  其中：货币资金 （注 3） ") == "货币资金"
    assert normalize_label("减：存货") == "存货"
    assert normalize_label("租賃負債") == "租賃負債"


def test_detect_unit_and_currency():
    assert detect_unit("单位：人民币千元") == 1_000.0
    assert detect_unit("金额单位为百万元") == 1_000_000.0
    assert detect_currency("单位：港币千元") == "HKD"
    assert detect_currency("no currency") is None

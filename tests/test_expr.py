import pytest

from finonto.expr import ExprError, MissingSymbol, evaluate, referenced_names


def test_evaluate_arithmetic_and_comparison():
    env = {"a": 10, "b": 4}
    assert evaluate("a - b", env) == 6
    assert evaluate("(a + b) * 2", env) == 28
    assert evaluate("a / b", env) == 2.5
    assert evaluate("a > b", env) is True
    assert evaluate("a > b and b > 0", env) is True
    assert evaluate("not (a < b)", env) is True


def test_evaluate_missing_symbol():
    with pytest.raises(MissingSymbol):
        evaluate("a + b", {"a": 1})
    with pytest.raises(MissingSymbol):
        evaluate("a + 1", {"a": None})


def test_evaluate_division_by_zero():
    with pytest.raises(ExprError):
        evaluate("a / 0", {"a": 1})


@pytest.mark.parametrize(
    "expr",
    ["__import__('os')", "a.bit_length()", "a[0]", "f'{a}'", "[a]"],
)
def test_evaluate_rejects_unsafe_nodes(expr):
    with pytest.raises(ExprError):
        evaluate(expr, {"a": 1})


def test_referenced_names_sorted():
    assert referenced_names("b + a * c") == ["a", "b", "c"]

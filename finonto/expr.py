from __future__ import annotations

import ast
import operator
from typing import Any


class ExprError(ValueError):
    pass


class MissingSymbol(KeyError):
    pass


_BINOPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
}

_CMPOPS = {
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
}


def _parse(expr: str) -> ast.Expression:
    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError as exc:
        raise ExprError(f"表达式语法错误: {expr!r}") from exc
    return tree


def referenced_names(expr: str) -> list[str]:
    tree = _parse(expr)
    names = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
    return sorted(names)


def _eval_node(node: ast.AST, env: dict[str, Any]) -> Any:
    if isinstance(node, ast.Expression):
        return _eval_node(node.body, env)
    if isinstance(node, ast.Constant):
        if isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            return node.value
        raise ExprError(f"仅允许数值常量: {node.value!r}")
    if isinstance(node, ast.Name):
        if node.id not in env:
            raise MissingSymbol(node.id)
        value = env[node.id]
        if value is None:
            raise MissingSymbol(node.id)
        return value
    if isinstance(node, ast.UnaryOp):
        operand = _eval_node(node.operand, env)
        if isinstance(node.op, ast.USub):
            return -operand
        if isinstance(node.op, ast.UAdd):
            return operand
        if isinstance(node.op, ast.Not):
            return not operand
        raise ExprError(f"不支持的一元运算: {type(node.op).__name__}")
    if isinstance(node, ast.BinOp):
        op = _BINOPS.get(type(node.op))
        if op is None:
            raise ExprError(f"不支持的二元运算: {type(node.op).__name__}")
        left = _eval_node(node.left, env)
        right = _eval_node(node.right, env)
        if op is operator.truediv and right == 0:
            raise ExprError("除数为零")
        return op(left, right)
    if isinstance(node, ast.Compare):
        left = _eval_node(node.left, env)
        result = True
        for op_node, comparator in zip(node.ops, node.comparators, strict=True):
            op = _CMPOPS.get(type(op_node))
            if op is None:
                raise ExprError(f"不支持的比较运算: {type(op_node).__name__}")
            right = _eval_node(comparator, env)
            result = result and op(left, right)
            left = right
        return result
    if isinstance(node, ast.BoolOp):
        values = [_eval_node(value, env) for value in node.values]
        if isinstance(node.op, ast.And):
            return all(values)
        if isinstance(node.op, ast.Or):
            return any(values)
        raise ExprError(f"不支持的布尔运算: {type(node.op).__name__}")
    raise ExprError(f"不支持的表达式节点: {type(node).__name__}")


def evaluate(expr: str, env: dict[str, Any]) -> Any:
    return _eval_node(_parse(expr), env)

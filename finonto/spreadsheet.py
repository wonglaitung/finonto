from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any

import openpyxl
from openpyxl.utils import column_index_from_string, get_column_letter

_EXTERNAL_LINK_RE = re.compile(r"\[[^\]]+\]")
_STRING_RE = re.compile(r'"(?:[^"]|"")*"')
_CELL_RE = re.compile(
    r"(?:(?:'([^']+)'|([A-Za-z0-9_]+))!)?(\$?[A-Z]{1,3}\$?\d+(?::\$?[A-Z]{1,3}\$?\d+)?)"
)
_EXCEL_EPOCH = date(1899, 12, 30)


class _Blank(float):
    def __new__(cls) -> _Blank:
        return super().__new__(cls, 0.0)


@dataclass(frozen=True)
class FormulaIssue:
    sheet: str
    cell: str
    formula: str
    error: str
    category: str

    def to_dict(self) -> dict[str, str]:
        return {
            "sheet": self.sheet,
            "cell": self.cell,
            "formula": self.formula,
            "error": self.error,
            "category": self.category,
        }


@dataclass(frozen=True)
class CheckResult:
    sheet: str
    cell: str
    expected: float
    actual: float | None
    passed: bool
    detail: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "sheet": self.sheet,
            "cell": self.cell,
            "expected": self.expected,
            "actual": self.actual,
            "passed": self.passed,
            "detail": self.detail,
        }


@dataclass(frozen=True)
class FormulaDiff:
    sheet: str
    cell: str
    template_formula: str
    workbook_formula: str | None

    def to_dict(self) -> dict[str, str | None]:
        return {
            "sheet": self.sheet,
            "cell": self.cell,
            "template_formula": self.template_formula,
            "workbook_formula": self.workbook_formula,
        }


@dataclass(frozen=True)
class ValidationResult:
    workbook: str
    checks: tuple[CheckResult, ...]
    formula_issues: tuple[FormulaIssue, ...]
    formula_diffs: tuple[FormulaDiff, ...]
    formula_count: int
    evaluated_formula_count: int

    @property
    def ok(self) -> bool:
        return not (
            any(not check.passed for check in self.checks)
            or self.formula_issues
            or self.formula_diffs
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "workbook": self.workbook,
            "ok": self.ok,
            "checks": [check.to_dict() for check in self.checks],
            "formula_issues": [issue.to_dict() for issue in self.formula_issues],
            "formula_diffs": [diff.to_dict() for diff in self.formula_diffs],
            "formula_count": self.formula_count,
            "evaluated_formula_count": self.evaluated_formula_count,
        }


class WorkbookEvaluator:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.workbook = openpyxl.load_workbook(self.path, data_only=False)
        self.defined_names: dict[str, str] = {
            name: str(item.attr_text) for name, item in self.workbook.defined_names.items()
        }
        self._cache: dict[tuple[str, str], Any] = {}
        self.formula_issues: list[FormulaIssue] = []
        self.formula_count = 0
        self.evaluated_formula_count = 0
        self._issue_keys: set[tuple[str, str]] = set()

    def value(self, sheet: str, cell: str) -> Any:
        coord = _normalize_coord(cell)
        key = (sheet, coord)
        if key in self._cache:
            return self._cache[key]
        if sheet not in self.workbook.sheetnames:
            return 0.0
        raw = self.workbook[sheet][coord].value
        if isinstance(raw, str) and raw.startswith("="):
            self.formula_count += 1
            self._cache[key] = 0.0
            try:
                result = self._evaluate_formula(sheet, raw[1:])
            except Exception as exc:
                self._record_issue(sheet, coord, raw, str(exc))
                result = None
            self._cache[key] = result
            return result
        value = _as_number(raw)
        self._cache[key] = value
        return value

    def evaluate_all_formulas(self) -> None:
        for worksheet in self.workbook.worksheets:
            for row in worksheet.iter_rows():
                for cell in row:
                    if isinstance(cell.value, str) and cell.value.startswith("="):
                        self.value(worksheet.title, cell.coordinate)
                        self.evaluated_formula_count += 1

    def _evaluate_formula(self, current_sheet: str, formula: str) -> Any:
        expression = _EXTERNAL_LINK_RE.sub("", formula)
        strings: list[str] = []

        def protect(match: re.Match[str]) -> str:
            strings.append(match.group(0))
            return f"__STR_{len(strings) - 1}__"

        expression = _STRING_RE.sub(protect, expression)

        def replace_ref(match: re.Match[str]) -> str:
            sheet = match.group(1) or match.group(2) or current_sheet
            ref = match.group(3)
            if ":" in ref:
                return f"RANGE({sheet!r}, {ref!r})"
            return f"CELL({sheet!r}, {ref!r})"

        expression = _transform_lazy_if(expression)
        expression = _CELL_RE.sub(replace_ref, expression)
        for index, text in enumerate(strings):
            expression = expression.replace(f"__STR_{index}__", text)
        expression = expression.replace("_xlfn.", "")
        expression = expression.replace("^", "**")
        expression = expression.replace("<>", "!=")
        expression = re.sub(r"(?<![<>!=])=(?!=)", "==", expression)
        expression = expression.replace("&", "+")
        expression = re.sub(r"\bTRUE\b", "True", expression)
        expression = re.sub(r"\bFALSE\b", "False", expression)
        return eval(expression, _formula_env(self))

    def _range_values(self, sheet: str, ref: str) -> list[Any]:
        normalized = ref.replace("$", "").upper()
        start, end = normalized.split(":")
        start_match = re.match(r"([A-Z]+)(\d+)", start)
        end_match = re.match(r"([A-Z]+)(\d+)", end)
        if not start_match or not end_match:
            return []
        c1 = column_index_from_string(start_match.group(1))
        r1 = int(start_match.group(2))
        c2 = column_index_from_string(end_match.group(1))
        r2 = int(end_match.group(2))
        values: list[Any] = []
        for row_index in range(min(r1, r2), max(r1, r2) + 1):
            for col_index in range(min(c1, c2), max(c1, c2) + 1):
                values.append(self.value(sheet, f"{get_column_letter(col_index)}{row_index}"))
        return values

    def _record_issue(self, sheet: str, cell: str, formula: str, error: str) -> None:
        key = (sheet, cell)
        if key in self._issue_keys:
            return
        self._issue_keys.add(key)
        self.formula_issues.append(
            FormulaIssue(sheet, cell, formula, error, _classify_formula_issue(formula, error))
        )


def _split_arguments(text: str) -> list[str]:
    parts: list[str] = []
    depth = 0
    start = 0
    for index, char in enumerate(text):
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
        elif char == "," and depth == 0:
            parts.append(text[start:index])
            start = index + 1
    parts.append(text[start:])
    return parts


def _transform_lazy_if(expression: str) -> str:
    marker = "IF("
    result: list[str] = []
    cursor = 0
    while True:
        position = expression.find(marker, cursor)
        if position < 0:
            result.append(expression[cursor:])
            return "".join(result)
        start = position + len(marker)
        depth = 1
        end = start
        while end < len(expression) and depth:
            if expression[end] == "(":
                depth += 1
            elif expression[end] == ")":
                depth -= 1
            end += 1
        if depth:
            result.append(expression[cursor:])
            return "".join(result)
        args = _split_arguments(expression[start : end - 1])
        if len(args) != 3:
            result.append(expression[cursor:end])
            cursor = end
            continue
        condition, when_true, when_false = (_transform_lazy_if(arg) for arg in args)
        result.append(expression[cursor:position])
        result.append(f"({when_true} if {condition} else {when_false})")
        cursor = end


def _formula_env(evaluator: WorkbookEvaluator) -> dict[str, Any]:
    def flatten(items: tuple[Any, ...]) -> list[float]:
        result: list[float] = []
        for item in items:
            if isinstance(item, list):
                result.extend(flatten(tuple(item)))
            elif isinstance(item, bool):
                result.append(1.0 if item else 0.0)
            elif isinstance(item, (int, float)):
                result.append(float(item))
        return result

    def sum_values(*items: Any) -> float:
        return sum(flatten(items))

    def defined_value(reference: str) -> Any:
        cleaned = reference.replace("$", "")
        match = _CELL_RE.fullmatch(cleaned)
        if match is None:
            return _Blank()
        sheet = match.group(1) or match.group(2) or ""
        coordinate = match.group(3)
        if ":" in coordinate:
            return evaluator._range_values(sheet, coordinate)
        return evaluator.value(sheet, coordinate)

    env: dict[str, Any] = {
        "CELL": evaluator.value,
        "RANGE": evaluator._range_values,
        "SUM": sum_values,
        "IF": lambda condition, when_true, when_false: when_true if condition else when_false,
        "ISBLANK": lambda value: isinstance(value, _Blank),
        "CONCATENATE": lambda *items: "".join(str(item) for item in items),
        "CONCAT": lambda *items: "".join(str(item) for item in items),
        "LEN": lambda value: len(str(value)),
        "LEFT": lambda value, count: str(value)[: int(count)],
        "ROUND": lambda value, digits=0: round(float(value), int(digits)),
        "MAX": lambda *items: max(flatten(items), default=0.0),
        "MIN": lambda *items: min(flatten(items), default=0.0),
        "YEAR": lambda _value: 0,
        "MONTH": lambda _value: 0,
        "DAY": lambda _value: 0,
        "__builtins__": {},
    }
    env["_xlfn.CONCAT"] = env["CONCAT"]
    for name, reference in evaluator.defined_names.items():
        env[name] = defined_value(reference)
    return env


def _classify_formula_issue(formula: str, error: str) -> str:
    lowered = error.lower()
    if any(token in formula for token in ("#REF!", "#VALUE!", "#DIV/0!", "#NAME?", "#N/A")):
        return "ref_error"
    if "[" in formula:
        return "external_ref"
    if "not defined" in lowered:
        return "unsupported_name"
    if "division by zero" in lowered:
        return "division_zero"
    if "invalid syntax" in lowered or "unsupported operand" in lowered:
        return "unsupported_formula"
    return "formula_eval"


def _normalize_coord(cell: str) -> str:
    return cell.replace("$", "").upper()


def _as_number(raw: Any) -> Any:
    if raw is None:
        return _Blank()
    if isinstance(raw, datetime):
        return (
            float((raw.date() - _EXCEL_EPOCH).days)
            + (raw.hour * 3600 + raw.minute * 60 + raw.second) / 86400.0
        )
    if isinstance(raw, date):
        return float((raw - _EXCEL_EPOCH).days)
    if isinstance(raw, time):
        return float(raw.hour * 3600 + raw.minute * 60 + raw.second) / 86400.0
    if isinstance(raw, timedelta):
        return raw.total_seconds() / 86400.0
    if isinstance(raw, bool):
        return 1.0 if raw else 0.0
    if isinstance(raw, (int, float)):
        return float(raw)
    try:
        return float(str(raw).replace(",", ""))
    except ValueError:
        return raw


def auto_check_cells(path: str | Path) -> tuple[tuple[str, str, float], ...]:
    workbook = openpyxl.load_workbook(path, data_only=False)
    checks: list[tuple[str, str, float]] = []
    for worksheet in workbook.worksheets:
        for row in worksheet.iter_rows(min_row=1, max_row=min(10, worksheet.max_row)):
            has_check_label = any(
                isinstance(cell.value, str) and "check" in cell.value.lower() for cell in row
            )
            if not has_check_label:
                continue
            for cell in row:
                if isinstance(cell.value, str) and cell.value.startswith("="):
                    checks.append((worksheet.title, cell.coordinate, 0.0))
    return tuple(checks)


def parse_check_spec(spec: str) -> tuple[str, str, float]:
    if "!" not in spec:
        raise ValueError(f"check 格式必须为 SHEET!CELL[=EXPECTED]: {spec!r}")
    sheet, rest = spec.split("!", 1)
    if "=" in rest:
        cell, expected_text = rest.split("=", 1)
        expected = float(expected_text)
    else:
        cell, expected = rest, 0.0
    return sheet, _normalize_coord(cell), expected


def validate_workbook(
    path: str | Path,
    checks: tuple[tuple[str, str, float], ...] = (),
    *,
    template_path: str | Path | None = None,
    auto_checks: bool = False,
) -> ValidationResult:
    evaluator = WorkbookEvaluator(path)
    evaluator.evaluate_all_formulas()
    check_specs = list(checks)
    if not check_specs and auto_checks:
        check_specs = list(auto_check_cells(path))
    results: list[CheckResult] = []
    for sheet, cell, expected in check_specs:
        try:
            actual = evaluator.value(sheet, cell)
        except Exception as exc:
            results.append(CheckResult(sheet, cell, expected, None, False, str(exc)))
            continue
        numeric = (
            actual if isinstance(actual, (int, float)) and not isinstance(actual, bool) else None
        )
        passed = numeric is not None and abs(float(numeric) - expected) <= 1e-6 * max(
            1.0, abs(expected)
        )
        detail = "ok" if passed else f"expected {expected}, got {actual!r}"
        results.append(CheckResult(sheet, cell, expected, numeric, passed, detail))
    formula_diffs: list[FormulaDiff] = []
    if template_path is not None:
        template_formulas = _formula_map(template_path)
        workbook_formulas = _formula_map(path)
        for key in sorted(template_formulas):
            expected_formula = template_formulas[key]
            actual_formula = workbook_formulas.get(key)
            if actual_formula != expected_formula:
                formula_diffs.append(FormulaDiff(key[0], key[1], expected_formula, actual_formula))
    return ValidationResult(
        workbook=str(path),
        checks=tuple(results),
        formula_issues=tuple(evaluator.formula_issues),
        formula_diffs=tuple(formula_diffs),
        formula_count=evaluator.formula_count,
        evaluated_formula_count=evaluator.evaluated_formula_count,
    )


def _formula_map(path: str | Path) -> dict[tuple[str, str], str]:
    workbook = openpyxl.load_workbook(path, data_only=False)
    formulas: dict[tuple[str, str], str] = {}
    for worksheet in workbook.worksheets:
        for row in worksheet.iter_rows():
            for cell in row:
                if isinstance(cell.value, str) and cell.value.startswith("="):
                    formulas[(worksheet.title, cell.coordinate)] = cell.value
    return formulas

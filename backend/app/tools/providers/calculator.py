from __future__ import annotations

import ast
import math
import re
from typing import Any

from pydantic import BaseModel, Field, field_validator

from app.tools.base import BaseTool
from app.tools.schemas import ToolSource


class CalculatorInput(BaseModel):
    expression: str = Field(min_length=1, max_length=200)
    context: str | None = Field(default=None, max_length=300)

    @field_validator("expression")
    @classmethod
    def reject_dates_and_prose(cls, value: str) -> str:
        if re.search(r"\b(?:\d{4}-\d{1,2}-\d{1,2}|\d{1,2}/\d{1,2}/\d{4}|\d{4}/\d{1,2}/\d{1,2})\b", value):
            raise ValueError("Dates must be converted to numeric values before calculation.")
        try:
            _SafeMathEvaluator().evaluate(value.replace("^", "**"))
        except (SyntaxError, ValueError, ZeroDivisionError) as error:
            raise ValueError(f"Expression must be valid safe arithmetic: {error}") from error
        return value


class CalculatorOutput(BaseModel):
    expression: str
    result: int | float
    context: str | None = None


class CalculatorTool(BaseTool[CalculatorInput]):
    name = "calculator"
    display_name = "Calculator"
    description = "Safely evaluates arithmetic expressions."
    input_model = CalculatorInput
    output_model = CalculatorOutput
    allows_repeated_calls = True
    requires_numeric_provenance = True

    def __init__(self, *, timeout_seconds: float, enabled: bool) -> None:
        super().__init__(timeout_seconds=timeout_seconds)
        self._enabled = enabled

    def is_available(self) -> tuple[bool, str | None]:
        return (True, None) if self._enabled else (False, "Calculator is disabled.")

    async def _execute(self, arguments: CalculatorInput) -> tuple[list[dict[str, Any]], list[ToolSource]]:
        expression = arguments.expression.replace("^", "**")
        result = _SafeMathEvaluator().evaluate(expression)
        return ([{"expression": arguments.expression, "result": _format_result(result), "context": arguments.context}], [])


class _SafeMathEvaluator:
    _constants = {"pi": math.pi, "e": math.e}
    _functions = {
        "sqrt": math.sqrt,
        "log": math.log,
        "sin": math.sin,
        "cos": math.cos,
        "tan": math.tan,
    }

    def evaluate(self, expression: str) -> float:
        if len(expression) > 200:
            raise ValueError("Expression is too long.")
        node = ast.parse(expression, mode="eval").body
        result = self._visit(node)
        if not math.isfinite(result):
            raise ValueError("Expression produced a non-finite result.")
        return result

    def _visit(self, node: ast.AST) -> float:
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            return float(node.value)
        if isinstance(node, ast.Name) and node.id in self._constants:
            return self._constants[node.id]
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            value = self._visit(node.operand)
            return value if isinstance(node.op, ast.UAdd) else -value
        if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Mod, ast.Pow)):
            left, right = self._visit(node.left), self._visit(node.right)
            if isinstance(node.op, ast.Add):
                return left + right
            if isinstance(node.op, ast.Sub):
                return left - right
            if isinstance(node.op, ast.Mult):
                return left * right
            if isinstance(node.op, ast.Div):
                return left / right
            if isinstance(node.op, ast.Mod):
                return left % right
            if abs(right) > 100 or abs(left) > 1_000_000:
                raise ValueError("Exponent is outside the supported range.")
            return left**right
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in self._functions and len(node.args) == 1 and not node.keywords:
            return self._functions[node.func.id](self._visit(node.args[0]))
        raise ValueError("Only supported arithmetic operators, constants, and math functions are allowed.")


def _format_result(value: float) -> int | float:
    return int(value) if value.is_integer() else round(value, 12)

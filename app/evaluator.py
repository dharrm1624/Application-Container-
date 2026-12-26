"""Safe AST-based engineering and scientific mathematical expression evaluator."""

from __future__ import annotations

import ast
import math
import operator
from typing import Callable, Literal

MAX_EXPRESSION_LENGTH = 500
MAX_AST_DEPTH = 50
MAX_EXPONENT = 1000
MAX_FACTORIAL_INPUT = 170
MAX_NUMERIC_MAGNITUDE = 1e150

AngleMode = Literal["rad", "deg"]

_BINARY_OPERATORS: dict[type[ast.operator], Callable[[float, float], float]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}

_UNARY_OPERATORS: dict[type[ast.unaryop], Callable[[float], float]] = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}

_ALLOWED_CONSTANTS: dict[str, float] = {
    "pi": math.pi,
    "e": math.e,
    "tau": math.tau,
    "phi": (1.0 + math.sqrt(5.0)) / 2.0,
}


class ExpressionEvaluationError(Exception):
    """Raised when an expression is invalid, unsafe, or fails to evaluate."""


def _safe_factorial(value: int | float) -> int:
    if isinstance(value, float):
        if not value.is_integer():
            raise ExpressionEvaluationError(
                "Function 'factorial' requires a non-negative integer."
            )
        value = int(value)
    if value < 0:
        raise ExpressionEvaluationError(
            "Function 'factorial' is not defined for negative numbers."
        )
    if value > MAX_FACTORIAL_INPUT:
        raise ExpressionEvaluationError(
            f"Factorial input exceeds maximum supported value ({MAX_FACTORIAL_INPUT})."
        )
    return math.factorial(value)


def _safe_log(value: float, base: float | None = None) -> float:
    if base is None:
        return math.log10(value)
    return math.log(value, base)


def _build_functions(angle_mode: AngleMode) -> dict[str, Callable[..., float]]:
    if angle_mode == "deg":
        trig_funcs: dict[str, Callable[..., float]] = {
            "sin": lambda x: math.sin(math.radians(x)),
            "cos": lambda x: math.cos(math.radians(x)),
            "tan": lambda x: math.tan(math.radians(x)),
            "asin": lambda x: math.degrees(math.asin(x)),
            "acos": lambda x: math.degrees(math.acos(x)),
            "atan": lambda x: math.degrees(math.atan(x)),
        }
    else:
        trig_funcs = {
            "sin": math.sin,
            "cos": math.cos,
            "tan": math.tan,
            "asin": math.asin,
            "acos": math.acos,
            "atan": math.atan,
        }

    return {
        **trig_funcs,
        "sinh": math.sinh,
        "cosh": math.cosh,
        "tanh": math.tanh,
        "sqrt": math.sqrt,
        "cbrt": math.cbrt,
        "exp": math.exp,
        "ln": math.log,
        "log": _safe_log,
        "log10": math.log10,
        "log2": math.log2,
        "abs": abs,
        "round": round,
        "floor": math.floor,
        "ceil": math.ceil,
        "factorial": _safe_factorial,
        "rad": math.radians,
        "deg": math.degrees,
    }


def _validate_ast_depth(node: ast.AST, depth: int = 0) -> None:
    if depth > MAX_AST_DEPTH:
        raise ExpressionEvaluationError(
            f"Expression exceeds maximum nesting depth of {MAX_AST_DEPTH}."
        )
    for child in ast.iter_child_nodes(node):
        _validate_ast_depth(child, depth + 1)


def _eval_node(node: ast.AST, functions: dict[str, Callable[..., float]]) -> int | float:
    if isinstance(node, ast.Expression):
        return _eval_node(node.body, functions)

    if isinstance(node, ast.Constant):
        if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
            raise ExpressionEvaluationError(
                f"Unsupported literal type: {type(node.value).__name__}."
            )
        return node.value

    if isinstance(node, ast.Name):
        if node.id in _ALLOWED_CONSTANTS:
            return _ALLOWED_CONSTANTS[node.id]
        raise ExpressionEvaluationError(f"Unsupported identifier: '{node.id}'.")

    if isinstance(node, ast.UnaryOp):
        op_type = type(node.op)
        if op_type not in _UNARY_OPERATORS:
            raise ExpressionEvaluationError(
                f"Unsupported unary operator: {op_type.__name__}."
            )
        operand = _eval_node(node.operand, functions)
        return _UNARY_OPERATORS[op_type](operand)

    if isinstance(node, ast.BinOp):
        op_type = type(node.op)
        if op_type not in _BINARY_OPERATORS:
            raise ExpressionEvaluationError(
                f"Unsupported binary operator: {op_type.__name__}."
            )
        left = _eval_node(node.left, functions)
        right = _eval_node(node.right, functions)

        if op_type in (ast.Div, ast.FloorDiv, ast.Mod) and right == 0:
            raise ExpressionEvaluationError("Division by zero is not allowed.")

        if op_type is ast.Pow:
            if abs(right) > MAX_EXPONENT:
                raise ExpressionEvaluationError(
                    f"Exponent magnitude exceeds maximum allowed ({MAX_EXPONENT})."
                )
            if abs(left) > 10 and abs(right) > 300:
                raise ExpressionEvaluationError(
                    "Exponentiation result would exceed safe numeric bounds."
                )

        try:
            result = _BINARY_OPERATORS[op_type](left, right)
        except ZeroDivisionError as exc:
            raise ExpressionEvaluationError("Division by zero is not allowed.") from exc
        except OverflowError as exc:
            raise ExpressionEvaluationError("Numeric overflow during calculation.") from exc

        if isinstance(result, complex):
            raise ExpressionEvaluationError("Complex results are not supported.")
        if isinstance(result, float) and (math.isnan(result) or math.isinf(result)):
            raise ExpressionEvaluationError("Result is out of finite numeric range.")
        if abs(result) > MAX_NUMERIC_MAGNITUDE:
            raise ExpressionEvaluationError("Result exceeds maximum supported magnitude.")
        return result

    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name) or node.func.id not in functions:
            func_name = node.func.id if isinstance(node.func, ast.Name) else type(node.func).__name__
            raise ExpressionEvaluationError(f"Unsupported function: '{func_name}'.")
        if node.keywords:
            raise ExpressionEvaluationError("Keyword arguments are not supported.")

        func_name = node.func.id
        func = functions[func_name]
        args = [_eval_node(arg, functions) for arg in node.args]

        if func_name == "log":
            if len(args) not in (1, 2):
                raise ExpressionEvaluationError(
                    "Function 'log' expects 1 or 2 arguments."
                )
        elif func_name == "round":
            if len(args) not in (1, 2):
                raise ExpressionEvaluationError(
                    "Function 'round' expects 1 or 2 arguments."
                )
            if len(args) == 2 and not isinstance(args[1], int):
                raise ExpressionEvaluationError(
                    "Second argument to 'round' must be an integer."
                )
        elif len(args) != 1:
            raise ExpressionEvaluationError(
                f"Function '{func_name}' expects exactly 1 argument."
            )

        try:
            result = func(*args)
        except (ValueError, TypeError) as exc:
            raise ExpressionEvaluationError(
                f"Math domain error in '{func_name}': {exc}"
            ) from exc
        except OverflowError as exc:
            raise ExpressionEvaluationError("Numeric overflow during function call.") from exc

        if isinstance(result, float) and (math.isnan(result) or math.isinf(result)):
            raise ExpressionEvaluationError("Result is out of finite numeric range.")
        if abs(result) > MAX_NUMERIC_MAGNITUDE:
            raise ExpressionEvaluationError("Result exceeds maximum supported magnitude.")
        return result

    raise ExpressionEvaluationError(
        f"Unsupported expression element: {type(node).__name__}."
    )


def evaluate_expression(expression: str, angle_mode: AngleMode = "rad") -> int | float:
    """Parse and safely evaluate a mathematical expression using Python's AST."""
    if not isinstance(expression, str):
        raise ExpressionEvaluationError("Expression must be a string.")
    if angle_mode not in ("rad", "deg"):
        raise ExpressionEvaluationError("angle_mode must be 'rad' or 'deg'.")

    cleaned = expression.strip().replace("^", "**")
    if not cleaned:
        raise ExpressionEvaluationError("Expression cannot be empty.")
    if len(cleaned) > MAX_EXPRESSION_LENGTH:
        raise ExpressionEvaluationError(
            f"Expression exceeds maximum length of {MAX_EXPRESSION_LENGTH} characters."
        )

    try:
        tree = ast.parse(cleaned, mode="eval")
    except SyntaxError as exc:
        raise ExpressionEvaluationError(f"Syntax error: {exc.msg}.") from exc

    _validate_ast_depth(tree)
    functions = _build_functions(angle_mode)
    result = _eval_node(tree, functions)

    if isinstance(result, float):
        if result.is_integer():
            return int(result)
        return round(result, 12)
    return result

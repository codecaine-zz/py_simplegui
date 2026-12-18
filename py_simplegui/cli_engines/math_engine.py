"""Safe AST-based mathematical expression evaluator (zero `eval()`)."""

from __future__ import annotations

import ast
import math
import operator
from typing import Mapping

_BIN_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
    ast.BitXor: operator.pow,
}

_UNARY_OPS = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}

_SAFE_FUNCS = {
    "abs": abs,
    "round": round,
    "min": min,
    "max": max,
    "sqrt": math.sqrt,
    "cbrt": lambda x: math.copysign(abs(x) ** (1.0 / 3.0), x),
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "asin": math.asin,
    "acos": math.acos,
    "atan": math.atan,
    "atan2": math.atan2,
    "sinh": math.sinh,
    "cosh": math.cosh,
    "tanh": math.tanh,
    "log": math.log10,
    "log10": math.log10,
    "log2": math.log2,
    "ln": math.log,
    "exp": math.exp,
    "floor": math.floor,
    "ceil": math.ceil,
    "pow": math.pow,
    "fact": lambda x: _safe_factorial(x),
    "factorial": lambda x: _safe_factorial(x),
    "deg": math.degrees,
    "rad": math.radians,
}

_MAX_EXPR_LEN = 4096
_MAX_AST_NODES = 512
_MAX_DEPTH = 40


def _safe_factorial(x: float) -> float:
    if not math.isfinite(x) or x < 0 or x > 1000 or x != int(x):
        raise ValueError("Factorial argument must be an integer between 0 and 1000")
    return float(math.factorial(int(x)))


def _preprocess(expr: str) -> str:
    s = str(expr or "").strip()
    if not s:
        raise ValueError("Empty mathematical expression")
    if len(s) > _MAX_EXPR_LEN:
        raise ValueError("Mathematical expression exceeds maximum length")
    # Support common calculator caret exponentiation `2^8` -> `2**8`
    s = s.replace("^", "**")
    return s


def _eval_node(node: ast.AST, variables: Mapping[str, float], depth: int = 0) -> float:
    if depth > _MAX_DEPTH:
        raise ValueError("Expression nesting too deep")
    if isinstance(node, ast.Expression):
        return _eval_node(node.body, variables, depth + 1)
    if isinstance(node, ast.Constant):
        if isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            return float(node.value)
        raise ValueError(f"Unsupported constant: {node.value!r}")
    if isinstance(node, ast.Name):
        ident = node.id
        if ident.startswith("_"):
            raise ValueError(f"Unsupported identifier: {ident}")
        if ident in variables:
            return float(variables[ident])
        low = ident.lower()
        if low in _SAFE_CONSTS:
            return float(_SAFE_CONSTS[low])
        raise ValueError(f"Unknown identifier: {ident}")
    if isinstance(node, ast.UnaryOp):
        op_fn = _UNARY_OPS.get(type(node.op))
        if op_fn is None:
            raise ValueError(f"Unsupported unary operator: {type(node.op).__name__}")
        return float(op_fn(_eval_node(node.operand, variables, depth + 1)))
    if isinstance(node, ast.BinOp):
        op_fn = _BIN_OPS.get(type(node.op))
        if op_fn is None:
            raise ValueError(f"Unsupported operator: {type(node.op).__name__}")
        left = _eval_node(node.left, variables, depth + 1)
        right = _eval_node(node.right, variables, depth + 1)
        if isinstance(node.op, (ast.Pow, ast.BitXor)) and (not math.isfinite(right) or abs(right) > 1000):
            raise ValueError("Exponent out of safe range")
        return float(op_fn(left, right))
    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name) or node.keywords:
            raise ValueError("Unsupported function call")
        fname = node.func.id.lower()
        fn = _SAFE_FUNCS.get(fname)
        if fn is None:
            raise ValueError(f"Unknown function: {node.func.id}")
        args = [_eval_node(a, variables, depth + 1) for a in node.args]
        if fname == "pow" and len(args) == 2 and (not math.isfinite(args[1]) or abs(args[1]) > 1000):
            raise ValueError("Exponent out of safe range")
        return float(fn(*args))
    raise ValueError(f"Unsupported expression syntax: {type(node).__name__}")


def evaluate_safe_math(expression: str, variables: Mapping[str, float] | None = None) -> float:
    """Safely evaluate a math expression via Python AST without `eval()`."""
    cleaned = _preprocess(expression)
    tree = ast.parse(cleaned, mode="eval")
    if sum(1 for _ in ast.walk(tree)) > _MAX_AST_NODES:
        raise ValueError("Mathematical expression exceeds complexity limit")
    return _eval_node(tree, variables or {})


evaluateSafeMath = evaluate_safe_math

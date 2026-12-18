#!/usr/bin/env python3
"""High-Precision Scientific Calculator & Calculus Evaluator CLI."""

from __future__ import annotations

import math
import re
import sys
from pathlib import Path
from typing import Mapping

_REPO_ROOT = str(Path(__file__).resolve().parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from py_simplegui.cli_engines.math_engine import evaluate_safe_math  # noqa: E402
from py_simplegui.simplecli import SimpleCLI  # noqa: E402

_EXTRA_CONSTANTS: dict[str, float] = {
    "phi": (1.0 + math.sqrt(5.0)) / 2.0,
}

_ASSIGN_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.+)$")


def evaluate_expression(
    expr_str: str,
    variables: Mapping[str, float] | None = None,
) -> tuple[float, str | None]:
    """Safely evaluate a scientific math expression via AST-based `evaluate_safe_math`."""
    try:
        normalized = (
            expr_str.replace("π", "pi")
            .replace("τ", "tau")
            .replace("φ", "phi")
        )
        merged = dict(_EXTRA_CONSTANTS)
        if variables:
            merged.update(variables)
        res = evaluate_safe_math(normalized, merged)
        return res, None
    except Exception as exc:
        return float("nan"), str(exc) or "Syntax Error"


def evaluateExpression(
    expr_str: str,
    variables: Mapping[str, float] | None = None,
) -> dict[str, object]:
    res, err = evaluate_expression(expr_str, variables)
    if err is not None:
        return {"result": res, "error": err}
    return {"result": res}


def compute_derivative(fn_str: str, x_val: float) -> float:
    """Numerical derivative f'(x) using central difference."""
    h = 1e-6
    hi, err_hi = evaluate_expression(fn_str, {"x": x_val + h})
    lo, err_lo = evaluate_expression(fn_str, {"x": x_val - h})
    if err_hi or err_lo:
        return float("nan")
    return (hi - lo) / (2.0 * h)


def compute_integral(fn_str: str, a: float, b: float, n: int = 1000) -> float:
    """Definite integral ∫ f(x) dx using Simpson's Rule."""
    if n % 2 != 0:
        n += 1
    h = (b - a) / n
    fa, ea = evaluate_expression(fn_str, {"x": a})
    fb, eb = evaluate_expression(fn_str, {"x": b})
    if ea or eb:
        return float("nan")
    total = fa + fb
    for i in range(1, n):
        x = a + i * h
        fx, ex = evaluate_expression(fn_str, {"x": x})
        if ex:
            return float("nan")
        total += (2.0 if i % 2 == 0 else 4.0) * fx
    return (h / 3.0) * total


def run_interactive(app: SimpleCLI) -> None:
    app.panel(
        "Kalker Scientific REPL",
        "Supported: sin, cos, tan, sqrt, ln, log, exp, pi, e, tau, phi, derivative, integral",
    )
    scope: dict[str, float] = {}
    is_tty = sys.stdin.isatty()
    while True:
        user_in = app.prompt("kalker", "sin(pi / 4) * sqrt(144)").strip()
        if user_in in ("exit", "q"):
            break

        app.resetTimer()
        m = _ASSIGN_RE.match(user_in)
        if m:
            var_name = m.group(1).lower()
            if var_name in ("__proto__", "constructor", "prototype"):
                app.error(f"Reserved variable name: {var_name}")
                if not is_tty:
                    break
                continue
            res, err = evaluate_expression(m.group(2), scope)
            if err or math.isnan(res):
                app.error(f"Calculation Error: {err or 'Invalid expression'}")
            else:
                scope[var_name] = res
                app.success(f"{var_name} = {app.bold(app.cyan(str(res)))}")
            if not is_tty:
                break
            continue

        res, err = evaluate_expression(user_in, scope)
        if err or math.isnan(res):
            app.error(f"Calculation Error: {err or 'Invalid expression'}")
        else:
            scope["ans"] = res
            app.success(f"Result ({app.elapsedMs()} ms): {app.bold(app.cyan(str(res)))}")
        if not is_tty:
            break


def main(argv: list[str] | None = None) -> int:
    app = SimpleCLI.newApp("kalker-cli", "1.0.0").setDescription(
        "High-Precision Scientific Calculator & Calculus Evaluator CLI",
    )
    app.addFlagString(
        "expr",
        "e",
        "",
        'Math expression to evaluate (e.g. "sin(pi / 4) * sqrt(144)")',
    )
    app.addFlagString(
        "diff",
        "d",
        "",
        'Compute numerical derivative d/dx of function at point x (e.g. "x^2 + 3*x, x=4")',
    )
    app.addFlagString(
        "integral",
        "i",
        "",
        'Compute definite integral ∫ f(x) dx from a to b (e.g. "x^2, 0, 3")',
    )
    app.addFlagBool(
        "interactive",
        "x",
        False,
        "Launch interactive scientific math REPL",
    )

    if not app.parseCli(argv):
        return 0

    app.banner(
        "Kalker Scientific & Calculus Studio",
        "v1.0.0 - Mathematical Engine",
    )

    diff_arg = app.getFlagString("diff").strip()
    int_arg = app.getFlagString("integral").strip()

    if diff_arg:
        parts = [s.strip() for s in diff_arg.split(",")]
        fn_str = parts[0] if parts else ""
        x_part = parts[1] if len(parts) > 1 else ""
        x_clean = re.sub(r"^x\s*=\s*", "", x_part, flags=re.IGNORECASE) or "1"
        try:
            x_val = float(x_clean)
        except ValueError:
            app.error(f'Calculation Error: Invalid evaluation point "{x_part}"')
            return 1
        d_val = compute_derivative(fn_str, x_val)
        if not math.isfinite(d_val):
            app.error(f'Calculation Error: Invalid derivative function "{fn_str}"')
            return 1
        app.table(
            ["Calculus Operation", "Function f(x)", "Evaluation Point (x)", "Derivative f'(x)"],
            [["d/dx (Derivative)", fn_str, str(x_val), f"{d_val:.6f}"]],
        )
        return 0

    if int_arg:
        parts = [s.strip() for s in int_arg.split(",")]
        fn_str = parts[0] if parts else ""
        a_str = parts[1] if len(parts) > 1 and parts[1] else "0"
        b_str = parts[2] if len(parts) > 2 and parts[2] else "1"
        try:
            a_val = float(a_str)
            b_val = float(b_str)
        except ValueError:
            app.error(f'Calculation Error: Invalid bounds "{a_str}", "{b_str}"')
            return 1
        area = compute_integral(fn_str, a_val, b_val)
        if not math.isfinite(area):
            app.error(f'Calculation Error: Invalid integral function "{fn_str}"')
            return 1
        app.table(
            ["Calculus Operation", "Integrand f(x)", "Lower Bound (a)", "Upper Bound (b)", "Definite Integral ∫"],
            [["∫ Definite Integral", fn_str, str(a_val), str(b_val), f"{area:.6f}"]],
        )
        return 0

    if app.getFlagBool("interactive"):
        run_interactive(app)
        return 0

    pos = app.getPositionalArgs()
    expr = " ".join(pos) if pos else (app.getFlagString("expr") or "sin(pi / 4) * sqrt(144)")
    app.resetTimer()
    result, err = evaluate_expression(expr)
    if err or math.isnan(result):
        app.error(f"Calculation Error: {err or 'Invalid expression'}")
        return 1

    app.table(
        ["Mathematical Expression", "Calculated Result", "Evaluation Duration"],
        [[expr, str(result), f"{app.elapsedMs()} ms"]],
    )

    d_sample = compute_derivative("x^2 * sin(x)", math.pi / 4.0)
    i_sample = compute_integral("x^2", 0.0, 3.0)
    app.step(1, "Calculus Engine Demonstrations")
    app.printKv(
        {
            "Derivative d/dx [x^2 * sin(x)] at x = π/4": f"{d_sample:.6f}",
            "Integral ∫ [x^2] dx from 0 to 3": f"{i_sample:.6f}",
        }
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

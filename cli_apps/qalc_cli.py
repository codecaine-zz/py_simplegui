#!/usr/bin/env python3
"""Qalculate Algebraic Equation Solver & Math Engine CLI."""

from __future__ import annotations

import math
import re
import shutil
import subprocess
import sys
from pathlib import Path

_REPO_ROOT = str(Path(__file__).resolve().parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from py_simplegui.cli_engines.math_engine import evaluate_safe_math  # noqa: E402
from py_simplegui.simplecli import SimpleCLI  # noqa: E402

_LINEAR_RE = re.compile(r"([+-]?\s*\d*\.?\d*)\s*\*?\s*x\s*([+-]\s*\d+\.?\d*)?")
_GCD_LCM_RE = re.compile(r"\b(gcd|lcm)\s*\(\s*([+-]?\d+)\s*,\s*([+-]?\d+)\s*\)", re.IGNORECASE)


def gcd(a: int, b: int) -> int:
    return math.gcd(int(a), int(b))


def lcm(a: int, b: int) -> int:
    return math.lcm(int(a), int(b))


def solve_linear(eq_str: str) -> dict[str, object] | None:
    """Solve a linear equation of the form `a*x + b = c`."""
    try:
        parts = eq_str.split("=")
        if len(parts) != 2:
            return None
        left = parts[0].strip()
        right = float(parts[1].strip() or "0")

        m = _LINEAR_RE.search(left)
        if not m:
            return None

        raw_a = re.sub(r"\s+", "", m.group(1) or "")
        if raw_a in ("", "+"):
            a = 1.0
        elif raw_a == "-":
            a = -1.0
        else:
            a = float(raw_a)
        if a == 0.0:
            return None

        raw_b = re.sub(r"\s+", "", m.group(2) or "")
        b = float(raw_b) if raw_b else 0.0
        x = (right - b) / a
        b_disp = int(b) if b.is_integer() else b
        a_disp = int(a) if a.is_integer() else a
        r_disp = int(right) if right.is_integer() else right
        x_disp = int(x) if x.is_integer() else x
        return {"x": x_disp, "formula": f"x = ({r_disp} - {b_disp}) / {a_disp}"}
    except Exception:
        return None


def _eval_with_number_theory(expr: str) -> float:
    def _repl(m: re.Match[str]) -> str:
        fn = m.group(1).lower()
        a = int(m.group(2))
        b = int(m.group(3))
        val = gcd(a, b) if fn == "gcd" else lcm(a, b)
        return str(val)

    expanded = expr
    for _ in range(8):
        nxt = _GCD_LCM_RE.sub(_repl, expanded)
        if nxt == expanded:
            break
        expanded = nxt
    return evaluate_safe_math(expanded)


def main(argv: list[str] | None = None) -> int:
    app = SimpleCLI.newApp("qalc-cli", "1.0.0").setDescription(
        "Advanced Algebraic Equation Solver & Scientific Engine",
    )
    app.addFlagString(
        "solve",
        "s",
        "",
        'Solve algebraic equation (e.g. "2*x + 5 = 15")',
    )
    app.addFlagString(
        "eval",
        "e",
        "",
        'Evaluate expression (e.g. "gcd(48, 180) + lcm(12, 15)")',
    )

    if not app.parseCli(argv):
        return 0

    app.banner(
        "Qalculate Algebraic Solver",
        "v1.0.0 - Equation & Number Theory Engine",
    )

    qalc_bin = shutil.which("qalc")
    eval_expr = app.getFlagString("eval").strip()
    if eval_expr:
        if qalc_bin:
            proc = subprocess.run([qalc_bin, "-t", eval_expr], capture_output=True, text=True, timeout=10)
            if proc.returncode == 0 and proc.stdout.strip():
                app.printKv({"Engine": "qalc", "Expression": eval_expr, "Result": proc.stdout.strip()})
                return 0
        try:
            val = _eval_with_number_theory(eval_expr)
            disp = int(val) if val.is_integer() else val
            app.printKv({"Expression": eval_expr, "Result": str(disp)})
            return 0
        except Exception as exc:
            app.error(f"Evaluation error: {exc}")
            return 1

    pos = app.getPositionalArgs()
    eq = app.getFlagString("solve") or (" ".join(pos) if pos else "2*x + 10 = 50")
    res = solve_linear(eq)

    if res is not None:
        app.table(
            ["Equation", "Step Derivation", "Solution (x)"],
            [[eq, str(res["formula"]), str(res["x"])]],
        )
    else:
        if qalc_bin:
            proc = subprocess.run([qalc_bin, "-t", eq], capture_output=True, text=True, timeout=10)
            if proc.returncode == 0 and proc.stdout.strip():
                app.printKv({"Engine": "qalc", "Expression": eq, "Result": proc.stdout.strip()})
                return 0
        app.printKv(
            {
                "Expression": eq,
                "GCD(48, 180)": gcd(48, 180),
                "LCM(12, 15)": lcm(12, 15),
            }
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

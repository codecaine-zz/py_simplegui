#!/usr/bin/env python3
"""Orbit Universal Computing Suite & Scientific Calculator CLI."""

from __future__ import annotations

import math
import sys
from pathlib import Path
from typing import Mapping

_REPO_ROOT = str(Path(__file__).resolve().parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from py_simplegui.cli_engines.math_engine import (  # noqa: E402
    evaluateSafeMath as _engine_evaluate_safe_math,
    evaluate_safe_math as _engine_evaluate_safe_math_snake,
)
from py_simplegui.simplecli import SimpleCLI  # noqa: E402

_EXTRA_CONSTANTS: dict[str, float] = {
    "phi": (1.0 + math.sqrt(5.0)) / 2.0,
}


def evaluate_safe_math(expression: str, variables: Mapping[str, float] | None = None) -> float:
    """Safely evaluate a mathematical expression using the AST-based math engine."""
    normalized = (
        expression.replace("π", "pi")
        .replace("τ", "tau")
        .replace("φ", "phi")
    )
    merged = dict(_EXTRA_CONSTANTS)
    if variables:
        merged.update(variables)
    return _engine_evaluate_safe_math_snake(normalized, merged)


evaluateSafeMath = evaluate_safe_math
_REEXPORT_CHECK = (_engine_evaluate_safe_math,)


def _build_calculator_window() -> object:
    from py_simplegui import SimpleWindow

    win = SimpleWindow(
        "Orbit Universal Computing Suite",
        780,
        520,
        theme="apple_dark",
        auto_save_state=False,
    )
    win.add_heading("Orbit Universal Computing Suite", "v2.7.0 - Safe AST Scientific Calculator")
    with win.card("Expression Evaluator"):
        win.add_form_field("Expression:", "txt_expr", "sin(pi/4) + sqrt(16)")
        win.add_form_field("Result:", "txt_result", "")

    def _evaluate(w: SimpleWindow) -> None:
        expr = w.get_text("txt_expr") or "0"
        try:
            res = evaluate_safe_math(expr)
            w.set_text("txt_result", str(res))
        except Exception as exc:
            w.set_text("txt_result", f"Error: {exc}")

    win.add_button("Evaluate", _evaluate)
    return win


def main(argv: list[str] | None = None) -> int:
    app = SimpleCLI.newApp("calculator-cli", "2.7.0").setDescription(
        "Orbit Universal Computing Suite & Scientific Calculator CLI",
    )
    app.addFlagBool(
        "gui",
        "g",
        False,
        "Launch Orbit Universal Computing Suite desktop application",
    )
    app.addFlagBool(
        "server",
        "s",
        False,
        "Launch background web server without opening window",
    )
    app.addFlagInt(
        "port",
        "p",
        0,
        "Specific HTTP port to bind to when running as server",
    )
    app.addFlagString(
        "eval",
        "e",
        "",
        "Evaluate mathematical expression (e.g. 'sin(pi/4) + sqrt(16)')",
    )

    if not app.parseCli(argv):
        return 0

    if app.getFlagBool("gui"):
        print("⚡ Launching Orbit Universal Computing Suite GUI...")
        try:
            win = _build_calculator_window()
            win.run()  # type: ignore[attr-defined]
            return 0
        except Exception as exc:
            app.error(f"Failed to launch GUI: {exc}")
            return 1

    if app.getFlagBool("server"):
        port = app.getFlagInt("port") or 0
        app.banner("Orbit Universal Computing Suite", "v2.7.0 - Web Server")
        try:
            win = _build_calculator_window()
            srv = win.serve(host="127.0.0.1", port=port, open_browser=False, block=False)  # type: ignore[attr-defined]
            bound_port = getattr(srv, "port", port)
            print(f"⚡ Server active at: http://127.0.0.1:{bound_port}")
            print("Press Ctrl+C to stop.")
            srv.wait() if hasattr(srv, "wait") else win.serve(host="127.0.0.1", port=bound_port, open_browser=False, block=True)  # type: ignore[attr-defined]
            return 0
        except KeyboardInterrupt:
            return 0
        except Exception as exc:
            app.error(f"Failed to start server: {exc}")
            return 1

    eval_expr = app.getFlagString("eval").strip()
    if eval_expr:
        try:
            result = evaluate_safe_math(eval_expr)
            app.banner("Orbit Math Evaluator", "v2.7.0")
            app.printKv(
                {
                    "Expression": eval_expr,
                    "Result": str(result),
                    "Type": type(result).__name__,
                }
            )
            return 0
        except Exception as exc:
            print(f"Evaluation Error: {exc}", file=sys.stderr)
            return 1

    args = app.getPositionalArgs()
    if args:
        expr = " ".join(args)
        try:
            result = evaluate_safe_math(expr)
            app.banner("Orbit Math Evaluator", "v2.7.0")
            app.printKv(
                {
                    "Expression": expr,
                    "Result": str(result),
                }
            )
            return 0
        except Exception as exc:
            print(f"Evaluation Error: {exc}", file=sys.stderr)
            return 1

    print("⚡ Launching Orbit Universal Computing Suite GUI...")
    try:
        win = _build_calculator_window()
        win.run()  # type: ignore[attr-defined]
        return 0
    except Exception as exc:
        app.error(f"Failed to launch GUI: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

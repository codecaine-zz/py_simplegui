#!/usr/bin/env python3
"""Programmer Calculator (HEX, DEC, OCT, BIN, Bitwise Ops) CLI."""

from __future__ import annotations

import math
import sys
from pathlib import Path

_REPO_ROOT = str(Path(__file__).resolve().parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from py_simplegui.cli_engines.math_engine import evaluate_safe_math  # noqa: E402
from py_simplegui.simplecli import SimpleCLI  # noqa: E402

_MASK64 = (1 << 64) - 1


def evaluate_math_expr(expr: str) -> float | None:
    """Safely evaluate a math expression via AST-based `evaluate_safe_math`."""
    try:
        res = evaluate_safe_math(expr)
        return res if math.isfinite(res) else None
    except Exception:
        return None


def parse_radix_number(raw: str) -> int:
    clean = raw.strip().lower()
    if not clean:
        return 0
    try:
        return int(clean, 0)
    except ValueError:
        evaluated = evaluate_math_expr(raw)
        if evaluated is not None:
            return int(math.trunc(evaluated))
        return 0


def to_binary_string(val: int) -> str:
    bits = format(val & _MASK64, "064b")
    return " ".join(bits[i : i + 8] for i in range(0, 64, 8))


def display_radix_table(app: SimpleCLI, val: int) -> None:
    uval = val & _MASK64
    hex_val = f"0x{uval:X}" if val >= 0 else f"-0x{abs(val):X}"
    dec_val = str(val)
    oct_val = f"0o{uval:o}" if val >= 0 else f"-0o{abs(val):o}"
    bin_val = to_binary_string(val)

    app.table(
        ["Radix Base", "Representation", "Bit Size"],
        [
            ["HEX (Base 16)", hex_val, "64-bit"],
            ["DEC (Base 10)", dec_val, "64-bit"],
            ["OCT (Base 8)", oct_val, "64-bit"],
            ["BIN (Base 2)", bin_val, "64-bit formatted"],
        ],
    )

    not_val = (~val) & _MASK64
    hex_digits = max(2, len(f"{uval:X}"))
    app.printKv(
        {
            "Bitwise NOT (~val)": f"0x{not_val:X}",
            "Byte Length": f"{(hex_digits + 1) // 2} bytes",
        }
    )


def apply_bitwise_op(op_name: str, a: int, b: int) -> int:
    op = op_name.strip().upper()
    if op == "NOT":
        return (~a) & _MASK64
    if op == "AND":
        return a & b
    if op == "OR":
        return a | b
    if op == "XOR":
        return a ^ b
    if op == "SHL":
        return (a << b) & _MASK64
    if op == "SHR":
        return (a & _MASK64) >> b
    raise ValueError(f"Unsupported bitwise operation: {op_name}")


def run_interactive(app: SimpleCLI) -> None:
    app.panel(
        "Programmer Calculator REPL",
        "Enter decimal, hex (0x...), or binary (0b...) numbers.",
    )
    is_tty = sys.stdin.isatty()
    while True:
        raw = app.prompt("Enter number", "0xDEADBEEF")
        if raw.lower() in ("exit", "q"):
            break
        num = parse_radix_number(raw)
        display_radix_table(app, num)
        if not is_tty:
            break
        if not app.confirm("Inspect another number?", True):
            break


def _launch_gui(app: SimpleCLI) -> int:
    try:
        from py_simplegui import SimpleWindow

        win = SimpleWindow("Universal Calculator Studio", 720, 480, theme="apple_dark", auto_save_state=False)
        win.add_heading("Universal Calculator Studio", "Programmer Radix & Scientific Math Evaluator")
        with win.card("Expression / Value"):
            win.add_form_field("Expression:", "txt_expr", "2^16 + 1024")
            win.add_form_field("Result:", "txt_res", "")

        def _on_eval(w: SimpleWindow) -> None:
            expr = w.get_text("txt_expr") or "0"
            val = evaluate_math_expr(expr)
            if val is None:
                ival = parse_radix_number(expr)
                w.set_text("txt_res", f"DEC {ival} | HEX 0x{ival & _MASK64:X}")
            else:
                ival = int(math.trunc(val))
                w.set_text("txt_res", f"{val} (HEX 0x{ival & _MASK64:X})")

        win.add_button("Evaluate", _on_eval)
        win.run()
        return 0
    except Exception as exc:
        app.error(f"Unable to launch desktop GUI: {exc}")
        return 1


def main(argv: list[str] | None = None) -> int:
    app = SimpleCLI.newApp("calc-cli", "1.0.0").setDescription(
        "Programmer Calculator (HEX, DEC, OCT, BIN, Bitwise Ops) CLI",
    )
    app.addFlagString(
        "val",
        "v",
        "255",
        "Numeric value (prefix with 0x for Hex, 0b for Binary, or standard Decimal)",
    )
    app.addFlagString(
        "expr",
        "e",
        "",
        'Arithmetic or bitwise expression to evaluate (e.g. "12 * 12" or "2^16 + 1024")',
    )
    app.addFlagString(
        "op",
        "o",
        "",
        "Bitwise operation (e.g. NOT, AND, OR, XOR, SHL, SHR)",
    )
    app.addFlagString(
        "val2",
        "w",
        "",
        "Second operand for binary bitwise operation",
    )
    app.addFlagBool(
        "interactive",
        "x",
        False,
        "Launch interactive programmer calculator",
    )
    app.addFlagBool(
        "gui",
        "g",
        False,
        "Launch Universal Calculator Studio desktop GUI",
    )

    if not app.parseCli(argv):
        return 0

    if app.getFlagBool("gui"):
        return _launch_gui(app)

    app.banner("Programmer Calculator CLI", "v1.0.0 - Radix & Bitwise Engine")

    if app.getFlagBool("interactive"):
        run_interactive(app)
        return 0

    op_str = app.getFlagString("op").strip()
    expr_str = app.getFlagString("expr").strip()
    pos = app.getPositionalArgs()

    if op_str:
        val1_raw = pos[0] if pos else (app.getFlagString("val") or "255")
        val2_raw = app.getFlagString("val2") or (pos[1] if len(pos) > 1 else "0")
        a = parse_radix_number(val1_raw)
        b = parse_radix_number(val2_raw)
        try:
            out_val = apply_bitwise_op(op_str, a, b)
        except ValueError as exc:
            app.error(str(exc))
            return 1
        app.info(f"Bitwise {op_str.upper()}: {a} & {b} -> {out_val}" if op_str.upper() != "NOT" else f"Bitwise NOT: {a} -> {out_val}")
        display_radix_table(app, out_val)
        return 0

    if expr_str:
        res = evaluate_math_expr(expr_str)
        if res is not None:
            app.info(f"Expression: {expr_str} = {res}")
            display_radix_table(app, int(math.trunc(res)))
        else:
            display_radix_table(app, parse_radix_number(expr_str))
        return 0

    val_str = pos[0] if pos else (app.getFlagString("val") or "255")
    display_radix_table(app, parse_radix_number(val_str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

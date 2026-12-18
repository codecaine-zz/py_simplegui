#!/usr/bin/env python3
"""Physical Unit & Dimension Physics Calculator CLI."""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

_REPO_ROOT = str(Path(__file__).resolve().parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from py_simplegui.simplecli import SimpleCLI  # noqa: E402

# (dimension, base_factor_to_SI)
_UNITS: dict[str, tuple[str, float]] = {
    # length -> meters
    "m": ("length", 1.0),
    "meter": ("length", 1.0),
    "meters": ("length", 1.0),
    "km": ("length", 1000.0),
    "kilometer": ("length", 1000.0),
    "kilometers": ("length", 1000.0),
    "cm": ("length", 0.01),
    "mm": ("length", 0.001),
    "mi": ("length", 1609.344),
    "mile": ("length", 1609.344),
    "miles": ("length", 1609.344),
    "yd": ("length", 0.9144),
    "ft": ("length", 0.3048),
    "in": ("length", 0.0254),
    # time -> seconds
    "s": ("time", 1.0),
    "sec": ("time", 1.0),
    "second": ("time", 1.0),
    "seconds": ("time", 1.0),
    "min": ("time", 60.0),
    "minute": ("time", 60.0),
    "minutes": ("time", 60.0),
    "h": ("time", 3600.0),
    "hr": ("time", 3600.0),
    "hour": ("time", 3600.0),
    "hours": ("time", 3600.0),
    # speed -> m/s
    "m/s": ("speed", 1.0),
    "km/h": ("speed", 1000.0 / 3600.0),
    "kph": ("speed", 1000.0 / 3600.0),
    "mph": ("speed", 1609.344 / 3600.0),
    "knots": ("speed", 1852.0 / 3600.0),
    # mass -> kg
    "kg": ("mass", 1.0),
    "g": ("mass", 0.001),
    "lb": ("mass", 0.45359237),
    "lbs": ("mass", 0.45359237),
    "oz": ("mass", 0.028349523125),
    # data -> bytes (binary 1024-based matching numbat_cli.ts table)
    "b": ("data", 1.0),
    "kb": ("data", 1024.0),
    "mb": ("data", 1024.0 ** 2),
    "gb": ("data", 1024.0 ** 3),
    "gigabyte": ("data", 1024.0 ** 3),
    "gigabytes": ("data", 1024.0 ** 3),
    "tb": ("data", 1024.0 ** 4),
    "terabyte": ("data", 1024.0 ** 4),
    "terabytes": ("data", 1024.0 ** 4),
    # energy -> joules
    "j": ("energy", 1.0),
    "kj": ("energy", 1000.0),
    "mj": ("energy", 1_000_000.0),
    "megajoule": ("energy", 1_000_000.0),
    "megajoules": ("energy", 1_000_000.0),
    "kwh": ("energy", 3_600_000.0),
    "cal": ("energy", 4.184),
    "kcal": ("energy", 4184.0),
}

_CONV_RE = re.compile(
    r"^\s*([+-]?\d+(?:\.\d+)?)\s*([A-Za-z/]+)\s*(?:/\s*([+-]?\d+(?:\.\d+)?)\s*([A-Za-z]+))?\s+(?:to|in|->)\s+([A-Za-z/]+)\s*$",
    re.IGNORECASE,
)


def convert_unit_expr(expr: str) -> tuple[str, str, str] | None:
    """Pure-Python fallback unit converter for common `X unit [ / Y unit ] to target` expressions."""
    m = _CONV_RE.match(expr)
    if not m:
        return None
    val1 = float(m.group(1))
    unit1 = m.group(2).lower()
    val2_str = m.group(3)
    unit2 = m.group(4).lower() if m.group(4) else None
    target_unit = m.group(5).lower()

    if target_unit not in _UNITS:
        return None

    if val2_str is not None and unit2 is not None:
        val2 = float(val2_str)
        u1 = _UNITS.get(unit1)
        u2 = _UNITS.get(unit2)
        ut = _UNITS.get(target_unit)
        if not u1 or not u2 or not ut or val2 == 0:
            return None
        if u1[0] == "length" and u2[0] == "time" and ut[0] == "speed":
            si_speed = (val1 * u1[1]) / (val2 * u2[1])
            converted = si_speed / ut[1]
            return ("Velocity", f"{val1:g} {m.group(2)} / {val2:g} {m.group(4)}", f"{converted:.4g} {m.group(5)}")
        return None

    u_src = _UNITS.get(unit1)
    u_dst = _UNITS.get(target_unit)
    if not u_src or not u_dst or u_src[0] != u_dst[0]:
        return None
    converted = (val1 * u_src[1]) / u_dst[1]
    return (u_src[0].title(), f"{val1:g} {m.group(2)}", f"{converted:.6g} {m.group(5)}")


def main(argv: list[str] | None = None) -> int:
    app = SimpleCLI.newApp("numbat-cli", "1.0.0").setDescription(
        "Physical Unit & Dimension Physics Calculator",
    )
    app.addFlagString(
        "expr",
        "e",
        "500 km / 2 hours to mph",
        "Physical unit expression to evaluate",
    )

    if not app.parseCli(argv):
        return 0

    app.banner("Numbat Physical Units Engine", "v1.0.0 - Dimensional Physics")

    pos = app.getPositionalArgs()
    expr = " ".join(pos) if pos else app.getFlagString("expr")

    numbat_bin = shutil.which("numbat")
    if numbat_bin and expr:
        proc = subprocess.run([numbat_bin, "-e", expr], capture_output=True, text=True, timeout=10)
        if proc.returncode == 0 and proc.stdout.strip():
            app.printKv({"Engine": "numbat", "Expression": expr, "Result": proc.stdout.strip()})
            return 0

    conv = convert_unit_expr(expr) if expr else None
    rows: list[list[str]] = [
        ["Distance", "500 kilometers", "310.686 miles"],
        ["Velocity", "100 km/h", "27.78 m/s (62.14 mph)"],
        ["Data Storage", "1 Terabyte", "1,024 Gigabytes (8,192 Gb)"],
        ["Energy", "100 Kilowatt-hours", "360 Megajoules"],
    ]
    if conv is not None:
        rows.insert(0, [conv[0], conv[1], conv[2]])

    app.table(["Physical Dimension", "Source Value", "Converted Target"], rows)
    if not numbat_bin:
        app.info("Optional 'numbat' binary not found in PATH; using built-in unit conversion table.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

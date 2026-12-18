#!/usr/bin/env python3
"""Terminal Unicode graph, bar chart, and sparkline visualizer."""

from __future__ import annotations

import math
import sys
from pathlib import Path

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from py_simplegui.simplecli import SimpleCLI


def main(argv: list[str] | None = None) -> int:
    app = SimpleCLI.newApp("graph-cli", "1.0.0").setDescription(
        "Terminal Unicode Graph, Bar Chart & Sparkline Visualizer"
    )
    app.addFlagString("data", "d", "", "Comma-separated numeric series")
    app.addFlagString("title", "t", "System Performance Metrics", "Chart title")

    if not app.parseCli(argv):
        return 0

    app.banner(
        "Terminal Graph & Distribution Visualizer",
        "v1.0.0 - ASCII/Unicode Graphs",
    )

    pos_args = app.getPositionalArgs()
    data_str = (
        app.getFlagString("data")
        or (pos_args[0] if pos_args else "")
        or "10,30,50,80,100,75,45,25"
    )

    nums: list[float] = []
    for part in data_str.split(","):
        tok = part.strip()
        if not tok:
            continue
        try:
            val = float(tok)
            if math.isfinite(val):
                nums.append(int(val) if val.is_integer() else val)
        except ValueError:
            continue

    spark = app.sparkline(nums)
    app.info(f"Sparkline Trend: {app.bold(app.cyan(spark))}")

    bar_data: dict[str, float] = {
        f"Tick #{idx + 1}": val for idx, val in enumerate(nums)
    }
    app.barChart(app.getFlagString("title"), bar_data, 30)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

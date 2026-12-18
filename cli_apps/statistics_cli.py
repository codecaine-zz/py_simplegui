#!/usr/bin/env python3
"""Statistical analysis & metrics engine."""

from __future__ import annotations

import math
import sys
from pathlib import Path

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from py_simplegui.simplecli import SimpleCLI, Stdlib


def _fmt_num(val: float) -> int | float:
    return int(val) if val.is_integer() else round(val, 6)


def main(argv: list[str] | None = None) -> int:
    app = SimpleCLI.newApp("statistics-cli", "1.0.0").setDescription(
        "Statistical Analysis & Metrics Engine"
    )
    app.addFlagString(
        "data",
        "d",
        "12,15,22,28,34,42,48,55,68,79,88,94",
        "Numeric dataset",
    )

    if not app.parseCli(argv):
        return 0

    app.banner("Statistics Studio CLI", "v1.0.0 - Central Tendency & Dispersion")

    pos_args = app.getPositionalArgs()
    data_str = (pos_args[0] if pos_args else "") or app.getFlagString("data")
    nums: list[float] = []
    for part in data_str.split(","):
        tok = part.strip()
        if not tok:
            continue
        try:
            v = float(tok)
            if math.isfinite(v):
                nums.append(v)
        except ValueError:
            continue

    app.printKv(
        {
            "Count (N)": len(nums),
            "Sum": _fmt_num(Stdlib.sum(nums)),
            "Mean (Average)": f"{Stdlib.mean(nums):.2f}",
            "Median": f"{Stdlib.median(nums):.2f}",
            "Mode": f"{Stdlib.mode(nums):.2f}",
            "Variance": f"{Stdlib.variance(nums):.2f}",
            "Std Deviation": f"±{Stdlib.stddev(nums):.2f}",
            "Root Mean Sq (RMS)": f"{Stdlib.rms(nums):.2f}",
            "Min Value": _fmt_num(Stdlib.min(nums)),
            "Max Value": _fmt_num(Stdlib.max(nums)),
            "Sparkline Distribution": app.sparkline(nums),
        }
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Disk Storage Capacity & Partition Usage Visualizer."""

from __future__ import annotations

import sys
from pathlib import Path

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from py_simplegui.simplecli import SimpleCLI, Stdlib, Sys as ScliSys


def main(argv: list[str] | None = None) -> int:
    app = SimpleCLI.newApp("disk-cli", "1.0.0").setDescription(
        "Disk Storage Capacity & Partition Usage Visualizer"
    )
    app.addFlagString("path", "p", "/", "Target mount point or directory path to inspect")

    if not app.parseCli(argv):
        return 0

    app.banner("Disk Storage Analyzer", "v1.0.0 - Storage Metrics & Partition Gauges")

    target_path = app.getFlagString("path") or "/"
    stats = ScliSys.diskStats(target_path)

    app.printKv(
        {
            "Inspected Path": target_path,
            "Total Capacity": Stdlib.humanSize(stats.totalBytes),
            "Used Space": Stdlib.humanSize(stats.usedBytes),
            "Free Available": Stdlib.humanSize(stats.freeBytes),
            "Utilization": f"{stats.percent:.1f}%",
        }
    )

    app.gauge(
        "Partition Utilization",
        round(stats.usedBytes / (1024 ** 3), 1),
        round(stats.totalBytes / (1024 ** 3), 1),
        "GB",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""macOS launchd Service Manager & Supervisor."""

from __future__ import annotations

import sys
from pathlib import Path

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from py_simplegui.simplecli import SimpleCLI, Sys as ScliSys


def main(argv: list[str] | None = None) -> int:
    app = SimpleCLI.newApp("launchd-cli", "1.0.0").setDescription(
        "macOS launchd Service Manager & Supervisor"
    )
    app.addFlagBool("list", "l", False, "List running user daemons and agents")

    if not app.parseCli(argv):
        return 0

    app.banner("macOS Launchd Supervisor", "v1.0.0 - Daemon Controller")

    out, code = ScliSys.exec("launchctl list")
    if code != 0 or not out:
        app.warn("launchctl is unavailable or returned no services.")
        return 0

    lines = out.splitlines()[1:20]
    rows = [line.split(None, 2) for line in lines if line.strip()]
    app.table(["PID", "Status", "Label"], rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

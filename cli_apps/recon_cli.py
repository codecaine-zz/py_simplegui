#!/usr/bin/env python3
"""Security & Network Reconnaissance Suite."""

from __future__ import annotations

import sys
from pathlib import Path

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from py_simplegui.simplecli import SimpleCLI, Sys as ScliSys


def main(argv: list[str] | None = None) -> int:
    app = SimpleCLI.newApp("recon-cli", "1.0.0").setDescription(
        "Security & Network Reconnaissance Suite"
    )
    app.addFlagString("target", "t", "127.0.0.1", "Target host or IP address")

    if not app.parseCli(argv):
        return 0

    app.banner("Security Reconnaissance Suite", "v1.0.0 - Network Mapper")

    target = app.getFlagString("target")
    app.step(1, f"Pinging Target {target}")
    is_up = ScliSys.pingCheck(target)
    app.printKv(
        {
            "Host": target,
            "Status": app.green("HOST ONLINE") if is_up else app.red("HOST OFFLINE"),
        }
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

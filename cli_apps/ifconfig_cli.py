#!/usr/bin/env python3
"""Network Interface & IP Configuration Inspector."""

from __future__ import annotations

import sys
from pathlib import Path

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from py_simplegui.simplecli import SimpleCLI, Sys as ScliSys


def main(argv: list[str] | None = None) -> int:
    app = SimpleCLI.newApp("ifconfig-cli", "1.0.0").setDescription(
        "Network Interface & IP Configuration Inspector"
    )

    if not app.parseCli(argv):
        return 0

    app.banner("Network Interface Inspector", "v1.0.0 - IP & Adapter Telemetry")

    ifaces = ScliSys.networkInterfaces()
    rows = [[name, ", ".join(addrs)] for name, addrs in ifaces.items()]

    app.table(["Interface Adapter", "Assigned IP Addresses"], rows)
    app.printKv(
        {
            "Primary Local IP": ScliSys.localIp(),
            "Primary MAC": ScliSys.macAddress(),
            "Wi-Fi Network": ScliSys.wifiSsid(),
        }
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

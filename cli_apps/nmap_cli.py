#!/usr/bin/env python3
"""High-Performance TCP Port Scanner & Service Discovery."""

from __future__ import annotations

import sys
from pathlib import Path

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from py_simplegui.simplecli import SimpleCLI, Sys as ScliSys


def main(argv: list[str] | None = None) -> int:
    app = SimpleCLI.newApp("nmap-cli", "1.0.0").setDescription(
        "High-Performance TCP Port Scanner & Service Discovery"
    )
    app.addFlagString("host", "H", "127.0.0.1", "Target host IPv4 or domain")
    app.addFlagInt("start", "s", 20, "Start port range")
    app.addFlagInt("end", "e", 100, "End port range")

    if not app.parseCli(argv):
        return 0

    app.banner("TCP Port Scanner (nmap-cli)", "v1.0.0 - Network Reconnaissance")

    host = app.getFlagString("host")
    start_port = app.getFlagInt("start")
    end_port = app.getFlagInt("end")

    app.info(f"Scanning {host} ports {start_port}..{end_port}...")
    app.resetTimer()
    open_ports = ScliSys.portScan(host, start_port, end_port, 400)
    elapsed = app.elapsedMs()

    app.success(f"Port scan finished in {elapsed} ms. Found {len(open_ports)} open ports:")
    rows = [[host, str(p), "OPEN", "TCP"] for p in open_ports]
    app.table(["Target Host", "Port", "State", "Protocol"], rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

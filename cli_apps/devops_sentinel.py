#!/usr/bin/env python3
"""System Resource Guardian & Hardware Telemetry Sentinel."""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from py_simplegui.simplecli import SimpleCLI, Stdlib, Sys as ScliSys


def _format_gb(num_bytes: float) -> str:
    return f"{num_bytes / (1024 ** 3):.2f} GB"


def _render_snapshot(app: SimpleCLI) -> None:
    cpu_load = ScliSys.cpuLoad()
    mem = ScliSys.memoryInfo(True)
    ram_total = mem.total
    ram_used = mem.used
    ram_pct = mem.percent
    plat = ScliSys.osPlatform()
    disk_target = (os.environ.get("SystemDrive", "C:") + "\\") if plat == "win32" else "/"
    disk = ScliSys.diskStats(disk_target)
    battery = ScliSys.batteryPercent()
    uptime = ScliSys.osUptime()

    if plat == "darwin":
        mem_breakdown = (
            f"App {_format_gb(mem.active)} | Wired {_format_gb(mem.wired)} | "
            f"Compressed {_format_gb(mem.compressed)} | Cached {_format_gb(mem.cached)}"
        )
    elif plat == "linux":
        mem_breakdown = (
            f"Active {_format_gb(mem.active)} | Cached/Buffers {_format_gb(mem.cached)} | "
            f"Available {_format_gb(mem.free)}"
        )
    else:
        mem_breakdown = (
            f"In Use {_format_gb(mem.used)} | Available (incl. Standby) {_format_gb(mem.free)}"
        )

    disk_label = f"System Disk ({disk_target})" if plat == "win32" else "Root Disk (/)"

    app.step(1, "Host Telemetry & Hardware Info")
    app.printKv(
        {
            "Platform & OS": f"{plat} ({ScliSys.osArch()}) - {ScliSys.osRelease()}",
            "CPU Model": ScliSys.cpuModel(),
            "CPU Cores": f"{ScliSys.cpuCount()} physical/logical cores",
            "Load Average (1m, 5m, 15m)": f"{cpu_load[0]:.2f}, {cpu_load[1]:.2f}, {cpu_load[2]:.2f}",
            "Memory Used / Available": (
                f"{_format_gb(ram_used)} used / {_format_gb(mem.free)} available (of {_format_gb(ram_total)})"
            ),
            "Memory Breakdown": mem_breakdown,
            "System Uptime": Stdlib.humanDuration(uptime * 1000),
            "Local IPv4": ScliSys.localIp(),
            "Wi-Fi SSID": ScliSys.wifiSsid(),
            "Battery Level": f"{battery}%",
        }
    )

    app.step(2, "Resource Allocation Gauges")
    app.gauge(
        "Memory (RAM)",
        round(ram_used / (1024 ** 3), 2),
        round(ram_total / (1024 ** 3), 2),
        "GB",
    )
    app.gauge(
        disk_label,
        round(disk.usedBytes / (1024 ** 3), 2),
        round(disk.totalBytes / (1024 ** 3), 2),
        "GB",
    )

    if app.getFlagBool("notify") and (ram_pct > 90 or disk.percent > 90):
        ScliSys.notify(
            "Sentinel Alert",
            f"High resource utilization: RAM {ram_pct}%, Disk {disk.percent}%",
        )


def main(argv: list[str] | None = None) -> int:
    app = SimpleCLI.newApp("DevOps-Sentinel", "1.0.0").setDescription(
        "System Resource Guardian & Hardware Telemetry Sentinel"
    )
    app.addFlagInt(
        "interval",
        "i",
        0,
        "Continuous polling interval in seconds (0 = single snapshot)",
    )
    app.addFlagBool(
        "notify",
        "n",
        False,
        "Send desktop notification on high resource thresholds",
    )

    if not app.parseCli(argv):
        return 0

    app.banner("DevOps Sentinel Telemetry Hub", "v1.0.0 - Hardware & OS Health Monitor")

    interval_sec = app.getFlagInt("interval")
    _render_snapshot(app)
    if interval_sec > 0:
        try:
            while True:
                time.sleep(interval_sec)
                print("")
                _render_snapshot(app)
        except KeyboardInterrupt:
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Process Monitor Studio CLI -- Native Process Explorer, Resource Monitor & Signal Controller."""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
from pathlib import Path
from typing import Any

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from py_simplegui.simplecli import AlertKind, Ansi, SimpleCLI, Stdlib, Sys as ScliSys, TaskStatus


def _build_app() -> SimpleCLI:
    app = SimpleCLI.newApp("process-cli", "1.0.0").setDescription(
        "Native Process Explorer, Resource Monitor & Process Controller"
    )
    app.addFlagString("filter", "f", "", "Filter processes by name or command substring (e.g. python, node, chrome)")
    app.addFlagString("sort", "s", "cpu", "Sort by: cpu, mem, pid, user")
    app.addFlagInt("limit", "n", 20, "Maximum number of processes to display")
    app.addFlagString("kill", "k", "", "PID to terminate with signal")
    app.addFlagString("signal", "S", "SIGTERM", "Signal to send (SIGTERM, SIGKILL, SIGHUP)")
    app.addFlagBool("json", "j", False, "Output process table as JSON")
    return app


def _get_processes(app: SimpleCLI) -> list[dict[str, Any]]:
    res = subprocess.run(["ps", "-eo", "pid,user,%cpu,%mem,rss,comm"], capture_output=True, text=True, timeout=5)
    lines = (res.stdout or "").strip().splitlines()[1:]

    flt = app.getFlagString("filter").lower()
    procs: list[dict[str, Any]] = []
    for line in lines:
        parts = line.strip().split()
        if len(parts) < 6:
            continue
        pid = parts[0]
        user = parts[1]
        try:
            cpu = float(parts[2])
        except ValueError:
            cpu = 0.0
        try:
            mem_pct = float(parts[3])
        except ValueError:
            mem_pct = 0.0
        try:
            rss_kb = int(parts[4])
        except ValueError:
            rss_kb = 0
        comm = " ".join(parts[5:])
        rss_mb = f"{rss_kb / 1024.0:.1f}"

        if flt and flt not in comm.lower() and flt not in user.lower() and flt not in pid:
            continue
        procs.append(
            {
                "pid": pid,
                "user": user,
                "cpu": cpu,
                "memPct": mem_pct,
                "rssMb": rss_mb,
                "comm": comm,
            }
        )

    sort_mode = app.getFlagString("sort").lower()
    if sort_mode == "mem":
        procs.sort(key=lambda p: float(p["rssMb"]), reverse=True)
    elif sort_mode == "pid":
        procs.sort(key=lambda p: int(p["pid"]) if p["pid"].isdigit() else 0, reverse=True)
    elif sort_mode == "user":
        procs.sort(key=lambda p: str(p["user"]))
    else:
        procs.sort(key=lambda p: float(p["cpu"]), reverse=True)

    limit = app.getFlagInt("limit") or 20
    return procs[:limit]


def main(argv: list[str] | None = None) -> int:
    app = _build_app()
    if not app.parseCli(argv):
        return 0

    kill_pid = app.getFlagString("kill")
    sig_name = app.getFlagString("signal").upper()

    if kill_pid:
        try:
            pid_num = int(kill_pid)
        except ValueError:
            pid_num = -1
        if pid_num <= 1 or pid_num in (os.getpid(), os.getppid()):
            app.error(f"Invalid PID {kill_pid}. Protected PIDs (<= 1, self, parent) cannot be terminated.")
            return 1

        if sig_name.upper() not in ("SIGTERM", "SIGKILL", "SIGHUP", "SIGINT", "SIGSTOP", "SIGCONT"):
            app.error(f"Unsupported signal: {sig_name}")
            return 1
        sig_obj = getattr(signal, sig_name.upper(), None)
        if sig_obj is None:
            app.error(f"Unknown signal: {sig_name}")
            return 1
        try:
            os.kill(pid_num, sig_obj)
            app.success(f"Sent signal {sig_name} to process PID {pid_num}")
            return 0
        except Exception as err:
            app.error(f"Failed to kill PID {pid_num}: {err}")
            return 1

    app.banner("Process Monitor Studio CLI", "v1.0.0 - Activity Telemetry & Process Controller")

    proc_list = _get_processes(app)
    is_json = app.getFlagBool("json")
    if is_json:
        print(json.dumps(proc_list, indent=2))
        return 0

    app.info(f"Top {len(proc_list)} processes (Sorted by: {app.getFlagString('sort').upper()}):")
    app.table(
        ["PID", "USER", "%CPU", "MEM (MB)", "COMMAND"],
        [
            [
                p["pid"],
                p["user"],
                f"{p['cpu']}%",
                f"{p['rssMb']} MB",
                str(p["comm"])[:50],
            ]
            for p in proc_list
        ],
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

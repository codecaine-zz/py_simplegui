#!/usr/bin/env python3
"""Modern process viewer CLI (`procs`) ported from `bun_rad_studio/cli_apps/procs_cli.ts`."""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from py_simplegui.cli_engines import sys_tools_engine
from py_simplegui.simplecli import Ansi, SimpleCLI, Stdlib, Sys as ScliSys, colors


def _collect_processes(
    *,
    keyword: str = "",
    user: str = "",
    sort_by: str = "",
    limit: int = 20,
) -> list[dict[str, Any]]:
    if os.name == "nt":
        raw = sys_tools_engine.run_procs(limit=limit, search=keyword)
        return [{"raw": ln} for ln in raw.splitlines()]

    proc = subprocess.run(["ps", "-axo", "pid,ppid,user,%cpu,%mem,comm"], capture_output=True, text=True, timeout=5)
    lines = proc.stdout.splitlines()
    rows: list[dict[str, Any]] = []
    for ln in lines[1:]:
        parts = ln.strip().split(None, 5)
        if len(parts) < 6:
            continue
        pid_s, ppid_s, usr, cpu_s, mem_s, cmd = parts
        try:
            pid = int(pid_s)
            ppid = int(ppid_s)
            cpu = float(cpu_s)
            mem = float(mem_s)
        except ValueError:
            continue
        if user and usr.lower() != user.lower():
            continue
        if keyword and keyword.lower() not in f"{pid} {usr} {cmd}".lower():
            continue
        rows.append({"pid": pid, "ppid": ppid, "user": usr, "cpu": cpu, "mem": mem, "command": cmd})

    if sort_by == "cpu":
        rows.sort(key=lambda r: -r["cpu"])
    elif sort_by == "mem":
        rows.sort(key=lambda r: -r["mem"])
    elif sort_by == "pid":
        rows.sort(key=lambda r: r["pid"])
    return rows[:limit]


def _render_once(
    *,
    keyword: str,
    user: str,
    sort_by: str,
    limit: int,
    as_json: bool,
    tree: bool,
) -> str:
    if not as_json and not user and not sort_by and not tree:
        return sys_tools_engine.run_procs(limit=limit, search=keyword)

    procs = _collect_processes(keyword=keyword, user=user, sort_by=sort_by, limit=limit)
    if as_json:
        return json.dumps(procs, indent=2)
    if not procs:
        return "PID   PPID  USER          %CPU  %MEM  COMMAND"
    hdr = f"{'PID':>6} {'PPID':>6} {'USER':<12} {'%CPU':>6} {'%MEM':>6}  {'COMMAND'}"
    lines = [hdr]
    for p in procs:
        prefix = "├─ " if tree else ""
        lines.append(
            f"{p['pid']:>6} {p['ppid']:>6} {p['user']:<12} {p['cpu']:>6.1f} {p['mem']:>6.1f}  {prefix}{p['command']}"
        )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    app = SimpleCLI.newApp("procs", "2.0.0").setDescription("A modern replacement for ps.")
    app.addFlagString("user", "u", "", "Filter processes by owner username")
    app.addFlagBool("ports", "P", False, "Display listening network ports for each process")
    app.addFlagBool("interactive", "i", False, "Interactive process monitor mode")
    app.addFlagInt("limit", "n", 20, "Limit process output to top N rows")
    app.addFlagBool("json", "j", False, "Output processes in structured JSON format")
    app.addFlagInt("kill", "k", 0, "Send signal to terminate specified PID")
    app.addFlagString("signal", "", "SIGTERM", "Signal to send with --kill (default: SIGTERM)")
    app.addFlagBool("tree", "t", False, "Display processes in a hierarchical tree")
    app.addFlagBool("sort-cpu", "", False, "Sort processes by CPU usage descending")
    app.addFlagBool("sort-mem", "", False, "Sort processes by memory usage descending")
    app.addFlagBool("sort-pid", "", False, "Sort processes by PID ascending")
    app.addFlagBool("watch", "w", False, "Watch mode (refresh display every second)")

    if not app.parseCli(argv):
        return 0

    pos_args = app.getPositionalArgs()
    keyword = pos_args[0] if pos_args else ""
    user = app.getFlagString("user")
    limit = max(1, app.getFlagInt("limit"))
    as_json = app.getFlagBool("json")
    kill_pid = app.getFlagInt("kill")
    sig_name = app.getFlagString("signal").upper() or "SIGTERM"
    tree = app.getFlagBool("tree")
    watch = app.getFlagBool("watch")

    _ = (Ansi, colors, ScliSys, Stdlib)

    if kill_pid > 0:
        sig = getattr(signal, sig_name, signal.SIGTERM)
        try:
            os.kill(kill_pid, sig)
            app.success(f"Sent {sig_name} to PID {kill_pid}")
            return 0
        except OSError as exc:
            app.error(f"Failed to send {sig_name} to PID {kill_pid}: {exc}")
            return 1

    sort_by = ""
    if app.getFlagBool("sort-cpu"):
        sort_by = "cpu"
    elif app.getFlagBool("sort-mem"):
        sort_by = "mem"
    elif app.getFlagBool("sort-pid"):
        sort_by = "pid"

    output = _render_once(keyword=keyword, user=user, sort_by=sort_by, limit=limit, as_json=as_json, tree=tree)
    print(output)

    if watch:
        try:
            while True:
                time.sleep(1.0)
                sys.stdout.write("\x1b[2J\x1b[H")
                sys.stdout.flush()
                print(_render_once(keyword=keyword, user=user, sort_by=sort_by, limit=limit, as_json=as_json, tree=tree))
        except KeyboardInterrupt:
            return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Task Watcher CLI -- Continuous File Watcher & Automated Command Runner."""

from __future__ import annotations

import os
import shlex
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from py_simplegui.simplecli import AlertKind, Ansi, SimpleCLI, Stdlib, Sys as ScliSys, TaskStatus


def _build_app() -> SimpleCLI:
    app = SimpleCLI.newApp("watcher-cli", "1.0.0").setDescription(
        "Native Recursive File Watcher & Automated Task Trigger"
    )
    app.addFlagString("path", "p", "./src", "Directory to watch for file changes")
    app.addFlagString("exec", "x", "pytest", "Command to execute on file change")
    app.addFlagString("ext", "e", "py,ts,js,json,html,css", "Comma-separated file extensions to monitor")
    app.addFlagString(
        "ignore",
        "i",
        "node_modules,.git,dist,.temp,__pycache__,.pytest_cache",
        "Comma-separated ignore patterns",
    )
    app.addFlagInt("debounce", "d", 200, "Debounce time in milliseconds")
    app.addFlagBool("once", "1", False, "Execute command once immediately and exit without watching")
    return app


def _run_task(app: SimpleCLI, exec_cmd: str, trigger_file: str | None = None) -> int:
    ts = datetime.now().strftime("%H:%M:%S")
    if trigger_file:
        app.info(f'[{ts}] Change detected: {trigger_file} -> Executing: "{exec_cmd}"')
    else:
        app.info(f'[{ts}] Running command: "{exec_cmd}"')

    start = time.perf_counter()
    try:
        argv_cmd = shlex.split(exec_cmd)
        if not argv_cmd:
            app.error("Empty command string")
            return 1
        proc = subprocess.run(argv_cmd, env=os.environ, timeout=300)
        exit_code = int(proc.returncode)
        elapsed = f"{(time.perf_counter() - start) * 1000.0:.2f}"
        if exit_code == 0:
            app.success(f"Command completed with exit code 0 in {elapsed}ms")
        else:
            app.error(f"Command failed with exit code {exit_code} in {elapsed}ms")
        return exit_code
    except Exception as err:
        app.error(f"Failed to spawn process: {err}")
        return 1


def _snapshot_tree(target_dir: str, exts: set[str], ignore_list: list[str]) -> dict[str, float]:
    mtimes: dict[str, float] = {}
    for dirpath, dirnames, filenames in os.walk(target_dir):
        dirnames[:] = [d for d in dirnames if not any(ig in d for ig in ignore_list)]
        for fn in filenames:
            full = os.path.join(dirpath, fn)
            if any(ig in full for ig in ignore_list):
                continue
            ext = Path(fn).suffix.lstrip(".").lower()
            if exts and ext not in exts:
                continue
            try:
                mtimes[full] = os.lstat(full).st_mtime
            except OSError:
                pass
    return mtimes


def main(argv: list[str] | None = None) -> int:
    app = _build_app()
    if not app.parseCli(argv):
        return 0

    raw_path = app.getFlagString("path")
    target_dir = os.path.abspath(raw_path)
    exec_cmd = app.getFlagString("exec")
    debounce_ms = app.getFlagInt("debounce") or 200
    once_mode = app.getFlagBool("once")

    exts = {
        e.strip().lower().lstrip(".")
        for e in app.getFlagString("ext").split(",")
        if e.strip()
    }
    ignore_list = [i.strip() for i in app.getFlagString("ignore").split(",") if i.strip()]

    app.banner("Task Watcher CLI", "v1.0.0 - Native Continuous Build & Test Watcher")

    if once_mode:
        code = _run_task(app, exec_cmd)
        return 0 if code == 0 else code

    if not os.path.exists(target_dir):
        app.error(f"Target directory does not exist: {target_dir}")
        return 1

    app.panel("Watcher Configuration", f"Monitoring: {target_dir}")
    app.printKv(
        {
            "Target Directory": target_dir,
            "Trigger Command": exec_cmd,
            "Extensions": ", ".join(sorted(exts)),
            "Debounce": f"{debounce_ms}ms",
            "Status": app.green("Active (Press Ctrl+C to terminate)"),
        }
    )

    _run_task(app, exec_cmd)
    prev = _snapshot_tree(target_dir, exts, ignore_list)
    poll_interval = max(0.2, debounce_ms / 1000.0)

    try:
        while True:
            time.sleep(poll_interval)
            curr = _snapshot_tree(target_dir, exts, ignore_list)
            changed: str | None = None
            for fp, mtime in curr.items():
                if fp not in prev or prev[fp] != mtime:
                    changed = os.path.relpath(fp, target_dir)
                    break
            if changed is None:
                for fp in prev:
                    if fp not in curr:
                        changed = os.path.relpath(fp, target_dir)
                        break
            if changed is not None:
                prev = curr
                _run_task(app, exec_cmd, changed)
    except KeyboardInterrupt:
        print("\n")
        app.info("Watcher stopped safely.")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())

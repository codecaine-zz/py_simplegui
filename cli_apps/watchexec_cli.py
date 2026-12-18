#!/usr/bin/env python3
"""File-change command runner CLI (`watchexec`) ported from `bun_rad_studio/cli_apps/watchexec_cli.ts`."""

from __future__ import annotations

import shlex
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from py_simplegui.cli_engines import sys_tools_engine
from py_simplegui.simplecli import Ansi, SimpleCLI, Stdlib, Sys as ScliSys, colors


def main(argv: list[str] | None = None) -> int:
    app = SimpleCLI.newApp("watchexec", "2.0.0").setDescription(
        "Executes commands in response to file modifications. Usage: watchexec [options] [--] <command...>"
    )
    app.addFlagString("watch", "w", ".", 'Path(s) to watch (default: ".")')
    app.addFlagString("exts", "e", "", 'Comma-separated list of file extensions to watch (e.g. "py,ts,json")')
    app.addFlagString("ignore", "i", "", "Comma-separated list of path patterns to ignore")
    app.addFlagInt("debounce", "d", 100, "Debounce delay before triggering command (default: 100ms)")
    app.addFlagBool("clear", "c", False, "Clear screen before running command")
    app.addFlagBool("restart", "r", True, "Restart command if already running (default: true)")
    app.addFlagBool("no-restart", "", False, "Do not restart command if already running")
    app.addFlagBool("postpone", "p", False, "Wait for first change event before running command")
    app.addFlagString("filter", "f", "", "Comma-separated list of filter patterns")
    app.addFlagString("shell", "s", "", 'Run command using shell (e.g. "bash", "sh", "zsh")')
    app.addFlagBool("once", "", False, "Run command once and exit")

    if not app.parseCli(argv):
        return 0

    pos_args = app.getPositionalArgs()
    if not pos_args:
        app.printHelp()
        return 1

    watch_raw = app.getFlagString("watch")
    watch_paths = [p.strip() for p in watch_raw.split(",") if p.strip()] or ["."]
    debounce_ms = max(50, app.getFlagInt("debounce"))
    once = app.getFlagBool("once")
    shell_bin = app.getFlagString("shell").strip()

    cmd_str = shlex.join(pos_args)
    if shell_bin:
        cmd_str = f"{shlex.quote(shell_bin)} -c {shlex.quote(cmd_str)}"

    _ = (Ansi, colors, ScliSys, Stdlib)
    if app.getFlagBool("clear"):
        sys.stdout.write("\x1b[2J\x1b[H")
        sys.stdout.flush()

    return sys_tools_engine.run_watchexec(
        cmd_str,
        watch_paths,
        once=once,
        poll_sec=debounce_ms / 1000.0,
    )


if __name__ == "__main__":
    raise SystemExit(main())

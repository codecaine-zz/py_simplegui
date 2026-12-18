#!/usr/bin/env python3
"""Terminal Recording Assistant & VHS Tape Generator CLI."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

_REPO_ROOT = str(Path(__file__).resolve().parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from py_simplegui.simplecli import SimpleCLI  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    app = SimpleCLI.newApp("terminal-recorder", "1.0.0").setDescription(
        "Terminal Recording Assistant & VHS Tape Generator",
    )
    app.addFlagString(
        "cmd",
        "c",
        "python3 cli_apps/calc_cli.py 0xFF",
        "Command to record",
    )
    app.addFlagString("theme", "t", "TokyoNight", "VHS terminal theme")
    app.addFlagString("out", "o", "demo.gif", "Output GIF path")
    app.addFlagString("save", "s", "", "Save generated VHS tape script to file")
    app.addFlagBool("run", "r", False, "Execute vhs on the saved tape if installed")

    if not app.parseCli(argv):
        return 0

    app.banner("Terminal Recorder Studio", "v1.0.0 - VHS Script Generator")

    cmd = app.getFlagString("cmd")
    theme = app.getFlagString("theme")
    out = app.getFlagString("out")
    save_path = app.getFlagString("save")

    vhs_tape = (
        f"Output {out}\n"
        f"Set FontSize 16\n"
        f"Set Width 1200\n"
        f"Set Height 600\n"
        f'Set Theme "{theme}"\n'
        f'Type "{cmd}"\n'
        f"Enter\n"
        f"Sleep 3s"
    )

    app.panel("Generated VHS Tape Script", vhs_tape)

    vhs_bin = shutil.which("vhs")
    if save_path:
        dest = Path(save_path)
        dest.write_text(vhs_tape + "\n", encoding="utf-8")
        app.success(f"Saved VHS tape script to {dest}")
        if app.getFlagBool("run"):
            if not vhs_bin:
                app.warn("Optional 'vhs' binary not installed in PATH. Install charmbracelet/vhs to render GIFs.")
                return 0
            proc = subprocess.run([vhs_bin, str(dest)], capture_output=True, text=True, timeout=120)
            if proc.returncode != 0:
                app.error(proc.stderr.strip() or f"vhs exited with code {proc.returncode}")
                return 1
            app.success(f"Recorded output to {out}")
    elif app.getFlagBool("run"):
        if not vhs_bin:
            app.warn("Optional 'vhs' binary not installed in PATH; pass --save <tape.tape> once vhs is installed.")
        else:
            app.warn("Pass --save <tape.tape> alongside --run to execute vhs on the generated tape file.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

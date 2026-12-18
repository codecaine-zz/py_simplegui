#!/usr/bin/env python3
"""Fast recursive code & text search (Ripgrep style)."""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from py_simplegui.simplecli import SimpleCLI, Sys as ScliSys


def main(argv: list[str] | None = None) -> int:
    app = SimpleCLI.newApp("rg-cli", "1.0.0").setDescription(
        "Fast Recursive Code & Text Search (Ripgrep Style)"
    )
    app.addFlagString("query", "q", "", "Search query string")
    app.addFlagString("dir", "d", ".", "Directory root to search")

    if not app.parseCli(argv):
        return 0

    app.banner("Ripgrep Search Studio (rg-cli)", "v1.0.0")

    pos_args = app.getPositionalArgs()
    query = app.getFlagString("query") or (pos_args[0] if pos_args else "")
    dir_path = app.getFlagString("dir")

    if not query:
        app.warn("Please specify search query with -q <pattern>")
        return 0

    try:
        rx = re.compile(query, re.IGNORECASE)
    except re.error as exc:
        app.error(f"Invalid regex query: {exc}")
        return 1

    match_count = 0
    rg_bin = shutil.which("rg")
    used_rg = False

    if rg_bin and Path(dir_path).exists():
        try:
            proc = subprocess.run(
                [
                    rg_bin,
                    "--line-number",
                    "--ignore-case",
                    "--with-filename",
                    "--no-heading",
                    "--color=never",
                    "--",
                    query,
                    dir_path,
                ],
                capture_output=True,
                text=True,
                timeout=15,
            )
            if proc.returncode in (0, 1):
                used_rg = True
                for line in proc.stdout.splitlines():
                    parts = line.split(":", 2)
                    if len(parts) == 3:
                        fpath, lno, content = parts
                        match_count += 1
                        print(f"{app.magenta(fpath)}:{app.green(lno)}: {content.strip()}")
        except Exception:
            used_rg = False

    if not used_rg:
        files = ScliSys.findFiles(dir_path)
        for fpath in files:
            try:
                text = Path(fpath).read_text(encoding="utf-8")
            except Exception:
                continue
            for idx, line in enumerate(text.splitlines(), start=1):
                if rx.search(line):
                    match_count += 1
                    print(f"{app.magenta(fpath)}:{app.green(str(idx))}: {line.strip()}")

    app.success(f"Found {match_count} matching lines across workspace.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

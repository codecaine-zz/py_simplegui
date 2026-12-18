#!/usr/bin/env python3
"""UNIX-like file hierarchy search utility."""

from __future__ import annotations

import fnmatch
import os
import re
import sys
from pathlib import Path

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from py_simplegui.simplecli import SimpleCLI, Sys as ScliSys


def main(argv: list[str] | None = None) -> int:
    app = SimpleCLI.newApp("find-cli", "1.0.0").setDescription(
        "UNIX-like File Hierarchy Search Utility"
    )
    app.addFlagString("name", "n", "", "File name pattern")
    app.addFlagString("dir", "d", ".", "Directory root")

    if not app.parseCli(argv):
        return 0

    pos_args = app.getPositionalArgs()
    name = app.getFlagString("name") or (pos_args[0] if pos_args else "*")
    dir_path = app.getFlagString("dir")

    if name == "*":
        files = ScliSys.findFiles(dir_path, None)
    else:
        try:
            rx = re.compile(name)
            files = ScliSys.findFiles(dir_path, rx)
        except re.error:
            all_files = ScliSys.findFiles(dir_path, None)
            files = [
                f
                for f in all_files
                if fnmatch.fnmatch(os.path.basename(f), name) or fnmatch.fnmatch(f, name)
            ]

    app.banner("Find CLI File Inspector", f'Search in {dir_path} matching "{name}"')
    for fpath in files[:30]:
        print(app.cyan(fpath))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

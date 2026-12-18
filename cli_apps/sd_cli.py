#!/usr/bin/env python3
"""Intuitive find & replace CLI (`sd`) ported from `bun_rad_studio/cli_apps/sd_cli.ts`."""

from __future__ import annotations

import re
import shutil
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from py_simplegui.cli_engines import sys_tools_engine
from py_simplegui.simplecli import Ansi, SimpleCLI, Stdlib, Sys as ScliSys, colors


def _build_pattern(find_pattern: str, *, string_mode: bool, ignore_case: bool, whole_word: bool, flags_str: str) -> str:
    pat = re.escape(find_pattern) if string_mode else find_pattern
    if whole_word:
        pat = rf"\b{pat}\b"
    inline_flags = ""
    if ignore_case or "i" in flags_str.lower():
        inline_flags += "i"
    if "m" in flags_str.lower():
        inline_flags += "m"
    if "s" in flags_str.lower():
        inline_flags += "s"
    if inline_flags:
        pat = f"(?{inline_flags}){pat}"
    return pat


def main(argv: list[str] | None = None) -> int:
    app = SimpleCLI.newApp("sd", "2.0.0").setDescription(
        "An intuitive find & replace CLI (sed alternative). "
        "Usage: sd [options] <find> <replace> [files...] | sd -c [options] <find> [files...]"
    )
    app.addFlagBool("string-mode", "s", False, "Treat find pattern as literal string instead of regex")
    app.addFlagBool("fixed-strings", "F", False, "Treat find pattern as literal string instead of regex")
    app.addFlagString("flags", "f", "g", 'Regex flags (default: "g")')
    app.addFlagBool("word", "w", False, "Match whole words only")
    app.addFlagBool("preview", "p", False, "Preview replacement diffs without modifying files")
    app.addFlagBool("count", "c", False, "Count occurrences without modifying files")
    app.addFlagBool("ignore-case", "i", False, "Case-insensitive matching")
    app.addFlagString("backup", "b", "", 'Create backup file before writing (e.g. ".bak")')
    app.addFlagBool("quiet", "q", False, "Quiet mode; suppress line diffs")

    if not app.parseCli(argv):
        return 0

    pos_args = app.getPositionalArgs()
    count_only = app.getFlagBool("count")
    if (count_only and len(pos_args) < 1) or (not count_only and len(pos_args) < 2):
        app.printHelp()
        return 1

    if count_only:
        find_pattern = pos_args[0]
        replace_pattern = ""
        files = pos_args[1:]
    else:
        find_pattern = pos_args[0]
        replace_pattern = pos_args[1]
        files = pos_args[2:]

    string_mode = app.getFlagBool("string-mode") or app.getFlagBool("fixed-strings")
    flags_str = app.getFlagString("flags") or "g"
    whole_word = app.getFlagBool("word")
    preview = app.getFlagBool("preview")
    ignore_case = app.getFlagBool("ignore-case")
    backup_ext = app.getFlagString("backup")
    quiet = app.getFlagBool("quiet")

    _ = (Ansi, colors, ScliSys, Stdlib)

    effective_pattern = _build_pattern(
        find_pattern,
        string_mode=string_mode,
        ignore_case=ignore_case,
        whole_word=whole_word,
        flags_str=flags_str,
    )

    if not files or files == ["-"]:
        stdin_text = sys.stdin.read()
        rx = re.compile(effective_pattern)
        if count_only:
            print(f"Found {len(rx.findall(stdin_text))} match(es).")
        else:
            sys.stdout.write(rx.sub(replace_pattern, stdin_text))
        return 0

    if backup_ext and not count_only and not preview:
        for f in files:
            p = Path(f)
            if p.is_file():
                shutil.copy2(p, Path(f"{f}{backup_ext}"))

    output, _ = sys_tools_engine.run_sd(
        effective_pattern,
        replace_pattern,
        files,
        count_only=count_only,
        fixed_strings=False,
        preview=preview,
    )
    if not quiet or count_only:
        print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

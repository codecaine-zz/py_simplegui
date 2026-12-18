#!/usr/bin/env python3
"""Fast filesystem search & traversal CLI (`fd`) ported from `bun_rad_studio/cli_apps/fd_cli.ts`."""

from __future__ import annotations

import json
import re
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from py_simplegui.cli_engines import fd_engine
from py_simplegui.simplecli import Ansi, SimpleCLI, Stdlib, Sys as ScliSys, colors

_TYPE_MAP = {
    "f": "f",
    "file": "f",
    "d": "d",
    "dir": "d",
    "directory": "d",
    "l": "l",
    "symlink": "l",
}


def main(argv: list[str] | None = None) -> int:
    app = SimpleCLI.newApp("fd-cli", "2.0.0").setDescription(
        "Native Python Fast Filesystem Search & Directory Traversal Tool (fd-find replacement)"
    )

    # Pattern & Path matching flags
    app.addFlagBool("glob", "g", False, "Glob-based search rather than regular expression")
    app.addFlagBool("fixed-strings", "F", False, "Treat pattern as a literal fixed string rather than regex")
    app.addFlagBool("case-sensitive", "s", False, "Case-sensitive search (default: smart case)")
    app.addFlagBool("ignore-case", "i", False, "Case-insensitive search (default: smart case)")
    app.addFlagBool("full-path", "p", False, "Match pattern against full relative path rather than file name")

    # Filtering flags
    app.addFlagString("type", "t", "", "Filter by type: f (file), d (dir), l (symlink), x (executable), e (empty)")
    app.addFlagString("extension", "e", "", "Filter by file extension (e.g. py, ts, json, md)")
    app.addFlagBool("hidden", "H", False, "Search hidden files and directories")
    app.addFlagBool("no-ignore", "I", False, "Do not respect .(git)ignore files")
    app.addFlagString("exclude", "E", "", "Exclude patterns (comma-separated, e.g. node_modules,dist)")
    app.addFlagInt("max-depth", "d", 0, "Set maximum search depth")
    app.addFlagInt("min-depth", "", 0, "Set minimum search depth")
    app.addFlagBool("follow", "L", False, "Follow symbolic links")
    app.addFlagString("size", "S", "", "Filter by size: +10M (greater), -1k (less), 500k (exact)")
    app.addFlagString("changed-within", "", "", "Filter by modified within time (e.g. 10m, 2h, 1d, 1w)")
    app.addFlagString("changed-before", "", "", "Filter by modified before time (e.g. 10m, 2h, 1d, 1w)")

    # Action flags
    app.addFlagString("exec", "x", "", "Execute command for each search result ({} replaced by path)")
    app.addFlagString("exec-batch", "X", "", "Execute command once with all search results as arguments")
    app.addFlagBool("json", "", False, "Output results as JSON array")
    app.addFlagBool("print0", "0", False, "Separate results by null character for xargs -0")

    if not app.parseCli(argv):
        return 0

    pos_args = app.getPositionalArgs()
    pattern = pos_args[0] if pos_args else ""
    root_dir = pos_args[1] if len(pos_args) > 1 else "."

    is_glob = app.getFlagBool("glob")
    is_fixed = app.getFlagBool("fixed-strings")
    is_sensitive = app.getFlagBool("case-sensitive")
    is_insensitive = app.getFlagBool("ignore-case")
    full_path = app.getFlagBool("full-path")
    hidden = app.getFlagBool("hidden")
    no_ignore = app.getFlagBool("no-ignore")
    is_json = app.getFlagBool("json")
    is_print0 = app.getFlagBool("print0")

    type_str = app.getFlagString("type")
    ext_str = app.getFlagString("extension")
    exclude_str = app.getFlagString("exclude")
    max_depth = app.getFlagInt("max-depth")
    min_depth = app.getFlagInt("min-depth")
    size_str = app.getFlagString("size")
    within_str = app.getFlagString("changed-within")
    before_str = app.getFlagString("changed-before")
    exec_cmd = app.getFlagString("exec")
    exec_batch_cmd = app.getFlagString("exec-batch")

    if is_fixed and pattern:
        effective_pattern = re.escape(pattern)
        glob_mode = False
    else:
        effective_pattern = pattern
        glob_mode = is_glob

    if is_sensitive:
        case_sensitive = True
    elif is_insensitive:
        case_sensitive = False
    else:
        case_sensitive = any(ch.isupper() for ch in pattern)

    types: list[str] = []
    if type_str:
        for tok in re.split(r"[,;\s]+", type_str.strip()):
            mapped = _TYPE_MAP.get(tok.lower())
            if mapped:
                types.append(mapped)

    extensions = [e for e in re.split(r"[,;\s]+", ext_str.strip()) if e] if ext_str else []
    excludes = [e for e in re.split(r"[,;\s]+", exclude_str.strip()) if e] if exclude_str else []

    options: dict[str, Any] = {
        "pattern": effective_pattern,
        "path": root_dir,
        "hidden": hidden,
        "no_ignore": no_ignore,
        "case_sensitive": case_sensitive,
        "glob": glob_mode,
        "full_path": full_path,
        "max_depth": max_depth if max_depth > 0 else None,
        "min_depth": min_depth if min_depth > 0 else None,
        "types": types,
        "extensions": extensions,
        "excludes": excludes,
        "size_filter": size_str or None,
        "changed_within_ms": fd_engine.parse_duration_ms(within_str) if within_str else None,
        "changed_before_ms": fd_engine.parse_duration_ms(before_str) if before_str else None,
    }

    if exec_cmd:
        options["exec_cmd"] = exec_cmd
        res = fd_engine.run_fd_command(options)
        for ex in res.get("executed", []):
            if ex.get("output"):
                print(ex["output"])
        return 0

    res = fd_engine.execute_fd_search(options)
    items = res.get("items", [])

    if is_json:
        print(json.dumps(items, indent=2))
        return 0

    if is_print0:
        if items:
            sys.stdout.write("\0".join(it["relPath"] for it in items) + "\0")
            sys.stdout.flush()
        return 0

    if exec_batch_cmd:
        try:
            base_argv = shlex.split(exec_batch_cmd)
        except ValueError as exc:
            app.error(f"Invalid --exec-batch command syntax: {exc}")
            return 1
        if not base_argv:
            return 1
        abs_paths = [it["absPath"] for it in items]
        if "{}" in base_argv:
            argv_run: list[str] = []
            for tok in base_argv:
                if tok == "{}":
                    argv_run.extend(abs_paths)
                else:
                    argv_run.append(tok)
        else:
            argv_run = [*base_argv, *abs_paths]
        proc = subprocess.run(argv_run, text=True, timeout=60)
        return int(proc.returncode)

    total_bytes = sum(int(it.get("size", 0)) for it in items)
    _ = (Ansi, colors, ScliSys, Stdlib)
    app.banner(
        "Native Python File Finder (fd-cli)",
        f"Found {len(items)} matching items ({fd_engine.format_human_size(total_bytes)})",
    )

    if not items:
        app.warn(f"No files or directories matching '{pattern}' in {root_dir}")
        return 0

    rows: list[list[str]] = []
    for m in items[:50]:
        kind = m.get("type", "f")
        icon = "📁" if kind == "d" else ("🔗" if kind == "l" else "📄")
        rows.append([f"{icon} {m['name']}", kind, m.get("sizeHuman", ""), m.get("relPath", "")])

    app.table(["Name", "Type", "Size", "Relative Path"], rows)
    if len(items) > 50:
        app.println(app.dim(f"  ... and {len(items) - 50} more items (use --json for complete list)"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

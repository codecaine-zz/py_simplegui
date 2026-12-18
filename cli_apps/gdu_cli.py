#!/usr/bin/env python3
"""Disk usage analyzer CLI (`gdu`) ported from `bun_rad_studio/cli_apps/gdu_cli.ts`."""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from py_simplegui.cli_engines import fd_engine, sys_tools_engine
from py_simplegui.simplecli import Ansi, SimpleCLI, Stdlib, Sys as ScliSys, colors


def _format_size(num_bytes: int, si: bool = False) -> str:
    base = 1000.0 if si else 1024.0
    units = ("B", "kB", "MB", "GB", "TB") if si else ("B", "KiB", "MiB", "GiB", "TiB")
    val = float(num_bytes)
    for unit in units:
        if abs(val) < base or unit == units[-1]:
            return f"{int(val)} {unit}" if unit == "B" else f"{val:.1f} {unit}"
        val /= base
    return f"{num_bytes} B"


def _scan_entries(
    root: Path,
    *,
    no_hidden: bool = False,
    ignore_dirs: set[str] | None = None,
    max_depth: int | None = None,
) -> tuple[int, list[dict[str, Any]]]:
    ignores = ignore_dirs or set()
    entries: list[dict[str, Any]] = []
    total = 0

    for item in root.iterdir():
        if no_hidden and item.name.startswith("."):
            continue
        if item.name in ignores:
            continue
        count = 1
        if item.is_symlink():
            sz = 0
        elif item.is_file():
            try:
                sz = item.stat().st_size
            except OSError:
                sz = 0
        else:
            sz = 0
            count = 0
            for r, dirs, fns in os.walk(item):
                rel_depth = Path(r).relative_to(item).parts
                if max_depth is not None and len(rel_depth) >= max_depth:
                    dirs[:] = []
                if no_hidden:
                    dirs[:] = [d for d in dirs if not d.startswith(".")]
                dirs[:] = [d for d in dirs if d not in ignores]
                count += len(dirs) + len(fns)
                for fn in fns:
                    if no_hidden and fn.startswith("."):
                        continue
                    try:
                        sz += os.lstat(os.path.join(r, fn)).st_size
                    except OSError:
                        pass
        total += sz
        entries.append(
            {
                "name": item.name + ("/" if item.is_dir() else ""),
                "isDir": item.is_dir(),
                "size": sz,
                "count": count,
            }
        )
    return total, entries


def main(argv: list[str] | None = None) -> int:
    app = SimpleCLI.newApp("gdu", "2.0.0").setDescription(
        "Pretty fast disk usage analyzer written in Python. Usage: gdu [directory_to_scan] [flags]"
    )
    app.addFlagBool("non-interactive", "n", False, "Do not run in interactive mode (print report)")
    app.addFlagBool("show-item-count", "C", False, "Show number of items in directory")
    app.addFlagBool("show-relative-size", "B", False, "Show relative size bar [##########]")
    app.addFlagBool("show-disks", "d", False, "Show all mounted disks")
    app.addFlagBool("summarize", "s", False, "Show only a total")
    app.addFlagBool("no-hidden", "H", False, "Ignore hidden directories (beginning with dot)")
    app.addFlagBool("no-cross", "x", False, "Do not cross filesystem boundaries")
    app.addFlagInt("top", "t", 0, "Show only top X largest files/dirs")
    app.addFlagBool("si", "", False, "Show sizes with decimal SI prefixes (kB, MB, GB)")
    app.addFlagString("ignore-dirs", "i", "", "Paths to ignore (comma-separated)")
    app.addFlagInt("max-depth", "L", 0, "Maximum recursion depth")
    app.addFlagString("sort", "S", "size", "Sort items by size, name, or count")
    app.addFlagBool("json", "j", False, "Output directory tree and usage as JSON")
    app.addFlagString("min-size", "m", "", "Filter out items smaller than size (e.g. 1M, 500k)")

    if not app.parseCli(argv):
        return 0

    pos_args = app.getPositionalArgs()
    target_dir = pos_args[0] if pos_args else "."

    non_interactive = app.getFlagBool("non-interactive")
    show_item_count = app.getFlagBool("show-item-count")
    show_relative = app.getFlagBool("show-relative-size")
    show_disks = app.getFlagBool("show-disks")
    summarize = app.getFlagBool("summarize")
    no_hidden = app.getFlagBool("no-hidden")
    top_n = app.getFlagInt("top")
    si = app.getFlagBool("si")
    ignore_raw = app.getFlagString("ignore-dirs")
    max_depth = app.getFlagInt("max-depth")
    sort_by = app.getFlagString("sort").lower() or "size"
    as_json = app.getFlagBool("json")
    min_size_raw = app.getFlagString("min-size")

    if show_disks:
        usage = shutil.disk_usage(os.path.abspath(os.path.expanduser(target_dir)))
        disks = ScliSys.diskStats(os.path.abspath(os.path.expanduser(target_dir)))
        if as_json:
            print(json.dumps({"disks": dict(disks), "targetUsage": {"total": usage.total, "used": usage.used, "free": usage.free}}, indent=2))
            return 0
        out, code = ScliSys.exec("df -h")
        if code == 0 and out:
            print(out)
        else:
            app.table(
                ["Target", "Total", "Used", "Free"],
                [[target_dir, _format_size(usage.total, si), _format_size(usage.used, si), _format_size(usage.free, si)]],
            )
        return 0

    # Fast path using sys_tools_engine.run_gdu when default options apply
    if (
        not as_json
        and not no_hidden
        and not ignore_raw
        and not min_size_raw
        and not show_item_count
        and not show_relative
        and not si
        and top_n <= 0
        and max_depth <= 0
        and sort_by == "size"
    ):
        print(sys_tools_engine.run_gdu(target_dir, summarize=summarize, non_interactive=non_interactive or True))
        return 0

    root = Path(target_dir).expanduser().resolve()
    if not root.exists():
        app.error(f"Path not found: {target_dir}")
        return 1

    if root.is_file():
        sz = root.stat().st_size
        if as_json:
            print(json.dumps({"path": str(root), "totalBytes": sz, "entries": []}, indent=2))
        else:
            print(f"{_format_size(sz, si):>10}  {root.name}")
        return 0

    ignore_dirs = {p.strip() for p in ignore_raw.split(",") if p.strip()}
    total, entries = _scan_entries(
        root,
        no_hidden=no_hidden,
        ignore_dirs=ignore_dirs,
        max_depth=max_depth if max_depth > 0 else None,
    )

    if min_size_raw:
        parsed = fd_engine.parse_size_filter(min_size_raw)
        if parsed:
            _, min_bytes = parsed
            entries = [e for e in entries if e["size"] >= min_bytes]

    if sort_by == "name":
        entries.sort(key=lambda e: e["name"].lower())
    elif sort_by == "count":
        entries.sort(key=lambda e: -e["count"])
    else:
        entries.sort(key=lambda e: -e["size"])

    if top_n > 0:
        entries = entries[:top_n]

    if as_json:
        print(json.dumps({"path": str(root), "totalBytes": total, "entries": entries}, indent=2))
        return 0

    if summarize:
        print(f"{_format_size(total, si):>10}  {root.name}")
        return 0

    _ = (Ansi, colors, Stdlib)
    print(f"Disk Usage: {root} (Total: {_format_size(total, si)})")
    max_entry = max((e["size"] for e in entries), default=1) or 1
    for entry in entries[:50]:
        parts = [f"  {_format_size(entry['size'], si):>10}"]
        if show_relative:
            bars = max(1, round((entry["size"] / max_entry) * 10)) if entry["size"] > 0 else 0
            parts.append(f"[{'#' * bars:<10}]")
        if show_item_count:
            parts.append(f"({entry['count']} items)")
        parts.append(entry["name"])
        print("  ".join(parts))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Safe delete graveyard CLI (`rip`) ported from `bun_rad_studio/cli_apps/rip_cli.ts`."""

from __future__ import annotations

import datetime
import json
import os
import sys
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from py_simplegui.cli_engines import rip_engine
from py_simplegui.simplecli import Ansi, SimpleCLI, Stdlib, Sys as ScliSys, colors


def _fmt_ts(ms: int | float | None) -> str:
    if not ms:
        return "-"
    dt = datetime.datetime.fromtimestamp(float(ms) / 1000.0)
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def main(argv: list[str] | None = None) -> int:
    app = SimpleCLI.newApp("rip", "2.1.0").setDescription(
        "A safe and ergonomic alternative to rm (Native Python Edition)"
    )
    app.addFlagString("graveyard", "", "", "Directory where deleted files rest")
    app.addFlagBool("decompose", "d", False, "Permanently deletes the graveyard or specified items")
    app.addFlagBool("seance", "s", False, "Prints files that were deleted in the current directory")
    app.addFlagBool("unbury", "u", False, "Restore the specified files or the last file if none are specified")
    app.addFlagBool("inspect", "i", False, "Print some info about FILES before burying")
    app.addFlagBool("force", "f", False, "Non-interactive mode (skip safety confirmation)")
    app.addFlagBool("all", "a", False, "Operate across all directories for seance or decompose")
    app.addFlagString("older-than", "", "", "For decompose: filter by age (e.g. 10m, 2h, 7d, 30d)")
    app.addFlagBool("json", "", False, "Output results as JSON")

    if not app.parseCli(argv):
        return 0

    pos_args = app.getPositionalArgs()
    custom_graveyard = app.getFlagString("graveyard") or None
    graveyard_dir = rip_engine.get_graveyard_dir(custom_graveyard)

    is_decompose = app.getFlagBool("decompose")
    is_seance = app.getFlagBool("seance")
    is_unbury = app.getFlagBool("unbury")
    is_inspect = app.getFlagBool("inspect")
    is_force = app.getFlagBool("force")
    is_all = app.getFlagBool("all")
    older_than_str = app.getFlagString("older-than")
    is_json = app.getFlagBool("json")

    cwd = os.getcwd()
    first_arg = pos_args[0].lower() if pos_args else ""
    _ = (Ansi, colors, ScliSys, Stdlib)

    # 1. completions
    if first_arg == "completions":
        shell = pos_args[1].lower() if len(pos_args) > 1 else "zsh"
        print(rip_engine.generate_completions(shell))
        return 0

    # 2. graveyard
    if first_arg == "graveyard":
        if is_json:
            print(json.dumps({"graveyard": graveyard_dir}, indent=2))
        else:
            print(graveyard_dir)
        return 0

    # 3. stats
    if first_arg == "stats":
        stats = rip_engine.get_graveyard_stats(graveyard=custom_graveyard)
        if is_json:
            print(json.dumps(stats, indent=2))
        else:
            app.banner("Graveyard Statistics", f"Location: {stats['graveyardDir']}")
            app.table(
                ["Metric", "Value"],
                [
                    ["Total Buried Items", str(stats["itemCount"])],
                    ["Total Graveyard Size", stats["totalHuman"]],
                ],
            )
        return 0

    # 4. seance
    if is_seance or first_arg == "seance":
        data = rip_engine.seance_graveyard(graveyard=custom_graveyard)
        all_items: list[dict[str, Any]] = list(data.get("items", []))
        if is_all:
            items = all_items
        else:
            cwd_prefix = cwd.rstrip(os.sep) + os.sep
            items = [
                it
                for it in all_items
                if str(it.get("originalPath", "")).startswith(cwd_prefix)
                or os.path.dirname(str(it.get("originalPath", ""))) == cwd
            ]

        if is_json:
            print(json.dumps(items, indent=2))
            return 0

        scope_label = "All Buried Files Across System" if is_all else f"Files Buried from Current Directory ({cwd})"
        app.banner("Séance: Graveyard Echoes", f"{scope_label} | Total: {len(items)} items")
        if not items:
            app.info(
                "The graveyard is peacefully empty."
                if is_all
                else "No files buried from this directory. (Use -a to view all)"
            )
            return 0

        rows: list[list[str]] = []
        for idx, it in enumerate(items, start=1):
            rows.append(
                [
                    str(idx),
                    it.get("name", ""),
                    it.get("sizeHuman", ""),
                    _fmt_ts(it.get("buriedAt")),
                    it.get("originalPath", ""),
                ]
            )
        app.table(["#", "Name", "Size", "Buried At", "Original Path"], rows)
        return 0

    # 5. unbury
    if is_unbury or first_arg == "unbury":
        targets = (pos_args[1:] if first_arg == "unbury" else pos_args)
        targets = [a for a in targets if not a.startswith("-")]
        res = rip_engine.unbury_targets(targets or None, graveyard=custom_graveyard, last=not targets)
        if is_json:
            print(json.dumps(res, indent=2))
            return 1 if res.get("errors") else 0
        restored = res.get("restored", [])
        if restored:
            app.banner("Unburied Successfully", f"Restored {len(restored)} item(s) from graveyard")
            for item in restored:
                app.success(f"↺ Restored '{item['name']}' -> {item['originalPath']} ({item['sizeHuman']})")
        for err in res.get("errors", []):
            app.error(f"Failed to unbury: {err}")
        return 1 if res.get("errors") else 0

    # 6. decompose
    if is_decompose or first_arg == "decompose":
        targets = (pos_args[1:] if first_arg == "decompose" else pos_args)
        targets = [a for a in targets if not a.startswith("-")]
        older_than_ms = rip_engine.parse_duration_ms(older_than_str) if older_than_str else None
        if not targets and not is_force:
            if not sys.stdin.isatty() or not sys.stdout.isatty():
                app.error(
                    "Refusing to permanently decompose the entire graveyard without --force (-f) or explicit target names."
                )
                return 1
            if not app.confirm(f"Permanently delete buried items from {graveyard_dir}?", False):
                app.info("Decompose cancelled.")
                return 1
        res = rip_engine.decompose_graveyard(
            graveyard=custom_graveyard,
            older_than_ms=older_than_ms,
            all_items=is_all or not targets,
        )
        if is_json:
            print(json.dumps(res, indent=2))
            return 0
        freed = sum(int(it.get("sizeBytes", 0)) for it in res.get("decomposed", []))
        app.banner(
            "Graveyard Decomposed",
            f"Permanently deleted {res.get('count', 0)} item(s) ({rip_engine.format_human_size(freed)} freed)",
        )
        return 0

    raw_targets = (pos_args[1:] if first_arg == "inspect" else pos_args)
    raw_targets = [a for a in raw_targets if not a.startswith("-")]

    # 7. inspect
    if is_inspect or first_arg == "inspect":
        if not raw_targets:
            app.error("No files or directories specified to inspect.")
            return 1
        insp = rip_engine.inspect_targets(raw_targets, graveyard=custom_graveyard)
        if is_json:
            print(json.dumps(insp, indent=2))
            return 0
        app.banner("Pre-Deletion Inspection", f"Targets: {len(insp['items'])} | Total Size: {insp['totalHuman']}")
        rows = []
        has_protected = False
        for it in insp["items"]:
            kind = "dir" if it.get("isDir") else ("file" if it.get("exists") else "missing")
            if it.get("protected"):
                has_protected = True
                status = "PROTECTED"
            elif not it.get("exists"):
                status = "Missing"
            else:
                status = "Safe"
            rows.append([it["name"], kind, it["sizeHuman"], str(it["itemCount"]), status])
        app.table(["Target", "Type", "Size", "Items", "Status"], rows)
        if has_protected:
            app.error("One or more targets are protected system directories and CANNOT be buried.")
            return 1
        if first_arg == "inspect" or not is_force:
            return 0

    # 8. default bury mode
    if not raw_targets:
        app.printHelp()
        return 0

    res = rip_engine.bury_targets(raw_targets, graveyard=custom_graveyard)
    if is_json:
        print(json.dumps(res, indent=2))
        return 1 if res.get("errors") else 0
    for item in res.get("buried", []):
        app.println(f"🪦 Buried '{item['name']}' ({item['sizeHuman']}) into graveyard.")
    if res.get("buried"):
        app.println(app.dim("   Undo anytime with: rip -u"))
    for err in res.get("errors", []):
        app.error(err)
    return 1 if res.get("errors") else 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Launcher Studio Pro CLI - Unified Application Auto-Detection & Launching."""

from __future__ import annotations

import dataclasses
import json
import sys
from pathlib import Path

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from py_simplegui.cli_engines.launcher_engine import (
    DetectedApp,
    launch_application,
    scan_all_applications,
    toggle_favorite,
)
from py_simplegui.simplecli import SimpleCLI

_SOURCE_LABELS = {
    "rad_studio": "RAD Studio",
    "cli_tool": "CLI Utility",
    "rad_demo": "Demo",
}

_SOURCE_ICONS = {
    "rad_studio": "🖥️",
    "cli_tool": "⚡",
    "rad_demo": "🎨",
}


def _find_match(apps: list[DetectedApp], query: str) -> DetectedApp | None:
    q = query.lower()
    for a in apps:
        if a.id.lower() == q or q in a.name.lower() or Path(a.path).stem.lower() == q:
            return a
    return None


def main(argv: list[str] | None = None) -> int:
    app = SimpleCLI.newApp("launcher-cli", "1.0.0").setDescription(
        "Auto-detect, catalog, search, and launch applications and CLI utilities in this project"
    )
    app.addFlagBool("list", "l", False, "List all auto-detected project applications")
    app.addFlagString("search", "s", "", "Search applications by name, category, or keyword")
    app.addFlagString("source", "S", "", "Filter by source (rad_studio, cli_tool, rad_demo)")
    app.addFlagBool("running", "r", False, "Show only currently active/running applications")
    app.addFlagBool("favorites", "f", False, "Show only pinned favorite applications")
    app.addFlagString("fav-toggle", "F", "", "Toggle pinned favorite status for an application ID")
    app.addFlagString("launch", "x", "", "Launch application by ID or partial name")
    app.addFlagBool("json", "j", False, "Output results in JSON format")

    if not app.parseCli(argv):
        return 0

    is_json = app.getFlagBool("json")
    search = app.getFlagString("search").lower()
    source = app.getFlagString("source").lower()
    running_only = app.getFlagBool("running")
    favorites_only = app.getFlagBool("favorites")
    fav_toggle = app.getFlagString("fav-toggle")
    launch_target = app.getFlagString("launch")

    scan_res = scan_all_applications()
    apps: list[DetectedApp] = list(scan_res.get("apps", []))
    kpis = {
        "total": len(apps),
        "radStudios": sum(1 for a in apps if a.source == "rad_studio"),
        "cliTools": sum(1 for a in apps if a.source == "cli_tool"),
        "demos": sum(1 for a in apps if a.source == "rad_demo"),
        "favorites": sum(1 for a in apps if a.favorite),
        "running": 0,
    }

    if fav_toggle:
        matched = _find_match(apps, fav_toggle)
        if not matched:
            print(f"❌ Error: Application '{fav_toggle}' not found.", file=sys.stderr)
            return 1
        is_fav = toggle_favorite(matched.id)
        print(
            f"⭐ Favorited: {matched.name}"
            if is_fav
            else f"☆ Removed Favorite: {matched.name}"
        )
        return 0

    if launch_target:
        matched = _find_match(apps, launch_target)
        if not matched:
            if is_json:
                print(
                    json.dumps(
                        {"ok": False, "error": f"Application not found: {launch_target}"},
                        indent=2,
                    )
                )
            else:
                print(
                    f"❌ Error: Application '{launch_target}' not found in auto-detected catalog.",
                    file=sys.stderr,
                )
            return 1

        src_label = _SOURCE_LABELS.get(matched.source, matched.source)
        if not is_json:
            print(f"🚀 Launching {matched.name} ({src_label})...")

        res = launch_application(matched)
        if is_json:
            print(json.dumps(res, indent=2))
            return 0 if res.get("ok") else 1
        if res.get("ok"):
            print(f"✅ Launched {matched.name} (PID #{res.get('pid')})")
            return 0
        print(f"❌ Launch failed: {res.get('error')}", file=sys.stderr)
        return 1

    filtered = apps
    if favorites_only:
        filtered = [a for a in filtered if a.favorite]
    if source:
        filtered = [a for a in filtered if source in a.source.lower()]
    if running_only:
        filtered = []
    if search:
        filtered = [
            a
            for a in filtered
            if search in a.name.lower()
            or search in a.category.lower()
            or search in a.description.lower()
            or search in a.id.lower()
        ]

    if is_json:
        print(
            json.dumps(
                {
                    "kpis": kpis,
                    "count": len(filtered),
                    "apps": [dataclasses.asdict(a) for a in filtered],
                },
                indent=2,
            )
        )
        return 0

    app.banner("Launcher Studio Pro CLI", "v1.0.0 - Unified Application Auto-Detector")

    print("📊 Catalog Summary:")
    print(f"   • Total Detected: {kpis['total']} tools")
    print(f"   • RAD Studios:    {kpis['radStudios']}")
    print(f"   • CLI Utilities:  {kpis['cliTools']}")
    print(f"   • Showcase Demos: {kpis['demos']}")
    print(f"   • ⭐ Favorites:   {kpis['favorites']}")
    print(f"   • Running Now:    {kpis['running']}")
    print("")
    print(f"Found {len(filtered)} applications matching criteria:\n")

    print(
        " FAV | ICON | NAME                           | SOURCE       | CATEGORY             | STATUS             | COMMAND"
    )
    print(
        "-----+------+--------------------------------+--------------+----------------------+--------------------+-----------------------------------"
    )
    for a in filtered:
        c_fav = ("⭐" if a.favorite else " ").ljust(3)
        c_icon = _SOURCE_ICONS.get(a.source, "⚡").ljust(4)
        c_name = a.name[:30].ljust(30)
        c_src = _SOURCE_LABELS.get(a.source, a.source)[:12].ljust(12)
        c_cat = a.category[:20].ljust(20)
        c_status = "⚪ Inactive".ljust(18)
        c_cmd = f"python3 {Path(a.path).name}"[:34]
        print(f" {c_fav} | {c_icon} | {c_name} | {c_src} | {c_cat} | {c_status} | {c_cmd}")

    print("\n💡 Launch any app directly using:")
    print("   python3 cli_apps/launcher_cli.py --launch <id_or_name>")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

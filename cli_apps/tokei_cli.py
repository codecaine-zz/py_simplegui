#!/usr/bin/env python3
"""Lines-of-code counter CLI (`tokei`) ported from `bun_rad_studio/cli_apps/tokei_cli.ts`."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from py_simplegui.cli_engines import sys_tools_engine
from py_simplegui.simplecli import Ansi, SimpleCLI, Stdlib, Sys as ScliSys, colors

_SORT_KEY_MAP = {
    "files": "files",
    "lines": "lines",
    "blank": "blanks",
    "blanks": "blanks",
    "comment": "comments",
    "comments": "comments",
    "code": "code",
}


def _render_table(stats: dict[str, dict[str, int]], sort_key: str, *, markdown: bool = False) -> str:
    items = sorted(stats.items(), key=lambda kv: -kv[1].get(sort_key, 0))
    totals = {"files": 0, "lines": 0, "code": 0, "comments": 0, "blanks": 0}
    for _, d in items:
        for k in totals:
            totals[k] += d[k]

    if markdown:
        rows = [
            "| Language | Files | Lines | Code | Comments | Blanks |",
            "| --- | ---: | ---: | ---: | ---: | ---: |",
        ]
        for lang, d in items:
            rows.append(
                f"| {lang} | {d['files']} | {d['lines']} | {d['code']} | {d['comments']} | {d['blanks']} |"
            )
        rows.append(
            f"| **Total** | **{totals['files']}** | **{totals['lines']}** | **{totals['code']}** | **{totals['comments']}** | **{totals['blanks']}** |"
        )
        return "\n".join(rows)

    hdr = f"{'Language':<18} {'Files':>6} {'Lines':>8} {'Code':>8} {'Comments':>8} {'Blanks':>8}"
    sep = "=" * len(hdr)
    rows = [sep, hdr, sep]
    for lang, d in items:
        rows.append(f"{lang:<18} {d['files']:>6} {d['lines']:>8} {d['code']:>8} {d['comments']:>8} {d['blanks']:>8}")
    rows.append(sep)
    rows.append(
        f"{'Total':<18} {totals['files']:>6} {totals['lines']:>8} {totals['code']:>8} {totals['comments']:>8} {totals['blanks']:>8}"
    )
    rows.append(sep)
    return "\n".join(rows)


def main(argv: list[str] | None = None) -> int:
    app = SimpleCLI.newApp("tokei", "2.0.0").setDescription(
        "Count lines of code fast. Usage: tokei [options] [paths...]"
    )
    app.addFlagString("sort", "s", "code", 'Sort table by: files, lines, blank, comment, code (default: "code")')
    app.addFlagBool("files", "", False, "Show individual file breakdowns")
    app.addFlagBool("hidden", "H", False, "Count hidden files")
    app.addFlagBool("json", "j", False, "Output stats in JSON format")
    app.addFlagBool("markdown", "m", False, "Output stats as a Markdown table")
    app.addFlagString("exclude", "e", "", "Exclude file patterns (comma-separated)")

    if not app.parseCli(argv):
        return 0

    pos_args = app.getPositionalArgs()
    paths = pos_args if pos_args else ["."]
    sort_col = app.getFlagString("sort").lower().strip() or "code"
    sort_key = _SORT_KEY_MAP.get(sort_col, "code")
    as_json = app.getFlagBool("json")
    as_md = app.getFlagBool("markdown")

    _ = (Ansi, colors, ScliSys, Stdlib)

    rendered, stats = sys_tools_engine.run_tokei(paths, output_json=as_json)
    if as_json:
        print(rendered)
        return 0

    if as_md or sort_key != "code":
        print(_render_table(stats, sort_key, markdown=as_md))
    else:
        print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

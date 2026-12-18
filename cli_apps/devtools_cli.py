#!/usr/bin/env python3
"""DevTools Studio Pro CLI -- 5-in-1 Native Developer Utility Suite."""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path
from typing import Any

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from py_simplegui.cli_engines.fd_engine import (
    native_fd,
    native_rip,
    native_ripgrep,
    native_sd,
)
from py_simplegui.cli_engines.jq_engine import evaluate_json_query
from py_simplegui.simplecli import AlertKind, Ansi, SimpleCLI, Stdlib, Sys as ScliSys, TaskStatus


def _build_app() -> SimpleCLI:
    app = SimpleCLI.newApp("devtools-cli", "1.0.0").setDescription(
        "6-in-1 Native Developer Suite: Code Search (rg), File Finder (fd), Find & Replace (sd), Trash (rip), and JSON (jq)"
    )
    app.addFlagString("tool", "t", "rg", "Tool to execute: rg (search), fd (find), sd (replace), rip (safe trash), jq (json)")
    app.addFlagString("pattern", "p", "", "Search pattern, file glob, regex, or replacement match")
    app.addFlagString("replace", "r", "", "Replacement string (for sd tool)")
    app.addFlagString("target", "d", "./", "Target directory or file path")
    app.addFlagBool("case-sensitive", "s", False, "Case-sensitive matching")
    app.addFlagBool("json", "j", False, "Output results in JSON format")
    return app


def main(argv: list[str] | None = None) -> int:
    app = _build_app()
    if not app.parseCli(argv):
        return 0

    tool = app.getFlagString("tool").lower()
    pos = app.getPositionalArgs()
    pattern = app.getFlagString("pattern") or (pos[0] if pos else "")
    replace_str = app.getFlagString("replace")
    target = app.getFlagString("target") or "./"
    case_sensitive = app.getFlagBool("case-sensitive")
    is_json = app.getFlagBool("json")

    app.banner("DevTools Studio Pro CLI", f"v1.0.0 - Native Tool Engine [{tool.upper()}]")

    start = time.perf_counter()
    output = ""
    success = False

    if tool in ("rg", "grep", "search"):
        if not pattern:
            app.error("rg requires --pattern <string>")
            return 1
        app.info(f"Searching for /{pattern}/ in {target}...")
        matches = native_ripgrep(pattern, target, ignore_case=not case_sensitive)
        if is_json:
            output = json.dumps(matches, indent=2)
        else:
            output = "\n".join(f"{m['file']}:{m['line']}: {m['text']}" for m in matches)
        success = True

    elif tool in ("fd", "find"):
        app.info(f'Finding files matching "{pattern or "*"}" in {target}...')
        paths = native_fd(pattern, target)
        if is_json:
            output = json.dumps(paths, indent=2)
        else:
            output = "\n".join(paths)
        success = True

    elif tool in ("sd", "replace"):
        if not pattern:
            app.error("sd requires --pattern <search_regex> and --replace <replacement>")
            return 1
        app.info(f'Replacing /{pattern}/ with "{replace_str}" in {target}...')
        res = native_sd(pattern, replace_str, target, dry_run=False)
        output = json.dumps(res, indent=2)
        success = True

    elif tool in ("rip", "trash"):
        if not target or target == "./":
            app.error("rip requires a specific target file path via --target <file>")
            return 1
        app.info(f'Moving "{target}" to graveyard...')
        res = native_rip([target])
        errors = res.get("errors") or []
        if errors:
            output = "; ".join(str(e) for e in errors)
            success = False
        else:
            output = json.dumps(res, indent=2)
            success = True

    elif tool in ("jq", "json"):
        resolved_target = os.path.abspath(target)
        has_file = os.path.isfile(resolved_target)
        try:
            raw_json = Path(resolved_target).read_text(encoding="utf-8") if has_file else (pattern or "{}")
            parsed_data: Any = json.loads(raw_json)
            query = pattern if (pattern and has_file) else "."
            q_res = evaluate_json_query(parsed_data, query)
            output = q_res if isinstance(q_res, str) and not is_json else json.dumps(q_res, indent=2)
            success = True
        except Exception as err:
            output = str(err)
            success = False

    else:
        app.error(f'Unknown tool "{tool}". Supported tools: rg, fd, sd, rip, jq')
        return 1

    elapsed = f"{(time.perf_counter() - start) * 1000.0:.2f}"
    if success:
        app.success(f"Engine [{tool.upper()}] finished in {elapsed}ms")
        print(output)
        return 0
    app.error(f"Engine [{tool.upper()}] failed: {output}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

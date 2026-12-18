#!/usr/bin/env python3
"""Regex Studio Pro CLI -- Regular Expression Tester & Code Generator."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from py_simplegui.simplecli import AlertKind, Ansi, SimpleCLI, Stdlib, Sys as ScliSys, TaskStatus


def _build_app() -> SimpleCLI:
    app = SimpleCLI.newApp("regex-cli", "1.0.0").setDescription(
        "Regular Expression Pattern Tester, Substitution Engine & Code Generator"
    )
    app.addFlagString(
        "pattern",
        "p",
        r"([a-zA-Z0-9._%+-]+)@([a-zA-Z0-9.-]+\.[a-zA-Z]{2,})",
        "RegEx pattern",
    )
    app.addFlagString("flags", "F", "g", "RegEx flags (g, i, m, s, u)")
    app.addFlagString(
        "text",
        "t",
        "Contact support@company.com or security@dev.internal.net for access.",
        "Input text to match",
    )
    app.addFlagString("replace", "r", "", "Replacement template (supports $1, $2, etc.)")
    app.addFlagBool("code-ts", "c", False, "Generate production-ready TypeScript code snippet")
    app.addFlagBool("json", "j", False, "Output matches in structured JSON format")
    return app


def _compile_regex(pat: str, flags_str: str) -> tuple[re.Pattern[str], bool]:
    re_flags = 0
    is_global = "g" in flags_str
    if "i" in flags_str:
        re_flags |= re.IGNORECASE
    if "m" in flags_str:
        re_flags |= re.MULTILINE
    if "s" in flags_str:
        re_flags |= re.DOTALL
    return re.compile(pat, re_flags), is_global


def main(argv: list[str] | None = None) -> int:
    app = _build_app()
    if not app.parseCli(argv):
        return 0

    pat = app.getFlagString("pattern")
    flags = app.getFlagString("flags")
    text = app.getFlagString("text")
    replace_str = app.getFlagString("replace")
    is_ts = app.getFlagBool("code-ts")
    is_json = app.getFlagBool("json")

    if not is_json and not is_ts:
        app.banner("Regex Studio Pro CLI", "v1.0.0 - Expression Evaluator")

    if is_ts:
        print(
            f"""// Auto-Generated TypeScript Regex Snippet
const pattern = /{pat}/{flags};
const text = {json.dumps(text)};

export function findMatches(input: string = text) {{
  return Array.from(input.matchAll(pattern)).map(match => ({{
    fullMatch: match[0],
    groups: match.slice(1),
    index: match.index,
  }}));
}}
"""
        )
        return 0

    try:
        rx, is_global = _compile_regex(pat, flags)
        if is_global:
            matches = list(rx.finditer(text))
        else:
            m0 = rx.search(text)
            matches = [m0] if m0 else []

        if is_json:
            json_matches: list[dict[str, Any]] = [
                {
                    "match": m.group(0),
                    "groups": list(m.groups()),
                    "index": m.start(),
                }
                for m in matches
            ]
            print(json.dumps(json_matches, indent=2))
            return 0

        app.info(f"Found {len(matches)} matches for /{pat}/{flags}:")

        if matches:
            rows: list[list[str]] = []
            for idx, m in enumerate(matches):
                groups = list(m.groups())
                groups_str = (
                    " | ".join(f"${gi + 1}: {g if g is not None else ''}" for gi, g in enumerate(groups))
                    if groups
                    else "(none)"
                )
                rows.append([f"#{idx + 1}", str(m.start()), m.group(0), groups_str])
            app.table(["#", "Index", "Full Match", "Captured Groups"], rows)

        if replace_str != "":
            py_repl = re.sub(r"\$(\d+)", r"\\g<\1>", replace_str)
            replaced = rx.sub(py_repl, text, count=0 if is_global else 1)
            app.panel("Substitution Result", replaced)

        return 0
    except Exception as err:
        app.error(f"Invalid RegEx /{pat}/{flags}/: {err}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

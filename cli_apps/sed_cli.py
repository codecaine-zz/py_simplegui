#!/usr/bin/env python3
"""Stream editor & line transformation utility."""

from __future__ import annotations

import re
import sys
from pathlib import Path

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from py_simplegui.simplecli import SimpleCLI


def apply_sed_expression(input_text: str, expr: str) -> tuple[str, int]:
    trimmed = expr.strip()
    replacements = 0

    if trimmed.startswith("s") and len(trimmed) >= 4:
        delim = trimmed[1]
        parts: list[str] = []
        cur: list[str] = []
        i = 2
        while i < len(trimmed):
            ch = trimmed[i]
            if ch == "\\" and i + 1 < len(trimmed) and trimmed[i + 1] == delim:
                cur.append(delim)
                i += 1
            elif ch == delim:
                parts.append("".join(cur))
                cur = []
            else:
                cur.append(ch)
            i += 1
        parts.append("".join(cur))
        if len(parts) >= 2:
            pattern = parts[0]
            replacement = (parts[1] if len(parts) > 1 else "").replace("\\n", "\n").replace("\\t", "\t")
            raw_flags = parts[2] if len(parts) > 2 else ""
            re_flags = 0
            if "i" in raw_flags:
                re_flags |= re.IGNORECASE
            if "m" in raw_flags:
                re_flags |= re.MULTILINE
            is_global = "g" in raw_flags
            rx = re.compile(pattern, re_flags)

            def _sub_cb(match: re.Match[str]) -> str:
                nonlocal replacements
                replacements += 1
                return replacement.replace("&", match.group(0))

            transformed = [
                rx.sub(_sub_cb, line, count=0 if is_global else 1)
                for line in input_text.splitlines()
            ]
            return "\n".join(transformed), replacements

    line_op = re.match(r"^/(.+)/([dp])$", trimmed)
    if line_op:
        rx = re.compile(line_op.group(1))
        op = line_op.group(2)
        kept: list[str] = []
        for line in input_text.splitlines():
            hit = bool(rx.search(line))
            if hit:
                replacements += 1
            if (not hit) if op == "d" else hit:
                kept.append(line)
        return "\n".join(kept), replacements

    return input_text, 0


def main(argv: list[str] | None = None) -> int:
    app = SimpleCLI.newApp("sed-cli", "1.0.0").setDescription(
        "Stream Editor & Line Transformation Utility"
    )
    app.addFlagString("expr", "e", "s/foo/bar/g", "Sed substitution or line expression")
    app.addFlagString("file", "f", "", "Input file to transform")
    app.addFlagString("text", "t", "", "Inline text to transform")
    app.addFlagBool("in-place", "i", False, "Write transformed output back to the input file")

    if not app.parseCli(argv):
        return 0

    app.banner("Stream Editor CLI (sed-cli)", "v1.0.0")

    expr = app.getFlagString("expr")
    pos_args = app.getPositionalArgs()
    file_flag = app.getFlagString("file") or (pos_args[0] if pos_args else "")
    inline_text = app.getFlagString("text")
    in_place = app.getFlagBool("in-place")

    if file_flag or inline_text:
        source_text = inline_text or ""
        resolved_file: Path | None = None
        if file_flag:
            candidate = Path(file_flag).resolve()
            if candidate.is_file():
                resolved_file = candidate
                source_text = candidate.read_text(encoding="utf-8")
        try:
            output, replacements = apply_sed_expression(source_text, expr)
        except re.error as exc:
            app.error(f"Invalid sed expression: {exc}")
            return 1

        if resolved_file is not None and in_place:
            if Path(file_flag).expanduser().is_symlink():
                app.error(f"Refusing to modify symlink in-place: {file_flag}")
                return 1
            resolved_file.write_text(output, encoding="utf-8")
            app.success(
                f"Transformed {resolved_file} in-place ({replacements} match(es) updated)"
            )
        else:
            print(output)
            app.info(f"Stream transformations active ({replacements} match(es)).")
    else:
        app.info("Stream transformations active.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

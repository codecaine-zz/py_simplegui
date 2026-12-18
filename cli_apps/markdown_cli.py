#!/usr/bin/env python3
"""Markdown Studio Pro CLI -- Document Statistics & Standalone HTML Generator."""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from py_simplegui.simplecli import AlertKind, Ansi, SimpleCLI, Stdlib, Sys as ScliSys, TaskStatus


def _build_app() -> SimpleCLI:
    app = SimpleCLI.newApp("markdown-cli", "1.0.0").setDescription(
        "Markdown Document Statistics, Reading Time & Standalone HTML Report Generator"
    )
    app.addFlagString("file", "f", "", "Path to Markdown file (.md)")
    app.addFlagString("export-html", "e", "", "Export path for standalone styled HTML report")
    app.addFlagBool("stats", "s", False, "Calculate word count, characters and reading time")
    app.addFlagBool("stdout", "p", False, "Output converted HTML directly to stdout")
    return app


def compute_stats(md: str) -> dict[str, int]:
    words = len(re.findall(r"\b\w+\b", md))
    chars = len(md)
    lines = len(md.split("\n"))
    read_minutes = max(1, round(words / 200))
    return {"words": words, "chars": chars, "lines": lines, "readMinutes": read_minutes}


def convert_markdown_to_html(md: str) -> str:
    html = re.sub(r"^# (.*)$", r"<h1>\1</h1>", md, flags=re.MULTILINE | re.IGNORECASE)
    html = re.sub(r"^## (.*)$", r"<h2>\1</h2>", html, flags=re.MULTILINE | re.IGNORECASE)
    html = re.sub(r"^### (.*)$", r"<h3>\1</h3>", html, flags=re.MULTILINE | re.IGNORECASE)
    html = re.sub(r"\*\*(.*?)\*\*", r"<strong>\1</strong>", html)
    html = re.sub(r"\*(.*?)\*", r"<em>\1</em>", html)
    html = re.sub(r"`([^`]+)`", r"<code>\1</code>", html)
    html = html.replace("\n\n", "</p><p>")

    return (
        "<!DOCTYPE html>\n"
        '<html lang="en">\n'
        "<head>\n"
        '  <meta charset="UTF-8">\n'
        "  <title>Document</title>\n"
        "  <style>\n"
        '    body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; line-height: 1.6; max-width: 860px; margin: 40px auto; padding: 0 20px; color: #1e293b; background: #f8fafc; }\n'
        "    h1, h2, h3 { color: #0f172a; margin-top: 1.5em; }\n"
        "    h1 { border-bottom: 2px solid #e2e8f0; padding-bottom: 0.3em; }\n"
        "    code { background: #e2e8f0; padding: 2px 6px; border-radius: 4px; font-size: 0.9em; font-family: monospace; }\n"
        "    pre { background: #0f172a; color: #f8fafc; padding: 16px; border-radius: 8px; overflow-x: auto; }\n"
        "  </style>\n"
        "</head>\n"
        "<body>\n"
        f"  <p>{html}</p>\n"
        "</body>\n"
        "</html>"
    )


def main(argv: list[str] | None = None) -> int:
    app = _build_app()
    if not app.parseCli(argv):
        return 0

    pos = app.getPositionalArgs()
    in_path = app.getFlagString("file") or (pos[0] if pos else "")
    full_path = os.path.abspath(in_path) if in_path else ""
    if not in_path or not os.path.exists(full_path):
        app.error(f"Markdown file not found: {in_path or '(none specified)'}")
        return 1

    content = Path(full_path).read_text(encoding="utf-8")
    stats = compute_stats(content)
    export_path = app.getFlagString("export-html")
    print_stdout = app.getFlagBool("stdout")

    if print_stdout:
        print(convert_markdown_to_html(content))
        return 0

    app.banner("Markdown Studio Pro CLI", f"Document: {in_path}")
    app.printKv(
        {
            "File Path": full_path,
            "Lines": f"{stats['lines']} lines",
            "Words": f"{stats['words']} words",
            "Characters": f"{stats['chars']} characters",
            "Reading Time": f"~{stats['readMinutes']} min read (at 200 wpm)",
        }
    )

    if export_path:
        full_export = os.path.abspath(export_path)
        Path(full_export).write_text(convert_markdown_to_html(content), encoding="utf-8")
        app.success(f"Exported standalone HTML report to: {full_export}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Universal document & markup converter."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from py_simplegui.simplecli import SimpleCLI


def _inline_markdown(text: str) -> str:
    escaped = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    escaped = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", escaped)
    escaped = re.sub(r"\*([^*]+)\*", r"<em>\1</em>", escaped)
    escaped = re.sub(r"`([^`]+)`", r"<code>\1</code>", escaped)
    escaped = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', escaped)
    return escaped


def _markdown_to_html(md: str) -> str:
    out: list[str] = []
    for raw in md.splitlines():
        line = raw.rstrip()
        if not line.strip():
            continue
        h_match = re.match(r"^(#{1,6})\s+(.+)$", line)
        if h_match:
            level = len(h_match.group(1))
            out.append(f"<h{level}>{_inline_markdown(h_match.group(2))}</h{level}>")
            continue
        li_match = re.match(r"^[-*+]\s+(.+)$", line)
        if li_match:
            out.append(f"<li>{_inline_markdown(li_match.group(1))}</li>")
            continue
        out.append(f"<p>{_inline_markdown(line)}</p>")
    return "\n".join(out)


def _html_to_markdown(html: str) -> str:
    res = html
    res = re.sub(r"<h1[^>]*>(.*?)</h1>", r"# \1\n", res, flags=re.IGNORECASE | re.DOTALL)
    res = re.sub(r"<h2[^>]*>(.*?)</h2>", r"## \1\n", res, flags=re.IGNORECASE | re.DOTALL)
    res = re.sub(r"<h3[^>]*>(.*?)</h3>", r"### \1\n", res, flags=re.IGNORECASE | re.DOTALL)
    res = re.sub(r"<strong[^>]*>(.*?)</strong>", r"**\1**", res, flags=re.IGNORECASE | re.DOTALL)
    res = re.sub(r"<b[^>]*>(.*?)</b>", r"**\1**", res, flags=re.IGNORECASE | re.DOTALL)
    res = re.sub(r"<em[^>]*>(.*?)</em>", r"*\1*", res, flags=re.IGNORECASE | re.DOTALL)
    res = re.sub(r"<i[^>]*>(.*?)</i>", r"*\1*", res, flags=re.IGNORECASE | re.DOTALL)
    res = re.sub(r"<code[^>]*>(.*?)</code>", r"`\1`", res, flags=re.IGNORECASE | re.DOTALL)
    res = re.sub(r"<li[^>]*>(.*?)</li>", r"- \1\n", res, flags=re.IGNORECASE | re.DOTALL)
    res = re.sub(r"<p[^>]*>(.*?)</p>", r"\1\n\n", res, flags=re.IGNORECASE | re.DOTALL)
    res = re.sub(r"<[^>]+>", "", res)
    return res.strip()


def _strip_to_plain_text(doc: str) -> str:
    res = re.sub(r"<[^>]+>", "", doc)
    res = re.sub(r"^[#*>-]+\s+", "", res, flags=re.MULTILINE)
    res = re.sub(r"\*\*([^*]+)\*\*", r"\1", res)
    res = re.sub(r"\*([^*]+)\*", r"\1", res)
    res = re.sub(r"`([^`]+)`", r"\1", res)
    return res.strip()


def main(argv: list[str] | None = None) -> int:
    app = SimpleCLI.newApp("pandoc-cli", "1.0.0").setDescription(
        "Universal Document & Markup Converter"
    )
    app.addFlagString("from", "f", "markdown", "Source format (markdown, html, txt)")
    app.addFlagString("to", "t", "html", "Target format (html, markdown, txt, json)")
    app.addFlagString("input", "i", "", "Input document file path")
    app.addFlagString("output", "o", "", "Output file path")
    app.addFlagString("text", "s", "", "Inline document text to convert")

    if not app.parseCli(argv):
        return 0

    app.banner("Pandoc Document Studio", "v1.0.0 - Markup Converter")

    from_fmt = app.getFlagString("from").lower()
    to_fmt = app.getFlagString("to").lower()
    pos_args = app.getPositionalArgs()
    input_path = app.getFlagString("input") or (pos_args[0] if pos_args else "")
    output_path = app.getFlagString("output")
    inline_text = app.getFlagString("text")

    source_content = ""
    if input_path and Path(input_path).resolve().is_file():
        source_content = Path(input_path).resolve().read_text(encoding="utf-8")
    elif inline_text:
        source_content = inline_text.replace("\\n", "\n")

    if source_content:
        converted = source_content
        if from_fmt in ("markdown", "md") and to_fmt == "html":
            converted = _markdown_to_html(source_content)
        elif from_fmt == "html" and to_fmt in ("markdown", "md"):
            converted = _html_to_markdown(source_content)
        elif to_fmt in ("txt", "plain", "text"):
            converted = _strip_to_plain_text(source_content)
        elif to_fmt == "json":
            converted = json.dumps(
                {
                    "from": from_fmt,
                    "to": to_fmt,
                    "lines": source_content.splitlines(),
                    "htmlPreview": _markdown_to_html(source_content),
                },
                indent=2,
            )
        else:
            pandoc_bin = shutil.which("pandoc")
            if pandoc_bin:
                try:
                    proc = subprocess.run(
                        [pandoc_bin, "-f", from_fmt, "-t", to_fmt],
                        input=source_content,
                        capture_output=True,
                        text=True,
                        timeout=15,
                    )
                    if proc.returncode == 0 and proc.stdout:
                        converted = proc.stdout.rstrip("\n")
                except Exception:
                    pass

        if output_path:
            resolved_out = Path(output_path).resolve()
            resolved_out.write_text(converted, encoding="utf-8")
            app.success(f"Converted {from_fmt} -> {to_fmt} and wrote {resolved_out}")
        else:
            print(converted)

    app.info("Document processor initialized.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

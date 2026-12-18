#!/usr/bin/env python3
"""Zero-dependency console text viewer & editor."""

from __future__ import annotations

import sys
from pathlib import Path

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from py_simplegui.simplecli import SimpleCLI


def main(argv: list[str] | None = None) -> int:
    app = SimpleCLI.newApp("texteditor-cli", "1.0.0").setDescription(
        "Zero-Dependency Console Text Viewer & Editor"
    )
    app.addFlagString("file", "f", "", "File to view or edit")
    app.addFlagInt("head", "n", 0, "Show first N lines")
    app.addFlagInt("tail", "t", 0, "Show last N lines")
    app.addFlagString("write", "w", "", "Write text content to the file")
    app.addFlagString("append", "a", "", "Append a line of text to the file")
    app.addFlagBool("number", "l", True, "Display line numbers")

    if not app.parseCli(argv):
        return 0

    app.banner("SimpleCLI Text Editor", "v1.0.0 - Headless Editor")

    pos_args = app.getPositionalArgs()
    file_arg = (pos_args[0] if pos_args else "") or app.getFlagString("file")
    head_count = app.getFlagInt("head")
    tail_count = app.getFlagInt("tail")
    write_text = app.getFlagString("write")
    append_text = app.getFlagString("append")
    show_numbers = app.getFlagBool("number")

    if file_arg:
        resolved = Path(file_arg).resolve()
        if write_text:
            payload = write_text.replace("\\n", "\n")
            resolved.write_text(payload, encoding="utf-8")
            app.success(f"Wrote {len(write_text.encode('utf-8'))} bytes to {file_arg}")
        elif append_text:
            line = append_text.replace("\\n", "\n")
            to_append = line if line.endswith("\n") else f"{line}\n"
            with open(resolved, "a", encoding="utf-8") as fh:
                fh.write(to_append)
            app.success(f"Appended text to {file_arg}")

        if resolved.exists() and not resolved.is_dir():
            st = resolved.stat()
            content = resolved.read_text(encoding="utf-8")
            all_lines = content.splitlines()
            word_count = len(content.strip().split()) if content.strip() else 0

            app.info(
                f"File: {resolved} ({st.st_size} bytes, {len(all_lines)} lines, {word_count} words)"
            )

            start_idx = 0
            sliced = all_lines
            if head_count > 0:
                sliced = all_lines[:head_count]
            elif tail_count > 0:
                start_idx = max(0, len(all_lines) - tail_count)
                sliced = all_lines[start_idx:]
            elif len(all_lines) > 40:
                sliced = all_lines[:40]

            pad_width = len(str(start_idx + len(sliced)))
            for offset, line_text in enumerate(sliced):
                num = str(start_idx + offset + 1).rjust(pad_width, " ")
                print(f"{num} │ {line_text}" if show_numbers else line_text)

    app.info("Text editor session ready.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

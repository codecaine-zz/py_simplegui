#!/usr/bin/env python3
"""Stream & file column/field cutting utility."""

from __future__ import annotations

import json
import sys
from pathlib import Path

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from py_simplegui.simplecli import SimpleCLI


def main(argv: list[str] | None = None) -> int:
    app = SimpleCLI.newApp("cut-cli", "1.0.0").setDescription(
        "Stream & File Column/Field Cutting Utility"
    )
    app.addFlagString("delimiter", "d", "\t", "Field delimiter character (default: Tab)")
    app.addFlagString("fields", "f", "1", 'Comma-separated field indices (1-indexed, e.g. "1,3")')
    app.addFlagString("file", "i", "", "Input file path")

    if not app.parseCli(argv):
        return 0

    delim = app.getFlagString("delimiter") or "\t"
    fields_raw = app.getFlagString("fields")
    field_indices: list[int] = []
    for part in fields_raw.split(","):
        token = part.strip()
        try:
            field_indices.append(int(token) - 1)
        except ValueError:
            continue
    if not field_indices:
        field_indices = [0]

    pos_args = app.getPositionalArgs()
    file_path = app.getFlagString("file") or (pos_args[0] if pos_args else "")

    if file_path and Path(file_path).is_file():
        raw_input = Path(file_path).read_text(encoding="utf-8")
    else:
        raw_input = "Alice\t28\tEngineer\nBob\t34\tDesigner\nCharlie\t22\tDevOps"

    lines = raw_input.strip().splitlines()
    rows: list[list[str]] = []
    for line in lines:
        parts = line.split(delim)
        selected = [parts[idx] if 0 <= idx < len(parts) else "" for idx in field_indices]
        rows.append(selected)

    app.banner(
        "Cut CLI Column Extractor",
        f"Delimiter: {json.dumps(delim)} | Fields: {fields_raw}",
    )
    app.table([f"Field {idx + 1}" for idx in field_indices], rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

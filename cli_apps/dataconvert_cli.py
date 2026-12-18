#!/usr/bin/env python3
"""Tabular data converter (CSV, JSON, Markdown, TSV)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from py_simplegui.simplecli import SimpleCLI, Stdlib


def main(argv: list[str] | None = None) -> int:
    app = SimpleCLI.newApp("dataconvert-cli", "1.0.0").setDescription(
        "Tabular Data Converter (CSV, JSON, Markdown, TSV)"
    )
    app.addFlagString("input", "i", "", "Input file path")
    app.addFlagString("from", "f", "csv", "Source format (csv, json, tsv)")
    app.addFlagString("to", "t", "json", "Target format (csv, json, markdown, tsv)")
    app.addFlagString("out", "o", "", "Output destination file path")

    if not app.parseCli(argv):
        return 0

    app.banner("Data Convert Studio", "v1.0.0 - Universal Tabular Data Converter")

    pos_args = app.getPositionalArgs()
    in_path = app.getFlagString("input") or (pos_args[0] if pos_args else "")

    if in_path and Path(in_path).is_file():
        raw_data = Path(in_path).read_text(encoding="utf-8")
    else:
        raw_data = (
            "id,name,role,salary\n"
            "1,Alice,Tech Lead,150000\n"
            "2,Bob,Frontend Engineer,120000\n"
            "3,Charlie,DevOps Architect,140000"
        )
        app.info("No input file provided. Using sample CSV dataset.")

    from_fmt = app.getFlagString("from").lower()
    to_fmt = app.getFlagString("to").lower()

    headers: list[str] = []
    rows: list[list[str]] = []

    if from_fmt == "json":
        try:
            parsed = json.loads(raw_data)
        except json.JSONDecodeError as exc:
            app.error(f"Failed to parse JSON input: {exc}")
            return 1
        if isinstance(parsed, list) and parsed and isinstance(parsed[0], dict):
            headers = [str(k) for k in parsed[0].keys()]
            rows = [
                ["" if obj.get(h) is None else str(obj.get(h)) for h in headers]
                for obj in parsed
                if isinstance(obj, dict)
            ]
    else:
        delim = "\t" if from_fmt == "tsv" else ","
        table_data = Stdlib.csvParse(raw_data, delim)
        if table_data:
            headers = table_data[0]
            rows = table_data[1:]

    app.info(f"Parsed {len(rows)} rows with columns: [{', '.join(headers)}]")

    if to_fmt == "json":
        output = app.tableToJson(headers, rows)
    elif to_fmt == "markdown":
        output = app.tableToMarkdown(headers, rows)
    elif to_fmt == "tsv":
        output = "\n".join(["\t".join(headers), *("\t".join(r) for r in rows)])
    else:
        output = app.tableToCsv(headers, rows)

    out_path = app.getFlagString("out")
    if out_path:
        Path(out_path).write_text(output, encoding="utf-8")
        app.success(f"Saved converted data to: {out_path}")
    else:
        app.panel(f"Converted Output ({to_fmt.upper()})", output)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

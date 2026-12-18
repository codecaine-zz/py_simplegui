#!/usr/bin/env python3
"""Data Converter Studio CLI -- Multi-Format Bidirectional Data Transformer."""

from __future__ import annotations

import base64
import csv
import io
import json
import os
import sys
from pathlib import Path
from typing import Any

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from py_simplegui.simplecli import AlertKind, Ansi, SimpleCLI, Stdlib, Sys as ScliSys, TaskStatus

_SAMPLE_CSV = (
    "id,name,role,active\n"
    "1,Sarah Jenkins,Engineering Lead,true\n"
    "2,David Miller,DevOps Architect,true\n"
    "3,Emma Watson,Security Analyst,false"
)


def _build_app() -> SimpleCLI:
    app = SimpleCLI.newApp("convert-cli", "1.0.0").setDescription(
        "Multi-format Data Transformer (CSV, TSV, JSON, YAML, Base64, Markdown Table)"
    )
    app.addFlagString("from", "f", "csv", "Source format: csv, tsv, json, yaml, base64, md")
    app.addFlagString("to", "t", "json", "Target format: json, csv, tsv, yaml, base64, md")
    app.addFlagString("input", "i", "", "Input file path")
    app.addFlagString("data", "d", "", "Raw data string input")
    app.addFlagBool("stdin", "s", False, "Read input data from piped stdin")
    app.addFlagString("out", "o", "", "Output file path")
    return app


def _coerce_cell(raw_val: str) -> Any:
    clean = raw_val.strip()
    if len(clean) >= 2 and ((clean[0] == '"' and clean[-1] == '"') or (clean[0] == "'" and clean[-1] == "'")):
        clean = clean[1:-1]
    if clean == "true":
        return True
    if clean == "false":
        return False
    if clean != "":
        try:
            if "." not in clean and "e" not in clean.lower():
                return int(clean)
            return float(clean)
        except ValueError:
            pass
    return clean


def _get_input_data(app: SimpleCLI) -> str:
    raw_data = app.getFlagString("data")
    if raw_data:
        return raw_data

    pos = app.getPositionalArgs()
    in_path = app.getFlagString("input") or (pos[0] if pos else "")
    if in_path:
        resolved = os.path.abspath(in_path)
        if os.path.exists(resolved):
            return Path(resolved).read_text(encoding="utf-8")

    if app.getFlagBool("stdin"):
        return sys.stdin.read()

    return _SAMPLE_CSV


def parse_input(raw: str, fmt: str) -> tuple[list[str], list[dict[str, Any]]]:
    if fmt == "json":
        parsed = json.loads(raw)
        arr = parsed if isinstance(parsed, list) else [parsed]
        headers = list(arr[0].keys()) if arr and isinstance(arr[0], dict) else []
        return headers, arr

    if fmt == "base64":
        decoded = base64.b64decode(raw.strip()).decode("utf-8")
        try:
            return parse_input(decoded, "json")
        except Exception:
            return parse_input(decoded, "csv")

    if fmt in ("md", "markdown"):
        lines = [ln.strip() for ln in raw.strip().splitlines() if ln.strip() and "|" in ln]
        if len(lines) < 2:
            return [], []
        headers = [c.strip() for c in lines[0].strip("|").split("|")]
        rows: list[dict[str, Any]] = []
        for line in lines[2:]:
            cells = [_coerce_cell(c) for c in line.strip("|").split("|")]
            obj = {h: (cells[i] if i < len(cells) else None) for i, h in enumerate(headers)}
            rows.append(obj)
        return headers, rows

    delim = "\t" if fmt == "tsv" else ","
    reader = csv.reader(io.StringIO(raw.strip()), delimiter=delim)
    parsed_rows = [r for r in reader if r]
    if not parsed_rows:
        return [], []

    headers = [h.strip().strip('"') for h in parsed_rows[0]]
    rows = []
    for raw_row in parsed_rows[1:]:
        vals = [_coerce_cell(v) for v in raw_row]
        obj = {h: (vals[i] if i < len(vals) else None) for i, h in enumerate(headers)}
        rows.append(obj)
    return headers, rows


def format_output(headers: list[str], rows: list[dict[str, Any]], fmt: str) -> str:
    if fmt == "json":
        return json.dumps(rows, indent=2)

    if fmt == "yaml":
        blocks: list[str] = []
        for r in rows:
            entries = "\n".join(
                f'  {k}: "{v}"' if isinstance(v, str) else f"  {k}: {json.dumps(v) if isinstance(v, bool) else v}"
                for k, v in r.items()
            )
            blocks.append(f"- \n{entries}")
        return "\n".join(blocks)

    if fmt in ("md", "markdown"):
        header_row = "| " + " | ".join(headers) + " |"
        divider_row = "| " + " | ".join("---" for _ in headers) + " |"
        data_rows = "\n".join(
            "| " + " | ".join(str("" if r.get(h) is None else r.get(h)) for h in headers) + " |"
            for r in rows
        )
        return f"{header_row}\n{divider_row}\n{data_rows}"

    if fmt == "base64":
        return base64.b64encode(json.dumps(rows).encode("utf-8")).decode("ascii")

    delim = "\t" if fmt == "tsv" else ","
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter=delim, lineterminator="\n")
    writer.writerow(headers)
    for r in rows:
        writer.writerow(["" if r.get(h) is None else r.get(h) for h in headers])
    return buf.getvalue().rstrip("\n")


def main(argv: list[str] | None = None) -> int:
    app = _build_app()
    if not app.parseCli(argv):
        return 0

    from_fmt = app.getFlagString("from").lower()
    to_fmt = app.getFlagString("to").lower()
    out_path = app.getFlagString("out")

    raw = _get_input_data(app)
    try:
        headers, rows = parse_input(raw, from_fmt)
        formatted = format_output(headers, rows, to_fmt)
        if out_path:
            resolved_out = os.path.abspath(out_path)
            Path(resolved_out).write_text(formatted, encoding="utf-8")
            app.success(f"Converted {from_fmt.upper()} to {to_fmt.upper()} -> {out_path}")
        else:
            print(formatted)
        return 0
    except Exception as err:
        app.error(f"Conversion failed: {err}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

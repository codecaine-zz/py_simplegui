#!/usr/bin/env python3
"""JSON Query Studio Pro CLI -- Native JSON Query, Filter, Formatting & Extraction."""

from __future__ import annotations

import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from py_simplegui.cli_engines.jq_engine import evaluate_json_query
from py_simplegui.simplecli import AlertKind, Ansi, SimpleCLI, Stdlib, Sys as ScliSys, TaskStatus


def _build_app() -> SimpleCLI:
    app = SimpleCLI.newApp("json-cli", "1.0.0").setDescription(
        "Native JSON Query, Filter, Formatting & Extraction CLI"
    )
    app.addFlagString("file", "f", "", "Path to JSON file (or pass raw JSON via pipe/stdin)")
    app.addFlagString("query", "q", ".", "JSON selector or query expression (e.g. .users[].name, keys, length)")
    app.addFlagBool("format", "p", False, "Pretty-print formatted JSON (2 spaces indentation)")
    app.addFlagBool("minify", "m", False, "Minify JSON output into a single compact line")
    app.addFlagString("data", "d", "", "Raw JSON string input")
    app.addFlagBool("stdin", "s", False, "Read JSON input from piped stdin")
    app.addFlagBool("keys", "k", False, "Shortcut to extract top-level object keys")
    app.addFlagBool("count", "c", False, "Shortcut to count array elements or object keys")
    return app


def _read_input(app: SimpleCLI) -> str:
    raw_data = app.getFlagString("data")
    if raw_data:
        return raw_data

    pos = app.getPositionalArgs()
    file_path = app.getFlagString("file") or (pos[0] if pos else "")
    if file_path:
        resolved = os.path.abspath(file_path)
        if os.path.exists(resolved):
            return Path(resolved).read_text(encoding="utf-8")

    if app.getFlagBool("stdin"):
        return sys.stdin.read()

    return json.dumps(
        {
            "status": "success",
            "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "users": [
                {"id": 1, "name": "Alice Smith", "role": "admin", "active": True},
                {"id": 2, "name": "Bob Jones", "role": "developer", "active": True},
                {"id": 3, "name": "Charlie Brown", "role": "designer", "active": False},
            ],
            "meta": {"page": 1, "total": 3},
        },
        indent=2,
    )


def main(argv: list[str] | None = None) -> int:
    app = _build_app()
    if not app.parseCli(argv):
        return 0

    raw_input = _read_input(app)
    if not raw_input.strip():
        app.error("No JSON input provided.")
        return 1

    filter_expr = app.getFlagString("query")
    if app.getFlagBool("keys"):
        filter_expr = "keys"
    if app.getFlagBool("count"):
        filter_expr = "length"

    is_format = app.getFlagBool("format")
    is_minify = app.getFlagBool("minify")

    try:
        parsed_input: Any = json.loads(raw_input)
    except Exception as err:
        app.error(f"Invalid JSON syntax: {err}")
        return 1

    start = time.perf_counter()
    try:
        query_result = evaluate_json_query(parsed_input, filter_expr)
    except Exception as err:
        app.error(f"Query evaluation error: {err}")
        return 1
    elapsed = f"{(time.perf_counter() - start) * 1000.0:.3f}"

    if sys.stdout.isatty() and not is_minify:
        app.banner("JSON Query Studio CLI", f"v1.0.0 - Evaluated in {elapsed}ms")

    if isinstance(query_result, str) and not is_format and not is_minify:
        print(query_result)
    elif is_minify:
        print(json.dumps(query_result, separators=(",", ":")))
    else:
        print(json.dumps(query_result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

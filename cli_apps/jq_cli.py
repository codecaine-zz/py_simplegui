#!/usr/bin/env python3
"""JSON query, filter, and syntax highlighter."""

from __future__ import annotations

import json
import sys
from pathlib import Path

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from py_simplegui.cli_engines.jq_engine import evaluate_json_query
from py_simplegui.simplecli import SimpleCLI

_SAMPLE_DATA = {
    "service": "auth-gateway",
    "status": "healthy",
    "version": "2.4.1",
    "nodes": [
        {"id": 1, "host": "10.0.0.1"},
        {"id": 2, "host": "10.0.0.2"},
    ],
    "metrics": {"requests_per_sec": 1420, "error_rate": 0.001},
}


def main(argv: list[str] | None = None) -> int:
    app = SimpleCLI.newApp("jq-cli", "1.0.0").setDescription(
        "JSON Query, Filter, and Syntax Highlighter"
    )
    app.addFlagString("query", "q", ".", "Object key path selector")
    app.addFlagString("file", "f", "", "Input JSON file path")

    if not app.parseCli(argv):
        return 0

    pos_args = app.getPositionalArgs()
    file_arg = app.getFlagString("file") or (pos_args[0] if pos_args else "")
    query = app.getFlagString("query") or "."

    if file_arg and Path(file_arg).is_file():
        json_text = Path(file_arg).read_text(encoding="utf-8")
    else:
        json_text = json.dumps(_SAMPLE_DATA, indent=2)

    try:
        parsed = json.loads(json_text)
        result = evaluate_json_query(parsed, query)
        out_text = json.dumps(result, indent=2, ensure_ascii=False)
    except json.JSONDecodeError as exc:
        app.error(f"Invalid JSON input: {exc}")
        return 1
    except Exception as exc:
        app.error(f"Query evaluation failed: {exc}")
        return 1

    app.banner("JSON Query & Highlighter (jq-cli)", "v1.0.0")
    app.println(app.jsonHighlight(out_text))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

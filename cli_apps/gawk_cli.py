#!/usr/bin/env python3
"""Pattern scanning and text processing engine."""

from __future__ import annotations

import math
import re
import sys
from pathlib import Path

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from py_simplegui.simplecli import SimpleCLI


def main(argv: list[str] | None = None) -> int:
    app = SimpleCLI.newApp("gawk-cli", "1.0.0").setDescription(
        "Pattern Scanning & Text Processing Engine"
    )
    app.addFlagString("pattern", "p", "", "Filter regex pattern")
    app.addFlagString("file", "f", "", "Input text file")
    app.addFlagString(
        "field",
        "c",
        "1",
        "Field index (1-based) or comma-separated list to print",
    )
    app.addFlagString("delim", "F", " ", "Field delimiter")
    app.addFlagString("text", "t", "", "Inline text to process")
    app.addFlagBool(
        "sum",
        "s",
        False,
        "Calculate numeric sum and average of extracted field",
    )

    if not app.parseCli(argv):
        return 0

    app.banner("Gawk Text Processing Engine", "v1.0.0 - Pattern Matcher")

    pattern = app.getFlagString("pattern")
    pos_args = app.getPositionalArgs()
    file_flag = app.getFlagString("file") or (pos_args[0] if pos_args else "")
    field_spec = app.getFlagString("field") or "1"
    delim = app.getFlagString("delim")
    inline_text = app.getFlagString("text")
    compute_sum = app.getFlagBool("sum")

    if file_flag or inline_text:
        raw_text = inline_text.replace("\\n", "\n") if inline_text else ""
        if file_flag:
            resolved = Path(file_flag).resolve()
            if resolved.is_file():
                raw_text = resolved.read_text(encoding="utf-8")

        try:
            row_filter = re.compile(pattern, re.IGNORECASE) if pattern else None
        except re.error as exc:
            app.error(f"Invalid regex pattern: {exc}")
            return 1

        indices: list[int] = []
        for s in field_spec.split(","):
            tok = s.strip()
            if tok:
                try:
                    indices.append(int(tok))
                except ValueError:
                    continue

        lines = [line for line in raw_text.splitlines() if line]
        extracted_rows: list[str] = []
        numeric_values: list[float] = []

        for line in lines:
            if row_filter and not row_filter.search(line):
                continue
            cols = line.strip().split() if delim == " " else line.split(delim)
            picked: list[str] = []
            for idx in indices:
                if idx == 0:
                    picked.append(line)
                elif idx < 0:
                    pos = len(cols) + idx
                    picked.append(cols[pos] if 0 <= pos < len(cols) else "")
                else:
                    pos = idx - 1
                    picked.append(cols[pos] if 0 <= pos < len(cols) else "")
            joined = ("\t" if delim == " " else delim).join(picked)
            extracted_rows.append(joined)
            for val in picked:
                sval = val.strip()
                if sval:
                    try:
                        num = float(sval)
                        if math.isfinite(num):
                            numeric_values.append(num)
                    except ValueError:
                        pass

        for row in extracted_rows:
            print(row)

        if compute_sum and numeric_values:
            total = sum(numeric_values)
            avg = total / len(numeric_values)
            total_disp = int(total) if total.is_integer() else total
            app.info(
                f"Numeric summary (N={len(numeric_values)}): SUM={total_disp} | AVG={avg:.2f}"
            )

    app.info("Text scanning and formatting active.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

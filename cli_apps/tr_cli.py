#!/usr/bin/env python3
"""Character translation & transformation utility."""

from __future__ import annotations

import sys
from pathlib import Path

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from py_simplegui.simplecli import SimpleCLI


def main(argv: list[str] | None = None) -> int:
    app = SimpleCLI.newApp("tr-cli", "1.0.0").setDescription(
        "Character Translation & Transformation Utility"
    )
    app.addFlagString("text", "t", "", "Input text")

    if not app.parseCli(argv):
        return 0

    app.banner("Character Translation CLI (tr-cli)", "v1.0.0")
    pos_args = app.getPositionalArgs()
    text = app.getFlagString("text") or " ".join(pos_args) or "hello world"
    app.printKv(
        {
            "Original": text,
            "Uppercase": text.upper(),
            "Lowercase": text.lower(),
        }
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

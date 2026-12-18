#!/usr/bin/env python3
"""Multi-Purpose Media Production Toolkit CLI."""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

_REPO_ROOT = str(Path(__file__).resolve().parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from py_simplegui.simplecli import SimpleCLI  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    app = SimpleCLI.newApp("mediastudio-cli", "1.0.0").setDescription(
        "Multi-Purpose Media Production Toolkit",
    )

    if not app.parseCli(argv):
        return 0

    app.banner("Media Studio Suite", "v1.0.0 - Audio, Video & Image Orchestrator")

    tools = ["ffmpeg", "ffprobe", "magick", "yt-dlp", "tesseract", "exiftool", "vhs"]
    rows = []
    for tool in tools:
        found = shutil.which(tool)
        rows.append([tool, "Available" if found else "Not Installed", found or "-"])

    app.table(["Media Backend", "Status", "Path"], rows)
    app.info("Media processing pipelines initialized.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

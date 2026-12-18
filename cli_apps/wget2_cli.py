#!/usr/bin/env python3
"""Fast HTTP File Downloader with Progress Bar."""

from __future__ import annotations

import sys
from pathlib import Path

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from py_simplegui.simplecli import SimpleCLI, Stdlib


def main(argv: list[str] | None = None) -> int:
    app = SimpleCLI.newApp("wget2-cli", "1.0.0").setDescription(
        "Fast HTTP File Downloader with Progress Bar"
    )
    app.addFlagString("url", "u", "", "Download URL")
    app.addFlagString("out", "o", "./bun_readme.md", "Output destination path")

    if not app.parseCli(argv):
        return 0

    app.banner("Wget2 Downloader CLI", "v1.0.0 - Streaming HTTP Downloads")

    pos = app.getPositionalArgs()
    url = (
        app.getFlagString("url")
        or (pos[0] if pos else "")
        or "https://raw.githubusercontent.com/oven-sh/bun/main/README.md"
    )
    out = app.getFlagString("out")

    app.info(f"Downloading {url} to {out}...")
    try:
        def _on_progress(done: int, total: int) -> None:
            if total > 0:
                app.progressBar(done, total, "Download Progress")

        Stdlib.downloadFile(url, out, on_progress=_on_progress)
        app.success(f"Download complete: {out}")
        return 0
    except Exception as exc:
        app.error(f"Download failed: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

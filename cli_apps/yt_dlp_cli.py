#!/usr/bin/env python3
"""Media Download Orchestrator & Quality Preset Engine CLI."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

_REPO_ROOT = str(Path(__file__).resolve().parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from py_simplegui.simplecli import SimpleCLI  # noqa: E402

_QUALITY_ARGS: dict[str, list[str]] = {
    "best": ["-f", "bestvideo+bestaudio/best"],
    "1080p": ["-f", "bestvideo[height<=1080]+bestaudio/best[height<=1080]"],
    "audio-only": ["-x", "--audio-format", "mp3"],
}


def main(argv: list[str] | None = None) -> int:
    app = SimpleCLI.newApp("ytdlp-cli", "1.0.0").setDescription(
        "Media Download Orchestrator & Quality Preset Engine",
    )
    app.addFlagString("url", "u", "", "Media stream URL to download")
    app.addFlagString(
        "quality",
        "q",
        "best",
        "Quality preset (best, 1080p, audio-only)",
    )
    app.addFlagString("out", "o", "", "Output filename template")
    app.addFlagBool("run", "r", False, "Execute yt-dlp download when URL is provided")

    if not app.parseCli(argv):
        return 0

    app.banner("YT-DLP Media Orchestrator", "v1.0.0")

    pos = app.getPositionalArgs()
    url = app.getFlagString("url") or (pos[0] if pos else "")
    quality = app.getFlagString("quality") or "best"
    out_tmpl = app.getFlagString("out")
    yt_dlp_bin = shutil.which("yt-dlp")

    fmt_args = list(_QUALITY_ARGS.get(quality, _QUALITY_ARGS["best"]))
    if out_tmpl:
        fmt_args.extend(["-o", out_tmpl])

    app.printKv(
        {
            "YT-DLP Engine": yt_dlp_bin or "yt-dlp not detected in PATH",
            "Target Stream": url or "https://youtube.com/watch?v=...",
            "Quality Profile": quality,
            "CLI Args": " ".join(fmt_args),
        }
    )

    if app.getFlagBool("run"):
        if not url:
            app.error("Please provide a media URL with -u <url> when using --run.")
            return 1
        if not url.lower().startswith(("http://", "https://")):
            app.error("Only http:// and https:// media URLs are allowed.")
            return 1
        if not yt_dlp_bin:
            app.warn("Optional 'yt-dlp' binary not found in PATH. Install yt-dlp to download streams.")
            return 1
        proc = subprocess.run([yt_dlp_bin, *fmt_args, "--", url], capture_output=False, timeout=600)
        return int(proc.returncode)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

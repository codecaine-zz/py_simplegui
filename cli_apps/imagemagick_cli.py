#!/usr/bin/env python3
"""Batch Image Converter, Resizer & Thumbnail Engine CLI."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

_REPO_ROOT = str(Path(__file__).resolve().parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from py_simplegui.simplecli import SimpleCLI  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    app = SimpleCLI.newApp("imagemagick-cli", "1.0.0").setDescription(
        "Batch Image Converter, Resizer & Thumbnail Engine",
    )
    app.addFlagString("input", "i", "", "Input image path")
    app.addFlagString("resize", "r", "800x600", "Target geometry resize dimensions")
    app.addFlagString("format", "f", "webp", "Target output image format")
    app.addFlagString("out", "o", "", "Output image path")

    if not app.parseCli(argv):
        return 0

    app.banner("ImageMagick Batch Studio", "v1.0.0 - Image Pipeline")

    resize = app.getFlagString("resize") or "800x600"
    fmt = (app.getFlagString("format") or "webp").lstrip(".")
    pos = app.getPositionalArgs()
    input_path = app.getFlagString("input") or (pos[0] if pos else "")
    out_path = app.getFlagString("out")

    magick_bin = shutil.which("magick") or shutil.which("convert")
    engine_status = magick_bin or "ImageMagick (magick/convert) not detected in PATH"

    app.printKv(
        {
            "ImageMagick Engine": engine_status,
            "Geometry": resize,
            "Target Format": fmt.upper(),
            "Input Image": input_path or "(none)",
        }
    )

    if input_path:
        src = Path(input_path)
        if not src.is_file():
            app.error(f"Input image not found: {input_path}")
            return 1
        dest = Path(out_path) if out_path else src.with_suffix(f".{fmt.lower()}")
        if not magick_bin:
            app.warn(
                "Optional tool 'magick' / 'convert' is not installed. "
                "Install ImageMagick (e.g. `brew install imagemagick`) to run conversions."
            )
            return 0
        proc = subprocess.run(
            [magick_bin, str(src), "-resize", resize, str(dest)],
            capture_output=True,
            text=True,
            timeout=60,
        )
        if proc.returncode != 0:
            app.error(proc.stderr.strip() or f"ImageMagick exited with code {proc.returncode}")
            return 1
        app.success(f"Converted {src.name} -> {dest} ({resize}, {fmt.upper()})")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

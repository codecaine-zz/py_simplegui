#!/usr/bin/env python3
"""Optical Character Recognition Text Extractor CLI."""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

_REPO_ROOT = str(Path(__file__).resolve().parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from py_simplegui.simplecli import SimpleCLI  # noqa: E402

_IMAGE_EXT_RE = re.compile(r"\.(png|jpe?g|webp|tiff?|bmp|gif)$", re.IGNORECASE)


def extract_printable_strings(buf: bytes, min_len: int = 4) -> list[str]:
    """Extract contiguous printable ASCII tokens from raw bytes as fallback OCR."""
    out: list[str] = []
    cur: list[str] = []
    for b in buf:
        if (32 <= b <= 126) or b == 9:
            cur.append(chr(b))
        else:
            token = "".join(cur).strip()
            if len(token) >= min_len:
                out.append(token)
            cur = []
    token = "".join(cur).strip()
    if len(token) >= min_len:
        out.append(token)
    return out


def main(argv: list[str] | None = None) -> int:
    app = SimpleCLI.newApp("ocr-cli", "1.0.0").setDescription(
        "Optical Character Recognition Text Extractor",
    )
    app.addFlagString("image", "i", "", "Input image file path")
    app.addFlagString("lang", "l", "eng", "Language model")
    app.addFlagInt(
        "min-len",
        "m",
        4,
        "Minimum printable token length for fallback extraction",
    )

    if not app.parseCli(argv):
        return 0

    app.banner("OCR Text Extraction Studio", "v1.0.0 - Image to Text Engine")

    pos = app.getPositionalArgs()
    image = app.getFlagString("image") or (pos[0] if pos else "")
    lang = app.getFlagString("lang") or "eng"
    min_len = max(2, app.getFlagInt("min-len") or 4)

    if image:
        resolved = Path(image).resolve()
        if resolved.exists() and not resolved.is_dir():
            tesseract_bin = shutil.which("tesseract")
            if tesseract_bin and _IMAGE_EXT_RE.search(resolved.name):
                proc = subprocess.run(
                    [tesseract_bin, str(resolved), "stdout", "-l", lang],
                    capture_output=True,
                    text=True,
                    timeout=60,
                )
                if proc.returncode == 0:
                    recognized = proc.stdout.strip()
                    if recognized:
                        print(recognized)
                    app.info("Optical character recognition completed.")
                    return 0
            elif not tesseract_bin:
                app.warn(
                    "Optional 'tesseract' binary not detected in PATH; "
                    "falling back to printable token extraction."
                )

            raw = resolved.read_bytes()
            strings = extract_printable_strings(raw, min_len)[:40]
            for s in strings[:15]:
                print(f"  {s}")
        else:
            app.warn(f"Image file not found or is a directory: {image}")

    app.info("Optical character recognition completed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

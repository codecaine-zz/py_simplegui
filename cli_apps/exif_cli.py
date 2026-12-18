#!/usr/bin/env python3
"""Image EXIF Metadata Inspector & Stripper CLI."""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import shutil
import struct
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_REPO_ROOT = str(Path(__file__).resolve().parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from py_simplegui.simplecli import SimpleCLI, sys as cli_sys  # noqa: E402


def strip_jpeg_metadata_buffer(buf: bytes) -> tuple[bytes, int]:
    """Strip JPEG APP1 (EXIF/XMP), APP13 (IPTC), and COM segments while preserving scan data."""
    if len(buf) < 4 or buf[0] != 0xFF or buf[1] != 0xD8:
        raise ValueError("Not a valid JPEG buffer (missing 0xFFD8 SOI marker)")
    chunks: list[bytes] = [buf[:2]]
    pos = 2
    removed_segments = 0

    while pos < len(buf):
        if buf[pos] != 0xFF:
            raise ValueError(f"Malformed JPEG marker stream at byte offset {pos}")
        seg_start = pos
        while pos < len(buf) and buf[pos] == 0xFF:
            pos += 1
        if pos >= len(buf):
            chunks.append(buf[seg_start:])
            break
        marker = buf[pos]
        pos += 1

        # EOI (0xD9) or SOS (0xDA): copy from segment start to end verbatim
        if marker in (0xD9, 0xDA):
            chunks.append(buf[seg_start:])
            break

        # Standalone markers without a 2-byte length field (RST0-RST7, TEM)
        if (0xD0 <= marker <= 0xD7) or marker == 0x01:
            chunks.append(buf[seg_start:pos])
            continue

        if pos + 2 > len(buf):
            raise ValueError(f"Truncated JPEG segment header for marker 0x{marker:x}")
        seg_len = struct.unpack_from(">H", buf, pos)[0]
        if seg_len < 2 or pos + seg_len > len(buf):
            raise ValueError(f"Invalid JPEG segment length {seg_len} at offset {seg_start}")
        seg_end = pos + seg_len

        # Strip APP1 (0xE1 EXIF/XMP), APP13 (0xED IPTC), and COM (0xFE comments)
        if marker in (0xE1, 0xED, 0xFE):
            removed_segments += 1
        else:
            chunks.append(buf[seg_start:seg_end])
        pos = seg_end

    return b"".join(chunks), removed_segments


stripJpegMetadataBuffer = strip_jpeg_metadata_buffer


def strip_jpeg_file_atomically(file_path: str) -> dict[str, int]:
    """Atomically strip metadata from a JPEG file on disk via sibling temp file + os.replace."""
    resolved = Path(file_path).resolve()
    st = resolved.stat()
    raw = resolved.read_bytes()
    stripped_buf, removed_segments = strip_jpeg_metadata_buffer(raw)
    tmp_name = f".{resolved.name}.exif-tmp-{os.getpid()}-{secrets.token_hex(6)}"
    tmp_path = resolved.parent / tmp_name
    try:
        fd = os.open(tmp_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, st.st_mode & 0o777)
        with os.fdopen(fd, "wb") as fh:
            fh.write(stripped_buf)
        os.replace(tmp_path, resolved)
    except Exception:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    return {
        "removedSegments": removed_segments,
        "bytesBefore": len(raw),
        "bytesAfter": len(stripped_buf),
    }


stripJpegFileAtomically = strip_jpeg_file_atomically


def detect_format_and_dimensions(buf: bytes) -> dict[str, Any]:
    if len(buf) >= 24 and buf[:4] == b"\x89PNG":
        w, h = struct.unpack_from(">II", buf, 16)
        return {"format": "PNG", "mime": "image/png", "width": w, "height": h}
    if len(buf) >= 4 and buf[:3] == b"\xff\xd8\xff":
        offset = 2
        while offset + 9 < len(buf):
            if buf[offset] != 0xFF:
                break
            marker = buf[offset + 1]
            if marker in (0xD9, 0xDA):
                break
            if (0xD0 <= marker <= 0xD7) or marker == 0x01:
                offset += 2
                continue
            seg_len = struct.unpack_from(">H", buf, offset + 2)[0]
            if marker in (0xC0, 0xC2) and offset + 9 <= len(buf):
                h, w = struct.unpack_from(">HH", buf, offset + 5)
                return {"format": "JPEG", "mime": "image/jpeg", "width": w, "height": h}
            if seg_len < 2:
                break
            offset += 2 + seg_len
        return {"format": "JPEG", "mime": "image/jpeg"}
    if len(buf) >= 10 and buf[:4] == b"GIF8":
        w, h = struct.unpack_from("<HH", buf, 6)
        return {"format": "GIF", "mime": "image/gif", "width": w, "height": h}
    if len(buf) >= 12 and buf[:4] == b"RIFF" and buf[8:12] == b"WEBP":
        return {"format": "WEBP", "mime": "image/webp"}
    if len(buf) >= 4 and buf[:4] in (b"II*\x00", b"MM\x00*"):
        return {"format": "TIFF", "mime": "image/tiff"}
    if len(buf) >= 5 and buf[:5] == b"%PDF-":
        return {"format": "PDF", "mime": "application/pdf"}
    return {"format": "File / Text", "mime": "application/octet-stream"}


def _read_exiftool_summary(resolved: Path) -> dict[str, Any]:
    exiftool_bin = shutil.which("exiftool")
    if not exiftool_bin:
        return {}
    try:
        proc = subprocess.run(
            [exiftool_bin, "-j", str(resolved)],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if proc.returncode != 0 or not proc.stdout.strip():
            return {}
        parsed = json.loads(proc.stdout)
        if isinstance(parsed, list) and parsed and isinstance(parsed[0], dict):
            return parsed[0]
    except Exception:
        pass
    return {}


def main(argv: list[str] | None = None) -> int:
    app = SimpleCLI.newApp("exif-cli", "1.0.0").setDescription(
        "Image EXIF Metadata Inspector & Stripper",
    )
    app.addFlagString("file", "f", "", "Target image file path (JPG, PNG, TIFF, HEIC)")
    app.addFlagBool("strip", "s", False, "Strip all EXIF metadata (JPEG)")
    app.addFlagBool("json", "j", False, "Output metadata as JSON")

    if not app.parseCli(argv):
        return 0

    pos = app.getPositionalArgs()
    file_arg = app.getFlagString("file") or (pos[0] if pos else "")
    strip_flag = app.getFlagBool("strip")
    as_json = app.getFlagBool("json")

    if not file_arg or not Path(file_arg).exists():
        app.banner("EXIF Metadata Studio", "v1.0.0 - Image Telemetry Extractor")
        app.error("Please provide a valid image file with -f <file>")
        return 1

    resolved = Path(file_arg).resolve()
    st = resolved.stat()
    if resolved.is_dir():
        app.error(f"Target path is a directory, expected image file: {resolved}")
        return 1

    buf = resolved.read_bytes()
    sig = detect_format_and_dimensions(buf)
    stripped = False
    removed_segments = 0

    if strip_flag:
        if sig["format"] != "JPEG":
            app.error(
                f"--strip is only supported for JPEG images (detected {sig['format']}). Refusing to fake metadata removal."
            )
            return 1
        try:
            strip_res = strip_jpeg_file_atomically(str(resolved))
            stripped = True
            removed_segments = strip_res["removedSegments"]
            st = resolved.stat()
            buf = resolved.read_bytes()
            sig = detect_format_and_dimensions(buf)
        except Exception as exc:
            app.error(f"Failed to strip JPEG EXIF metadata: {exc}")
            return 1

    sha256 = hashlib.sha256(buf).hexdigest()
    created_ts = getattr(st, "st_birthtime", st.st_ctime)
    modified_iso = datetime.fromtimestamp(st.st_mtime, tz=timezone.utc).isoformat()
    created_iso = datetime.fromtimestamp(created_ts, tz=timezone.utc).isoformat()

    if as_json:
        payload: dict[str, Any] = {
            "file": resolved.name,
            "path": str(resolved),
            "sizeBytes": st.st_size,
            "format": sig["format"],
            "mime": sig["mime"],
        }
        if sig.get("width") and sig.get("height"):
            payload["dimensions"] = f"{sig['width']}x{sig['height']}"
            payload["width"] = sig["width"]
            payload["height"] = sig["height"]
        payload["modified"] = modified_iso
        payload["created"] = created_iso
        payload["sha256"] = sha256
        payload["stripped"] = stripped
        if strip_flag:
            payload["removedSegments"] = removed_segments
        print(json.dumps(payload, indent=2))
        return 0

    app.banner("EXIF Metadata Studio", "v1.0.0 - Image Telemetry Extractor")
    if stripped:
        app.success(f"Stripped {removed_segments} metadata segment(s) from {resolved.name}.")

    meta = cli_sys.fileMetadata(str(resolved))
    rows: list[list[str]] = [
        ["File Name", meta.name if meta else resolved.name],
        ["File Size", f"{(meta.sizeBytes if meta else st.st_size) / 1024:.2f} KB ({st.st_size} B)"],
        ["Format / MIME", f"{sig['format']} ({sig['mime']})"],
    ]
    if sig.get("width") and sig.get("height"):
        rows.append(["Dimensions", f"{sig['width']}x{sig['height']}"])
    rows.append(["SHA-256", sha256])
    rows.append(["Created Time", created_iso])

    exif_extra = _read_exiftool_summary(resolved)
    for k in ("Make", "Model", "DateTimeOriginal", "ColorSpace"):
        if k in exif_extra:
            rows.append([f"EXIF {k}", str(exif_extra[k])])

    app.table(["EXIF Property", "Value"], rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

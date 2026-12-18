#!/usr/bin/env python3
"""Audio File ID3 & Metadata Tag Inspector CLI."""

from __future__ import annotations

import json
import shutil
import struct
import subprocess
import sys
import wave
from datetime import datetime, timezone
from pathlib import Path

_REPO_ROOT = str(Path(__file__).resolve().parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from py_simplegui.simplecli import SimpleCLI, sys as cli_sys  # noqa: E402


def _read_wav_info(path: Path) -> dict[str, str]:
    info: dict[str, str] = {}
    try:
        with wave.open(str(path), "rb") as wf:
            frames = wf.getnframes()
            rate = wf.getframerate()
            channels = wf.getnchannels()
            width = wf.getsampwidth()
            dur = frames / float(rate) if rate else 0.0
            info["Duration"] = f"{dur:.2f}s"
            info["Audio Stream"] = f"{rate} Hz, {channels} ch, {width * 8}-bit PCM"
    except Exception:
        pass
    return info


def _read_id3v1_tags(path: Path) -> dict[str, str]:
    tags: dict[str, str] = {}
    try:
        size = path.stat().st_size
        if size < 128:
            return tags
        with path.open("rb") as fh:
            fh.seek(size - 128)
            tail = fh.read(128)
        if tail[:3] != b"TAG":
            return tags
        title = tail[3:33].rstrip(b"\x00 ").decode("latin-1", errors="ignore").strip()
        artist = tail[33:63].rstrip(b"\x00 ").decode("latin-1", errors="ignore").strip()
        album = tail[63:93].rstrip(b"\x00 ").decode("latin-1", errors="ignore").strip()
        year = tail[93:97].rstrip(b"\x00 ").decode("latin-1", errors="ignore").strip()
        if title:
            tags["title"] = title
        if artist:
            tags["artist"] = artist
        if album:
            tags["album"] = album
        if year:
            tags["year"] = year
    except OSError:
        pass
    return tags


def _probe_with_ffprobe(path: Path) -> dict[str, str]:
    ffprobe_bin = shutil.which("ffprobe")
    if not ffprobe_bin:
        return {}
    try:
        proc = subprocess.run(
            [ffprobe_bin, "-v", "quiet", "-print_format", "json", "-show_format", str(path)],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if proc.returncode != 0 or not proc.stdout.strip():
            return {}
        data = json.loads(proc.stdout)
        fmt = data.get("format", {})
        raw_tags = fmt.get("tags", {}) or {}
        lower_tags = {str(k).lower(): str(v) for k, v in raw_tags.items()}
        result: dict[str, str] = {}
        for key in ("artist", "title", "album"):
            if key in lower_tags and lower_tags[key]:
                result[key] = lower_tags[key]
        if fmt.get("duration"):
            try:
                result["duration"] = f"{float(fmt['duration']):.2f}s"
            except (TypeError, ValueError):
                pass
        if fmt.get("bit_rate"):
            try:
                result["bitrate"] = f"{int(fmt['bit_rate']) // 1000} kbps"
            except (TypeError, ValueError):
                pass
        return result
    except Exception:
        return {}


def main(argv: list[str] | None = None) -> int:
    app = SimpleCLI.newApp("audiotag-cli", "1.0.0").setDescription(
        "Audio File ID3 & Metadata Tag Inspector CLI",
    )
    app.addFlagString("file", "f", "", "Audio file path (MP3, FLAC, M4A, WAV)")
    app.addFlagString("artist", "a", "", "Set artist tag")
    app.addFlagString("title", "t", "", "Set track title tag")
    app.addFlagString("album", "l", "", "Set album name tag")

    if not app.parseCli(argv):
        return 0

    app.banner("AudioTag Metadata Studio", "v1.0.0 - Headless Audio Inspector")

    pos = app.getPositionalArgs()
    file_path = app.getFlagString("file") or (pos[0] if pos else "")
    if not file_path:
        app.warn("Please provide an audio file with -f <file> or as argument.")
        app.printHelp()
        return 0

    meta = cli_sys.fileMetadata(file_path)
    if not meta or meta.isDir:
        app.error(f"Audio file not found: {file_path}")
        return 1

    resolved = Path(meta.path)
    ext = resolved.suffix.lstrip(".").upper() or "AUDIO"
    detected: dict[str, str] = {}
    if ext == "WAV":
        detected.update(_read_wav_info(resolved))
    detected.update(_read_id3v1_tags(resolved))
    ffprobe_info = _probe_with_ffprobe(resolved)
    detected.update(ffprobe_info)

    artist = app.getFlagString("artist") or detected.get("artist") or "Unknown Artist"
    stem = resolved.stem
    title = app.getFlagString("title") or detected.get("title") or stem
    album = app.getFlagString("album") or detected.get("album") or "Unknown Album"
    modified_iso = datetime.fromtimestamp(meta.modifiedTime / 1000.0, tz=timezone.utc).isoformat()

    rows: list[list[str]] = [
        ["File Name", meta.name],
        ["File Size", f"{meta.sizeBytes / (1024 * 1024):.2f} MB"],
        ["Format", ext],
        ["Artist", artist],
        ["Title", title],
        ["Album", album],
    ]
    if "duration" in detected:
        rows.append(["Duration", detected["duration"]])
    elif "Duration" in detected:
        rows.append(["Duration", detected["Duration"]])
    if "Audio Stream" in detected:
        rows.append(["Audio Stream", detected["Audio Stream"]])
    if "bitrate" in detected:
        rows.append(["Bitrate", detected["bitrate"]])
    rows.append(["Last Modified", modified_iso])

    app.table(["Audio Property", "Value"], rows)

    if not shutil.which("ffprobe") and ext not in ("WAV", "MP3"):
        app.info("Tip: install ffmpeg/ffprobe for full FLAC/M4A/OGG tag extraction.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

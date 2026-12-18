#!/usr/bin/env python3
"""Video & Audio Transcoding Preset Pipeline Helper CLI."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

_REPO_ROOT = str(Path(__file__).resolve().parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from py_simplegui.simplecli import SimpleCLI  # noqa: E402

_PRESET_ARGS: dict[str, list[str]] = {
    "mp4": ["-c:v", "libx264", "-preset", "medium", "-crf", "23", "-c:a", "aac"],
    "webm": ["-c:v", "libvpx-vp9", "-crf", "30", "-b:v", "0", "-c:a", "libopus"],
    "mp3": ["-vn", "-c:a", "libmp3lame", "-q:a", "2"],
    "gif": ["-vf", "fps=15,scale=640:-1:flags=lanczos", "-loop", "0"],
    "scale-1080p": ["-vf", "scale=-2:1080", "-c:v", "libx264", "-c:a", "copy"],
}


def main(argv: list[str] | None = None) -> int:
    app = SimpleCLI.newApp("ffmpeg-cli", "1.0.0").setDescription(
        "Video & Audio Transcoding Preset Pipeline Helper",
    )
    app.addFlagString("input", "i", "", "Input media file")
    app.addFlagString(
        "preset",
        "p",
        "mp4",
        "Conversion preset (mp4, webm, mp3, gif, scale-1080p)",
    )
    app.addFlagString("out", "o", "", "Output destination path")
    app.addFlagBool("run", "r", False, "Execute ffmpeg transcode when input and output are provided")

    if not app.parseCli(argv):
        return 0

    app.banner("FFmpeg Media Transcoder CLI", "v1.0.0 - Video Pipeline Builder")

    ffmpeg_bin = shutil.which("ffmpeg")
    engine_label = "FFmpeg not detected in PATH"
    if ffmpeg_bin:
        try:
            proc = subprocess.run([ffmpeg_bin, "-version"], capture_output=True, text=True, timeout=5)
            if proc.returncode == 0 and proc.stdout:
                engine_label = proc.stdout.splitlines()[0].strip()
        except Exception:
            pass

    preset = app.getFlagString("preset") or "mp4"
    input_path = app.getFlagString("input")
    out_path = app.getFlagString("out")
    preset_flags = _PRESET_ARGS.get(preset, _PRESET_ARGS["mp4"])
    cmd_preview = ["ffmpeg", "-i", input_path or "sample.mov", *preset_flags, out_path or f"output.{preset if preset != 'scale-1080p' else 'mp4'}"]

    app.printKv(
        {
            "FFmpeg Engine": engine_label,
            "Selected Preset": preset,
            "Input Target": input_path or "sample.mov",
            "Output Target": out_path or "(preview only)",
            "Command": " ".join(cmd_preview),
        }
    )

    execute_real = app.getFlagBool("run") and bool(input_path) and bool(out_path)
    pipe = app.newPipeline("Media Transcoding Pipeline")

    def _check_input() -> bool:
        if not execute_real:
            return True
        if not Path(input_path).is_file():
            raise FileNotFoundError(f"Input file not found: {input_path}")
        return True

    def _check_engine() -> bool:
        if not execute_real:
            return True
        if not ffmpeg_bin:
            raise RuntimeError("ffmpeg binary not found in PATH. Install ffmpeg to run transcodes.")
        return True

    def _encode() -> bool:
        if not execute_real:
            return True
        assert ffmpeg_bin is not None
        res = subprocess.run(
            [ffmpeg_bin, "-y", "-i", input_path, *preset_flags, out_path],
            capture_output=True,
            text=True,
            timeout=120,
        )
        if res.returncode != 0:
            raise RuntimeError(res.stderr.strip() or f"ffmpeg exited with code {res.returncode}")
        return True

    pipe.addStep("Analyze media container & streams", _check_input)
    pipe.addStep("Configure audio/video codecs", _check_engine)
    pipe.addStep("Encode target container format", _encode)

    ok = pipe.run()
    if not ffmpeg_bin:
        app.warn("Optional dependency 'ffmpeg' is not installed; ran in pipeline preview mode.")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Local AI Audio-to-Text & Subtitle Transcription CLI (`transcribe-cli`).

Cross-platform speech-to-text transcription for audio and video files using
available local ASR backends (`whisper-cli`, `whisper`, `ffmpeg`), outputting
Markdown, plain text, SRT, WebVTT, LRC lyrics, or structured JSON.

Usage:
  python3 cli_apps/transcribe_cli.py [options] <audio_or_video_files...>
"""

from __future__ import annotations

import sys
from pathlib import Path

_REPO_ROOT = str(Path(__file__).resolve().parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

import json
import os
import secrets
import shutil
import struct
import subprocess
import tempfile
import time
from typing import Any, Callable

from py_simplegui.filemanager.fm_core import FmContext, assert_creatable, create_context
from py_simplegui.filemanager.fm_paths import unique_name
from py_simplegui.simplecli import SimpleCLI

SUPPORTED_TRANSCRIBE_FORMATS = ("md", "txt", "srt", "vtt", "lrc", "json")
SUPPORTED_TRANSCRIBE_ENGINES = (
    "auto",
    "python-whisper",
    "whisper-cli",
    "openai-asr",
    "ollama-omni",
    "os-native",
    "companion",
)
TRANSCRIBE_MEDIA_EXTS = (
    "mp3",
    "wav",
    "m4a",
    "m4b",
    "aac",
    "flac",
    "ogg",
    "opus",
    "oga",
    "aiff",
    "aif",
    "wma",
    "webm",
    "amr",
    "caf",
    "mp4",
    "mov",
    "mkv",
    "avi",
    "m4v",
    "ts",
    "mts",
    "flv",
    "3gp",
)


def build_transcribe_cli_app() -> SimpleCLI:
    """Builds the SimpleCLI metadata specification for `transcribe-cli`."""
    app = SimpleCLI.newApp("transcribe-cli", "1.0.0").setDescription(
        "Local AI Audio-to-Text & Subtitle Transcription CLI (Whisper, FFmpeg, SRT/VTT/LRC/MD)"
    )
    app.addFlagBool("status", "d", False, "Inspect ASR engine, FFmpeg, and Whisper readiness")
    app.addFlagString("format", "f", "md", "Transcript output format: md, txt, srt, vtt, lrc, or json")
    app.addFlagString("out", "o", "", "Output file path or directory to save formatted transcript(s)")
    app.addFlagString(
        "engine",
        "e",
        "auto",
        "ASR engine: auto, python-whisper, whisper-cli, openai-asr, ollama-omni, os-native, companion",
    )
    app.addFlagString("model", "m", "", "ASR model identifier (e.g. tiny, base, small)")
    app.addFlagString("lang", "l", "auto", "Language code (e.g. auto, en, es, fr, de, ja, zh)")
    app.addFlagBool("enhance", "", False, "Apply speech enhancement audio filters before transcription")
    app.addFlagBool("summarize", "", False, "Generate summary section when available")
    app.addFlagBool("save", "", False, "Save sidecar transcript file next to each source media file")
    app.addFlagBool("json", "j", False, "Format CLI output as structured JSON")
    return app


def _fmt_subtitle_ts(sec: float, sep: str) -> str:
    total_ms = max(0, int(round(max(0.0, float(sec)) * 1000)))
    ms = total_ms % 1000
    total_sec = total_ms // 1000
    s = total_sec % 60
    total_min = total_sec // 60
    m = total_min % 60
    h = total_min // 60
    return f"{h:02d}:{m:02d}:{s:02d}{sep}{ms:03d}"


def _fmt_lrc_ts(sec: float) -> str:
    total_cs = max(0, int(round(max(0.0, float(sec)) * 100)))
    cs = total_cs % 100
    total_sec = total_cs // 100
    s = total_sec % 60
    m = total_sec // 60
    return f"[{m:02d}:{s:02d}.{cs:02d}]"


def _fmt_duration(sec: float) -> str:
    clean = max(0.0, float(sec))
    mins = int(clean // 60)
    rem = clean - mins * 60
    return f"{mins}m {rem:.1f}s" if mins > 0 else f"{rem:.2f}s"


def _parse_wav_duration(file_path: Path) -> float:
    try:
        if file_path.suffix.lower() != ".wav":
            return 0.0
        buf = file_path.read_bytes()
        if len(buf) < 44 or buf[:4] != b"RIFF" or buf[8:12] != b"WAVE":
            return 0.0
        offset = 12
        byte_rate = 0
        data_size = 0
        while offset + 8 <= len(buf):
            chunk_id = buf[offset : offset + 4]
            size = struct.unpack("<I", buf[offset + 4 : offset + 8])[0]
            if chunk_id == b"fmt " and offset + 20 <= len(buf):
                byte_rate = struct.unpack("<I", buf[offset + 16 : offset + 20])[0]
            elif chunk_id == b"data":
                data_size = size
                break
            offset += 8 + size + (size % 2)
        if byte_rate > 0 and data_size > 0:
            return round(data_size / byte_rate, 3)
    except Exception:
        pass
    return 0.0


def _normalize_segments(segments: list[dict[str, Any]] | None, text: str, duration_sec: float) -> list[dict[str, Any]]:
    if segments:
        out: list[dict[str, Any]] = []
        for seg in segments:
            start = float(seg.get("start") or 0.0)
            end = max(start, float(seg.get("end") or start))
            seg_txt = str(seg.get("text") or "").strip()
            if seg_txt:
                out.append({"start": start, "end": end, "text": seg_txt})
        if out:
            return out
    clean = text.strip()
    if not clean:
        return []
    return [{"start": 0.0, "end": max(0.5, duration_sec), "text": clean}]


def format_transcript_output(source: dict[str, Any], fmt: str) -> str:
    segments = _normalize_segments(source.get("segments"), str(source.get("text") or ""), float(source.get("durationSec") or 0.0))
    if fmt == "txt":
        return str(source.get("text") or "").strip()
    if fmt == "srt":
        if not segments:
            return ""
        return "\n\n".join(
            f"{i + 1}\n{_fmt_subtitle_ts(seg['start'], ',')} --> {_fmt_subtitle_ts(seg['end'], ',')}\n{seg['text']}"
            for i, seg in enumerate(segments)
        ) + "\n"
    if fmt == "vtt":
        body = "\n\n".join(
            f"{_fmt_subtitle_ts(seg['start'], '.')} --> {_fmt_subtitle_ts(seg['end'], '.')}\n{seg['text']}"
            for seg in segments
        )
        return "WEBVTT\n\n" + body + ("\n" if segments else "")
    if fmt == "lrc":
        if not segments:
            return ""
        return "\n".join(f"{_fmt_lrc_ts(seg['start'])}{seg['text']}" for seg in segments) + "\n"
    if fmt == "json":
        return json.dumps(
            {
                "fileName": source["fileName"],
                "engine": source["engine"],
                "model": source["model"],
                "language": source["language"],
                "durationSec": source["durationSec"],
                "text": source["text"],
                "segments": segments,
                "summary": source.get("summary"),
                "actionItems": source.get("actionItems", []),
                "chapters": source.get("chapters", []),
            },
            indent=2,
        )
    # md
    lines = [
        f"# Transcript: {source['fileName']}",
        "",
        f"- **Engine:** {source['engine']}",
        f"- **Model:** {source['model']}",
        f"- **Language:** {source['language']}",
        f"- **Duration:** {_fmt_duration(float(source['durationSec']))}",
    ]
    if source.get("summary"):
        lines.extend(["", "## Summary", "", str(source["summary"])])
    lines.extend(["", "## Transcript", ""])
    if segments:
        for seg in segments:
            lines.append(f"- **[{_fmt_subtitle_ts(seg['start'], '.')}]** {seg['text']}")
    else:
        lines.append(str(source.get("text") or "").strip())
    return "\n".join(lines) + "\n"


def get_transcribe_status(ctx: FmContext) -> dict[str, Any]:
    whisper_cli_path = shutil.which("whisper-cli")
    python_whisper_path = shutil.which("whisper")
    ffmpeg_path = shutil.which("ffmpeg")
    ollama_path = shutil.which("ollama")
    has_whisper_mod = False
    try:
        import importlib.util

        has_whisper_mod = importlib.util.find_spec("whisper") is not None
    except Exception:
        has_whisper_mod = False

    engines = [
        {"id": "whisper-cli", "label": "whisper.cpp CLI", "available": bool(whisper_cli_path)},
        {"id": "python-whisper", "label": "OpenAI Whisper Python CLI", "available": bool(python_whisper_path or has_whisper_mod)},
        {"id": "openai-asr", "label": "OpenAI ASR", "available": bool(os.environ.get("OPENAI_API_KEY"))},
        {"id": "ollama-omni", "label": "Ollama Omni", "available": bool(ollama_path)},
        {"id": "os-native", "label": "OS Native Speech", "available": False},
        {"id": "companion", "label": "Companion ASR", "available": False},
    ]
    rec = "whisper-cli" if whisper_cli_path else ("python-whisper" if (python_whisper_path or has_whisper_mod) else "auto")
    ready = bool(whisper_cli_path or python_whisper_path or has_whisper_mod)
    return {
        "ready": ready,
        "recommendedEngine": rec,
        "recommendedLabel": "Whisper Local ASR" if ready else "No local ASR engine installed (install whisper-cli or openai-whisper)",
        "ffmpegAvailable": bool(ffmpeg_path),
        "ffmpegPath": ffmpeg_path,
        "whisperCliPath": whisper_cli_path,
        "whisperPath": python_whisper_path,
        "ollamaAvailable": bool(ollama_path),
        "asrEnvInstalled": ready,
        "asrEnvPython": sys.executable if has_whisper_mod else None,
        "engines": engines,
        "supportedExtensions": list(TRANSCRIBE_MEDIA_EXTS),
        "supportedFormats": list(SUPPORTED_TRANSCRIBE_FORMATS),
        "models": ["tiny", "base", "small", "medium", "large-v3-turbo"],
        "languages": ["auto", "en", "es", "fr", "de", "ja", "zh", "pt", "it", "ko"],
        "dataDir": ctx.data_dir,
    }


def _write_text_safely(ctx: FmContext, dest_path: Path, content: str) -> None:
    abs_dest = dest_path.resolve()
    parent_dir = abs_dest.parent
    assert_creatable(ctx, str(parent_dir))
    if abs_dest.is_symlink():
        raise RuntimeError(f"Refusing to overwrite symlink: {abs_dest}")
    if abs_dest.is_dir():
        raise RuntimeError(f"Output path is an existing directory: {abs_dest}")
    parent_dir.mkdir(parents=True, exist_ok=True)
    tmp_path = parent_dir / f".{abs_dest.name}.tmp-{os.getpid()}-{secrets.token_hex(4)}"
    try:
        tmp_path.write_text(content, encoding="utf-8")
        os.replace(tmp_path, abs_dest)
    except Exception:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def _transcribe_single_file(
    media_path: Path,
    *,
    engine: str,
    model: str,
    language: str,
    enhance_audio: bool,
) -> dict[str, Any]:
    whisper_cli = shutil.which("whisper-cli")
    python_whisper = shutil.which("whisper")
    ffmpeg = shutil.which("ffmpeg")

    selected_engine = engine
    if selected_engine == "auto":
        if whisper_cli:
            selected_engine = "whisper-cli"
        elif python_whisper:
            selected_engine = "python-whisper"
        else:
            raise RuntimeError(
                "No ASR engine installed. Install `whisper-cli` (whisper.cpp) or `whisper` (openai-whisper), "
                "and optionally `ffmpeg` for non-WAV media."
            )

    if selected_engine == "whisper-cli" and not whisper_cli:
        raise RuntimeError("Requested engine 'whisper-cli' is not installed on PATH.")
    if selected_engine == "python-whisper" and not python_whisper:
        raise RuntimeError("Requested engine 'python-whisper' (`whisper`) is not installed on PATH.")
    if selected_engine not in ("whisper-cli", "python-whisper"):
        raise RuntimeError(f"ASR engine '{selected_engine}' is not configured or unavailable on this system.")

    with tempfile.TemporaryDirectory(prefix="transcribe_cli_") as tmp_dir:
        tmp_root = Path(tmp_dir)
        input_for_asr = media_path
        if (media_path.suffix.lower() != ".wav" or enhance_audio) and ffmpeg:
            converted_wav = tmp_root / "input_16k.wav"
            ff_cmd = [ffmpeg, "-y", "-i", str(media_path), "-ar", "16000", "-ac", "1"]
            if enhance_audio:
                ff_cmd.extend(["-af", "highpass=f=80,lowpass=f=7600,loudnorm"])
            ff_cmd.append(str(converted_wav))
            proc = subprocess.run(ff_cmd, capture_output=True, text=True, timeout=120)
            if proc.returncode == 0 and converted_wav.is_file():
                input_for_asr = converted_wav

        if selected_engine == "whisper-cli":
            out_prefix = tmp_root / "out"
            cmd = [whisper_cli or "whisper-cli", "-f", str(input_for_asr), "-oj", "-of", str(out_prefix)]
            if model:
                cmd.extend(["-m", model])
            if language and language != "auto":
                cmd.extend(["-l", language])
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
            if proc.returncode != 0:
                raise RuntimeError(proc.stderr.strip() or f"whisper-cli exited with {proc.returncode}")
            json_file = Path(f"{out_prefix}.json")
            segments: list[dict[str, Any]] = []
            text = proc.stdout.strip()
            if json_file.is_file():
                data = json.loads(json_file.read_text(encoding="utf-8"))
                for item in data.get("transcription") or []:
                    offsets = item.get("offsets") or {}
                    segments.append(
                        {
                            "start": float(offsets.get("from", 0)) / 1000.0,
                            "end": float(offsets.get("to", 0)) / 1000.0,
                            "text": str(item.get("text") or "").strip(),
                        }
                    )
                text = " ".join(s["text"] for s in segments if s["text"]).strip()
            dur = _parse_wav_duration(input_for_asr)
            return {"engine": "whisper-cli", "model": model or "default", "language": language, "text": text, "segments": segments, "durationSec": dur}

        # python-whisper
        cmd = [python_whisper or "whisper", str(input_for_asr), "--output_format", "json", "--output_dir", str(tmp_root)]
        if model:
            cmd.extend(["--model", model])
        if language and language != "auto":
            cmd.extend(["--language", language])
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        if proc.returncode != 0:
            raise RuntimeError(proc.stderr.strip() or f"whisper exited with {proc.returncode}")
        json_out = tmp_root / f"{input_for_asr.stem}.json"
        segments = []
        text = ""
        detected_lang = language
        if json_out.is_file():
            data = json.loads(json_out.read_text(encoding="utf-8"))
            text = str(data.get("text") or "").strip()
            detected_lang = str(data.get("language") or language)
            for seg in data.get("segments") or []:
                segments.append(
                    {
                        "start": float(seg.get("start") or 0.0),
                        "end": float(seg.get("end") or 0.0),
                        "text": str(seg.get("text") or "").strip(),
                    }
                )
        dur = _parse_wav_duration(input_for_asr)
        return {"engine": "python-whisper", "model": model or "base", "language": detected_lang, "text": text, "segments": segments, "durationSec": dur}


def _print_help(out: Callable[[str], None]) -> None:
    out("🎙️  Audio-to-Text AI & Subtitle Transcription CLI (transcribe-cli)")
    out("   Transcribe audio and video files locally into Markdown, Plain Text, SRT, WebVTT, LRC, or JSON.")
    out("")
    out("USAGE:")
    out("  python3 cli_apps/transcribe_cli.py [options] <audio_or_video...>")
    out("")
    out("OPTIONS:")
    out("  -h, --help                 Show this help message")
    out("  -d, --status               Inspect ASR engines, FFmpeg, Ollama, and Whisper readiness")
    out("  -f, --format <fmt>         Output format: md, txt, srt, vtt, lrc, json (default: md)")
    out("  -o, --out <path>           Write transcript output to file path or directory")
    out("  -e, --engine <id>          Engine: auto, python-whisper, whisper-cli, openai-asr, ollama-omni, os-native, companion")
    out("  -m, --model <name>         ASR model name (e.g. tiny, base, small)")
    out("  -l, --lang <code>          Spoken language code (e.g. auto, en, es, fr, de, ja, zh)")
    out("      --enhance              Apply speech enhancement audio filters before transcription")
    out("      --summarize            Generate AI summary when available")
    out("      --save                 Save sidecar transcript file next to each source file")
    out("  -j, --json                 Output structured JSON result to stdout")


def _print_status_table(out: Callable[[str], None], status: dict[str, Any]) -> None:
    out("🎙️  Audio-to-Text AI (ASR) — System Status")
    out("─" * 68)
    out(f"  Readiness:          {'✅ Ready' if status['ready'] else '⚠️ Setup Needed'}")
    out(f"  Recommended Engine: {status['recommendedLabel']} ({status['recommendedEngine']})")
    ffmpeg_msg = f"✅ {status['ffmpegPath']}" if status["ffmpegAvailable"] else "⚠️ Not found (PCM .wav supported natively)"
    asr_py_msg = f"✅ {status['asrEnvPython']}" if status["asrEnvInstalled"] else "⚪ Not installed"
    out(f"  FFmpeg Transcoder:  {ffmpeg_msg}")
    out(f"  Ollama AI Summary:  {'✅ Available' if status['ollamaAvailable'] else '⚪ Offline'}")
    out(f"  Local ASR Python:   {asr_py_msg}")
    out(f"  Output Formats:     {', '.join(f.upper() for f in status['supportedFormats'])}")
    out(f"  Media Extensions:   {', '.join(status['supportedExtensions'])}")
    out("  Engines:")
    for eng in status["engines"]:
        badge = "✓" if eng["available"] else "✗"
        out(f"    [{badge}] {eng['id'].ljust(16)} {eng['label']}")


def _infer_format_from_out(out_flag: str) -> str | None:
    trimmed = out_flag.strip()
    if not trimmed or trimmed.endswith(("/", "\\")):
        return None
    ext = Path(trimmed).suffix.lstrip(".").lower()
    return ext if ext in SUPPORTED_TRANSCRIBE_FORMATS else None


def run_transcribe_cli(
    argv: list[str] | None = None,
    *,
    stdout_fn: Callable[[str], None] | None = None,
    stderr_fn: Callable[[str], None] | None = None,
    cwd: str | None = None,
) -> int:
    raw_args = list(argv) if argv is not None else sys.argv[1:]
    out = stdout_fn or print
    err = stderr_fn or (lambda msg: print(msg, file=sys.stderr))
    work_dir = Path(cwd).resolve() if cwd else Path.cwd().resolve()

    help_flag = False
    status_flag = False
    fmt_flag: str | None = None
    out_path = ""
    engine = "auto"
    model = ""
    language = "auto"
    enhance_audio = False
    summarize = False
    save_sidecar = False
    json_flag = False
    raw_inputs: list[str] = []
    ctx_opts: dict[str, Any] = {}
    stop_flags = False

    try:
        i = 0
        while i < len(raw_args):
            arg = raw_args[i]
            if stop_flags:
                raw_inputs.append(arg)
                i += 1
                continue
            if arg == "--":
                stop_flags = True
                i += 1
                continue
            if arg.startswith("--") and "=" in arg:
                flag, inline_val = arg.split("=", 1)
            else:
                flag, inline_val = arg, None

            def next_val() -> str:
                nonlocal i
                if inline_val is not None:
                    return inline_val
                if i + 1 >= len(raw_args):
                    raise ValueError(f"Flag {flag} requires a value.")
                i += 1
                return raw_args[i]

            if flag in ("--help", "-h"):
                help_flag = True
            elif flag in ("--status", "-d"):
                status_flag = True
            elif flag in ("--format", "-f"):
                val = next_val().strip().lower()
                if val not in SUPPORTED_TRANSCRIBE_FORMATS:
                    raise ValueError(f'Unsupported format "{val}". Choose from: {", ".join(SUPPORTED_TRANSCRIBE_FORMATS)}.')
                fmt_flag = val
            elif flag in ("--out", "-o", "--output"):
                out_path = next_val().strip()
                if not out_path:
                    raise ValueError(f"Flag {flag} requires a non-empty output path.")
            elif flag in ("--engine", "-e"):
                val = next_val().strip().lower()
                if val not in SUPPORTED_TRANSCRIBE_ENGINES:
                    raise ValueError(f'Unsupported engine "{val}". Choose from: {", ".join(SUPPORTED_TRANSCRIBE_ENGINES)}.')
                engine = val
            elif flag in ("--model", "-m"):
                model = next_val().strip()
                if not model:
                    raise ValueError(f"Flag {flag} requires a non-empty model name.")
            elif flag in ("--lang", "--language", "-l"):
                language = next_val().strip()
                if not language:
                    raise ValueError(f"Flag {flag} requires a language code.")
            elif flag == "--enhance":
                enhance_audio = True
            elif flag == "--summarize":
                summarize = True
            elif flag == "--save":
                save_sidecar = True
            elif flag in ("--json", "-j"):
                json_flag = True
            elif flag == "--home":
                ctx_opts["home"] = next_val()
            elif flag == "--data-dir":
                ctx_opts["data_dir"] = next_val()
            elif flag == "--tool-dirs":
                ctx_opts["tool_dirs"] = [x for x in next_val().split(os.pathsep) if x]
            elif arg.startswith("-"):
                raise ValueError(f'Unknown option "{arg}". Run with --help for usage.')
            else:
                raw_inputs.append(arg)
            i += 1
    except Exception as exc:
        err(f"❌ Error: {exc}")
        return 1

    if help_flag:
        _print_help(out)
        return 0

    ctx = create_context(**ctx_opts)

    try:
        if status_flag:
            status = get_transcribe_status(ctx)
            if json_flag:
                out(json.dumps({"ok": True, **status}, indent=2))
            else:
                _print_status_table(out, status)
            return 0

        if not raw_inputs:
            err("❌ No input audio or video file specified. Pass one or more file paths or run with --help.")
            return 1

        resolved_paths: list[Path] = []
        for raw in raw_inputs:
            p = Path(raw).expanduser()
            abs_p = p if p.is_absolute() else (work_dir / p).resolve()
            if not abs_p.exists():
                err(f"❌ Input file not found: {abs_p}")
                return 1
            if not abs_p.is_file():
                err(f"❌ Input path is not a file: {abs_p}")
                return 1
            resolved_paths.append(abs_p)

        target_fmt = fmt_flag or (_infer_format_from_out(out_path) if out_path else None) or "md"
        results: list[dict[str, Any]] = []

        for abs_p in resolved_paths:
            started = time.monotonic()
            asr = _transcribe_single_file(
                abs_p,
                engine=engine,
                model=model,
                language=language,
                enhance_audio=enhance_audio,
            )
            dur = float(asr.get("durationSec") or 0.0)
            if not dur and asr["segments"]:
                dur = max(float(s.get("end") or 0.0) for s in asr["segments"])
            text = str(asr.get("text") or "").strip()
            segments = _normalize_segments(asr.get("segments"), text, dur)
            summary = f"Transcript of {abs_p.name} ({len(text.split())} words)." if summarize and text else None
            formatted = format_transcript_output(
                {
                    "fileName": abs_p.name,
                    "engine": asr["engine"],
                    "model": asr["model"],
                    "language": asr["language"],
                    "durationSec": dur,
                    "text": text,
                    "segments": segments,
                    "summary": summary,
                },
                target_fmt,
            )
            saved_path: str | None = None
            if save_sidecar:
                parent_dir = abs_p.parent
                candidate = unique_name(f"{abs_p.stem}.{target_fmt}", lambda c: (parent_dir / c).exists())
                dest = parent_dir / candidate
                _write_text_safely(ctx, dest, formatted)
                saved_path = str(dest)

            results.append(
                {
                    "sourcePath": str(abs_p),
                    "fileName": abs_p.name,
                    "engine": asr["engine"],
                    "model": asr["model"],
                    "language": asr["language"],
                    "durationSec": dur,
                    "elapsedMs": max(1, int((time.monotonic() - started) * 1000)),
                    "wordCount": len(text.split()) if text else 0,
                    "text": text,
                    "segments": segments,
                    "formatted": formatted,
                    "format": target_fmt,
                    "summary": summary,
                    "actionItems": [],
                    "chapters": [],
                    "savedPath": saved_path,
                }
            )

        written_paths: list[str] = []
        if out_path and results:
            resolved_out = (work_dir / out_path).resolve()
            looks_like_dir = (
                out_path.endswith(("/", "\\"))
                or (resolved_out.exists() and resolved_out.is_dir())
                or len(results) > 1
            )
            if not looks_like_dir:
                _write_text_safely(ctx, resolved_out, results[0]["formatted"])
                results[0]["savedPath"] = str(resolved_out)
                written_paths.append(str(resolved_out))
            else:
                if resolved_out.is_symlink():
                    raise RuntimeError(f"Refusing to write into symlink directory: {resolved_out}")
                if resolved_out.exists() and not resolved_out.is_dir():
                    raise RuntimeError(f'Cannot write {len(results)} transcripts to file path "{resolved_out}".')
                assert_creatable(ctx, str(resolved_out))
                resolved_out.mkdir(parents=True, exist_ok=True)
                used: set[str] = set()
                for r in results:
                    stem = Path(r["sourcePath"]).stem or "transcript"
                    base_name = f"{stem}.{r['format']}"
                    fname = (
                        unique_name(base_name, lambda c: c in used or (resolved_out / c).exists())
                        if base_name in used
                        else base_name
                    )
                    used.add(fname)
                    dest = resolved_out / fname
                    _write_text_safely(ctx, dest, r["formatted"])
                    r["savedPath"] = str(dest)
                    written_paths.append(str(dest))

        if json_flag:
            payload: dict[str, Any] = {
                "ok": True,
                "count": len(results),
                "format": target_fmt,
                "results": results,
            }
            if len(results) == 1:
                payload["result"] = results[0]
            if len(written_paths) == 1:
                payload["outputPath"] = written_paths[0]
            elif len(written_paths) > 1:
                payload["outputPaths"] = written_paths
            out(json.dumps(payload, indent=2))
            return 0

        if out_path:
            for r in results:
                out(f"✅ Saved {r['format'].upper()} transcript: {r['savedPath']} ({r['wordCount']} words, {r['engine']})")
            return 0

        if len(results) == 1:
            out(results[0]["formatted"])
            return 0

        for r in results:
            out(f"=== {r['fileName']} ===\n{r['formatted']}")
        return 0
    except Exception as exc:
        err(f"❌ Error: {exc}")
        return 1


def main(argv: list[str] | None = None) -> int:
    return run_transcribe_cli(argv)


if __name__ == "__main__":
    raise SystemExit(main())

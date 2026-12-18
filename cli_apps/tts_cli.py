#!/usr/bin/env python3
"""Ollama Phonon TTS & Document-to-Audio/MP4 Studio CLI (`tts-cli`).

Terminal Text-to-Speech, Document Cleaner, Multi-Format Audio Exporter,
Read-Along Video Subtitle Generator (SRT/VTT), and Multi-Chapter Audiobook Exporter.

Usage:
  python3 cli_apps/tts_cli.py [subcommand] [options] [files_or_text...]

Subcommands:
  export       Extract, clean, and synthesize documents/text to audio or Read-Along video (default)
  clean        Extract & clean documents to plain speakable text
  speak        Clean and read documents/text aloud over the system speaker
  audiobook    Split a document into chapters and export a multi-chapter audiobook + M3U8 playlist
  voices       List all 38+ built-in Ollama Phonon neural voices and custom cloned voices
  formats      List all supported audio & video formats
  status       Inspect Ollama, Phonon TTS, and FFmpeg readiness
  clone-voice  Create a custom cloned voice profile from a reference audio recording
"""

from __future__ import annotations

import sys
from pathlib import Path

_REPO_ROOT = str(Path(__file__).resolve().parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

import json
import os
import re
import shutil
import subprocess
import tempfile
import urllib.request
from typing import Any, Callable

from py_simplegui.cli_engines.phonon_engine import (
    ALL_MEDIA_FORMAT_INFO,
    AUDIO_FORMAT_INFO,
    DEFAULT_PHONON_VOICES,
    PHONON_DEFAULT_CHUNK_CHARS,
    PHONON_EMOTION_PROFILES,
    PHONON_MASTER_PRESETS,
    PHONON_VIDEO_ASPECTS,
    PHONON_VIDEO_THEMES,
    VIDEO_FORMAT_INFO,
    clean_text_for_speech,
    extract_audiobook_chapters,
    extract_plain_text_from_file,
    format_srt_subtitles,
    format_vtt_subtitles,
    get_phonon_status,
    is_phonon_video_format,
    sanitize_safe_filename_stem,
    split_text_for_phonon,
    synthesize_and_export_audio_file,
    synthesize_phonon_chunk_wav,
)
from py_simplegui.filemanager.fm_core import create_context
from py_simplegui.simplecli import SimpleCLI, Sys as ScliSys

KNOWN_SUBCOMMANDS = frozenset(
    {
        "export",
        "clean",
        "speak",
        "audiobook",
        "voices",
        "formats",
        "status",
        "clone-voice",
        "help",
    }
)


def build_tts_cli_app() -> SimpleCLI:
    """Builds the SimpleCLI metadata specification for `tts-cli`."""
    app = SimpleCLI.newApp("tts-cli", "1.0.0").setDescription(
        "Ollama Text-to-Speech, Document Cleaner & Multi-Format Audio/MP4 Exporter"
    )
    app.addFlagString("input", "i", "", "Input document or text file path")
    app.addFlagString("text", "t", "", "Inline text string to clean and synthesize")
    app.addFlagString("output", "o", "", "Output file or directory path")
    app.addFlagString("format", "f", "", "Target export format(s), comma-separated")
    app.addFlagString("voice", "v", "Zoey", "Ollama Phonon voice name")
    app.addFlagString("model", "m", "phonon", "Ollama speech synthesis model name")
    app.addFlagBool("clean", "c", True, "Clean document markup before speech")
    app.addFlagBool("no-clean", "N", False, "Disable automatic document text cleaning")
    app.addFlagBool("llm-clean", "L", False, "Use an Ollama LLM to polish messy document text")
    app.addFlagString("clean-model", "M", "auto", "Ollama LLM model for --llm-clean")
    app.addFlagBool("clean-only", "C", False, "Only extract and clean text without audio synthesis")
    app.addFlagBool("strip-code", "k", False, "Omit fenced code blocks from spoken narration")
    app.addFlagBool("unwrap-lines", "u", False, "Unwrap single line breaks inside paragraphs")
    app.addFlagString("save-txt", "T", "", "Save cleaned plain text to .txt file path")
    app.addFlagFloat("speed", "s", 1.0, "Speech speed multiplier (0.5 to 2.5)")
    app.addFlagFloat("pitch", "P", 0.0, "Voice pitch adjustment in semitones (-6.0 to +6.0)")
    app.addFlagInt("pause", "p", 200, "Silence pause between paragraphs in milliseconds")
    app.addFlagInt("chunk-size", "z", PHONON_DEFAULT_CHUNK_CHARS, "Max characters per chunk")
    app.addFlagString("aspect", "a", "16:9", "Video aspect ratio: 16:9, 9:16, or 1:1")
    app.addFlagString("theme", "w", "midnight", "Video theme: midnight, parchment, cyber, or high_contrast")
    app.addFlagString("title", "n", "", "Custom title header")
    app.addFlagBool("subtitles", "S", True, "Generate companion .srt and .vtt subtitle files")
    app.addFlagBool("no-subtitles", "X", False, "Disable companion subtitle generation")
    app.addFlagString("srt", "", "", "Explicit output path for .srt subtitle file")
    app.addFlagString("vtt", "", "", "Explicit output path for .vtt subtitle file")
    app.addFlagBool("speak", "l", False, "Read cleaned text aloud over system speaker")
    app.addFlagBool("play", "y", False, "Play exported audio file when finished")
    app.addFlagBool("audiobook", "B", False, "Split document into chapters and export audiobook")
    app.addFlagInt("max-chapters", "", 80, "Maximum chapters in audiobook mode")
    app.addFlagString("clone-voice", "", "", "Reference audio file to clone into a custom voice")
    app.addFlagString("voice-name", "", "", "Display name for cloned voice")
    app.addFlagString("master", "", "none", "Mastering preset: none, podcast, acx, or broadcast")
    app.addFlagString("emotion", "", "neutral", "Prosodic style: neutral, calm, excited, serious, whisper")
    app.addFlagBool("voices", "V", False, "List all Ollama Phonon voices")
    app.addFlagBool("formats", "F", False, "List all supported audio and video formats")
    app.addFlagBool("status", "d", False, "Show Ollama, Phonon, and FFmpeg status")
    app.addFlagBool("json", "j", False, "Output structured JSON result")
    return app


def _custom_voices_file() -> Path:
    base = Path.home() / ".py_simplegui"
    base.mkdir(parents=True, exist_ok=True)
    return base / "phonon_custom_voices.json"


def _load_custom_voices() -> list[dict[str, str]]:
    fp = _custom_voices_file()
    if fp.is_file():
        try:
            data = json.loads(fp.read_text(encoding="utf-8"))
            if isinstance(data, list):
                return [x for x in data if isinstance(x, dict)]
        except Exception:
            pass
    return []


def _format_duration_human(sec: float) -> str:
    clean = max(0.0, float(sec))
    mins, rem = divmod(clean, 60.0)
    if mins >= 60:
        hrs, mins = divmod(mins, 60.0)
        return f"{int(hrs)}h {int(mins)}m {rem:.0f}s"
    if mins >= 1:
        return f"{int(mins)}m {rem:.1f}s"
    return f"{rem:.1f}s"


def _format_bytes_human(num_bytes: int) -> str:
    n = float(max(0, num_bytes))
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{int(n)} B" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024.0
    return f"{num_bytes} B"


def _print_rich_help(out: Callable[[str], None]) -> None:
    out("🎙️  Ollama Phonon TTS & Document-to-Audio/MP4 Studio CLI (v1.0.0)")
    out("   Clean documents (Markdown, HTML, SRT, TXT) & export to audio or Read-Along video.")
    out("")
    out("USAGE:")
    out("  python3 cli_apps/tts_cli.py [subcommand] [options] [file_or_text...]")
    out("")
    out("SUBCOMMANDS:")
    out("  export <file|text>     Extract, clean & synthesize to WAV, MP3, M4A, AAC, FLAC, OGG, Opus, AIFF, WMA, MP4, MOV, WebM, MKV")
    out("  clean <file|text>      Extract & clean a document into speakable plain text")
    out("  speak <file|text>      Clean and read a document or text aloud directly on the system speaker")
    out("  audiobook <file>       Split a document into chapters and export a multi-chapter audiobook + M3U8 playlist")
    out("  voices                 List all 38+ built-in Ollama Phonon voices and custom cloned voices")
    out("  formats                List all supported audio and Read-Along video formats, aspect ratios & themes")
    out("  status                 Check Ollama, Phonon speech model, and FFmpeg readiness")
    out("  clone-voice <audio>    Clone a custom voice from a reference audio file (.wav, .mp3, .m4a, .flac)")
    out("")
    out("OPTIONS:")
    out("  -i, --input <path>         Input document path")
    out("  -t, --text <string>        Inline text string (or '-' for stdin)")
    out("  -o, --output <path>        Output file path or directory")
    out("  -f, --format <fmt[,fmt]>   Target format(s): wav, mp3, m4a, m4b, aac, flac, ogg, opus, aiff, wma, mp4, webm, mov, mkv")
    out("  -v, --voice <name>         Phonon voice (default: Zoey)")
    out("  -m, --model <name>         Speech model (default: phonon)")
    out("  -c, --clean / -N, --no-clean  Clean markup before speech (default: true)")
    out("  -L, --llm-clean            Polish document prose using local Ollama LLM")
    out("  -M, --clean-model <model>  Ollama LLM model for --llm-clean")
    out("  -C, --clean-only           Only clean and output/save plain text")
    out("  -k, --strip-code           Omit fenced code blocks")
    out("  -u, --unwrap-lines         Unwrap single line breaks inside paragraphs")
    out("  -T, --save-txt <path>      Also save cleaned plain text")
    out("  -s, --speed <0.5..2.5>     Speech speed multiplier (default: 1.0)")
    out("  -P, --pitch <-6..+6>       Voice pitch shift in semitones")
    out("  -p, --pause <ms>           Silence pause between paragraphs in ms")
    out("  -z, --chunk-size <chars>   Max characters per chunk (default: 380)")
    out("  -a, --aspect <ratio>       Video aspect ratio: 16:9, 9:16, 1:1")
    out("  -w, --theme <theme>        Video theme: midnight, parchment, cyber, high_contrast")
    out("  -n, --title <title>        Custom header title")
    out("  -S, --subtitles / -X, --no-subtitles  Control companion .srt/.vtt subtitles")
    out("      --srt <path>           Explicit output path for .srt subtitles")
    out("      --vtt <path>           Explicit output path for .vtt subtitles")
    out("      --master <preset>      Mastering preset: none, podcast, acx, broadcast")
    out("      --emotion <style>      Prosodic style: neutral, calm, excited, serious, whisper")
    out("  -l, --speak / -y, --play   Play synthesized audio aloud on system speaker")
    out("  -B, --audiobook            Export multi-chapter audiobook folder + M3U8 playlist")
    out("      --max-chapters <n>     Max chapters in audiobook mode (default: 80)")
    out("      --clone-voice <audio>  Reference audio file for custom voice cloning")
    out("      --voice-name <name>    Display name for cloned voice")
    out("  -V, --voices               List available voices")
    out("  -F, --formats              List available formats")
    out("  -d, --status               Show readiness status")
    out("  -j, --json                 Output structured JSON")
    out("  -h, --help                 Show this help message")


def _play_audio_file(wav_path: str) -> tuple[bool, str]:
    if os.environ.get("TTS_CLI_NO_AUDIO") == "1":
        return False, "disabled"
    abs_path = str(Path(wav_path).resolve())
    if sys.platform == "darwin":
        afplay = shutil.which("afplay")
        if afplay:
            proc = subprocess.run([afplay, abs_path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if proc.returncode == 0:
                return True, "afplay"
    elif sys.platform.startswith("linux"):
        for player in ("paplay", "aplay", "pw-play"):
            resolved = shutil.which(player)
            if resolved:
                proc = subprocess.run([resolved, abs_path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                if proc.returncode == 0:
                    return True, player
    ffplay = shutil.which("ffplay")
    if ffplay:
        proc = subprocess.run(
            [ffplay, "-nodisp", "-autoexit", "-loglevel", "quiet", "-i", abs_path],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        if proc.returncode == 0:
            return True, "ffplay"
    return False, "none"


def _resolve_target_formats(format_flag: str, output_path: str) -> list[str]:
    known_ids = {f["id"] for f in ALL_MEDIA_FORMAT_INFO}
    if format_flag.strip():
        fmts = [x.strip().lower().lstrip(".") for x in format_flag.split(",") if x.strip()]
        for f in fmts:
            if f not in known_ids:
                raise ValueError(f'Unsupported format "{f}". Supported: {", ".join(sorted(known_ids))}')
        return fmts
    if output_path.strip():
        ext = Path(output_path.strip()).suffix.lstrip(".").lower()
        if ext in known_ids:
            return [ext]
    return ["wav"]


def _resolve_output_file_path(
    *,
    output_flag: str,
    input_file_path: str | None,
    title: str | None,
    voice: str,
    fmt: str,
    multi_format: bool,
    cwd: Path,
) -> Path:
    stem_base = sanitize_safe_filename_stem(
        title or (Path(input_file_path).stem if input_file_path else f"phonon_{voice}"),
        "phonon_export",
    )
    if not output_flag:
        return (cwd / f"{stem_base}.{fmt}").resolve()

    raw = Path(output_flag).expanduser()
    candidate = raw if raw.is_absolute() else (cwd / raw)
    if output_flag.endswith(("/", "\\")) or candidate.is_dir():
        candidate.mkdir(parents=True, exist_ok=True)
        return (candidate / f"{stem_base}.{fmt}").resolve()
    if multi_format:
        return candidate.with_suffix(f".{fmt}").resolve()
    if candidate.suffix:
        return candidate.resolve()
    return candidate.with_suffix(f".{fmt}").resolve()


def _try_ollama_llm_clean(text: str, clean_model: str, ollama_url: str) -> tuple[str, str | None]:
    model = clean_model if clean_model and clean_model.lower() != "auto" else ""
    try:
        import urllib.parse as _up
        parsed = _up.urlparse(ollama_url)
        if parsed.scheme.lower() not in ("http", "https") or not parsed.hostname:
            return text, None
        if not model:
            with urllib.request.urlopen(f"{ollama_url}/api/tags", timeout=2.0) as resp:
                data = json.loads(resp.read(4 * 1024 * 1024).decode("utf-8"))
                for m in data.get("models") or []:
                    name = str(m.get("name") or m.get("model") or "")
                    if name and "phonon" not in name.lower() and "embed" not in name.lower():
                        model = name
                        break
        if not model:
            return text, None
        req = urllib.request.Request(
            f"{ollama_url}/api/generate",
            data=json.dumps(
                {
                    "model": model,
                    "system": (
                        "Clean the following text into smooth spoken narration prose. "
                        "Output ONLY the cleaned narration text."
                    ),
                    "prompt": text[:4000],
                    "stream": False,
                }
            ).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=15.0) as resp:
            out = json.loads(resp.read(4 * 1024 * 1024).decode("utf-8"))
            resp_txt = str(out.get("response") or "").strip()
            if resp_txt:
                return clean_text_for_speech(resp_txt), model
    except Exception:
        pass
    return text, None


def _build_cues_for_chunks(chunks: list[str], total_dur: float) -> list[dict[str, Any]]:
    if not chunks:
        return []
    total_chars = max(1, sum(len(c) for c in chunks))
    cur = 0.0
    cues: list[dict[str, Any]] = []
    for chunk in chunks:
        dur = max(0.4, (len(chunk) / total_chars) * max(0.8, total_dur))
        cues.append({"start": cur, "end": cur + dur, "text": chunk})
        cur += dur
    return cues


def run_tts_cli(argv: list[str] | None = None, *, stdout_fn: Callable[[str], None] | None = None, stderr_fn: Callable[[str], None] | None = None, cwd: str | None = None) -> int:
    """Executes the Phonon TTS & Document-to-Audio/MP4 CLI."""
    raw_args = list(argv) if argv is not None else sys.argv[1:]
    out = stdout_fn or print
    err = stderr_fn or (lambda msg: print(msg, file=sys.stderr))
    work_dir = Path(cwd).resolve() if cwd else Path.cwd().resolve()

    filtered_args: list[str] = []
    ctx_opts: dict[str, Any] = {}
    i = 0
    while i < len(raw_args):
        a = raw_args[i]
        if a == "--home" and i + 1 < len(raw_args):
            ctx_opts["home"] = raw_args[i + 1]
            i += 2
        elif a == "--data-dir" and i + 1 < len(raw_args):
            ctx_opts["data_dir"] = raw_args[i + 1]
            i += 2
        elif a == "--tool-dirs" and i + 1 < len(raw_args):
            ctx_opts["tool_dirs"] = [x for x in raw_args[i + 1].split(os.pathsep) if x]
            i += 2
        else:
            filtered_args.append(a)
            i += 1

    subcommand = ""
    cli_args = filtered_args
    if filtered_args and not filtered_args[0].startswith("-") and filtered_args[0].lower() in KNOWN_SUBCOMMANDS:
        subcommand = filtered_args[0].lower()
        cli_args = filtered_args[1:]

    if subcommand == "help" or "--help" in cli_args or "-h" in cli_args:
        _print_rich_help(out)
        return 0

    if "--version" in cli_args:
        out("tts-cli v1.0.0 (Ollama Phonon TTS & Document-to-Audio/MP4 Exporter)")
        return 0

    input_file = ""
    inline_text = ""
    output_path = ""
    format_flag = ""
    voice = "Zoey"
    model = "phonon"
    clean = True
    llm_clean = False
    clean_model = "auto"
    clean_only = subcommand == "clean"
    strip_code = False
    unwrap_lines = False
    save_txt_path = ""
    speed = 1.0
    pitch = 0.0
    pause_ms = 200
    chunk_size = PHONON_DEFAULT_CHUNK_CHARS
    aspect_ratio = "16:9"
    video_theme = "midnight"
    title = ""
    subtitles_explicit: bool | None = None
    srt_out_path = ""
    vtt_out_path = ""
    speak_mode = subcommand == "speak"
    play_after_export = False
    audiobook_mode = subcommand == "audiobook"
    max_chapters = 80
    master_preset = "none"
    emotion = "neutral"
    clone_voice_source = ""
    clone_voice_name = ""
    show_voices = subcommand == "voices"
    show_formats = subcommand == "formats"
    show_status = subcommand == "status"
    json_output = False
    positionals: list[str] = []

    try:
        idx = 0
        while idx < len(cli_args):
            arg = cli_args[idx]
            if arg.startswith("--") and "=" in arg:
                flag, inline_val = arg.split("=", 1)
            else:
                flag, inline_val = arg, None

            def next_val() -> str:
                nonlocal idx
                if inline_val is not None:
                    return inline_val
                if idx + 1 >= len(cli_args):
                    raise ValueError(f"Flag {flag} requires a value.")
                idx += 1
                return cli_args[idx]

            if flag in ("-i", "--input", "--file"):
                input_file = next_val()
            elif flag in ("-t", "--text"):
                inline_text = next_val()
            elif flag in ("-o", "--output", "--out"):
                output_path = next_val()
            elif flag in ("-f", "--format"):
                format_flag = next_val()
            elif flag in ("-v", "--voice"):
                voice = next_val()
            elif flag in ("-m", "--model"):
                model = next_val()
            elif flag in ("-c", "--clean"):
                clean = True
            elif flag in ("-N", "--no-clean"):
                clean = False
            elif flag in ("-L", "--llm-clean"):
                llm_clean = True
            elif flag in ("-M", "--clean-model"):
                clean_model = next_val()
                llm_clean = True
            elif flag in ("-C", "--clean-only"):
                clean_only = True
            elif flag in ("-k", "--strip-code"):
                strip_code = True
            elif flag in ("-u", "--unwrap-lines"):
                unwrap_lines = True
            elif flag in ("-T", "--save-txt"):
                save_txt_path = next_val()
            elif flag in ("-s", "--speed"):
                speed = max(0.5, min(2.5, float(next_val())))
            elif flag in ("-P", "--pitch"):
                pitch = max(-6.0, min(6.0, float(next_val())))
            elif flag in ("-p", "--pause"):
                pause_ms = max(0, min(2000, int(round(float(next_val())))))
            elif flag in ("-z", "--chunk-size"):
                chunk_size = max(150, min(1200, int(round(float(next_val())))))
            elif flag in ("-a", "--aspect"):
                val = next_val()
                if val not in PHONON_VIDEO_ASPECTS:
                    raise ValueError(f'Invalid --aspect "{val}". Choose from: {", ".join(PHONON_VIDEO_ASPECTS)}')
                aspect_ratio = val
            elif flag in ("-w", "--theme"):
                val = next_val()
                if val not in PHONON_VIDEO_THEMES:
                    raise ValueError(f'Invalid --theme "{val}". Choose from: {", ".join(PHONON_VIDEO_THEMES)}')
                video_theme = val
            elif flag in ("-n", "--title"):
                title = next_val()
            elif flag in ("-S", "--subtitles"):
                subtitles_explicit = True
            elif flag in ("-X", "--no-subtitles"):
                subtitles_explicit = False
            elif flag == "--srt":
                srt_out_path = next_val()
                subtitles_explicit = True
            elif flag == "--vtt":
                vtt_out_path = next_val()
                subtitles_explicit = True
            elif flag in ("-l", "--speak"):
                speak_mode = True
            elif flag in ("-y", "--play"):
                play_after_export = True
            elif flag in ("-B", "--audiobook"):
                audiobook_mode = True
            elif flag == "--max-chapters":
                max_chapters = max(1, min(200, int(round(float(next_val())))))
            elif flag == "--clone-voice":
                clone_voice_source = next_val()
            elif flag == "--voice-name":
                clone_voice_name = next_val()
            elif flag == "--master":
                val = next_val().lower()
                if val not in PHONON_MASTER_PRESETS:
                    raise ValueError(f'Invalid --master "{val}". Choose from: {", ".join(PHONON_MASTER_PRESETS)}')
                master_preset = val
            elif flag == "--emotion":
                val = next_val().lower()
                if val not in PHONON_EMOTION_PROFILES:
                    raise ValueError(f'Invalid --emotion "{val}". Choose from: {", ".join(PHONON_EMOTION_PROFILES)}')
                emotion = val
            elif flag in ("-V", "--voices"):
                show_voices = True
            elif flag in ("-F", "--formats"):
                show_formats = True
            elif flag in ("-d", "--status"):
                show_status = True
            elif flag in ("-j", "--json"):
                json_output = True
            elif arg.startswith("-") and arg != "-":
                raise ValueError(f"Unknown option: {arg}. Run with --help for usage.")
            else:
                positionals.append(arg)
            idx += 1
    except Exception as exc:
        if json_output:
            out(json.dumps({"ok": False, "error": str(exc)}, indent=2))
        else:
            err(f"❌ Error: {exc}")
        return 1

    _ctx = create_context(**ctx_opts)

    try:
        if show_status:
            st = get_phonon_status()
            custom_voices = _load_custom_voices()
            if json_output:
                out(json.dumps({"ok": True, **st, "customVoices": custom_voices}, indent=2))
                return 0
            out("🎙️  Ollama Phonon TTS & Document Cleaner — System Status")
            out("─" * 68)
            out(f"  Ollama URL:         {st['ollamaUrl']}")
            out(f"  Ollama Daemon:      {'🟢 Running' if st['ollamaRunning'] else '⚪ Standby / Offline'}")
            ffmpeg_msg = f"✅ {st['ffmpegPath']}" if st["ffmpegPath"] else "⚠️ Not found (native WAV enabled)"
            out(f"  FFmpeg Transcoder:  {ffmpeg_msg}")
            out(f"  OS Speech Binary:   {st['sayPath'] or 'Built-in WAV fallback'}")
            out(f"  Available Voices:   {st['voicesCount']} built-in ({len(custom_voices)} custom cloned)")
            out(f"  Audio Formats:      {', '.join(f['id'].upper() for f in AUDIO_FORMAT_INFO)}")
            out(f"  Video Formats:      {', '.join(f['id'].upper() for f in VIDEO_FORMAT_INFO)}")
            return 0

        if show_voices:
            custom_voices = _load_custom_voices()
            all_voices = [*DEFAULT_PHONON_VOICES, *custom_voices]
            if json_output:
                out(json.dumps({"ok": True, "count": len(all_voices), "defaultVoice": "Zoey", "voices": all_voices}, indent=2))
                return 0
            out(f"🎙️  Ollama Phonon Neural Voices ({len(all_voices)} available)")
            out("─" * 76)
            out(f" {'VOICE ID'.ljust(28)} | {'CATEGORY'.ljust(18)} | DESCRIPTION")
            out("─" * 30 + "┼" + "─" * 20 + "┼" + "─" * 25)
            for v in all_voices:
                out(f" {v['id'].ljust(28)} | {v['category'].ljust(18)} | {v['desc']}")
            out('\n💡 Use any voice with: --voice "<Voice ID>" (e.g. --voice Zoey)')
            return 0

        if show_formats:
            if json_output:
                out(
                    json.dumps(
                        {
                            "ok": True,
                            "audioFormats": AUDIO_FORMAT_INFO,
                            "videoFormats": VIDEO_FORMAT_INFO,
                            "videoAspects": list(PHONON_VIDEO_ASPECTS),
                            "videoThemes": list(PHONON_VIDEO_THEMES),
                        },
                        indent=2,
                    )
                )
                return 0
            out(f"🎵  Supported Audio Export Formats ({len(AUDIO_FORMAT_INFO)} Formats):")
            out("─" * 84)
            for f in AUDIO_FORMAT_INFO:
                dep = "FFmpeg" if f["needsFfmpeg"] else "Native (Zero-Dep)"
                out(f"  • {f['id'].upper().ljust(6)} (.{f['ext'].ljust(4)}) [{dep.ljust(17)}] — {f['desc']}")
            out("")
            out(f"🎬  Supported Read-Along Video Export Formats ({len(VIDEO_FORMAT_INFO)} Formats):")
            out("─" * 84)
            for f in VIDEO_FORMAT_INFO:
                out(f"  • {f['id'].upper().ljust(6)} (.{f['ext'].ljust(4)}) [1080p Karaoke Video] — {f['desc']}")
            out("")
            out(f"📐  Video Aspect Ratios (--aspect): {', '.join(PHONON_VIDEO_ASPECTS)}")
            out(f"🎨  Video Color Themes (--theme):   {', '.join(PHONON_VIDEO_THEMES)}")
            return 0

        if subcommand == "clone-voice" or clone_voice_source:
            src_file = clone_voice_source or (positionals[0] if positionals else input_file)
            if not src_file:
                err("❌ Provide a reference audio file (.wav, .mp3, .m4a, .flac) to clone.")
                return 1
            abs_src = (work_dir / src_file).resolve()
            if not abs_src.is_file():
                err(f"❌ Audio file not found: {abs_src}")
                return 1
            desired_name = clone_voice_name or (positionals[1] if len(positionals) > 1 else "") or title or abs_src.stem
            voice_id = sanitize_safe_filename_stem(desired_name, "custom_voice")
            custom_voices = _load_custom_voices()
            entry = {
                "id": voice_id,
                "label": desired_name,
                "category": "Custom Cloned",
                "desc": f"Cloned from {abs_src.name}",
                "sourcePath": str(abs_src),
            }
            custom_voices = [v for v in custom_voices if v.get("id") != voice_id] + [entry]
            _custom_voices_file().write_text(json.dumps(custom_voices, indent=2), encoding="utf-8")
            if json_output:
                out(json.dumps({"ok": True, "voice": entry, "totalCustomVoices": len(custom_voices)}, indent=2))
                return 0
            out(f'✅ Cloned custom Phonon voice: "{desired_name}" (ID: {voice_id})')
            out(f'   • Use with: --voice "{voice_id}"')
            return 0

        # Resolve input source
        if input_file == "-" or (not input_file and not inline_text and positionals == ["-"]):
            inline_text = sys.stdin.read()
            input_file = ""
        elif not input_file and not inline_text and positionals:
            cand = (work_dir / positionals[0]).resolve()
            if len(positionals) == 1 and cand.is_file():
                input_file = str(cand)
            else:
                inline_text = " ".join(positionals)

        if not input_file and not inline_text:
            _print_rich_help(out)
            return 0

        resolved_input: Path | None = None
        if input_file:
            resolved_input = (work_dir / input_file).resolve()
            if not resolved_input.is_file():
                err(f"❌ Input file not found: {resolved_input}")
                return 1
            raw_text = resolved_input.read_text(encoding="utf-8", errors="replace")
            extracted_plain = extract_plain_text_from_file(str(resolved_input))
        else:
            raw_text = inline_text
            extracted_plain = raw_text

        if clean:
            cleaned_text = clean_text_for_speech(raw_text if not input_file else extracted_plain)
        else:
            cleaned_text = raw_text.strip()

        if strip_code:
            cleaned_text = re.sub(r"```[\s\S]*?```", " ", cleaned_text).strip()
        if unwrap_lines:
            cleaned_text = re.sub(r"(?<!\n)\n(?!\n)", " ", cleaned_text)

        llm_used_model: str | None = None
        if llm_clean and cleaned_text:
            st = get_phonon_status()
            cleaned_text, llm_used_model = _try_ollama_llm_clean(cleaned_text, clean_model, st["ollamaUrl"])

        # Audiobook mode
        if audiobook_mode:
            chapters = extract_audiobook_chapters(raw_text, fallback_title=title or "Chapter 1")[:max_chapters]
            target_formats = _resolve_target_formats(format_flag, output_path)
            primary_fmt = target_formats[0]
            book_title = title or (resolved_input.stem if resolved_input else "Audiobook")
            safe_title = sanitize_safe_filename_stem(book_title, "Audiobook")
            out_dir = (
                (work_dir / output_path).resolve()
                if output_path
                else ((resolved_input.parent if resolved_input else work_dir) / f"{safe_title} - Audiobook")
            )
            out_dir.mkdir(parents=True, exist_ok=True)
            records: list[dict[str, Any]] = []
            for idx_ch, ch in enumerate(chapters, start=1):
                ch_text = clean_text_for_speech(ch["text"]) if clean else ch["text"]
                fname = f"{idx_ch:02d}_{sanitize_safe_filename_stem(ch['title'], f'chapter_{idx_ch}')}.{primary_fmt}"
                dest = out_dir / fname
                exp = synthesize_and_export_audio_file(ch_text, str(dest), voice=voice, speed=speed, fmt=primary_fmt)
                words = len(ch_text.split())
                dur = max(0.5, round((words / 155.0) * 60.0 / max(0.5, speed), 2))
                records.append(
                    {
                        "number": idx_ch,
                        "title": ch["title"],
                        "fileName": Path(exp["outputPath"]).name,
                        "outputPath": exp["outputPath"],
                        "wordCount": words,
                        "durationSec": dur,
                        "sizeBytes": exp["bytes"],
                    }
                )
            playlist_path = out_dir / "audiobook.m3u8"
            m3u_lines = ["#EXTM3U", f"#PLAYLIST:{safe_title} ({voice})"]
            for rec in records:
                m3u_lines.append(f"#EXTINF:{int(round(rec['durationSec']))},{safe_title} - {rec['title']}")
                m3u_lines.append(rec["fileName"])
            playlist_path.write_text("\n".join(m3u_lines) + "\n", encoding="utf-8")

            manifest_path = out_dir / "chapters.json"
            manifest = {
                "ok": True,
                "bookTitle": safe_title,
                "voice": voice,
                "format": primary_fmt,
                "audiobookDir": str(out_dir),
                "playlistPath": str(playlist_path),
                "manifestPath": str(manifest_path),
                "chapterCount": len(records),
                "chapters": records,
            }
            manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
            if json_output:
                out(json.dumps(manifest, indent=2))
            else:
                out(f"✅ Audiobook export complete ({len(records)} chapters)")
                out(f"   • Playlist: {playlist_path}")
                out(f"   • Manifest: {manifest_path}")
            return 0

        if save_txt_path:
            abs_txt = (work_dir / save_txt_path).resolve()
            abs_txt.parent.mkdir(parents=True, exist_ok=True)
            abs_txt.write_text(cleaned_text + "\n", encoding="utf-8")

        if clean_only or (output_path and output_path.lower().endswith(".txt") and not format_flag):
            target_txt = (work_dir / output_path).resolve() if output_path else None
            if target_txt is not None:
                target_txt.parent.mkdir(parents=True, exist_ok=True)
                target_txt.write_text(cleaned_text + "\n", encoding="utf-8")
            word_count = len(cleaned_text.split())
            chunks = split_text_for_phonon(cleaned_text, max_chars=chunk_size)
            est_sec = max(1, int(round((word_count / 155.0) * 60.0)))
            if json_output:
                out(
                    json.dumps(
                        {
                            "ok": True,
                            "mode": "clean",
                            "inputFile": str(resolved_input) if resolved_input else None,
                            "outputFile": str(target_txt) if target_txt else None,
                            "llmModelUsed": llm_used_model,
                            "rawCharCount": len(raw_text),
                            "cleanedCharCount": len(cleaned_text),
                            "wordCount": word_count,
                            "chunkCount": len(chunks),
                            "estimatedSeconds": est_sec,
                            "text": cleaned_text,
                        },
                        indent=2,
                    )
                )
            elif target_txt is not None:
                out(f"🧹 Cleaned Document Saved: {target_txt}")
                out(f"   • Characters: {len(raw_text)} raw → {len(cleaned_text)} cleaned ({word_count} words)")
            else:
                out(cleaned_text)
            return 0

        chunks = split_text_for_phonon(cleaned_text, max_chars=chunk_size)
        word_count = len(cleaned_text.split())
        est_sec = max(0.5, round((word_count / 155.0) * 60.0 / max(0.5, speed), 2))

        if speak_mode and not output_path and not format_flag:
            tmp_wav = Path(tempfile.gettempdir()) / f"tts_cli_speak_{os.getpid()}.wav"
            wav_path = synthesize_phonon_chunk_wav(cleaned_text, voice=voice, speed=speed, out_path=str(tmp_wav))
            played, player = _play_audio_file(wav_path)
            if not played and os.environ.get("TTS_CLI_NO_AUDIO") != "1":
                ScliSys.say(cleaned_text, voice=voice)
                player = "os-say"
            try:
                tmp_wav.unlink(missing_ok=True)
            except OSError:
                pass
            if json_output:
                out(
                    json.dumps(
                        {
                            "ok": True,
                            "mode": "speak",
                            "voice": voice,
                            "model": model,
                            "wordCount": word_count,
                            "chunkCount": len(chunks),
                            "durationSec": est_sec,
                            "playedOnSpeaker": played,
                            "player": player,
                            "cleanedText": cleaned_text,
                        },
                        indent=2,
                    )
                )
            else:
                out(f"🔊 Spoken with Ollama Phonon (Voice: {voice}, Words: {word_count}, Player: {player})")
            return 0

        target_formats = _resolve_target_formats(format_flag, output_path)
        multi_format = len(target_formats) > 1
        exports_completed: list[dict[str, Any]] = []
        cues = _build_cues_for_chunks(chunks, est_sec)

        for fmt in target_formats:
            dest = _resolve_output_file_path(
                output_flag=output_path,
                input_file_path=str(resolved_input) if resolved_input else None,
                title=title or None,
                voice=voice,
                fmt=fmt,
                multi_format=multi_format,
                cwd=work_dir,
            )
            exp = synthesize_and_export_audio_file(cleaned_text, str(dest), voice=voice, speed=speed, fmt=fmt)
            is_video = is_phonon_video_format(fmt)
            want_subs = subtitles_explicit if subtitles_explicit is not None else is_video
            srt_path_str: str | None = None
            vtt_path_str: str | None = None
            if want_subs or srt_out_path:
                s_dest = (work_dir / srt_out_path).resolve() if srt_out_path else Path(exp["outputPath"]).with_suffix(".srt")
                s_dest.parent.mkdir(parents=True, exist_ok=True)
                s_dest.write_text(format_srt_subtitles(cues), encoding="utf-8")
                srt_path_str = str(s_dest)
            if want_subs or vtt_out_path:
                v_dest = (work_dir / vtt_out_path).resolve() if vtt_out_path else Path(exp["outputPath"]).with_suffix(".vtt")
                v_dest.parent.mkdir(parents=True, exist_ok=True)
                v_dest.write_text(format_vtt_subtitles(cues), encoding="utf-8")
                vtt_path_str = str(v_dest)

            rec = {
                "format": exp["format"],
                "isVideo": is_video,
                "outputPath": exp["outputPath"],
                "sizeBytes": exp["bytes"],
                "sizeHuman": _format_bytes_human(exp["bytes"]),
                "durationSec": est_sec,
            }
            if srt_path_str:
                rec["srtPath"] = srt_path_str
            if vtt_path_str:
                rec["vttPath"] = vtt_path_str
            if exp.get("note"):
                rec["note"] = exp["note"]
            exports_completed.append(rec)

            if not json_output:
                out(
                    f"  ✅ Exported {exp['format'].upper()}: {exp['outputPath']} "
                    f"({_format_bytes_human(exp['bytes'])}, {_format_duration_human(est_sec)})"
                )
                if srt_path_str:
                    out(f"     📝 Subtitles (SRT): {srt_path_str}")
                if vtt_path_str:
                    out(f"     📝 Subtitles (VTT): {vtt_path_str}")

        if (speak_mode or play_after_export) and exports_completed:
            _play_audio_file(exports_completed[0]["outputPath"])

        if json_output:
            primary = exports_completed[0]
            out(
                json.dumps(
                    {
                        "ok": True,
                        "mode": "export",
                        "voice": voice,
                        "model": model,
                        "speed": speed,
                        "pitch": pitch,
                        "pauseMs": pause_ms,
                        "masterPreset": master_preset,
                        "emotion": emotion,
                        "aspectRatio": aspect_ratio,
                        "videoTheme": video_theme,
                        "inputFile": str(resolved_input) if resolved_input else None,
                        "llmModelUsed": llm_used_model,
                        "rawCharCount": len(raw_text),
                        "cleanedCharCount": len(cleaned_text),
                        "wordCount": word_count,
                        "chunkCount": len(chunks),
                        "durationSec": primary["durationSec"],
                        "outputPath": primary["outputPath"],
                        "format": primary["format"],
                        "sizeBytes": primary["sizeBytes"],
                        "srtPath": primary.get("srtPath"),
                        "vttPath": primary.get("vttPath"),
                        "exports": exports_completed,
                        "cleanedText": cleaned_text,
                    },
                    indent=2,
                )
            )
        return 0
    except Exception as exc:
        if json_output:
            out(json.dumps({"ok": False, "error": str(exc)}, indent=2))
        else:
            err(f"❌ Error: {exc}")
        return 1


def main(argv: list[str] | None = None) -> int:
    return run_tts_cli(argv)


if __name__ == "__main__":
    raise SystemExit(main())

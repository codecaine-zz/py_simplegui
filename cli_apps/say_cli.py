#!/usr/bin/env python3
"""Text-to-Speech & Ollama Document-to-Audio/MP4 CLI (`say-cli`).

Supports both quick inline speech synthesis (`--text "..." --voice Zoey`) and full
Ollama Phonon document cleaning + multi-format audio/MP4 export by delegating to `tts_cli`.
"""

from __future__ import annotations

import sys
from pathlib import Path

_REPO_ROOT = str(Path(__file__).resolve().parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from py_simplegui.cli_engines.phonon_engine import DEFAULT_PHONON_VOICES
from py_simplegui.simplecli import SimpleCLI, Sys as ScliSys

try:
    from cli_apps.tts_cli import run_tts_cli
except ImportError:
    from tts_cli import run_tts_cli

PHONON_VOICE_SET = {v["id"].lower() for v in DEFAULT_PHONON_VOICES}

ADVANCED_TTS_FLAGS = {
    "export",
    "clean",
    "speak",
    "audiobook",
    "voices",
    "formats",
    "status",
    "clone-voice",
    "-i",
    "--input",
    "--file",
    "-o",
    "--output",
    "--out",
    "-f",
    "--format",
    "-L",
    "--llm-clean",
    "-M",
    "--clean-model",
    "-C",
    "--clean-only",
    "-V",
    "--voices",
    "-F",
    "--formats",
    "-d",
    "--status",
    "-B",
    "--audiobook",
    "--master",
    "--emotion",
    "--clone-voice",
    "--srt",
    "--vtt",
    "-a",
    "--aspect",
    "-w",
    "--theme",
    "-j",
    "--json",
}

SAY_CLI_SUBCOMMANDS = {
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

SAY_CLI_EXPORT_MODE_FLAGS = {
    "-o",
    "--output",
    "-f",
    "--format",
    "--clean-only",
    "--audiobook",
    "--clone-voice",
    "--srt",
    "--vtt",
    "-a",
    "--aspect",
    "-w",
    "--theme",
}


def build_say_cli_app() -> SimpleCLI:
    app = SimpleCLI.newApp("say-cli", "1.0.0").setDescription(
        "Ollama Phonon & Native Text-to-Speech Synthesis, Document Cleaner & Audio/MP4 Exporter"
    )
    app.addFlagString("text", "t", "", "Speech text to read or export")
    app.addFlagString("input", "i", "", "Input document path to clean and synthesize")
    app.addFlagString("output", "o", "", "Output audio or Read-Along video file path")
    app.addFlagString("format", "f", "", "Target export format (wav, mp3, m4a, flac, opus, mp4, ...)")
    app.addFlagString("voice", "v", "Zoey", "Voice name (Phonon voice like Zoey, Easton, Freya, or OS voice like Samantha)")
    app.addFlagBool("llm-clean", "L", False, "Use an Ollama LLM to polish messy document text")
    app.addFlagBool("clean-only", "C", False, "Clean document text without audio synthesis")
    app.addFlagBool("voices", "V", False, "List all 38+ Ollama Phonon neural voices")
    app.addFlagBool("formats", "F", False, "List all supported audio and Read-Along video formats")
    app.addFlagBool("status", "d", False, "Check Ollama, Phonon TTS, and FFmpeg readiness")
    app.addFlagBool("json", "j", False, "Output structured JSON result")
    return app


def resolve_say_cli_delegated_args(raw_args: list[str], cwd: str | None = None) -> list[str] | None:
    """Resolves delegated `tts_cli` argv when invoked with advanced flags or a file path."""
    work_dir = Path(cwd).resolve() if cwd else Path.cwd().resolve()
    has_advanced = any((a.split("=", 1)[0] in ADVANCED_TTS_FLAGS) for a in raw_args)
    first_non_flag = next((a for a in raw_args if not a.startswith("-")), None)
    has_subcommand = bool(first_non_flag and first_non_flag.lower() in SAY_CLI_SUBCOMMANDS)
    positional_is_file = bool(
        first_non_flag and not has_subcommand and (work_dir / first_non_flag).is_file()
    )
    if not has_advanced and not positional_is_file and not has_subcommand:
        return None
    has_export_flag = any((a.split("=", 1)[0] in SAY_CLI_EXPORT_MODE_FLAGS) for a in raw_args)
    if not has_subcommand and not has_export_flag and not positional_is_file:
        return ["speak", *raw_args]
    return raw_args


def main(argv: list[str] | None = None) -> int:
    raw_args = list(argv) if argv is not None else sys.argv[1:]
    app = build_say_cli_app()

    if any(a in ("-h", "--help") for a in raw_args):
        app.printHelp()
        return 0

    delegated = resolve_say_cli_delegated_args(raw_args)
    if delegated is not None:
        return run_tts_cli(delegated)

    if not app.parseCli(raw_args):
        return 0

    app.banner("Text-to-Speech Voice Engine", "v1.0.0 — Ollama Phonon & OS Speech")
    pos = app.getPositionalArgs()
    text = app.getFlagString("text") or " ".join(pos) or "Hello from Py SimpleCLI!"
    voice = app.getFlagString("voice") or "Samantha"

    if voice.lower() in PHONON_VOICE_SET:
        code = run_tts_cli(["speak", "--text", text, "--voice", voice])
        if code != 0:
            return code
    else:
        ScliSys.say(text, voice)
    app.success(f'Speaking: "{text}"')
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

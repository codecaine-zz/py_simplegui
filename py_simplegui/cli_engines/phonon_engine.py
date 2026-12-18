"""Phonon TTS, document cleaning, subtitle formatting, and status helpers (`tts_cli`, `say_cli`)."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from ..filemanager.fm_ai_media import _clean_doc_text, _synthesize_wav, get_cached_audio_file

DEFAULT_PHONON_VOICES: list[dict[str, str]] = [
    {"id": "Zoey", "label": "Zoey", "category": "Conversational", "desc": "Clear, warm everyday voice (Default)"},
    {"id": "default", "label": "Default", "category": "Conversational", "desc": "Standard balanced Phonon reference voice"},
    {"id": "Alfie", "label": "Alfie", "category": "Conversational", "desc": "Friendly, upbeat conversational voice"},
    {"id": "Bryony", "label": "Bryony", "category": "Conversational", "desc": "Crisp, articulate studio voice"},
    {"id": "Delia", "label": "Delia", "category": "Conversational", "desc": "Smooth, expressive reading voice"},
    {"id": "Easton", "label": "Easton", "category": "Conversational", "desc": "Calm, modern conversational voice"},
    {"id": "Edwin", "label": "Edwin", "category": "Narrator", "desc": "Measured, classic audiobook narrator"},
    {"id": "Elodie-Rose", "label": "Elodie-Rose", "category": "Narrator", "desc": "Gentle, poised storytelling voice"},
    {"id": "Everly", "label": "Everly", "category": "Conversational", "desc": "Bright, natural speaking voice"},
    {"id": "Freya", "label": "Freya", "category": "Narrator", "desc": "Rich, steady narrative voice"},
    {"id": "Hadley", "label": "Hadley", "category": "Conversational", "desc": "Relaxed, clear reading voice"},
    {"id": "Harper", "label": "Harper", "category": "Conversational", "desc": "Direct, engaging modern voice"},
    {"id": "Hugh", "label": "Hugh", "category": "Narrator", "desc": "Deep, composed documentary narrator"},
    {"id": "Imogen", "label": "Imogen", "category": "Narrator", "desc": "Polished, expressive literary voice"},
    {"id": "Juniper", "label": "Juniper", "category": "Conversational", "desc": "Lively, warm conversational voice"},
    {"id": "Lottie", "label": "Lottie", "category": "Conversational", "desc": "Friendly, natural voice"},
    {"id": "Maeve", "label": "Maeve", "category": "Narrator", "desc": "Crisp, poised documentary voice"},
    {"id": "Micah", "label": "Micah", "category": "Conversational", "desc": "Clear, relaxed modern voice"},
    {"id": "Miles", "label": "Miles", "category": "Narrator", "desc": "Grounded, resonant narrator"},
    {"id": "Pippa", "label": "Pippa", "category": "Conversational", "desc": "Bright, friendly voice"},
    {"id": "Preston", "label": "Preston", "category": "Narrator", "desc": "Rich, authoritative voice"},
    {"id": "Russell", "label": "Russell", "category": "Narrator", "desc": "Warm baritone storyteller"},
    {"id": "Spencer", "label": "Spencer", "category": "Conversational", "desc": "Measured, articulate speaker"},
    {"id": "Teddy", "label": "Teddy", "category": "Conversational", "desc": "Casual, approachable voice"},
    {"id": "Toby", "label": "Toby", "category": "Conversational", "desc": "Youthful, energetic voice"},
    {"id": "Trevor", "label": "Trevor", "category": "Narrator", "desc": "Steady, expressive narrator"},
    {"id": "Captain Silas Blackwater", "label": "Captain Silas Blackwater", "category": "Character", "desc": "Grizzled sea-captain character voice"},
    {"id": "Fairy Godmother", "label": "Fairy Godmother", "category": "Character", "desc": "Whimsical storybook character voice"},
    {"id": "Fennick the Young Elf", "label": "Fennick the Young Elf", "category": "Character", "desc": "Nimble fantasy character voice"},
    {"id": "Grub the Ogre", "label": "Grub the Ogre", "category": "Character", "desc": "Gruff booming fantasy voice"},
    {"id": "Master Aldric", "label": "Master Aldric", "category": "Character", "desc": "Wise elder sage voice"},
    {"id": "Morwenna of the Deep", "label": "Morwenna of the Deep", "category": "Character", "desc": "Mystical deep-toned voice"},
    {"id": "Old Mortlake", "label": "Old Mortlake", "category": "Character", "desc": "Weathered storyteller character"},
    {"id": "Sir Bramwell", "label": "Sir Bramwell", "category": "Character", "desc": "Noble knight character voice"},
    {"id": "The Snow Queen", "label": "The Snow Queen", "category": "Character", "desc": "Regal, crystalline fantasy voice"},
    {"id": "The Thing Under the Stairs", "label": "The Thing Under the Stairs", "category": "Character", "desc": "Eerie whispered character voice"},
    {"id": "Vyrmathrax the Ancient", "label": "Vyrmathrax the Ancient", "category": "Character", "desc": "Ancient dragonic character voice"},
    {"id": "Azgorath", "label": "Azgorath", "category": "Character", "desc": "Dark resonant fantasy voice"},
]

AUDIO_FORMAT_INFO: list[dict[str, Any]] = [
    {"id": "wav", "label": "WAV (24 kHz PCM — Native)", "ext": "wav", "mime": "audio/wav", "needsFfmpeg": False, "isVideo": False, "desc": "Uncompressed studio-grade WAV directly from Phonon."},
    {"id": "mp3", "label": "MP3 (Universal Audio)", "ext": "mp3", "mime": "audio/mpeg", "needsFfmpeg": True, "isVideo": False, "desc": "Compact MP3 audio file (uses ffmpeg)."},
    {"id": "m4a", "label": "M4A / AAC (Apple & Podcast)", "ext": "m4a", "mime": "audio/mp4", "needsFfmpeg": True, "isVideo": False, "desc": "AAC audio in M4A container (uses ffmpeg)."},
    {"id": "m4b", "label": "M4B (Chaptered Audiobook)", "ext": "m4b", "mime": "audio/mp4", "needsFfmpeg": True, "isVideo": False, "desc": "Chaptered audiobook container (uses ffmpeg)."},
    {"id": "aac", "label": "AAC (Raw ADTS Stream)", "ext": "aac", "mime": "audio/aac", "needsFfmpeg": True, "isVideo": False, "desc": "Advanced Audio Coding stream (uses ffmpeg)."},
    {"id": "flac", "label": "FLAC (Lossless Compressed)", "ext": "flac", "mime": "audio/flac", "needsFfmpeg": True, "isVideo": False, "desc": "Lossless compressed audio (uses ffmpeg)."},
    {"id": "ogg", "label": "OGG Vorbis", "ext": "ogg", "mime": "audio/ogg", "needsFfmpeg": True, "isVideo": False, "desc": "Open-source Ogg Vorbis audio (uses ffmpeg)."},
    {"id": "opus", "label": "Opus (Low-Bitrate Speech)", "ext": "opus", "mime": "audio/opus", "needsFfmpeg": True, "isVideo": False, "desc": "High-efficiency Opus audio (uses ffmpeg)."},
    {"id": "aiff", "label": "AIFF (Apple Uncompressed)", "ext": "aiff", "mime": "audio/aiff", "needsFfmpeg": True, "isVideo": False, "desc": "Audio Interchange File Format (uses ffmpeg)."},
    {"id": "wma", "label": "WMA (Windows Media Audio)", "ext": "wma", "mime": "audio/x-ms-wma", "needsFfmpeg": True, "isVideo": False, "desc": "Windows Media Audio (uses ffmpeg)."},
]

VIDEO_FORMAT_INFO: list[dict[str, Any]] = [
    {"id": "mp4", "label": "MP4 Read-Along Video", "ext": "mp4", "mime": "video/mp4", "needsFfmpeg": True, "isVideo": True, "desc": "1080p MP4 Read-Along Video with karaoke subtitles."},
    {"id": "webm", "label": "WebM Read-Along Video", "ext": "webm", "mime": "video/webm", "needsFfmpeg": True, "isVideo": True, "desc": "VP9/Opus Read-Along Video."},
    {"id": "mov", "label": "MOV QuickTime Read-Along Video", "ext": "mov", "mime": "video/quicktime", "needsFfmpeg": True, "isVideo": True, "desc": "Apple QuickTime MOV Read-Along Video."},
    {"id": "mkv", "label": "MKV Matroska Read-Along Video", "ext": "mkv", "mime": "video/x-matroska", "needsFfmpeg": True, "isVideo": True, "desc": "Archival MKV Read-Along Video."},
]

ALL_MEDIA_FORMAT_INFO = [*AUDIO_FORMAT_INFO, *VIDEO_FORMAT_INFO]
PHONON_VIDEO_THEMES = ("midnight", "parchment", "cyber", "high_contrast")
PHONON_VIDEO_ASPECTS = ("16:9", "9:16", "1:1")
PHONON_EMOTION_PROFILES = ("neutral", "calm", "excited", "serious", "whisper")
PHONON_MASTER_PRESETS = ("none", "podcast", "acx", "broadcast")
PHONON_DEFAULT_CHUNK_CHARS = 380


def is_phonon_video_format(fmt: str) -> bool:
    return fmt.lower() in {f["id"] for f in VIDEO_FORMAT_INFO}


def sanitize_safe_filename_stem(raw: str, fallback: str = "phonon_export") -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", (raw or "").strip()).strip("._-")
    return cleaned or fallback


def expand_technical_and_numeric_for_speech(text: str) -> str:
    s = str(text or "")
    s = re.sub(r"\bAPI\b", "A P I", s)
    s = re.sub(r"\bCLI\b", "C L I", s)
    s = re.sub(r"\bJSON\b", "jay-son", s)
    s = re.sub(r"\bURL\b", "U R L", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def clean_text_for_speech(raw: str, *, expand_technical: bool = True) -> str:
    cleaned = _clean_doc_text(raw)
    if expand_technical:
        cleaned = expand_technical_and_numeric_for_speech(cleaned)
    return cleaned


def split_text_for_phonon(text: str, max_chars: int = PHONON_DEFAULT_CHUNK_CHARS) -> list[str]:
    sentences = re.split(r"(?<=[.!?])\s+", text.strip())
    chunks: list[str] = []
    cur = ""
    for sent in sentences:
        if not sent:
            continue
        if len(cur) + len(sent) + 1 <= max_chars:
            cur = f"{cur} {sent}".strip()
        else:
            if cur:
                chunks.append(cur)
            if len(sent) <= max_chars:
                cur = sent
            else:
                words = sent.split()
                cur = ""
                for w in words:
                    if len(cur) + len(w) + 1 <= max_chars:
                        cur = f"{cur} {w}".strip()
                    else:
                        if cur:
                            chunks.append(cur)
                        cur = w
    if cur:
        chunks.append(cur)
    return chunks or ([text] if text.strip() else [])


def extract_plain_text_from_file(file_path: str) -> str:
    p = Path(file_path).expanduser().resolve()
    raw = p.read_text(encoding="utf-8", errors="replace")
    if p.suffix.lower() in (".html", ".htm"):
        raw = re.sub(r"<[^>]+>", " ", raw)
    return clean_text_for_speech(raw, expand_technical=False)


def extract_audiobook_chapters(text: str, fallback_title: str = "Chapter 1") -> list[dict[str, str]]:
    lines = text.splitlines()
    chapters: list[dict[str, str]] = []
    cur_title = fallback_title
    cur_lines: list[str] = []
    chapter_re = re.compile(r"^(?:#{1,3}\s+|chapter\s+\d+[:.\s-]*)(.+)$", re.I)
    for line in lines:
        m = chapter_re.match(line.strip())
        if m:
            if cur_lines:
                chapters.append({"title": cur_title, "text": "\n".join(cur_lines).strip()})
                cur_lines = []
            cur_title = m.group(1).strip() or line.strip()
        else:
            cur_lines.append(line)
    if cur_lines or not chapters:
        chapters.append({"title": cur_title, "text": "\n".join(cur_lines).strip()})
    return [c for c in chapters if c["text"]]


def _fmt_ts(sec: float, vtt: bool = False) -> str:
    ms = int(round(max(0.0, sec) * 1000))
    h, rem = divmod(ms, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    sep = "." if vtt else ","
    return f"{h:02d}:{m:02d}:{s:02d}{sep}{ms:03d}"


def format_srt_subtitles(cues: list[dict[str, Any]]) -> str:
    blocks = []
    for idx, c in enumerate(cues, start=1):
        blocks.append(f"{idx}\n{_fmt_ts(c['start'])} --> {_fmt_ts(c['end'])}\n{c['text']}\n")
    return "\n".join(blocks)


def format_vtt_subtitles(cues: list[dict[str, Any]]) -> str:
    blocks = ["WEBVTT\n"]
    for c in cues:
        blocks.append(f"{_fmt_ts(c['start'], vtt=True)} --> {_fmt_ts(c['end'], vtt=True)}\n{c['text']}\n")
    return "\n".join(blocks)


def get_phonon_status() -> dict[str, Any]:
    ollama_url = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
    parsed = urllib.parse.urlparse(ollama_url)
    ollama_up = False
    if parsed.scheme.lower() in ("http", "https") and parsed.hostname:
        try:
            with urllib.request.urlopen(f"{ollama_url}/api/tags", timeout=1.0) as resp:
                ollama_up = resp.status == 200
        except Exception:
            ollama_up = False
    return {
        "ollamaUrl": ollama_url,
        "ollamaRunning": ollama_up,
        "ffmpegPath": shutil.which("ffmpeg"),
        "sayPath": shutil.which("say") or shutil.which("espeak"),
        "voicesCount": len(DEFAULT_PHONON_VOICES),
    }


def synthesize_phonon_chunk_wav(text: str, voice: str = "Zoey", speed: float = 1.0, out_path: str | None = None) -> str:
    aid_or_path = _synthesize_wav(text, voice=voice, speed=speed)
    cached = get_cached_audio_file(aid_or_path)
    wav_path = cached[0] if cached else aid_or_path
    if out_path:
        dest = Path(out_path).expanduser().resolve()
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(wav_path, dest)
        return str(dest)
    return wav_path


def synthesize_and_export_audio_file(
    text: str,
    out_path: str,
    *,
    voice: str = "Zoey",
    speed: float = 1.0,
    fmt: str | None = None,
) -> dict[str, Any]:
    dest = Path(out_path).expanduser().resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    target_fmt = (fmt or dest.suffix.lstrip(".") or "wav").lower()
    wav_path = synthesize_phonon_chunk_wav(text, voice=voice, speed=speed)
    if target_fmt == "wav":
        shutil.copy2(wav_path, dest)
        return {"outputPath": str(dest), "format": "wav", "bytes": dest.stat().st_size}
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        fallback = dest.with_suffix(".wav")
        shutil.copy2(wav_path, fallback)
        return {
            "outputPath": str(fallback),
            "format": "wav",
            "bytes": fallback.stat().st_size,
            "note": "ffmpeg not found; exported native WAV instead",
        }
    subprocess.run([ffmpeg, "-y", "-i", wav_path, str(dest)], capture_output=True, timeout=60, check=True)
    return {"outputPath": str(dest), "format": target_fmt, "bytes": dest.stat().st_size}

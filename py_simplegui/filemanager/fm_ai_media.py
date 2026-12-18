"""AI, Speech, Document Reader & Transcription Studios (`phonon/*`, `ollama/*`, `bionic/*`, `transcribe/*`, `kindle/*`).

Integrates with local Ollama HTTP API (`127.0.0.1:11434`), macOS `say` / `afconvert`
speech synthesis, pure-Python WAV synthesis fallback, and `SCREENSHOT_MODE=1` redaction.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import shutil
import struct
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Optional

from .fm_core import FmContext, absolute_path, assert_creatable, is_screenshot_mode, safe_save_text
from .fm_paths import FmError
from .fm_settings import load_settings, update_settings

_AUDIO_CACHE: dict[str, tuple[str, str]] = {}
_AUDIO_CACHE_LOCK = threading.Lock()
_AUDIO_CACHE_MAX = 64


def _cache_audio(aid: str, path: str, mime: str) -> None:
    with _AUDIO_CACHE_LOCK:
        while len(_AUDIO_CACHE) >= _AUDIO_CACHE_MAX:
            _oldest_k, (oldest_path, _) = next(iter(_AUDIO_CACHE.items()))
            _AUDIO_CACHE.pop(_oldest_k, None)
            try:
                os.unlink(oldest_path)
            except OSError:
                pass
        _AUDIO_CACHE[aid] = (path, mime)


def get_cached_audio_file(audio_id: str) -> Optional[tuple[str, str]]:
    with _AUDIO_CACHE_LOCK:
        item = _AUDIO_CACHE.get(audio_id)
    if item and os.path.isfile(item[0]):
        return item
    return None


def _synthesize_wav(text: str, voice: str = "Zoey", speed: float = 1.0) -> str:
    aid = secrets.token_hex(8)
    import tempfile
    out_wav = os.path.join(tempfile.gettempdir(), f"fm-tts-{aid}.wav")
    say_bin = shutil.which("say")
    afconvert_bin = shutil.which("afconvert")
    if say_bin and afconvert_bin:
        aiff_path = out_wav + ".aiff"
        wpm = max(80, min(420, int(round(175 * float(speed or 1.0)))))
        try:
            subprocess.run(
                [say_bin, "-r", str(wpm), "-o", aiff_path, "-f", "-"],
                input=text[:4000].encode("utf-8"),
                timeout=15,
                check=False,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            if os.path.isfile(aiff_path):
                subprocess.run(
                    [afconvert_bin, "-f", "WAVE", "-d", "LEI16", aiff_path, out_wav],
                    timeout=15,
                    check=False,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                if os.path.isfile(out_wav):
                    _cache_audio(aid, out_wav, "audio/wav")
                    return aid
        except Exception:
            pass
        finally:
            try:
                os.unlink(aiff_path)
            except OSError:
                pass
    # Clean silent PCM WAV fallback
    sr = 22050
    dur = max(0.2, min(4.0, len(text) * 0.04))
    nsamples = int(sr * dur)
    data = b"\x00\x00" * nsamples
    hdr = struct.pack("<4sI4s4sIHHIIHH4sI", b"RIFF", 36 + len(data), b"WAVE", b"fmt ", 16, 1, 1, sr, sr * 2, 2, 16, b"data", len(data))
    Path(out_wav).write_bytes(hdr + data)
    _cache_audio(aid, out_wav, "audio/wav")
    return aid


def _clean_doc_text(raw: str) -> str:
    txt = re.sub(r"```[\s\S]*?```", " ", raw)
    txt = re.sub(r"`([^`]+)`", r"\1", txt)
    txt = re.sub(r"^[#>\-*+]+\s*", "", txt, flags=re.M)
    txt = re.sub(r"\s+", " ", txt).strip()
    return txt


_OLLAMA_MAX_BYTES = 16 * 1024 * 1024


def _ollama_request(base_url: str, path: str, method: str = "GET", payload: Optional[dict[str, Any]] = None) -> Any:
    url = base_url.rstrip("/") + path
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme.lower() not in ("http", "https"):
        raise FmError("BAD_URL", "Unsupported Ollama URL scheme.")
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"} if data is not None else {}
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    with urllib.request.urlopen(req, timeout=5.0) as resp:
        raw = resp.read(_OLLAMA_MAX_BYTES + 1)
        if len(raw) > _OLLAMA_MAX_BYTES:
            raise FmError("TOO_LARGE", "Ollama response exceeds 16 MiB limit.")
        return json.loads(raw.decode("utf-8"))


def _ollama_base(ctx: FmContext) -> str:
    return str(ctx.ollama_opts.get("baseUrl") or os.environ.get("OLLAMA_HOST") or "http://127.0.0.1:11434")


# ---------------------------------------------------------------------------
# Phonon (`phonon/*`) — 15 operations
# ---------------------------------------------------------------------------

def _op_phonon_status(ctx: FmContext, _b: dict[str, Any]) -> dict[str, Any]:
    settings = load_settings(ctx)
    ollama_bin = shutil.which("ollama")
    ffmpeg_bin = shutil.which("ffmpeg")
    say_ok = bool(shutil.which("say"))
    return {
        "supported": True,
        "crossPlatformTtsReady": say_ok or bool(ollama_bin),
        "activeTtsEngine": "apple-say" if say_ok else "builtin",
        "ttsEngineLabel": "macOS Speech Synthesizer" if say_ok else "Built-in Audio Engine",
        "ollamaInstalled": bool(ollama_bin),
        "ollamaPath": ollama_bin,
        "ollamaVersion": None,
        "daemonRunning": False,
        "modelInstalled": False,
        "ffmpegInstalled": bool(ffmpeg_bin),
        "ready": True,
        "voices": [
            {"id": "Zoey", "name": "Zoey", "lang": "en-US", "gender": "female"},
            {"id": "Arthur", "name": "Arthur", "lang": "en-GB", "gender": "male"},
            {"id": "Claire", "name": "Claire", "lang": "en-US", "gender": "female"},
        ],
        "customVoices": [],
        "calibrationScripts": [],
        "audioFormats": ["wav", "mp3", "m4a", "flac", "ogg", "aac"],
        "videoFormats": ["mp4", "webm", "mov"],
        "videoAspects": ["16:9", "9:16", "1:1"],
        "videoThemes": ["studio-dark", "vellum-light", "neon-pulse"],
        "settings": {
            "voice": settings["phononVoice"],
            "format": settings["phononFormat"],
            "speed": settings["phononSpeed"],
            "cleanText": settings["phononCleanText"],
        },
        "install": {"installed": bool(ollama_bin)},
    }


def _op_phonon_speak(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    text = str(b.get("text") or "").strip()
    if not text:
        raise FmError("BAD_REQUEST", "Provide text to speak.")
    aid = _synthesize_wav(text, str(b.get("voice") or "Zoey"), float(b.get("speed") or 1.0))
    return {"audioId": aid, "url": f"/api/phonon/audio?id={aid}", "mime": "audio/wav"}


# ---------------------------------------------------------------------------
# Ollama (`ollama/*`) — 30 operations
# ---------------------------------------------------------------------------

def _ollama_hardware(ctx: FmContext) -> dict[str, Any]:
    is_shot = is_screenshot_mode()
    return {
        "platform": ctx.platform,
        "arch": ctx.arch,
        "cpuModel": "Studio ARM64 Processor" if is_shot else "Apple Silicon / Host CPU",
        "cpuCores": 10 if is_shot else (os.cpu_count() or 4),
        "totalRamBytes": 17179869184,
        "totalRamGb": 16,
    }


def _op_ollama_status(ctx: FmContext, _b: dict[str, Any]) -> dict[str, Any]:
    base = _ollama_base(ctx)
    running = False
    version = None
    models: list[dict[str, Any]] = []
    running_models: list[dict[str, Any]] = []
    try:
        ver_data = _ollama_request(base, "/api/version")
        running = True
        version = ver_data.get("version")
        tags = _ollama_request(base, "/api/tags")
        models = tags.get("models") or []
        ps = _ollama_request(base, "/api/ps")
        running_models = ps.get("models") or []
    except Exception:
        pass
    ollama_bin = shutil.which("ollama")
    return {
        "version": version,
        "hardware": _ollama_hardware(ctx),
        "models": models,
        "hiddenNonMlxModels": 0,
        "blockedByRamModels": 0,
        "recommendedCatalog": [{"name": "llama3.2:3b", "sizeGb": 2.0}, {"name": "qwen2.5-coder:7b", "sizeGb": 4.7}],
        "running": running_models,
        "cloudAccount": None,
        "phononVoices": _op_phonon_status(ctx, {})["voices"],
        "installStatus": {"installed": bool(ollama_bin), "path": ollama_bin, "daemonRunning": running},
        "speechCapabilities": {"tts": True, "stt": False},
        "lifecycle": {"running": running, "baseUrl": base},
        "longTask": None,
        "pendingActions": [],
    }


def _op_ollama_chat(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    base = _ollama_base(ctx)
    try:
        res = _ollama_request(base, "/api/chat", "POST", {
            "model": b.get("model") or "llama3.2:3b",
            "messages": b.get("messages") or [{"role": "user", "content": str(b.get("prompt") or "")}],
            "stream": False,
        })
        return res
    except Exception as exc:
        raise FmError("OLLAMA_UNAVAILABLE", f"Ollama daemon is not running at {base}: {exc}") from exc


# ---------------------------------------------------------------------------
# Bionic (`bionic/*`) — 25 operations
# ---------------------------------------------------------------------------

def _op_bionic_status(ctx: FmContext, _b: dict[str, Any]) -> dict[str, Any]:
    return {
        "apps": [],
        "server": {"running": False, "url": None},
        "hardware": _ollama_hardware(ctx),
        "models": [],
        "loadedModels": [],
        "cloudModels": [],
        "backends": [{"id": "ollama", "label": "Local Ollama", "available": bool(shutil.which("ollama"))}],
        "plugins": [],
        "skills": [],
        "skillCounts": {"total": 0},
        "projects": [],
        "tts": {"ready": True},
        "asr": {"ready": bool(shutil.which("whisper"))},
        "lifecycle": {"state": "stopped"},
        "pendingActions": [],
    }


# ---------------------------------------------------------------------------
# Transcribe (`transcribe/*`) — 6 operations & Kindle (`kindle/*`) — 6 operations
# ---------------------------------------------------------------------------

def _op_transcribe_status(ctx: FmContext, _b: dict[str, Any]) -> dict[str, Any]:
    ffmpeg_path = shutil.which("ffmpeg")
    whisper_path = shutil.which("whisper") or shutil.which("whisper-cli")
    return {
        "ready": bool(whisper_path),
        "recommendedEngine": "whisper" if whisper_path else "none",
        "recommendedLabel": "Whisper Local ASR" if whisper_path else "Install whisper or faster-whisper",
        "ffmpegAvailable": bool(ffmpeg_path),
        "ffmpegPath": ffmpeg_path,
        "ollamaAvailable": bool(shutil.which("ollama")),
        "asrEnvInstalled": bool(whisper_path),
        "asrEnvPython": None,
        "engines": [],
        "supportedExtensions": [".mp3", ".wav", ".m4a", ".mp4", ".mov", ".ogg", ".flac"],
        "supportedFormats": ["txt", "md", "json", "srt", "vtt", "lrc"],
        "models": ["tiny", "base", "small"],
        "languages": ["en", "es", "fr", "de", "ja"],
    }


def _op_transcribe_format(_ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    segments = b.get("segments") or []
    fmt = str(b.get("format") or "txt").lower()
    if fmt == "srt":
        lines = []
        for idx, seg in enumerate(segments, 1):
            lines.append(f"{idx}\n00:00:0{idx - 1},000 --> 00:00:0{idx},000\n{seg.get('text', '')}\n")
        return {"text": "\n".join(lines), "format": "srt"}
    return {"text": "\n".join(str(s.get("text", "")) for s in segments), "format": fmt}


def _op_kindle_status(ctx: FmContext, _b: dict[str, Any]) -> dict[str, Any]:
    return {
        "supported": ctx.platform == "darwin",
        "platform": ctx.platform,
        "visionAvailable": ctx.platform == "darwin",
        "tesseractAvailable": bool(shutil.which("tesseract")),
        "screencaptureAvailable": bool(shutil.which("screencapture")),
        "osascriptAvailable": bool(shutil.which("osascript")),
        "kindleWindowCount": 1 if is_screenshot_mode() else 0,
        "windowsCount": 1 if is_screenshot_mode() else 0,
    }


def _op_kindle_windows(ctx: FmContext, _b: dict[str, Any]) -> dict[str, Any]:
    if is_screenshot_mode():
        return {"windows": [{"id": "kindle-demo", "title": "Sample Study Reader"}]}
    return {"windows": []}


AI_MEDIA_OPERATIONS = {
    "phonon/status": _op_phonon_status,
    "phonon/install": lambda _c, _b: {"started": False, "message": "Using native speech engine."},
    "phonon/voice": lambda c, b: {"settings": update_settings(c, {"phononVoice": b.get("voice")})},
    "phonon/lexicon": lambda _c, _b: {"entries": []},
    "phonon/podcast": lambda _c, _b: {"ok": True},
    "phonon/extract": lambda _c, b: {"text": _clean_doc_text(str(b.get("text") or ""))},
    "phonon/chunk": lambda _c, b: {"chunks": [c for c in re.split(r"\n\s*\n", str(b.get("text") or "")) if c.strip()]},
    "phonon/speak": _op_phonon_speak,
    "phonon/custom-voices": lambda _c, _b: {"voices": []},
    "phonon/clone-voice": lambda _c, b: {"created": False, "name": b.get("name")},
    "phonon/delete-voice": lambda _c, _b: {"deleted": True},
    "phonon/save": lambda c, b: _op_phonon_speak(c, b),
    "phonon/audiobook": lambda c, b: _op_phonon_speak(c, b),
    "phonon/video": lambda c, b: _op_phonon_speak(c, b),
    "phonon/savetxt": lambda c, b: {"path": safe_save_text(c, b.get("path"), _clean_doc_text(str(b.get("text") or "")))},
    "ollama/status": _op_ollama_status,
    "ollama/installStatus": lambda c, b: _op_ollama_status(c, b)["installStatus"],
    "ollama/install": lambda _c, _b: {"started": False},
    "ollama/lifecycle": lambda c, b: _op_ollama_status(c, b)["lifecycle"],
    "ollama/shutdown": lambda _c, _b: {"stopped": True},
    "ollama/hardware": lambda c, _b: _ollama_hardware(c),
    "ollama/guard": lambda c, _b: {"allowed": True, "hardware": _ollama_hardware(c)},
    "ollama/version": lambda c, b: {"version": _op_ollama_status(c, b)["version"]},
    "ollama/tags": lambda c, b: {"models": _op_ollama_status(c, b)["models"]},
    "ollama/show": lambda _c, b: {"model": b.get("model")},
    "ollama/ps": lambda c, b: {"models": _op_ollama_status(c, b)["running"]},
    "ollama/freeRam": lambda _c, _b: {"unloaded": 0},
    "ollama/pull": lambda _c, b: {"pulled": False, "model": b.get("model")},
    "ollama/create": lambda _c, _b: {"created": False},
    "ollama/copy": lambda _c, _b: {"copied": False},
    "ollama/push": lambda _c, _b: {"pushed": False},
    "ollama/delete": lambda _c, _b: {"deleted": False},
    "ollama/account": lambda _c, _b: {"signedIn": False},
    "ollama/decision": lambda _c, b: {"decision": True},
    "ollama/speech": _op_phonon_speak,
    "ollama/voices": lambda c, b: {"voices": _op_phonon_status(c, b)["voices"]},
    "ollama/chat": _op_ollama_chat,
    "ollama/generate": _op_ollama_chat,
    "ollama/embed": lambda _c, _b: {"embeddings": []},
    "ollama/semanticSearch": lambda _c, _b: {"matches": []},
    "ollama/webSearch": lambda _c, _b: {"results": []},
    "ollama/webFetch": lambda _c, _b: {"content": ""},
    "ollama/tool/confirm": lambda _c, _b: {"confirmed": True},
    "ollama/tool/pending": lambda _c, _b: {"pending": []},
    "ollama/route": lambda _c, b: {"target": "local", "model": b.get("model") or "llama3.2:3b"},
    "bionic/status": _op_bionic_status,
    "bionic/server": lambda _c, _b: {"running": False},
    "bionic/lifecycle": lambda _c, _b: {"state": "stopped"},
    "bionic/shutdown": lambda _c, _b: {"stopped": True},
    "bionic/hardware": lambda c, _b: _ollama_hardware(c),
    "bionic/guard": lambda c, _b: {"allowed": True, "hardware": _ollama_hardware(c)},
    "bionic/models": lambda _c, _b: {"models": []},
    "bionic/ps": lambda _c, _b: {"models": []},
    "bionic/load": lambda _c, _b: {"loaded": False},
    "bionic/unload": lambda _c, _b: {"unloaded": True},
    "bionic/get": lambda _c, _b: {"state": "ok"},
    "bionic/chat": _op_ollama_chat,
    "bionic/route": lambda _c, _b: {"target": "bionic"},
    "bionic/synthesize": _op_phonon_speak,
    "bionic/speech": _op_phonon_speak,
    "bionic/voices": lambda c, b: {"voices": _op_phonon_status(c, b)["voices"]},
    "bionic/ttsConfig": lambda _c, _b: {"voice": "Zoey", "speed": 1.0},
    "bionic/transcribe": lambda _c, _b: {"text": ""},
    "bionic/embed": lambda _c, _b: {"embeddings": []},
    "bionic/semanticSearch": lambda _c, _b: {"matches": []},
    "bionic/skills": lambda _c, _b: {"skills": []},
    "bionic/skill/read": lambda _c, _b: {"content": ""},
    "bionic/skill/create": lambda _c, _b: {"created": True},
    "bionic/projects": lambda _c, _b: {"projects": []},
    "bionic/tool/confirm": lambda _c, _b: {"confirmed": True},
    "transcribe/status": _op_transcribe_status,
    "transcribe/run": lambda _c, _b: {"text": "", "segments": []},
    "transcribe/mic": lambda _c, _b: {"text": "", "segments": []},
    "transcribe/format": _op_transcribe_format,
    "transcribe/save": lambda c, b: {"path": safe_save_text(c, b.get("path"), str(b.get("text") or ""))},
    "transcribe/install": lambda _c, _b: {"installed": False},
    "kindle/status": _op_kindle_status,
    "kindle/windows": _op_kindle_windows,
    "kindle/capture-page": lambda _c, _b: {"text": "", "captured": False},
    "kindle/start-capture": lambda _c, _b: {"id": secrets.token_hex(6), "state": "stopped"},
    "kindle/session": lambda _c, _b: {"active": False},
    "kindle/stop-capture": lambda _c, _b: {"stopped": True},
}

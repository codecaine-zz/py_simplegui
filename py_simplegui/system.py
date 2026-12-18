"""Cross-platform OS directories, atomic state persistence, clipboard, launchers, and SCREENSHOT_MODE privacy redaction."""

from __future__ import annotations

import getpass
import json
import os
import platform
import re
import socket
import subprocess
import sys
import tempfile
import webbrowser
from pathlib import Path
from typing import Any


def is_screenshot_mode() -> bool:
    """Return True when SCREENSHOT_MODE=1/true is set so personal/host identifiers are masked."""
    val = str(os.environ.get("SCREENSHOT_MODE", "")).strip().lower()
    return val in ("1", "true", "yes", "on")


def redact_system_info(text: str, force: bool = False) -> str:
    """Scrub real home directories, usernames, hostnames, IPs, MACs, and UUIDs when SCREENSHOT_MODE is active."""
    if not force and not is_screenshot_mode():
        return text
    out = str(text)
    home = str(Path.home())
    if home and home != "/Users/developer":
        out = out.replace(home, "/Users/developer")
    try:
        user = getpass.getuser()
        if user and len(user) >= 3 and user != "developer":
            out = re.sub(rf"\b{re.escape(user)}\b", "developer", out)
    except Exception:
        pass
    try:
        host = socket.gethostname()
        if host and host != "studio-workstation":
            out = out.replace(host, "studio-workstation")
    except Exception:
        pass
    # Scrub IPv4 addresses (excluding 127.0.0.1 and synthetic 192.168.1.100)
    out = re.sub(
        r"\b(?!127\.0\.0\.1\b)(?!192\.168\.1\.100\b)(?:\d{1,3}\.){3}\d{1,3}\b",
        "192.168.1.100",
        out,
    )
    # Scrub MAC addresses
    out = re.sub(
        r"\b(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}\b",
        "02:00:00:00:00:01",
        out,
    )
    # Scrub UUIDs
    out = re.sub(
        r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b",
        "00000000-0000-4000-8000-000000000000",
        out,
    )
    return out


def home_dir() -> str:
    return "/Users/developer" if is_screenshot_mode() else str(Path.home())


def desktop_dir() -> str:
    return str(Path(home_dir()) / "Desktop")


def downloads_dir() -> str:
    return str(Path(home_dir()) / "Downloads")


def documents_dir() -> str:
    return str(Path(home_dir()) / "Documents")


def temp_dir() -> str:
    return "/tmp/demo" if is_screenshot_mode() else tempfile.gettempdir()


def demo_workspace_dir() -> str:
    if is_screenshot_mode():
        return "/tmp/demo"
    return str(Path.cwd())


def get_env_info() -> dict[str, Any]:
    """Return synchronous OS/runtime snapshot, respecting SCREENSHOT_MODE privacy masking."""
    shot = is_screenshot_mode()
    return {
        "platform": platform.system(),
        "platform_release": "15.0" if shot else platform.release(),
        "machine": platform.machine(),
        "python_version": platform.python_version(),
        "hostname": "studio-workstation" if shot else socket.gethostname(),
        "username": "developer" if shot else getpass.getuser(),
        "home_dir": home_dir(),
        "cwd": demo_workspace_dir(),
        "ip": "192.168.1.100" if shot else _local_ip(),
        "screenshot_mode": shot,
    }


def _local_ip() -> str:
    try:
        return socket.gethostbyname(socket.gethostname())
    except Exception:
        return "127.0.0.1"


def expand_path(raw_path: str | Path) -> Path:
    s = os.path.expandvars(str(raw_path))
    return Path(s).expanduser()


def get_app_state_dir(app_id: str) -> Path:
    """Return OS-standard per-app state directory (respecting SIMPLEGUI_STATE_DIR override)."""
    clean_id = re.sub(r"[^a-zA-Z0-9_.-]+", "_", str(app_id or "simplegui_app")).strip("_") or "simplegui_app"
    override = os.environ.get("SIMPLEGUI_STATE_DIR")
    if override:
        base = Path(override).expanduser()
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support" / "simplegui"
    elif os.name == "nt":
        local_app = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Local")
        base = Path(local_app) / "simplegui"
    else:
        xdg = os.environ.get("XDG_STATE_HOME") or str(Path.home() / ".local" / "state")
        base = Path(xdg) / "simplegui"
    return base / clean_id


def save_state_to_file(file_path: str | Path, data: Any) -> Path:
    """Atomically write JSON data to `file_path` via temp file + os.replace."""
    target = expand_path(file_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".sg_state_", dir=str(target.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
        os.replace(tmp_name, target)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise
    return target


def load_state_from_file(file_path: str | Path, default: Any = None) -> Any:
    """Safely load JSON data from `file_path`, returning `default` if missing or invalid."""
    target = expand_path(file_path)
    if not target.exists():
        return {} if default is None else default
    try:
        return json.loads(target.read_text(encoding="utf-8"))
    except Exception:
        return {} if default is None else default


def copy_to_clipboard(text: str) -> bool:
    """Copy `text` to the OS system clipboard (macOS pbcopy, Linux xclip/xsel/wl-copy, Windows clip)."""
    payload = str(text)
    try:
        if sys.platform == "darwin":
            subprocess.run(["pbcopy"], input=payload.encode("utf-8"), check=True)
            return True
        if os.name == "nt":
            subprocess.run(["clip"], input=payload.encode("utf-16le"), check=True)
            return True
        for cmd in (["wl-copy"], ["xclip", "-selection", "clipboard"], ["xsel", "--clipboard", "--input"]):
            try:
                subprocess.run(cmd, input=payload.encode("utf-8"), check=True)
                return True
            except FileNotFoundError:
                continue
    except Exception:
        pass
    return False


def read_clipboard_text() -> str:
    """Read plain text from the OS system clipboard."""
    try:
        if sys.platform == "darwin":
            res = subprocess.run(["pbpaste"], capture_output=True, text=True, check=True)
            return res.stdout
        if os.name == "nt":
            res = subprocess.run(["powershell", "-NoProfile", "-Command", "Get-Clipboard"], capture_output=True, text=True, check=True)
            return res.stdout.rstrip("\r\n")
        for cmd in (["wl-paste", "-n"], ["xclip", "-o", "-selection", "clipboard"], ["xsel", "--clipboard", "--output"]):
            try:
                res = subprocess.run(cmd, capture_output=True, text=True, check=True)
                return res.stdout
            except FileNotFoundError:
                continue
    except Exception:
        pass
    return ""


def clear_clipboard() -> bool:
    return copy_to_clipboard("")


def open_url(url: str) -> bool:
    target = str(url or "").strip()
    if not target:
        return False
    if not (target.startswith("http://") or target.startswith("https://") or target.startswith("mailto:")):
        return False
    try:
        return bool(webbrowser.open(target))
    except Exception:
        return False


def open_path(target_path: str | Path) -> bool:
    p = str(expand_path(target_path))
    try:
        if sys.platform == "darwin":
            subprocess.Popen(["open", p])
            return True
        if os.name == "nt":
            os.startfile(p)  # type: ignore[attr-defined]
            return True
        subprocess.Popen(["xdg-open", p])
        return True
    except Exception:
        return False


def reveal_in_folder(target_path: str | Path) -> bool:
    p = str(expand_path(target_path))
    try:
        if sys.platform == "darwin":
            subprocess.Popen(["open", "-R", p])
            return True
        if os.name == "nt":
            subprocess.Popen(["explorer", f"/select,{p}"])
            return True
        return open_path(Path(p).parent)
    except Exception:
        return False


def notify(title: str, message: str = "") -> bool:
    """Send a native OS desktop notification."""
    try:
        if sys.platform == "darwin":
            script = f'display notification {json.dumps(str(message))} with title {json.dumps(str(title))}'
            subprocess.Popen(["osascript", "-e", script])
            return True
        if sys.platform.startswith("linux"):
            subprocess.Popen(["notify-send", str(title), str(message)])
            return True
    except Exception:
        pass
    return False


def get_displays() -> list[dict[str, Any]]:
    """Enumerate display dimensions (uses pywebview.screens when available)."""
    try:
        import webview  # type: ignore
        screens = getattr(webview, "screens", None) or []
        if screens:
            out = []
            for idx, s in enumerate(screens):
                w = getattr(s, "width", 1440)
                h = getattr(s, "height", 900)
                x = getattr(s, "x", 0)
                y = getattr(s, "y", 0)
                out.append(
                    {
                        "x": x,
                        "y": y,
                        "width": w,
                        "height": h,
                        "workArea": {"x": x, "y": y, "width": w, "height": h},
                        "primary": idx == 0,
                    }
                )
            return out
    except Exception:
        pass
    return [{"x": 0, "y": 0, "width": 1440, "height": 900, "workArea": {"x": 0, "y": 0, "width": 1440, "height": 900}, "primary": True}]


def get_primary_display() -> dict[str, Any]:
    return get_displays()[0]


def get_system_places() -> list[dict[str, str]]:
    """Return standard OS user places (masked under SCREENSHOT_MODE=1)."""
    return [
        {"name": "Home", "path": home_dir(), "icon": "🏠"},
        {"name": "Desktop", "path": desktop_dir(), "icon": "🖥️"},
        {"name": "Documents", "path": documents_dir(), "icon": "📄"},
        {"name": "Downloads", "path": downloads_dir(), "icon": "⬇️"},
        {"name": "Temp", "path": temp_dir(), "icon": "🗂️"},
    ]


# camelCase parity aliases
isScreenshotMode = is_screenshot_mode
redactSystemInfo = redact_system_info
getEnvInfo = get_env_info
homeDir = home_dir
desktopDir = desktop_dir
downloadsDir = downloads_dir
documentsDir = documents_dir
tempDir = temp_dir
getAppStateDir = get_app_state_dir
saveStateToFile = save_state_to_file
loadStateFromFile = load_state_from_file
copyToClipboard = copy_to_clipboard
readClipboardText = read_clipboard_text
clearClipboard = clear_clipboard
openUrl = open_url
openPath = open_path
revealInFolder = reveal_in_folder
getDisplays = get_displays
getPrimaryDisplay = get_primary_display
getSystemPlaces = get_system_places

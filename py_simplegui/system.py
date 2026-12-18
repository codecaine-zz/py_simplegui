"""Cross-platform OS directories, atomic state persistence, clipboard, launchers, and SCREENSHOT_MODE privacy redaction."""

from __future__ import annotations

import getpass
import json
import os
import platform
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import webbrowser
from pathlib import Path
from typing import Any, Callable


def _ps_single_quote(val: str) -> str:
    """Safely single-quote a string for PowerShell (prevents $(...) and $var expansion)."""
    return "'" + str(val).replace("'", "''").replace("’", "’’") + "'"


def _cmd_quote(val: str) -> str:
    """Sanitize and quote a string for cmd.exe /K cd /d."""
    clean = str(val).replace('"', "").replace("\r", "").replace("\n", "")
    return f'"{clean}"'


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


def resolve_user_path(file_path: str | Path) -> str:
    """Resolve `~` and environment variables in `file_path` to an absolute path string."""
    return str(expand_path(file_path).resolve())


def _clean_app_id(app_name: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_.-]+", "_", str(app_name or "simplegui_app")).strip("._")
    if not cleaned or cleaned in (".", ".."):
        return "simplegui_app"
    return cleaned


def get_app_config_dir(app_name: str) -> Path:
    """Return OS-standard per-app configuration directory."""
    clean_id = _clean_app_id(app_name)
    override = os.environ.get("SIMPLEGUI_CONFIG_DIR")
    if override:
        base = Path(override).expanduser()
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support" / "simplegui"
    elif os.name == "nt":
        base = Path(os.environ.get("APPDATA") or (Path.home() / "AppData" / "Roaming")) / "simplegui"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or (Path.home() / ".config")) / "simplegui"
    return base / clean_id


def get_app_data_dir(app_name: str) -> Path:
    """Return OS-standard per-app data directory."""
    clean_id = _clean_app_id(app_name)
    override = os.environ.get("SIMPLEGUI_DATA_DIR")
    if override:
        base = Path(override).expanduser()
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support" / "simplegui"
    elif os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA") or (Path.home() / "AppData" / "Local")) / "simplegui"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or (Path.home() / ".local" / "share")) / "simplegui"
    return base / clean_id


def get_app_cache_dir(app_name: str) -> Path:
    """Return OS-standard per-app cache directory."""
    clean_id = _clean_app_id(app_name)
    override = os.environ.get("SIMPLEGUI_CACHE_DIR")
    if override:
        base = Path(override).expanduser()
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Caches" / "simplegui"
    elif os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local")) / "simplegui" / "Cache"
    else:
        base = Path(os.environ.get("XDG_CACHE_HOME") or (Path.home() / ".cache")) / "simplegui"
    return base / clean_id


def get_app_log_dir(app_name: str) -> Path:
    """Return OS-standard per-app log directory."""
    clean_id = _clean_app_id(app_name)
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Logs" / "simplegui" / clean_id
    if os.name == "nt":
        return get_app_data_dir(clean_id) / "Logs"
    return get_app_state_dir(clean_id) / "logs"


def get_app_runtime_dir(app_name: str) -> Path:
    """Return OS-standard per-app runtime directory."""
    clean_id = _clean_app_id(app_name)
    if sys.platform == "darwin" or os.name == "nt":
        return Path(tempfile.gettempdir()) / "simplegui" / clean_id
    xdg = os.environ.get("XDG_RUNTIME_DIR")
    base = Path(xdg) if xdg else Path(tempfile.gettempdir())
    return base / "simplegui" / clean_id


def _validate_safe_filename(file_name: str) -> str:
    name = str(file_name or "").strip()
    if not name or name in (".", "..") or "/" in name or "\\" in name or "\0" in name or Path(name).name != name:
        raise ValueError(f"Unsafe config/state file name: {file_name!r}")
    return name


def get_app_config_file(app_name: str, file_name: str = "config.json") -> Path:
    """Return full path to a named config file inside `get_app_config_dir(app_name)`."""
    return get_app_config_dir(app_name) / _validate_safe_filename(file_name)


def get_app_state_file(app_name: str, file_name: str = "state.json") -> Path:
    """Return full path to a named state file inside `get_app_state_dir(app_name)`."""
    return get_app_state_dir(app_name) / _validate_safe_filename(file_name)


def write_file_atomic(file_path: str | Path, content: str) -> Path:
    """Atomically write plain text `content` to `file_path` via temp file + `os.replace`."""
    target = expand_path(file_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".sg_tmp_", dir=str(target.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(str(content))
        os.replace(tmp_name, target)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise
    return target


def force_exit(code: int = 0) -> None:
    """Exit the current process with exit status `code`."""
    sys.exit(int(code))


def get_app_state_dir(app_id: str) -> Path:
    """Return OS-standard per-app state directory (respecting SIMPLEGUI_STATE_DIR override)."""
    clean_id = _clean_app_id(app_id)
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
            subprocess.run(["pbcopy"], input=payload.encode("utf-8"), check=True, timeout=5.0)
            return True
        if os.name == "nt":
            subprocess.run(["clip"], input=payload.encode("utf-16le"), check=True, timeout=5.0)
            return True
        for cmd in (["wl-copy"], ["xclip", "-selection", "clipboard"], ["xsel", "--clipboard", "--input"]):
            try:
                subprocess.run(cmd, input=payload.encode("utf-8"), check=True, timeout=5.0)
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
            res = subprocess.run(["pbpaste"], capture_output=True, text=True, check=True, timeout=5.0)
            return res.stdout
        if os.name == "nt":
            res = subprocess.run(["powershell", "-NoProfile", "-Command", "Get-Clipboard"], capture_output=True, text=True, check=True, timeout=5.0)
            return res.stdout.rstrip("\r\n")
        for cmd in (["wl-paste", "-n"], ["xclip", "-o", "-selection", "clipboard"], ["xsel", "--clipboard", "--output"]):
            try:
                res = subprocess.run(cmd, capture_output=True, text=True, check=True, timeout=5.0)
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


def open_external(target: str) -> bool:
    """Open an external URL (`http/https/mailto`) or local file/directory path with the OS handler."""
    t = str(target or "").strip()
    if not t:
        return False
    if t.startswith(("http://", "https://", "mailto:")):
        return open_url(t)
    return open_path(t)


open_external_target = open_external


def build_open_path_command(file_path: str | Path, platform_name: str | None = None) -> dict[str, Any]:
    """Build the OS command specification for opening a file or URL with the system default handler."""
    plat = platform_name or sys.platform
    p = str(file_path)
    if plat == "darwin":
        return {"command": "open", "args": [p]}
    if plat in ("win32", "nt"):
        return {"command": "rundll32.exe", "args": ["url.dll,FileProtocolHandler", p]}
    return {"command": "xdg-open", "args": [p]}


def build_reveal_in_folder_command(file_path: str | Path, is_dir: bool = False, platform_name: str | None = None) -> dict[str, Any]:
    """Build the OS command specification for revealing a file or folder in the system file manager."""
    plat = platform_name or sys.platform
    p = str(file_path)
    if plat == "darwin":
        return {"command": "open", "args": ["-R", p]}
    if plat in ("win32", "nt"):
        clean = p.replace('"', "")
        return {"command": "explorer.exe", "args": [f'/select,"{clean}"'], "verbatim": True}
    target = p if is_dir else str(Path(p).parent)
    return {"command": "xdg-open", "args": [target]}


def build_open_in_terminal_command(dir_path: str | Path, platform_name: str | None = None) -> dict[str, Any]:
    """Build the OS command specification for opening a terminal window at `dir_path`."""
    plat = platform_name or sys.platform
    p = str(dir_path)
    if plat == "darwin":
        return {"command": "open", "args": ["-a", "Terminal", p]}
    if plat in ("win32", "nt"):
        return {"command": "cmd.exe", "args": ["/c", "start", "cmd.exe", "/K", f"cd /d {_cmd_quote(p)}"]}
    return {"command": "x-terminal-emulator", "args": ["--working-directory", p]}


def build_notify_command(opts: dict[str, Any], platform_name: str | None = None) -> dict[str, Any]:
    """Build the OS desktop notification command specification for `opts` (`{title, body, subtitle, sound}`)."""
    plat = platform_name or sys.platform
    title = str(opts.get("title") or "")
    body = str(opts.get("body") or opts.get("message") or "")
    subtitle = str(opts.get("subtitle") or "")
    if plat == "darwin":
        if subtitle:
            script = "on run argv\n  display notification (item 1 of argv) with title (item 2 of argv) subtitle (item 3 of argv)\nend run"
            return {"command": "osascript", "args": ["-e", script, "--", body, title, subtitle]}
        script = "on run argv\n  display notification (item 1 of argv) with title (item 2 of argv)\nend run"
        return {"command": "osascript", "args": ["-e", script, "--", body, title]}
    if plat in ("win32", "nt"):
        return {"command": "powershell.exe", "args": ["-NoProfile", "-Command", f"Write-Output {_ps_single_quote(title + ': ' + body)}"]}
    return {"command": "notify-send", "args": ["--", title, body]}


def move_single_to_xdg_trash(resolved_path: str | Path, trash_root: str | Path | None = None) -> dict[str, str]:
    """Move a single path into an XDG Trash directory (`files/` + `info/*.trashinfo`) and return `{destPath, infoPath}`."""
    src = expand_path(resolved_path)
    data_home = Path(os.environ.get("XDG_DATA_HOME") or (Path.home() / ".local" / "share"))
    root = Path(trash_root) if trash_root is not None else (data_home / "Trash")
    files_dir = root / "files"
    info_dir = root / "info"
    files_dir.mkdir(parents=True, exist_ok=True)
    info_dir.mkdir(parents=True, exist_ok=True)
    candidate = src.name
    counter = 1
    while (files_dir / candidate).exists() or (info_dir / f"{candidate}.trashinfo").exists():
        candidate = f"{src.stem}.{counter}{src.suffix}"
        counter += 1
    dest_path = files_dir / candidate
    info_path = info_dir / f"{candidate}.trashinfo"
    shutil.move(str(src), str(dest_path))
    import datetime as _dt
    del_date = _dt.datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    quoted_src = urllib.parse.quote(str(src), safe="/")
    info_path.write_text(f"[Trash Info]\nPath={quoted_src}\nDeletionDate={del_date}\n", encoding="utf-8")
    return {"destPath": str(dest_path), "infoPath": str(info_path)}


def parse_mac_accent_color(raw: str) -> str | None:
    """Parse macOS `defaults read -g AppleAccentColor` output into a `#rrggbb` hex string."""
    mac_accents = {
        "-1": "#8e8e93",
        "0": "#ff3b30",
        "1": "#ff9500",
        "2": "#ffcc00",
        "3": "#28cd41",
        "4": "#0a84ff",
        "5": "#af52de",
        "6": "#ff2d55",
    }
    return mac_accents.get(str(raw or "").strip())


def parse_windows_dwm_accent(reg_output: str) -> str | None:
    """Parse Windows `reg.exe query ... /v AccentColor` `REG_DWORD 0xAABBGGRR` output into `#rrggbb`."""
    m = re.search(r"AccentColor\s+REG_DWORD\s+0x([0-9a-fA-F]{6,8})", str(reg_output or ""), re.IGNORECASE)
    if not m:
        return None
    hex_val = m.group(1).zfill(8)
    bb, gg, rr = hex_val[2:4].lower(), hex_val[4:6].lower(), hex_val[6:8].lower()
    return f"#{rr}{gg}{bb}"


def parse_linux_color_scheme(raw: str) -> str:
    """Parse Linux GNOME/GTK `color-scheme` or theme name output into `'dark'` or `'light'`."""
    lower = str(raw or "").strip().strip("'\"").lower()
    if "dark" in lower:
        return "dark"
    return "light"


def open_path(target_path: str | Path) -> bool:
    p = str(expand_path(target_path))
    try:
        if sys.platform == "darwin":
            subprocess.Popen(["open", p], start_new_session=True)
            return True
        if os.name == "nt":
            os.startfile(p)  # type: ignore[attr-defined]
            return True
        subprocess.Popen(["xdg-open", p], start_new_session=True)
        return True
    except Exception:
        return False


def reveal_in_folder(target_path: str | Path) -> bool:
    p = str(expand_path(target_path))
    try:
        if sys.platform == "darwin":
            subprocess.Popen(["open", "-R", p], start_new_session=True)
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
            script = "on run argv\n  display notification (item 1 of argv) with title (item 2 of argv)\nend run"
            subprocess.Popen(["osascript", "-e", script, "--", str(message), str(title)], start_new_session=True)
            return True
        if sys.platform.startswith("linux"):
            subprocess.Popen(["notify-send", "--", str(title), str(message)], start_new_session=True)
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


def open_in_terminal(target_path: str | Path | None = None) -> bool:
    """Open a system terminal window at `target_path` (defaults to current working directory)."""
    cwd = expand_path(target_path) if target_path else Path.cwd()
    if cwd.is_file():
        cwd = cwd.parent
    dir_str = str(cwd)
    try:
        if sys.platform == "darwin":
            subprocess.Popen(["open", "-a", "Terminal", dir_str], start_new_session=True)
            return True
        if os.name == "nt":
            flags = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
            subprocess.Popen(["cmd.exe"], cwd=dir_str, creationflags=flags)
            return True
        for exe in ("x-terminal-emulator", "gnome-terminal", "konsole", "xfce4-terminal", "xterm"):
            if shutil.which(exe):
                if exe == "gnome-terminal":
                    subprocess.Popen([exe, "--working-directory", dir_str], start_new_session=True)
                else:
                    subprocess.Popen([exe], cwd=dir_str, start_new_session=True)
                return True
    except Exception:
        pass
    return False


def open_in_editor(target_path: str | Path) -> bool:
    """Open `target_path` in the user's configured code editor ($VISUAL, $EDITOR, VS Code, or OS default)."""
    p = str(expand_path(target_path))
    for candidate in (os.environ.get("VISUAL", ""), os.environ.get("EDITOR", ""), "code"):
        cmd = candidate.strip()
        if cmd and shutil.which(cmd):
            try:
                subprocess.Popen([cmd, p], start_new_session=True)
                return True
            except Exception:
                continue
    return open_path(p)


def move_to_trash(target_path: str | Path) -> bool:
    """Move a file or folder safely to the OS Trash / Recycle Bin."""
    p = expand_path(target_path)
    if not p.exists():
        return False
    abs_str = str(p.resolve())
    try:
        if sys.platform == "darwin":
            script = 'on run argv\n  tell application "Finder" to delete POSIX file (item 1 of argv)\nend run'
            res = subprocess.run(["osascript", "-e", script, "--", abs_str], capture_output=True, text=True, timeout=10.0)
            if res.returncode == 0:
                return True
            # Fallback to macOS ~/.Trash when headless / Finder AppleEvents unavailable
            trash_dir = Path.home() / ".Trash"
            trash_dir.mkdir(parents=True, exist_ok=True)
            dest = trash_dir / p.name
            if dest.exists():
                dest = trash_dir / f"{p.stem}_{int(time.time() * 1000)}{p.suffix}"
            shutil.move(abs_str, str(dest))
            return True
        if os.name == "nt":
            kind = "Directory" if p.is_dir() else "File"
            ps = (
                "Add-Type -AssemblyName Microsoft.VisualBasic; "
                f"[Microsoft.VisualBasic.FileIO.FileSystem]::Delete{kind}("
                f"{_ps_single_quote(abs_str)}, 'OnlyErrorDialogs', 'SendToRecycleBin')"
            )
            res = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, timeout=15.0)
            return res.returncode == 0
        if shutil.which("gio"):
            res = subprocess.run(["gio", "trash", "--", abs_str], capture_output=True, timeout=10.0)
            if res.returncode == 0:
                return True
        xdg_data = Path(os.environ.get("XDG_DATA_HOME") or (Path.home() / ".local" / "share"))
        files_dir = xdg_data / "Trash" / "files"
        files_dir.mkdir(parents=True, exist_ok=True)
        dest = files_dir / p.name
        if dest.exists():
            dest = files_dir / f"{p.stem}_{int(time.time() * 1000)}{p.suffix}"
        shutil.move(abs_str, str(dest))
        return True
    except Exception:
        return False


trash_item = move_to_trash


def write_clipboard_image(png_bytes: bytes) -> bool:
    """Write raw PNG bytes onto the OS clipboard."""
    if not isinstance(png_bytes, (bytes, bytearray)):
        return False
    fd, tmp_path = tempfile.mkstemp(prefix="sg_clip_", suffix=".png")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(bytes(png_bytes))
        if sys.platform == "darwin":
            script = "on run argv\n  set the clipboard to (read (POSIX file (item 1 of argv)) as «class PNGf»)\nend run"
            res = subprocess.run(["osascript", "-e", script, "--", tmp_path], capture_output=True, timeout=5.0)
            return res.returncode == 0
        if sys.platform.startswith("linux"):
            if shutil.which("wl-copy"):
                res = subprocess.run(["wl-copy", "--type", "image/png"], input=bytes(png_bytes), capture_output=True, timeout=5.0)
                return res.returncode == 0
            if shutil.which("xclip"):
                res = subprocess.run(["xclip", "-selection", "clipboard", "-t", "image/png", "-i", tmp_path], capture_output=True, timeout=5.0)
                return res.returncode == 0
    except Exception:
        pass
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
    return False


def read_clipboard_image() -> bytes | None:
    """Read PNG bytes from the OS clipboard when available, else return None."""
    fd, tmp_path = tempfile.mkstemp(prefix="sg_clip_out_", suffix=".png")
    os.close(fd)
    try:
        if sys.platform == "darwin":
            if shutil.which("pngpaste"):
                res = subprocess.run(["pngpaste", tmp_path], capture_output=True, timeout=5.0)
                if res.returncode == 0 and Path(tmp_path).stat().st_size > 0:
                    return Path(tmp_path).read_bytes()
            script = (
                "on run argv\n"
                "  set fp to open for access (POSIX file (item 1 of argv)) with write permission\n"
                "  try\n"
                "    set imgData to the clipboard as «class PNGf»\n"
                "    write imgData to fp\n"
                "    close access fp\n"
                "  on error\n"
                "    close access fp\n"
                '    error "no_png"\n'
                "  end try\n"
                "end run"
            )
            res = subprocess.run(["osascript", "-e", script, "--", tmp_path], capture_output=True, timeout=5.0)
            if res.returncode == 0 and Path(tmp_path).stat().st_size > 0:
                return Path(tmp_path).read_bytes()
        elif sys.platform.startswith("linux"):
            if shutil.which("wl-paste"):
                res = subprocess.run(["wl-paste", "--type", "image/png"], capture_output=True, timeout=5.0)
                if res.returncode == 0 and res.stdout:
                    return res.stdout
            if shutil.which("xclip"):
                res = subprocess.run(["xclip", "-selection", "clipboard", "-t", "image/png", "-o"], capture_output=True, timeout=5.0)
                if res.returncode == 0 and res.stdout:
                    return res.stdout
    except Exception:
        pass
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
    return None


def is_keychain_available() -> bool:
    """Return True when the platform credential store CLI is available."""
    if sys.platform == "darwin":
        return shutil.which("security") is not None
    if sys.platform.startswith("linux"):
        return shutil.which("secret-tool") is not None
    return False


def get_secret(service: str, account: str) -> str | None:
    """Retrieve a secret from the OS keychain (`security` / `secret-tool`); returns None if missing/unavailable."""
    try:
        if sys.platform == "darwin" and shutil.which("security"):
            res = subprocess.run(
                ["security", "find-generic-password", "-s", str(service), "-a", str(account), "-w"],
                capture_output=True,
                text=True,
                timeout=10.0,
            )
            return res.stdout.rstrip("\r\n") if res.returncode == 0 else None
        if sys.platform.startswith("linux") and shutil.which("secret-tool"):
            res = subprocess.run(
                ["secret-tool", "lookup", "service", str(service), "account", str(account)],
                capture_output=True,
                text=True,
                timeout=10.0,
            )
            return res.stdout.rstrip("\r\n") if res.returncode == 0 else None
    except Exception:
        pass
    return None


def set_secret(service: str, account: str, value: str) -> bool:
    """Store a secret securely in the OS keychain (never falls back to plaintext files)."""
    try:
        if sys.platform == "darwin" and shutil.which("security"):
            # Use `security -i` via stdin so secret value is not exposed in process argv (`ps`)
            s_q = json.dumps(str(service))
            a_q = json.dumps(str(account))
            v_q = json.dumps(str(value))
            cmd_line = f"add-generic-password -U -s {s_q} -a {a_q} -w {v_q}\n"
            res = subprocess.run(
                ["security", "-i"],
                input=cmd_line,
                capture_output=True,
                text=True,
                timeout=10.0,
            )
            return res.returncode == 0
        if sys.platform.startswith("linux") and shutil.which("secret-tool"):
            res = subprocess.run(
                ["secret-tool", "store", f"--label={service}:{account}", "service", str(service), "account", str(account)],
                input=str(value),
                capture_output=True,
                text=True,
                timeout=10.0,
            )
            return res.returncode == 0
    except Exception:
        pass
    return False


def delete_secret(service: str, account: str) -> bool:
    """Delete a secret from the OS keychain."""
    try:
        if sys.platform == "darwin" and shutil.which("security"):
            res = subprocess.run(
                ["security", "delete-generic-password", "-s", str(service), "-a", str(account)],
                capture_output=True,
                text=True,
                timeout=10.0,
            )
            return res.returncode == 0
        if sys.platform.startswith("linux") and shutil.which("secret-tool"):
            res = subprocess.run(
                ["secret-tool", "clear", "service", str(service), "account", str(account)],
                capture_output=True,
                text=True,
                timeout=10.0,
            )
            return res.returncode == 0
    except Exception:
        pass
    return False


class _SecretsNamespace:
    is_available = staticmethod(is_keychain_available)
    isAvailable = staticmethod(is_keychain_available)
    get = staticmethod(get_secret)
    set = staticmethod(set_secret)
    delete = staticmethod(delete_secret)


class _ClipboardNamespace:
    write_text = staticmethod(copy_to_clipboard)
    writeText = staticmethod(copy_to_clipboard)
    read_text = staticmethod(read_clipboard_text)
    readText = staticmethod(read_clipboard_text)
    clear = staticmethod(clear_clipboard)
    write_image = staticmethod(write_clipboard_image)
    writeImage = staticmethod(write_clipboard_image)
    read_image = staticmethod(read_clipboard_image)
    readImage = staticmethod(read_clipboard_image)


secrets = _SecretsNamespace()
clipboard = _ClipboardNamespace()


class PathWatcher:
    """Polling stop-handle returned by `watch_path` and `watch_system_appearance`."""

    def __init__(self, stop_event: threading.Event, thread: threading.Thread) -> None:
        self._stop = stop_event
        self._thread = thread

    def stop(self) -> None:
        self._stop.set()

    close = stop

    @property
    def active(self) -> bool:
        return not self._stop.is_set() and self._thread.is_alive()

    def __enter__(self) -> PathWatcher:
        return self

    def __exit__(self, *_: Any) -> None:
        self.stop()


def _snapshot_path(target: Path) -> dict[str, float]:
    snap: dict[str, float] = {}
    if not target.exists():
        return snap
    if target.is_file():
        try:
            snap[str(target)] = target.stat().st_mtime
        except OSError:
            pass
        return snap
    try:
        for child in target.iterdir():
            try:
                snap[str(child)] = child.stat().st_mtime
            except OSError:
                pass
    except OSError:
        pass
    return snap


def watch_path(
    target_path: str | Path,
    callback: Callable[[str, str], Any],
    interval_ms: int = 500,
) -> PathWatcher:
    """Watch a file or directory for create/modify/delete events (`callback(event_type, path)`)."""
    target = expand_path(target_path)
    stop_ev = threading.Event()
    baseline = _snapshot_path(target)
    interval_sec = max(0.05, float(interval_ms) / 1000.0)

    def _poll() -> None:
        nonlocal baseline
        while not stop_ev.wait(interval_sec):
            cur = _snapshot_path(target)
            for p_str, mtime in cur.items():
                if p_str not in baseline:
                    try:
                        callback("created", p_str)
                    except Exception:
                        pass
                elif baseline[p_str] != mtime:
                    try:
                        callback("modified", p_str)
                    except Exception:
                        pass
            for p_str in baseline:
                if p_str not in cur:
                    try:
                        callback("deleted", p_str)
                    except Exception:
                        pass
            baseline = cur

    th = threading.Thread(target=_poll, daemon=True)
    th.start()
    return PathWatcher(stop_ev, th)


def get_system_appearance() -> dict[str, Any]:
    """Inspect OS dark/light mode and accent color (`{mode, is_dark, accent}`)."""
    is_dark = True
    accent = "#0a84ff"
    try:
        if sys.platform == "darwin":
            res = subprocess.run(["defaults", "read", "-g", "AppleInterfaceStyle"], capture_output=True, text=True, timeout=3.0)
            is_dark = res.returncode == 0 and "dark" in res.stdout.lower()
            acc = subprocess.run(["defaults", "read", "-g", "AppleAccentColor"], capture_output=True, text=True, timeout=3.0)
            mac_accents = {
                "-1": "#8e8e93",
                "0": "#ff3b30",
                "1": "#ff9500",
                "2": "#ffcc00",
                "3": "#28cd41",
                "4": "#0a84ff",
                "5": "#af52de",
                "6": "#ff2d55",
            }
            if acc.returncode == 0:
                accent = mac_accents.get(acc.stdout.strip(), accent)
        elif os.name == "nt":
            import winreg  # type: ignore

            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
            ) as key:
                val, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
                is_dark = int(val) == 0
        else:
            res = subprocess.run(["gsettings", "get", "org.gnome.desktop.interface", "color-scheme"], capture_output=True, text=True, timeout=3.0)
            if res.returncode == 0:
                is_dark = "dark" in res.stdout.lower()
    except Exception:
        pass
    return {"mode": "dark" if is_dark else "light", "is_dark": is_dark, "accent": accent}


def watch_system_appearance(
    callback: Callable[[dict[str, Any]], Any],
    interval_ms: int = 2000,
) -> PathWatcher:
    """Poll OS dark/light mode changes and invoke `callback(appearance_dict)` when changed."""
    stop_ev = threading.Event()
    last = get_system_appearance()
    interval_sec = max(0.2, float(interval_ms) / 1000.0)

    def _poll() -> None:
        nonlocal last
        while not stop_ev.wait(interval_sec):
            cur = get_system_appearance()
            if cur != last:
                last = cur
                try:
                    callback(cur)
                except Exception:
                    pass

    th = threading.Thread(target=_poll, daemon=True)
    th.start()
    return PathWatcher(stop_ev, th)


class SingleInstanceLock:
    """Advisory single-instance lock handle (`acquired`, `release()`)."""

    def __init__(self, acquired: bool, lock_path: Path, fh: Any = None) -> None:
        self.acquired = acquired
        self.lock_path = lock_path
        self._fh = fh

    def release(self) -> None:
        if not self._fh:
            return
        fh = self._fh
        self._fh = None
        try:
            if os.name == "nt":
                import msvcrt  # type: ignore
                try:
                    msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
                except OSError:
                    pass
            else:
                import fcntl  # type: ignore
                try:
                    fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
                except OSError:
                    pass
        finally:
            try:
                fh.close()
            except Exception:
                pass

    close = release

    def __enter__(self) -> SingleInstanceLock:
        return self

    def __exit__(self, *_: Any) -> None:
        self.release()


def request_single_instance_lock(app_id: str) -> SingleInstanceLock:
    """Acquire an OS advisory file lock scoped to `app_id` without deleting held locks on contention."""
    lock_dir = get_app_state_dir(app_id)
    lock_dir.mkdir(parents=True, exist_ok=True)
    lock_path = lock_dir / "instance.lock"
    fh = open(lock_path, "a+", encoding="utf-8")
    try:
        if os.name == "nt":
            import msvcrt  # type: ignore
            try:
                msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                fh.close()
                return SingleInstanceLock(False, lock_path, None)
        else:
            import fcntl  # type: ignore
            try:
                fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except (BlockingIOError, OSError):
                fh.close()
                return SingleInstanceLock(False, lock_path, None)
        fh.seek(0)
        fh.truncate()
        fh.write(f"{os.getpid()}\n")
        fh.flush()
        return SingleInstanceLock(True, lock_path, fh)
    except Exception:
        fh.close()
        return SingleInstanceLock(False, lock_path, None)


class SleepInhibitor:
    """Handle for OS idle-sleep inhibition (`active`, `release()`, `stop()`)."""

    def __init__(self, proc: subprocess.Popen[Any] | None = None) -> None:
        self._proc = proc

    @property
    def active(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def release(self) -> None:
        if self._proc is not None:
            try:
                self._proc.terminate()
                self._proc.wait(timeout=1.5)
            except Exception:
                try:
                    self._proc.kill()
                except Exception:
                    pass
            self._proc = None

    stop = release

    def __enter__(self) -> SleepInhibitor:
        return self

    def __exit__(self, *_: Any) -> None:
        self.release()


def prevent_sleep(reason: str = "py_simplegui active") -> SleepInhibitor:
    """Prevent OS idle sleep until `.release()` / `.stop()` is called or process exits."""
    try:
        if sys.platform == "darwin" and shutil.which("caffeinate"):
            proc = subprocess.Popen(["caffeinate", "-diu", "-w", str(os.getpid())])
            return SleepInhibitor(proc)
        if sys.platform.startswith("linux") and shutil.which("systemd-inhibit"):
            proc = subprocess.Popen(
                ["systemd-inhibit", "--what=idle", f"--why={reason}", "sleep", "infinity"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return SleepInhibitor(proc)
    except Exception:
        pass
    return SleepInhibitor(None)


def set_dock_badge(label: int | str | None = None) -> bool:
    """Set the macOS Dock icon badge text (or clear with None/0/empty string)."""
    badge = "" if label in (None, 0, "") else str(label)
    if sys.platform == "darwin":
        try:
            from AppKit import NSApp  # type: ignore
            if NSApp is not None:
                tile = NSApp.dockTile()
                tile.setBadgeLabel_(badge if badge else None)
                return True
        except Exception:
            pass
    return False


def pick_file(title: str = "Select File") -> str | None:
    """Standalone OS file picker helper without requiring a window instance."""
    if sys.platform == "darwin":
        script = "on run argv\n  return POSIX path of (choose file with prompt (item 1 of argv))\nend run"
        res = subprocess.run(
            ["osascript", "-e", script, "--", str(title)],
            capture_output=True,
            text=True,
            timeout=120.0,
        )
        return res.stdout.strip() or None if res.returncode == 0 else None
    try:
        import tkinter as tk
        from tkinter import filedialog
        root = tk.Tk()
        root.withdraw()
        val = filedialog.askopenfilename(title=title)
        root.destroy()
        return val or None
    except Exception:
        return None


def pick_files(title: str = "Select Files") -> list[str]:
    """Standalone OS multi-file picker helper."""
    if sys.platform == "darwin":
        script = (
            "on run argv\n"
            "  set chosen to choose file with prompt (item 1 of argv) with multiple selections allowed\n"
            '  set out to ""\n'
            "  repeat with f in chosen\n"
            "    set out to out & POSIX path of f & linefeed\n"
            "  end repeat\n"
            "  return out\n"
            "end run"
        )
        res = subprocess.run(["osascript", "-e", script, "--", str(title)], capture_output=True, text=True, timeout=120.0)
        if res.returncode == 0:
            return [line.strip() for line in res.stdout.splitlines() if line.strip()]
        return []
    try:
        import tkinter as tk
        from tkinter import filedialog
        root = tk.Tk()
        root.withdraw()
        vals = filedialog.askopenfilenames(title=title)
        root.destroy()
        return list(vals)
    except Exception:
        return []


def pick_folder(title: str = "Select Folder") -> str | None:
    """Standalone OS folder picker helper."""
    if sys.platform == "darwin":
        script = "on run argv\n  return POSIX path of (choose folder with prompt (item 1 of argv))\nend run"
        res = subprocess.run(
            ["osascript", "-e", script, "--", str(title)],
            capture_output=True,
            text=True,
            timeout=120.0,
        )
        return res.stdout.strip() or None if res.returncode == 0 else None
    try:
        import tkinter as tk
        from tkinter import filedialog
        root = tk.Tk()
        root.withdraw()
        val = filedialog.askdirectory(title=title)
        root.destroy()
        return val or None
    except Exception:
        return None


def save_file_dialog(title: str = "Save File", default_name: str = "untitled.txt") -> str | None:
    """Standalone OS save-file picker helper."""
    if sys.platform == "darwin":
        script = "on run argv\n  return POSIX path of (choose file name with prompt (item 1 of argv) default name (item 2 of argv))\nend run"
        res = subprocess.run(["osascript", "-e", script, "--", str(title), str(default_name)], capture_output=True, text=True, timeout=120.0)
        return res.stdout.strip() or None if res.returncode == 0 else None
    try:
        import tkinter as tk
        from tkinter import filedialog
        root = tk.Tk()
        root.withdraw()
        val = filedialog.asksaveasfilename(title=title, initialfile=default_name)
        root.destroy()
        return val or None
    except Exception:
        return None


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
writeClipboardImage = write_clipboard_image
readClipboardImage = read_clipboard_image
openUrl = open_url
openPath = open_path
revealInFolder = reveal_in_folder
show_item_in_folder = reveal_in_folder
showItemInFolder = reveal_in_folder
openExternal = open_external
openExternalTarget = open_external_target
writeFileAtomic = write_file_atomic
forceExit = force_exit
resolveUserPath = resolve_user_path
getAppConfigDir = get_app_config_dir
getAppDataDir = get_app_data_dir
getAppCacheDir = get_app_cache_dir
getAppLogDir = get_app_log_dir
getAppRuntimeDir = get_app_runtime_dir
getAppConfigFile = get_app_config_file
getAppStateFile = get_app_state_file
buildOpenPathCommand = build_open_path_command
buildRevealInFolderCommand = build_reveal_in_folder_command
buildOpenInTerminalCommand = build_open_in_terminal_command
buildNotifyCommand = build_notify_command
moveSingleToXdgTrash = move_single_to_xdg_trash
parseMacAccentColor = parse_mac_accent_color
parseWindowsDwmAccent = parse_windows_dwm_accent
parseLinuxColorScheme = parse_linux_color_scheme
openInTerminal = open_in_terminal
openInEditor = open_in_editor
moveToTrash = move_to_trash
trashItem = move_to_trash
send_notification = notify
getDisplays = get_displays
getPrimaryDisplay = get_primary_display
getSystemPlaces = get_system_places
isKeychainAvailable = is_keychain_available
getSecret = get_secret
setSecret = set_secret
deleteSecret = delete_secret
watchPath = watch_path
getSystemAppearance = get_system_appearance
watchSystemAppearance = watch_system_appearance
requestSingleInstanceLock = request_single_instance_lock
preventSleep = prevent_sleep
setDockBadge = set_dock_badge
pickFile = pick_file
pickFiles = pick_files
pickFolder = pick_folder
saveFileDialog = save_file_dialog

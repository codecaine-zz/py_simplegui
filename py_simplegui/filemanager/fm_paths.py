"""Pure path validation, protection rules, classification, and human-friendly FS error messages.

Strictly ported from `bun_rad_studio/src/features/filemanager/fmPaths.ts`.
"""
from __future__ import annotations

import errno
import os
import posixpath
import ntpath
import re
import sys
import urllib.parse
from dataclasses import dataclass
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Callable, Literal, Optional, Sequence

Platform = Literal["win32", "darwin", "linux"]
MAX_NAME_LENGTH = 255

_WINDOWS_RESERVED = frozenset(
    ["CON", "PRN", "AUX", "NUL"]
    + [f"COM{i}" for i in range(1, 10)]
    + [f"LPT{i}" for i in range(1, 10)]
)


class FmError(Exception):
    """Structured File Manager error with machine-readable code and optional details."""

    def __init__(self, code: str, message: str, details: object = None, status: int | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details
        self.status = status


def platform_name(raw: Optional[str] = None) -> Platform:
    val = raw if raw is not None else sys.platform
    if val in ("win32", "cygwin", "msys"):
        return "win32"
    if val == "darwin":
        return "darwin"
    return "linux"


def path_module(platform: Platform, sample: Optional[str] = None):
    if sys.platform == "win32" and isinstance(sample, str) and (
        re.match(r"^[A-Za-z]:[\\/]", sample) or sample.startswith("\\")
    ):
        return ntpath
    if sys.platform != "win32" and isinstance(sample, str) and sample.startswith("/") and not sample.startswith("//"):
        return posixpath
    return ntpath if platform == "win32" else posixpath


def system_file_manager_name(platform: Optional[Platform] = None) -> str:
    plat = platform or platform_name()
    if plat == "win32":
        return "File Explorer"
    if plat == "darwin":
        return "Finder"
    return "your file manager"


def clean_name(name: object) -> str:
    return name.strip() if isinstance(name, str) else ""


def validate_name(name: object, platform: Optional[Platform] = None) -> Optional[str]:
    plat = platform or platform_name()
    if not isinstance(name, str):
        return "Type a name."
    n = name.strip()
    if not n:
        return "Type a name."
    if n in (".", ".."):
        return f'"{n}" can\'t be used as a name.'
    if "\0" in n:
        return "A name can't contain an invisible null character."
    if "/" in n:
        return 'A name can\'t contain a "/" (it separates folders).'
    if plat == "win32":
        if re.search(r'[\\:*?"<>|]', n):
            return 'A name can\'t contain any of these characters: \\ : * ? " < > |'
        if re.search(r"[\x00-\x1f]", n):
            return "A name can't contain control characters."
        if n.endswith(".") or n.endswith(" "):
            return "On Windows a name can't end with a dot or a space."
        stem = n.split(".")[0].strip().upper()
        if stem in _WINDOWS_RESERVED:
            return f'"{stem}" is reserved by Windows and can\'t be used as a name.'
        if len(n) > MAX_NAME_LENGTH:
            return f"That name is too long (the limit is {MAX_NAME_LENGTH} characters)."
    else:
        if len(n.encode("utf-8")) > MAX_NAME_LENGTH:
            return f"That name is too long (the limit is {MAX_NAME_LENGTH} bytes, and some characters take more than one)."
    return None


def split_name(name: str) -> tuple[str, str]:
    m = re.search(r"\.(tar\.(?:gz|bz2|xz|zst|lz4|lzma))$", name, re.IGNORECASE)
    if m and m.start() > 0:
        return name[: m.start()], name[m.start() :]
    dot = name.rfind(".")
    if dot <= 0 or dot == len(name) - 1:
        return name, ""
    return name[:dot], name[dot:]


def unique_name(name: str, exists_fn: Callable[[str], bool], style: Literal["number", "copy"] = "number") -> str:
    if not exists_fn(name):
        return name
    base, ext = split_name(name)
    for i in range(1, 10_000):
        if style == "copy":
            candidate = f"{base} copy{ext}" if i == 1 else f"{base} copy {i}{ext}"
        else:
            candidate = f"{base} ({i + 1}){ext}"
        if not exists_fn(candidate):
            return candidate
    raise FmError("NO_FREE_NAME", "Could not find a free name.")


_POSIX_TOP = frozenset([
    "/bin", "/boot", "/dev", "/etc", "/lib", "/lib32", "/lib64", "/libexec",
    "/proc", "/root", "/run", "/sbin", "/sys", "/usr", "/var",
    "/home", "/Users", "/Volumes", "/System", "/Library", "/Applications",
    "/private", "/private/etc", "/private/var", "/private/tmp",
    "/cores", "/opt", "/mnt", "/media", "/srv",
])
_POSIX_TOP_LOWER = frozenset(p.lower() for p in _POSIX_TOP)
_POSIX_SYSTEM_INSIDE = (
    "/bin", "/boot", "/dev", "/etc", "/lib", "/lib32", "/lib64", "/libexec",
    "/proc", "/sbin", "/sys", "/usr", "/System", "/private/etc",
)
_POSIX_SYSTEM_ALLOWED_INSIDE = ("/usr/local",)
_HOME_SUBFOLDERS = (
    "Desktop", "Documents", "Downloads", "Pictures", "Music",
    "Movies", "Videos", "Public", "Library", "AppData", "Templates",
)
_WIN_TOP = frozenset([
    "windows", "program files", "program files (x86)", "programdata",
    "users", "system volume information", "$recycle.bin", "recovery",
])
_WIN_SYSTEM_INSIDE = frozenset([
    "windows", "system volume information", "$recycle.bin", "recovery",
])


def _normalize_win_protected_input(raw: str) -> str:
    s = raw.replace("/", "\\")
    m = re.match(r"^\\\\[?.]\\UNC\\([^\\]+)\\([^\\]+)(.*)$", s, re.IGNORECASE)
    if m:
        s = f"\\\\{m.group(1)}\\{m.group(2)}{m.group(3) or ''}"
    else:
        s = re.sub(r"^\\\\[?.]\\(?=[A-Za-z]:(?:\\|$))", "", s, flags=re.IGNORECASE)
        s = re.sub(r"^\\\\[?.]\\GlobalRoot\\", r"\\\\?\\", s, flags=re.IGNORECASE)
    m2 = re.match(r"^\\\\(?:localhost|127(?:\.\d{1,3}){3}|::1|\.)\\([A-Za-z])\$(?:\\(.*))?$", s, re.IGNORECASE)
    if m2:
        drive = m2.group(1).upper()
        rest = m2.group(2) or ""
        s = f"{drive}:\\{rest}" if rest else f"{drive}:\\"
    return s


def _same_or_inside_mod(child: str, parent: str, mod, ci: bool) -> bool:
    a = child.lower() if ci else child
    b = parent.lower() if ci else parent
    if a == b:
        return True
    try:
        rel = mod.relpath(a, b)
    except ValueError:
        return False
    return rel != "" and rel != "." and rel != ".." and not rel.startswith(".." + mod.sep) and not mod.isabs(rel)


def protected_reason(
    target: str,
    *,
    platform: Optional[Platform] = None,
    home: str,
    extra_protected: Sequence[str] = (),
    kind: Literal["modify", "create"] = "modify",
) -> Optional[str]:
    plat = platform or platform_name()
    norm_target = _normalize_win_protected_input(target) if plat == "win32" else target
    norm_home = _normalize_win_protected_input(home) if plat == "win32" else home
    mod = path_module(plat, norm_target)
    ci = plat != "linux"
    t = posixpath.normpath(norm_target) if mod is posixpath else ntpath.normpath(norm_target)
    h = posixpath.normpath(norm_home) if mod is posixpath else ntpath.normpath(norm_home)

    for extra in extra_protected:
        norm_extra = _normalize_win_protected_input(extra) if plat == "win32" else extra
        ep = mod.normpath(norm_extra)
        if _same_or_inside_mod(t, ep, mod, ci):
            return "This folder belongs to the File Manager's Recycle Bin. Use the Recycle Bin to restore or delete items."

    if plat == "win32":
        if re.match(r"^\\\\[?.]\\", norm_target, re.IGNORECASE):
            return "This device or volume path can't be changed from here."
        drive, tail = ntpath.splitdrive(t)
        root_len = len(drive) + (1 if tail.startswith("\\") else 0)
        segments = [s.rstrip(". ") for s in t[root_len:].split("\\") if s]
        if drive.startswith("\\\\") and not segments:
            return "This is the top of a network location and can't be changed here."
        if kind == "modify" and not segments:
            return "This is the top of a drive and can't be moved, renamed or deleted."
        first = segments[0].lower() if segments else ""
        if kind == "modify" and len(segments) == 1 and first in _WIN_TOP:
            return "This is a system folder that Windows needs to work, so it can't be moved, renamed or deleted."
        if segments and first in _WIN_SYSTEM_INSIDE:
            return "This is inside a system folder that Windows needs to work, so it can't be changed from here."
    else:
        if kind == "modify" and t == "/":
            return "This is the top of the computer's file system and can't be moved, renamed or deleted."
        if kind == "modify" and ((t.lower() in _POSIX_TOP_LOWER) if ci else (t in _POSIX_TOP)):
            return "This is a system folder that your computer needs to work, so it can't be moved, renamed or deleted."
        allowed = any(_same_or_inside_mod(t, a, mod, ci) for a in _POSIX_SYSTEM_ALLOWED_INSIDE)
        if not allowed and any(_same_or_inside_mod(t, s, mod, ci) for s in _POSIX_SYSTEM_INSIDE):
            return "This is inside a system folder that your computer needs to work, so it can't be changed from here."

    if kind == "modify":
        if t == h or (ci and t.lower() == h.lower()):
            return "This is your home folder and can't be moved, renamed or deleted."
        for sub in _HOME_SUBFOLDERS:
            joined = mod.join(h, sub)
            if (t.lower() == joined.lower()) if ci else (t == joined):
                return "This is one of your main personal folders, so it can't be moved, renamed or deleted. You can change what's inside it."
    return None


def is_same_or_inside(child: str, parent: str, platform: Optional[Platform] = None) -> bool:
    plat = platform or platform_name()
    nc = _normalize_win_protected_input(child) if plat == "win32" else child
    np = _normalize_win_protected_input(parent) if plat == "win32" else parent
    mod = path_module(plat, nc)
    return _same_or_inside_mod(mod.normpath(nc), mod.normpath(np), mod, plat != "linux")


def file_url_to_path(text: str, platform: Optional[Platform] = None) -> Optional[str]:
    plat = platform or platform_name()
    try:
        parsed = urllib.parse.urlparse(text)
        if parsed.scheme.lower() != "file":
            return None
        if re.search(r"%2f", parsed.path, re.IGNORECASE):
            return None
        if plat == "win32":
            if re.search(r"%5c", parsed.path, re.IGNORECASE):
                return None
            body = urllib.parse.unquote(parsed.path)
            host = (parsed.hostname or "").lower()
            if host and host != "localhost":
                out = f"\\\\{parsed.hostname}" + body.replace("/", "\\")
            else:
                out = re.sub(r"^/([A-Za-z]:)", r"\1", body).replace("/", "\\")
            out = ntpath.normpath(out)
        else:
            host = (parsed.hostname or "").lower()
            if host and host != "localhost":
                return None
            body = urllib.parse.unquote(parsed.path)
            if not body:
                return None
            out = posixpath.normpath(body)
        if not out or "\0" in out:
            return None
        return out
    except Exception:
        return None


def path_to_file_url(path: str) -> str:
    try:
        return Path(path).resolve().as_uri()
    except Exception:
        return "file://" + urllib.parse.quote(path)


def parse_typed_path(input_str: object, cwd: str, home: str, platform: Optional[Platform] = None) -> Optional[str]:
    plat = platform or platform_name()
    mod = path_module(plat, home)
    text = input_str.strip() if isinstance(input_str, str) else ""
    if not text or "\0" in text:
        return None
    if (text.startswith('"') and text.endswith('"')) or (text.startswith("'") and text.endswith("'")):
        text = text[1:-1].strip()
    if not text:
        return None
    if re.match(r"^file://", text, re.IGNORECASE):
        return file_url_to_path(text, plat) if len(text) > 7 else None

    host_home = str(Path.home())
    is_host_home = (plat == "win32") == (sys.platform == "win32") and bool(host_home) and (
        mod.normpath(home).lower() == mod.normpath(host_home).lower()
        if plat == "win32"
        else mod.normpath(home) == mod.normpath(host_home)
    )
    app_data = (os.environ.get("APPDATA") if is_host_home else None) or mod.join(home, "AppData", "Roaming")
    local_app_data = (os.environ.get("LOCALAPPDATA") if is_host_home else None) or mod.join(home, "AppData", "Local")
    temp_dir = (
        (os.environ.get("TEMP") or os.environ.get("TMP") if is_host_home else None) or mod.join(local_app_data, "Temp")
        if plat == "win32"
        else (os.environ.get("TMPDIR") or os.environ.get("TMP") or os.environ.get("TEMP") if is_host_home else None) or "/tmp"
    )

    def _lookup(raw_key: str) -> Optional[str]:
        k = raw_key.upper()
        if k in ("HOME", "USERPROFILE", "HOMEPATH"):
            return home
        if k == "APPDATA":
            return app_data
        if k == "LOCALAPPDATA":
            return local_app_data
        if k in ("TMPDIR", "TEMP", "TMP"):
            return temp_dir
        return None

    text = re.sub(r"%([A-Za-z_][A-Za-z0-9_]*)%", lambda m: _lookup(m.group(1)) or m.group(0), text)
    text = re.sub(
        r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}|\$([A-Za-z_][A-Za-z0-9_]*)",
        lambda m: _lookup(m.group(1) or m.group(2)) or m.group(0),
        text,
    )
    if text == "~":
        return mod.normpath(home)
    if re.match(r"^~[\\/]", text):
        return mod.normpath(mod.join(home, text[2:]))
    if plat == "win32":
        text = text.replace("/", "\\")
        if re.match(r"^[A-Za-z]:$", text):
            text += "\\"
    return mod.normpath(text) if mod.isabs(text) else mod.normpath(mod.join(cwd, text))


@dataclass(frozen=True)
class FileKind:
    kind: str
    icon: str
    label: str
    preview: Optional[Literal["image", "text"]]
    program: bool


ALL_IMAGE_EXTS = (
    "png", "jpg", "jpeg", "gif", "webp", "bmp", "svg", "svgz", "ico",
    "tif", "tiff", "heic", "heif", "avif", "raw", "psd", "cr2", "cr3",
    "nef", "arw", "dng", "orf", "rw2", "pef", "srw", "raf", "tga",
    "ppm", "pgm", "pbm", "pnm", "pam", "hdr", "exr", "dds", "pcx",
    "jp2", "j2k", "jpf", "jxl", "icns", "cur", "qoi", "sgi", "rgb",
    "xbm", "xpm", "wbmp", "pict", "pct", "iff", "lbm", "jfif", "pjpeg",
    "pjp", "apng",
)
IMAGE_PREVIEW = frozenset(ALL_IMAGE_EXTS)

_EXT_GROUPS: tuple[tuple[str, str, str, tuple[str, ...]], ...] = (
    ("image", "🖼️", "image", ALL_IMAGE_EXTS),
    ("video", "🎞️", "video", ("mp4", "mov", "mkv", "avi", "webm", "wmv", "flv", "m4v", "mpg", "mpeg")),
    ("audio", "🎵", "audio file", ("mp3", "wav", "flac", "aac", "ogg", "m4a", "wma", "opus", "aiff", "mid", "midi")),
    ("pdf", "📕", "PDF document", ("pdf",)),
    ("document", "📄", "document", (
        "doc", "docx", "odt", "rtf", "rtfd", "pages", "epub", "ibooks", "mobi", "fb2",
        "textbundle", "scriv", "ulysses", "oo3", "mindnode", "graffle", "playground", "playgroundbook",
    )),
    ("spreadsheet", "📊", "spreadsheet", ("xls", "xlsx", "xlsm", "ods", "csv", "tsv", "numbers")),
    ("presentation", "📽️", "presentation", ("ppt", "pptx", "ppsx", "odp", "key")),
    ("archive", "🗜️", "archive", (
        "zip", "rar", "7z", "tar", "gz", "tgz", "bz2", "tbz2", "tbz", "xz", "txz",
        "zst", "tzst", "lzma", "tlz", "lz4", "br", "z", "cab", "iso", "whl", "cbz",
        "cpio", "lzh", "lha", "xar", "ar", "ipa", "xpi",
    )),
    ("code", "💻", "source file", (
        "js", "mjs", "cjs", "ts", "tsx", "jsx", "py", "rb", "go", "rs", "java", "kt", "swift",
        "c", "h", "cpp", "hpp", "cs", "php", "html", "htm", "css", "scss", "json", "xml",
        "yaml", "yml", "toml", "sql", "lua", "dart", "vue", "svelte", "ps1", "bat", "cmd",
        "sh", "bash", "zsh", "v", "vsh", "vv", "zig", "nim", "ex", "exs", "erl", "hs", "ml",
        "clj", "scala", "groovy", "r", "jl", "pl", "pm", "fs", "fsx", "vb", "asm", "s", "m",
        "mm", "cc", "cxx", "hh", "hxx", "mts", "cts", "jsonc", "less", "sass", "graphql",
        "proto", "cmake", "gradle", "tf", "sol", "wat", "fish", "ksh",
    )),
    ("text", "📝", "text file", (
        "txt", "md", "markdown", "log", "ini", "cfg", "conf", "env", "gitignore", "rst", "tex", "nfo",
    )),
    ("program", "⚙️", "program", (
        "exe", "msi", "app", "command", "jar", "apk", "appimage", "scr", "com", "run",
        "vbs", "deb", "rpm", "pkg",
    )),
    ("disk-image", "💿", "disk image", ("dmg", "img", "vhd", "vmdk")),
    ("font", "🔤", "font", ("ttf", "otf", "woff", "woff2", "ttc", "eot")),
)

_LANGUAGE_NAMES = {
    "v": "V", "vsh": "V", "vv": "V", "zig": "Zig", "nim": "Nim",
    "ex": "Elixir", "exs": "Elixir", "erl": "Erlang", "hs": "Haskell",
    "ml": "OCaml", "clj": "Clojure", "jl": "Julia", "fs": "F#", "fsx": "F#",
    "sol": "Solidity", "wat": "WebAssembly text", "tf": "Terraform",
    "proto": "Protocol Buffers", "graphql": "GraphQL",
}

_BY_EXT: dict[str, tuple[str, str, str]] = {}
for _k, _ic, _noun, _exts in _EXT_GROUPS:
    for _ext in _exts:
        _BY_EXT.setdefault(_ext, (_k, _ic, _noun))

PROGRAM_EXTS = frozenset([
    "exe", "msi", "msp", "msix", "appx", "bat", "cmd", "com", "scr", "pif", "cpl", "msc", "scf",
    "reg", "hta", "lnk", "url", "ps1", "vbs", "vbe", "js", "jse", "wsf", "wsh", "jar", "app",
    "command", "terminal", "workflow", "action", "scpt", "applescript", "webloc", "inetloc",
    "desktop", "sh", "bash", "zsh", "run", "appimage", "deb", "rpm", "pkg", "dmg", "apk",
])

DOCUMENT_PACKAGE_EXTS = (
    "epub", "ibooks", "rtfd", "textbundle", "scriv", "ulysses",
    "pages", "numbers", "key", "playground", "playgroundbook",
    "oo3", "mindnode", "graffle",
)


def extension_of(name: str) -> str:
    _, ext = split_name(name)
    return ext.lstrip(".").lower()


def is_document_package_name(name: str) -> bool:
    return bool(
        re.search(
            r"\.(?:epub|ibooks|rtfd|textbundle|scriv|ulysses|pages|numbers|key|playground|playgroundbook|oo3|mindnode|graffle)$",
            name.strip(),
            re.IGNORECASE,
        )
    )


def classify(name: str, is_dir: bool, has_exec_bit: bool = False) -> FileKind:
    if is_dir:
        lower = name.lower()
        if lower.endswith((".app", ".workflow", ".action")):
            return FileKind("program", "⚙️", "Application", None, True)
        if lower.endswith((".epub", ".ibooks")):
            return FileKind("document", "📕", "document", None, False)
        if lower.endswith(".numbers"):
            return FileKind("spreadsheet", "📊", "spreadsheet", None, False)
        if lower.endswith(".key"):
            return FileKind("presentation", "📽️", "presentation", None, False)
        if lower.endswith((".playground", ".playgroundbook")):
            return FileKind("document", "💻", "document", None, False)
        if is_document_package_name(lower):
            return FileKind("document", "📄", "document", None, False)
        return FileKind("folder", "📁", "Folder", None, False)

    ext = extension_of(name)
    last_part = ext[ext.rfind(".") + 1 :] if "." in ext else ext
    group = _BY_EXT.get(last_part)
    program = last_part in PROGRAM_EXTS or has_exec_bit
    if not group:
        return FileKind(
            "program" if program else "other",
            "⚙️" if program else "📃",
            f"{ext.upper()} file" if ext else "File",
            None,
            program,
        )
    kind, icon, noun = group
    if kind == "code" and last_part in _LANGUAGE_NAMES:
        label = f"{_LANGUAGE_NAMES[last_part]} source file"
    elif kind in ("image", "video", "code", "text"):
        label = f"{ext.upper()} {noun}" if ext else noun
    else:
        label = noun
    preview: Optional[Literal["image", "text"]] = (
        "image" if ext in IMAGE_PREVIEW else ("text" if kind in ("code", "text") else None)
    )
    return FileKind(kind, icon, label, preview, program or kind == "program")


def is_hidden_name(name: str, platform: Optional[Platform] = None) -> bool:
    if name.startswith("."):
        return True
    plat = platform or platform_name()
    if plat == "win32":
        return name.lower() in (
            "desktop.ini", "thumbs.db", "$recycle.bin",
            "system volume information", "ntuser.dat",
            "pagefile.sys", "hiberfil.sys", "swapfile.sys",
        )
    return False


def format_size(size_bytes: int | float) -> str:
    if not isinstance(size_bytes, (int, float)) or size_bytes < 0:
        return ""
    if size_bytes < 1024:
        b = int(size_bytes)
        return f"{b} byte" + ("" if b == 1 else "s")
    units = ("KB", "MB", "GB", "TB", "PB")
    value = float(size_bytes) / 1024.0
    i = 0
    while value >= 1024.0 and i < len(units) - 1:
        value /= 1024.0
        i += 1
    rounded = int(round(value)) if value >= 100 else round(value * 10) / 10
    if isinstance(rounded, float) and rounded.is_integer():
        rounded = int(rounded)
    return f"{rounded} {units[i]}"


_ERRNO_MAP: dict[int, tuple[str, str]] = {
    errno.ENOENT: ("ENOENT", "That item doesn't exist any more. It may have been moved or deleted by another program."),
    errno.EEXIST: ("EEXIST", "An item with that name already exists."),
    errno.ENOTEMPTY: ("ENOTEMPTY", "That folder isn't empty."),
    errno.ENOSPC: ("ENOSPC", "There isn't enough free space on the disk."),
    errno.EDQUOT: ("EDQUOT", "Your disk space quota is used up."),
    errno.EBUSY: ("EBUSY", "That item is in use by another program. Close the program and try again."),
    errno.EISDIR: ("EISDIR", "That is a folder, not a file."),
    errno.ENOTDIR: ("ENOTDIR", "That is a file, not a folder."),
    errno.EROFS: ("EROFS", "That disk is read-only, so nothing can be changed on it."),
    errno.ENAMETOOLONG: ("ENAMETOOLONG", "That name or path is too long."),
    errno.ELOOP: ("ELOOP", "That item is a link that points back to itself."),
    errno.EMFILE: ("EMFILE", "Too many files are open at once. Try again with fewer items."),
    errno.ENFILE: ("ENFILE", "Too many files are open at once. Try again with fewer items."),
    errno.EXDEV: ("EXDEV", "That can't be moved directly between those disks."),
    errno.EINVAL: ("EINVAL", "That isn't allowed here."),
}


def describe_fs_error(err: BaseException, what: str = "do that") -> dict[str, str]:
    if isinstance(err, FmError):
        return {"code": err.code, "message": err.message}
    eno = getattr(err, "errno", None)
    if eno in (errno.EACCES, errno.EPERM):
        code = "EPERM" if eno == errno.EPERM else "EACCES"
        return {
            "code": code,
            "message": f"You don't have permission to {what}. Check that the item isn't locked or owned by another user.",
        }
    if eno in _ERRNO_MAP:
        code, msg = _ERRNO_MAP[eno]
        return {"code": code, "message": msg}
    msg = str(err).strip()
    return {
        "code": "UNKNOWN",
        "message": f"Something went wrong: {msg}" if msg else "Something went wrong.",
    }

"""Folder listing, properties, folder sizes, sidebar places/drives, search, rich previews, and Quick Look `/api/raw` handler.

Ported from `bun_rad_studio/src/features/filemanager/fmList.ts`, `fmPreview.ts`, and `fmQuickLook.ts`.
"""
from __future__ import annotations

import datetime as _dt
import gzip
import hashlib
import json
import os
import re
import secrets
import shutil
import sqlite3
import stat
import subprocess
import tarfile
import tempfile
import threading
import time
import urllib.parse
import zipfile
from collections import deque
from pathlib import Path
from typing import Any, Optional

from .fm_core import (
    FmContext,
    absolute_path,
    assert_folder,
    deepest_real_path,
    path_api,
)
from .fm_paths import (
    FmError,
    classify,
    describe_fs_error,
    extension_of,
    format_size,
    is_document_package_name,
    is_hidden_name,
    is_same_or_inside,
    system_file_manager_name,
)

MAX_LIST_ENTRIES = 50_000
PREVIEW_BYTES = 64 * 1024
MAX_RAW_BYTES = 100 * 1024 * 1024

AUDIO_MIME: dict[str, str] = {
    "mp3": "audio/mpeg", "wav": "audio/wav", "m4a": "audio/mp4",
    "aac": "audio/aac", "flac": "audio/flac", "ogg": "audio/ogg",
    "oga": "audio/ogg", "opus": "audio/ogg", "weba": "audio/webm",
}
VIDEO_MIME: dict[str, str] = {
    "mp4": "video/mp4", "m4v": "video/mp4", "mov": "video/quicktime",
    "webm": "video/webm", "ogv": "video/ogg",
}
MEDIA_MIME: dict[str, str] = {**AUDIO_MIME, **VIDEO_MIME}

RAW_MIME: dict[str, str] = {
    "png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg",
    "jfif": "image/jpeg", "pjpeg": "image/jpeg", "pjp": "image/jpeg",
    "gif": "image/gif", "webp": "image/webp", "svg": "image/svg+xml",
    "svgz": "image/svg+xml", "ico": "image/x-icon", "cur": "image/x-icon",
    "bmp": "image/bmp", "apng": "image/apng", "avif": "image/avif",
}

FONT_MIME: dict[str, str] = {
    "ttf": "font/ttf", "otf": "font/otf", "woff": "font/woff",
    "woff2": "font/woff2", "ttc": "font/collection",
}

THUMB_EXTS = frozenset([
    "pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx", "pages", "numbers", "key",
    "rtf", "rtfd", "odt", "ods", "odp", "epub", "heic", "heif", "tif", "tiff",
    "psd", "ai", "eps", "cr2", "cr3", "nef", "arw", "dng", "raw", "usdz",
    "mkv", "avi", "wmv", "flv", "mpg", "mpeg", "3gp",
])

_MAC_SYSTEM_VOLUMES = frozenset(["Recovery", "Preboot", "VM", "Update", "xarts", "iSCPreboot", "Hardware"])
_cached_nobrowse: tuple[float, set[str]] = (0.0, set())
_quicklook_cache: dict[str, str] = {}


def media_kind_of(name: str) -> Optional[str]:
    ext = extension_of(name)
    if ext in AUDIO_MIME:
        return "audio"
    if ext in VIDEO_MIME:
        return "video"
    return None


def wants_thumbnail(name: str) -> bool:
    return extension_of(name) in THUMB_EXTS


def thumbnails_available(ctx: FmContext) -> bool:
    if ctx.platform != "darwin" or ctx.tool_dirs:
        return False
    return bool(shutil.which("qlmanage") or shutil.which("sips"))


def _disk_space(path: str) -> Optional[dict[str, int]]:
    try:
        du = shutil.disk_usage(path)
        return {"freeBytes": int(du.free), "totalBytes": int(du.total)}
    except Exception:
        return None


def folder_stats(root: str, *, max_entries: int = 300_000, time_ms: int = 8000) -> dict[str, Any]:
    deadline = time.monotonic() + (time_ms / 1000.0)
    stats = {"bytes": 0, "files": 0, "folders": 0, "partial": False}
    stack = [root]
    seen = 0
    while stack:
        cur = stack.pop()
        try:
            with os.scandir(cur) as it:
                for entry in it:
                    seen += 1
                    if seen > max_entries or time.monotonic() > deadline:
                        stats["partial"] = True
                        return stats
                    try:
                        if entry.is_symlink():
                            stats["files"] += 1
                        elif entry.is_dir(follow_symlinks=False):
                            stats["folders"] += 1
                            stack.append(entry.path)
                        else:
                            stats["files"] += 1
                            stats["bytes"] += entry.stat(follow_symlinks=False).st_size
                    except OSError:
                        pass
        except OSError:
            continue
    return stats


def _to_entry(ctx: FmContext, dir_path: str, name: str, mod: Any) -> Optional[dict[str, Any]]:
    full = mod.join(dir_path, name)
    try:
        st = os.lstat(full)
    except OSError:
        return None
    is_dir = stat.S_ISDIR(st.st_mode)
    is_symlink = stat.S_ISLNK(st.st_mode)
    broken = False
    target = st
    if is_symlink:
        try:
            target = os.stat(full)
            is_dir = stat.S_ISDIR(target.st_mode)
        except OSError:
            broken = True
    exec_bit = ctx.platform != "win32" and not is_dir and (target.st_mode & 0o111) != 0
    kind = classify(name, is_dir, exec_bit)
    size = 0 if is_dir else int(target.st_size)
    if is_dir and is_document_package_name(name):
        pkg_stats = folder_stats(full, max_entries=500, time_ms=120)
        size = pkg_stats["bytes"]

    return {
        "name": name,
        "path": full,
        "isDir": is_dir,
        "isSymlink": is_symlink,
        "broken": broken,
        "size": size,
        "mtimeMs": round(target.st_mtime * 1000.0, 2),
        "kind": kind.kind,
        "icon": "⛓️‍💥" if broken else ("🔗" if is_symlink and not is_dir else kind.icon),
        "label": "Broken link" if broken else (f"Link to {kind.label.lower()}" if is_symlink else kind.label),
        "hidden": is_hidden_name(name, ctx.platform),
        "program": kind.program,
        "preview": kind.preview,
        "readOnly": ((target.st_mode & 0o200) == 0) if ctx.platform == "win32" else False,
        "mode": None if (ctx.platform == "win32" or is_symlink) else (st.st_mode & 0o7777),
    }


def entry_for(ctx: FmContext, raw_input: Any) -> dict[str, Any]:
    full = absolute_path(ctx, raw_input)
    mod = path_api(ctx)
    name = mod.basename(full)
    dir_path = mod.dirname(full)
    if dir_path == full:
        try:
            st = os.stat(full)
            if stat.S_ISDIR(st.st_mode):
                kind = classify(full, True, False)
                return {
                    "name": name or full, "path": full, "isDir": True, "isSymlink": False,
                    "broken": False, "size": 0, "mtimeMs": round(st.st_mtime * 1000.0, 2),
                    "kind": kind.kind, "icon": kind.icon, "label": kind.label,
                    "hidden": False, "program": False, "preview": None, "readOnly": False,
                    "mode": None if ctx.platform == "win32" else (st.st_mode & 0o7777),
                }
        except OSError:
            pass
    entry = _to_entry(ctx, dir_path, name, mod) if name and dir_path != full else None
    if not entry:
        raise FmError("NOT_FOUND", f'"{name or full}" isn\'t there any more. It may have been moved, renamed or deleted.')
    return entry


def list_folder(ctx: FmContext, raw_input: Any, *, show_hidden: bool = False) -> dict[str, Any]:
    dir_path = absolute_path(ctx, raw_input)
    mod = path_api(ctx)
    assert_folder(dir_path, "That folder")
    try:
        names = os.listdir(dir_path)
    except OSError as exc:
        info = describe_fs_error(exc, "open that folder")
        raise FmError(info["code"], info["message"]) from exc
    visible = names if show_hidden else [n for n in names if not is_hidden_name(n, ctx.platform)]
    total = len(visible)
    sliced = visible[:MAX_LIST_ENTRIES]
    entries = [e for n in sliced if (e := _to_entry(ctx, dir_path, n, mod)) is not None]
    parent = mod.dirname(dir_path)
    return {
        "path": dir_path,
        "parent": None if parent == dir_path else parent,
        "entries": entries,
        "total": total,
        "truncated": total > len(sliced),
    }


def calculate_folder_sizes(ctx: FmContext, inputs: Any) -> dict[str, Any]:
    if not isinstance(inputs, list) or not inputs:
        raise FmError("BAD_REQUEST", "Provide at least one folder path.")
    paths = [absolute_path(ctx, i) for i in inputs[:200]]
    deadline = time.monotonic() + 8.0
    sizes: dict[str, Any] = {}
    for p in paths:
        rem = deadline - time.monotonic()
        if rem <= 0:
            break
        try:
            if os.path.isdir(p) and not os.path.islink(p):
                sizes[p] = folder_stats(p, max_entries=20_000, time_ms=int(min(2500, max(50, rem * 1000))))
        except OSError:
            pass
    return {"sizes": sizes}


def properties_of(ctx: FmContext, inputs: Any) -> dict[str, Any]:
    if not isinstance(inputs, list) or not inputs:
        raise FmError("BAD_REQUEST", "Nothing was selected.")
    paths = [absolute_path(ctx, i) for i in inputs]
    mod = path_api(ctx)
    total_size = 0
    files = 0
    folders = 0
    partial = False
    stats_list: list[tuple[str, os.stat_result]] = []
    deadline = time.monotonic() + 8.0
    first_err: Optional[BaseException] = None

    for p in paths:
        if time.monotonic() > deadline:
            partial = True
            break
        try:
            lst = os.lstat(p)
        except OSError as exc:
            if len(paths) == 1:
                raise
            first_err = first_err or exc
            partial = True
            continue
        stats_list.append((p, lst))
        if stat.S_ISDIR(lst.st_mode):
            rem = max(100, int((deadline - time.monotonic()) * 1000))
            sub = folder_stats(p, time_ms=min(8000, rem))
            total_size += sub["bytes"]
            files += sub["files"]
            folders += sub["folders"]
            partial = partial or sub["partial"]
        else:
            files += 1
            total_size += lst.st_size

    if not stats_list and first_err:
        raise first_err

    first_path, first_lst = stats_list[0]
    single = len(paths) == 1
    link_target = None
    target_stat = first_lst
    if single and stat.S_ISLNK(first_lst.st_mode):
        try:
            link_target = os.readlink(first_path)
        except OSError:
            pass
        try:
            target_stat = os.stat(first_path)
        except OSError:
            target_stat = first_lst

    is_dir = stat.S_ISDIR(target_stat.st_mode) if single else False
    name = (mod.basename(first_path) or first_path) if single else f"{len(paths)} items"
    same_parent = all(mod.dirname(x) == mod.dirname(paths[0]) for x in paths)
    birthtime = getattr(first_lst, "st_birthtime", None)
    return {
        "count": len(paths),
        "name": name,
        "path": first_path if single else None,
        "location": mod.dirname(paths[0]) if same_parent else None,
        "kind": ("Link" if stat.S_ISLNK(first_lst.st_mode) else classify(name, is_dir).label) if single else "Several items",
        "isDir": is_dir,
        "size": total_size,
        "files": files,
        "folders": 0 if (single and not is_dir) else folders,
        "partial": partial,
        "createdMs": round(birthtime * 1000.0, 2) if (single and birthtime) else None,
        "modifiedMs": round(first_lst.st_mtime * 1000.0, 2) if single else None,
        "accessedMs": round(first_lst.st_atime * 1000.0, 2) if single else None,
        "permissions": format(target_stat.st_mode & 0o777, "03o") if (single and ctx.platform != "win32") else None,
        "readOnly": ((target_stat.st_mode & 0o200) == 0) if single else False,
        "linkTarget": link_target,
        "hidden": is_hidden_name(name, ctx.platform) if single else False,
    }


def _read_nobrowse() -> set[str]:
    global _cached_nobrowse
    now = time.monotonic()
    if now - _cached_nobrowse[0] < 5.0:
        return _cached_nobrowse[1]
    hidden: set[str] = set()
    try:
        proc = subprocess.run(["/sbin/mount"], capture_output=True, text=True, timeout=2.0, check=False)
        if proc.returncode == 0:
            for line in proc.stdout.splitlines():
                m = re.match(r"^.+? on (.+) \(([^)]*)\)\s*$", line)
                if m and "nobrowse" in [x.strip() for x in m.group(2).split(",")]:
                    hidden.add(m.group(1))
    except Exception:
        pass
    _cached_nobrowse = (now, hidden)
    return hidden


def _xdg_user_dirs(home: str) -> dict[str, str]:
    out: dict[str, str] = {}
    try:
        txt = Path(home, ".config", "user-dirs.dirs").read_text("utf-8")
        for m in re.finditer(r'^XDG_(\w+)_DIR="([^"]+)"', txt, re.M):
            out[m.group(1)] = re.sub(r"^\$HOME", home, m.group(2))
    except Exception:
        pass
    return out


def list_places(ctx: FmContext) -> dict[str, Any]:
    mod = path_api(ctx)
    xdg = _xdg_user_dirs(ctx.home) if ctx.platform == "linux" else {}
    candidates = [
        ("home", "Home", ctx.home, "🏠"),
        ("desktop", "Desktop", xdg.get("DESKTOP") or mod.join(ctx.home, "Desktop"), "🖥️"),
        ("documents", "Documents", xdg.get("DOCUMENTS") or mod.join(ctx.home, "Documents"), "📄"),
        ("downloads", "Downloads", xdg.get("DOWNLOAD") or mod.join(ctx.home, "Downloads"), "⬇️"),
        ("pictures", "Pictures", xdg.get("PICTURES") or mod.join(ctx.home, "Pictures"), "🖼️"),
        ("music", "Music", xdg.get("MUSIC") or mod.join(ctx.home, "Music"), "🎵"),
        ("videos", "Movies" if ctx.platform == "darwin" else "Videos", xdg.get("VIDEOS") or mod.join(ctx.home, "Movies" if ctx.platform == "darwin" else "Videos"), "🎞️"),
    ]
    places = [
        {"id": pid, "name": pname, "path": ppath, "icon": picon}
        for pid, pname, ppath, picon in candidates
        if pid == "home" or os.path.isdir(ppath)
    ]
    drives: list[dict[str, Any]] = []
    if ctx.platform == "win32":
        for code in range(65, 91):
            root = f"{chr(code)}:\\"
            if os.path.isdir(root):
                drives.append({"id": f"drive-{root}", "name": f"Local Disk ({root[:2]})", "path": root, "icon": "💽", **(_disk_space(root) or {})})
    else:
        drives.append({"id": "drive-root", "name": "Computer", "path": "/", "icon": "💻", **(_disk_space("/") or {})})
        hidden_vols = _read_nobrowse() if ctx.platform == "darwin" else set()
        user = os.path.basename(ctx.home)
        for parent in (["/Volumes"] if ctx.platform == "darwin" else ["/media", "/run/media", "/mnt"]):
            for base in (parent, os.path.join(parent, user)):
                try:
                    names = os.listdir(base)
                except OSError:
                    continue
                for n in names:
                    full = os.path.join(base, n)
                    if base == parent and full == os.path.join(parent, user):
                        continue
                    try:
                        if os.path.islink(full) and os.path.realpath(full) == "/":
                            continue
                    except OSError:
                        continue
                    if full in hidden_vols or (ctx.platform == "darwin" and n in _MAC_SYSTEM_VOLUMES):
                        continue
                    if os.path.isdir(full) and not any(d["path"] == full for d in drives):
                        drives.append({"id": f"drive-{full}", "name": n, "path": full, "icon": "💾", **(_disk_space(full) or {})})

    return {
        "places": places,
        "drives": drives,
        "platform": ctx.platform,
        "fileManagerName": system_file_manager_name(ctx.platform),
        "separator": mod.sep,
        "home": ctx.home,
    }


def name_matcher(query: str):
    q = query.strip().lower()
    if "*" in q or "?" in q:
        q = re.sub(r"\*+", "*", q)[:256]
        pat = "^" + re.escape(q).replace(r"\*", ".*").replace(r"\?", ".") + "$"
        rx = re.compile(pat, re.IGNORECASE)
        return lambda name: bool(rx.search(name))
    return lambda name: q in name.lower()


def search_folder(ctx: FmContext, root_input: Any, query_input: Any, **options: Any) -> dict[str, Any]:
    root = absolute_path(ctx, root_input)
    query = query_input.strip() if isinstance(query_input, str) else ""
    if not query:
        raise FmError("BAD_REQUEST", "Type something to search for.")
    assert_folder(root, "That folder")
    mod = path_api(ctx)
    matches = name_matcher(query)
    show_hidden = bool(options.get("showHidden", False))
    max_results = int(options.get("maxResults") or 1000)
    max_depth = int(options.get("maxDepth") or 12)
    kind_filter = options.get("kind") or None
    deadline = time.monotonic() + (float(options.get("timeMs") or 10_000) / 1000.0)

    out: dict[str, Any] = {"entries": [], "truncated": False, "skipped": 0, "scanned": 0}
    queue: deque[tuple[str, int]] = deque([(root, 0)])
    while queue:
        cur_dir, depth = queue.popleft()
        try:
            it = list(os.scandir(cur_dir))
        except OSError:
            out["skipped"] += 1
            continue
        for d in it:
            name = d.name
            if not show_hidden and is_hidden_name(name, ctx.platform):
                continue
            out["scanned"] += 1
            if time.monotonic() > deadline or len(out["entries"]) >= max_results:
                out["truncated"] = True
                return out
            full = mod.join(cur_dir, name)
            try:
                if d.is_dir(follow_symlinks=False) and not d.is_symlink() and depth < max_depth:
                    queue.append((full, depth + 1))
            except OSError:
                pass
            if matches(name):
                ent = _to_entry(ctx, cur_dir, name, mod)
                if ent and (not kind_filter or ent["isDir"] or ent["kind"] == kind_filter):
                    out["entries"].append({**ent, "folder": cur_dir})
    return out


# ---------------------------------------------------------------------------
# Rich Preview Inspection
# ---------------------------------------------------------------------------

def _sqlite_rich_preview(path: str, size: int) -> Optional[dict[str, Any]]:
    try:
        real = os.path.realpath(path)
        conn = sqlite3.connect(Path(real).as_uri() + "?mode=ro", uri=True, timeout=3.0)
        deadline = time.monotonic() + 3.0
        conn.set_progress_handler(lambda: 1 if time.monotonic() > deadline else 0, 10_000)
        conn.row_factory = sqlite3.Row
    except Exception:
        return None
    try:
        cur = conn.cursor()
        objs = cur.execute(
            "SELECT name, type, sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' AND type IN ('table', 'view') ORDER BY name LIMIT 30"
        ).fetchall()
        tables = []
        for obj in objs:
            tname = obj["name"]
            quoted = '"' + tname.replace('"', '""') + '"'
            try:
                cnt = int(cur.execute(f"SELECT COUNT(*) FROM {quoted}").fetchone()[0])
            except Exception:
                cnt = 0
            cols = []
            try:
                for pr in cur.execute(f"PRAGMA table_info({quoted})").fetchall():
                    cols.append({"name": pr["name"], "type": pr["type"] or "ANY", "pk": bool(pr["pk"]), "notnull": bool(pr["notnull"])})
            except Exception:
                pass
            rows_data: list[list[str]] = []
            try:
                for row in cur.execute(f"SELECT * FROM {quoted} LIMIT 12").fetchall():
                    rows_data.append(["NULL" if v is None else str(v)[:160] for v in tuple(row)])
            except Exception:
                pass
            tables.append({
                "name": tname,
                "type": obj["type"],
                "rowCount": cnt,
                "columns": cols,
                "rows": rows_data,
                "sql": obj["sql"] or "",
            })
        return {
            "kind": "sqlite",
            "formatLabel": "SQLite 3 Database",
            "meta": [["Size", format_size(size)], ["Tables & Views", str(len(tables))]],
            "tables": tables,
        }
    finally:
        conn.close()


def _archive_rich_preview(path: str, ext: str, size: int) -> Optional[dict[str, Any]]:
    entries = []
    total = 0
    uncompressed = 0
    try:
        if ext in ("zip", "jar", "apk", "whl", "cbz"):
            with zipfile.ZipFile(path, "r") as zf:
                infos = zf.infolist()
                total = len(infos)
                for inf in infos[:200]:
                    uncompressed += inf.file_size
                    entries.append({"name": inf.filename, "isDir": inf.is_dir(), "size": inf.file_size, "compressedSize": inf.compress_size})
        elif ext in ("tar", "tar.gz", "tgz", "tar.bz2", "tbz2", "tbz", "tar.xz", "txz"):
            with tarfile.open(path, "r:*") as tf:
                while total < 5000:
                    m = tf.next()
                    if m is None:
                        break
                    total += 1
                    uncompressed += max(0, int(m.size or 0))
                    if len(entries) < 200:
                        entries.append({"name": m.name, "isDir": m.isdir(), "size": m.size})
        else:
            return None
        return {
            "kind": "archive",
            "formatLabel": f"{ext.upper()} Archive",
            "meta": [["Compressed", format_size(size)], ["Entries", str(total)], ["Uncompressed", format_size(uncompressed)]],
            "totalEntries": total,
            "entries": entries,
        }
    except Exception:
        return None


def preview_file(ctx: FmContext, raw_input: Any) -> dict[str, Any]:
    path = absolute_path(ctx, raw_input)
    real = os.path.realpath(path)
    real_trash = deepest_real_path(ctx.trash_root) or ctx.trash_root
    if real_trash and is_same_or_inside(real, real_trash, ctx.platform):
        raise FmError("PROTECTED", "Recycle Bin internals cannot be previewed.")
    if ctx.sandbox_root:
        real_root = deepest_real_path(ctx.sandbox_root) or ctx.sandbox_root
        if real_root and not is_same_or_inside(real, real_root, ctx.platform):
            raise FmError("PROTECTED", "That location is outside the allowed workspace.")
    st = os.stat(real)
    base = path_api(ctx).basename(path)
    if stat.S_ISDIR(st.st_mode):
        if is_document_package_name(base):
            pkg = folder_stats(path, max_entries=500, time_ms=200)
            has_t = wants_thumbnail(base) and thumbnails_available(ctx)
            return {"type": "thumb" if has_t else "binary", "size": pkg["bytes"]}
        return {"type": "none", "size": 0}

    kind = classify(base, False)
    if kind.preview == "image":
        return {"type": "image", "size": st.st_size}
    media = media_kind_of(base)
    if media:
        return {"type": media, "size": st.st_size}

    ext = extension_of(base)
    has_thumb = wants_thumbnail(base) and thumbnails_available(ctx)

    with open(path, "rb") as f:
        head = f.read(PREVIEW_BYTES)

    rich: Optional[dict[str, Any]] = None
    if head.startswith(b"SQLite format 3\x00") or ext in ("sqlite", "sqlite3", "db"):
        rich = _sqlite_rich_preview(path, st.st_size)
        if rich:
            return {"type": "binary", "size": st.st_size, "rich": rich}
    elif ext in ("zip", "tar", "tar.gz", "tgz", "tar.bz2", "tar.xz", "jar", "whl", "cbz"):
        rich = _archive_rich_preview(path, ext, st.st_size)

    if st.st_size == 0:
        return {"type": "thumb", "size": 0} if has_thumb else {"type": "text", "text": "", "truncated": False, "size": 0}

    if has_thumb:
        if ext == "pdf" and head.startswith(b"%PDF-"):
            ver = head[5:8].decode("ascii", errors="replace")
            rich = rich or {"kind": "pdf", "formatLabel": f"PDF {ver}", "version": ver, "pages": None, "pageSize": "", "encrypted": b"/Encrypt" in head, "meta": [["Size", format_size(st.st_size)]], "flags": [], "outline": [], "extractedText": "", "hasThumb": True}
        return {"type": "thumb", "size": st.st_size, **({"rich": rich} if rich else {})}

    is_bin = b"\x00" in head[:8192]
    if not is_bin and kind.preview != "text":
        sample = head[:4096]
        if sample:
            odd = sum(1 for b in sample if b < 9 or (13 < b < 32))
            if odd > len(sample) * 0.02:
                is_bin = True

    if is_bin:
        return {"type": "binary", "size": st.st_size, **({"rich": rich} if rich else {})}

    text = head.decode("utf-8", errors="replace")
    return {"type": "text", "text": text, "truncated": st.st_size > len(head), "size": st.st_size, **({"rich": rich} if rich else {})}


# ---------------------------------------------------------------------------
# Quick Look Thumbnails & `/api/raw`
# ---------------------------------------------------------------------------

_QL_LOCK = threading.Lock()


def _ql_cache_dir(ctx: FmContext) -> str:
    with _QL_LOCK:
        d = ctx.state.get("ql_cache_dir")
        if not d:
            d = tempfile.mkdtemp(prefix="fm-quicklook-")
            ctx.state["ql_cache_dir"] = d
            ctx.disposers.append(lambda: shutil.rmtree(d, ignore_errors=True))
        return d


def thumbnail_for(ctx: FmContext, file_path: str) -> Optional[str]:
    if not thumbnails_available(ctx):
        return None
    try:
        st = os.stat(file_path)
    except OSError:
        return None
    cache_dir = _ql_cache_dir(ctx)
    key = hashlib.sha1(f"thumb|{file_path}|{st.st_mtime_ns}|{st.st_size}".encode()).hexdigest()[:24]
    out_png = os.path.join(cache_dir, f"{key}.png")
    if os.path.isfile(out_png) and os.path.getsize(out_png) > 0:
        return out_png
    ql = shutil.which("qlmanage")
    if ql:
        try:
            with tempfile.TemporaryDirectory(dir=cache_dir) as work_dir:
                subprocess.run([ql, "-t", "-s", "1400", "-o", work_dir, file_path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=12, check=False)
                candidate = os.path.join(work_dir, os.path.basename(file_path) + ".png")
                if os.path.isfile(candidate) and os.path.getsize(candidate) > 0:
                    tmp_png = os.path.join(cache_dir, f"{key}.{secrets.token_hex(4)}.tmp")
                    shutil.copy2(candidate, tmp_png)
                    os.replace(tmp_png, out_png)
                    return out_png
        except Exception:
            pass
    return image_preview_for(ctx, file_path)


def image_preview_for(ctx: FmContext, file_path: str) -> Optional[str]:
    ext = extension_of(os.path.basename(file_path))
    if ext in ("png", "jpg", "jpeg", "gif", "webp", "svg"):
        return file_path
    sips = shutil.which("sips") if ctx.platform == "darwin" else None
    if sips:
        try:
            st = os.stat(file_path)
        except OSError:
            return None
        cache_dir = _ql_cache_dir(ctx)
        key = hashlib.sha1(f"img|{file_path}|{st.st_mtime_ns}|{st.st_size}".encode()).hexdigest()[:24]
        out_png = os.path.join(cache_dir, f"{key}.png")
        if os.path.isfile(out_png) and os.path.getsize(out_png) > 0:
            return out_png
        tmp_png = os.path.join(cache_dir, f"{key}.{secrets.token_hex(4)}.png")
        try:
            subprocess.run([sips, "-s", "format", "png", file_path, "--out", tmp_png], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=8, check=False)
            if os.path.isfile(tmp_png) and os.path.getsize(tmp_png) > 0:
                os.replace(tmp_png, out_png)
                return out_png
        except Exception:
            pass
        finally:
            try:
                os.unlink(tmp_png)
            except OSError:
                pass
    return None

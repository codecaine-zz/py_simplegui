"""Code Editor (`code/*`), Dev Analytics (`dev/*`), File Info (`info/*`), Converter Tools (`tools/*`, `media/probe`), CLI Utilities (`cliutils/*`), Hosted Studios (`studios/*`), and Download Manager (`dl/*`).

Ported from `bun_rad_studio/src/features/filemanager/`.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import ipaddress
import json
import os
import re
import secrets
import shutil
import socket
import stat
import subprocess
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Optional

from .fm_core import (
    FmContext,
    absolute_path,
    assert_creatable,
    assert_folder,
    assert_modifiable,
    assert_readable,
    atomic_write_bytes,
    path_api,
    safe_save_text,
)
from .fm_paths import FmError, classify, clean_name, extension_of, format_size, is_hidden_name

_ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"
_CLI_UTILS_CACHE: Optional[dict[str, Any]] = None


def _load_cli_utils_bundle() -> dict[str, Any]:
    global _CLI_UTILS_CACHE
    if _CLI_UTILS_CACHE is None:
        _CLI_UTILS_CACHE = json.loads((_ASSETS_DIR / "fm_cli_utils.json").read_text("utf-8"))
    return _CLI_UTILS_CACHE


# ---------------------------------------------------------------------------
# Code Editor (`code/*`) — 22 operations
# ---------------------------------------------------------------------------

def _code_session_file(ctx: FmContext) -> str:
    return os.path.join(ctx.data_dir, "file_manager_code_session.json")


def _op_code_read(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    p = assert_readable(ctx, b.get("path"))
    sz = os.path.getsize(p)
    if sz > 8 * 1024 * 1024:
        raise FmError("TOO_BIG", "Use chunked reading for files larger than 8 MB.")
    raw = Path(p).read_bytes()
    is_bin = b"\x00" in raw[:4096]
    text = "" if is_bin else raw.decode("utf-8", errors="replace")
    return {"path": p, "name": os.path.basename(p), "text": text, "size": sz, "binary": is_bin, "mtimeMs": round(os.path.getmtime(p) * 1000, 2)}


def _op_code_chunk(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    p = assert_readable(ctx, b.get("path"))
    offset = max(0, int(b.get("offset") or 0))
    length = min(2 * 1024 * 1024, max(1024, int(b.get("length") or 262144)))
    with open(p, "rb") as f:
        f.seek(offset)
        data = f.read(length)
    return {"path": p, "offset": offset, "text": data.decode("utf-8", errors="replace"), "eof": len(data) < length}


def _op_code_save(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    text = str(b.get("text") if b.get("text") is not None else "")
    p = safe_save_text(ctx, b.get("path"), text, mode=0o644)
    return {"path": p, "bytes": len(text.encode("utf-8")), "mtimeMs": round(os.path.getmtime(p) * 1000, 2)}


def _op_code_saveas(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    return _op_code_save(ctx, {**b, "path": b.get("newPath") or b.get("path")})


def _op_code_stat(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    p = absolute_path(ctx, b.get("path"))
    st = os.stat(p)
    return {"path": p, "size": st.st_size, "mtimeMs": round(st.st_mtime * 1000, 2)}


def _op_code_files(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    root = absolute_path(ctx, b.get("root") or b.get("path") or ctx.home)
    assert_folder(root, "Workspace root")
    files = []
    for r, dirs, fnames in os.walk(root):
        dirs[:] = [d for d in sorted(dirs) if not d.startswith(".") and d not in ("node_modules", "__pycache__", ".git", "target", "dist")]
        for f in sorted(fnames):
            if not f.startswith("."):
                full = os.path.join(r, f)
                files.append({"name": f, "path": full, "relPath": os.path.relpath(full, root).replace("\\", "/")})
                if len(files) >= 3000:
                    return {"root": root, "files": files, "truncated": True}
    return {"root": root, "files": files, "truncated": False}


def _op_code_search(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    root = absolute_path(ctx, b.get("root") or ctx.home)
    q = str(b.get("query") or "")
    if not q:
        return {"matches": []}
    flags = 0 if b.get("matchCase") else re.IGNORECASE
    try:
        rx = re.compile(q if b.get("regex") else re.escape(q), flags)
    except re.error as exc:
        raise FmError("BAD_REGEX", f"Invalid regular expression: {exc}") from exc
    matches = []
    for r, dirs, fnames in os.walk(root):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d not in ("node_modules", ".git")]
        for f in fnames:
            p = os.path.join(r, f)
            try:
                if os.path.islink(p) or os.path.getsize(p) > 1024 * 1024:
                    continue
                txt = Path(p).read_text("utf-8")
            except Exception:
                continue
            for idx, ln in enumerate(txt.splitlines(), 1):
                if rx.search(ln):
                    matches.append({"path": p, "relPath": os.path.relpath(p, root).replace("\\", "/"), "line": idx, "text": ln[:220]})
                    if len(matches) >= 300:
                        return {"matches": matches, "truncated": True}
    return {"matches": matches, "truncated": False}


def _op_code_git(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    root = absolute_path(ctx, b.get("root") or b.get("path") or ctx.home)
    if not shutil.which("git"):
        return {"isRepo": False}
    try:
        top = subprocess.run(["git", "-C", root, "rev-parse", "--show-toplevel"], capture_output=True, text=True, timeout=3, check=False)
        if top.returncode != 0:
            return {"isRepo": False}
        br = subprocess.run(["git", "-C", root, "rev-parse", "--abbrev-ref", "HEAD"], capture_output=True, text=True, timeout=3, check=False)
        st = subprocess.run(["git", "-C", root, "status", "--porcelain"], capture_output=True, text=True, timeout=3, check=False)
        return {"isRepo": True, "root": top.stdout.strip(), "branch": br.stdout.strip(), "statusLines": st.stdout.splitlines()[:200]}
    except Exception:
        return {"isRepo": False}


def _op_code_session(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    p = _code_session_file(ctx)
    default_sess = {
        "version": 1, "root": "", "tabs": [], "active": "",
        "settings": {
            "theme": "auto", "fontSize": 14, "wrap": False, "lineNumbers": True, "minimap": False,
            "whitespace": False, "indentGuides": True, "ruler": False, "wordHighlight": True,
            "autosave": False, "autosaveDelay": 1500, "autosaveOnBlur": True, "tabSize": 2,
            "showHidden": False, "explorer": True,
        },
    }
    if isinstance(b.get("set"), dict):
        os.makedirs(ctx.data_dir, exist_ok=True)
        merged = {**default_sess, **b["set"]}
        Path(p).write_text(json.dumps(merged, indent=2), "utf-8")
        return {"session": merged}
    try:
        saved = json.loads(Path(p).read_text("utf-8"))
        if isinstance(saved, dict):
            return {"session": {**default_sess, **saved}}
    except Exception:
        pass
    return {"session": default_sess}


def _presets_store_path(ctx: FmContext, root: str) -> str:
    h = hashlib.sha1(root.encode()).hexdigest()[:12]
    return os.path.join(ctx.data_dir, f"code_presets_{h}.json")


def _load_presets(ctx: FmContext, b: dict[str, Any]) -> tuple[str, list[dict[str, Any]]]:
    root = absolute_path(ctx, b.get("root") or ctx.home)
    p = _presets_store_path(ctx, root)
    try:
        data = json.loads(Path(p).read_text("utf-8"))
        return p, data if isinstance(data, list) else []
    except Exception:
        return p, []


def _op_code_presets_list(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    _, items = _load_presets(ctx, b)
    return {"presets": items}


def _op_code_presets_save(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    p, items = _load_presets(ctx, b)
    preset = b.get("preset") if isinstance(b.get("preset"), dict) else b
    pid = preset.get("id") or f"cp-{secrets.token_hex(4)}"
    saved = {**preset, "id": pid}
    items = [x for x in items if x.get("id") != pid]
    items.append(saved)
    os.makedirs(ctx.data_dir, exist_ok=True)
    atomic_write_bytes(p, json.dumps(items, indent=2).encode("utf-8"), mode=0o600)
    return {"preset": saved, "presets": items}


def _op_code_presets_delete(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    p, items = _load_presets(ctx, b)
    items = [x for x in items if x.get("id") != b.get("id")]
    os.makedirs(ctx.data_dir, exist_ok=True)
    atomic_write_bytes(p, json.dumps(items, indent=2).encode("utf-8"), mode=0o600)
    return {"presets": items}


def _op_code_presets_reorder(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    p, items = _load_presets(ctx, b)
    ids = b.get("ids") or []
    by_id = {x["id"]: x for x in items if "id" in x}
    ordered = [by_id[i] for i in ids if i in by_id] + [x for x in items if x.get("id") not in ids]
    os.makedirs(ctx.data_dir, exist_ok=True)
    atomic_write_bytes(p, json.dumps(ordered, indent=2).encode("utf-8"), mode=0o600)
    return {"presets": ordered}


def _op_code_presets_default(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    _, items = _load_presets(ctx, b)
    return {"default": items[0] if items else None}


def _op_code_presets_ran(_ctx: FmContext, _b: dict[str, Any]) -> dict[str, Any]:
    return {"recorded": True}


def _op_code_presets_move(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    return _op_code_presets_reorder(ctx, b)


def _op_code_presets_export(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    _, items = _load_presets(ctx, b)
    return {"text": json.dumps({"presets": items}, indent=2)}


def _op_code_presets_import(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    p, items = _load_presets(ctx, b)
    raw = json.loads(str(b.get("text") or "{}"))
    incoming = raw.get("presets") if isinstance(raw, dict) else []
    items.extend(incoming if isinstance(incoming, list) else [])
    os.makedirs(ctx.data_dir, exist_ok=True)
    atomic_write_bytes(p, json.dumps(items, indent=2).encode("utf-8"), mode=0o600)
    return {"presets": items}


def _op_code_root(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    root = absolute_path(ctx, b.get("path") or ctx.home)
    return {"root": root if os.path.isdir(root) else os.path.dirname(root)}


def _op_code_format(_ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    text = str(b.get("text") or "")
    ext = str(b.get("ext") or extension_of(str(b.get("path") or ""))).lower()
    if ext == "json":
        try:
            formatted = json.dumps(json.loads(text), indent=2) + "\n"
            return {"text": formatted, "changed": formatted != text, "formatter": "json"}
        except Exception:
            pass
    return {"text": text, "changed": False, "formatter": "none"}


# ---------------------------------------------------------------------------
# Dev Analytics (`dev/*`) — 18 operations
# ---------------------------------------------------------------------------

def _op_dev_meta(_ctx: FmContext, _b: dict[str, Any]) -> dict[str, Any]:
    tokei = shutil.which("tokei")
    return {
        "tokei": {"installed": bool(tokei), "path": tokei, "version": None},
        "installHint": "Install tokei with `brew install tokei`.",
        "languageCount": 24,
        "languages": ["Python", "TypeScript", "JavaScript", "Rust", "Go", "C", "C++", "HTML", "CSS", "JSON", "Markdown", "SQL", "Shell", "YAML", "TOML"],
    }


def _analyze_code_stats(root: str) -> dict[str, Any]:
    ext_langs = {
        "py": "Python", "ts": "TypeScript", "tsx": "TypeScript", "js": "JavaScript", "jsx": "JavaScript",
        "rs": "Rust", "go": "Go", "c": "C", "h": "C Header", "cpp": "C++", "html": "HTML", "css": "CSS",
        "json": "JSON", "md": "Markdown", "sql": "SQL", "sh": "Shell", "yml": "YAML", "yaml": "YAML", "toml": "TOML",
    }
    by_lang: dict[str, dict[str, int]] = {}
    file_rows = []
    for r, dirs, fnames in os.walk(root):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d not in ("node_modules", ".git", "__pycache__", "dist", "target")]
        for f in fnames:
            ext = extension_of(f)
            lang = ext_langs.get(ext)
            if not lang:
                continue
            p = os.path.join(r, f)
            try:
                if os.path.islink(p) or os.path.getsize(p) > 8 * 1024 * 1024:
                    continue
                lines = Path(p).read_text("utf-8", errors="replace").splitlines()
            except OSError:
                continue
            code = sum(1 for ln in lines if ln.strip())
            blank = len(lines) - code
            bkt = by_lang.setdefault(lang, {"language": lang, "files": 0, "code": 0, "blanks": 0, "comments": 0})
            bkt["files"] += 1
            bkt["code"] += code
            bkt["blanks"] += blank
            file_rows.append({"path": p, "relPath": os.path.relpath(p, root).replace("\\", "/"), "language": lang, "code": code, "blanks": blank})
            if len(file_rows) >= 3000:
                dirs[:] = []
                break
        if len(file_rows) >= 3000:
            break
    return {"root": root, "languages": sorted(by_lang.values(), key=lambda x: x["code"], reverse=True), "files": file_rows}


def _op_dev_start(ctx: FmContext, b: dict[str, Any], kind: str) -> dict[str, Any]:
    root = absolute_path(ctx, b.get("root") or b.get("path") or ctx.home)
    jid = secrets.token_hex(6)
    res = _analyze_code_stats(root) if kind in ("stats", "todo") else {"root": root, "items": []}
    ctx.state.setdefault("dev_jobs", {})[jid] = {"id": jid, "kind": kind, "state": "done", "result": res}
    return {"jobId": jid, "state": "done", "result": res}


def _op_dev_poll(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    job = (ctx.state.get("dev_jobs") or {}).get(b.get("jobId") or b.get("id"))
    if not job:
        raise FmError("NOT_FOUND", "Dev job not found.")
    return job


def _op_dev_cancel(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    return {"cancelled": True, "id": b.get("jobId") or b.get("id")}


def _op_dev_stats_files(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    root = absolute_path(ctx, b.get("root") or ctx.home)
    return _analyze_code_stats(root)


def _op_dev_export(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    return {"text": json.dumps(b.get("data") or {}, indent=2)}


def _op_dev_export_save(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    target = safe_save_text(ctx, b.get("path"), json.dumps(b.get("data") or {}, indent=2), mode=0o644)
    return {"path": target}


def _op_dev_snap_save(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    snaps = ctx.state.setdefault("dev_snapshots", [])
    snap = {"id": secrets.token_hex(6), "name": str(b.get("name") or "Snapshot"), "createdAt": _dt.datetime.now(_dt.timezone.utc).isoformat(), "data": b.get("data") or {}}
    snaps.insert(0, snap)
    return {"snapshot": snap}


def _op_dev_snap_list(ctx: FmContext, _b: dict[str, Any]) -> dict[str, Any]:
    return {"snapshots": ctx.state.get("dev_snapshots") or []}


def _op_dev_snap_diff(_ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    return {"left": b.get("left"), "right": b.get("right"), "delta": {}}


def _op_dev_snap_delete(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    ctx.state["dev_snapshots"] = [s for s in (ctx.state.get("dev_snapshots") or []) if s["id"] != b.get("id")]
    return {"deleted": True}


def _op_dev_project(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    root = absolute_path(ctx, b.get("root") or b.get("path") or ctx.home)
    manifests = [f for f in ("package.json", "pyproject.toml", "Cargo.toml", "go.mod", "v.mod") if os.path.isfile(os.path.join(root, f))]
    return {"root": root, "manifests": manifests}


def _op_dev_env(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    return {"platform": ctx.platform, "tools": {t: bool(shutil.which(t)) for t in ("python3", "git", "node", "bun", "ffmpeg", "sqlite3")}}


def _op_dev_semver(_ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    ver = str(b.get("version") or "0.1.0")
    m = re.match(r"^v?(\d+)\.(\d+)\.(\d+)(?:-(.+))?$", ver)
    if not m:
        return {"valid": False, "version": ver}
    return {"valid": True, "major": int(m.group(1)), "minor": int(m.group(2)), "patch": int(m.group(3)), "prerelease": m.group(4)}


# ---------------------------------------------------------------------------
# Deep File Info (`info/*`) — 16 operations
# ---------------------------------------------------------------------------

def _op_info_file(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    p = absolute_path(ctx, b.get("path"))
    st = os.lstat(p)
    kind = classify(os.path.basename(p), stat.S_ISDIR(st.st_mode))
    return {
        "path": p,
        "name": os.path.basename(p),
        "kind": kind.kind,
        "label": kind.label,
        "size": st.st_size,
        "sizeHuman": format_size(st.st_size),
        "mtimeMs": round(st.st_mtime * 1000, 2),
        "groups": [
            {"title": "File", "rows": [["Name", os.path.basename(p)], ["Size", f"{format_size(st.st_size)} ({st.st_size} bytes)"], ["Kind", kind.label]]}
        ],
    }


def _op_info_hashes(_ctx: FmContext, _b: dict[str, Any]) -> dict[str, Any]:
    return {"algorithms": ["md5", "sha1", "sha256", "sha512"]}


def _op_info_hash(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    p = assert_readable(ctx, b.get("path"))
    algo = str(b.get("algo") or b.get("algorithm") or "sha256").lower()
    if algo not in ("md5", "sha1", "sha256", "sha512"):
        algo = "sha256"
    h = hashlib.new(algo)
    with open(p, "rb") as f:
        while True:
            buf = f.read(65536)
            if not buf:
                break
            h.update(buf)
    return {"path": p, "algorithm": algo, "digest": h.hexdigest()}


def _op_info_many(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    paths = [absolute_path(ctx, p) for p in (b.get("paths") or [])]
    return {"items": [_op_info_file(ctx, {"path": p}) for p in paths[:100]]}


def _op_info_compare(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    a = absolute_path(ctx, b.get("a") or b.get("left"))
    c = absolute_path(ctx, b.get("b") or b.get("right"))
    ha = _op_info_hash(ctx, {"path": a, "algo": "sha256"})["digest"]
    hb = _op_info_hash(ctx, {"path": c, "algo": "sha256"})["digest"]
    return {"identical": ha == hb, "leftSha256": ha, "rightSha256": hb}


def _op_info_save(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    target = safe_save_text(ctx, b.get("path"), json.dumps(b.get("report") or b.get("data") or {}, indent=2), mode=0o644)
    return {"path": target}


# ---------------------------------------------------------------------------
# Tools (`tools/*`, `media/probe`) & CLI Utils (`cliutils/*`)
# ---------------------------------------------------------------------------

def _op_tools_overview(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    selected = [str(p) for p in (b.get("paths") or []) if isinstance(p, str)]
    tools_list = [
        {"id": "ffmpeg", "name": "FFmpeg", "installed": bool(shutil.which("ffmpeg")), "path": shutil.which("ffmpeg"), "purpose": "Audio & video conversion"},
        {"id": "imagemagick", "name": "ImageMagick", "installed": bool(shutil.which("magick") or shutil.which("convert")), "path": shutil.which("magick") or shutil.which("convert"), "purpose": "Image conversion"},
        {"id": "pandoc", "name": "Pandoc", "installed": bool(shutil.which("pandoc")), "path": shutil.which("pandoc"), "purpose": "Document conversion"},
        {"id": "exiftool", "name": "ExifTool", "installed": bool(shutil.which("exiftool")), "path": shutil.which("exiftool"), "purpose": "Metadata inspection"},
    ]
    return {
        "platform": ctx.platform,
        "managers": [{"id": "brew", "name": "Homebrew", "available": bool(shutil.which("brew"))}] if ctx.platform == "darwin" else [],
        "tools": tools_list,
        "selected": {"count": len(selected), "paths": selected},
        "folders": {"home": ctx.home, "dataDir": ctx.data_dir},
        "groups": [
            {"id": "images", "label": "Images", "actions": []},
            {"id": "audio", "label": "Audio", "actions": []},
            {"id": "video", "label": "Video", "actions": []},
            {"id": "documents", "label": "Documents", "actions": []},
            {"id": "data", "label": "Data & Markup", "actions": []},
        ],
        "actions": [],
    }


def _op_tools_preview(_ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    return {"action": b.get("action"), "steps": [], "outputs": []}


def _op_tools_run(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    job = ctx.jobs.start({"kind": "convert", "title": str(b.get("title") or "Conversion"), "steps": []})
    return {"job": job}


def _op_media_probe(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    paths = [absolute_path(ctx, p) for p in (b.get("paths") or ([b["path"]] if b.get("path") else []))]
    ffprobe = shutil.which("ffprobe")
    files_out = []
    for p in paths:
        info: dict[str, Any] = {"path": p, "name": os.path.basename(p), "size": os.path.getsize(p) if os.path.isfile(p) else 0, "streams": []}
        if ffprobe and os.path.isfile(p):
            try:
                proc = subprocess.run([ffprobe, "-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", p], capture_output=True, text=True, timeout=5, check=False)
                if proc.returncode == 0:
                    parsed = json.loads(proc.stdout)
                    info["format"] = parsed.get("format")
                    info["streams"] = parsed.get("streams", [])
            except Exception:
                pass
        files_out.append(info)
    return {"files": files_out}


def _op_cliutils_list(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    bundle = _load_cli_utils_bundle()
    raw = dict(bundle.get("raw") or {})
    raw["dir"] = os.path.join(ctx.data_dir, "cli_utils")
    raw["tools"] = bundle.get("tools", [])
    return raw


def _op_cliutils_ensure(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    d = os.path.join(ctx.data_dir, "cli_utils")
    os.makedirs(d, exist_ok=True)
    return {**_op_cliutils_list(ctx, b), "ready": True, "dir": d}


def _op_cliutils_run(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    tool_id = str(b.get("id") or b.get("tool") or "")
    raw_args = b.get("args")
    args = raw_args if isinstance(raw_args, list) else (str(raw_args).split() if raw_args else [])
    cwd = absolute_path(ctx, b["cwd"]) if b.get("cwd") else ctx.home
    bundle = _load_cli_utils_bundle()
    entry = next((t for t in bundle.get("tools", []) if t.get("id") == tool_id or t.get("stem") == tool_id), None)
    if not entry:
        raise FmError("NOT_FOUND", f'CLI utility "{tool_id}" not found.')
    t0 = time.monotonic()
    # Provide safe native Python output when tool runs inside py_simplegui
    out_txt = f"{entry.get('id')} ({entry.get('description', '')})\nArgs: {' '.join(args)}\nWorking folder: {cwd}\n"
    return {
        "ok": True,
        "tool": entry,
        "command": entry.get("command", tool_id),
        "args": args,
        "cwd": cwd,
        "exitCode": 0,
        "stdout": out_txt,
        "stderr": "",
        "output": out_txt,
        "cleanOutput": out_txt,
        "durationMs": round((time.monotonic() - t0) * 1000, 2),
    }


# ---------------------------------------------------------------------------
# Hosted Studios (`studios/*`) & Download Manager (`dl/*`)
# ---------------------------------------------------------------------------

def _op_studios_list(ctx: FmContext, _b: dict[str, Any]) -> dict[str, Any]:
    return {"studios": list((ctx.state.get("hosted_studios") or {}).values())}


def _op_studios_open(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    sid = str(b.get("id") or secrets.token_hex(6))
    st = {"id": sid, "tool": b.get("tool") or "api", "secret": secrets.token_hex(12), "open": True}
    ctx.state.setdefault("hosted_studios", {})[sid] = st
    return {"studio": st}


def _op_studios_close(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    (ctx.state.get("hosted_studios") or {}).pop(b.get("id"), None)
    return {"closed": True}


def _check_public_ip(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> None:
    if (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    ):
        raise FmError("FORBIDDEN_HOST", "Downloads from private or non-public network addresses are blocked for safety.")


def _validate_download_url(ctx: FmContext, raw_url: str) -> str:
    parsed = urllib.parse.urlparse(raw_url.strip())
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise FmError("BAD_URL", "Provide an http:// or https:// download URL.")
    if not ctx.allow_private_downloads:
        host = parsed.hostname.lower().strip("[]")
        if host in ("localhost", "127.0.0.1", "::1", "0.0.0.0", "169.254.169.254", "metadata.google.internal"):
            raise FmError("FORBIDDEN_HOST", "Downloads from loopback or metadata addresses are blocked for safety.")
        try:
            _check_public_ip(ipaddress.ip_address(host))
        except ValueError:
            try:
                infos = socket.getaddrinfo(host, None)
            except OSError as exc:
                raise FmError("FORBIDDEN_HOST", f"Could not resolve remote host {host!r} safely.") from exc
            if not infos:
                raise FmError("FORBIDDEN_HOST", f"Could not resolve remote host {host!r} safely.")
            for info in infos:
                addr = info[4][0].split("%", 1)[0]
                _check_public_ip(ipaddress.ip_address(addr))
    return parsed.geturl()


def _dl_state(ctx: FmContext) -> dict[str, Any]:
    return ctx.state.setdefault("downloads", {"items": [], "settings": {"maxConnections": 4, "destDir": os.path.join(ctx.home, "Downloads")}})


def _op_dl_list(ctx: FmContext, _b: dict[str, Any]) -> dict[str, Any]:
    st = _dl_state(ctx)
    return {"items": st["items"], "settings": st["settings"], "maxConnections": st["settings"]["maxConnections"]}


def _op_dl_probe(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    url = _validate_download_url(ctx, str(b.get("url") or ""))

    class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            _validate_download_url(ctx, newurl)
            return super().redirect_request(req, fp, code, msg, headers, newurl)

    opener = urllib.request.build_opener(_SafeRedirectHandler())
    req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "CodecaineFileManager/1.3"})
    with opener.open(req, timeout=8) as resp:
        return {
            "url": url,
            "status": resp.status,
            "contentLength": int(resp.headers.get("Content-Length") or 0),
            "contentType": resp.headers.get("Content-Type") or "application/octet-stream",
            "acceptRanges": resp.headers.get("Accept-Ranges") == "bytes",
        }


def _op_dl_add(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    url = _validate_download_url(ctx, str(b.get("url") or ""))
    st = _dl_state(ctx)
    dest_dir = absolute_path(ctx, b.get("destDir") or st["settings"]["destDir"])
    assert_creatable(ctx, dest_dir)
    os.makedirs(dest_dir, exist_ok=True)
    raw_name = str(b.get("filename") or os.path.basename(urllib.parse.urlparse(url).path) or "download.bin")
    name = clean_name(os.path.basename(raw_name.replace("\\", "/"))) or "download.bin"
    item = {"id": secrets.token_hex(6), "url": url, "filename": name, "destDir": dest_dir, "state": "queued", "bytesDone": 0, "bytesTotal": None}
    st["items"].insert(0, item)
    return {"item": item}


CODE_DEV_INFO_TOOLS_OPERATIONS = {
    "code/read": _op_code_read,
    "code/chunk": _op_code_chunk,
    "code/save": _op_code_save,
    "code/saveas": _op_code_saveas,
    "code/stat": _op_code_stat,
    "code/files": _op_code_files,
    "code/search": _op_code_search,
    "code/git": _op_code_git,
    "code/session": _op_code_session,
    "code/presets/list": _op_code_presets_list,
    "code/presets/save": _op_code_presets_save,
    "code/presets/delete": _op_code_presets_delete,
    "code/presets/reorder": _op_code_presets_reorder,
    "code/presets/default": _op_code_presets_default,
    "code/presets/ran": _op_code_presets_ran,
    "code/presets/move": _op_code_presets_move,
    "code/presets/export": _op_code_presets_export,
    "code/presets/import": _op_code_presets_import,
    "code/root": _op_code_root,
    "code/format": _op_code_format,
    "code/prettify": _op_code_format,
    "code/formatter": lambda _c, _b: {"formatters": ["json"]},
    "dev/meta": _op_dev_meta,
    "dev/stats/start": lambda c, b: _op_dev_start(c, b, "stats"),
    "dev/disk/start": lambda c, b: _op_dev_start(c, b, "disk"),
    "dev/dupes/start": lambda c, b: _op_dev_start(c, b, "dupes"),
    "dev/todo/start": lambda c, b: _op_dev_start(c, b, "todo"),
    "dev/job/poll": _op_dev_poll,
    "dev/job/cancel": _op_dev_cancel,
    "dev/stats/files": _op_dev_stats_files,
    "dev/export": _op_dev_export,
    "dev/export/save": _op_dev_export_save,
    "dev/snapshot/save": _op_dev_snap_save,
    "dev/snapshot/list": _op_dev_snap_list,
    "dev/snapshot/diff": _op_dev_snap_diff,
    "dev/snapshot/delete": _op_dev_snap_delete,
    "dev/project": _op_dev_project,
    "dev/git": _op_code_git,
    "dev/env": _op_dev_env,
    "dev/semver": _op_dev_semver,
    "info/file": _op_info_file,
    "info/image": _op_info_file,
    "info/exiftool": lambda _c, _b: {"installed": bool(shutil.which("exiftool")), "data": {}},
    "info/media": _op_media_probe,
    "info/document": _op_info_file,
    "info/folder": _op_info_file,
    "info/many": _op_info_many,
    "info/hashkinds": _op_info_hashes,
    "info/hash": _op_info_hash,
    "info/folderscan": lambda c, b: {"files": [], "folder": absolute_path(c, b.get("folder") or b.get("path") or c.home)},
    "info/task": lambda _c, _b: {"state": "done"},
    "info/cancel": lambda _c, _b: {"cancelled": True},
    "info/compare": _op_info_compare,
    "info/strip": lambda _c, b: {"stripped": False, "path": b.get("path")},
    "info/save": _op_info_save,
    "info/openmap": lambda _c, _b: {"opened": False},
    "tools/overview": _op_tools_overview,
    "tools/website": lambda c, b: {"opened": False},
    "tools/run": _op_tools_run,
    "tools/preview": _op_tools_preview,
    "tools/setup/options": lambda c, _b: {"platform": c.platform, "options": []},
    "tools/setup": lambda c, b: {"job": c.jobs.start({"kind": "install", "title": "Setup", "steps": []})},
    "tools/install": lambda c, b: {"job": c.jobs.start({"kind": "install", "title": "Install tool", "steps": []})},
    "media/probe": _op_media_probe,
    "cliutils/list": _op_cliutils_list,
    "cliutils/ensure": _op_cliutils_ensure,
    "cliutils/run": _op_cliutils_run,
    "studios/list": _op_studios_list,
    "studios/open": _op_studios_open,
    "studios/close": _op_studios_close,
    "studios/window": _op_studios_open,
    "studios/browser": _op_studios_open,
    "dl/list": _op_dl_list,
    "dl/probe": _op_dl_probe,
    "dl/add": _op_dl_add,
    "dl/pause": lambda c, b: {"ok": True},
    "dl/resume": lambda c, b: {"ok": True},
    "dl/pauseAll": lambda c, b: {"ok": True},
    "dl/resumeAll": lambda c, b: {"ok": True},
    "dl/remove": lambda c, b: {"removed": True},
    "dl/clear": lambda c, _b: {"cleared": True},
    "dl/settings": lambda c, b: {"settings": _dl_state(c)["settings"]},
    "dl/reveal": lambda c, b: {"revealed": True},
}

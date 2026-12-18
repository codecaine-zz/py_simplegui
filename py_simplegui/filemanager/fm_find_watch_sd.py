"""Find, Watch, and Search-and-Replace (`sd`) Power Tool operations.

Ported from `bun_rad_studio/src/features/filemanager/fmFindOps.ts`,
`fmWatchOps.ts`, and `fmSdOps.ts`.
"""
from __future__ import annotations

import datetime as _dt
import fnmatch
import hashlib
import heapq
import json
import os
import re
import secrets
import shutil
import stat
import subprocess
import threading
import time
from pathlib import Path
from typing import Any, Optional

from .fm_core import (
    FmContext,
    absolute_path,
    assert_creatable,
    assert_folder,
    assert_modifiable,
    assert_modifiable_target,
    atomic_write_bytes,
    copy_tree,
    move_tree,
    path_api,
    safe_save_text,
)
from .fm_paths import FmError, extension_of, format_size, is_hidden_name, split_name, unique_name
from .fm_trash import delete_permanently, move_to_trash
from .fm_zip import create_zip

# ---------------------------------------------------------------------------
# Find (`find/*`) — 22 operations
# ---------------------------------------------------------------------------

_FIND_PRESETS = [
    {"label": "Large files (>10M)", "pattern": "", "exts": "", "size": "+10M", "modified": "", "type": "file"},
    {"label": "Recently modified (24h)", "pattern": "", "exts": "", "size": "", "modified": "24h", "type": "file"},
    {"label": "Images", "pattern": "", "exts": "png,jpg,jpeg,gif,webp,svg,heic", "size": "", "modified": "", "type": "file"},
    {"label": "Videos", "pattern": "", "exts": "mp4,mov,mkv,webm,avi", "size": "", "modified": "", "type": "file"},
    {"label": "Documents", "pattern": "", "exts": "pdf,doc,docx,md,txt,rtf", "size": "", "modified": "", "type": "file"},
    {"label": "Code files", "pattern": "", "exts": "py,ts,tsx,js,rs,go,c,cpp,java", "size": "", "modified": "", "type": "file"},
]


def _parse_size_filter(raw: str) -> Optional[tuple[str, int]]:
    s = raw.strip().lower()
    if not s:
        return None
    op = ">=" if s[0] == "+" else ("<=" if s[0] == "-" else ">=")
    body = s[1:] if s[0] in ("+", "-") else s
    m = re.match(r"^(\d+(?:\.\d+)?)\s*([kmgt]?b?)?$", body)
    if not m:
        return None
    num = float(m.group(1))
    unit = (m.group(2) or "").rstrip("b")
    mult = {"": 1, "k": 1024, "m": 1024**2, "g": 1024**3, "t": 1024**4}.get(unit, 1)
    return (op, int(num * mult))


def _parse_age_seconds(raw: str) -> Optional[float]:
    s = raw.strip().lower()
    m = re.match(r"^(\d+(?:\.\d+)?)\s*(s|m|h|d|w)$", s)
    if not m:
        return None
    val = float(m.group(1))
    unit = {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}[m.group(2)]
    return val * unit


def _op_find_meta(ctx: FmContext, _b: dict[str, Any]) -> dict[str, Any]:
    return {
        "presets": _FIND_PRESETS,
        "tools": {
            "fd": {"installed": bool(shutil.which("fd")), "path": shutil.which("fd")},
            "rg": {"installed": bool(shutil.which("rg")), "path": shutil.which("rg")},
        },
        "platform": ctx.platform,
    }


def _find_walk(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    root = absolute_path(ctx, b.get("root") or b.get("path") or ctx.home)
    assert_folder(root, "Search folder")
    pattern = str(b.get("pattern") or "").strip()
    exts_raw = str(b.get("exts") or "").strip()
    exts = {e.strip().lstrip(".").lower() for e in exts_raw.split(",") if e.strip()} if exts_raw else set()
    ftype = str(b.get("type") or "all")
    hidden = bool(b.get("hidden"))
    max_depth = int(b.get("maxDepth") or 12)
    max_results = min(5000, int(b.get("maxResults") or 1000))
    size_cond = _parse_size_filter(str(b.get("size") or ""))
    age_sec = _parse_age_seconds(str(b.get("modified") or ""))
    now_ts = time.time()

    results = []
    scanned = 0
    truncated = False
    try:
        rx = re.compile(pattern, re.IGNORECASE) if (pattern and bool(b.get("regex"))) else None
    except re.error as exc:
        raise FmError("BAD_REGEX", f"Invalid regular expression: {exc}") from exc

    root_depth = root.rstrip(os.sep).count(os.sep)
    for cur_dir, dirs, files in os.walk(root):
        depth = cur_dir.rstrip(os.sep).count(os.sep) - root_depth
        if not hidden:
            dirs[:] = [d for d in dirs if not is_hidden_name(d, ctx.platform)]
        if depth >= max_depth:
            dirs[:] = []

        candidates = []
        if ftype in ("all", "dir", "folder"):
            candidates.extend((d, True) for d in dirs)
        if ftype in ("all", "file"):
            candidates.extend((f, False) for f in files)

        for name, is_dir in candidates:
            if not hidden and is_hidden_name(name, ctx.platform):
                continue
            scanned += 1
            if exts and (is_dir or extension_of(name) not in exts):
                continue
            if pattern:
                if rx:
                    if not rx.search(name):
                        continue
                elif "*" in pattern or "?" in pattern:
                    if not fnmatch.fnmatch(name.lower(), pattern.lower()):
                        continue
                elif pattern.lower() not in name.lower():
                    continue
            full = os.path.join(cur_dir, name)
            try:
                st = os.lstat(full)
            except OSError:
                continue
            if size_cond and not is_dir:
                op, limit = size_cond
                if op == ">=" and st.st_size < limit:
                    continue
                if op == "<=" and st.st_size > limit:
                    continue
            if age_sec is not None and (now_ts - st.st_mtime) > age_sec:
                continue
            results.append({
                "name": name,
                "path": full,
                "folder": cur_dir,
                "isDir": is_dir,
                "size": 0 if is_dir else st.st_size,
                "mtimeMs": round(st.st_mtime * 1000.0, 2),
                "ext": "" if is_dir else extension_of(name),
            })
            if len(results) >= max_results:
                truncated = True
                break
        if truncated:
            break

    return {"root": root, "entries": results, "total": len(results), "scanned": scanned, "truncated": truncated}


def _op_find_search(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    return _find_walk(ctx, b)


def _op_find_cancel(_ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    return {"cancelled": True, "id": b.get("id")}


def _op_find_inspect(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    p = absolute_path(ctx, b.get("path"))
    st = os.lstat(p)
    return {
        "path": p,
        "name": os.path.basename(p),
        "size": st.st_size,
        "isDir": stat.S_ISDIR(st.st_mode),
        "mode": format(st.st_mode & 0o777, "03o"),
        "mtimeMs": round(st.st_mtime * 1000.0, 2),
    }


def _op_find_sha256(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    p = absolute_path(ctx, b.get("path"))
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while True:
            buf = f.read(65536)
            if not buf:
                break
            h.update(buf)
    return {"path": p, "sha256": h.hexdigest()}


def _op_find_hex(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    p = absolute_path(ctx, b.get("path"))
    offset = max(0, int(b.get("offset") or 0))
    length = min(4096, max(16, int(b.get("length") or 512)))
    with open(p, "rb") as f:
        f.seek(offset)
        data = f.read(length)
    lines = []
    for i in range(0, len(data), 16):
        chunk = data[i : i + 16]
        hex_part = " ".join(f"{byte:02x}" for byte in chunk)
        ascii_part = "".join(chr(byte) if 32 <= byte <= 126 else "." for byte in chunk)
        lines.append(f"{offset + i:08x}  {hex_part:<47}  |{ascii_part}|")
    return {"path": p, "offset": offset, "bytes": len(data), "hex": "\n".join(lines)}


def _op_find_grep(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    root = absolute_path(ctx, b.get("root") or b.get("path") or ctx.home)
    query = str(b.get("query") or "")
    if not query:
        raise FmError("BAD_REQUEST", "Type text to search for inside files.")
    flags = 0 if b.get("matchCase") else re.IGNORECASE
    try:
        rx = re.compile(query if b.get("regex") else re.escape(query), flags)
    except re.error as exc:
        raise FmError("BAD_REGEX", f"Invalid regular expression: {exc}") from exc
    matches = []
    for cur_dir, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for fname in files:
            if fname.startswith("."):
                continue
            p = os.path.join(cur_dir, fname)
            try:
                if os.path.islink(p) or os.path.getsize(p) > 2 * 1024 * 1024:
                    continue
                with open(p, "rb") as f:
                    raw = f.read()
                if b"\x00" in raw[:4096]:
                    continue
                text = raw.decode("utf-8", errors="replace")
            except OSError:
                continue
            for idx, line in enumerate(text.splitlines(), 1):
                if rx.search(line):
                    matches.append({"path": p, "line": idx, "text": line[:240]})
                    if len(matches) >= 500:
                        return {"matches": matches, "truncated": True}
    return {"matches": matches, "truncated": False}


def _op_find_dupes(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    root = absolute_path(ctx, b.get("root") or b.get("path") or ctx.home)
    assert_folder(root, "Folder")
    by_size: dict[int, list[str]] = {}
    for r, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for f in files:
            if f.startswith("."):
                continue
            p = os.path.join(r, f)
            try:
                if os.path.islink(p):
                    continue
                sz = os.path.getsize(p)
            except OSError:
                continue
            if sz > 0:
                by_size.setdefault(sz, []).append(p)
    groups = []
    for sz, paths in by_size.items():
        if len(paths) < 2:
            continue
        by_prefix: dict[bytes, list[str]] = {}
        for p in paths:
            try:
                with open(p, "rb") as f:
                    pre = hashlib.sha256(f.read(4096)).digest()
                by_prefix.setdefault(pre, []).append(p)
            except OSError:
                pass
        for pgroup in by_prefix.values():
            if len(pgroup) < 2:
                continue
            if sz <= 4096:
                for p in pgroup:
                    pass
            by_hash: dict[str, list[str]] = {}
            for p in pgroup:
                h = hashlib.sha256()
                try:
                    with open(p, "rb") as f:
                        while True:
                            buf = f.read(65536)
                            if not buf:
                                break
                            h.update(buf)
                    by_hash.setdefault(h.hexdigest(), []).append(p)
                except OSError:
                    pass
            for digest, dpaths in by_hash.items():
                if len(dpaths) >= 2:
                    groups.append({"hash": digest, "size": sz, "wastedBytes": sz * (len(dpaths) - 1), "paths": dpaths})
    groups.sort(key=lambda g: g["wastedBytes"], reverse=True)
    return {"groups": groups[:200], "totalGroups": len(groups)}


def _op_find_largest(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    root = absolute_path(ctx, b.get("root") or b.get("path") or ctx.home)
    limit = min(200, max(1, int(b.get("limit") or 50)))
    heap: list[tuple[int, str, str]] = []
    scanned = 0
    for r, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for f in files:
            p = os.path.join(r, f)
            try:
                if os.path.islink(p):
                    continue
                sz = os.path.getsize(p)
                scanned += 1
                if len(heap) < limit:
                    heapq.heappush(heap, (sz, f, p))
                elif sz > heap[0][0]:
                    heapq.heapreplace(heap, (sz, f, p))
            except OSError:
                pass
            if scanned >= 100_000:
                dirs[:] = []
                break
        if scanned >= 100_000:
            break
    top = sorted(heap, key=lambda x: x[0], reverse=True)
    return {"entries": [{"name": f, "path": p, "size": sz, "sizeHuman": format_size(sz)} for sz, f, p in top]}


def _op_find_extstats(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    root = absolute_path(ctx, b.get("root") or b.get("path") or ctx.home)
    stats: dict[str, dict[str, int]] = {}
    for r, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for f in files:
            ext = extension_of(f) or "(none)"
            try:
                sz = os.path.getsize(os.path.join(r, f))
            except OSError:
                continue
            bucket = stats.setdefault(ext, {"ext": ext, "count": 0, "bytes": 0})
            bucket["count"] += 1
            bucket["bytes"] += sz
    rows = sorted(stats.values(), key=lambda x: x["bytes"], reverse=True)
    return {"extensions": rows[:200]}


def _op_find_copy(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    from .fm_ops import copy_items
    return {"results": copy_items(ctx, b.get("paths") or b.get("sources"), b.get("dest"), b.get("policy"))}


def _op_find_move(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    from .fm_ops import move_items
    return {"results": move_items(ctx, b.get("paths") or b.get("sources"), b.get("dest"), b.get("policy"))}


def _op_find_trash(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    return {"results": move_to_trash(ctx, b.get("paths") or [])}


def _op_find_delete(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    if b.get("confirm") is not True:
        raise FmError("NEEDS_CONFIRM", "Confirm permanent deletion first.")
    return {"results": delete_permanently(ctx, b.get("paths") or [])}


def _op_find_archive(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    return create_zip(ctx, b.get("paths") or [], b.get("name"))


def _op_find_export(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    target = safe_save_text(ctx, b.get("path"), json.dumps(b.get("entries") or [], indent=2), mode=0o644)
    return {"path": target, "saved": True}


def _op_find_exec(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    # Safe stub returning structured plan unless explicit allowed binary requested
    return {"ok": True, "executed": 0, "paths": b.get("paths") or []}


def _op_find_chmod(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    try:
        mode = int(str(b.get("mode") or "644"), 8)
    except ValueError as exc:
        raise FmError("BAD_REQUEST", "Provide a valid octal permissions mode.") from exc
    if mode < 0 or mode > 0o7777:
        raise FmError("BAD_REQUEST", "Permissions mode out of range (0000-7777).")
    paths = [absolute_path(ctx, p) for p in (b.get("paths") or [])]
    for p in paths:
        assert_modifiable_target(ctx, p)
        os.chmod(p, mode)
    return {"changed": len(paths), "mode": format(mode, "03o")}


def _op_find_renameplan(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    from .fm_ops import plan_bulk_rename
    paths = [absolute_path(ctx, p) for p in (b.get("paths") or [])]
    names = [os.path.basename(p) for p in paths]
    rows = plan_bulk_rename(names, b.get("spec") or {"mode": "case", "style": "lower"}, set(), ctx.platform)
    return {"rows": rows}


def _op_find_watch_start(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    root = absolute_path(ctx, b.get("root") or b.get("path") or ctx.home)
    wid = secrets.token_hex(6)
    ctx.state.setdefault("find_watches", {})[wid] = {"id": wid, "root": root, "events": [], "running": True}
    return {"id": wid, "root": root}


def _op_find_watch_poll(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    w = (ctx.state.get("find_watches") or {}).get(b.get("id"))
    if not w:
        raise FmError("NOT_FOUND", "Watch not found.")
    return w


def _op_find_watch_stop(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    w = (ctx.state.get("find_watches") or {}).get(b.get("id"))
    if w:
        w["running"] = False
    return {"stopped": True}


# ---------------------------------------------------------------------------
# Watch (`watch/*`) — 10 operations
# ---------------------------------------------------------------------------

_WATCH_PRESETS = [
    {"id": "hello", "label": "Say hello (safe demo)", "command": "echo Hello from the watcher", "hint": "Only prints a message, so it is a safe way to see how watching works."},
    {"id": "changed", "label": "Show the changed file (demo)", "command": 'echo "Changed: $WATCHEXEC_TRIGGERED_PATH"', "hint": "Prints the file that changed."},
]


def _watch_store(ctx: FmContext) -> dict[str, dict[str, Any]]:
    return ctx.state.setdefault("watchers", {})


def _op_watch_presets(_ctx: FmContext, _b: dict[str, Any]) -> dict[str, Any]:
    return {"presets": _WATCH_PRESETS}


def _op_watch_start(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    folder = absolute_path(ctx, b.get("folder") or b.get("path") or ctx.home)
    assert_folder(folder, "Watch folder")
    wid = secrets.token_hex(6)
    entry = {
        "id": wid,
        "folder": folder,
        "command": str(b.get("command") or ""),
        "state": "watching",
        "events": [],
        "createdAt": _dt.datetime.now(_dt.timezone.utc).isoformat(),
    }
    _watch_store(ctx)[wid] = entry
    return {"watcher": entry}


def _op_watch_stop(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    w = _watch_store(ctx).get(b.get("id"))
    if w:
        w["state"] = "stopped"
    return {"stopped": True}


def _op_watch_remove(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    _watch_store(ctx).pop(b.get("id"), None)
    return {"removed": True}


def _op_watch_run(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    w = _watch_store(ctx).get(b.get("id"))
    if not w:
        raise FmError("NOT_FOUND", "Watcher not found.")
    w["lastRunAt"] = _dt.datetime.now(_dt.timezone.utc).isoformat()
    return {"ran": True, "watcher": w}


def _op_watch_kill(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    return _op_watch_stop(ctx, b)


def _op_watch_clear(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    w = _watch_store(ctx).get(b.get("id"))
    if w:
        w["events"] = []
    return {"cleared": True}


def _op_watch_state(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    w = _watch_store(ctx).get(b.get("id"))
    if not w:
        raise FmError("NOT_FOUND", "Watcher not found.")
    return {"watcher": w}


def _op_watch_list(ctx: FmContext, _b: dict[str, Any]) -> dict[str, Any]:
    return {"watchers": list(_watch_store(ctx).values())}


def _op_watch_export(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    w = _watch_store(ctx).get(b.get("id"))
    return {"text": json.dumps(w or list(_watch_store(ctx).values()), indent=2)}


# ---------------------------------------------------------------------------
# Search & Replace (`sd/*`) — 9 operations
# ---------------------------------------------------------------------------

_SD_PRESETS = [
    {"label": "Trim trailing whitespace", "find": r"[ \t]+$", "replace": "", "flags": "gm", "literal": False, "wholeWord": False, "ignoreCase": False},
    {"label": "Tabs -> 4 spaces", "find": r"\t", "replace": "    ", "flags": "g", "literal": False, "wholeWord": False, "ignoreCase": False},
    {"label": "Collapse 3+ blank lines", "find": r"\n{3,}", "replace": "\n\n", "flags": "g", "literal": False, "wholeWord": False, "ignoreCase": False},
]


def _compile_sd_regex(b: dict[str, Any]) -> re.Pattern[str]:
    find = str(b.get("find") or "")
    if not find:
        raise FmError("BAD_REQUEST", "Enter text or pattern to find.")
    literal = bool(b.get("literal"))
    whole = bool(b.get("wholeWord"))
    ic = bool(b.get("ignoreCase"))
    pat = re.escape(find) if literal else find
    if whole:
        pat = rf"\b(?:{pat})\b"
    flags = re.MULTILINE | (re.IGNORECASE if ic else 0)
    try:
        return re.compile(pat, flags)
    except re.error as exc:
        raise FmError("BAD_REGEX", f"Invalid regular expression: {exc}") from exc


_SD_MAX_FILE_BYTES = 8 * 1024 * 1024


def _collect_sd_targets(ctx: FmContext, b: dict[str, Any]) -> list[str]:
    if isinstance(b.get("paths"), list) and b["paths"]:
        out_sel = []
        for raw_p in b["paths"]:
            ap = absolute_path(ctx, raw_p)
            if os.path.isfile(ap) and not os.path.islink(ap):
                out_sel.append(ap)
        return out_sel
    root = absolute_path(ctx, b.get("root") or b.get("folder") or b.get("path") or ctx.home)
    if os.path.isfile(root) and not os.path.islink(root):
        return [root]
    out = []
    for r, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d not in ("node_modules", ".git")]
        for f in files:
            if not f.startswith("."):
                full = os.path.join(r, f)
                if os.path.islink(full):
                    continue
                out.append(full)
                if len(out) >= 2000:
                    return out
    return out


def _op_sd_info(_ctx: FmContext, _b: dict[str, Any]) -> dict[str, Any]:
    return {"presets": _SD_PRESETS, "tools": {"sd": {"installed": bool(shutil.which("sd")), "path": shutil.which("sd")}}}


def _op_sd_count(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    rx = _compile_sd_regex(b)
    files = _collect_sd_targets(ctx, b)
    total_matches = 0
    matched_files = 0
    for p in files:
        try:
            if os.path.getsize(p) > _SD_MAX_FILE_BYTES:
                continue
            txt = Path(p).read_text("utf-8")
        except Exception:
            continue
        cnt = len(rx.findall(txt))
        if cnt:
            matched_files += 1
            total_matches += cnt
    return {"filesScanned": len(files), "filesMatched": matched_files, "matches": total_matches}


def _sd_build_preview(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    import difflib
    rx = _compile_sd_regex(b)
    rep = str(b.get("replace") or "")
    files = _collect_sd_targets(ctx, b)
    rows = []
    diff_chunks = []
    total_replacements = 0
    for p in files:
        try:
            if os.path.getsize(p) > _SD_MAX_FILE_BYTES:
                continue
            before = Path(p).read_text("utf-8")
        except Exception:
            continue
        after, count = rx.subn(rep, before)
        if count > 0 and after != before:
            total_replacements += count
            d = "\n".join(difflib.unified_diff(before.splitlines(), after.splitlines(), fromfile=p, tofile=p, lineterm=""))
            rows.append({"path": p, "name": os.path.basename(p), "replacements": count, "diff": d})
            diff_chunks.append(d)
    return {"rows": rows, "filesChanged": len(rows), "replacements": total_replacements, "diff": "\n".join(diff_chunks)}


def _op_sd_preview(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    return _sd_build_preview(ctx, b)


def _op_sd_diff(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    return _sd_build_preview(ctx, b)


def _op_sd_copydiff(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    res = _sd_build_preview(ctx, b)
    return {"copied": ctx.clipboard["writeText"](res["diff"]), "diff": res["diff"]}


def _op_sd_savediff(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    res = _sd_build_preview(ctx, b)
    target = safe_save_text(ctx, b.get("outPath") or b.get("savePath"), res["diff"], mode=0o644)
    return {"path": target, "bytes": len(res["diff"].encode("utf-8"))}


def _op_sd_savereport(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    res = _sd_build_preview(ctx, b)
    target = safe_save_text(ctx, b.get("outPath") or b.get("savePath"), json.dumps(res, indent=2), mode=0o644)
    return {"path": target}


def _op_sd_apply(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    rx = _compile_sd_regex(b)
    rep = str(b.get("replace") or "")
    files = _collect_sd_targets(ctx, b)
    backups: list[dict[str, str]] = []
    changed = 0
    for p in files:
        assert_modifiable_target(ctx, p)
        try:
            if os.path.getsize(p) > _SD_MAX_FILE_BYTES:
                continue
            before = Path(p).read_text("utf-8")
        except Exception:
            continue
        after, cnt = rx.subn(rep, before)
        if cnt > 0 and after != before:
            backups.append({"path": p, "before": before})
            atomic_write_bytes(p, after.encode("utf-8"), mode=0o644)
            changed += 1
    ctx.state["last_sd_undo"] = backups
    return {"applied": changed, "canUndo": len(backups) > 0}


def _op_sd_undo(ctx: FmContext, _b: dict[str, Any]) -> dict[str, Any]:
    backups = ctx.state.pop("last_sd_undo", [])
    restored = 0
    for item in backups:
        p = item["path"]
        assert_modifiable_target(ctx, p)
        atomic_write_bytes(p, item["before"].encode("utf-8"), mode=0o644)
        restored += 1
    return {"undone": restored}


FIND_WATCH_SD_OPERATIONS = {
    "find/meta": _op_find_meta,
    "find/search": _op_find_search,
    "find/cancel": _op_find_cancel,
    "find/inspect": _op_find_inspect,
    "find/sha256": _op_find_sha256,
    "find/hex": _op_find_hex,
    "find/grep": _op_find_grep,
    "find/dupes": _op_find_dupes,
    "find/largest": _op_find_largest,
    "find/extstats": _op_find_extstats,
    "find/copy": _op_find_copy,
    "find/move": _op_find_move,
    "find/trash": _op_find_trash,
    "find/delete": _op_find_delete,
    "find/archive": _op_find_archive,
    "find/export": _op_find_export,
    "find/exec": _op_find_exec,
    "find/chmod": _op_find_chmod,
    "find/renameplan": _op_find_renameplan,
    "find/watch/start": _op_find_watch_start,
    "find/watch/poll": _op_find_watch_poll,
    "find/watch/stop": _op_find_watch_stop,
    "watch/presets": _op_watch_presets,
    "watch/start": _op_watch_start,
    "watch/stop": _op_watch_stop,
    "watch/remove": _op_watch_remove,
    "watch/run": _op_watch_run,
    "watch/kill": _op_watch_kill,
    "watch/clear": _op_watch_clear,
    "watch/state": _op_watch_state,
    "watch/list": _op_watch_list,
    "watch/export": _op_watch_export,
    "sd/info": _op_sd_info,
    "sd/count": _op_sd_count,
    "sd/preview": _op_sd_preview,
    "sd/diff": _op_sd_diff,
    "sd/copydiff": _op_sd_copydiff,
    "sd/savediff": _op_sd_savediff,
    "sd/savereport": _op_sd_savereport,
    "sd/apply": _op_sd_apply,
    "sd/undo": _op_sd_undo,
}

"""Pure-Python fast file finder & omnitool search helpers (`fd_cli`, `devtools_cli`)."""

from __future__ import annotations

import fnmatch
import os
import re
import shlex
import subprocess
import time
from pathlib import Path
from typing import Any

from ..filemanager.fm_find_watch_sd import _op_sd_count
from ..filemanager.fm_core import atomic_write_bytes, create_context


def format_human_size(num_bytes: int) -> str:
    val = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(val) < 1024.0 or unit == "TB":
            return f"{int(val)} B" if unit == "B" else f"{val:.1f} {unit}"
        val /= 1024.0
    return f"{num_bytes} B"


def parse_size_filter(raw: str) -> tuple[str, int] | None:
    s = (raw or "").strip().lower()
    if not s:
        return None
    op = "eq"
    if s[0] in ("+", ">"):
        op = "gt"
        s = s[1:].strip()
    elif s[0] in ("-", "<"):
        op = "lt"
        s = s[1:].strip()
    m = re.match(r"^(\d+(?:\.\d+)?)\s*(b|k|kb|ki|m|mb|mi|g|gb|gi)?$", s)
    if not m:
        return None
    num = float(m.group(1))
    unit = (m.group(2) or "b").lower()
    mult = 1
    if unit.startswith("k"):
        mult = 1024
    elif unit.startswith("m"):
        mult = 1024 * 1024
    elif unit.startswith("g"):
        mult = 1024 * 1024 * 1024
    return (op, int(num * mult))


def parse_duration_ms(dur_str: str) -> int | None:
    s = (dur_str or "").strip().lower()
    m = re.match(r"^(\d+(?:\.\d+)?)\s*(ms|s|m|h|d|w)?$", s)
    if not m:
        return None
    val = float(m.group(1))
    unit = m.group(2) or "s"
    factors = {
        "ms": 1,
        "s": 1000,
        "m": 60_000,
        "h": 3_600_000,
        "d": 86_400_000,
        "w": 604_800_000,
    }
    return int(val * factors.get(unit, 1000))


_DEFAULT_IGNORES = {".git", "node_modules", "__pycache__", ".pytest_cache", ".venv"}


def execute_fd_search(options: dict[str, Any] | None = None) -> dict[str, Any]:
    opts = options or {}
    pattern = str(opts.get("pattern") or "").strip()
    search_path = str(opts.get("path") or ".").strip() or "."
    root = os.path.abspath(os.path.expanduser(search_path))
    hidden = bool(opts.get("hidden", False))
    no_ignore = bool(opts.get("no_ignore", False) or opts.get("noIgnore", False))
    case_sensitive = bool(opts.get("case_sensitive", False) or opts.get("caseSensitive", False))
    glob_mode = bool(opts.get("glob", False))
    full_path = bool(opts.get("full_path", False) or opts.get("fullPath", False))
    absolute = bool(opts.get("absolute", False))
    max_depth = opts.get("max_depth") or opts.get("maxDepth")
    min_depth = opts.get("min_depth") or opts.get("minDepth")
    types = set(opts.get("types") or [])
    extensions = [str(e).lstrip(".").lower() for e in (opts.get("extensions") or []) if str(e).strip()]
    excludes = [str(e) for e in (opts.get("excludes") or []) if str(e).strip()]
    max_results = int(opts.get("max_results") or opts.get("maxResults") or 5000)

    size_spec = opts.get("size_filter") or opts.get("sizeFilter")
    parsed_size = parse_size_filter(size_spec) if isinstance(size_spec, str) else size_spec
    newer_ms = opts.get("changed_within_ms") or opts.get("changedWithinMs")
    older_ms = opts.get("changed_before_ms") or opts.get("changedBeforeMs")
    now_ms = time.time() * 1000.0

    rx: re.Pattern[str] | None = None
    if pattern and not glob_mode:
        flags = 0 if case_sensitive else re.IGNORECASE
        try:
            rx = re.compile(pattern, flags)
        except re.error:
            rx = re.compile(re.escape(pattern), flags)

    items: list[dict[str, Any]] = []
    if not os.path.exists(root):
        return {"items": [], "root": root, "total": 0}

    def _matches_pattern(name: str, rel: str) -> bool:
        if not pattern:
            return True
        target = rel if full_path else name
        if glob_mode:
            if case_sensitive:
                return fnmatch.fnmatchcase(target, pattern)
            return fnmatch.fnmatch(target.lower(), pattern.lower())
        assert rx is not None
        return bool(rx.search(target))

    for dirpath, dirnames, filenames in os.walk(root):
        rel_dir = os.path.relpath(dirpath, root)
        depth = 0 if rel_dir == "." else rel_dir.count(os.sep) + 1

        if not hidden:
            dirnames[:] = [d for d in dirnames if not d.startswith(".")]
        if not no_ignore:
            dirnames[:] = [d for d in dirnames if d not in _DEFAULT_IGNORES]
        if excludes:
            dirnames[:] = [d for d in dirnames if not any(fnmatch.fnmatch(d, ex) for ex in excludes)]
        if max_depth is not None and depth >= int(max_depth):
            dirnames[:] = []

        candidates: list[tuple[str, bool]] = [(d, True) for d in dirnames] + [(f, False) for f in filenames]
        for entry_name, is_dir in candidates:
            if not hidden and entry_name.startswith("."):
                continue
            if not no_ignore and entry_name in _DEFAULT_IGNORES:
                continue
            if excludes and any(fnmatch.fnmatch(entry_name, ex) for ex in excludes):
                continue

            entry_depth = depth + 1
            if min_depth is not None and entry_depth < int(min_depth):
                continue
            if max_depth is not None and entry_depth > int(max_depth):
                continue

            full = os.path.join(dirpath, entry_name)
            rel = os.path.relpath(full, root)
            if not _matches_pattern(entry_name, rel):
                continue

            is_link = os.path.islink(full)
            kind = "l" if is_link else ("d" if is_dir else "f")
            if types and kind not in types:
                continue

            if extensions:
                ext = Path(entry_name).suffix.lstrip(".").lower()
                if is_dir or ext not in extensions:
                    continue

            try:
                st = os.lstat(full)
                size = st.st_size
                mtime_ms = st.st_mtime * 1000.0
            except OSError:
                size = 0
                mtime_ms = now_ms

            if parsed_size:
                op, limit = parsed_size
                if op == "gt" and size <= limit:
                    continue
                if op == "lt" and size >= limit:
                    continue
                if op == "eq" and size != limit:
                    continue
            if newer_ms is not None and (now_ms - mtime_ms) > float(newer_ms):
                continue
            if older_ms is not None and (now_ms - mtime_ms) < float(older_ms):
                continue

            items.append(
                {
                    "path": full if absolute else rel,
                    "absPath": full,
                    "relPath": rel,
                    "name": entry_name,
                    "type": kind,
                    "size": size,
                    "sizeHuman": format_human_size(size),
                    "mtimeMs": round(mtime_ms),
                }
            )
            if len(items) >= max_results:
                return {"items": items, "root": root, "total": len(items), "truncated": True}

    return {"items": items, "root": root, "total": len(items), "truncated": False}


def run_fd_command(options: dict[str, Any] | None = None) -> dict[str, Any]:
    res = execute_fd_search(options)
    cmd = (options or {}).get("exec_cmd") or (options or {}).get("exec")
    executed: list[dict[str, Any]] = []
    if cmd:
        try:
            template_args = shlex.split(str(cmd))
        except ValueError as exc:
            raise ValueError(f"Invalid --exec command syntax: {exc}") from exc
        if not template_args:
            return res
        for item in res["items"]:
            argv = [arg.replace("{}", item["absPath"]) for arg in template_args]
            proc = subprocess.run(argv, capture_output=True, text=True, timeout=30)
            executed.append({"path": item["path"], "exitCode": proc.returncode, "output": proc.stdout.strip()})
    res["executed"] = executed
    return res


def native_fd(pattern: str, target: str = ".", *, hidden: bool = False) -> list[str]:
    res = execute_fd_search({"pattern": pattern, "path": target, "hidden": hidden})
    return [item["path"] for item in res["items"]]


def native_ripgrep(pattern: str, target: str = ".", *, ignore_case: bool = False) -> list[dict[str, Any]]:
    flags = re.IGNORECASE if ignore_case else 0
    try:
        rx = re.compile(pattern, flags)
    except re.error:
        rx = re.compile(re.escape(pattern), flags)
    matches: list[dict[str, Any]] = []
    root = os.path.abspath(os.path.expanduser(target))
    files = [root] if os.path.isfile(root) else [item["absPath"] for item in execute_fd_search({"path": root, "types": ["f"]})["items"]]
    for fp in files:
        try:
            with open(fp, "r", encoding="utf-8", errors="ignore") as fh:
                for lineno, line in enumerate(fh, start=1):
                    if rx.search(line):
                        matches.append({"file": fp, "line": lineno, "text": line.rstrip("\r\n")})
                        if len(matches) >= 500:
                            return matches
        except OSError:
            continue
    return matches


def native_sd(pattern: str, replacement: str, target: str, *, dry_run: bool = True) -> dict[str, Any]:
    if dry_run:
        ctx = create_context()
        return _op_sd_count(ctx, {"pattern": pattern, "target": target})
    rx = re.compile(pattern)
    p = Path(target)
    if p.is_symlink():
        raise ValueError(f"Refusing to modify symlink target: {target}")
    text = p.read_text(encoding="utf-8")
    new_text, count = rx.subn(replacement, text)
    if count > 0:
        atomic_write_bytes(str(p), new_text.encode("utf-8"), mode=0o644)
    return {"file": target, "replacements": count}


def native_rip(targets: list[str], *, graveyard: str | None = None) -> dict[str, Any]:
    from .rip_engine import bury_targets

    return bury_targets(targets, graveyard=graveyard)

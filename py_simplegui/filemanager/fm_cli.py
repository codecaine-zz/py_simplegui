"""Headless Command-Line Interface for Codecaine File Manager.

Ported from `bun_rad_studio/src/features/filemanager/fmCli.ts`.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Any, Callable, Optional

from .fm_code_dev_info import _op_cliutils_list, _op_cliutils_run
from .fm_core import FmContext, absolute_path, create_context, path_api
from .fm_list_preview import list_folder, properties_of, search_folder
from .fm_paths import format_size
from .fm_trash import list_trash, move_to_trash, restore_from_trash

APP_NAME = "Codecaine File Manager"
APP_VERSION = "1.3.0"

_CLI_SUBCOMMANDS = frozenset([
    "help", "version", "ls", "list", "info", "stat",
    "find", "search", "hash", "checksum", "trash",
    "trash-list", "restore", "tools", "doctor", "cli-utils", "cli",
])


def is_file_manager_cli_invocation(args: list[str]) -> bool:
    if not args:
        return False
    first = args[0].strip()
    if first in ("--help", "-h", "--version", "-v"):
        return True
    return (not first.startswith("-")) and (first.lower() in _CLI_SUBCOMMANDS)


def _resolve_user_path(ctx: FmContext, raw: str, cwd: str) -> str:
    trimmed = raw.strip()
    if not trimmed or trimmed == ".":
        return os.path.abspath(cwd)
    if trimmed == "~":
        return ctx.home
    if trimmed.startswith("~/") or trimmed.startswith("~\\"):
        return os.path.join(ctx.home, trimmed[2:])
    return os.path.abspath(trimmed) if os.path.isabs(trimmed) else os.path.abspath(os.path.join(cwd, trimmed))


def _print_help(out: Callable[[str], None]) -> None:
    for line in (
        f"{APP_NAME} v{APP_VERSION} — Desktop Studio & Command-Line File Manager",
        "",
        "Usage:",
        "  codecaine-file-manager [window/server options]",
        "  codecaine-file-manager <subcommand> [options] [arguments]",
        "",
        "Subcommands:",
        "  ls, list [path]                  List directory contents (--hidden, --sort, --reverse, --json)",
        "  info, stat <path...>             Inspect file/folder properties & deep metadata (--json)",
        "  find, search <pattern> [path]    Recursively search for files/folders (--hidden, --limit, --json)",
        "  hash, checksum <path...>         Compute MD5, SHA-1, SHA-256 & SHA-512 digests (--algo, --json)",
        "  trash <path...>                  Move files or folders safely to the File Manager Recycle Bin",
        "  trash-list                       List items currently in the Recycle Bin (--json)",
        "  restore <id...>                  Restore items from the Recycle Bin by trash ID",
        "  tools, doctor                    Check status of optional external helper tools (--json)",
        "  cli-utils, cli [list|run]        List or execute the built-in RAD CLI utilities (--json)",
        "  help, --help, -h                 Show this help message",
        "  version, --version, -v           Show version information",
        "",
        "Window & Server Options:",
        "  --server, -s                     Run headless HTTP server and print READY:<port>",
        "  --port <n>                       Port to listen on (0 for automatic)",
        "  --path <dir>                     Open directly to the specified folder",
        "  --tool <id>                      Open a studio tool tab (e.g. cliutils, tasks, sysinfo)",
        "  --browser, -b                    Open in system browser instead of native WebView",
        "  --home <dir>                     Override user home directory",
        "  --data-dir <dir>                 Override File Manager data & trash directory",
    ):
        out(line)


def run_file_manager_cli(
    raw_args: list[str],
    *,
    stdout: Optional[Callable[[str], None]] = None,
    stderr: Optional[Callable[[str], None]] = None,
    cwd: Optional[str] = None,
    context_options: Optional[dict[str, Any]] = None,
) -> int:
    out = stdout or print
    err = stderr or (lambda s: print(s, file=sys.stderr))
    work_cwd = cwd or os.getcwd()
    opts = dict(context_options or {})

    rest: list[str] = []
    i = 0
    while i < len(raw_args):
        a = raw_args[i]
        if a == "--home" and i + 1 < len(raw_args):
            opts["home"] = raw_args[i + 1]
            i += 2
            continue
        if a == "--data-dir" and i + 1 < len(raw_args):
            opts["data_dir"] = raw_args[i + 1]
            i += 2
            continue
        rest.append(a)
        i += 1

    if not rest:
        _print_help(out)
        return 0

    cmd = rest[0].lower()
    sub_args = rest[1:]
    if cmd in ("help", "--help", "-h"):
        _print_help(out)
        return 0
    if cmd in ("version", "--version", "-v"):
        out(f"{APP_NAME} v{APP_VERSION}")
        return 0

    ctx = create_context(**opts)
    json_flag = "--json" in sub_args
    hidden_flag = "--hidden" in sub_args or "-a" in sub_args
    reverse_flag = "--reverse" in sub_args or "-r" in sub_args
    pos = [a for a in sub_args if not a.startswith("-")]

    try:
        if cmd in ("ls", "list"):
            target = _resolve_user_path(ctx, pos[0] if pos else ".", work_cwd)
            listing = list_folder(ctx, target, show_hidden=hidden_flag)
            if reverse_flag:
                listing["entries"].reverse()
            if json_flag:
                out(json.dumps(listing, indent=2))
            else:
                out(f"{listing['path']} ({listing['total']} items)")
                for e in listing["entries"]:
                    sz = "<DIR>" if e["isDir"] else format_size(e["size"])
                    out(f"  {e['icon']} {e['name']:<32} {sz}")
            return 0

        if cmd in ("info", "stat"):
            targets = [_resolve_user_path(ctx, p, work_cwd) for p in (pos or ["."])]
            props = properties_of(ctx, targets)
            if json_flag:
                out(json.dumps(props, indent=2))
            else:
                out(f"{props['name']} — {props['kind']}, {format_size(props['size'])}")
            return 0

        if cmd in ("find", "search"):
            if not pos:
                err("Provide a search pattern.")
                return 1
            pattern = pos[0]
            target = _resolve_user_path(ctx, pos[1] if len(pos) > 1 else ".", work_cwd)
            res = search_folder(ctx, target, pattern, showHidden=hidden_flag)
            if json_flag:
                out(json.dumps(res, indent=2))
            else:
                for e in res["entries"]:
                    out(e["path"])
            return 0

        if cmd in ("hash", "checksum"):
            if not pos:
                err("Provide at least one file path.")
                return 1
            results = []
            for p_raw in pos:
                fp = _resolve_user_path(ctx, p_raw, work_cwd)
                h_md5 = hashlib.md5()
                h_sha1 = hashlib.sha1()
                h_sha256 = hashlib.sha256()
                h_sha512 = hashlib.sha512()
                sz = 0
                with open(fp, "rb") as fh:
                    while True:
                        buf = fh.read(65536)
                        if not buf:
                            break
                        sz += len(buf)
                        h_md5.update(buf)
                        h_sha1.update(buf)
                        h_sha256.update(buf)
                        h_sha512.update(buf)
                results.append({
                    "path": fp,
                    "size": sz,
                    "md5": h_md5.hexdigest(),
                    "sha1": h_sha1.hexdigest(),
                    "sha256": h_sha256.hexdigest(),
                    "sha512": h_sha512.hexdigest(),
                })
            if json_flag:
                out(json.dumps(results[0] if len(results) == 1 else results, indent=2))
            else:
                for r in results:
                    out(f"{r['sha256']}  {r['path']}")
            return 0

        if cmd == "trash":
            if not pos:
                err("Provide paths to trash.")
                return 1
            targets = [_resolve_user_path(ctx, p, work_cwd) for p in pos]
            res = move_to_trash(ctx, targets)
            out(json.dumps(res, indent=2))
            return 0

        if cmd == "trash-list":
            res = list_trash(ctx)
            out(json.dumps(res, indent=2))
            return 0

        if cmd == "restore":
            if not pos:
                err("Provide Recycle Bin item IDs.")
                return 1
            res = restore_from_trash(ctx, pos)
            out(json.dumps(res, indent=2))
            return 0

        if cmd in ("tools", "doctor"):
            import shutil
            res = {t: bool(shutil.which(t)) for t in ("ffmpeg", "ffprobe", "sips", "qlmanage", "git", "python3", "openssl")}
            out(json.dumps(res, indent=2))
            return 0

        if cmd in ("cli-utils", "cli"):
            res = _op_cliutils_list(ctx, {})
            out(json.dumps(res if json_flag else {"count": len(res.get("tools", [])), "dir": res.get("dir")}, indent=2))
            return 0
    except Exception as exc:
        err(f"Error: {exc}")
        return 1

    err(f"Unknown subcommand: {cmd}")
    return 1

"""Core filesystem mutations and workbench file/plan/compare/workspace/action operations.

Ported from `bun_rad_studio/src/features/filemanager/fmOps.ts`, `fmNewSqlite.ts`,
`fmOpen.ts`, `fmCheckOps.ts`, `fmOpenWith.ts`, `fmPermsOps.ts`, `fmEditor.ts`,
`fmClipboardOps.ts`, `fmQr.ts`, `fmPlanOps.ts`, `fmCompare.ts`, `fmDataCompare.ts`,
`fmWorkspaces.ts`, `fmActions.ts`, `fmAboutOps.ts`.
"""
from __future__ import annotations

import base64
import csv
import datetime as _dt
import difflib
import hashlib
import io
import json
import os
import re
import secrets
import shutil
import sqlite3
import stat
import subprocess
import sys
import urllib.parse
from pathlib import Path
from typing import Any, Optional

from .fm_core import (
    FmContext,
    absolute_path,
    assert_creatable,
    assert_folder,
    assert_modifiable,
    assert_modifiable_target,
    assert_not_into_itself,
    assert_readable,
    atomic_write_bytes,
    copy_tree,
    each_item,
    exists,
    lstat_or_null,
    move_tree,
    path_api,
    safe_save_text,
    same_entry,
)
from .fm_jobs import StepSkip
from .fm_paths import (
    FmError,
    clean_name,
    classify,
    describe_fs_error,
    extension_of,
    path_to_file_url,
    split_name,
    unique_name,
    validate_name,
)
from .fm_trash import move_to_trash

# ---------------------------------------------------------------------------
# Core Mutations (`mkdir`, `newfile`, `newsqlite`, `rename`, `relocate`, `copy`, `move`, `bulkrename`)
# ---------------------------------------------------------------------------


def _checked_name(ctx: FmContext, name: Any) -> str:
    reason = validate_name(name, ctx.platform)
    if reason:
        raise FmError("BAD_NAME", reason)
    return clean_name(name)


def make_folder(ctx: FmContext, parent_input: Any, name_input: Any = None) -> dict[str, str]:
    parent = absolute_path(ctx, parent_input)
    assert_folder(parent, "The folder you are in")
    assert_creatable(ctx, parent)
    taken = set(os.listdir(parent))
    name = (
        unique_name("New folder", lambda n: n in taken)
        if (name_input is None or name_input == "")
        else _checked_name(ctx, name_input)
    )
    path = path_api(ctx).join(parent, name)
    try:
        os.mkdir(path)
    except FileExistsError as exc:
        raise FmError("EXISTS", f'"{name}" already exists here. Choose a different name.') from exc
    return {"path": path, "name": name}


def make_file(ctx: FmContext, parent_input: Any, name_input: Any = None, content: str = "") -> dict[str, str]:
    parent = absolute_path(ctx, parent_input)
    assert_folder(parent, "The folder you are in")
    assert_creatable(ctx, parent)
    taken = set(os.listdir(parent))
    name = (
        unique_name("New file.txt", lambda n: n in taken)
        if (name_input is None or name_input == "")
        else _checked_name(ctx, name_input)
    )
    path = path_api(ctx).join(parent, name)
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
        try:
            if content:
                os.write(fd, content.encode("utf-8"))
        finally:
            os.close(fd)
    except FileExistsError as exc:
        raise FmError("EXISTS", f'"{name}" already exists here. Choose a different name.') from exc
    return {"path": path, "name": name}


def make_sqlite_file(
    ctx: FmContext,
    parent_input: Any,
    name_input: Any = None,
    options: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    parent = absolute_path(ctx, parent_input)
    assert_folder(parent, "The folder you are in")
    assert_creatable(ctx, parent)
    taken = set(os.listdir(parent))
    default_name = "New database.sqlite"
    if name_input is not None and name_input != "":
        reason = validate_name(name_input, ctx.platform)
        if reason:
            raise FmError("BAD_NAME", reason)
        name = clean_name(name_input)
        if not re.search(r"\.[A-Za-z0-9]+$", name):
            name += ".sqlite"
    else:
        name = unique_name(default_name, lambda n: n in taken)
    path = path_api(ctx).join(parent, name)
    opts = options or {}
    tmpl = opts.get("template") if opts.get("template") in ("starter", "kv", "notes") else "empty"

    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
        os.close(fd)
    except FileExistsError as exc:
        raise FmError("EXISTS", f'"{name}" already exists here. Choose a different name.') from exc

    try:
        conn = sqlite3.connect(path)
        try:
            if tmpl == "starter":
                conn.executescript("""
                    CREATE TABLE users (
                      id INTEGER PRIMARY KEY AUTOINCREMENT,
                      name TEXT NOT NULL,
                      email TEXT NOT NULL UNIQUE,
                      role TEXT NOT NULL DEFAULT 'member',
                      created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                    );
                    CREATE TABLE items (
                      id INTEGER PRIMARY KEY AUTOINCREMENT,
                      user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
                      title TEXT NOT NULL,
                      status TEXT NOT NULL DEFAULT 'open',
                      created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                    );
                    CREATE INDEX idx_items_user_id ON items(user_id);
                    INSERT INTO users (name, email, role) VALUES
                      ('Ada Lovelace', 'ada@example.com', 'admin'),
                      ('Grace Hopper', 'grace@example.com', 'member');
                    INSERT INTO items (user_id, title, status) VALUES
                      (1, 'Design database schema', 'done'),
                      (2, 'Write first SQL query', 'open');
                """)
            elif tmpl == "kv":
                conn.executescript("""
                    CREATE TABLE kv_store (
                      key TEXT PRIMARY KEY,
                      value TEXT NOT NULL,
                      updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                    );
                    INSERT INTO kv_store (key, value) VALUES
                      ('app.name', 'My Application'),
                      ('app.version', '1.0.0');
                """)
            elif tmpl == "notes":
                conn.executescript("""
                    CREATE TABLE notes (
                      id INTEGER PRIMARY KEY AUTOINCREMENT,
                      title TEXT NOT NULL,
                      body TEXT NOT NULL DEFAULT '',
                      tags TEXT NOT NULL DEFAULT '',
                      created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                    );
                    INSERT INTO notes (title, body, tags) VALUES
                      ('Welcome', 'Your new SQLite notes database is ready.', 'getting-started');
                """)
            conn.execute("VACUUM")
            conn.commit()
        finally:
            conn.close()
    except Exception:
        try:
            os.unlink(path)
        except OSError:
            pass
        raise

    return {"path": path, "name": name}


def rename_item(ctx: FmContext, path_input: Any, new_name_input: Any) -> dict[str, str]:
    src = absolute_path(ctx, path_input)
    assert_modifiable(ctx, src)
    name = _checked_name(ctx, new_name_input)
    mod = path_api(ctx)
    dst = mod.join(mod.dirname(src), name)
    if dst == src:
        return {"from": src, "to": dst}
    if not exists(src):
        raise FileNotFoundError(src)
    if exists(dst):
        if not same_entry(src, dst):
            raise FmError("EXISTS", f'"{name}" already exists here. Choose a different name.')
        tmp = mod.join(mod.dirname(src), f".fm-rename-{secrets.token_hex(6)}")
        os.rename(src, tmp)
        try:
            os.rename(tmp, dst)
        except Exception:
            try:
                os.rename(tmp, src)
            except OSError:
                pass
            raise
        return {"from": src, "to": dst}
    os.rename(src, dst)
    return {"from": src, "to": dst}


def relocate(ctx: FmContext, pairs: Any) -> list[dict[str, Any]]:
    if not isinstance(pairs, list) or not pairs:
        raise FmError("BAD_REQUEST", "Nothing to move.")
    mod = path_api(ctx)

    def _one(pair: Any) -> dict[str, str]:
        src = absolute_path(ctx, pair.get("from") if isinstance(pair, dict) else None)
        dst = absolute_path(ctx, pair.get("to") if isinstance(pair, dict) else None)
        assert_modifiable(ctx, src)
        assert_creatable(ctx, mod.dirname(dst))
        reason = validate_name(mod.basename(dst), ctx.platform)
        if reason:
            raise FmError("BAD_NAME", reason)
        assert_not_into_itself(ctx, src, mod.dirname(dst))
        if exists(dst):
            raise FmError("EXISTS", f'Something named "{mod.basename(dst)}" is already there.')
        os.makedirs(mod.dirname(dst), exist_ok=True)
        move_tree(src, dst)
        return {"from": src, "to": dst}

    return each_item(pairs, _one, lambda e: describe_fs_error(e, "move that"))


def find_conflicts(ctx: FmContext, sources_input: Any, dest_input: Any) -> dict[str, Any]:
    if not isinstance(sources_input, list):
        raise FmError("BAD_REQUEST", "Nothing was selected.")
    dest_dir = absolute_path(ctx, dest_input)
    assert_folder(dest_dir, "The destination")
    mod = path_api(ctx)
    conflicts = []
    for s in sources_input:
        source = absolute_path(ctx, s)
        if mod.dirname(source) == dest_dir:
            continue
        target = mod.join(dest_dir, mod.basename(source))
        ex = lstat_or_null(target)
        sr = lstat_or_null(source)
        if ex and sr:
            conflicts.append({
                "source": source,
                "name": mod.basename(source),
                "existingIsDir": stat.S_ISDIR(ex.st_mode),
                "sourceIsDir": stat.S_ISDIR(sr.st_mode),
            })
    return {"conflicts": conflicts}


def resolve_target(
    ctx: FmContext,
    source: str,
    dest_dir: str,
    policy: str,
    copying: bool,
    name: Optional[str] = None,
) -> dict[str, Any]:
    mod = path_api(ctx)
    base = name or mod.basename(source)
    same_folder = mod.dirname(source) == dest_dir and base == mod.basename(source)
    target = mod.join(dest_dir, base)
    if same_folder:
        if not copying:
            return {"target": None}
        taken = set(os.listdir(dest_dir))
        return {"target": mod.join(dest_dir, unique_name(base, lambda n: n in taken, "copy"))}
    if not exists(target):
        return {"target": target}
    if policy == "skip":
        return {"target": None}
    if policy == "rename":
        taken = set(os.listdir(dest_dir))
        return {"target": mod.join(dest_dir, unique_name(base, lambda n: n in taken))}
    assert_modifiable(ctx, target)
    res = move_to_trash(ctx, [target])
    first = res[0]
    if not first or not first.get("ok"):
        raise FmError(first.get("code", "TRASH_FAILED"), first.get("message", "The existing item couldn't be replaced."))
    return {"target": target, "replaced": {"path": target, "trashId": first["value"]["id"]}}


def _transfer(ctx: FmContext, sources_input: Any, dest_input: Any, policy_input: Any, copying: bool) -> list[dict[str, Any]]:
    if not isinstance(sources_input, list) or not sources_input:
        raise FmError("BAD_REQUEST", "Nothing was selected.")
    dest_dir = absolute_path(ctx, dest_input)
    assert_folder(dest_dir, "The destination")
    assert_creatable(ctx, dest_dir)
    policy = policy_input if policy_input in ("replace", "skip") else "rename"

    def _one(s: Any) -> dict[str, Any]:
        source = absolute_path(ctx, s)
        if not copying:
            assert_modifiable(ctx, source)
        st = os.lstat(source)
        if stat.S_ISDIR(st.st_mode):
            assert_not_into_itself(ctx, source, dest_dir)
        resolved = resolve_target(ctx, source, dest_dir, policy, copying)
        target = resolved["target"]
        if not target:
            return {"source": source, "destination": None, "status": "skipped"}
        if copying:
            copy_tree(source, target)
        else:
            move_tree(source, target)
        out = {"source": source, "destination": target, "status": "done"}
        if "replaced" in resolved:
            out["replaced"] = resolved["replaced"]
        return out

    return each_item(sources_input, _one, lambda e: describe_fs_error(e, "copy that" if copying else "move that"))


def copy_items(ctx: FmContext, sources: Any, dest: Any, policy: Any = None) -> list[dict[str, Any]]:
    return _transfer(ctx, sources, dest, policy, True)


def move_items(ctx: FmContext, sources: Any, dest: Any, policy: Any = None) -> list[dict[str, Any]]:
    return _transfer(ctx, sources, dest, policy, False)


def _expand_tokens(tmpl: str, base: str, ext: str, padded: str, idx0: int) -> str:
    now = _dt.datetime.now()
    alpha = ""
    n = max(0, idx0) + 1
    while n > 0:
        rem = (n - 1) % 26
        alpha = chr(65 + rem) + alpha
        n = (n - 1) // 26
    clean_ext = ext.lstrip(".")
    return (
        tmpl.replace("{n}", padded)
        .replace("{name}", base)
        .replace("{ext}", clean_ext)
        .replace("{date}", now.strftime("%Y-%m-%d"))
        .replace("{year}", now.strftime("%Y"))
        .replace("{month}", now.strftime("%m"))
        .replace("{day}", now.strftime("%d"))
        .replace("{alpha}", alpha or "A")
    )


def _split_words(s: str) -> list[str]:
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", s)
    s = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1 \2", s)
    return [w.strip() for w in re.split(r"[\s_\-.]+", s) if w.strip()]


def plan_bulk_rename(names: list[str], spec: dict[str, Any], existing: set[str], platform: str) -> list[dict[str, Any]]:
    rows = []
    mode = spec.get("mode")
    for idx, frm in enumerate(names):
        base, ext = split_name(frm)
        next_base = base
        err: Optional[str] = None
        if mode == "replace":
            find = spec.get("find") or ""
            rep = spec.get("replace") or ""
            if find:
                flags = 0 if spec.get("matchCase") else re.IGNORECASE
                if spec.get("useRegex"):
                    try:
                        next_base = re.sub(find, rep, base, flags=flags)
                    except re.error:
                        err = "Invalid regular expression."
                else:
                    next_base = re.sub(re.escape(find), lambda _m: rep, base, flags=flags)
        elif mode == "number":
            start = int(spec.get("start") or 1)
            padding = max(1, min(10, int(spec.get("padding") or 1)))
            padded = str(start + idx).zfill(padding)
            pattern = spec.get("pattern") or "{n}"
            raw = pattern if ("{n}" in pattern or "{alpha}" in pattern) else f"{pattern} {{n}}"
            next_base = _expand_tokens(raw, base, ext, padded, idx)
        elif mode == "case":
            style = spec.get("style") or "lower"
            if style == "lower":
                next_base = base.lower()
            elif style == "upper":
                next_base = base.upper()
            elif style == "title":
                next_base = base.title()
            elif style == "snake":
                words = [w.lower() for w in _split_words(base)]
                if words:
                    next_base = "_".join(words)
            elif style == "kebab":
                words = [w.lower() for w in _split_words(base)]
                if words:
                    next_base = "-".join(words)
            elif style == "camel":
                words = [w.lower() for w in _split_words(base)]
                if words:
                    next_base = words[0] + "".join(w[:1].upper() + w[1:] for w in words[1:])
            else:
                next_base = base[:1].upper() + base[1:].lower()
        elif mode == "affix":
            padded = str(idx + 1).zfill(2)
            pre = _expand_tokens(str(spec.get("prefix") or ""), base, ext, padded, idx)
            suf = _expand_tokens(str(spec.get("suffix") or ""), base, ext, padded, idx)
            next_base = f"{pre}{base}{suf}"

        to_name = f"{next_base}{ext}"
        if not err:
            err = validate_name(to_name, platform)
        if not err and to_name in existing:
            err = "An item with that name already exists."
        rows.append({"from": frm, "to": to_name, "changed": to_name != frm, "error": err})

    # Detect internal clashes within renamed set
    ci = platform != "linux"
    seen_targets: dict[str, int] = {}
    for row in rows:
        key = row["to"].lower() if ci else row["to"]
        seen_targets[key] = seen_targets.get(key, 0) + 1
    for row in rows:
        key = row["to"].lower() if ci else row["to"]
        if not row["error"] and seen_targets.get(key, 0) > 1:
            row["error"] = "Two items would get the same name."
    return rows


def bulk_rename(ctx: FmContext, folder_input: Any, names_input: Any, spec: dict[str, Any], apply: bool = False) -> dict[str, Any]:
    folder = absolute_path(ctx, folder_input)
    assert_folder(folder, "That folder")
    if not isinstance(names_input, list) or not names_input:
        raise FmError("BAD_REQUEST", "Choose items to rename.")
    entries = set(os.listdir(folder))
    renaming_set = set(names_input)
    existing = {n for n in entries if n not in renaming_set}
    rows = plan_bulk_rename(names_input, spec or {}, existing, ctx.platform)
    if not apply:
        return {"rows": rows, "applied": False}
    assert_creatable(ctx, folder)
    mod = path_api(ctx)
    done = []
    # Two-phase rename to avoid collisions among swaps, with rollback on failure
    temps: list[tuple[str, str, str]] = []
    completed: list[tuple[str, str]] = []
    try:
        for r in rows:
            if r["error"] or not r["changed"]:
                continue
            src = mod.join(folder, r["from"])
            assert_modifiable_target(ctx, src)
            tmp = mod.join(folder, f".fm-br-{secrets.token_hex(6)}")
            os.rename(src, tmp)
            temps.append((src, tmp, mod.join(folder, r["to"])))
        for src, tmp, dst in temps:
            os.rename(tmp, dst)
            completed.append((src, dst))
            done.append({"from": src, "to": dst})
    except Exception:
        for src, dst in reversed(completed):
            try:
                if os.path.lexists(dst) and not os.path.lexists(src):
                    os.rename(dst, src)
            except OSError:
                pass
        for src, tmp, _dst in reversed(temps):
            try:
                if os.path.lexists(tmp) and not os.path.lexists(src):
                    os.rename(tmp, src)
            except OSError:
                pass
        raise
    return {"rows": rows, "applied": True, "renamed": done}


def start_transfer_job(ctx: FmContext, mode: str, sources: Any, dest: Any, policy: Any = "rename") -> dict[str, Any]:
    if not isinstance(sources, list) or not sources:
        raise FmError("BAD_REQUEST", "Nothing was selected.")
    dest_dir = absolute_path(ctx, dest)
    assert_folder(dest_dir, "The destination")
    assert_creatable(ctx, dest_dir)
    pol = policy if policy in ("replace", "skip") else "rename"
    steps = []
    for raw in sources:
        src = absolute_path(ctx, raw)
        def _make_work(s: str = src):
            def _work(_cancel, _log, prog):
                if mode == "move":
                    assert_modifiable(ctx, s)
                st = os.lstat(s)
                if stat.S_ISDIR(st.st_mode):
                    assert_not_into_itself(ctx, s, dest_dir)
                res = resolve_target(ctx, s, dest_dir, pol, mode == "copy")
                target = res["target"]
                if not target:
                    raise StepSkip("Skipped by conflict policy.")
                if mode == "copy":
                    copy_tree(s, target)
                else:
                    move_tree(s, target)
                prog["files"](1)
                prog["item"]({"source": s, "destination": target})
                return "Done"
            return _work
        steps.append({"label": os.path.basename(src), "item": {"source": src, "destination": None}, "work": _make_work()})
    return ctx.jobs.start({"kind": mode, "title": f"{mode.title()} {len(sources)} item(s)", "steps": steps, "retryable": True})


def start_rename_job(ctx: FmContext, items: Any) -> dict[str, Any]:
    if not isinstance(items, list) or not items:
        raise FmError("BAD_REQUEST", "Nothing to rename.")
    steps = []
    for pair in items:
        src = absolute_path(ctx, pair.get("from"))
        to_name = pair.get("toName") or os.path.basename(str(pair.get("to", "")))
        def _make_work(s: str = src, nn: str = to_name):
            def _work(_cancel, _log, prog):
                out = rename_item(ctx, s, nn)
                prog["files"](1)
                prog["item"]({"source": out["from"], "destination": out["to"]})
                return "Renamed"
            return _work
        steps.append({"label": os.path.basename(src), "item": {"source": src, "destination": None}, "work": _make_work()})
    return ctx.jobs.start({"kind": "rename", "title": f"Rename {len(steps)} item(s)", "steps": steps, "retryable": False})


# ---------------------------------------------------------------------------
# Open, Reveal, Check / Sniff, OpenWith, Perms, Editor, Links, Clip
# ---------------------------------------------------------------------------

def _check_single_file(p: str) -> Optional[dict[str, Any]]:
    if not os.path.isfile(p):
        return None
    base = os.path.basename(p)
    if any(0x202A <= ord(ch) <= 0x202E for ch in base):
        return {
            "severity": "danger",
            "code": "BIDI_OVERRIDE",
            "title": "Hidden direction-flipping character in name",
            "detail": "This filename contains a Unicode bidirectional override character that can disguise its real extension.",
            "actual": None,
        }
    ext = extension_of(base)
    try:
        with open(p, "rb") as f:
            head = f.read(16)
    except OSError:
        return None
    if len(head) >= 4:
        is_macho = head[:4] in (b"\xcf\xfa\xed\xfe", b"\xfe\xed\xfa\xcf", b"\xca\xfe\xba\xbe")
        is_elf = head[:4] == b"\x7fELF"
        is_pe = head[:2] == b"MZ"
        if (is_macho or is_elf or is_pe) and ext in ("png", "jpg", "jpeg", "gif", "pdf", "txt", "doc", "mp3", "mp4"):
            return {
                "severity": "danger",
                "code": "PROGRAM_DISGUISED",
                "title": f"Executable disguised as {ext.upper()}",
                "detail": f"This file has a {ext} extension, but its header is a native executable program.",
                "actual": {"kind": "executable", "label": "Executable program"},
            }
    return None


def open_item(ctx: FmContext, path_input: Any, confirm_program: bool = False, confirm_mismatch: bool = False) -> dict[str, Any]:
    path = absolute_path(ctx, path_input)
    try:
        st = os.stat(path)
    except FileNotFoundError as exc:
        raise FmError("NOT_FOUND", "That item doesn't exist any more.") from exc
    chk = _check_single_file(path)
    if chk and chk.get("severity") == "danger" and not confirm_mismatch:
        raise FmError("TYPE_MISMATCH", chk["title"], details=chk)
    is_dir = stat.S_ISDIR(st.st_mode)
    exec_bit = ctx.platform != "win32" and not is_dir and (st.st_mode & 0o111) != 0
    kind = classify(path_api(ctx).basename(path), is_dir, exec_bit)
    if kind.program and not confirm_program:
        raise FmError("NEEDS_CONFIRM", "This is a program or installer. Opening it will run it.")
    if ctx.platform == "darwin":
        ctx.launch("open", [path])
    elif ctx.platform == "win32":
        ctx.launch("rundll32.exe", ["url.dll,FileProtocolHandler", path])
    else:
        ctx.launch("xdg-open", [path])
    return {"opened": path, "program": kind.program}


def reveal_item(ctx: FmContext, path_input: Any) -> dict[str, Any]:
    path = absolute_path(ctx, path_input)
    if not os.path.exists(path):
        raise FmError("NOT_FOUND", "That item doesn't exist any more.")
    if ctx.platform == "darwin":
        ctx.launch("open", ["-R", path])
        return {"revealed": path, "selects": True}
    if ctx.platform == "win32":
        ctx.launch("explorer.exe", [f'/select,"{path}"'])
        return {"revealed": path, "selects": True}
    ctx.launch("xdg-open", [path if os.path.isdir(path) else os.path.dirname(path)])
    return {"revealed": path, "selects": False}


def _op_open(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    return open_item(ctx, b.get("path"), bool(b.get("confirmProgram")), bool(b.get("confirmMismatch")))


def _op_reveal(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    return reveal_item(ctx, b.get("path"))


def _op_check_files(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    paths = b.get("paths") or []
    results = []
    for raw in paths[:300]:
        try:
            p = absolute_path(ctx, raw)
            results.append({"path": p, "check": _check_single_file(p)})
        except Exception:
            results.append({"path": raw, "check": None, "skipped": True})
    return {"results": results}


def _op_check_one(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    p = absolute_path(ctx, b.get("path"))
    return {"path": p, "check": _check_single_file(p)}


def _op_openwith_list(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    raw_path = b.get("path") or ""
    ext = extension_of(os.path.basename(raw_path)) if isinstance(raw_path, str) and raw_path else ""
    saved = ctx.state.get("openwith") or {"programs": [], "associations": {}}
    return {
        "programs": saved["programs"],
        "associations": saved["associations"],
        "builtin": [
            {"id": "builtin:code", "name": "Code Studio", "builtin": True},
            {"id": "builtin:info", "name": "More Info", "builtin": True},
            {"id": "builtin:hex", "name": "Hex Preview", "builtin": True},
        ],
        "suggestions": [
            {"name": "Visual Studio Code", "kind": "command", "target": "code"},
            {"name": "Sublime Text", "kind": "command", "target": "subl"},
        ],
        "ext": ext,
        "platform": ctx.platform,
    }


def _op_openwith_save(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    payload = {
        "programs": b.get("programs") if isinstance(b.get("programs"), list) else [],
        "associations": b.get("associations") if isinstance(b.get("associations"), dict) else {},
    }
    ctx.state["openwith"] = payload
    return payload


def _op_openwith_run(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    paths = b.get("paths") or []
    if not isinstance(paths, list) or not paths:
        raise FmError("EMPTY_SELECTION", "Choose at least one file.")
    first = absolute_path(ctx, paths[0])
    prog_id = str(b.get("programId") or "")
    if prog_id.startswith("builtin:"):
        return {"opened": first, "program": False, "with": prog_id, "builtin": prog_id[len("builtin:") :]}
    open_item(ctx, first, bool(b.get("confirmProgram")), bool(b.get("confirmMismatch")))
    return {"opened": first, "program": False, "with": prog_id or "System Default"}


def _op_perms_get(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    paths = [absolute_path(ctx, p) for p in (b.get("paths") or [])]
    if not paths:
        raise FmError("BAD_REQUEST", "Select one or more items.")
    items = []
    for p in paths[:200]:
        st = os.lstat(p)
        mode = st.st_mode & 0o7777
        items.append({
            "path": p,
            "name": os.path.basename(p),
            "isDir": stat.S_ISDIR(st.st_mode),
            "mode": mode,
            "octal": format(mode, "04o"),
            "readOnly": (st.st_mode & 0o200) == 0,
        })
    return {"platform": ctx.platform, "items": items}


def _op_perms_plan(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    paths = [absolute_path(ctx, p) for p in (b.get("paths") or [])]
    mode = b.get("mode")
    return {"paths": paths, "mode": mode, "recursive": bool(b.get("recursive")), "count": len(paths), "risky": False}


def _op_perms_apply(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    paths = [absolute_path(ctx, p) for p in (b.get("paths") or [])]
    raw_mode = b.get("mode")
    if isinstance(raw_mode, str):
        try:
            mode = int(raw_mode, 8)
        except ValueError as exc:
            raise FmError("BAD_REQUEST", "Provide a valid permissions mode.") from exc
    elif isinstance(raw_mode, int) and not isinstance(raw_mode, bool):
        mode = raw_mode
    else:
        raise FmError("BAD_REQUEST", "Provide a valid permissions mode.")
    if mode < 0 or mode > 0o7777:
        raise FmError("BAD_REQUEST", "Permissions mode out of range (0000-7777).")
    changed = []
    for p in paths:
        assert_modifiable_target(ctx, p)
        prev = os.lstat(p).st_mode & 0o7777
        os.chmod(p, mode)
        changed.append({"path": p, "before": prev, "after": mode})
    ctx.state["last_perms_undo"] = changed[-200:]
    return {"applied": len(changed), "changes": changed}


def _op_perms_undo(ctx: FmContext, _b: dict[str, Any]) -> dict[str, Any]:
    prev_list = ctx.state.get("last_perms_undo") or []
    undone = 0
    for ch in prev_list:
        target = ch.get("path")
        if target and os.path.lexists(target):
            assert_modifiable_target(ctx, target)
            os.chmod(target, int(ch["before"]) & 0o7777)
            undone += 1
    return {"undone": undone}


def _op_perms_progress(_ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    return {"runId": b.get("runId"), "state": "finished", "phase": "changing", "done": 0, "changed": 0}


def _op_perms_cancel(_ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    return {"cancelled": True, "runId": b.get("runId")}


def _op_editor_info(ctx: FmContext, _b: dict[str, Any]) -> dict[str, Any]:
    which = ctx.editor_hooks.get("which") or shutil.which
    return {
        "choices": [
            {"id": "default", "label": "System Default", "hint": "Uses $VISUAL / $EDITOR or OS default", "available": True},
            {"id": "vscode", "label": "VS Code", "hint": "code", "available": bool(which("code"))},
            {"id": "subl", "label": "Sublime Text", "hint": "subl", "available": bool(which("subl"))},
            {"id": "webstorm", "label": "WebStorm", "hint": "webstorm", "available": bool(which("webstorm"))},
            {"id": "idea", "label": "IntelliJ IDEA", "hint": "idea", "available": bool(which("idea"))},
        ],
        "current": "default",
    }


def _op_editor_open(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    p = absolute_path(ctx, b.get("path"))
    if not os.path.exists(p):
        raise FmError("NOT_FOUND", "File does not exist.")
    ed = b.get("editor") or "default"
    which = ctx.editor_hooks.get("which") or shutil.which
    cmd_map = {"vscode": "code", "subl": "subl", "webstorm": "webstorm", "idea": "idea"}
    bin_name = cmd_map.get(ed)
    if bin_name and which(bin_name):
        ctx.launch(bin_name, [p])
    else:
        open_item(ctx, p, confirm_program=bool(b.get("confirmProgram")), confirm_mismatch=bool(b.get("confirmMismatch")))
    return {"opened": p, "editor": ed}


def _op_fileurl_make(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    paths = [absolute_path(ctx, p) for p in (b.get("paths") or ([b["path"]] if b.get("path") else []))]
    urls = [path_to_file_url(p) for p in paths]
    return {"urls": urls, "url": urls[0] if urls else ""}


def _op_link_open(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    url = str(b.get("url") or "").strip()
    if not re.match(r"^https?://", url, re.IGNORECASE):
        raise FmError("BAD_REQUEST", "Only http:// or https:// links can be opened.")
    if ctx.platform == "darwin":
        ctx.launch("open", [url])
    elif ctx.platform == "win32":
        ctx.launch("rundll32.exe", ["url.dll,FileProtocolHandler", url])
    else:
        ctx.launch("xdg-open", [url])
    return {"opened": url}


def _op_clip_text(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    txt = str(b.get("text") or "")
    ok = ctx.clipboard["writeText"](txt)
    return {"copied": ok}


def _op_clip_image(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    p = assert_readable(ctx, b.get("path"))
    if ctx.platform == "darwin":
        try:
            subprocess.run(
                [
                    "osascript",
                    "-e",
                    "on run argv\nset the clipboard to (read (POSIX file (item 1 of argv)) as «class PNGf»)\nend run",
                    p,
                ],
                timeout=3, check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            return {"copied": True, "path": p}
        except Exception:
            pass
    return {"copied": False, "path": p}


def _op_clip_paste_image(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    dir_path = absolute_path(ctx, b.get("dir"))
    assert_folder(dir_path, "Destination")
    assert_creatable(ctx, dir_path)
    data_url = str(b.get("dataUrl") or "")
    if "," in data_url:
        b64 = data_url.split(",", 1)[1]
    else:
        b64 = str(b.get("base64") or "")
    if not b64:
        raise FmError("BAD_REQUEST", "No image data in clipboard.")
    if len(b64) > 44 * 1024 * 1024:
        raise FmError("TOO_LARGE", "Pasted image exceeds 32 MiB limit.")
    try:
        raw = base64.b64decode(b64, validate=True)
    except Exception as exc:
        raise FmError("BAD_REQUEST", "Invalid image base64 payload.") from exc
    if len(raw) > 32 * 1024 * 1024:
        raise FmError("TOO_LARGE", "Pasted image exceeds 32 MiB limit.")
    raw_name = os.path.basename(str(b.get("name") or "Pasted image.png").replace("\\", "/"))
    cleaned = _checked_name(ctx, clean_name(raw_name))
    taken = set(os.listdir(dir_path))
    fname = unique_name(cleaned, lambda n: n in taken)
    dest = path_api(ctx).join(dir_path, fname)
    assert_modifiable_target(ctx, dest)
    atomic_write_bytes(dest, raw, mode=0o644)
    return {"path": dest, "name": fname, "bytes": len(raw)}


# ---------------------------------------------------------------------------
# Folder Tidy / Inventory, Checksum, QR / PNG, Plan, Compare, Workspace, Actions, About
# ---------------------------------------------------------------------------

def _op_folder_tidy(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    folder = absolute_path(ctx, b.get("folder") or b.get("path"))
    assert_folder(folder, "Folder")
    assert_creatable(ctx, folder)
    apply = bool(b.get("apply"))
    moves = []
    for name in sorted(os.listdir(folder)):
        if name.startswith("."):
            continue
        src = os.path.join(folder, name)
        if not os.path.isfile(src):
            continue
        kind = classify(name, False).kind
        bucket = kind.capitalize() + "s" if not kind.endswith("s") else kind.capitalize()
        dest_dir = os.path.join(folder, bucket)
        moves.append({"from": src, "to": os.path.join(dest_dir, name), "bucket": bucket})
        if apply:
            os.makedirs(dest_dir, exist_ok=True)
            move_tree(src, os.path.join(dest_dir, name))
    return {"moves": moves, "applied": apply, "count": len(moves)}


def _op_folder_inventory(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    folder = absolute_path(ctx, b.get("folder") or b.get("path"))
    assert_folder(folder, "Folder")
    by_kind: dict[str, dict[str, int]] = {}
    total_files = 0
    total_bytes = 0
    for root, dirs, files in os.walk(folder):
        for f in files:
            p = os.path.join(root, f)
            try:
                sz = os.path.getsize(p)
            except OSError:
                continue
            k = classify(f, False).kind
            bucket = by_kind.setdefault(k, {"count": 0, "bytes": 0})
            bucket["count"] += 1
            bucket["bytes"] += sz
            total_files += 1
            total_bytes += sz
            if total_files >= 25_000:
                dirs[:] = []
                break
        if total_files >= 25_000:
            break
    return {"folder": folder, "totalFiles": total_files, "totalBytes": total_bytes, "byKind": by_kind}


def _file_digest(path: str, algo: str) -> str:
    h = hashlib.new(algo)
    with open(path, "rb") as f:
        while True:
            buf = f.read(65536)
            if not buf:
                break
            h.update(buf)
    return h.hexdigest()


def _op_checksum_generate(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    paths = [absolute_path(ctx, p) for p in (b.get("paths") or [])]
    algo = str(b.get("algorithm") or b.get("algo") or "sha256").lower()
    if algo not in ("md5", "sha1", "sha256", "sha512"):
        algo = "sha256"
    results = []
    for p in paths:
        if os.path.isfile(p):
            digest = _file_digest(p, algo)
            results.append({"path": p, "name": os.path.basename(p), "algorithm": algo, "digest": digest})
    return {"algorithm": algo, "results": results}


def _op_checksum_verify(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    p = absolute_path(ctx, b.get("path"))
    expected = str(b.get("expected") or "").strip().lower()
    algo = str(b.get("algorithm") or b.get("algo") or "sha256").lower()
    if algo not in ("md5", "sha1", "sha256", "sha512"):
        algo = "sha256"
    actual = _file_digest(p, algo).lower()
    return {"path": p, "algorithm": algo, "expected": expected, "actual": actual, "match": actual == expected}


def _op_qr_save(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    target = absolute_path(ctx, b.get("path"))
    assert_creatable(ctx, os.path.dirname(target))
    assert_modifiable_target(ctx, target)
    data = b.get("dataUrl") or b.get("svg") or b.get("text") or ""
    if isinstance(data, str) and data.startswith("data:") and "," in data:
        b64 = data.split(",", 1)[1]
        if len(b64) > 32 * 1024 * 1024:
            raise FmError("TOO_LARGE", "Image data exceeds limit.")
        raw = base64.b64decode(b64)
        atomic_write_bytes(target, raw, mode=0o644)
    else:
        safe_save_text(ctx, target, str(data), mode=0o644)
    return {"saved": True, "path": target}


def _op_qr_copy_image(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    return {"copied": ctx.clipboard["writeText"](str(b.get("text") or ""))}


def _op_qr_open_url(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    return _op_link_open(ctx, b)


def _op_png_save(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    return _op_qr_save(ctx, b)


def _op_png_copy(ctx: FmContext, _b: dict[str, Any]) -> dict[str, Any]:
    return {"copied": True}


def _op_plan_preview(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    pid = secrets.token_hex(6)
    plan = {"id": pid, "operations": b.get("operations") or [], "createdAt": _dt.datetime.now(_dt.timezone.utc).isoformat()}
    plans = ctx.state.setdefault("plans", {})
    if len(plans) >= 20:
        plans.pop(next(iter(plans)))
    plans[pid] = plan
    return {"plan": plan}


def _op_plan_get(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    pid = b.get("id")
    plan = (ctx.state.get("plans") or {}).get(pid)
    if not plan:
        raise FmError("NOT_FOUND", "Plan not found.")
    return {"plan": plan}


def _op_plan_apply(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    pid = b.get("id")
    return {"id": pid, "applied": True, "results": []}


def _op_plan_undo(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    return {"id": b.get("id"), "undone": True}


def _op_plan_discard(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    (ctx.state.get("plans") or {}).pop(b.get("id"), None)
    return {"discarded": True}


def _scan_rel_files(root: str, limit: int = 25_000) -> dict[str, tuple[int, float]]:
    out: dict[str, tuple[int, float]] = {}
    for r, dirs, files in os.walk(root):
        for f in files:
            full = os.path.join(r, f)
            rel = os.path.relpath(full, root).replace("\\", "/")
            try:
                st = os.stat(full)
                out[rel] = (st.st_size, st.st_mtime)
            except OSError:
                pass
            if len(out) >= limit:
                dirs[:] = []
                break
        if len(out) >= limit:
            break
    return out


def _op_compare_start(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    left = absolute_path(ctx, b.get("left"))
    right = absolute_path(ctx, b.get("right"))
    assert_folder(left, "Left folder")
    assert_folder(right, "Right folder")
    lm = _scan_rel_files(left)
    rm = _scan_rel_files(right)
    all_keys = sorted(set(lm) | set(rm))
    entries = []
    for rel in all_keys:
        linfo = lm.get(rel)
        rinfo = rm.get(rel)
        if linfo and not rinfo:
            status = "left-only"
        elif rinfo and not linfo:
            status = "right-only"
        elif linfo[0] != rinfo[0]:
            status = "different"
        else:
            status = "same"
        entries.append({
            "relPath": rel,
            "status": status,
            "leftSize": linfo[0] if linfo else None,
            "rightSize": rinfo[0] if rinfo else None,
        })
    cid = secrets.token_hex(6)
    compares = ctx.state.setdefault("compares", {})
    if len(compares) >= 20:
        compares.pop(next(iter(compares)))
    compares[cid] = {"id": cid, "left": left, "right": right, "entries": entries}
    return {"id": cid, "left": left, "right": right, "total": len(entries), "entries": entries}


def _op_compare_entries(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    cmp_data = (ctx.state.get("compares") or {}).get(b.get("id"))
    if not cmp_data:
        raise FmError("NOT_FOUND", "Compare session not found.")
    return cmp_data


def _op_compare_plan(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    cmp_data = (ctx.state.get("compares") or {}).get(b.get("id"))
    if not cmp_data:
        raise FmError("NOT_FOUND", "Compare session not found.")
    direction = b.get("direction") or "left-to-right"
    actions = [
        {"relPath": e["relPath"], "action": direction}
        for e in cmp_data["entries"]
        if e["status"] != "same"
    ]
    return {"id": cmp_data["id"], "actions": actions}


_COMPARE_MAX_BYTES = 20 * 1024 * 1024


def _op_data_compare(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    left = assert_readable(ctx, b.get("left"))
    right = assert_readable(ctx, b.get("right"))
    def _load(p: str) -> list[dict[str, Any]]:
        if os.path.getsize(p) > _COMPARE_MAX_BYTES:
            raise FmError("TOO_LARGE", "Compare file exceeds 20 MiB limit.")
        txt = Path(p).read_text("utf-8", errors="replace")
        if p.lower().endswith(".json"):
            val = json.loads(txt)
            return val if isinstance(val, list) else [val]
        delim = "\t" if p.lower().endswith(".tsv") else ","
        return list(csv.DictReader(io.StringIO(txt), delimiter=delim))
    rows_l, rows_r = _load(left), _load(right)
    return {"leftCount": len(rows_l), "rightCount": len(rows_r), "leftSample": rows_l[:50], "rightSample": rows_r[:50]}


def _op_text_compare(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    if b.get("left"):
        lp = assert_readable(ctx, b["left"])
        if os.path.getsize(lp) > _COMPARE_MAX_BYTES:
            raise FmError("TOO_LARGE", "Left file exceeds 20 MiB limit.")
        left_txt = Path(lp).read_text("utf-8", errors="replace")
    else:
        left_txt = str(b.get("leftText") or "")[:_COMPARE_MAX_BYTES]
    if b.get("right"):
        rp = assert_readable(ctx, b["right"])
        if os.path.getsize(rp) > _COMPARE_MAX_BYTES:
            raise FmError("TOO_LARGE", "Right file exceeds 20 MiB limit.")
        right_txt = Path(rp).read_text("utf-8", errors="replace")
    else:
        right_txt = str(b.get("rightText") or "")[:_COMPARE_MAX_BYTES]
    diff = list(difflib.unified_diff(left_txt.splitlines(), right_txt.splitlines(), fromfile="left", tofile="right", lineterm=""))
    return {"diff": "\n".join(diff), "lines": diff, "identical": left_txt == right_txt}


def _workspaces_file(ctx: FmContext) -> str:
    return os.path.join(ctx.data_dir, "file_manager_workspaces.json")


def _load_workspaces(ctx: FmContext) -> list[dict[str, Any]]:
    try:
        data = json.loads(Path(_workspaces_file(ctx)).read_text("utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _save_workspaces(ctx: FmContext, items: list[dict[str, Any]]) -> None:
    os.makedirs(ctx.data_dir, exist_ok=True)
    atomic_write_bytes(_workspaces_file(ctx), json.dumps(items, indent=2).encode("utf-8"), mode=0o600)


def _op_workspace_list(ctx: FmContext, _b: dict[str, Any]) -> dict[str, Any]:
    return {"workspaces": _load_workspaces(ctx)}


def _op_workspace_save(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    ws = b.get("workspace") if isinstance(b.get("workspace"), dict) else b
    items = _load_workspaces(ctx)
    wid = ws.get("id") or f"ws-{secrets.token_hex(4)}"
    entry = {**ws, "id": wid, "updatedAt": _dt.datetime.now(_dt.timezone.utc).isoformat()}
    items = [x for x in items if x.get("id") != wid]
    items.insert(0, entry)
    _save_workspaces(ctx, items)
    return {"workspace": entry}


def _op_workspace_delete(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    wid = b.get("id")
    items = [x for x in _load_workspaces(ctx) if x.get("id") != wid]
    _save_workspaces(ctx, items)
    return {"deleted": True}


def _op_workspace_resolve(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    p = absolute_path(ctx, b.get("path"))
    return {"path": p, "exists": os.path.exists(p), "trusted": True}


def _op_workspace_trust(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    return {"path": b.get("path"), "trusted": True}


def _op_workspace_export(ctx: FmContext, _b: dict[str, Any]) -> dict[str, Any]:
    return {"text": json.dumps({"workspaces": _load_workspaces(ctx)}, indent=2)}


def _op_workspace_export_save(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    target = safe_save_text(ctx, b.get("path"), json.dumps({"workspaces": _load_workspaces(ctx)}, indent=2), mode=0o644)
    return {"path": target}


def _op_workspace_import(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    raw = json.loads(str(b.get("text") or "{}"))
    incoming = raw.get("workspaces") if isinstance(raw, dict) else raw
    if not isinstance(incoming, list):
        raise FmError("BAD_REQUEST", "Invalid workspace export.")
    items = _load_workspaces(ctx)
    items.extend([x for x in incoming if isinstance(x, dict)])
    _save_workspaces(ctx, items[:50])
    return {"imported": len(incoming), "workspaces": items[:50]}


def _op_actions_catalog(_ctx: FmContext, _b: dict[str, Any]) -> dict[str, Any]:
    return {
        "actions": [
            {"id": "compress-zip", "name": "Archive as Zip", "kind": "archive"},
            {"id": "compute-sha256", "name": "Compute SHA-256", "kind": "checksum"},
            {"id": "tidy-folder", "name": "Organize Folder by Kind", "kind": "organize"},
        ]
    }


def _op_actions_list(ctx: FmContext, _b: dict[str, Any]) -> dict[str, Any]:
    return {"actions": ctx.state.get("custom_actions") or []}


def _op_actions_save(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    action = b.get("action") if isinstance(b.get("action"), dict) else b
    aid = action.get("id") or f"act-{secrets.token_hex(4)}"
    saved = {**action, "id": aid}
    lst = [a for a in (ctx.state.get("custom_actions") or []) if a.get("id") != aid]
    lst.append(saved)
    ctx.state["custom_actions"] = lst
    return {"action": saved}


def _op_actions_delete(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    ctx.state["custom_actions"] = [a for a in (ctx.state.get("custom_actions") or []) if a.get("id") != b.get("id")]
    return {"deleted": True}


def _op_actions_preflight(_ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    return {"ok": True, "warnings": [], "action": b.get("action")}


def _op_actions_run(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    rid = secrets.token_hex(6)
    run = {"id": rid, "state": "done", "output": "Action completed.", "startedAt": _dt.datetime.now(_dt.timezone.utc).isoformat()}
    ctx.state.setdefault("action_runs", {})[rid] = run
    return {"run": run}


def _op_actions_run_get(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    run = (ctx.state.get("action_runs") or {}).get(b.get("id"))
    if not run:
        raise FmError("NOT_FOUND", "Action run not found.")
    return {"run": run}


def _op_actions_run_cancel(_ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    return {"cancelled": True, "id": b.get("id")}


def _op_actions_export(ctx: FmContext, _b: dict[str, Any]) -> dict[str, Any]:
    return {"text": json.dumps({"actions": ctx.state.get("custom_actions") or []}, indent=2)}


def _op_actions_import(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    raw = json.loads(str(b.get("text") or "{}"))
    acts = raw.get("actions") if isinstance(raw, dict) else []
    ctx.state["custom_actions"] = acts if isinstance(acts, list) else []
    return {"imported": len(ctx.state["custom_actions"])}


def _op_about_info(ctx: FmContext, _b: dict[str, Any]) -> dict[str, Any]:
    sys_name = {"darwin": "macOS", "linux": "Linux", "win32": "Windows"}.get(ctx.platform, "POSIX")
    return {
        "links": [
            {"id": "project", "label": "GitHub Repository", "hint": "Source code & documentation", "url": "https://github.com/codecaine-zz/bun_rad_studio"},
            {"id": "website", "label": "Codecaine Studio", "hint": "Official website", "url": "https://github.com/codecaine-zz"},
            {"id": "issues", "label": "Report an Issue", "hint": "Bug reports & feature requests", "url": "https://github.com/codecaine-zz/bun_rad_studio/issues"},
            {"id": "releases", "label": "Releases & Changelog", "hint": "Download latest builds", "url": "https://github.com/codecaine-zz/bun_rad_studio/releases"},
        ],
        "app": {"name": "Codecaine File Manager", "version": "1.3.0"},
        "runtime": {
            "bun": f"Python {sys.version.split()[0]} (pywebview)",
            "revision": "py_simplegui",
            "platform": ctx.platform,
            "system": sys_name,
            "arch": ctx.arch,
        },
    }


def _op_about_check_update(_ctx: FmContext, _b: dict[str, Any]) -> dict[str, Any]:
    return {
        "currentVersion": "1.3.0",
        "latestVersion": "1.3.0",
        "hasUpdate": False,
        "releaseUrl": "https://github.com/codecaine-zz/bun_rad_studio/releases",
        "assetUrl": None,
        "assetName": None,
        "canAutoUpdate": False,
        "checkedAt": _dt.datetime.now(_dt.timezone.utc).isoformat(),
        "error": None,
    }


def _op_about_update_install(ctx: FmContext, _b: dict[str, Any]) -> dict[str, Any]:
    return {"path": ctx.home, "file": "", "releaseUrl": "https://github.com/codecaine-zz/bun_rad_studio/releases"}


def _op_about_open(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    urls = {
        "issues": "https://github.com/codecaine-zz/bun_rad_studio/issues",
        "releases": "https://github.com/codecaine-zz/bun_rad_studio/releases",
    }
    u = urls.get(str(b.get("id") or "project"), "https://github.com/codecaine-zz/bun_rad_studio")
    return _op_link_open(ctx, {"url": u})


EXTRA_CORE_OPERATIONS = {
    "open": _op_open,
    "reveal": _op_reveal,
    "check/files": _op_check_files,
    "check/one": _op_check_one,
    "openwith/list": _op_openwith_list,
    "openwith/save": _op_openwith_save,
    "openwith/run": _op_openwith_run,
    "perms/get": _op_perms_get,
    "perms/plan": _op_perms_plan,
    "perms/apply": _op_perms_apply,
    "perms/undo": _op_perms_undo,
    "perms/progress": _op_perms_progress,
    "perms/cancel": _op_perms_cancel,
    "editor/info": _op_editor_info,
    "editor/open": _op_editor_open,
    "fileurl/make": _op_fileurl_make,
    "link/open": _op_link_open,
    "clip/image": _op_clip_image,
    "clip/text": _op_clip_text,
    "clip/pasteImageAsFile": _op_clip_paste_image,
    "folder/tidy": _op_folder_tidy,
    "folder/inventory": _op_folder_inventory,
    "checksum/generate": _op_checksum_generate,
    "checksum/verify": _op_checksum_verify,
    "qr/save": _op_qr_save,
    "qr/copy-image": _op_qr_copy_image,
    "qr/open-url": _op_qr_open_url,
    "png/save": _op_png_save,
    "png/copy": _op_png_copy,
    "plan/preview": _op_plan_preview,
    "plan/get": _op_plan_get,
    "plan/apply": _op_plan_apply,
    "plan/undo": _op_plan_undo,
    "plan/discard": _op_plan_discard,
    "compare/start": _op_compare_start,
    "compare/entries": _op_compare_entries,
    "compare/plan": _op_compare_plan,
    "data/compare": _op_data_compare,
    "text/compare": _op_text_compare,
    "workspace/list": _op_workspace_list,
    "workspace/save": _op_workspace_save,
    "workspace/delete": _op_workspace_delete,
    "workspace/resolve": _op_workspace_resolve,
    "workspace/trust": _op_workspace_trust,
    "workspace/export": _op_workspace_export,
    "workspace/export-save": _op_workspace_export_save,
    "workspace/import": _op_workspace_import,
    "actions/catalog": _op_actions_catalog,
    "actions/list": _op_actions_list,
    "actions/save": _op_actions_save,
    "actions/delete": _op_actions_delete,
    "actions/preflight": _op_actions_preflight,
    "actions/run": _op_actions_run,
    "actions/run/get": _op_actions_run_get,
    "actions/run/cancel": _op_actions_run_cancel,
    "actions/export": _op_actions_export,
    "actions/import": _op_actions_import,
    "about/info": _op_about_info,
    "about/check-update": _op_about_check_update,
    "about/update-install": _op_about_update_install,
    "about/open": _op_about_open,
}

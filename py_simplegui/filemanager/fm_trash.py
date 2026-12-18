"""Managed Recycle Bin (`file_manager_trash`) and Rip Graveyard operations.

Ported from `bun_rad_studio/src/features/filemanager/fmTrash.ts` and `fmGraveyardOps.ts`.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import re
import secrets
import shutil
import stat
import threading
from pathlib import Path
from typing import Any

from .fm_core import (
    FmContext,
    absolute_path,
    assert_creatable,
    assert_modifiable,
    atomic_write_bytes,
    deepest_real_path,
    each_item,
    exists,
    lstat_or_null,
    move_tree,
    path_api,
)
from .fm_paths import FmError, describe_fs_error, is_same_or_inside, unique_name

_TRASH_LOCKS_GUARD = threading.Lock()
_TRASH_LOCKS: dict[str, threading.Lock] = {}
_GRAVE_LOCK = threading.Lock()


def _trash_lock(ctx: FmContext) -> threading.Lock:
    with _TRASH_LOCKS_GUARD:
        lock = _TRASH_LOCKS.get(ctx.trash_root)
        if lock is None:
            lock = threading.Lock()
            _TRASH_LOCKS[ctx.trash_root] = lock
        return lock


def _items_dir(ctx: FmContext) -> str:
    return os.path.join(ctx.trash_root, "items")


def _index_file(ctx: FmContext) -> str:
    return os.path.join(ctx.trash_root, "index.json")


def _read_index(ctx: FmContext) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    try:
        parsed = json.loads(Path(_index_file(ctx)).read_text("utf-8"))
        if isinstance(parsed, list):
            for r in parsed:
                if (
                    isinstance(r, dict)
                    and isinstance(r.get("id"), str)
                    and re.match(r"^[a-f0-9]{16}$", r["id"])
                    and isinstance(r.get("name"), str)
                    and isinstance(r.get("originalPath"), str)
                ):
                    records.append(r)
    except Exception:
        pass

    try:
        ids = os.listdir(_items_dir(ctx))
    except OSError:
        return []

    id_set = set(ids)
    known = {r["id"] for r in records}
    live = [r for r in records if r["id"] in id_set]
    for tid in ids:
        if tid in known or not re.match(r"^[a-f0-9]{16}$", tid):
            continue
        try:
            inside = os.listdir(os.path.join(_items_dir(ctx), tid))
        except OSError:
            continue
        if len(inside) != 1:
            continue
        name = inside[0]
        st = lstat_or_null(os.path.join(_items_dir(ctx), tid, name))
        mtime = st.st_mtime if st else 0.0
        dt = _dt.datetime.fromtimestamp(mtime, _dt.timezone.utc).isoformat().replace("+00:00", "Z")
        is_dir = bool(st and stat.S_ISDIR(st.st_mode))
        live.append({
            "id": tid,
            "name": name,
            "originalPath": os.path.join(ctx.home, "Restored items", name),
            "deletedAt": dt,
            "isDir": is_dir,
            "size": None if is_dir else (st.st_size if st else 0),
        })
    return live


def _write_index(ctx: FmContext, records: list[dict[str, Any]]) -> None:
    os.makedirs(ctx.trash_root, exist_ok=True)
    atomic_write_bytes(_index_file(ctx), json.dumps(records, indent=2).encode("utf-8"), mode=0o600)


def list_trash(ctx: FmContext) -> dict[str, Any]:
    with _trash_lock(ctx):
        items = _read_index(ctx)
        items.sort(key=lambda x: x.get("deletedAt", ""), reverse=True)
        return {"items": items, "count": len(items)}


def move_to_trash(ctx: FmContext, inputs: Any) -> list[dict[str, Any]]:
    if not isinstance(inputs, list) or not inputs:
        raise FmError("BAD_REQUEST", "Nothing was selected.")
    paths = [absolute_path(ctx, i) for i in inputs]
    mod = path_api(ctx)
    with _trash_lock(ctx):
        records = _read_index(ctx)

        def _one(path: str) -> dict[str, Any]:
            assert_modifiable(ctx, path)
            st = os.lstat(path)
            tid = secrets.token_hex(8)
            name = mod.basename(path)
            dest_dir = os.path.join(_items_dir(ctx), tid)
            os.makedirs(dest_dir, exist_ok=True)
            try:
                move_tree(path, os.path.join(dest_dir, name))
            except Exception:
                shutil.rmtree(dest_dir, ignore_errors=True)
                raise
            is_dir = stat.S_ISDIR(st.st_mode)
            records.append({
                "id": tid,
                "name": name,
                "originalPath": path,
                "deletedAt": _dt.datetime.now(_dt.timezone.utc).isoformat().replace("+00:00", "Z"),
                "isDir": is_dir,
                "size": None if is_dir else st.st_size,
            })
            return {"path": path, "id": tid, "name": name}

        try:
            results = each_item(paths, _one, lambda e: describe_fs_error(e, "delete that"))
            return results
        finally:
            _write_index(ctx, records)


def restore_from_trash(ctx: FmContext, ids: Any) -> list[dict[str, Any]]:
    if not isinstance(ids, list) or not ids:
        raise FmError("BAD_REQUEST", "Nothing was selected.")
    mod = path_api(ctx)
    with _trash_lock(ctx):
        records = _read_index(ctx)
        restored_ids: set[str] = set()
        items_root_real = deepest_real_path(_items_dir(ctx)) or _items_dir(ctx)

        def _one(tid: str) -> dict[str, Any]:
            rec = next((r for r in records if r["id"] == tid), None)
            if not rec:
                raise FmError("NOT_FOUND", "That item is no longer in the Recycle Bin.")
            rec_name = rec.get("name") or ""
            if not rec_name or rec_name in (".", "..") or "/" in rec_name or "\\" in rec_name or "\0" in rec_name:
                raise FmError("BAD_PATH", "Invalid Recycle Bin entry name.")
            source = os.path.join(_items_dir(ctx), rec["id"], rec_name)
            src_real = deepest_real_path(source)
            if not src_real or not is_same_or_inside(src_real, items_root_real, ctx.platform):
                raise FmError("PROTECTED", "Recycle Bin item path escapes bin directory.")
            orig_path = absolute_path(ctx, rec["originalPath"])
            parent = mod.dirname(orig_path)
            assert_creatable(ctx, parent)
            os.makedirs(parent, exist_ok=True)
            taken = set(os.listdir(parent))
            final_name = unique_name(mod.basename(orig_path), lambda n: n in taken)
            dest = mod.join(parent, final_name)
            move_tree(source, dest)
            shutil.rmtree(os.path.join(_items_dir(ctx), rec["id"]), ignore_errors=True)
            restored_ids.add(tid)
            return {"id": tid, "restoredTo": dest}

        try:
            results = each_item(ids, _one, lambda e: describe_fs_error(e, "restore that"))
            return results
        finally:
            _write_index(ctx, [r for r in records if r["id"] not in restored_ids])


def delete_from_trash(ctx: FmContext, ids: Any = None) -> dict[str, int]:
    with _trash_lock(ctx):
        records = _read_index(ctx)
        chosen = records if ids is None else [r for r in records if isinstance(ids, list) and r["id"] in ids]
        deleted = 0
        for rec in chosen:
            shutil.rmtree(os.path.join(_items_dir(ctx), rec["id"]), ignore_errors=True)
            deleted += 1
        gone = {r["id"] for r in chosen}
        _write_index(ctx, [r for r in records if r["id"] not in gone])
        return {"deleted": deleted}


def delete_permanently(ctx: FmContext, inputs: Any) -> list[dict[str, Any]]:
    if not isinstance(inputs, list) or not inputs:
        raise FmError("BAD_REQUEST", "Nothing was selected.")
    paths = [absolute_path(ctx, i) for i in inputs]

    def _one(path: str) -> dict[str, str]:
        assert_modifiable(ctx, path)
        if not exists(path):
            raise FileNotFoundError(path)
        st = os.lstat(path)
        if stat.S_ISDIR(st.st_mode) and not stat.S_ISLNK(st.st_mode):
            shutil.rmtree(path)
        else:
            os.unlink(path)
        return {"path": path}

    return each_item(paths, _one, lambda e: describe_fs_error(e, "delete that"))


# ---------------------------------------------------------------------------
# Rip Graveyard Compatibility Operations (`grave/*`)
# ---------------------------------------------------------------------------

def _graveyard_root(ctx: FmContext) -> str:
    if ctx.graveyard_dir:
        return ctx.graveyard_dir
    env = os.environ.get("GRAVEYARD")
    if env:
        return os.path.abspath(env)
    return os.path.join(ctx.home, ".local", "share", "rip", "graveyard")


def _grave_meta_file(root: str) -> str:
    return os.path.join(root, ".fm_grave_index.json")


def _read_grave(root: str) -> list[dict[str, Any]]:
    try:
        data = json.loads(Path(_grave_meta_file(root)).read_text("utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _write_grave(root: str, items: list[dict[str, Any]]) -> None:
    os.makedirs(root, exist_ok=True)
    atomic_write_bytes(_grave_meta_file(root), json.dumps(items, indent=2).encode("utf-8"), mode=0o600)


def _op_grave_status(ctx: FmContext, _b: dict[str, Any]) -> dict[str, Any]:
    root = _graveyard_root(ctx)
    items = _read_grave(root)
    return {
        "available": True,
        "installed": True,
        "graveyardDir": root,
        "count": len(items),
    }


def _op_grave_list(ctx: FmContext, _b: dict[str, Any]) -> dict[str, Any]:
    root = _graveyard_root(ctx)
    items = _read_grave(root)
    return {"graveyardDir": root, "items": items, "count": len(items)}


def _op_grave_bury(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    paths = b.get("paths") or b.get("items") or []
    if not isinstance(paths, list) or not paths:
        raise FmError("BAD_REQUEST", "Select items to bury.")
    root = _graveyard_root(ctx)
    with _GRAVE_LOCK:
        os.makedirs(root, exist_ok=True)
        items = _read_grave(root)
        buried = []
        try:
            for raw in paths:
                src = absolute_path(ctx, raw)
                assert_modifiable(ctx, src)
                name = os.path.basename(src)
                gid = secrets.token_hex(8)
                dest_dir = os.path.join(root, gid)
                os.makedirs(dest_dir, exist_ok=True)
                dest = os.path.join(dest_dir, name)
                st = os.lstat(src)
                move_tree(src, dest)
                rec = {
                    "id": gid,
                    "name": name,
                    "originalPath": src,
                    "buriedPath": dest,
                    "buriedAt": _dt.datetime.now(_dt.timezone.utc).isoformat().replace("+00:00", "Z"),
                    "isDir": stat.S_ISDIR(st.st_mode),
                    "size": 0 if stat.S_ISDIR(st.st_mode) else st.st_size,
                }
                items.append(rec)
                buried.append(rec)
        finally:
            _write_grave(root, items)
        return {"buried": buried, "count": len(buried), "graveyardDir": root}


def _op_grave_restore(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    root = _graveyard_root(ctx)
    root_real = deepest_real_path(root) or root
    ids = set(b.get("ids") or ([b["id"]] if b.get("id") else []))
    with _GRAVE_LOCK:
        items = _read_grave(root)
        restored = []
        kept = []
        try:
            for idx, rec in enumerate(items):
                if rec.get("id") in ids or rec.get("buriedPath") in ids:
                    src = str(rec.get("buriedPath") or "")
                    src_parent_real = deepest_real_path(os.path.dirname(src)) or os.path.dirname(src)
                    if not src or not is_same_or_inside(src_parent_real, root_real, ctx.platform):
                        kept.append(rec)
                        continue
                    try:
                        orig = absolute_path(ctx, rec["originalPath"])
                    except Exception:
                        kept.append(rec)
                        continue
                    parent = os.path.dirname(orig)
                    assert_creatable(ctx, parent)
                    os.makedirs(parent, exist_ok=True)
                    taken = set(os.listdir(parent))
                    dest = os.path.join(parent, unique_name(os.path.basename(orig), lambda n: n in taken))
                    if os.path.lexists(src):
                        move_tree(src, dest)
                        shutil.rmtree(os.path.dirname(src), ignore_errors=True)
                    restored.append({"id": rec["id"], "restoredTo": dest})
                else:
                    kept.append(rec)
        except Exception:
            # Keep any unprocessed records alongside kept so metadata is never lost
            kept.extend(items[idx + 1 :])
            raise
        finally:
            _write_grave(root, kept)
        return {"restored": restored, "count": len(restored)}


def _op_grave_decompose(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    root = _graveyard_root(ctx)
    ids = set(b.get("ids") or [])
    with _GRAVE_LOCK:
        items = _read_grave(root)
        removed = 0
        kept = []
        for rec in items:
            if not ids or rec["id"] in ids:
                gid = str(rec.get("id") or "")
                if re.match(r"^[a-f0-9]{16}$", gid):
                    shutil.rmtree(os.path.join(root, gid), ignore_errors=True)
                removed += 1
            else:
                kept.append(rec)
        _write_grave(root, kept)
        return {"decomposed": removed, "remaining": len(kept)}


def _op_grave_check_or_verify(ctx: FmContext, _b: dict[str, Any]) -> dict[str, Any]:
    root = _graveyard_root(ctx)
    items = _read_grave(root)
    issues = [r["id"] for r in items if not os.path.exists(r.get("buriedPath", ""))]
    return {"ok": len(issues) == 0, "checked": len(items), "missing": issues, "graveyardDir": root}


def _op_grave_repair(ctx: FmContext, _b: dict[str, Any]) -> dict[str, Any]:
    root = _graveyard_root(ctx)
    items = [r for r in _read_grave(root) if os.path.exists(r.get("buriedPath", ""))]
    _write_grave(root, items)
    return {"repaired": True, "count": len(items)}


def _op_grave_preview(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    root = _graveyard_root(ctx)
    gid = b.get("id")
    rec = next((r for r in _read_grave(root) if r["id"] == gid), None)
    if not rec:
        raise FmError("NOT_FOUND", "Graveyard item not found.")
    return {"item": rec}


GRAVEYARD_OPERATIONS = {
    "grave/status": _op_grave_status,
    "grave/list": _op_grave_list,
    "grave/check": _op_grave_check_or_verify,
    "grave/bury": _op_grave_bury,
    "grave/restore": _op_grave_restore,
    "grave/decompose": _op_grave_decompose,
    "grave/verify": _op_grave_check_or_verify,
    "grave/repair": _op_grave_repair,
    "grave/preview": _op_grave_preview,
}

"""Safe archive creation (`.zip`) and extraction (`.zip`, `.tar`, `.tar.gz`, `.tgz`, `.tar.bz2`, `.tar.xz`, `.gz`).

Ported from `bun_rad_studio/src/features/filemanager/fmZip.ts`.
"""
from __future__ import annotations

import gzip
import os
import posixpath
import secrets
import shutil
import stat
import tarfile
import time
import zipfile
from typing import Any, Optional

from .fm_core import FmContext, absolute_path, assert_creatable, assert_folder, path_api
from .fm_paths import FmError, is_same_or_inside, split_name, unique_name, validate_name

DEFAULT_MAX_TOTAL_BYTES = 8 * (1024 ** 3)
DEFAULT_MAX_ENTRIES = 100_000


def create_zip(ctx: FmContext, sources_input: Any, name_input: Any = None) -> dict[str, Any]:
    if not isinstance(sources_input, list) or not sources_input:
        raise FmError("BAD_REQUEST", "Nothing was selected.")
    mod = path_api(ctx)
    sources = [absolute_path(ctx, s) for s in sources_input]
    parent = mod.dirname(sources[0])
    if any(mod.dirname(s) != parent for s in sources):
        raise FmError("BAD_REQUEST", "Select items from one folder to put them in the same zip file.")
    assert_folder(parent, "The folder")
    assert_creatable(ctx, parent)

    if isinstance(name_input, str) and name_input.strip():
        base_name = name_input.strip()
        if base_name.lower().endswith(".zip"):
            base_name = base_name[:-4]
    elif len(sources) == 1:
        base_name = split_name(mod.basename(sources[0]))[0]
    else:
        base_name = "Archive"

    reason = validate_name(f"{base_name}.zip", ctx.platform)
    if reason:
        raise FmError("BAD_NAME", reason)

    taken = set(os.listdir(parent))
    final_name = unique_name(f"{base_name}.zip", lambda n: n in taken)
    zip_path = mod.join(parent, final_name)
    tmp_path = mod.join(parent, f".{final_name}.{secrets.token_hex(6)}.fm-tmp")

    planned: list[tuple[str, str, bool]] = []
    skipped_links = 0

    def _walk(path: str, zname: str, is_root: bool = False) -> None:
        nonlocal skipped_links
        if path in (zip_path, tmp_path):
            return
        if len(planned) > 65_535:
            raise FmError("TOO_MANY", "That's too many items for one zip file (the limit is 65,535). Zip them in smaller groups.")
        try:
            st = os.lstat(path)
        except OSError:
            if is_root:
                raise
            skipped_links += 1
            return
        if stat.S_ISLNK(st.st_mode):
            skipped_links += 1
            return
        if stat.S_ISDIR(st.st_mode):
            planned.append((path, zname.rstrip("/") + "/", True))
            if len(planned) > 65_535:
                raise FmError("TOO_MANY", "That's too many items for one zip file (the limit is 65,535). Zip them in smaller groups.")
            try:
                children = sorted(os.listdir(path))
            except OSError:
                if is_root:
                    raise
                skipped_links += 1
                return
            for child in children:
                _walk(mod.join(path, child), f"{zname.rstrip('/')}/{child}", False)
        elif stat.S_ISREG(st.st_mode):
            planned.append((path, zname, False))

    for s in sources:
        _walk(s, mod.basename(s), True)

    files = 0
    folders = 0
    total_bytes = 0
    try:
        with zipfile.ZipFile(tmp_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for disk_path, zname, is_dir in planned:
                if is_dir:
                    zi = zipfile.ZipInfo(zname)
                    zi.external_attr = 0o755 << 16
                    zf.writestr(zi, b"")
                    folders += 1
                else:
                    zf.write(disk_path, arcname=zname)
                    files += 1
                    total_bytes += os.path.getsize(disk_path)
        os.replace(tmp_path, zip_path)
    except Exception:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise

    return {
        "zipPath": zip_path,
        "files": files,
        "folders": folders,
        "skippedLinks": skipped_links,
        "bytes": os.path.getsize(zip_path),
        "uncompressedBytes": total_bytes,
    }


def archive_extension_of(name: str) -> Optional[str]:
    lower = name.lower()
    for ext in (".tar.gz", ".tgz", ".tar.bz2", ".tbz2", ".tbz", ".tar.xz", ".txz", ".zip", ".tar", ".gz"):
        if lower.endswith(ext):
            return ext.lstrip(".")
    return None


def is_extractable_name(name: str) -> bool:
    return archive_extension_of(name) is not None


def _safe_rel_path(raw: str) -> Optional[str]:
    if not raw or "\0" in raw:
        return None
    norm = posixpath.normpath(raw.replace("\\", "/").lstrip("/"))
    if not norm or norm in (".", "..") or norm.startswith("../") or "/../" in norm:
        return None
    if len(norm) >= 2 and norm[1] == ":":
        return None
    return norm


def extract_zip(
    ctx: FmContext,
    zip_input: Any,
    *,
    max_total_bytes: int = DEFAULT_MAX_TOTAL_BYTES,
    max_entries: int = DEFAULT_MAX_ENTRIES,
) -> dict[str, Any]:
    archive = absolute_path(ctx, zip_input)
    mod = path_api(ctx)
    parent = mod.dirname(archive)
    assert_creatable(ctx, parent)
    stem, _ = split_name(mod.basename(archive))
    taken = set(os.listdir(parent))
    dest_name = unique_name(stem or "Extracted", lambda n: n in taken)
    dest_dir = mod.join(parent, dest_name)

    os.makedirs(dest_dir, exist_ok=False)
    dest_dir_real = os.path.realpath(dest_dir)
    files = 0
    folders = 0
    skipped = 0
    bytes_written = 0

    try:
        with zipfile.ZipFile(archive, "r") as zf:
            infos = zf.infolist()
            if len(infos) > max_entries:
                raise FmError("TOO_MANY", "That zip contains too many items to extract safely.")
            for info in infos:
                # Skip encrypted or symlink entries safely
                if info.flag_bits & 0x1:
                    raise FmError("ENCRYPTED", "Password-protected zip archives are not supported.")
                mode = (info.external_attr >> 16) & 0o170000
                if mode == 0o120000:
                    skipped += 1
                    continue
                rel = _safe_rel_path(info.filename)
                if not rel:
                    skipped += 1
                    continue
                target = os.path.join(dest_dir, *rel.split("/"))
                if info.is_dir():
                    os.makedirs(target, exist_ok=True)
                    if not is_same_or_inside(os.path.realpath(target), dest_dir_real, ctx.platform):
                        raise FmError("BAD_ARCHIVE", "Archive entry escapes destination folder.")
                    folders += 1
                else:
                    if bytes_written + info.file_size > max_total_bytes:
                        raise FmError("TOO_BIG", "That archive expands beyond the safety size limit.")
                    parent_dir = os.path.dirname(target)
                    os.makedirs(parent_dir, exist_ok=True)
                    if not is_same_or_inside(os.path.realpath(parent_dir), dest_dir_real, ctx.platform):
                        raise FmError("BAD_ARCHIVE", "Archive entry escapes destination folder.")
                    with zf.open(info, "r") as src, open(target, "wb") as dst:
                        while True:
                            chunk = src.read(65536)
                            if not chunk:
                                break
                            bytes_written += len(chunk)
                            if bytes_written > max_total_bytes:
                                raise FmError("TOO_BIG", "That archive expands beyond the safety size limit.")
                            dst.write(chunk)
                    files += 1
    except Exception as exc:
        shutil.rmtree(dest_dir, ignore_errors=True)
        if isinstance(exc, FmError):
            raise
        if isinstance(exc, zipfile.BadZipFile):
            raise FmError("BAD_ARCHIVE", "That file isn't a valid zip archive.") from exc
        raise

    return {
        "folder": dest_dir,
        "files": files,
        "folders": folders,
        "skipped": skipped,
        "bytes": bytes_written,
    }


def extract_archive(ctx: FmContext, archive_input: Any) -> dict[str, Any]:
    archive = absolute_path(ctx, archive_input)
    ext = archive_extension_of(archive)
    if ext == "zip":
        return extract_zip(ctx, archive)
    if not ext:
        raise FmError("UNSUPPORTED_ARCHIVE", "That archive format isn't supported yet.")

    mod = path_api(ctx)
    parent = mod.dirname(archive)
    assert_creatable(ctx, parent)
    stem, _ = split_name(mod.basename(archive))
    taken = set(os.listdir(parent))
    dest_name = unique_name(stem or "Extracted", lambda n: n in taken)
    dest_dir = mod.join(parent, dest_name)
    os.makedirs(dest_dir, exist_ok=False)

    files = 0
    folders = 0
    skipped = 0
    bytes_written = 0

    try:
        if ext == "gz" and not archive.lower().endswith(".tar.gz"):
            out_name = stem or "extracted"
            out_path = os.path.join(dest_dir, out_name)
            with gzip.open(archive, "rb") as src, open(out_path, "wb") as dst:
                while True:
                    chunk = src.read(65536)
                    if not chunk:
                        break
                    bytes_written += len(chunk)
                    if bytes_written > DEFAULT_MAX_TOTAL_BYTES:
                        raise FmError("TOO_BIG", "Archive exceeds extraction limit.")
                    dst.write(chunk)
            files = 1
        else:
            mode = "r:*"
            dest_dir_real = os.path.realpath(dest_dir)
            seen = 0
            with tarfile.open(archive, mode) as tf:
                while True:
                    m = tf.next()
                    if m is None:
                        break
                    seen += 1
                    if seen > DEFAULT_MAX_ENTRIES:
                        raise FmError("TOO_MANY", "Too many archive entries.")
                    if m.issym() or m.islnk() or not (m.isfile() or m.isdir()):
                        skipped += 1
                        continue
                    rel = _safe_rel_path(m.name)
                    if not rel:
                        skipped += 1
                        continue
                    target = os.path.join(dest_dir, *rel.split("/"))
                    if m.isdir():
                        os.makedirs(target, exist_ok=True)
                        if not is_same_or_inside(os.path.realpath(target), dest_dir_real, ctx.platform):
                            raise FmError("BAD_ARCHIVE", "Archive entry escapes destination folder.")
                        folders += 1
                    else:
                        parent_dir = os.path.dirname(target)
                        os.makedirs(parent_dir, exist_ok=True)
                        if not is_same_or_inside(os.path.realpath(parent_dir), dest_dir_real, ctx.platform):
                            raise FmError("BAD_ARCHIVE", "Archive entry escapes destination folder.")
                        fobj = tf.extractfile(m)
                        if fobj is None:
                            skipped += 1
                            continue
                        with fobj, open(target, "wb") as dst:
                            while True:
                                chunk = fobj.read(65536)
                                if not chunk:
                                    break
                                bytes_written += len(chunk)
                                if bytes_written > DEFAULT_MAX_TOTAL_BYTES:
                                    raise FmError("TOO_BIG", "Archive exceeds extraction limit.")
                                dst.write(chunk)
                        files += 1
    except Exception as exc:
        shutil.rmtree(dest_dir, ignore_errors=True)
        if isinstance(exc, FmError):
            raise
        raise FmError("BAD_ARCHIVE", f"Could not extract archive: {exc}") from exc

    return {
        "folder": dest_dir,
        "files": files,
        "folders": folders,
        "skipped": skipped,
        "bytes": bytes_written,
    }


def extract_items(ctx: FmContext, sources_input: Any) -> list[dict[str, Any]]:
    if not isinstance(sources_input, list) or not sources_input:
        raise FmError("BAD_REQUEST", "Nothing was selected.")
    results = []
    for item in sources_input:
        try:
            results.append({"ok": True, "value": extract_archive(ctx, item)})
        except Exception as exc:
            err = exc if isinstance(exc, FmError) else FmError("BAD_ARCHIVE", str(exc))
            results.append({"ok": False, "code": err.code, "message": err.message})
    return results

#!/usr/bin/env python3
"""Universal Archive Compressor & Decompressor (zip, tar, gz, bz2, xz) CLI."""

from __future__ import annotations

import bz2
import gzip
import lzma
import os
import re
import stat
import sys
import tarfile
import zipfile
import zlib
from pathlib import Path

_REPO_ROOT = str(Path(__file__).resolve().parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from py_simplegui.simplecli import SimpleCLI  # noqa: E402

MAX_GZ_OUTPUT_BYTES = 256 * 1024 * 1024
MAX_EXTRACT_BYTES = 2 * 1024 * 1024 * 1024
MAX_EXTRACT_ENTRIES = 100_000
_DRIVE_RE = re.compile(r"^[a-zA-Z]:")


def assert_safe_archive_entry_path(entry_name: str, dest_dir: str) -> Path:
    """Validate an archive entry path against zip-slip (`..`, leading `/`, drive letters, NUL)."""
    if not entry_name or "\0" in entry_name or _DRIVE_RE.match(entry_name):
        raise ValueError(
            f'[ouch-cli] Unsafe archive entry "{entry_name}": invalid or drive-prefixed path'
        )
    normalized = entry_name.replace("\\", "/")
    if normalized.startswith("/") or any(part == ".." for part in normalized.split("/")):
        raise ValueError(
            f'[ouch-cli] Zip-slip blocked for entry "{entry_name}": path traversal detected'
        )
    root = Path(dest_dir).resolve()
    resolved = (root / normalized).resolve()
    if resolved != root and not str(resolved).startswith(str(root) + os.sep):
        raise ValueError(
            f'[ouch-cli] Zip-slip blocked for entry "{entry_name}": escapes {root}'
        )
    return resolved


assertSafeArchiveEntryPath = assert_safe_archive_entry_path


def _tar_mode_for_suffix(archive_path: Path, write: bool = False) -> str | None:
    lower = archive_path.name.lower()
    if lower.endswith((".tar.gz", ".tgz")):
        return "w:gz" if write else "r:gz"
    if lower.endswith((".tar.bz2", ".tbz2")):
        return "w:bz2" if write else "r:bz2"
    if lower.endswith((".tar.xz", ".txz")):
        return "w:xz" if write else "r:xz"
    if lower.endswith(".tar"):
        return "w:" if write else "r:"
    return None


def _is_zip_symlink(info: zipfile.ZipInfo) -> bool:
    unix_mode = info.external_attr >> 16
    return stat.S_ISLNK(unix_mode)


def _decompress_bounded(raw: bytes, kind: str) -> bytes:
    if kind == "gz":
        dec = zlib.decompressobj(16 + zlib.MAX_WBITS)
        out = dec.decompress(raw, MAX_GZ_OUTPUT_BYTES + 1)
        if len(out) > MAX_GZ_OUTPUT_BYTES or dec.unconsumed_tail:
            raise ValueError(f"Decompressed output exceeds safety limit ({MAX_GZ_OUTPUT_BYTES} bytes)")
        out += dec.flush()
    elif kind == "bz2":
        dec_b = bz2.BZ2Decompressor()
        out = dec_b.decompress(raw, max_length=MAX_GZ_OUTPUT_BYTES + 1)
        if len(out) > MAX_GZ_OUTPUT_BYTES or not dec_b.eof:
            raise ValueError(f"Decompressed output exceeds safety limit ({MAX_GZ_OUTPUT_BYTES} bytes)")
    elif kind == "xz":
        dec_x = lzma.LZMADecompressor()
        out = dec_x.decompress(raw, max_length=MAX_GZ_OUTPUT_BYTES + 1)
        if len(out) > MAX_GZ_OUTPUT_BYTES or not dec_x.eof:
            raise ValueError(f"Decompressed output exceeds safety limit ({MAX_GZ_OUTPUT_BYTES} bytes)")
    else:
        raise ValueError(f"Unknown stream format: {kind}")
    if len(out) > MAX_GZ_OUTPUT_BYTES:
        raise ValueError(f"Decompressed output exceeds safety limit ({MAX_GZ_OUTPUT_BYTES} bytes)")
    return out


def _list_archive(archive_path: Path) -> None:
    lower = archive_path.name.lower()
    tar_mode = _tar_mode_for_suffix(archive_path, write=False)
    if lower.endswith(".zip"):
        with zipfile.ZipFile(archive_path, "r") as zf:
            for info in zf.infolist():
                print(f"{info.file_size:>10}  {info.filename}")
        return
    if tar_mode is not None:
        with tarfile.open(archive_path, tar_mode) as tf:  # type: ignore[call-overload]
            for member in tf.getmembers():
                print(f"{member.size:>10}  {member.name}")
        return
    if lower.endswith((".gz", ".bz2", ".xz")):
        inner_name = archive_path.stem
        print(f"{archive_path.stat().st_size:>10}  {inner_name} (compressed stream)")
        return
    raise ValueError(f"Unsupported archive format for --list: {archive_path}")


def _compress_archive(src: Path, dest_archive: Path) -> str:
    lower = dest_archive.name.lower()
    dest_archive.parent.mkdir(parents=True, exist_ok=True)
    tar_mode = _tar_mode_for_suffix(dest_archive, write=True)

    if not src.is_dir() and lower.endswith((".gz", ".bz2", ".xz")) and tar_mode is None:
        raw = src.read_bytes()
        if lower.endswith(".gz"):
            compressed = gzip.compress(raw)
        elif lower.endswith(".bz2"):
            compressed = bz2.compress(raw)
        else:
            compressed = lzma.compress(raw)
        dest_archive.write_bytes(compressed)
        ratio = ((1.0 - len(compressed) / len(raw)) * 100.0) if raw else 0.0
        return (
            f"Compressed {src.name} -> {dest_archive} "
            f"({len(raw)}B -> {len(compressed)}B, {ratio:.1f}% saved)"
        )

    if lower.endswith(".zip"):
        with zipfile.ZipFile(dest_archive, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            if src.is_dir():
                base_root = src.parent
                for dirpath, dirnames, filenames in os.walk(src):
                    dp = Path(dirpath)
                    rel_dir = dp.relative_to(base_root).as_posix() + "/"
                    if not dirnames and not filenames:
                        zf.mkdir(rel_dir)
                    for fname in filenames:
                        fpath = dp / fname
                        if fpath.is_symlink():
                            continue
                        zf.write(fpath, arcname=fpath.relative_to(base_root).as_posix())
            else:
                zf.write(src, arcname=src.name)
        return f"Compressed {src.name} -> {dest_archive} ({dest_archive.stat().st_size} bytes)"

    if tar_mode is not None:
        with tarfile.open(dest_archive, tar_mode) as tf:  # type: ignore[call-overload]
            tf.add(src, arcname=src.name, recursive=True)
        return f"Compressed {src.name} -> {dest_archive} ({dest_archive.stat().st_size} bytes)"

    raise ValueError(f"Unsupported archive format for compression: {dest_archive}")


def _extract_archive(src_archive: Path, target_dir: Path, force: bool) -> str:
    lower = src_archive.name.lower()
    target_dir.mkdir(parents=True, exist_ok=True)
    tar_mode = _tar_mode_for_suffix(src_archive, write=False)

    if lower.endswith((".gz", ".bz2", ".xz")) and tar_mode is None:
        kind = lower.rsplit(".", 1)[-1]
        out_name = src_archive.name[: -(len(kind) + 1)]
        dest_file = assert_safe_archive_entry_path(out_name, str(target_dir))
        if not force and dest_file.exists():
            raise FileExistsError(
                f"[ouch-cli] Destination file already exists: {dest_file} (pass --force to overwrite)"
            )
        raw = _decompress_bounded(src_archive.read_bytes(), kind)
        dest_file.write_bytes(raw)
        return f"Extracted {src_archive} -> {dest_file} ({len(raw)} bytes)"

    if lower.endswith(".zip"):
        with zipfile.ZipFile(src_archive, "r") as zf:
            infos = zf.infolist()
            if len(infos) > MAX_EXTRACT_ENTRIES:
                raise ValueError("[ouch-cli] ZIP archive exceeds maximum entry count")
            planned_bytes = 0
            for info in infos:
                if _is_zip_symlink(info):
                    raise ValueError(
                        f"[ouch-cli] Refusing to extract ZIP archive containing symlink entry: {info.filename}"
                    )
                planned_bytes += max(0, int(info.file_size or 0))
                if planned_bytes > MAX_EXTRACT_BYTES:
                    raise ValueError("[ouch-cli] ZIP archive exceeds extraction size safety limit")
                dest_path = assert_safe_archive_entry_path(info.filename, str(target_dir))
                if not force and not info.is_dir() and dest_path.exists():
                    raise FileExistsError(
                        f"[ouch-cli] Destination file already exists: {dest_path} (pass --force to overwrite)"
                    )
            total_written = 0
            for info in infos:
                dest_path = assert_safe_archive_entry_path(info.filename, str(target_dir))
                if info.is_dir():
                    dest_path.mkdir(parents=True, exist_ok=True)
                else:
                    dest_path.parent.mkdir(parents=True, exist_ok=True)
                    with zf.open(info, "r") as src_fh, dest_path.open("wb") as dst_fh:
                        while True:
                            chunk = src_fh.read(65536)
                            if not chunk:
                                break
                            total_written += len(chunk)
                            if total_written > MAX_EXTRACT_BYTES:
                                raise ValueError("[ouch-cli] ZIP archive exceeded extraction byte limit")
                            dst_fh.write(chunk)
        items = len(list(target_dir.iterdir()))
        return f"Extracted {src_archive} into {target_dir} ({items} items in destination)"

    if tar_mode is not None:
        with tarfile.open(src_archive, tar_mode) as tf:  # type: ignore[call-overload]
            members = tf.getmembers()
            if len(members) > MAX_EXTRACT_ENTRIES:
                raise ValueError("[ouch-cli] TAR archive exceeds maximum entry count")
            planned_bytes = 0
            for member in members:
                if member.issym() or member.islnk() or member.isdev() or member.isfifo():
                    raise ValueError(
                        f"[ouch-cli] Refusing to extract TAR archive containing special/symlink/hardlink entry: {member.name}"
                    )
                planned_bytes += max(0, int(member.size or 0))
                if planned_bytes > MAX_EXTRACT_BYTES:
                    raise ValueError("[ouch-cli] TAR archive exceeds extraction size safety limit")
                clean_name = member.name[2:] if member.name.startswith("./") else member.name
                if not clean_name or clean_name == ".":
                    continue
                dest_path = assert_safe_archive_entry_path(clean_name, str(target_dir))
                if not force and member.isfile() and dest_path.exists():
                    raise FileExistsError(
                        f"[ouch-cli] Destination file already exists: {dest_path} (pass --force to overwrite)"
                    )
            total_written = 0
            for member in members:
                clean_name = member.name[2:] if member.name.startswith("./") else member.name
                if not clean_name or clean_name == ".":
                    continue
                dest_path = assert_safe_archive_entry_path(clean_name, str(target_dir))
                if member.isdir():
                    dest_path.mkdir(parents=True, exist_ok=True)
                elif member.isfile():
                    dest_path.parent.mkdir(parents=True, exist_ok=True)
                    src_fh = tf.extractfile(member)
                    if src_fh is not None:
                        with src_fh, dest_path.open("wb") as dst_fh:
                            while True:
                                chunk = src_fh.read(65536)
                                if not chunk:
                                    break
                                total_written += len(chunk)
                                if total_written > MAX_EXTRACT_BYTES:
                                    raise ValueError("[ouch-cli] TAR archive exceeded extraction byte limit")
                                dst_fh.write(chunk)
        items = len(list(target_dir.iterdir()))
        return f"Extracted {src_archive} into {target_dir} ({items} items in destination)"

    raise ValueError(f"Unsupported archive format: {src_archive}")


def main(argv: list[str] | None = None) -> int:
    app = SimpleCLI.newApp("ouch-cli", "1.0.0").setDescription(
        "Universal Archive Compressor & Decompressor (zip, tar, gz, bz2, xz)",
    )
    app.addFlagString("compress", "c", "", "Create compressed archive")
    app.addFlagString("extract", "x", "", "Extract compressed archive")
    app.addFlagString("decompress", "d", "", "Extract compressed archive (alias)")
    app.addFlagString("input", "i", "", "Source file or directory to compress")
    app.addFlagString("output", "o", ".", "Destination directory for extraction")
    app.addFlagBool("list", "l", False, "List archive contents without extracting")
    app.addFlagBool("force", "f", False, "Overwrite existing destination files")

    if not app.parseCli(argv):
        return 0

    compress_target = app.getFlagString("compress")
    decompress_target = app.getFlagString("extract") or app.getFlagString("decompress")
    pos = app.getPositionalArgs()
    input_path = app.getFlagString("input") or (pos[0] if pos else "")
    out_dir = app.getFlagString("output") or "."
    list_mode = app.getFlagBool("list")
    force_overwrite = app.getFlagBool("force")

    app.banner("Universal Archive Manager (ouch-cli)", "v1.0.0")

    if list_mode and (decompress_target or input_path):
        archive_path = Path(decompress_target or input_path).resolve()
        if not archive_path.exists():
            app.error(f"Archive not found: {archive_path}")
            return 1
        st = archive_path.stat()
        app.info(f"Listing archive: {archive_path} ({st.st_size} bytes)")
        try:
            _list_archive(archive_path)
            app.success(f"Archive verified ({st.st_size} bytes)")
            return 0
        except Exception as exc:
            app.error(f"Failed to list archive: {exc}")
            return 1

    if compress_target:
        dest_archive = Path(compress_target).resolve()
        src = Path(input_path).resolve() if input_path else None
        if src is None or not src.exists():
            app.error(f"Input source not found: {input_path or '(none specified)'}")
            return 1
        if not force_overwrite and dest_archive.exists():
            app.error(
                f"Output archive already exists: {dest_archive} (pass --force to overwrite)"
            )
            return 1
        if src.name.startswith("-"):
            app.error(f"Refusing source basename starting with '-': {src.name}")
            return 1
        try:
            msg = _compress_archive(src, dest_archive)
            app.success(msg)
            return 0
        except Exception as exc:
            app.error(f"Compression failed: {exc}")
            return 1

    if decompress_target:
        src_archive = Path(decompress_target).resolve()
        if not src_archive.exists():
            app.error(f"Archive not found: {src_archive}")
            return 1
        target_dir = Path(out_dir).resolve()
        try:
            msg = _extract_archive(src_archive, target_dir, force_overwrite)
            app.success(msg)
            return 0
        except Exception as exc:
            app.error(f"Extraction failed: {exc}")
            return 1

    app.info("Archive utility ready.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

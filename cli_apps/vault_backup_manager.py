#!/usr/bin/env python3
"""Vault Backup Manager CLI (`vault-backup`) — Authenticated AES-256-GCM Backups.

Creates, verifies, and restores `.vbkp` encrypted tar.gz archives using scrypt KDF
and authenticated AES-256-GCM encryption.
"""

from __future__ import annotations

import sys
from pathlib import Path

_REPO_ROOT = str(Path(__file__).resolve().parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

import gzip
import hashlib
import io
import os
import secrets
import tarfile
from typing import Any

from py_simplegui.filemanager.fm_crypto_vault_secrets import aes256_gcm_decrypt, aes256_gcm_encrypt
from py_simplegui.simplecli import SimpleCLI

VAULT_MAGIC = b"VBKP1"
SALT_BYTES = 16
IV_BYTES = 12
TAG_BYTES = 16


def _derive_vault_key(passphrase: str, salt: bytes) -> bytes:
    return hashlib.scrypt(passphrase.encode("utf-8"), salt=salt, n=16384, r=8, p=1, dklen=32)


def encrypt_vault_payload(plaintext: bytes, passphrase: str) -> bytes:
    """Encrypts raw archive bytes using `scrypt` key derivation and authenticated `AES-256-GCM`."""
    if not passphrase:
        raise ValueError("Vault encryption passphrase must not be empty")
    salt = secrets.token_bytes(SALT_BYTES)
    key = _derive_vault_key(passphrase, salt)
    iv, encrypted, auth_tag = aes256_gcm_encrypt(key, plaintext)
    return VAULT_MAGIC + salt + iv + auth_tag + encrypted


def decrypt_vault_payload(payload: bytes, passphrase: str) -> bytes:
    """Decrypts and authenticates a `VBKP1` `AES-256-GCM` backup payload."""
    if not passphrase:
        raise ValueError("Vault decryption passphrase must not be empty")
    header_len = len(VAULT_MAGIC) + SALT_BYTES + IV_BYTES + TAG_BYTES
    if len(payload) < header_len:
        raise ValueError("Truncated or invalid vault backup archive")
    if payload[: len(VAULT_MAGIC)] != VAULT_MAGIC:
        raise ValueError("Unrecognized vault backup header (expected VBKP1)")

    offset = len(VAULT_MAGIC)
    salt = payload[offset : offset + SALT_BYTES]
    offset += SALT_BYTES
    iv = payload[offset : offset + IV_BYTES]
    offset += IV_BYTES
    auth_tag = payload[offset : offset + TAG_BYTES]
    offset += TAG_BYTES
    ciphertext = payload[offset:]

    key = _derive_vault_key(passphrase, salt)
    return aes256_gcm_decrypt(key, iv, ciphertext, auth_tag)


def resolve_vault_passphrase(
    *,
    cli_key: str = "",
    key_stdin: bool = False,
    env: dict[str, str] | None = None,
) -> tuple[str, bool]:
    """Resolves the encryption passphrase from `VAULT_BACKUP_KEY` / `VAULT_KEY`, `--key-stdin`, or `--key`."""
    environ = env if env is not None else os.environ
    env_key = environ.get("VAULT_BACKUP_KEY") or environ.get("VAULT_KEY") or ""
    if env_key:
        return env_key, False
    if key_stdin:
        stdin_text = sys.stdin.read().rstrip("\r\n")
        if not stdin_text:
            raise ValueError("No passphrase received on stdin for --key-stdin")
        return stdin_text, False
    if cli_key:
        return cli_key, True
    raise ValueError("Missing encryption passphrase. Set VAULT_BACKUP_KEY (recommended), pass --key-stdin, or pass -k.")


def pack_tar_gz(src_path: Path) -> tuple[bytes, int]:
    """Packs a file or directory into a deterministic gzipped tar archive in memory."""
    resolved = src_path.resolve()
    buf = io.BytesIO()
    count = 0
    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0) as gz:
        with tarfile.open(fileobj=gz, mode="w") as tf:
            if resolved.is_file():
                tf.add(str(resolved), arcname=resolved.name, recursive=False)
                count = 1
            else:
                for root_str, dirs, files in os.walk(resolved, followlinks=False):
                    root_p = Path(root_str)
                    dirs[:] = sorted(d for d in dirs if not (root_p / d).is_symlink())
                    for d in dirs:
                        full_d = root_p / d
                        rel_d = full_d.relative_to(resolved).as_posix()
                        tf.add(str(full_d), arcname=rel_d, recursive=False)
                        count += 1
                    for f in sorted(files):
                        full_f = root_p / f
                        if full_f.is_symlink():
                            continue
                        rel_f = full_f.relative_to(resolved).as_posix()
                        tf.add(str(full_f), arcname=rel_f, recursive=False)
                        count += 1
    return buf.getvalue(), count


def unpack_tar_gz(tar_gz_bytes: bytes, dest_root: Path | None = None) -> tuple[int, list[str]]:
    """Validates and optionally extracts a gzipped tar archive safely."""
    restored_files = 0
    total_bytes = 0
    max_restore_bytes = 512 * 1024 * 1024
    max_restore_entries = 50_000
    member_names: list[str] = []
    dest_resolved = dest_root.resolve() if dest_root is not None else None
    if dest_resolved is not None:
        dest_resolved.mkdir(parents=True, exist_ok=True, mode=0o700)

    with gzip.GzipFile(fileobj=io.BytesIO(tar_gz_bytes), mode="rb") as gz:
        with tarfile.open(fileobj=gz, mode="r:") as tf:
            members = tf.getmembers()
            if len(members) > max_restore_entries:
                raise ValueError("Backup archive exceeds maximum entry limit")
            for member in members:
                normalized = member.name.replace("\\", "/").lstrip("./")
                if not normalized or normalized.startswith("/") or ".." in normalized.split("/"):
                    raise ValueError(f"Unsafe path in backup archive: {member.name}")
                if member.issym() or member.islnk() or member.isdev() or member.isfifo():
                    raise ValueError(f"Unsupported link/special entry in backup archive: {member.name}")
                total_bytes += max(0, int(member.size or 0))
                if total_bytes > max_restore_bytes:
                    raise ValueError("Backup archive exceeds 512 MiB extraction safety limit")
                member_names.append(normalized)
                if dest_resolved is None:
                    if member.isfile():
                        restored_files += 1
                    continue
                target = (dest_resolved / normalized).resolve()
                if target != dest_resolved and dest_resolved not in target.parents:
                    raise ValueError(f"Path escapes restore root: {member.name}")
                if member.isdir():
                    target.mkdir(parents=True, exist_ok=True)
                elif member.isfile():
                    target.parent.mkdir(parents=True, exist_ok=True)
                    src_f = tf.extractfile(member)
                    if src_f is not None:
                        data = src_f.read()
                        target.write_bytes(data)
                        if member.mode:
                            try:
                                os.chmod(target, member.mode & 0o777)
                            except OSError:
                                pass
                        restored_files += 1
    return restored_files, member_names


def build_vault_backup_app() -> SimpleCLI:
    app = SimpleCLI.newApp("vault-backup", "1.0.0").setDescription(
        "Encrypted Backup & Restore Manager (AES-256-GCM)"
    )
    app.addFlagString("file", "f", "", "Path to encrypted backup archive (.vbkp)")
    app.addFlagString("source", "s", "", "Source file or directory to back up")
    app.addFlagBool("restore", "r", False, "Restore encrypted backup archive")
    app.addFlagBool("verify", "v", False, "Verify encrypted backup archive integrity without extracting")
    app.addFlagString("out", "o", "", "Destination directory when restoring")
    app.addFlagBool("key-stdin", "", False, "Read encryption passphrase from stdin (recommended over --key)")
    app.addFlagString(
        "key",
        "k",
        "",
        "Passphrase (prefer VAULT_BACKUP_KEY env or --key-stdin to avoid ps exposure)",
    )
    return app


def main(argv: list[str] | None = None) -> int:
    raw = list(argv) if argv is not None else sys.argv[1:]
    mode_override: str | None = None
    if raw and raw[0].lower() in ("backup", "restore", "verify"):
        mode_override = raw[0].lower()
        raw = raw[1:]

    app = build_vault_backup_app()
    if not app.parseCli(raw):
        return 0

    app.banner("Vault Backup Manager", "v1.0.0 - Authenticated AES-256-GCM Backups")

    backup_file = app.getFlagString("file")
    pos_args = app.getPositionalArgs()
    source_path = app.getFlagString("source") or (pos_args[0] if pos_args else "")
    restore_mode = app.getFlagBool("restore") or mode_override == "restore"
    verify_mode = app.getFlagBool("verify") or mode_override == "verify"
    out_dir = app.getFlagString("out") or "."

    if not backup_file:
        app.error(
            "Backup archive path required: pass --file <archive.vbkp> "
            "(with --source <path> to create, --restore --out <dir> to restore, or --verify to check)."
        )
        return 1

    try:
        passphrase, used_cli_arg = resolve_vault_passphrase(
            cli_key=app.getFlagString("key"),
            key_stdin=app.getFlagBool("key-stdin"),
        )
        if used_cli_arg:
            app.warn("Passphrase supplied via --key CLI flag is visible in process listings; prefer VAULT_BACKUP_KEY or --key-stdin.")
    except Exception as exc:
        app.error(str(exc))
        return 1

    resolved_backup = Path(backup_file).expanduser().resolve()

    if verify_mode:
        if not resolved_backup.is_file():
            app.error(f"Backup file not found: {resolved_backup}")
            return 1
        try:
            encrypted = resolved_backup.read_bytes()
            tar_gz_bytes = decrypt_vault_payload(encrypted, passphrase)
            checksum = hashlib.sha256(tar_gz_bytes).hexdigest()
            file_count, members = unpack_tar_gz(tar_gz_bytes, dest_root=None)
            app.success(
                f"Verified {resolved_backup} ({len(members)} entry/entries, {file_count} file(s), SHA-256 {checksum[:16]}...)"
            )
            return 0
        except Exception as exc:
            app.error(f"Verification failed: {exc}")
            return 1

    if restore_mode:
        if not resolved_backup.is_file():
            app.error(f"Backup file not found: {resolved_backup}")
            return 1
        try:
            encrypted = resolved_backup.read_bytes()
            tar_gz_bytes = decrypt_vault_payload(encrypted, passphrase)
            dest_root = Path(out_dir).expanduser().resolve()
            restored_files, _ = unpack_tar_gz(tar_gz_bytes, dest_root=dest_root)
            app.success(f"Verified & restored {restored_files} file(s) into {dest_root}")
            return 0
        except Exception as exc:
            app.error(f"Restore failed: {exc}")
            return 1

    src = Path(source_path).expanduser().resolve() if source_path else None
    if not src or not src.exists():
        app.error(f"Source path not found: {source_path or '(pass --source <file_or_dir>)'}")
        return 1

    try:
        tar_gz, entry_count = pack_tar_gz(src)
        checksum = hashlib.sha256(tar_gz).hexdigest()
        encrypted = encrypt_vault_payload(tar_gz, passphrase)
        verified = decrypt_vault_payload(encrypted, passphrase)
        if hashlib.sha256(verified).hexdigest() != checksum:
            raise RuntimeError("Post-encryption integrity verification failed")

        resolved_backup.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = resolved_backup.with_name(f".{resolved_backup.name}.tmp-{os.getpid()}-{secrets.token_hex(6)}")
        fd = os.open(tmp_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            with os.fdopen(fd, "wb") as wf:
                wf.write(encrypted)
            os.replace(tmp_path, resolved_backup)
        except Exception:
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass
            raise
        app.success(
            f"Encrypted {entry_count} item(s) -> {resolved_backup} "
            f"({len(encrypted)} bytes, SHA-256 {checksum[:16]}...)"
        )
        return 0
    except Exception as exc:
        app.error(f"Backup failed: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

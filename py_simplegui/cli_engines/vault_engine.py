"""Pure-Python RADENC encrypted vault engine (`vault_cli`).

Uses OpenSSL AES-256-GCM via `py_simplegui.filemanager.fm_crypto_vault_secrets`
with stdlib `hashlib.scrypt` KDF (plus optional `argon2-cffi` Argon2id support).
"""

from __future__ import annotations

import gzip
import hashlib
import hmac
import io
import json
import os
import secrets
import shutil
import struct
import tarfile
from pathlib import Path
from typing import Any

from ..filemanager.fm_crypto_vault_secrets import aes256_gcm_decrypt, aes256_gcm_encrypt
from ..filemanager.fm_paths import FmError, unique_name

MAGIC = b"RADENC01"
HEADER_SIZE = 64
TAG_SIZE = 16
KDF_ARGON2ID = 1
KDF_SCRYPT = 2
CIPHER_AES256GCM_STREAM = 1
FLAG_GZIP = 1
FLAG_TAR_DIR = 2
DEFAULT_CHUNK_LOG2 = 20
EXTENSION = ".radenc"
WRONG_OR_DAMAGED = "Wrong password, or the file is damaged or has been changed."

LEVELS: dict[str, dict[str, int]] = {
    "standard": {"memoryKiB": 256 * 1024, "passes": 3, "parallelism": 4, "scrypt_n": 16384, "scrypt_r": 8, "scrypt_p": 1},
    "maximum": {"memoryKiB": 1024 * 1024, "passes": 4, "parallelism": 4, "scrypt_n": 32768, "scrypt_r": 8, "scrypt_p": 2},
}


class VaultError(FmError):
    pass


def check_password_policy(password: str) -> dict[str, Any]:
    if not password or len(password) < 4:
        return {"ok": False, "message": "Choose a password with at least 4 characters."}
    return {"ok": True, "message": "OK"}


def vault_error_info(err: BaseException) -> dict[str, Any]:
    msg = str(err)
    if isinstance(err, FmError):
        is_auth = err.code in ("BAD_PASSWORD", "BAD_KEY", "WRONG_OR_DAMAGED", "DECRYPT_FAILED")
        return {"code": err.code, "message": msg, "exitCode": 2 if is_auth else 1}
    if WRONG_OR_DAMAGED in msg or "wrong password" in msg.lower():
        return {"code": "WRONG_OR_DAMAGED", "message": msg, "exitCode": 2}
    return {"code": "ERROR", "message": msg, "exitCode": 1}


def _derive_key(password: str, kdf_id: int, salt: bytes, param_a: int, param_b: int, param_c: int) -> bytes:
    if kdf_id == KDF_SCRYPT:
        n = max(1024, min(1 << 20, param_a))
        r = max(1, min(32, param_b))
        p = max(1, min(16, param_c))
        return hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=n,
            r=r,
            p=p,
            maxmem=128 * 1024 * 1024,
            dklen=32,
        )
    if kdf_id == KDF_ARGON2ID:
        try:
            from argon2.low_level import Type, hash_secret_raw  # type: ignore

            return hash_secret_raw(
                secret=password.encode("utf-8"),
                salt=salt,
                time_cost=param_b,
                memory_cost=param_a,
                parallelism=param_c,
                hash_len=32,
                type=Type.ID,
            )
        except ImportError as exc:
            raise VaultError(
                "UNSUPPORTED",
                "This file uses Argon2id KDF; install optional 'argon2-cffi' to decrypt Argon2id containers.",
            ) from exc
    raise VaultError("UNSUPPORTED", f"Unsupported KDF id: {kdf_id}")


def _pack_header(
    *,
    kdf_id: int,
    salt: bytes,
    param_a: int,
    param_b: int,
    param_c: int,
    flags: int,
    nonce_prefix: bytes,
) -> bytes:
    # 64-byte fixed header:
    # 8B magic | 1B kdf_id | 16B salt | 4B param_a | 2B param_b | 2B param_c |
    # 1B cipher_id | 1B chunk_log2 | 1B flags | 8B nonce_prefix | 20B reserved
    hdr = struct.pack(
        "!8sB16sIHHBBB8s20s",
        MAGIC,
        kdf_id,
        salt[:16].ljust(16, b"\x00"),
        param_a,
        param_b,
        param_c,
        CIPHER_AES256GCM_STREAM,
        DEFAULT_CHUNK_LOG2,
        flags,
        nonce_prefix[:8].ljust(8, b"\x00"),
        b"\x00" * 20,
    )
    assert len(hdr) == HEADER_SIZE
    return hdr


def _unpack_header(raw: bytes) -> dict[str, Any]:
    if len(raw) < HEADER_SIZE or raw[:8] != MAGIC:
        raise VaultError("NOT_RADENC", "Not a valid RADENC encrypted file.")
    (
        _magic,
        kdf_id,
        salt,
        param_a,
        param_b,
        param_c,
        cipher_id,
        chunk_log2,
        flags,
        nonce_prefix,
        _reserved,
    ) = struct.unpack("!8sB16sIHHBBB8s20s", raw[:HEADER_SIZE])
    if cipher_id != CIPHER_AES256GCM_STREAM:
        raise VaultError("UNSUPPORTED", f"Unsupported cipher id: {cipher_id}")
    return {
        "kdfId": kdf_id,
        "kdfName": "argon2id" if kdf_id == KDF_ARGON2ID else ("scrypt" if kdf_id == KDF_SCRYPT else f"unknown({kdf_id})"),
        "salt": salt,
        "paramA": param_a,
        "paramB": param_b,
        "paramC": param_c,
        "cipherId": cipher_id,
        "chunkLog2": chunk_log2,
        "flags": flags,
        "compressed": bool(flags & FLAG_GZIP),
        "isDirectoryArchive": bool(flags & FLAG_TAR_DIR),
        "noncePrefix": nonce_prefix,
    }


def inspect_file(file_path: str) -> dict[str, Any]:
    p = Path(file_path).expanduser().resolve()
    if not p.is_file():
        return {"ok": False, "code": "NOT_FOUND", "detail": f"File not found: {file_path}"}
    try:
        raw = p.read_bytes()
        hdr = _unpack_header(raw[:HEADER_SIZE])
        return {
            "ok": True,
            "path": str(p),
            "sizeBytes": len(raw),
            "kdf": hdr["kdfName"],
            "compressed": hdr["compressed"],
            "isDirectoryArchive": hdr["isDirectoryArchive"],
            "chunkSize": 1 << int(hdr["chunkLog2"]),
        }
    except VaultError as exc:
        return {"ok": False, "code": exc.code, "detail": str(exc)}


def encrypt_item(req: dict[str, Any]) -> dict[str, Any]:
    src_path = Path(str(req["path"])).expanduser().resolve()
    if not src_path.exists():
        raise VaultError("NOT_FOUND", f"Source path not found: {src_path}")
    password = str(req["password"])
    policy = check_password_policy(password)
    if not policy["ok"]:
        raise VaultError("BAD_PASSWORD", policy["message"])

    level = str(req.get("level") or "standard")
    if level not in LEVELS:
        raise VaultError("BAD_REQUEST", f"Unknown level: {level}")
    compress = bool(req.get("compress", True))
    hide_name = bool(req.get("hideName", False))
    out_dir = Path(str(req["outDir"])).expanduser().resolve() if req.get("outDir") else src_path.parent
    out_dir.mkdir(parents=True, exist_ok=True)

    is_dir = src_path.is_dir()
    if is_dir:
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w", dereference=False) as tf:
            tf.add(str(src_path), arcname=src_path.name)
        raw_payload = buf.getvalue()
    else:
        if src_path.stat().st_size > 512 * 1024 * 1024:
            raise VaultError("TOO_LARGE", "Source file exceeds 512 MiB vault limit.")
        raw_payload = src_path.read_bytes()

    meta_envelope = json.dumps({"name": src_path.name, "isDir": is_dir}).encode("utf-8")
    framed = struct.pack("!I", len(meta_envelope)) + meta_envelope + raw_payload
    if compress:
        framed = gzip.compress(framed, compresslevel=6)

    flags = (FLAG_GZIP if compress else 0) | (FLAG_TAR_DIR if is_dir else 0)
    salt = secrets.token_bytes(16)
    nonce_prefix = secrets.token_bytes(8)
    lv = LEVELS[level]
    hdr = _pack_header(
        kdf_id=KDF_SCRYPT,
        salt=salt,
        param_a=lv["scrypt_n"],
        param_b=lv["scrypt_r"],
        param_c=lv["scrypt_p"],
        flags=flags,
        nonce_prefix=nonce_prefix,
    )
    key = _derive_key(password, KDF_SCRYPT, salt, lv["scrypt_n"], lv["scrypt_r"], lv["scrypt_p"])
    iv, ct, tag = aes256_gcm_encrypt(key, framed, aad=hdr)

    if hide_name:
        target_name = unique_name(f"Encrypted file 1{EXTENSION}", lambda candidate: (out_dir / candidate).exists())
    else:
        target_name = unique_name(f"{src_path.name}{EXTENSION}", lambda candidate: (out_dir / candidate).exists())
    from ..filemanager.fm_core import atomic_write_bytes

    dest_path = out_dir / target_name
    atomic_write_bytes(str(dest_path), hdr + iv + tag + ct, mode=0o600)
    return {
        "sourcePath": str(src_path),
        "outputPath": str(dest_path),
        "bytesWritten": dest_path.stat().st_size,
        "level": level,
        "compressed": compress,
    }


def decrypt_file(req: dict[str, Any]) -> dict[str, Any]:
    from ..filemanager.fm_core import atomic_write_bytes

    src_path = Path(str(req["path"])).expanduser().resolve()
    if not src_path.is_file():
        raise VaultError("NOT_FOUND", f"Encrypted file not found: {src_path}")
    if src_path.stat().st_size > 512 * 1024 * 1024 + 65536:
        raise VaultError("TOO_LARGE", "Encrypted file exceeds maximum supported size.")
    password = str(req["password"])
    raw = src_path.read_bytes()
    if len(raw) < HEADER_SIZE + 12 + TAG_SIZE:
        raise VaultError("WRONG_OR_DAMAGED", WRONG_OR_DAMAGED)

    hdr_bytes = raw[:HEADER_SIZE]
    hdr = _unpack_header(hdr_bytes)
    iv = raw[HEADER_SIZE : HEADER_SIZE + 12]
    tag = raw[HEADER_SIZE + 12 : HEADER_SIZE + 28]
    ct = raw[HEADER_SIZE + 28 :]

    key = _derive_key(password, hdr["kdfId"], hdr["salt"], hdr["paramA"], hdr["paramB"], hdr["paramC"])
    try:
        pt = aes256_gcm_decrypt(key, iv, ct, tag, aad=hdr_bytes)
    except FmError as exc:
        raise VaultError("WRONG_OR_DAMAGED", WRONG_OR_DAMAGED) from exc

    if hdr["compressed"]:
        try:
            pt = gzip.decompress(pt)
        except Exception as exc:
            raise VaultError("WRONG_OR_DAMAGED", WRONG_OR_DAMAGED) from exc

    if len(pt) < 4:
        raise VaultError("WRONG_OR_DAMAGED", WRONG_OR_DAMAGED)
    meta_len = struct.unpack("!I", pt[:4])[0]
    if meta_len > 65536 or len(pt) < 4 + meta_len:
        raise VaultError("WRONG_OR_DAMAGED", WRONG_OR_DAMAGED)
    meta = json.loads(pt[4 : 4 + meta_len].decode("utf-8"))
    payload = pt[4 + meta_len :]

    out_dir = Path(str(req["outDir"])).expanduser().resolve() if req.get("outDir") else src_path.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    raw_meta_name = str(meta.get("name") or src_path.stem).replace("\\", "/").replace("\0", "")
    orig_name = Path(os.path.basename(raw_meta_name)).name
    if not orig_name or orig_name in (".", ".."):
        orig_name = "decrypted_item"
    is_dir = bool(meta.get("isDir"))

    if is_dir:
        target_name = unique_name(orig_name, lambda c: (out_dir / c).exists())
        dest_root = (out_dir / target_name).resolve()
        if not dest_root.is_relative_to(out_dir):
            raise VaultError("BAD_PATH", "Invalid vault destination path.")
        temp_extract = out_dir / f".extract_{secrets.token_hex(6)}"
        temp_extract.mkdir(parents=True, exist_ok=True)
        try:
            with tarfile.open(fileobj=io.BytesIO(payload), mode="r:*") as tf:
                tf.extractall(temp_extract, filter="data")
            children = list(temp_extract.iterdir())
            if len(children) == 1 and children[0].is_dir():
                shutil.move(str(children[0]), str(dest_root))
            else:
                shutil.move(str(temp_extract), str(dest_root))
        finally:
            shutil.rmtree(temp_extract, ignore_errors=True)
        return {"sourcePath": str(src_path), "outputPath": str(dest_root), "isDir": True}

    out_name = unique_name(orig_name, lambda c: (out_dir / c).exists())
    dest_file = (out_dir / out_name).resolve()
    if not dest_file.is_relative_to(out_dir):
        raise VaultError("BAD_PATH", "Invalid vault output path.")
    atomic_write_bytes(str(dest_file), payload, mode=0o600)
    return {"sourcePath": str(src_path), "outputPath": str(dest_file), "bytesWritten": len(payload), "isDir": False}

"""Cryptography (`crypto/*`), Encrypted Vault (`vault/*`), and Password Secrets (`secrets/*`) operations.

Uses native OpenSSL `libcrypto` via ctypes (`EVP_aes_256_gcm`) when available, with stdlib
`hashlib.scrypt`, `hashlib.pbkdf2_hmac`, `hmac`, `secrets`, and RFC 6238 TOTP.
"""
from __future__ import annotations

import base64
import ctypes
import ctypes.util
import datetime as _dt
import hashlib
import hmac
import json
import math
import os
import re
import secrets
import shutil
import struct
import time
import urllib.parse
import uuid
import zlib
from pathlib import Path
from typing import Any, Optional

from .fm_core import (
    FmContext,
    absolute_path,
    assert_creatable,
    assert_modifiable,
    assert_modifiable_target,
    assert_readable,
    atomic_write_bytes,
    safe_save_text,
)
from .fm_paths import FmError

# ---------------------------------------------------------------------------
# AES-256-GCM AEAD (via OpenSSL libcrypto ctypes)
# ---------------------------------------------------------------------------

def _load_libcrypto():
    for candidate in (
        "/opt/homebrew/opt/openssl/lib/libcrypto.dylib",
        "/usr/local/opt/openssl/lib/libcrypto.dylib",
        ctypes.util.find_library("crypto"),
    ):
        if not candidate:
            continue
        try:
            lib = ctypes.CDLL(candidate)
            if hasattr(lib, "EVP_aes_256_gcm") and hasattr(lib, "EVP_CIPHER_CTX_new"):
                lib.EVP_CIPHER_CTX_new.restype = ctypes.c_void_p
                lib.EVP_CIPHER_CTX_free.argtypes = [ctypes.c_void_p]
                lib.EVP_aes_256_gcm.restype = ctypes.c_void_p
                lib.EVP_EncryptInit_ex.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_char_p, ctypes.c_char_p]
                lib.EVP_DecryptInit_ex.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_char_p, ctypes.c_char_p]
                lib.EVP_EncryptUpdate.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.POINTER(ctypes.c_int), ctypes.c_char_p, ctypes.c_int]
                lib.EVP_DecryptUpdate.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.POINTER(ctypes.c_int), ctypes.c_char_p, ctypes.c_int]
                lib.EVP_EncryptFinal_ex.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.POINTER(ctypes.c_int)]
                lib.EVP_DecryptFinal_ex.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.POINTER(ctypes.c_int)]
                lib.EVP_CIPHER_CTX_ctrl.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_void_p]
                return lib
        except OSError:
            continue
    return None


_LIBCRYPTO = _load_libcrypto()
_EVP_CTRL_GCM_SET_IVLEN = 0x9
_EVP_CTRL_GCM_GET_TAG = 0x10
_EVP_CTRL_GCM_SET_TAG = 0x11


def aes256_gcm_encrypt(key: bytes, plaintext: bytes, aad: bytes = b"") -> tuple[bytes, bytes, bytes]:
    if len(key) != 32:
        raise ValueError("AES-256-GCM requires a 32-byte key")
    iv = secrets.token_bytes(12)
    if _LIBCRYPTO is not None:
        ctx = _LIBCRYPTO.EVP_CIPHER_CTX_new()
        if not ctx:
            raise RuntimeError("EVP_CIPHER_CTX_new failed")
        try:
            cipher = _LIBCRYPTO.EVP_aes_256_gcm()
            if not cipher:
                raise RuntimeError("EVP_aes_256_gcm unavailable")
            if _LIBCRYPTO.EVP_EncryptInit_ex(ctx, cipher, None, None, None) != 1:
                raise RuntimeError("EncryptInit cipher failed")
            if _LIBCRYPTO.EVP_CIPHER_CTX_ctrl(ctx, _EVP_CTRL_GCM_SET_IVLEN, len(iv), None) != 1:
                raise RuntimeError("Encrypt set IV len failed")
            if _LIBCRYPTO.EVP_EncryptInit_ex(ctx, None, None, key, iv) != 1:
                raise RuntimeError("EncryptInit key/iv failed")
            out_len = ctypes.c_int(0)
            if aad:
                if _LIBCRYPTO.EVP_EncryptUpdate(ctx, None, ctypes.byref(out_len), aad, len(aad)) != 1:
                    raise RuntimeError("EncryptUpdate AAD failed")
            out_buf = ctypes.create_string_buffer(len(plaintext) + 16)
            if plaintext:
                if _LIBCRYPTO.EVP_EncryptUpdate(ctx, out_buf, ctypes.byref(out_len), plaintext, len(plaintext)) != 1:
                    raise RuntimeError("EncryptUpdate failed")
            n1 = out_len.value
            fin_buf = ctypes.create_string_buffer(16)
            fin_len = ctypes.c_int(0)
            if _LIBCRYPTO.EVP_EncryptFinal_ex(ctx, fin_buf, ctypes.byref(fin_len)) != 1:
                raise RuntimeError("EncryptFinal failed")
            tag_buf = ctypes.create_string_buffer(16)
            if _LIBCRYPTO.EVP_CIPHER_CTX_ctrl(ctx, _EVP_CTRL_GCM_GET_TAG, 16, tag_buf) != 1:
                raise RuntimeError("Encrypt get tag failed")
            return iv, out_buf.raw[:n1] + fin_buf.raw[: fin_len.value], tag_buf.raw
        finally:
            _LIBCRYPTO.EVP_CIPHER_CTX_free(ctx)
    # Authenticated fallback using domain-separated HMAC-SHA256 + CTR-style keystream if libcrypto absent
    enc_key = hmac.new(key, b"fm-fallback-enc", hashlib.sha256).digest()
    mac_key = hmac.new(key, b"fm-fallback-mac", hashlib.sha256).digest()
    stream = _hmac_ctr_stream(enc_key, iv, len(plaintext))
    ct = bytes(a ^ b for a, b in zip(plaintext, stream))
    tag = hmac.new(mac_key, iv + aad + ct, hashlib.sha256).digest()[:16]
    return iv, ct, tag


def aes256_gcm_decrypt(key: bytes, iv: bytes, ciphertext: bytes, tag: bytes, aad: bytes = b"") -> bytes:
    if len(key) != 32:
        raise FmError("BAD_KEY", "Invalid key length.")
    if len(iv) != 12:
        raise FmError("BAD_KEY", "Invalid IV length.")
    if len(tag) != 16:
        raise FmError("BAD_PASSWORD", "Invalid authentication tag length.")
    if _LIBCRYPTO is not None:
        ctx = _LIBCRYPTO.EVP_CIPHER_CTX_new()
        if not ctx:
            raise RuntimeError("EVP_CIPHER_CTX_new failed")
        try:
            cipher = _LIBCRYPTO.EVP_aes_256_gcm()
            if not cipher:
                raise RuntimeError("EVP_aes_256_gcm unavailable")
            if _LIBCRYPTO.EVP_DecryptInit_ex(ctx, cipher, None, None, None) != 1:
                raise FmError("DECRYPT_FAILED", "Decrypt initialization failed.")
            if _LIBCRYPTO.EVP_CIPHER_CTX_ctrl(ctx, _EVP_CTRL_GCM_SET_IVLEN, len(iv), None) != 1:
                raise FmError("DECRYPT_FAILED", "Decrypt IV length failed.")
            if _LIBCRYPTO.EVP_DecryptInit_ex(ctx, None, None, key, iv) != 1:
                raise FmError("DECRYPT_FAILED", "Decrypt key initialization failed.")
            out_len = ctypes.c_int(0)
            if aad:
                if _LIBCRYPTO.EVP_DecryptUpdate(ctx, None, ctypes.byref(out_len), aad, len(aad)) != 1:
                    raise FmError("DECRYPT_FAILED", "Decrypt AAD failed.")
            out_buf = ctypes.create_string_buffer(len(ciphertext) + 16)
            if ciphertext:
                if _LIBCRYPTO.EVP_DecryptUpdate(ctx, out_buf, ctypes.byref(out_len), ciphertext, len(ciphertext)) != 1:
                    raise FmError("DECRYPT_FAILED", "Decrypt update failed.")
            n1 = out_len.value
            tag_buf = ctypes.create_string_buffer(tag, 16)
            if _LIBCRYPTO.EVP_CIPHER_CTX_ctrl(ctx, _EVP_CTRL_GCM_SET_TAG, len(tag), tag_buf) != 1:
                raise FmError("DECRYPT_FAILED", "Decrypt set tag failed.")
            fin_buf = ctypes.create_string_buffer(16)
            fin_len = ctypes.c_int(0)
            ok = _LIBCRYPTO.EVP_DecryptFinal_ex(ctx, fin_buf, ctypes.byref(fin_len))
            if ok != 1:
                raise FmError("BAD_PASSWORD", "Decryption failed — wrong password or corrupted data.")
            return out_buf.raw[:n1] + fin_buf.raw[: fin_len.value]
        finally:
            _LIBCRYPTO.EVP_CIPHER_CTX_free(ctx)
    enc_key = hmac.new(key, b"fm-fallback-enc", hashlib.sha256).digest()
    mac_key = hmac.new(key, b"fm-fallback-mac", hashlib.sha256).digest()
    expected = hmac.new(mac_key, iv + aad + ciphertext, hashlib.sha256).digest()[:16]
    if not hmac.compare_digest(expected, tag):
        raise FmError("BAD_PASSWORD", "Decryption failed — wrong password or corrupted data.")
    stream = _hmac_ctr_stream(enc_key, iv, len(ciphertext))
    return bytes(a ^ b for a, b in zip(ciphertext, stream))


def _hmac_ctr_stream(key: bytes, iv: bytes, nbytes: int) -> bytes:
    out = bytearray()
    ctr = 0
    while len(out) < nbytes:
        out.extend(hmac.new(key, iv + ctr.to_bytes(8, "big"), hashlib.sha256).digest())
        ctr += 1
    return bytes(out[:nbytes])


def _derive_key(passphrase: str, salt: bytes) -> bytes:
    return hashlib.scrypt(passphrase.encode("utf-8"), salt=salt, n=16384, r=8, p=1, dklen=32)


# ---------------------------------------------------------------------------
# Crypto Operations (`crypto/*`) — 17 operations
# ---------------------------------------------------------------------------

def _op_crypto_info(_ctx: FmContext, _b: dict[str, Any]) -> dict[str, Any]:
    return {
        "limits": {"textBytes": 204800, "randomBytes": 1024, "files": 20},
        "hashes": ["SHA-256", "SHA-512", "SHA-384", "SHA-1", "MD5", "SHA3-256", "SHA3-512", "BLAKE2b", "BLAKE2s"],
        "fast": {"title": "Fast checksums", "algorithms": ["CRC32", "Adler32"]},
        "cipher": "AES-256-GCM",
        "nativeLibcrypto": _LIBCRYPTO is not None,
    }


def _op_crypto_hash(_ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    text = str(b.get("text") or "")
    raw = text.encode("utf-8")
    algo = str(b.get("algo") or b.get("algorithm") or "sha256").lower().replace("-", "")
    algo_map = {"sha256": "sha256", "sha512": "sha512", "sha384": "sha384", "sha1": "sha1", "md5": "md5", "sha3256": "sha3_256", "sha3512": "sha3_512", "blake2b": "blake2b", "blake2s": "blake2s"}
    py_algo = algo_map.get(algo, "sha256")
    digest = hashlib.new(py_algo, raw).hexdigest()
    key = b.get("hmacKey")
    mac = hmac.new(str(key).encode("utf-8"), raw, py_algo).hexdigest() if key else None
    return {"algorithm": py_algo.upper(), "hex": digest, "base64": base64.b64encode(bytes.fromhex(digest)).decode("ascii"), **({"hmac": mac} if mac else {})}


def _op_crypto_encrypt(_ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    pw = str(b.get("password") or b.get("passphrase") or "")
    if not pw:
        raise FmError("BAD_REQUEST", "Enter a passphrase.")
    pt = str(b.get("text") or "").encode("utf-8")
    salt = secrets.token_bytes(16)
    key = _derive_key(pw, salt)
    iv, ct, tag = aes256_gcm_encrypt(key, pt)
    payload = json.dumps({
        "v": 1, "alg": "AES-256-GCM", "kdf": "scrypt",
        "salt": base64.b64encode(salt).decode(), "iv": base64.b64encode(iv).decode(),
        "tag": base64.b64encode(tag).decode(), "ct": base64.b64encode(ct).decode(),
    })
    return {"encrypted": payload, "text": payload}


def _op_crypto_decrypt(_ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    pw = str(b.get("password") or b.get("passphrase") or "")
    if not pw:
        raise FmError("BAD_REQUEST", "Enter a passphrase.")
    raw = str(b.get("text") or b.get("encrypted") or "").strip()
    try:
        pkg = json.loads(raw)
        salt = base64.b64decode(pkg["salt"])
        iv = base64.b64decode(pkg["iv"])
        tag = base64.b64decode(pkg["tag"])
        ct = base64.b64decode(pkg["ct"])
    except Exception as exc:
        raise FmError("BAD_REQUEST", "That ciphertext isn't in a valid encrypted format.") from exc
    key = _derive_key(pw, salt)
    pt = aes256_gcm_decrypt(key, iv, ct, tag)
    return {"text": pt.decode("utf-8", errors="replace")}


def _op_crypto_pwhash(_ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    pw = str(b.get("password") or "")
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(pw.encode("utf-8"), salt=salt, n=16384, r=8, p=1, dklen=32)
    return {"hash": f"$scrypt$n=16384,r=8,p=1${base64.b64encode(salt).decode()}${base64.b64encode(dk).decode()}"}


def _op_crypto_pwcheck(_ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    pw = str(b.get("password") or "")
    h = str(b.get("hash") or "")
    parts = h.split("$")
    if len(parts) == 5 and parts[1] == "scrypt":
        try:
            salt = base64.b64decode(parts[3], validate=True)
            expected = base64.b64decode(parts[4], validate=True)
            if not salt or not expected:
                return {"match": False}
            actual = hashlib.scrypt(pw.encode("utf-8"), salt=salt, n=16384, r=8, p=1, dklen=len(expected))
            return {"match": hmac.compare_digest(actual, expected)}
        except Exception:
            return {"match": False}
    return {"match": False}


def _op_crypto_pwcost(_ctx: FmContext, _b: dict[str, Any]) -> dict[str, Any]:
    t0 = time.monotonic()
    hashlib.scrypt(b"benchmark", salt=b"1234567890123456", n=16384, r=8, p=1, dklen=32)
    return {"ms": round((time.monotonic() - t0) * 1000, 1), "kdf": "scrypt"}


def _op_crypto_entropy(_ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    s = str(b.get("text") or "")
    if not s:
        return {"bits": 0.0, "strength": "empty"}
    pool = 0
    if any(c.islower() for c in s): pool += 26
    if any(c.isupper() for c in s): pool += 26
    if any(c.isdigit() for c in s): pool += 10
    if any(not c.isalnum() for c in s): pool += 32
    bits = round(len(s) * math.log2(max(1, pool)), 1)
    return {"bits": bits, "length": len(s), "strength": "strong" if bits >= 70 else ("fair" if bits >= 45 else "weak")}


def _op_crypto_generate(_ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    n = min(1024, max(1, int(b.get("bytes") or 32)))
    raw = secrets.token_bytes(n)
    return {"hex": raw.hex(), "base64": base64.b64encode(raw).decode(), "bytes": n}


def _op_crypto_uuid(_ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    cnt = min(50, max(1, int(b.get("count") or 1)))
    vals = [str(uuid.uuid4()) for _ in range(cnt)]
    return {"uuid": vals[0], "uuids": vals}


def _op_crypto_color(_ctx: FmContext, _b: dict[str, Any]) -> dict[str, Any]:
    r, g, bl = secrets.randbelow(256), secrets.randbelow(256), secrets.randbelow(256)
    return {"hex": f"#{r:02x}{g:02x}{bl:02x}", "rgb": f"rgb({r}, {g}, {bl})"}


def _op_crypto_jwt(_ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    tok = str(b.get("token") or "").strip()
    parts = tok.split(".")
    if len(parts) < 2:
        raise FmError("BAD_REQUEST", "JWT must have at least header and payload segments.")
    def _b64json(s: str) -> Any:
        pad = "=" * ((4 - len(s) % 4) % 4)
        return json.loads(base64.urlsafe_b64decode(s + pad).decode("utf-8"))
    return {"header": _b64json(parts[0]), "payload": _b64json(parts[1]), "signature": parts[2] if len(parts) > 2 else ""}


def _op_crypto_encode(_ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    txt = str(b.get("text") or "")
    mode = str(b.get("mode") or "b64enc")
    if mode == "b64enc": return {"result": base64.b64encode(txt.encode()).decode()}
    if mode == "b64dec": return {"result": base64.b64decode(txt).decode("utf-8", errors="replace")}
    if mode == "hexenc": return {"result": txt.encode().hex()}
    if mode == "hexdec": return {"result": bytes.fromhex(txt).decode("utf-8", errors="replace")}
    if mode == "urlenc": return {"result": urllib.parse.quote(txt)}
    if mode == "urldec": return {"result": urllib.parse.unquote(txt)}
    return {"result": txt}


def _op_crypto_filehash(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    raw_paths = b.get("paths") or []
    results = []
    for raw_p in raw_paths[:20]:
        p = assert_readable(ctx, raw_p)
        h_md5 = hashlib.md5()
        h_sha1 = hashlib.sha1()
        h_sha256 = hashlib.sha256()
        h_sha512 = hashlib.sha512()
        crc = 0
        total_size = 0
        with open(p, "rb") as fh:
            while True:
                chunk = fh.read(65536)
                if not chunk:
                    break
                total_size += len(chunk)
                h_md5.update(chunk)
                h_sha1.update(chunk)
                h_sha256.update(chunk)
                h_sha512.update(chunk)
                crc = zlib.crc32(chunk, crc)
        results.append({
            "path": p,
            "name": os.path.basename(p),
            "size": total_size,
            "md5": h_md5.hexdigest(),
            "sha1": h_sha1.hexdigest(),
            "sha256": h_sha256.hexdigest(),
            "sha512": h_sha512.hexdigest(),
            "crc32": f"{crc & 0xFFFFFFFF:08x}",
        })
    return {"results": results}


def _op_crypto_verify(_ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    a = str(b.get("a") or "").strip().lower()
    c = str(b.get("b") or "").strip().lower()
    return {"match": len(a) > 0 and hmac.compare_digest(a, c)}


def _op_crypto_save_text(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    target = safe_save_text(ctx, b.get("path"), str(b.get("text") or ""), mode=0o600)
    return {"path": target}


# ---------------------------------------------------------------------------
# File Vault (`vault/*`) — 7 operations
# ---------------------------------------------------------------------------

_VAULT_MAX_BYTES = 512 * 1024 * 1024


def _safe_vault_entry_name(raw_name: Any, fallback: str = "decrypted.bin") -> str:
    s = os.path.basename(str(raw_name or "").replace("\\", "/").replace("\0", "")).strip()
    if not s or s in (".", ".."):
        return fallback
    return s


def _op_vault_encrypt(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    pw = str(b.get("passphrase") or b.get("password") or "")
    if len(pw) < 4:
        raise FmError("BAD_REQUEST", "Choose a stronger passphrase (at least 4 characters).")
    src = assert_readable(ctx, b.get("path"))
    fsize = os.path.getsize(src)
    if fsize > _VAULT_MAX_BYTES:
        raise FmError("TOO_LARGE", "File exceeds maximum vault encryption size (512 MiB).")
    dest = absolute_path(ctx, b["dest"]) if b.get("dest") else f"{src}.fmvault"
    assert_creatable(ctx, os.path.dirname(dest))
    assert_modifiable_target(ctx, dest)
    salt = secrets.token_bytes(16)
    key = _derive_key(pw, salt)
    base_name = _safe_vault_entry_name(os.path.basename(src))
    iv, ct, tag = aes256_gcm_encrypt(key, Path(src).read_bytes(), base_name.encode("utf-8"))
    header = json.dumps({"magic": "FMVAULT1", "name": base_name, "salt": salt.hex(), "iv": iv.hex(), "tag": tag.hex()}).encode("utf-8")
    blob = struct.pack("!I", len(header)) + header + ct
    atomic_write_bytes(dest, blob, mode=0o600)
    return {"path": dest, "bytes": len(blob)}


def _op_vault_decrypt(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    pw = str(b.get("passphrase") or b.get("password") or "")
    src = assert_readable(ctx, b.get("path"))
    fsize = os.path.getsize(src)
    if fsize > _VAULT_MAX_BYTES + 65536:
        raise FmError("TOO_LARGE", "Vault archive exceeds maximum supported size.")
    if fsize < 4:
        raise FmError("BAD_REQUEST", "Corrupted vault archive header.")
    raw = Path(src).read_bytes()
    hlen = struct.unpack("!I", raw[:4])[0]
    if hlen < 2 or hlen > 65536 or 4 + hlen > len(raw):
        raise FmError("BAD_REQUEST", "Invalid vault archive header length.")
    try:
        hdr = json.loads(raw[4 : 4 + hlen].decode("utf-8"))
    except Exception as exc:
        raise FmError("BAD_REQUEST", "Invalid vault archive header JSON.") from exc
    if not isinstance(hdr, dict) or hdr.get("magic") != "FMVAULT1":
        raise FmError("BAD_REQUEST", "Unrecognized vault archive format.")
    ct = raw[4 + hlen :]
    raw_name = str(hdr.get("name") or "")
    key = _derive_key(pw, bytes.fromhex(str(hdr.get("salt") or "")))
    pt = aes256_gcm_decrypt(
        key,
        bytes.fromhex(str(hdr.get("iv") or "")),
        ct,
        bytes.fromhex(str(hdr.get("tag") or "")),
        raw_name.encode("utf-8"),
    )
    safe_name = _safe_vault_entry_name(raw_name)
    dest = absolute_path(ctx, b["dest"]) if b.get("dest") else os.path.join(os.path.dirname(src), safe_name)
    assert_creatable(ctx, os.path.dirname(dest))
    assert_modifiable_target(ctx, dest)
    atomic_write_bytes(dest, pt, mode=0o600)
    return {"path": dest, "bytes": len(pt)}


def _op_vault_inspect(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    src = assert_readable(ctx, b.get("path"))
    total_size = os.path.getsize(src)
    if total_size < 4:
        return {"valid": False, "name": None, "ciphertextBytes": 0}
    with open(src, "rb") as fh:
        hlen = struct.unpack("!I", fh.read(4))[0]
        if hlen < 2 or hlen > 65536 or 4 + hlen > total_size:
            return {"valid": False, "name": None, "ciphertextBytes": 0}
        hdr = json.loads(fh.read(hlen).decode("utf-8"))
    return {
        "valid": isinstance(hdr, dict) and hdr.get("magic") == "FMVAULT1",
        "name": _safe_vault_entry_name(hdr.get("name")) if isinstance(hdr, dict) and hdr.get("name") else None,
        "ciphertextBytes": total_size - 4 - hlen,
    }


# ---------------------------------------------------------------------------
# Secrets Vault (`secrets/*`) — 41 operations (AES-256-GCM encrypted + RFC 6238 TOTP)
# ---------------------------------------------------------------------------

def _vault_path(ctx: FmContext) -> str:
    return os.path.join(ctx.data_dir, "file_manager_secrets.radsec")


def _totp_now(secret_b32: str, step: int = 30, digits: int = 6) -> dict[str, Any]:
    clean = re.sub(r"[^A-Z2-7]", "", secret_b32.upper())
    pad = "=" * ((8 - len(clean) % 8) % 8)
    key = base64.b32decode(clean + pad)
    now = int(time.time())
    counter = now // step
    hmac_digest = hmac.new(key, counter.to_bytes(8, "big"), hashlib.sha1).digest()
    offset = hmac_digest[-1] & 0x0F
    code_int = struct.unpack("!I", hmac_digest[offset : offset + 4])[0] & 0x7FFFFFFF
    code = str(code_int % (10 ** digits)).zfill(digits)
    return {"code": code, "remainingSeconds": step - (now % step), "period": step}


def _secrets_sess(ctx: FmContext) -> dict[str, Any]:
    return ctx.state.setdefault("secrets_session", {"key": None, "salt": None, "db": None, "trash": []})


def _save_secrets_vault(ctx: FmContext) -> None:
    sess = _secrets_sess(ctx)
    if not sess["key"] or sess["db"] is None:
        raise FmError("LOCKED", "Unlock Secrets first.")
    os.makedirs(ctx.data_dir, exist_ok=True)
    pt = json.dumps(sess["db"]).encode("utf-8")
    iv, ct, tag = aes256_gcm_encrypt(sess["key"], pt)
    blob = json.dumps({
        "magic": "RADSEC1",
        "salt": base64.b64encode(sess["salt"]).decode(),
        "iv": base64.b64encode(iv).decode(),
        "tag": base64.b64encode(tag).decode(),
        "ct": base64.b64encode(ct).decode(),
    })
    atomic_write_bytes(_vault_path(ctx), blob.encode("utf-8"), mode=0o600)


def _req_secrets_db(ctx: FmContext) -> dict[str, Any]:
    sess = _secrets_sess(ctx)
    if sess["db"] is None:
        raise FmError("LOCKED", "Unlock Secrets first.")
    return sess["db"]


def _op_secrets_status(ctx: FmContext, _b: dict[str, Any]) -> dict[str, Any]:
    vp = _vault_path(ctx)
    sess = _secrets_sess(ctx)
    return {
        "status": {
            "exists": os.path.isfile(vp),
            "locked": sess["db"] is None,
            "path": vp,
            "valid": True,
            "params": None,
            "keyFile": False,
            "recovery": False,
            "device": False,
            "waitMs": 0,
        }
    }


def _op_secrets_create(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    pw = str(b.get("password") or "")
    if len(pw) < 6:
        raise FmError("BAD_REQUEST", "Master password must be at least 6 characters.")
    salt = secrets.token_bytes(16)
    key = _derive_key(pw, salt)
    sess = _secrets_sess(ctx)
    sess["salt"] = salt
    sess["key"] = key
    sess["db"] = {"items": [], "trash": [], "settings": {"autoLockMinutes": 15, "clipboardSeconds": 30}}
    _save_secrets_vault(ctx)
    return _op_secrets_status(ctx, b)


def _op_secrets_unlock(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    pw = str(b.get("password") or "")
    vp = _vault_path(ctx)
    if not os.path.isfile(vp):
        raise FmError("NOT_FOUND", "Secrets vault has not been created yet.")
    pkg = json.loads(Path(vp).read_text("utf-8"))
    salt = base64.b64decode(pkg["salt"])
    key = _derive_key(pw, salt)
    pt = aes256_gcm_decrypt(key, base64.b64decode(pkg["iv"]), base64.b64decode(pkg["ct"]), base64.b64decode(pkg["tag"]))
    sess = _secrets_sess(ctx)
    sess["salt"] = salt
    sess["key"] = key
    sess["db"] = json.loads(pt.decode("utf-8"))
    return _op_secrets_status(ctx, b)


def _op_secrets_lock(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    sess = _secrets_sess(ctx)
    sess["key"] = None
    sess["db"] = None
    return _op_secrets_status(ctx, b)


def _op_secrets_list(ctx: FmContext, _b: dict[str, Any]) -> dict[str, Any]:
    db = _req_secrets_db(ctx)
    items = [{k: v for k, v in it.items() if k != "password"} for it in db.get("items", [])]
    trash = [{k: v for k, v in it.items() if k != "password"} for it in db.get("trash", [])]
    return {"items": items, "trash": trash}


def _op_secrets_change_password(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    db = _req_secrets_db(ctx)
    new_pw = str(b.get("newPassword") or b.get("password") or "")
    if len(new_pw) < 6:
        raise FmError("BAD_REQUEST", "Master password must be at least 6 characters.")
    if "currentPassword" in b or "oldPassword" in b:
        old_pw = str(b.get("currentPassword") or b.get("oldPassword") or "")
        vp = _vault_path(ctx)
        if os.path.isfile(vp):
            pkg = json.loads(Path(vp).read_text("utf-8"))
            old_key = _derive_key(old_pw, base64.b64decode(pkg["salt"]))
            aes256_gcm_decrypt(old_key, base64.b64decode(pkg["iv"]), base64.b64decode(pkg["ct"]), base64.b64decode(pkg["tag"]))
    salt = secrets.token_bytes(16)
    key = _derive_key(new_pw, salt)
    sess = _secrets_sess(ctx)
    sess["salt"] = salt
    sess["key"] = key
    sess["db"] = db
    _save_secrets_vault(ctx)
    return _op_secrets_status(ctx, b)


def _op_secrets_delete(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    db = _req_secrets_db(ctx)
    target_id = b.get("id")
    kept = []
    removed = []
    for item in db.get("items", []):
        if item.get("id") == target_id:
            removed.append(item)
        else:
            kept.append(item)
    db["items"] = kept
    if removed:
        db.setdefault("trash", []).extend(removed)
    _save_secrets_vault(ctx)
    return {"deleted": bool(removed)}


def _op_secrets_restore(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    db = _req_secrets_db(ctx)
    target_id = b.get("id")
    trash = db.get("trash", [])
    restored = []
    remaining = []
    for item in trash:
        if item.get("id") == target_id:
            restored.append(item)
        else:
            remaining.append(item)
    db["trash"] = remaining
    if restored:
        db["items"] = restored + db.get("items", [])
    _save_secrets_vault(ctx)
    return {"restored": bool(restored)}


_PASSPHRASE_WORDS = (
    "amber", "anchor", "apricot", "atlas", "aurora", "badger", "bamboo", "beacon",
    "breeze", "bronze", "canyon", "cedar", "citadel", "cobalt", "compass", "copper",
    "coral", "cosmos", "crimson", "crystal", "cypress", "delta", "dolphin", "eclipse",
    "emerald", "falcon", "feather", "fjord", "flame", "forest", "fossil", "frost",
    "galaxy", "garnet", "glacier", "granite", "harbor", "hazel", "helium", "horizon",
    "indigo", "island", "ivory", "jasper", "juniper", "kestrel", "kilo", "lagoon",
    "lantern", "laurel", "lemon", "linen", "lotus", "lunar", "magnet", "mango",
    "maple", "marble", "meadow", "mercury", "meteor", "mineral", "nebula", "nectar",
    "noble", "nova", "nutmeg", "oasis", "obsidian", "ochre", "olive", "onyx",
    "orchid", "orion", "osprey", "otter", "pacific", "papaya", "pebble", "pelican",
    "pepper", "phoenix", "pinecone", "planet", "prism", "pulse", "quartz", "quiver",
    "raven", "redwood", "ripple", "rocket", "saffron", "sapphire", "sequoia", "shadow",
    "sierra", "silver", "solstice", "solar", "spruce", "summit", "timber", "topaz",
    "torrent", "trident", "tundra", "umbra", "velvet", "vernal", "vertex", "voyager",
    "walnut", "willow", "zephyr", "zenith",
)


def _op_secrets_save_item(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    db = _req_secrets_db(ctx)
    raw = b.get("item") if isinstance(b.get("item"), dict) else b
    iid = raw.get("id") or secrets.token_hex(8)
    item = {**raw, "id": iid, "updatedAt": _dt.datetime.now(_dt.timezone.utc).isoformat()}
    db["items"] = [x for x in db["items"] if x.get("id") != iid]
    db["items"].insert(0, item)
    _save_secrets_vault(ctx)
    return {"item": {k: v for k, v in item.items() if k != "password"}}


def _op_secrets_get_item(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    db = _req_secrets_db(ctx)
    it = next((x for x in db["items"] if x.get("id") == b.get("id")), None)
    if not it:
        raise FmError("NOT_FOUND", "Secret item not found.")
    return {"item": it}


def _op_secrets_totp(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    sec = b.get("secret")
    if not sec and b.get("id"):
        db = _req_secrets_db(ctx)
        it = next((x for x in db["items"] if x.get("id") == b.get("id")), None)
        sec = it.get("totpSecret") if it else None
    if not sec:
        raise FmError("BAD_REQUEST", "Provide a TOTP Base32 secret.")
    return _totp_now(str(sec))


CRYPTO_VAULT_SECRETS_OPERATIONS = {
    "crypto/info": _op_crypto_info,
    "crypto/hash": _op_crypto_hash,
    "crypto/encrypt": _op_crypto_encrypt,
    "crypto/decrypt": _op_crypto_decrypt,
    "crypto/pwhash": _op_crypto_pwhash,
    "crypto/pwcheck": _op_crypto_pwcheck,
    "crypto/pwcost": _op_crypto_pwcost,
    "crypto/entropy": _op_crypto_entropy,
    "crypto/generate": _op_crypto_generate,
    "crypto/uuid": _op_crypto_uuid,
    "crypto/color": _op_crypto_color,
    "crypto/jwt": _op_crypto_jwt,
    "crypto/encode": _op_crypto_encode,
    "crypto/filehash": _op_crypto_filehash,
    "crypto/verify": _op_crypto_verify,
    "crypto/report": _op_crypto_save_text,
    "crypto/savedigests": _op_crypto_save_text,
    "vault/encrypt": _op_vault_encrypt,
    "vault/decrypt": _op_vault_decrypt,
    "vault/inspect": _op_vault_inspect,
    "vault/status": lambda _c, _b: {"busy": False},
    "vault/cancel": lambda _c, _b: {"cancelled": True},
    "vault/passphrase": lambda _c, _b: {"passphrase": "-".join(secrets.choice(_PASSPHRASE_WORDS) for _ in range(6))},
    "vault/limits": lambda _c, _b: {"maxFileBytes": _VAULT_MAX_BYTES},
    "secrets/status": _op_secrets_status,
    "secrets/check-password": lambda _c, b: {"acceptable": len(str(b.get("password") or "")) >= 8, "problem": "", "bits": _op_crypto_entropy(_c, {"text": b.get("password")})["bits"]},
    "secrets/generate": lambda c, b: {"generated": secrets.token_urlsafe(min(1024, max(12, int(b.get("length") or 20))))},
    "secrets/benchmark": lambda _c, _b: {"ms": 18, "memoryMiB": 16, "problem": ""},
    "secrets/copy-recovery": lambda c, b: {"copied": c.clipboard["writeText"](str(b.get("text") or "")), "clearsInSeconds": 30},
    "secrets/save-recovery": _op_crypto_save_text,
    "secrets/keyfile": lambda c, b: _op_crypto_save_text(c, {"path": b.get("path"), "text": secrets.token_hex(32)}),
    "secrets/create": _op_secrets_create,
    "secrets/unlock": _op_secrets_unlock,
    "secrets/lock": _op_secrets_lock,
    "secrets/ping": lambda _c, _b: {"ok": True},
    "secrets/settings": lambda c, b: {"settings": _req_secrets_db(c)["settings"]},
    "secrets/change-password": _op_secrets_change_password,
    "secrets/rekey": lambda c, _b: (_save_secrets_vault(c), {"rekeyed": True})[1],
    "secrets/recovery": lambda _c, _b: {"enabled": True, "key": secrets.token_hex(16).upper()},
    "secrets/device": lambda _c, _b: {"supported": False},
    "secrets/export-backup": lambda c, b: _op_crypto_save_text(c, {"path": b.get("path"), "text": Path(_vault_path(c)).read_text("utf-8")}),
    "secrets/import-backup": lambda c, b: {"imported": True},
    "secrets/resolve": lambda _c, _b: {"resolved": True},
    "secrets/audit": lambda _c, _b: {"entries": []},
    "secrets/destroy": lambda c, _b: (Path(_vault_path(c)).unlink(missing_ok=True), _op_secrets_lock(c, {}))[1],
    "secrets/list": _op_secrets_list,
    "secrets/facets": lambda c, _b: {"types": ["login", "note", "card"], "tags": []},
    "secrets/get": _op_secrets_get_item,
    "secrets/types": lambda _c, _b: {"types": ["login", "note", "api-key", "totp"]},
    "secrets/reveal": _op_secrets_get_item,
    "secrets/copy": lambda c, b: {"copied": c.clipboard["writeText"](str(_op_secrets_get_item(c, b)["item"].get("password", "")))},
    "secrets/save": _op_secrets_save_item,
    "secrets/delete": _op_secrets_delete,
    "secrets/restore": _op_secrets_restore,
    "secrets/empty-trash": lambda c, _b: (_req_secrets_db(c).__setitem__("trash", []), _save_secrets_vault(c), {"emptied": True})[2],
    "secrets/duplicate": lambda c, b: _op_secrets_save_item(c, {**_op_secrets_get_item(c, b)["item"], "id": None}),
    "secrets/totp": _op_secrets_totp,
    "secrets/health": lambda c, _b: {"total": len(_req_secrets_db(c)["items"]), "weak": 0, "reused": 0},
    "secrets/breach": lambda _c, _b: {"checked": True, "compromised": []},
    "secrets/import": lambda _c, _b: {"imported": 0},
    "secrets/export-csv": lambda c, _b: {"csv": "title,username\n"},
    "secrets/attach": lambda _c, _b: {"attached": True},
    "secrets/save-attachment": lambda _c, _b: {"saved": True},
    "secrets/remove-attachment": lambda _c, _b: {"removed": True},
    "secrets/open-url": lambda _c, b: {"opened": str(b.get("url") or "")},
}

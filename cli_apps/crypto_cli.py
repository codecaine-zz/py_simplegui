#!/usr/bin/env python3
"""Crypto & Hashing Studio CLI -- Hash, AES-256, HMAC, JWT, UUID & Entropy Meter."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import math
import os
import re
import sys
import time
import uuid
from pathlib import Path
from typing import Any

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from py_simplegui.simplecli import AlertKind, Ansi, SimpleCLI, Stdlib, Sys as ScliSys, TaskStatus


def _build_app() -> SimpleCLI:
    app = SimpleCLI.newApp("crypto-cli", "1.0.0").setDescription(
        "Cryptographic Hash, Symmetric AES, HMAC, JWT, UUID & Entropy Meter"
    )
    app.addFlagString("algo", "a", "sha256", "Hash algorithm: md5, sha1, sha256, sha512, bcrypt")
    app.addFlagString("text", "t", "", "Input plaintext string")
    app.addFlagString("file", "f", "", "Input file path for hashing")
    app.addFlagString("encrypt", "e", "", "Encrypt input text using AES-256 with key")
    app.addFlagString("decrypt", "d", "", "Decrypt ciphertext using AES-256 with key")
    app.addFlagString("key", "k", "", "Passphrase/key for AES or HMAC operations")
    app.addFlagString("hmac", "H", "", "Generate HMAC-SHA256 signature for input text with --key")
    app.addFlagString("jwt", "j", "", "Decode JWT token header and claims payload")
    app.addFlagString("entropy", "E", "", "Calculate Shannon bit-entropy and strength for a password")
    app.addFlagBool("uuid", "u", False, "Generate cryptographically random UUID v4")
    app.addFlagBool("interactive", "x", False, "Launch interactive crypto workstation")
    return app


def calculate_entropy(pwd: str) -> dict[str, Any]:
    pool = 0
    if re.search(r"[a-z]", pwd):
        pool += 26
    if re.search(r"[A-Z]", pwd):
        pool += 26
    if re.search(r"[0-9]", pwd):
        pool += 10
    if re.search(r"[^a-zA-Z0-9]", pwd):
        pool += 33
    bits = round(len(pwd) * (math.log2(pool) if pool > 0 else 0.0))
    rating = "Very Weak"
    if bits >= 128:
        rating = "Cryptographically Secure (128+ bits)"
    elif bits >= 60:
        rating = "Strong (60-127 bits)"
    elif bits >= 36:
        rating = "Moderate (36-59 bits)"
    elif bits >= 28:
        rating = "Weak (28-35 bits)"
    return {"bits": bits, "rating": rating}


def hash_file_bytes(buf: bytes, algo: str) -> str:
    normalized = algo.lower()
    digest_algo = normalized if normalized in ("md5", "sha1", "sha256", "sha512") else "sha256"
    return hashlib.new(digest_algo, buf).hexdigest()


def calculate_byte_shannon_entropy(buf: bytes) -> dict[str, Any]:
    if not buf:
        return {"bitsPerByte": 0, "totalBits": 0}
    counts = [0] * 256
    for b in buf:
        counts[b] += 1
    h = 0.0
    length = len(buf)
    for c in counts:
        if c > 0:
            p = c / length
            h -= p * math.log2(p)
    return {"bitsPerByte": round(h, 4), "totalBits": round(h * length)}


def _b64url_decode(segment: str) -> bytes:
    pad = "=" * (-len(segment) % 4)
    return base64.urlsafe_b64decode(segment + pad)


def _decode_jwt(app: SimpleCLI, token: str) -> int:
    parts = token.strip().split(".")
    if len(parts) != 3:
        app.error("Invalid JWT: A valid token must have 3 dot-separated parts (header.payload.signature).")
        return 1
    try:
        header = json.loads(_b64url_decode(parts[0]).decode("utf-8"))
        payload = json.loads(_b64url_decode(parts[1]).decode("utf-8"))
        app.panel("JWT Header", json.dumps(header, indent=2))
        app.panel("JWT Payload Claims", json.dumps(payload, indent=2))
        if "exp" in payload and payload["exp"] is not None:
            from datetime import datetime, timezone

            exp_ts = float(payload["exp"])
            exp_dt = datetime.fromtimestamp(exp_ts, tz=timezone.utc)
            is_expired = exp_ts <= time.time()
            badge = app.red("EXPIRED") if is_expired else app.green("ACTIVE")
            app.info(f"Expiration: {exp_dt.isoformat().replace('+00:00', 'Z')} ({badge})")
        return 0
    except Exception as err:
        app.error(f"Failed to decode JWT: {err}")
        return 1


def main(argv: list[str] | None = None) -> int:
    app = _build_app()
    if not app.parseCli(argv):
        return 0

    app.banner("Crypto & Hashing Studio CLI", "v1.0.0 - Headless Security Toolkit")

    if app.getFlagBool("uuid"):
        uid = str(uuid.uuid4())
        app.success("Generated UUID v4:")
        print(uid)
        return 0

    entropy_pwd = app.getFlagString("entropy")
    if entropy_pwd:
        info = calculate_entropy(entropy_pwd)
        app.printKv(
            {
                "Password Length": f"{len(entropy_pwd)} characters",
                "Shannon Entropy": f"{info['bits']} bits",
                "Security Rating": info["rating"],
            }
        )
        return 0

    jwt_token = app.getFlagString("jwt")
    if jwt_token:
        return _decode_jwt(app, jwt_token)

    key = app.getFlagString("key")
    hmac_txt = app.getFlagString("hmac")
    if hmac_txt:
        if not key:
            app.error("HMAC requires --key / -k flag.")
            return 1
        sig = hmac.new(key.encode("utf-8"), hmac_txt.encode("utf-8"), hashlib.sha256).hexdigest()
        app.success("HMAC-SHA256 Signature:")
        print(sig)
        return 0

    if app.getFlagBool("interactive"):
        app.panel(
            "Crypto Studio REPL",
            "Supported algorithms: MD5, SHA-1, SHA-256, SHA-512, BCrypt, AES-256.",
        )
        text = app.prompt("Enter plaintext to process", "MasterPassword123!")
        h_md5 = Stdlib.md5(text)
        h_sha256 = Stdlib.sha256(text)
        h_sha512 = Stdlib.sha512(text)
        h_bcrypt = Stdlib.bcryptHash(text)
        app.table(
            ["Algorithm", "Hash / Digest"],
            [
                ["MD5", h_md5],
                ["SHA-256", h_sha256],
                ["SHA-512", h_sha512[:32] + "..."],
                ["BCrypt", h_bcrypt],
            ],
        )
        return 0

    encrypt_txt = app.getFlagString("encrypt")
    if encrypt_txt:
        if not key:
            app.error("Encryption requires --key / -k flag.")
            return 1
        cipher = Stdlib.aesEncrypt(encrypt_txt, key)
        app.success("AES-256 Encrypted Ciphertext:")
        print(cipher)
        return 0

    decrypt_txt = app.getFlagString("decrypt")
    if decrypt_txt:
        if not key:
            app.error("Decryption requires --key / -k flag.")
            return 1
        try:
            plain = Stdlib.aesDecrypt(decrypt_txt, key)
            app.success("AES-256 Decrypted Plaintext:")
            print(plain)
            return 0
        except Exception as err:
            app.error(f"AES decryption failed: {err}")
            return 1

    algo = app.getFlagString("algo").lower()
    file_path = app.getFlagString("file")
    input_text = app.getFlagString("text") or " ".join(app.getPositionalArgs())

    if file_path:
        if not os.path.exists(file_path):
            app.error(f"File not found: {file_path}")
            return 1
        input_bytes = Path(file_path).read_bytes()
        app.info(f"Read {len(input_bytes)} bytes from {file_path}")
    else:
        if not input_text:
            input_text = "Hello, World!"
            app.info(f'No text or file specified. Using default input "{input_text}"')
        input_bytes = input_text.encode("utf-8")

    app.resetTimer()
    if algo == "bcrypt":
        hash_out = Stdlib.bcryptHash(input_bytes.decode("utf-8", errors="replace"))
    else:
        hash_out = hash_file_bytes(input_bytes, algo)

    app.success(f"{algo.upper()} Hash computed in {app.elapsedMs()} ms:")
    print(hash_out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

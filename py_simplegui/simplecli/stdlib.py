"""Pure-Python standard library helpers (crypto, stats, CSV, formatting, HTTP) for `simplecli`."""

from __future__ import annotations

import base64
import csv
import hashlib
import hmac
import io
import json
import math
import os
import secrets
import statistics
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable, Sequence

from ..filemanager.fm_crypto_vault_secrets import aes256_gcm_decrypt, aes256_gcm_encrypt
from .types import HttpResponse


_STDLIB_MAX_HTTP_BYTES = 16 * 1024 * 1024
_STDLIB_MAX_DL_BYTES = 512 * 1024 * 1024


class Stdlib:
    """Stateless utility library mirroring `bun_rad_studio`'s `stdlib`."""

    @staticmethod
    def _to_bytes(data: str | bytes | bytearray) -> bytes:
        if isinstance(data, (bytes, bytearray)):
            return bytes(data)
        return str(data).encode("utf-8")

    @staticmethod
    def md5(data: str | bytes | bytearray) -> str:
        return hashlib.md5(Stdlib._to_bytes(data)).hexdigest()

    @staticmethod
    def sha256(data: str | bytes | bytearray) -> str:
        return hashlib.sha256(Stdlib._to_bytes(data)).hexdigest()

    @staticmethod
    def sha512(data: str | bytes | bytearray) -> str:
        return hashlib.sha512(Stdlib._to_bytes(data)).hexdigest()

    @staticmethod
    def sha1(data: str | bytes | bytearray) -> str:
        return hashlib.sha1(Stdlib._to_bytes(data)).hexdigest()

    @staticmethod
    def hmacSha256(key: str, data: str) -> str:
        return hmac.new(key.encode("utf-8"), data.encode("utf-8"), hashlib.sha256).hexdigest()

    hmac_sha256 = hmacSha256

    @staticmethod
    def bcryptHash(password: str) -> str:
        try:
            import bcrypt  # type: ignore

            return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=10)).decode("utf-8")
        except Exception:
            iterations = 210_000
            salt = secrets.token_hex(16)
            digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), iterations).hex()
            return f"$pbkdf2-sha256${iterations}${salt}${digest}"

    bcrypt_hash = bcryptHash

    @staticmethod
    def _derive_aes_key(key_or_passphrase: str, salt: bytes) -> bytes:
        if len(key_or_passphrase) == 64 and all(c in "0123456789abcdefABCDEF" for c in key_or_passphrase):
            raw = bytes.fromhex(key_or_passphrase)
            return hashlib.sha256(raw + salt + b"simplecli-aes").digest()
        return hashlib.pbkdf2_hmac("sha256", key_or_passphrase.encode("utf-8"), salt, 100_000, dklen=32)

    @staticmethod
    def aesEncrypt(text: str, key_or_passphrase: str) -> str:
        salt = secrets.token_bytes(16)
        key = Stdlib._derive_aes_key(key_or_passphrase, salt)
        iv, ct, tag = aes256_gcm_encrypt(key, text.encode("utf-8"), b"SGC2")
        payload = base64.b64encode(iv + tag + ct).decode("ascii")
        return f"{salt.hex()}:{payload}"

    aes_encrypt = aesEncrypt

    @staticmethod
    def aesDecrypt(cipher_payload: str, key_or_passphrase: str) -> str:
        parts = str(cipher_payload or "").strip().split(":", 1)
        if len(parts) != 2:
            raise ValueError("Invalid cipher payload format (expected hexSalt:base64Data)")
        salt = bytes.fromhex(parts[0])
        blob = base64.b64decode(parts[1])
        if len(blob) < 28:
            raise ValueError("Corrupted cipher payload")
        iv, tag, ct = blob[:12], blob[12:28], blob[28:]
        key = Stdlib._derive_aes_key(key_or_passphrase, salt)
        pt = aes256_gcm_decrypt(key, iv, ct, tag, b"SGC2")
        return pt.decode("utf-8")

    aes_decrypt = aesDecrypt

    # ------------------------------------------------------------------
    # Math & Statistics
    # ------------------------------------------------------------------

    @staticmethod
    def sum(values: Sequence[float]) -> float:
        return float(sum(values))

    @staticmethod
    def min(values: Sequence[float]) -> float:
        return float(min(values)) if values else 0.0

    @staticmethod
    def max(values: Sequence[float]) -> float:
        return float(max(values)) if values else 0.0

    @staticmethod
    def mean(values: Sequence[float]) -> float:
        return float(statistics.mean(values)) if values else 0.0

    @staticmethod
    def median(values: Sequence[float]) -> float:
        return float(statistics.median(values)) if values else 0.0

    @staticmethod
    def mode(values: Sequence[float]) -> float:
        if not values:
            return 0.0
        counts: dict[float, int] = {}
        best = values[0]
        best_c = 0
        for v in values:
            counts[v] = counts.get(v, 0) + 1
            if counts[v] > best_c:
                best_c = counts[v]
                best = v
        return float(best)

    @staticmethod
    def variance(values: Sequence[float]) -> float:
        if len(values) <= 1:
            return 0.0
        return float(statistics.variance(values))

    @staticmethod
    def stddev(values: Sequence[float]) -> float:
        return math.sqrt(Stdlib.variance(values))

    @staticmethod
    def rms(values: Sequence[float]) -> float:
        if not values:
            return 0.0
        return math.sqrt(sum(v * v for v in values) / len(values))

    @staticmethod
    def percentile(values: Sequence[float], p: float) -> float:
        if not values:
            return 0.0
        s = sorted(values)
        idx = (p / 100.0) * (len(s) - 1)
        lo = math.floor(idx)
        hi = math.ceil(idx)
        weight = idx - lo
        return float(s[lo] * (1.0 - weight) + s[hi] * weight)

    # ------------------------------------------------------------------
    # CSV & Formatting
    # ------------------------------------------------------------------

    @staticmethod
    def csvParse(raw_data: str, delimiter: str = ",") -> list[list[str]]:
        reader = csv.reader(io.StringIO(raw_data.strip()), delimiter=delimiter)
        return [row for row in reader if row]

    csv_parse = csvParse

    @staticmethod
    def humanSize(size_bytes: int | float) -> str:
        val = float(size_bytes)
        units = ["B", "KB", "MB", "GB", "TB", "PB"]
        for u in units:
            if abs(val) < 1024.0 or u == units[-1]:
                if u == "B":
                    return f"{int(val)} B"
                return f"{val:.2f} {u}"
            val /= 1024.0
        return f"{int(size_bytes)} B"

    human_size = humanSize

    @staticmethod
    def humanDuration(ms: float) -> str:
        total_sec = int(max(0.0, ms) // 1000)
        if ms < 1000:
            return f"{round(ms)}ms"
        if total_sec < 60:
            return f"{total_sec}s"
        minutes, rem_sec = divmod(total_sec, 60)
        if minutes < 60:
            return f"{minutes}m {rem_sec}s"
        hours, rem_min = divmod(minutes, 60)
        if hours < 24:
            return f"{hours}h {rem_min}m"
        days, rem_hours = divmod(hours, 24)
        return f"{days}d {rem_hours}h"

    human_duration = humanDuration

    @staticmethod
    def isUrl(val: str) -> bool:
        try:
            u = urllib.parse.urlparse(str(val))
            return u.scheme in ("http", "https") and bool(u.netloc)
        except Exception:
            return False

    is_url = isUrl

    # ------------------------------------------------------------------
    # HTTP
    # ------------------------------------------------------------------

    @staticmethod
    def httpRequest(
        method: str,
        url: str,
        body: Any = None,
        headers: dict[str, str] | None = None,
        timeout: float = 20.0,
    ) -> HttpResponse:
        parsed_u = urllib.parse.urlparse(str(url or "").strip())
        if parsed_u.scheme.lower() not in ("http", "https") or not parsed_u.hostname:
            raise ValueError("Only http:// and https:// URLs are supported by httpRequest")
        req_headers = dict(headers or {})
        data_bytes: bytes | None = None
        if body is not None and body != "":
            if isinstance(body, (dict, list)):
                data_bytes = json.dumps(body).encode("utf-8")
                req_headers.setdefault("Content-Type", "application/json")
            elif isinstance(body, (bytes, bytearray)):
                data_bytes = bytes(body)
            else:
                data_bytes = str(body).encode("utf-8")
        req = urllib.request.Request(parsed_u.geturl(), data=data_bytes, headers=req_headers, method=method.upper())
        t0 = time.perf_counter()
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw_bytes = resp.read(_STDLIB_MAX_HTTP_BYTES + 1)
                if len(raw_bytes) > _STDLIB_MAX_HTTP_BYTES:
                    raise ValueError("HTTP response exceeded 16 MiB limit")
                raw = raw_bytes.decode("utf-8", errors="replace")
                dur = round((time.perf_counter() - t0) * 1000.0, 2)
                parsed_data: Any = raw
                try:
                    parsed_data = json.loads(raw)
                except Exception:
                    pass
                return HttpResponse(
                    status_code=resp.status,
                    body=raw,
                    url=resp.geturl(),
                    headers={k.lower(): v for k, v in resp.headers.items()},
                    ok=200 <= resp.status < 300,
                    status_text=getattr(resp, "reason", "OK") or "OK",
                    data=parsed_data,
                    duration_ms=dur,
                )
        except urllib.error.HTTPError as err:
            raw = (err.read(_STDLIB_MAX_HTTP_BYTES).decode("utf-8", errors="replace")) if err.fp else str(err)
            dur = round((time.perf_counter() - t0) * 1000.0, 2)
            return HttpResponse(
                status_code=err.code,
                body=raw,
                url=url,
                headers={k.lower(): v for k, v in err.headers.items()} if err.headers else {},
                ok=False,
                status_text=str(err.reason),
                data=raw,
                duration_ms=dur,
            )

    http_request = httpRequest

    @staticmethod
    def downloadFile(
        url: str,
        dest_path: str,
        on_progress: Callable[[int, int], Any] | None = None,
        timeout: float = 30.0,
    ) -> str:
        parsed_u = urllib.parse.urlparse(str(url or "").strip())
        if parsed_u.scheme.lower() not in ("http", "https") or not parsed_u.hostname:
            raise ValueError("Only http:// and https:// URLs are supported by downloadFile")
        dest = Path(dest_path).resolve()
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.parent / f".{dest.name}.{secrets.token_hex(6)}.tmp"
        req = urllib.request.Request(parsed_u.geturl(), headers={"User-Agent": "py_simplegui/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp, open(tmp, "wb") as fh:
                total = int(resp.headers.get("Content-Length") or 0)
                downloaded = 0
                while True:
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    downloaded += len(chunk)
                    if downloaded > _STDLIB_MAX_DL_BYTES:
                        raise ValueError("Download exceeded maximum 512 MiB limit")
                    fh.write(chunk)
                    if on_progress:
                        on_progress(downloaded, total)
            os.replace(tmp, dest)
        except Exception:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
            raise
        return str(dest)

    download_file = downloadFile


stdlib = Stdlib

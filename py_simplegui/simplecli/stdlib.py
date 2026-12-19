"""Pure-Python stdlib helpers (crypto, IDs, encodings, HTTP, stats, strings, TOML, validators, collections)."""

from __future__ import annotations

import base64
import codecs
import csv
import datetime as _dt
import hashlib
import heapq
import hmac
import io
import ipaddress
import json
import math
import os
import re
import secrets
import statistics
import string
import sys
import time
import urllib.parse
import uuid as _uuid_mod
from collections import OrderedDict, deque
from typing import Any, Callable, Generic, Sequence, TypeVar

from ..filemanager.fm_crypto_vault_secrets import aes256_gcm_decrypt, aes256_gcm_encrypt
from .client import (
    BackendClient,
    buildQueryString,
    createApiClient,
    createBackendClient,
    parseQueryString,
)
from .types import HttpResponse, ParsedCurlClientRequest, SimpleURL

T = TypeVar("T")
K = TypeVar("K")
V = TypeVar("V")

_EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
_SEMVER_RE = re.compile(r"^v?\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$")
_HEX_RE = re.compile(r"^[0-9a-fA-F]+$")
_ALNUM_RE = re.compile(r"^[0-9a-zA-Z]+$")
_UUID_RE = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")


def _fallback_toml_parse(toml_text: str) -> dict[str, Any]:
    """Minimal pure-stdlib TOML parser fallback for Python 3.10."""
    root: dict[str, Any] = {}
    curr = root
    for raw_line in toml_text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            sec = line[1:-1].strip()
            curr = root
            for part in sec.split("."):
                p = part.strip().strip('"').strip("'")
                nxt = curr.get(p)
                if not isinstance(nxt, dict):
                    nxt = {}
                    curr[p] = nxt
                curr = nxt
            continue
        if "=" not in line:
            continue
        k, v = line.split("=", 1)
        key = k.strip().strip('"').strip("'")
        val_s = v.split("#", 1)[0].strip() if not (v.strip().startswith('"') or v.strip().startswith("'")) else v.strip()
        if val_s.lower() in ("true", "false"):
            val: Any = val_s.lower() == "true"
        elif (val_s.startswith('"') and val_s.endswith('"')) or (val_s.startswith("'") and val_s.endswith("'")):
            val = val_s[1:-1]
        elif val_s.startswith("[") and val_s.endswith("]"):
            try:
                val = json.loads(val_s.replace("'", '"'))
            except Exception:
                val = [x.strip().strip('"').strip("'") for x in val_s[1:-1].split(",") if x.strip()]
        else:
            try:
                val = float(val_s) if "." in val_s else int(val_s)
            except ValueError:
                val = val_s
        curr[key] = val
    return root


class _StdlibMeta(type):
    def __getattr__(cls, name: str) -> Any:
        parts = name.split("_")
        camel = parts[0] + "".join(p.capitalize() for p in parts[1:])
        if camel != name and camel in cls.__dict__:
            return getattr(cls, camel)
        raise AttributeError(f"{cls.__name__!r} has no attribute {name!r}")


class Stdlib(metaclass=_StdlibMeta):
    """Zero-dependency utility library mirroring `bun_rad_studio`'s `stdlib`."""

    # ------------------------------------------------------------------
    # Hashing, Password KDF & AES-256-GCM
    # ------------------------------------------------------------------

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
    def bcryptHash(password: str, iterations: int = 210_000) -> str:
        """Pure-stdlib password hash using PBKDF2-HMAC-SHA256."""
        iters = max(10_000, int(iterations))
        salt = secrets.token_hex(16)
        digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), iters).hex()
        return f"$pbkdf2-sha256${iters}${salt}${digest}"

    bcrypt_hash = bcryptHash

    @staticmethod
    def bcryptVerify(password: str, hashed: str) -> bool:
        """Constant-time verification for `bcryptHash` PBKDF2-HMAC-SHA256 hashes."""
        parts = str(hashed or "").split("$")
        if len(parts) != 5 or parts[1] != "pbkdf2-sha256":
            return False
        try:
            iters = int(parts[2])
        except ValueError:
            return False
        salt, expected = parts[3], parts[4]
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), iters).hex()
        return hmac.compare_digest(actual, expected)

    bcrypt_verify = bcryptVerify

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
    # IDs, Randomness & Encodings
    # ------------------------------------------------------------------

    @staticmethod
    def uuid() -> str:
        return str(_uuid_mod.uuid4())

    @staticmethod
    def uuidV7() -> str:
        """RFC 9562 UUIDv7 using monotonic millisecond timestamp + CSPRNG bits."""
        ts_ms = time.time_ns() // 1_000_000
        rand_bytes = bytearray(os.urandom(10))
        b = bytearray(16)
        b[0:6] = ts_ms.to_bytes(6, "big")
        b[6] = 0x70 | (rand_bytes[0] & 0x0F)
        b[7] = rand_bytes[1]
        b[8] = 0x80 | (rand_bytes[2] & 0x3F)
        b[9:16] = rand_bytes[3:10]
        return str(_uuid_mod.UUID(bytes=bytes(b)))

    uuid_v7 = uuidV7

    @staticmethod
    def randomBytes(length: int) -> bytes:
        return secrets.token_bytes(max(0, int(length)))

    random_bytes = randomBytes

    @staticmethod
    def randomHex(byte_count: int = 16) -> str:
        return secrets.token_hex(max(0, int(byte_count)))

    random_hex = randomHex

    @staticmethod
    def randomToken(length: int = 32) -> str:
        alphabet = string.ascii_letters + string.digits
        return "".join(secrets.choice(alphabet) for _ in range(max(0, int(length))))

    random_token = randomToken

    @staticmethod
    def base64Encode(text: str | bytes) -> str:
        raw = text if isinstance(text, (bytes, bytearray)) else str(text).encode("utf-8")
        return base64.b64encode(raw).decode("ascii")

    base64_encode = base64Encode

    @staticmethod
    def base64Decode(encoded: str) -> str:
        return base64.b64decode(encoded).decode("utf-8")

    base64_decode = base64Decode

    @staticmethod
    def hexEncode(text: str | bytes) -> str:
        raw = text if isinstance(text, (bytes, bytearray)) else str(text).encode("utf-8")
        return raw.hex()

    hex_encode = hexEncode

    @staticmethod
    def hexDecode(hex_str: str) -> str:
        return bytes.fromhex(str(hex_str).strip()).decode("utf-8")

    hex_decode = hexDecode

    @staticmethod
    def rot13(text: str) -> str:
        return codecs.encode(str(text), "rot_13")

    @staticmethod
    def urlEncode(text: str) -> str:
        return urllib.parse.quote(str(text), safe="")

    url_encode = urlEncode

    @staticmethod
    def urlDecode(text: str) -> str:
        return urllib.parse.unquote(str(text))

    url_decode = urlDecode

    # ------------------------------------------------------------------
    # HTTP & URL Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def createClient(base_url_or_options: str | dict[str, Any] = "", **kwargs: Any) -> BackendClient:
        return createBackendClient(base_url_or_options, **kwargs)

    @staticmethod
    def createApiClient(base_url_or_options: str | dict[str, Any] = "", **kwargs: Any) -> BackendClient:
        return createApiClient(base_url_or_options, **kwargs)

    @staticmethod
    def httpRequest(
        method: str,
        url: str,
        body: Any = None,
        headers: dict[str, str] | None = None,
        timeout: float = 20.0,
    ) -> HttpResponse:
        client = BackendClient(timeout_ms=timeout * 1000.0)
        return client.request(method, url, body=body, headers=headers)

    http_request = httpRequest

    @staticmethod
    def httpGet(url: str, headers: dict[str, str] | None = None, **opts: Any) -> HttpResponse:
        return BackendClient().get(url, headers=headers, **opts)

    @staticmethod
    def httpPost(url: str, body: Any = None, headers: dict[str, str] | None = None, **opts: Any) -> HttpResponse:
        return BackendClient().post(url, body=body, headers=headers, **opts)

    @staticmethod
    def httpGetJson(url: str, **opts: Any) -> Any:
        return BackendClient().getJson(url, **opts)

    @staticmethod
    def httpPostJson(url: str, body: Any = None, **opts: Any) -> Any:
        return BackendClient().postJson(url, body=body, **opts)

    @staticmethod
    def httpPutJson(url: str, body: Any = None, **opts: Any) -> Any:
        return BackendClient().putJson(url, body=body, **opts)

    @staticmethod
    def httpPatchJson(url: str, body: Any = None, **opts: Any) -> Any:
        return BackendClient().patchJson(url, body=body, **opts)

    @staticmethod
    def httpDeleteJson(url: str, body: Any = None, **opts: Any) -> Any:
        return BackendClient().deleteJson(url, body=body, **opts)

    @staticmethod
    def httpHead(url: str, **opts: Any) -> HttpResponse:
        return BackendClient().head(url, **opts)

    @staticmethod
    def httpPostForm(url: str, fields: dict[str, Any], **opts: Any) -> HttpResponse:
        return BackendClient().postForm(url, fields, **opts)

    @staticmethod
    def httpUpload(url: str, files: Any, fields: dict[str, Any] | None = None, **opts: Any) -> HttpResponse:
        return BackendClient().upload(url, files, fields=fields, **opts)

    @staticmethod
    def httpRetry(method: str, url: str, retries: int = 3, **opts: Any) -> HttpResponse:
        return BackendClient(retries=retries).request(method, url, **opts)

    @staticmethod
    def graphql(url: str, query_doc: str, variables: dict[str, Any] | None = None, **opts: Any) -> Any:
        return BackendClient().graphql(query_doc, variables=variables, path=url, **opts)

    @staticmethod
    def buildQuery(params: dict[str, Any] | None = None) -> str:
        return buildQueryString(params)

    @staticmethod
    def parseQuery(query_str: str) -> dict[str, str]:
        return parseQueryString(query_str)

    @staticmethod
    def buildUrl(base_url: str, path: str = "", params: dict[str, Any] | None = None) -> str:
        return BackendClient(base_url).resolveUrl(path, query=params)

    @staticmethod
    def parseUrl(url_str: str) -> SimpleURL:
        p = urllib.parse.urlparse(str(url_str))
        default_port = 443 if p.scheme == "https" else (80 if p.scheme == "http" else 0)
        return SimpleURL(
            raw=str(url_str),
            scheme=p.scheme,
            host=p.hostname or "",
            port=p.port or default_port,
            path=p.path or "/",
            query=p.query,
            fragment=p.fragment,
            username=p.username or "",
            password=p.password or "",
        )

    @staticmethod
    def toCurl(method: str, url: str, **opts: Any) -> str:
        return BackendClient().toCurl(method, url, **opts)

    @staticmethod
    def fromCurl(curl_command: str) -> ParsedCurlClientRequest:
        return BackendClient.fromCurl(curl_command)

    @staticmethod
    def downloadFile(
        url: str,
        dest_path: str,
        on_progress: Callable[[int, int], Any] | None = None,
        timeout: float = 30.0,
    ) -> str:
        return BackendClient(timeout_ms=timeout * 1000.0).download(url, dest_path, on_progress=on_progress)

    download_file = downloadFile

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
        return float(statistics.variance(values)) if len(values) > 1 else 0.0

    @staticmethod
    def stddev(values: Sequence[float]) -> float:
        return math.sqrt(Stdlib.variance(values))

    @staticmethod
    def rms(values: Sequence[float]) -> float:
        return math.sqrt(sum(v * v for v in values) / len(values)) if values else 0.0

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

    @staticmethod
    def clamp(val: float, min_val: float, max_val: float) -> float:
        return max(float(min_val), min(float(max_val), float(val)))

    @staticmethod
    def lerp(start: float, end: float, t: float) -> float:
        return float(start) + (float(end) - float(start)) * float(t)

    @staticmethod
    def roundPrecision(val: float, decimals: int = 2) -> float:
        return round(float(val), int(decimals))

    # ------------------------------------------------------------------
    # String Similarity & Case Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def levenshteinDistance(a: str, b: str) -> int:
        if a == b:
            return 0
        if not a:
            return len(b)
        if not b:
            return len(a)
        prev = list(range(len(b) + 1))
        for i, ca in enumerate(a, start=1):
            curr = [i]
            for j, cb in enumerate(b, start=1):
                cost = 0 if ca == cb else 1
                curr.append(min(curr[-1] + 1, prev[j] + 1, prev[j - 1] + cost))
            prev = curr
        return prev[-1]

    @staticmethod
    def jaroWinklerSimilarity(s1: str, s2: str) -> float:
        a, b = str(s1), str(s2)
        if a == b:
            return 1.0
        la, lb = len(a), len(b)
        if not la or not lb:
            return 0.0
        match_dist = max(0, max(la, lb) // 2 - 1)
        a_matches = [False] * la
        b_matches = [False] * lb
        matches = 0
        for i in range(la):
            lo = max(0, i - match_dist)
            hi = min(i + match_dist + 1, lb)
            for j in range(lo, hi):
                if b_matches[j] or a[i] != b[j]:
                    continue
                a_matches[i] = b_matches[j] = True
                matches += 1
                break
        if matches == 0:
            return 0.0
        t = 0
        k = 0
        for i in range(la):
            if not a_matches[i]:
                continue
            while not b_matches[k]:
                k += 1
            if a[i] != b[k]:
                t += 1
            k += 1
        jaro = ((matches / la) + (matches / lb) + ((matches - t / 2.0) / matches)) / 3.0
        prefix = 0
        for ca, cb in zip(a[:4], b[:4]):
            if ca == cb:
                prefix += 1
            else:
                break
        return jaro + prefix * 0.1 * (1.0 - jaro)

    @staticmethod
    def fuzzyMatch(query: str, target: str) -> bool:
        q = str(query).lower()
        t = str(target).lower()
        if not q:
            return True
        qi = 0
        for ch in t:
            if ch == q[qi]:
                qi += 1
                if qi == len(q):
                    return True
        return False

    @staticmethod
    def slugify(text: str) -> str:
        s = str(text).lower().strip()
        s = re.sub(r"[^a-z0-9\s-]", "", s)
        s = re.sub(r"[\s_-]+", "-", s)
        return s.strip("-")

    @staticmethod
    def truncate(text: str, max_len: int = 80, suffix: str = "...") -> str:
        s = str(text)
        if len(s) <= max_len:
            return s
        return s[: max(0, max_len - len(suffix))] + suffix

    @staticmethod
    def wordWrap(text: str, width: int = 80) -> str:
        import textwrap

        return "\n".join(textwrap.fill(line, width=max(1, int(width))) for line in str(text).splitlines())

    @staticmethod
    def titleCase(text: str) -> str:
        return str(text).title()

    @staticmethod
    def snakeCase(text: str) -> str:
        s = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", str(text))
        s = re.sub(r"[\s-]+", "_", s)
        return s.lower().strip("_")

    @staticmethod
    def camelCase(text: str) -> str:
        words = [w for w in re.split(r"[\s_-]+", str(text).strip()) if w]
        if not words:
            return ""
        return words[0].lower() + "".join(w.capitalize() for w in words[1:])

    @staticmethod
    def kebabCase(text: str) -> str:
        return Stdlib.snakeCase(text).replace("_", "-")

    @staticmethod
    def padCenter(text: str, width: int, fill_char: str = " ") -> str:
        return str(text).center(int(width), (fill_char or " ")[0])

    # ------------------------------------------------------------------
    # CSV, TOML & Formatting
    # ------------------------------------------------------------------

    @staticmethod
    def csvParse(raw_data: str, delimiter: str = ",") -> list[list[str]]:
        reader = csv.reader(io.StringIO(raw_data.strip()), delimiter=delimiter)
        return [row for row in reader if row]

    csv_parse = csvParse

    @staticmethod
    def tomlParse(toml_text: str) -> dict[str, Any]:
        if sys.version_info >= (3, 11):
            import tomllib

            return tomllib.loads(str(toml_text))
        return _fallback_toml_parse(str(toml_text))

    toml_parse = tomlParse

    @staticmethod
    def humanSize(size_bytes: int | float) -> str:
        val = float(size_bytes)
        units = ["B", "KB", "MB", "GB", "TB", "PB"]
        for u in units:
            if abs(val) < 1024.0 or u == units[-1]:
                return f"{int(val)} B" if u == "B" else f"{val:.2f} {u}"
            val /= 1024.0
        return f"{int(size_bytes)} B"

    human_size = humanSize
    formatBytes = humanSize
    format_bytes = humanSize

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
    formatDuration = humanDuration
    format_duration = humanDuration

    @staticmethod
    def timeAgo(date_or_ts: _dt.datetime | int | float) -> str:
        if isinstance(date_or_ts, _dt.datetime):
            ts = date_or_ts.timestamp()
        else:
            ts = float(date_or_ts)
            if ts > 1e12:
                ts /= 1000.0
        diff = max(0.0, time.time() - ts)
        if diff < 5:
            return "just now"
        if diff < 60:
            return f"{int(diff)}s ago"
        if diff < 3600:
            return f"{int(diff // 60)}m ago"
        if diff < 86400:
            return f"{int(diff // 3600)}h ago"
        return f"{int(diff // 86400)}d ago"

    @staticmethod
    def formatNumber(num: float, decimals: int = 2) -> str:
        return f"{float(num):,.{int(decimals)}f}"

    # ------------------------------------------------------------------
    # Validators
    # ------------------------------------------------------------------

    @staticmethod
    def isEmail(val: str) -> bool:
        return bool(_EMAIL_RE.match(str(val or "").strip()))

    @staticmethod
    def isUrl(val: str) -> bool:
        try:
            u = urllib.parse.urlparse(str(val))
            return u.scheme in ("http", "https") and bool(u.netloc)
        except Exception:
            return False

    is_url = isUrl

    @staticmethod
    def isIPv4(val: str) -> bool:
        try:
            ipaddress.IPv4Address(str(val).strip())
            return True
        except ValueError:
            return False

    @staticmethod
    def isIPv6(val: str) -> bool:
        try:
            ipaddress.IPv6Address(str(val).strip())
            return True
        except ValueError:
            return False

    @staticmethod
    def isPort(val: int | str) -> bool:
        try:
            p = int(val)
            return 1 <= p <= 65535
        except (ValueError, TypeError):
            return False

    @staticmethod
    def isSemver(val: str) -> bool:
        return bool(_SEMVER_RE.match(str(val or "").strip()))

    @staticmethod
    def isJson(val: str) -> bool:
        try:
            json.loads(str(val))
            return True
        except Exception:
            return False

    @staticmethod
    def isHex(val: str) -> bool:
        s = str(val or "").strip()
        return bool(s) and bool(_HEX_RE.match(s))

    @staticmethod
    def isAlphanumeric(val: str) -> bool:
        s = str(val or "")
        return bool(s) and bool(_ALNUM_RE.match(s))

    @staticmethod
    def isUUID(val: str) -> bool:
        return bool(_UUID_RE.match(str(val or "").strip()))


# ---------------------------------------------------------------------------
# Generic Stdlib Collections
# ---------------------------------------------------------------------------


class Stack(Generic[T]):
    def __init__(self, items: Sequence[T] | None = None) -> None:
        self._items: list[T] = list(items or [])

    def push(self, item: T) -> None:
        self._items.append(item)

    def pop(self) -> T | None:
        return self._items.pop() if self._items else None

    def peek(self) -> T | None:
        return self._items[-1] if self._items else None

    def isEmpty(self) -> bool:
        return len(self._items) == 0

    is_empty = isEmpty

    def size(self) -> int:
        return len(self._items)

    def toArray(self) -> list[T]:
        return list(self._items)

    to_array = toArray

    def clear(self) -> None:
        self._items.clear()

    def __len__(self) -> int:
        return len(self._items)


class Queue(Generic[T]):
    def __init__(self, items: Sequence[T] | None = None) -> None:
        self._items: deque[T] = deque(items or [])

    def enqueue(self, item: T) -> None:
        self._items.append(item)

    def dequeue(self) -> T | None:
        return self._items.popleft() if self._items else None

    def peek(self) -> T | None:
        return self._items[0] if self._items else None

    def isEmpty(self) -> bool:
        return len(self._items) == 0

    is_empty = isEmpty

    def size(self) -> int:
        return len(self._items)

    def toArray(self) -> list[T]:
        return list(self._items)

    to_array = toArray

    def clear(self) -> None:
        self._items.clear()

    def __len__(self) -> int:
        return len(self._items)


class SetCollection(Generic[T]):
    def __init__(self, items: Sequence[T] | None = None) -> None:
        self._set: set[T] = set(items or [])

    def add(self, item: T) -> None:
        self._set.add(item)

    def remove(self, item: T) -> bool:
        if item in self._set:
            self._set.remove(item)
            return True
        return False

    def has(self, item: T) -> bool:
        return item in self._set

    def size(self) -> int:
        return len(self._set)

    def toArray(self) -> list[T]:
        return list(self._set)

    to_array = toArray

    def clear(self) -> None:
        self._set.clear()

    def union(self, other: "SetCollection[T]") -> "SetCollection[T]":
        return SetCollection(list(self._set | other._set))

    def intersect(self, other: "SetCollection[T]") -> "SetCollection[T]":
        return SetCollection(list(self._set & other._set))

    def difference(self, other: "SetCollection[T]") -> "SetCollection[T]":
        return SetCollection(list(self._set - other._set))

    def __len__(self) -> int:
        return len(self._set)

    def __contains__(self, item: object) -> bool:
        return item in self._set


class RingBuffer(Generic[T]):
    def __init__(self, capacity: int) -> None:
        if capacity <= 0:
            raise ValueError("RingBuffer capacity must be > 0")
        self.capacity = int(capacity)
        self._buf: deque[T] = deque(maxlen=self.capacity)

    def push(self, item: T) -> None:
        self._buf.append(item)

    def pop(self) -> T | None:
        return self._buf.popleft() if self._buf else None

    def peek(self) -> T | None:
        return self._buf[0] if self._buf else None

    def isFull(self) -> bool:
        return len(self._buf) == self.capacity

    is_full = isFull

    def isEmpty(self) -> bool:
        return len(self._buf) == 0

    is_empty = isEmpty

    def size(self) -> int:
        return len(self._buf)

    def toArray(self) -> list[T]:
        return list(self._buf)

    to_array = toArray

    def clear(self) -> None:
        self._buf.clear()

    def __len__(self) -> int:
        return len(self._buf)


class MinHeap(Generic[T]):
    def __init__(self, key: Callable[[T], Any] | None = None) -> None:
        self._key = key
        self._seq = 0
        self._heap: list[tuple[Any, int, T]] = []

    def push(self, item: T) -> None:
        k = self._key(item) if self._key is not None else item
        heapq.heappush(self._heap, (k, self._seq, item))
        self._seq += 1

    def pop(self) -> T | None:
        if not self._heap:
            return None
        return heapq.heappop(self._heap)[2]

    def peek(self) -> T | None:
        return self._heap[0][2] if self._heap else None

    def size(self) -> int:
        return len(self._heap)

    def isEmpty(self) -> bool:
        return len(self._heap) == 0

    is_empty = isEmpty

    def toArray(self) -> list[T]:
        return [entry[2] for entry in sorted(self._heap)]

    to_array = toArray

    def clear(self) -> None:
        self._heap.clear()

    def __len__(self) -> int:
        return len(self._heap)


class PriorityQueue(Generic[T]):
    def __init__(self) -> None:
        self._seq = 0
        self._heap: list[tuple[float, int, T]] = []

    def enqueue(self, item: T, priority: float = 0.0) -> None:
        heapq.heappush(self._heap, (float(priority), self._seq, item))
        self._seq += 1

    def dequeue(self) -> T | None:
        if not self._heap:
            return None
        return heapq.heappop(self._heap)[2]

    def peek(self) -> T | None:
        return self._heap[0][2] if self._heap else None

    def size(self) -> int:
        return len(self._heap)

    def isEmpty(self) -> bool:
        return len(self._heap) == 0

    is_empty = isEmpty

    def clear(self) -> None:
        self._heap.clear()

    def __len__(self) -> int:
        return len(self._heap)


class LRUCache(Generic[K, V]):
    def __init__(self, capacity: int = 128) -> None:
        if capacity <= 0:
            raise ValueError("LRUCache capacity must be > 0")
        self.capacity = int(capacity)
        self._cache: OrderedDict[K, V] = OrderedDict()

    def get(self, key: K, default: V | None = None) -> V | None:
        if key not in self._cache:
            return default
        self._cache.move_to_end(key)
        return self._cache[key]

    def set(self, key: K, value: V) -> None:
        if key in self._cache:
            self._cache.move_to_end(key)
        self._cache[key] = value
        while len(self._cache) > self.capacity:
            self._cache.popitem(last=False)

    def has(self, key: K) -> bool:
        return key in self._cache

    def delete(self, key: K) -> bool:
        if key in self._cache:
            del self._cache[key]
            return True
        return False

    def size(self) -> int:
        return len(self._cache)

    def clear(self) -> None:
        self._cache.clear()

    def keys(self) -> list[K]:
        return list(self._cache.keys())

    def __len__(self) -> int:
        return len(self._cache)


stdlib = Stdlib

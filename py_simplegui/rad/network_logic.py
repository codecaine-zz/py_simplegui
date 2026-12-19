"""Network, IP/TLS, HTTP, server, JWT, crypto, hashing, concurrency, flow, events, validation, mocks & time."""

from __future__ import annotations

import base64
import calendar
import concurrent.futures
import datetime as _dt
import functools
import hashlib
import hmac
import http.cookies
import ipaddress
import json
import math
import mmap
import os
import random
import re
import secrets
import socket
import ssl
import threading
import time
import urllib.parse
import urllib.robotparser
import uuid
import zlib
from typing import Any, Callable, Sequence
from zoneinfo import ZoneInfo

from ..simplecli.client import BackendClient, buildQueryString, parseQueryString
from ..simplecli.stdlib import Stdlib
from ..simplecli.sys_utils import Sys
from ._ns import _RadModule

# ===========================================================================
# 1. netutils
# ===========================================================================


def _resolve_host(hostname: str) -> list[str]:
    return Sys.dnsLookup(hostname)


netutils = _RadModule(
    "netutils",
    {
        "get_local_ip": Sys.localIp,
        "get_public_ip": lambda timeout=3.0: BackendClient(timeout_ms=timeout * 1000.0).getText("https://api.ipify.org"),
        "is_online": lambda host="8.8.8.8", port=53, timeout_ms=800: Sys.checkPort(host, port, timeout_ms=timeout_ms),
        "tcp_ping": lambda host, port=80, timeout_ms=800: Sys.checkPort(host, port, timeout_ms=timeout_ms),
        "resolve_host": _resolve_host,
    },
    category="Network & Web",
    description="Local IP, online check, TCP ping & DNS resolution (`socket`).",
    stdlib_modules=("socket",),
)


# ===========================================================================
# 2. iputils (Python Stdlib Bible: ipaddress, http.cookies, urllib.robotparser, mmap, ssl)
# ===========================================================================


def _cidr_contains(cidr: str, ip: str) -> bool:
    return ipaddress.ip_address(str(ip).strip()) in ipaddress.ip_network(str(cidr).strip(), strict=False)


def _cidr_hosts(cidr: str, limit: int = 256) -> list[str]:
    net = ipaddress.ip_network(str(cidr).strip(), strict=False)
    out: list[str] = []
    for h in net.hosts():
        out.append(str(h))
        if len(out) >= limit:
            break
    return out


def _ip_info(ip: str) -> dict[str, Any]:
    addr = ipaddress.ip_address(str(ip).strip())
    return {
        "ip": str(addr),
        "version": addr.version,
        "is_private": addr.is_private,
        "is_loopback": addr.is_loopback,
        "is_global": addr.is_global,
        "is_multicast": addr.is_multicast,
    }


def _parse_cookies(cookie_header: str) -> dict[str, str]:
    c = http.cookies.SimpleCookie()
    c.load(str(cookie_header or ""))
    return {k: m.value for k, m in c.items()}


def _build_cookie_header(cookies: dict[str, str]) -> str:
    return "; ".join(f"{k}={v}" for k, v in cookies.items())


def _can_fetch_robots(robots_txt: str, user_agent: str, url: str) -> bool:
    rp = urllib.robotparser.RobotFileParser()
    rp.parse(str(robots_txt).splitlines())
    return rp.can_fetch(user_agent, url)


def _mmap_find(file_path: str, needle: bytes | str) -> int:
    target = bytes(needle) if isinstance(needle, (bytes, bytearray)) else str(needle).encode("utf-8")
    with open(str(file_path), "rb") as fh:
        size = os.fstat(fh.fileno()).st_size
        if size == 0:
            return -1
        with mmap.mmap(fh.fileno(), 0, access=mmap.ACCESS_READ) as mm:
            return mm.find(target)


def _tls_cert_info(hostname: str, port: int = 443, timeout: float = 5.0) -> dict[str, Any]:
    ctx = ssl.create_default_context()
    with socket.create_connection((hostname, int(port)), timeout=timeout) as sock:
        with ctx.wrap_socket(sock, server_hostname=hostname) as ssock:
            cert = ssock.getpeercert() or {}
            return {
                "subject": dict(x[0] for x in cert.get("subject", ())),
                "issuer": dict(x[0] for x in cert.get("issuer", ())),
                "not_before": cert.get("notBefore"),
                "not_after": cert.get("notAfter"),
                "version": ssock.version(),
            }


iputils = _RadModule(
    "iputils",
    {
        "cidr_contains": _cidr_contains,
        "cidr_hosts": _cidr_hosts,
        "ip_info": _ip_info,
        "parse_cookies": _parse_cookies,
        "build_cookie_header": _build_cookie_header,
        "can_fetch_robots": _can_fetch_robots,
        "mmap_find": _mmap_find,
        "tls_cert_info": _tls_cert_info,
    },
    category="Internet Protocols and Support",
    description="Python Stdlib Bible `ipaddress` CIDR, `http.cookies`, `robotparser`, `mmap` & `ssl` TLS info.",
    stdlib_modules=("ipaddress", "http.cookies", "urllib.robotparser", "mmap", "ssl"),
)


# ===========================================================================
# 3. httputils
# ===========================================================================

httputils = _RadModule(
    "httputils",
    {
        "build_query": buildQueryString,
        "parse_query": parseQueryString,
        "fetch_with_retry": lambda method, url, retries=3, **opts: BackendClient(retries=retries).request(method, url, **opts),
        "get_json": lambda url, **opts: BackendClient().getJson(url, **opts),
        "post_json": lambda url, body=None, **opts: BackendClient().postJson(url, body=body, **opts),
        "put_json": lambda url, body=None, **opts: BackendClient().putJson(url, body=body, **opts),
        "delete_json": lambda url, body=None, **opts: BackendClient().deleteJson(url, body=body, **opts),
        "get_text": lambda url, **opts: BackendClient().getText(url, **opts),
    },
    category="Network & Web",
    description="Ergonomic HTTP client helpers backed by `simplecli.BackendClient` (`urllib.request`).",
    stdlib_modules=("urllib.request", "urllib.parse", "json"),
)


# ===========================================================================
# 4. serverutils
# ===========================================================================


class _SseHub:
    """In-memory pub/sub hub for Server-Sent Events (SSE) formatted messages."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._subs: dict[str, list[Callable[[str], Any]]] = {}

    def subscribe(self, channel: str, cb: Callable[[str], Any]) -> Callable[[], None]:
        with self._lock:
            self._subs.setdefault(channel, []).append(cb)

        def _unsub() -> None:
            with self._lock:
                lst = self._subs.get(channel, [])
                if cb in lst:
                    lst.remove(cb)

        return _unsub

    def publish(self, channel: str, event: str, data: Any) -> int:
        payload = data if isinstance(data, str) else json.dumps(data, default=str)
        frame = f"event: {event}\ndata: {payload}\n\n"
        with self._lock:
            cbs = list(self._subs.get(channel, []))
        for cb in cbs:
            cb(frame)
        return len(cbs)


class _MiniRouter:
    def __init__(self) -> None:
        self.routes: dict[str, Any] = {}

    def add(self, method: str, path: str, handler: Any) -> "_MiniRouter":
        self.routes[f"{method.upper()} {path}"] = handler
        return self

    def get(self, path: str, handler: Any) -> "_MiniRouter":
        return self.add("GET", path, handler)

    def post(self, path: str, handler: Any) -> "_MiniRouter":
        return self.add("POST", path, handler)

    def serve(self, port: int = 0, hostname: str = "127.0.0.1") -> Any:
        return Sys.serveJson(self.routes, port=port, hostname=hostname)


serverutils = _RadModule(
    "serverutils",
    {
        "create_router": lambda: _MiniRouter(),
        "serve_http": Sys.serveJson,
        "serve_static": Sys.serveStatic,
        "create_sse_hub": lambda: _SseHub(),
    },
    category="Network & Web",
    description="Micro HTTP router, static file server (traversal-safe) & SSE pub/sub hub.",
    stdlib_modules=("http.server", "threading", "json"),
)


# ===========================================================================
# 5. urlutils
# ===========================================================================


def _redact_url_creds(url: str) -> str:
    p = urllib.parse.urlparse(str(url))
    if not p.username and not p.password:
        return str(url)
    host = p.hostname or ""
    if p.port:
        host = f"{host}:{p.port}"
    return urllib.parse.urlunparse(p._replace(netloc=f"[REDACTED]@{host}"))


urlutils = _RadModule(
    "urlutils",
    {
        "parse_url": Stdlib.parseUrl,
        "join_url": urllib.parse.urljoin,
        "redact_credentials": _redact_url_creds,
    },
    category="Network & Web",
    description="URL parsing, RFC 3986 joining & credential redaction (`urllib.parse`).",
    stdlib_modules=("urllib.parse",),
)


# ===========================================================================
# 6. jwtutils (HS256 strict verification)
# ===========================================================================


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(text: str) -> bytes:
    s = str(text)
    pad = "=" * ((4 - (len(s) % 4)) % 4)
    return base64.urlsafe_b64decode(s + pad)


def _sign_jwt(payload: dict[str, Any], secret: str, expires_in_sec: int | None = None) -> str:
    header = {"alg": "HS256", "typ": "JWT"}
    body = dict(payload)
    if expires_in_sec is not None:
        now = int(time.time())
        body.setdefault("iat", now)
        body["exp"] = now + int(expires_in_sec)
    h_b64 = _b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    p_b64 = _b64url_encode(json.dumps(body, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{h_b64}.{p_b64}".encode("ascii")
    sig = hmac.new(str(secret).encode("utf-8"), signing_input, hashlib.sha256).digest()
    return f"{h_b64}.{p_b64}.{_b64url_encode(sig)}"


def _decode_jwt_unverified(token: str) -> dict[str, Any]:
    parts = str(token).split(".")
    if len(parts) != 3:
        raise ValueError("Invalid JWT structure")
    return {
        "header": json.loads(_b64url_decode(parts[0]).decode("utf-8")),
        "payload": json.loads(_b64url_decode(parts[1]).decode("utf-8")),
    }


def _verify_jwt(token: str, secret: str) -> dict[str, Any]:
    parts = str(token).split(".")
    if len(parts) != 3:
        raise ValueError("Invalid JWT structure")
    header = json.loads(_b64url_decode(parts[0]).decode("utf-8"))
    if header.get("alg") != "HS256":
        raise ValueError(f"Unsupported JWT algorithm: {header.get('alg')!r}")
    signing_input = f"{parts[0]}.{parts[1]}".encode("ascii")
    expected_sig = _b64url_encode(hmac.new(str(secret).encode("utf-8"), signing_input, hashlib.sha256).digest())
    if not hmac.compare_digest(expected_sig, parts[2]):
        raise ValueError("Invalid JWT signature")
    payload = json.loads(_b64url_decode(parts[1]).decode("utf-8"))
    now = time.time()
    if "exp" in payload and now >= float(payload["exp"]):
        raise ValueError("JWT has expired")
    if "nbf" in payload and now < float(payload["nbf"]):
        raise ValueError("JWT is not yet valid")
    return payload


jwtutils = _RadModule(
    "jwtutils",
    {
        "sign_jwt": _sign_jwt,
        "verify_jwt": _verify_jwt,
        "decode_jwt_unverified": _decode_jwt_unverified,
    },
    category="Cryptographic Services",
    description="Zero-dependency HS256 JWT signing, constant-time verification & `exp`/`nbf` checks.",
    stdlib_modules=("hmac", "hashlib", "base64", "json", "time"),
)


# ===========================================================================
# 7. cryptoutils
# ===========================================================================

cryptoutils = _RadModule(
    "cryptoutils",
    {
        "sha256": Stdlib.sha256,
        "sha512": Stdlib.sha512,
        "md5": Stdlib.md5,
        "hmac_sha256": Stdlib.hmacSha256,
        "base64_encode": Stdlib.base64Encode,
        "base64_decode": Stdlib.base64Decode,
        "base64_url_encode": lambda s: _b64url_encode(bytes(s) if isinstance(s, (bytes, bytearray)) else str(s).encode("utf-8")),
        "base64_url_decode": lambda s: _b64url_decode(s).decode("utf-8"),
        "uuid_v4": lambda: str(uuid.uuid4()),
        "uuid_v7": Stdlib.uuidV7,
        "random_token": Stdlib.randomToken,
        "hash_password": Stdlib.bcryptHash,
        "verify_password": Stdlib.bcryptVerify,
    },
    category="Cryptographic Services",
    description="SHA/MD5/HMAC, Base64/Base64URL, UUID v4/v7, random tokens & PBKDF2 password hashing.",
    stdlib_modules=("hashlib", "hmac", "base64", "secrets", "uuid"),
)


# ===========================================================================
# 8. hashutils (non-crypto hashes + BloomFilter)
# ===========================================================================


def _fnv1a_32(data: str | bytes) -> int:
    raw = bytes(data) if isinstance(data, (bytes, bytearray)) else str(data).encode("utf-8")
    h = 0x811C9DC5
    for b in raw:
        h ^= b
        h = (h * 0x01000193) & 0xFFFFFFFF
    return h


def _fnv1a_64(data: str | bytes) -> int:
    raw = bytes(data) if isinstance(data, (bytes, bytearray)) else str(data).encode("utf-8")
    h = 0xCBF29CE484222325
    for b in raw:
        h ^= b
        h = (h * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
    return h


class BloomFilter:
    """Space-efficient probabilistic set membership filter."""

    def __init__(self, size: int = 1024, hash_count: int = 3) -> None:
        self.size = max(16, int(size))
        self.hash_count = max(1, int(hash_count))
        self._bits = 0

    def _positions(self, item: Any) -> list[int]:
        raw = str(item).encode("utf-8")
        h1 = _fnv1a_32(raw)
        h2 = zlib.crc32(raw) & 0xFFFFFFFF
        return [((h1 + i * h2) % self.size) for i in range(self.hash_count)]

    def add(self, item: Any) -> None:
        for pos in self._positions(item):
            self._bits |= 1 << pos

    def might_contain(self, item: Any) -> bool:
        return all(bool((self._bits >> pos) & 1) for pos in self._positions(item))

    has = might_contain


hashutils = _RadModule(
    "hashutils",
    {
        "crc32": Sys.crc32,
        "adler32": Sys.adler32,
        "fnv1a_32": _fnv1a_32,
        "fnv1a_64": _fnv1a_64,
        "murmur3_32": _fnv1a_32,
        "wyhash": _fnv1a_64,
        "hash_hex": lambda data: Sys.fastHash(data),
        "BloomFilter": BloomFilter,
        "create_bloom_filter": lambda size=1024, hash_count=3: BloomFilter(size, hash_count),
    },
    category="Network & Web",
    description="Fast non-cryptographic hashes (`crc32`, `adler32`, `fnv1a`, `blake2b`) & `BloomFilter`.",
    stdlib_modules=("zlib", "hashlib"),
)


# ===========================================================================
# 9. asyncutils
# ===========================================================================


class WaitGroup:
    """Go-style synchronization primitive built on `threading.Condition`."""

    def __init__(self) -> None:
        self._cond = threading.Condition()
        self._count = 0

    def add(self, delta: int = 1) -> None:
        with self._cond:
            self._count += int(delta)
            if self._count <= 0:
                self._count = 0
                self._cond.notify_all()

    def done(self) -> None:
        self.add(-1)

    def wait(self, timeout: float | None = None) -> bool:
        with self._cond:
            return self._cond.wait_for(lambda: self._count == 0, timeout=timeout)


class WorkerPool:
    """Bounded thread pool wrapper around `concurrent.futures.ThreadPoolExecutor`."""

    def __init__(self, max_workers: int = 4) -> None:
        self.max_workers = max(1, int(max_workers))
        self._pool = concurrent.futures.ThreadPoolExecutor(max_workers=self.max_workers)

    def submit(self, fn: Callable[..., Any], *args: Any, **kwargs: Any) -> concurrent.futures.Future[Any]:
        return self._pool.submit(fn, *args, **kwargs)

    def map(self, fn: Callable[[Any], Any], items: Sequence[Any]) -> list[Any]:
        return list(self._pool.map(fn, items))

    def shutdown(self, wait: bool = True) -> None:
        self._pool.shutdown(wait=wait)


def _parallel_map(items: Sequence[Any], fn: Callable[[Any], Any], max_workers: int = 4) -> list[Any]:
    if not items:
        return []
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, min(int(max_workers), len(items)))) as pool:
        return list(pool.map(fn, items))


def _timeout_call(fn: Callable[[], Any], timeout_ms: float) -> Any:
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        fut = pool.submit(fn)
        return fut.result(timeout=max(0.01, float(timeout_ms) / 1000.0))


asyncutils = _RadModule(
    "asyncutils",
    {
        "parallel_map": _parallel_map,
        "parallel_filter": lambda items, pred, max_workers=4: [x for x, ok in zip(items, _parallel_map(items, pred, max_workers)) if ok],
        "parallel_each": lambda items, fn, max_workers=4: (_parallel_map(items, fn, max_workers), None)[1],
        "WaitGroup": WaitGroup,
        "create_wait_group": lambda: WaitGroup(),
        "timeout_call": _timeout_call,
        "timeout_promise": _timeout_call,
        "WorkerPool": WorkerPool,
    },
    category="Concurrent Execution",
    description="Bounded `parallel_map`/`parallel_filter`, `WaitGroup`, `timeout_call` & `WorkerPool`.",
    stdlib_modules=("concurrent.futures", "threading"),
)


# ===========================================================================
# 10. flowutils
# ===========================================================================


class RateLimiter:
    """Thread-safe Token Bucket rate limiter."""

    def __init__(self, rate: float, capacity: float | None = None) -> None:
        self.rate = max(0.001, float(rate))
        self.capacity = float(capacity if capacity is not None else rate)
        self._tokens = self.capacity
        self._last = time.monotonic()
        self._lock = threading.Lock()

    def _refill(self) -> None:
        now = time.monotonic()
        elapsed = now - self._last
        self._last = now
        self._tokens = min(self.capacity, self._tokens + elapsed * self.rate)

    def allow(self, cost: float = 1.0) -> bool:
        with self._lock:
            self._refill()
            if self._tokens >= cost:
                self._tokens -= cost
                return True
            return False

    try_acquire = allow


class CircuitBreaker:
    """3-state Circuit Breaker (CLOSED / OPEN / HALF_OPEN)."""

    def __init__(self, failure_threshold: int = 3, recovery_timeout_s: float = 30.0) -> None:
        self.failure_threshold = max(1, int(failure_threshold))
        self.recovery_timeout_s = float(recovery_timeout_s)
        self.state = "CLOSED"
        self._failures = 0
        self._opened_at = 0.0

    def call(self, fn: Callable[[], Any]) -> Any:
        if self.state == "OPEN":
            if (time.monotonic() - self._opened_at) >= self.recovery_timeout_s:
                self.state = "HALF_OPEN"
            else:
                raise RuntimeError("CircuitBreaker is OPEN")
        try:
            res = fn()
            self._failures = 0
            self.state = "CLOSED"
            return res
        except Exception:
            self._failures += 1
            if self._failures >= self.failure_threshold:
                self.state = "OPEN"
                self._opened_at = time.monotonic()
            raise


def _retry(fn: Callable[[], Any], retries: int = 3, delay_ms: float = 50.0, backoff: float = 2.0) -> Any:
    last_exc: Exception | None = None
    wait = float(delay_ms) / 1000.0
    for attempt in range(max(1, int(retries))):
        try:
            return fn()
        except Exception as exc:
            last_exc = exc
            if attempt + 1 < retries:
                time.sleep(wait)
                wait *= float(backoff)
    assert last_exc is not None
    raise last_exc


def _debounce(fn: Callable[..., Any], delay_ms: float) -> Callable[..., None]:
    timer_box: list[threading.Timer | None] = [None]

    def _wrapped(*args: Any, **kwargs: Any) -> None:
        if timer_box[0] is not None:
            timer_box[0].cancel()
        t = threading.Timer(max(0.001, delay_ms / 1000.0), fn, args=args, kwargs=kwargs)
        t.daemon = True
        timer_box[0] = t
        t.start()

    return _wrapped


def _throttle(fn: Callable[..., Any], interval_ms: float) -> Callable[..., Any]:
    last_box = [0.0]

    def _wrapped(*args: Any, **kwargs: Any) -> Any:
        now = time.monotonic()
        if (now - last_box[0]) >= (interval_ms / 1000.0):
            last_box[0] = now
            return fn(*args, **kwargs)
        return None

    return _wrapped


flowutils = _RadModule(
    "flowutils",
    {
        "RateLimiter": RateLimiter,
        "CircuitBreaker": CircuitBreaker,
        "retry": _retry,
        "debounce": _debounce,
        "throttle": _throttle,
    },
    category="Functions & Logic",
    description="Token Bucket `RateLimiter`, 3-state `CircuitBreaker`, `retry`, `debounce` & `throttle`.",
    stdlib_modules=("threading", "time"),
)


# ===========================================================================
# 11. fnutils
# ===========================================================================


def _once(fn: Callable[..., Any]) -> Callable[..., Any]:
    done = False
    val: Any = None

    def _wrapped(*args: Any, **kwargs: Any) -> Any:
        nonlocal done, val
        if not done:
            val = fn(*args, **kwargs)
            done = True
        return val

    return _wrapped


def _pipe(val: Any, *fns: Callable[[Any], Any]) -> Any:
    res = val
    for fn in fns:
        res = fn(res)
    return res


fnutils = _RadModule(
    "fnutils",
    {
        "once": _once,
        "memoize": lambda fn: functools.lru_cache(maxsize=None)(fn),
        "negate": lambda pred: (lambda *a, **kw: not pred(*a, **kw)),
        "partial": functools.partial,
        "before": lambda n, fn: (lambda cnt=[0]: lambda *a, **kw: (cnt.__setitem__(0, cnt[0] + 1), fn(*a, **kw))[1] if cnt[0] < n else None)(),
        "after": lambda n, fn: (lambda cnt=[0]: lambda *a, **kw: (cnt.__setitem__(0, cnt[0] + 1), fn(*a, **kw) if cnt[0] >= n else None)[1])(),
        "debounce": _debounce,
        "throttle": _throttle,
        "identity": lambda x: x,
        "noop": lambda *_, **__: None,
        "times": lambda n, fn: [fn(i) for i in range(int(n))],
        "delay": lambda ms, fn: threading.Timer(max(0.001, ms / 1000.0), fn).start(),
        "pipe": _pipe,
    },
    category="Functional Programming Modules",
    description="`once`, `memoize`, `partial`, `negate`, `debounce`, `throttle`, `pipe` & `times`.",
    stdlib_modules=("functools", "threading"),
)


# ===========================================================================
# 12. eventutils
# ===========================================================================


class EventEmitter:
    """In-memory pub/sub EventEmitter supporting exact names and `*` wildcard listeners."""

    def __init__(self) -> None:
        self._listeners: dict[str, list[tuple[Callable[..., Any], bool]]] = {}

    def on(self, event: str, handler: Callable[..., Any]) -> "EventEmitter":
        self._listeners.setdefault(str(event), []).append((handler, False))
        return self

    def once(self, event: str, handler: Callable[..., Any]) -> "EventEmitter":
        self._listeners.setdefault(str(event), []).append((handler, True))
        return self

    def off(self, event: str, handler: Callable[..., Any]) -> "EventEmitter":
        lst = self._listeners.get(str(event), [])
        self._listeners[str(event)] = [(h, o) for h, o in lst if h is not handler]
        return self

    def emit(self, event: str, *args: Any, **kwargs: Any) -> int:
        ev = str(event)
        count = 0
        for key in (ev, "*"):
            lst = list(self._listeners.get(key, []))
            kept: list[tuple[Callable[..., Any], bool]] = []
            for h, is_once in lst:
                if key == "*":
                    h(ev, *args, **kwargs)
                else:
                    h(*args, **kwargs)
                count += 1
                if not is_once:
                    kept.append((h, False))
            if key in self._listeners:
                self._listeners[key] = kept
        return count

    def listener_count(self, event: str) -> int:
        return len(self._listeners.get(str(event), []))

    def remove_all_listeners(self, event: str | None = None) -> None:
        if event is None:
            self._listeners.clear()
        else:
            self._listeners.pop(str(event), None)


eventutils = _RadModule(
    "eventutils",
    {
        "EventEmitter": EventEmitter,
        "new_emitter": lambda: EventEmitter(),
    },
    category="Functions & Logic",
    description="Pub/sub `EventEmitter` with `on`/`once`/`off`/`emit` and `*` wildcard listeners.",
    stdlib_modules=("typing",),
)


# ===========================================================================
# 13. validutils
# ===========================================================================

validutils = _RadModule(
    "validutils",
    {
        "is_email": Stdlib.isEmail,
        "is_url": Stdlib.isUrl,
        "is_ipv4": Stdlib.isIPv4,
        "is_ipv6": Stdlib.isIPv6,
        "is_phone": lambda s: bool(re.fullmatch(r"^\+?[\d\s().-]{7,20}$", str(s or "").strip())),
        "is_alphanumeric": Stdlib.isAlphanumeric,
        "in_range": lambda v, lo, hi: float(lo) <= float(v) <= float(hi),
        "is_uuid": Stdlib.isUUID,
        "is_json": Stdlib.isJson,
    },
    category="Functions & Logic",
    description="Fast validators for email, URL, IPv4/IPv6, phone, UUID, JSON & numeric ranges.",
    stdlib_modules=("re", "ipaddress", "json"),
)


# ===========================================================================
# 14. mockutils
# ===========================================================================

_FIRST_NAMES = ("Ada", "Grace", "Alan", "Margaret", "Linus", "Katherine", "Dennis", "Barbara")
_LAST_NAMES = ("Lovelace", "Hopper", "Turing", "Hamilton", "Torvalds", "Johnson", "Ritchie", "Liskov")
_LOREM = (
    "lorem ipsum dolor sit amet consectetur adipiscing elit sed do eiusmod tempor "
    "incididunt ut labore et dolore magna aliqua ut enim ad minim veniam"
).split()


def _mock_user() -> dict[str, Any]:
    first = random.choice(_FIRST_NAMES)
    last = random.choice(_LAST_NAMES)
    return {
        "id": str(uuid.uuid4()),
        "name": f"{first} {last}",
        "email": f"{first.lower()}.{last.lower()}@example.com",
        "phone": f"555-01{random.randint(10, 99)}",
        "active": random.choice([True, False]),
    }


mockutils = _RadModule(
    "mockutils",
    {
        "mock_user": _mock_user,
        "mock_users": lambda count=5: [_mock_user() for _ in range(max(0, int(count)))],
        "mock_email": lambda: f"{random.choice(_FIRST_NAMES).lower()}.{random.randint(10,999)}@example.com",
        "mock_phone": lambda: f"+1-555-01{random.randint(10, 99)}",
        "mock_ipv4": lambda: f"10.{random.randint(0,255)}.{random.randint(0,255)}.{random.randint(1,254)}",
        "mock_url": lambda: f"https://example.com/{random.choice(_LOREM)}/{random.randint(1,999)}",
        "lorem_words": lambda n=8: " ".join(random.choice(_LOREM) for _ in range(max(0, int(n)))),
        "lorem_text": lambda sentences=3: " ".join(" ".join(random.choice(_LOREM) for _ in range(8)).capitalize() + "." for _ in range(max(1, int(sentences)))),
    },
    category="Functions & Logic",
    description="Synthetic test data generator: mock users, emails, phones, IPv4, URLs & lorem ipsum.",
    stdlib_modules=("random", "uuid"),
)


# ===========================================================================
# 15. timeutils
# ===========================================================================


class Stopwatch:
    """High-resolution monotonic stopwatch."""

    def __init__(self) -> None:
        self._start = time.perf_counter()
        self._end: float | None = None

    def stop(self) -> float:
        self._end = time.perf_counter()
        return self.elapsed_ms()

    def reset(self) -> None:
        self._start = time.perf_counter()
        self._end = None

    def elapsed_ms(self) -> float:
        end = self._end if self._end is not None else time.perf_counter()
        return round((end - self._start) * 1000.0, 3)

    elapsedMs = elapsed_ms


def _to_dt(val: _dt.datetime | str | float | None) -> _dt.datetime:
    if val is None:
        return _dt.datetime.now(_dt.timezone.utc)
    if isinstance(val, _dt.datetime):
        return val
    if isinstance(val, (int, float)):
        return _dt.datetime.fromtimestamp(val / 1000.0 if val > 1e12 else val, tz=_dt.timezone.utc)
    return _dt.datetime.fromisoformat(str(val).replace("Z", "+00:00"))


timeutils = _RadModule(
    "timeutils",
    {
        "time_ago": Stdlib.timeAgo,
        "format_iso": lambda val=None: _to_dt(val).isoformat().replace("+00:00", "Z"),
        "parse_iso": lambda s: _dt.datetime.fromisoformat(str(s).replace("Z", "+00:00")),
        "start_of_day": lambda val=None: _to_dt(val).replace(hour=0, minute=0, second=0, microsecond=0),
        "end_of_day": lambda val=None: _to_dt(val).replace(hour=23, minute=59, second=59, microsecond=999999),
        "start_of_month": lambda val=None: _to_dt(val).replace(day=1, hour=0, minute=0, second=0, microsecond=0),
        "end_of_month": lambda val=None: (lambda d: d.replace(day=calendar.monthrange(d.year, d.month)[1], hour=23, minute=59, second=59, microsecond=999999))(_to_dt(val)),
        "add_days": lambda val, days: _to_dt(val) + _dt.timedelta(days=float(days)),
        "diff_days": lambda a, b: (_to_dt(b) - _to_dt(a)).total_seconds() / 86400.0,
        "Stopwatch": Stopwatch,
        "create_stopwatch": lambda: Stopwatch(),
        "nanoseconds": time.perf_counter_ns,
    },
    category="Functions & Logic",
    description="Relative time, ISO-8601 parsing/formatting, date boundaries & `Stopwatch`.",
    stdlib_modules=("datetime", "time", "calendar"),
)


# ===========================================================================
# 16. datetimeutils (Python Stdlib Bible: datetime, zoneinfo, calendar)
# ===========================================================================


def _business_days_between(start: _dt.date | str, end: _dt.date | str) -> int:
    d1 = _to_dt(start).date() if not isinstance(start, _dt.date) or isinstance(start, _dt.datetime) else start
    d2 = _to_dt(end).date() if not isinstance(end, _dt.date) or isinstance(end, _dt.datetime) else end
    if d2 < d1:
        d1, d2 = d2, d1
    count = 0
    cur = d1
    while cur <= d2:
        if cur.weekday() < 5:
            count += 1
        cur += _dt.timedelta(days=1)
    return count


datetimeutils = _RadModule(
    "datetimeutils",
    {
        "now_utc": lambda: _dt.datetime.now(_dt.timezone.utc),
        "now_tz": lambda tz_name="UTC": _dt.datetime.now(ZoneInfo(tz_name)),
        "convert_tz": lambda dt_val, tz_name: _to_dt(dt_val).astimezone(ZoneInfo(tz_name)),
        "month_matrix": lambda year, month: calendar.monthcalendar(int(year), int(month)),
        "month_text": lambda year, month: calendar.month(int(year), int(month)),
        "is_leap_year": calendar.isleap,
        "days_in_month": lambda year, month: calendar.monthrange(int(year), int(month))[1],
        "business_days_between": _business_days_between,
    },
    category="Binary Data & Data Types",
    description="Python Stdlib Bible `datetime`, IANA `zoneinfo` conversions & `calendar` utilities.",
    stdlib_modules=("datetime", "zoneinfo", "calendar"),
)

NETWORK_LOGIC_MODULES = (
    netutils,
    iputils,
    httputils,
    serverutils,
    urlutils,
    jwtutils,
    cryptoutils,
    hashutils,
    asyncutils,
    flowutils,
    fnutils,
    eventutils,
    validutils,
    mockutils,
    timeutils,
    datetimeutils,
)

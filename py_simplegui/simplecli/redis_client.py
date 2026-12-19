"""Zero-dependency RESP2 TCP `NamespacedRedis` client + full thread-safe `InMemoryRedisClient`."""

from __future__ import annotations

import fnmatch
import json
import secrets
import socket
import threading
import time
import urllib.parse
from typing import Any, Callable, Sequence

_REDIS_MAX_LINE = 1024 * 1024
_REDIS_MAX_BULK = 32 * 1024 * 1024
_REDIS_MAX_ARRAY = 100_000


def _camel_to_method(cls: type, name: str) -> Any:
    parts = name.split("_")
    camel = parts[0] + "".join(p.capitalize() for p in parts[1:])
    if camel != name and camel in cls.__dict__:
        return camel
    return None


class InMemoryRedisClient:
    """Thread-safe pure-Python in-memory Redis clone supporting strings, hashes, lists, sets, zsets, TTLs, locks & pub/sub."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._kv: dict[str, tuple[str | bytes, float | None]] = {}
        self._hashes: dict[str, dict[str, str]] = {}
        self._lists: dict[str, list[str]] = {}
        self._sets: dict[str, set[str]] = {}
        self._zsets: dict[str, dict[str, float]] = {}
        self._expiries: dict[str, float] = {}
        self._subs: dict[str, list[Callable[[str, str], Any]]] = {}

    def _is_expired(self, key: str) -> bool:
        exp = self._expiries.get(key)
        if exp is not None and time.time() >= exp:
            self._purge_key(key)
            return True
        return False

    def _purge_key(self, key: str) -> None:
        self._kv.pop(key, None)
        self._hashes.pop(key, None)
        self._lists.pop(key, None)
        self._sets.pop(key, None)
        self._zsets.pop(key, None)
        self._expiries.pop(key, None)

    def _all_live_keys(self) -> list[str]:
        with self._lock:
            keys = set(self._kv) | set(self._hashes) | set(self._lists) | set(self._sets) | set(self._zsets)
            return [k for k in keys if not self._is_expired(k)]

    def ping(self, message: str | None = None) -> str:
        return str(message) if message is not None else "PONG"

    def get(self, key: str) -> str | None:
        with self._lock:
            if self._is_expired(key) or key not in self._kv:
                return None
            val, _ = self._kv[key]
            return val.decode("utf-8", errors="replace") if isinstance(val, (bytes, bytearray)) else str(val)

    def getBuffer(self, key: str) -> bytes | None:
        with self._lock:
            if self._is_expired(key) or key not in self._kv:
                return None
            val, _ = self._kv[key]
            return bytes(val) if isinstance(val, (bytes, bytearray)) else str(val).encode("utf-8")

    def set(
        self,
        key: str,
        value: str | bytes | bytearray,
        ex: float | None = None,
        px: float | None = None,
        nx: bool = False,
        xx: bool = False,
    ) -> str | None:
        with self._lock:
            live = (not self._is_expired(key)) and (key in self._kv)
            if nx and live:
                return None
            if xx and not live:
                return None
            self._purge_key(key)
            exp: float | None = None
            if px is not None:
                exp = time.time() + float(px) / 1000.0
            elif ex is not None:
                exp = time.time() + float(ex)
            stored: str | bytes = bytes(value) if isinstance(value, (bytes, bytearray)) else str(value)
            self._kv[key] = (stored, exp)
            if exp is not None:
                self._expiries[key] = exp
            return "OK"

    def compareAndDel(self, key: str, expected: str) -> int:
        with self._lock:
            if self._is_expired(key) or key not in self._kv:
                return 0
            cur = self.get(key)
            if cur == str(expected):
                self._purge_key(key)
                return 1
            return 0

    def delete(self, *keys: str) -> int:
        with self._lock:
            removed = 0
            for k in keys:
                if not self._is_expired(k) and (
                    k in self._kv or k in self._hashes or k in self._lists or k in self._sets or k in self._zsets
                ):
                    self._purge_key(k)
                    removed += 1
            return removed

    del_ = delete

    def exists(self, *keys: str) -> int:
        with self._lock:
            cnt = 0
            for k in keys:
                if not self._is_expired(k) and (
                    k in self._kv or k in self._hashes or k in self._lists or k in self._sets or k in self._zsets
                ):
                    cnt += 1
            return cnt

    def expire(self, key: str, seconds: float) -> int:
        with self._lock:
            if not self.exists(key):
                return 0
            self._expiries[key] = time.time() + float(seconds)
            if key in self._kv:
                self._kv[key] = (self._kv[key][0], self._expiries[key])
            return 1

    def pexpire(self, key: str, milliseconds: float) -> int:
        return self.expire(key, float(milliseconds) / 1000.0)

    def ttl(self, key: str) -> int:
        with self._lock:
            if not self.exists(key):
                return -2
            exp = self._expiries.get(key)
            if exp is None:
                return -1
            return max(0, int(exp - time.time()))

    def pttl(self, key: str) -> int:
        with self._lock:
            if not self.exists(key):
                return -2
            exp = self._expiries.get(key)
            if exp is None:
                return -1
            return max(0, int((exp - time.time()) * 1000.0))

    def persist(self, key: str) -> int:
        with self._lock:
            if not self.exists(key) or key not in self._expiries:
                return 0
            self._expiries.pop(key, None)
            if key in self._kv:
                self._kv[key] = (self._kv[key][0], None)
            return 1

    def incrby(self, key: str, amount: int = 1) -> int:
        with self._lock:
            cur_s = self.get(key)
            cur = int(cur_s) if cur_s is not None else 0
            nxt = cur + int(amount)
            exp = self._expiries.get(key)
            self._kv[key] = (str(nxt), exp)
            return nxt

    def incr(self, key: str) -> int:
        return self.incrby(key, 1)

    def decrby(self, key: str, amount: int = 1) -> int:
        return self.incrby(key, -int(amount))

    def decr(self, key: str) -> int:
        return self.incrby(key, -1)

    def mget(self, *keys: str) -> list[str | None]:
        with self._lock:
            return [self.get(k) for k in keys]

    def mset(self, *args: Any) -> str:
        with self._lock:
            if len(args) == 1 and isinstance(args[0], dict):
                for k, v in args[0].items():
                    self.set(str(k), str(v))
            else:
                for i in range(0, len(args) - 1, 2):
                    self.set(str(args[i]), str(args[i + 1]))
            return "OK"

    # Hashes
    def hset(self, key: str, *args: Any) -> int:
        with self._lock:
            self._is_expired(key)
            h = self._hashes.setdefault(key, {})
            added = 0
            if len(args) == 1 and isinstance(args[0], dict):
                for f, v in args[0].items():
                    fs = str(f)
                    if fs not in h:
                        added += 1
                    h[fs] = str(v)
            else:
                for i in range(0, len(args) - 1, 2):
                    fs = str(args[i])
                    if fs not in h:
                        added += 1
                    h[fs] = str(args[i + 1])
            return added

    def hget(self, key: str, field: str) -> str | None:
        with self._lock:
            if self._is_expired(key):
                return None
            return self._hashes.get(key, {}).get(str(field))

    def hgetall(self, key: str) -> dict[str, str]:
        with self._lock:
            if self._is_expired(key):
                return {}
            return dict(self._hashes.get(key, {}))

    def hdel(self, key: str, *fields: str) -> int:
        with self._lock:
            if self._is_expired(key) or key not in self._hashes:
                return 0
            removed = 0
            h = self._hashes[key]
            for f in fields:
                if str(f) in h:
                    del h[str(f)]
                    removed += 1
            if not h:
                del self._hashes[key]
            return removed

    def hexists(self, key: str, field: str) -> int:
        with self._lock:
            if self._is_expired(key):
                return 0
            return 1 if str(field) in self._hashes.get(key, {}) else 0

    def hkeys(self, key: str) -> list[str]:
        with self._lock:
            if self._is_expired(key):
                return []
            return list(self._hashes.get(key, {}).keys())

    def hvals(self, key: str) -> list[str]:
        with self._lock:
            if self._is_expired(key):
                return []
            return list(self._hashes.get(key, {}).values())

    def hlen(self, key: str) -> int:
        with self._lock:
            if self._is_expired(key):
                return 0
            return len(self._hashes.get(key, {}))

    def hincrby(self, key: str, field: str, amount: int = 1) -> int:
        with self._lock:
            self._is_expired(key)
            h = self._hashes.setdefault(key, {})
            cur = int(h.get(str(field), "0"))
            nxt = cur + int(amount)
            h[str(field)] = str(nxt)
            return nxt

    # Lists
    def lpush(self, key: str, *values: Any) -> int:
        with self._lock:
            self._is_expired(key)
            lst = self._lists.setdefault(key, [])
            for v in values:
                lst.insert(0, str(v))
            return len(lst)

    def rpush(self, key: str, *values: Any) -> int:
        with self._lock:
            self._is_expired(key)
            lst = self._lists.setdefault(key, [])
            for v in values:
                lst.append(str(v))
            return len(lst)

    def lpop(self, key: str) -> str | None:
        with self._lock:
            if self._is_expired(key) or not self._lists.get(key):
                return None
            return self._lists[key].pop(0)

    def rpop(self, key: str) -> str | None:
        with self._lock:
            if self._is_expired(key) or not self._lists.get(key):
                return None
            return self._lists[key].pop()

    def lrange(self, key: str, start: int, stop: int) -> list[str]:
        with self._lock:
            if self._is_expired(key) or key not in self._lists:
                return []
            lst = self._lists[key]
            n = len(lst)
            s = start if start >= 0 else max(0, n + start)
            e = stop if stop >= 0 else n + stop
            if e >= n:
                e = n - 1
            if s > e or s >= n:
                return []
            return list(lst[s : e + 1])

    def llen(self, key: str) -> int:
        with self._lock:
            if self._is_expired(key):
                return 0
            return len(self._lists.get(key, []))

    def lindex(self, key: str, index: int) -> str | None:
        with self._lock:
            if self._is_expired(key):
                return None
            lst = self._lists.get(key, [])
            try:
                return lst[int(index)]
            except IndexError:
                return None

    # Sets
    def sadd(self, key: str, *members: Any) -> int:
        with self._lock:
            self._is_expired(key)
            st = self._sets.setdefault(key, set())
            added = 0
            for m in members:
                ms = str(m)
                if ms not in st:
                    st.add(ms)
                    added += 1
            return added

    def srem(self, key: str, *members: Any) -> int:
        with self._lock:
            if self._is_expired(key) or key not in self._sets:
                return 0
            st = self._sets[key]
            removed = 0
            for m in members:
                ms = str(m)
                if ms in st:
                    st.remove(ms)
                    removed += 1
            if not st:
                del self._sets[key]
            return removed

    def smembers(self, key: str) -> list[str]:
        with self._lock:
            if self._is_expired(key):
                return []
            return sorted(self._sets.get(key, set()))

    def sismember(self, key: str, member: Any) -> int:
        with self._lock:
            if self._is_expired(key):
                return 0
            return 1 if str(member) in self._sets.get(key, set()) else 0

    def scard(self, key: str) -> int:
        with self._lock:
            if self._is_expired(key):
                return 0
            return len(self._sets.get(key, set()))

    # Sorted Sets
    def zadd(self, key: str, *args: Any) -> int:
        with self._lock:
            self._is_expired(key)
            z = self._zsets.setdefault(key, {})
            added = 0
            if len(args) == 1 and isinstance(args[0], dict):
                for member, score in args[0].items():
                    ms = str(member)
                    if ms not in z:
                        added += 1
                    z[ms] = float(score)
            else:
                for i in range(0, len(args) - 1, 2):
                    score = float(args[i])
                    ms = str(args[i + 1])
                    if ms not in z:
                        added += 1
                    z[ms] = score
            return added

    def zrange(self, key: str, start: int, stop: int, with_scores: bool = False) -> list[Any]:
        with self._lock:
            if self._is_expired(key) or key not in self._zsets:
                return []
            ordered = sorted(self._zsets[key].items(), key=lambda kv: (kv[1], kv[0]))
            n = len(ordered)
            s = start if start >= 0 else max(0, n + start)
            e = stop if stop >= 0 else n + stop
            if e >= n:
                e = n - 1
            if s > e or s >= n:
                return []
            sliced = ordered[s : e + 1]
            if with_scores:
                return [(m, sc) for m, sc in sliced]
            return [m for m, _ in sliced]

    def zrem(self, key: str, *members: Any) -> int:
        with self._lock:
            if self._is_expired(key) or key not in self._zsets:
                return 0
            z = self._zsets[key]
            removed = 0
            for m in members:
                ms = str(m)
                if ms in z:
                    del z[ms]
                    removed += 1
            if not z:
                del self._zsets[key]
            return removed

    def zscore(self, key: str, member: Any) -> str | None:
        with self._lock:
            if self._is_expired(key):
                return None
            val = self._zsets.get(key, {}).get(str(member))
            return None if val is None else str(val)

    def zcard(self, key: str) -> int:
        with self._lock:
            if self._is_expired(key):
                return 0
            return len(self._zsets.get(key, {}))

    def zrank(self, key: str, member: Any) -> int | None:
        with self._lock:
            if self._is_expired(key) or key not in self._zsets:
                return None
            ordered = [m for m, _ in sorted(self._zsets[key].items(), key=lambda kv: (kv[1], kv[0]))]
            try:
                return ordered.index(str(member))
            except ValueError:
                return None

    def keys(self, pattern: str = "*") -> list[str]:
        return [k for k in self._all_live_keys() if fnmatch.fnmatchcase(k, pattern)]

    def publish(self, channel: str, message: str) -> int:
        with self._lock:
            listeners = list(self._subs.get(channel, []))
        for cb in listeners:
            cb(channel, message)
        return len(listeners)

    def subscribe(self, channel: str, callback: Callable[[str, str], Any]) -> Callable[[], None]:
        with self._lock:
            self._subs.setdefault(channel, []).append(callback)

        def _unsub() -> None:
            with self._lock:
                lst = self._subs.get(channel, [])
                if callback in lst:
                    lst.remove(callback)

        return _unsub

    def info(self) -> str:
        return f"# Memory\nused_memory_keys:{len(self._all_live_keys())}\n"

    def close(self) -> None:
        with self._lock:
            self._subs.clear()

    def command(self, *args: Any) -> Any:
        if not args:
            raise ValueError("Redis command requires at least one argument")
        cmd = str(args[0]).upper()
        rest = args[1:]
        if cmd == "PING":
            return self.ping(str(rest[0]) if rest else None)
        if cmd == "GET":
            return self.get(str(rest[0]))
        if cmd == "SET":
            ex = px = None
            nx = xx = False
            i = 2
            while i < len(rest):
                opt = str(rest[i]).upper()
                if opt == "EX" and i + 1 < len(rest):
                    ex = float(rest[i + 1])
                    i += 2
                elif opt == "PX" and i + 1 < len(rest):
                    px = float(rest[i + 1])
                    i += 2
                elif opt == "NX":
                    nx = True
                    i += 1
                elif opt == "XX":
                    xx = True
                    i += 1
                else:
                    i += 1
            return self.set(str(rest[0]), rest[1], ex=ex, px=px, nx=nx, xx=xx)
        if cmd == "DEL":
            return self.delete(*(str(x) for x in rest))
        if cmd == "EXISTS":
            return self.exists(*(str(x) for x in rest))
        if cmd == "EXPIRE":
            return self.expire(str(rest[0]), float(rest[1]))
        if cmd == "PEXPIRE":
            return self.pexpire(str(rest[0]), float(rest[1]))
        if cmd == "TTL":
            return self.ttl(str(rest[0]))
        if cmd == "PTTL":
            return self.pttl(str(rest[0]))
        if cmd == "PERSIST":
            return self.persist(str(rest[0]))
        if cmd == "INCR":
            return self.incr(str(rest[0]))
        if cmd == "DECR":
            return self.decr(str(rest[0]))
        if cmd == "INCRBY":
            return self.incrby(str(rest[0]), int(rest[1]))
        if cmd == "DECRBY":
            return self.decrby(str(rest[0]), int(rest[1]))
        if cmd == "MGET":
            return self.mget(*(str(x) for x in rest))
        if cmd == "MSET":
            return self.mset(*rest)
        if cmd == "HGET":
            return self.hget(str(rest[0]), str(rest[1]))
        if cmd == "HSET":
            return self.hset(str(rest[0]), *rest[1:])
        if cmd == "HGETALL":
            return self.hgetall(str(rest[0]))
        if cmd == "HDEL":
            return self.hdel(str(rest[0]), *(str(x) for x in rest[1:]))
        if cmd == "HEXISTS":
            return self.hexists(str(rest[0]), str(rest[1]))
        if cmd == "HKEYS":
            return self.hkeys(str(rest[0]))
        if cmd == "HVALS":
            return self.hvals(str(rest[0]))
        if cmd == "HLEN":
            return self.hlen(str(rest[0]))
        if cmd == "HINCRBY":
            return self.hincrby(str(rest[0]), str(rest[1]), int(rest[2]))
        if cmd == "LPUSH":
            return self.lpush(str(rest[0]), *rest[1:])
        if cmd == "RPUSH":
            return self.rpush(str(rest[0]), *rest[1:])
        if cmd == "LPOP":
            return self.lpop(str(rest[0]))
        if cmd == "RPOP":
            return self.rpop(str(rest[0]))
        if cmd == "LRANGE":
            return self.lrange(str(rest[0]), int(rest[1]), int(rest[2]))
        if cmd == "LLEN":
            return self.llen(str(rest[0]))
        if cmd == "LINDEX":
            return self.lindex(str(rest[0]), int(rest[1]))
        if cmd == "SADD":
            return self.sadd(str(rest[0]), *rest[1:])
        if cmd == "SREM":
            return self.srem(str(rest[0]), *rest[1:])
        if cmd == "SMEMBERS":
            return self.smembers(str(rest[0]))
        if cmd == "SISMEMBER":
            return self.sismember(str(rest[0]), rest[1])
        if cmd == "SCARD":
            return self.scard(str(rest[0]))
        if cmd == "ZADD":
            return self.zadd(str(rest[0]), *rest[1:])
        if cmd == "ZRANGE":
            ws = any(str(x).upper() == "WITHSCORES" for x in rest[3:])
            return self.zrange(str(rest[0]), int(rest[1]), int(rest[2]), with_scores=ws)
        if cmd == "ZREM":
            return self.zrem(str(rest[0]), *rest[1:])
        if cmd == "ZSCORE":
            return self.zscore(str(rest[0]), rest[1])
        if cmd == "ZCARD":
            return self.zcard(str(rest[0]))
        if cmd == "ZRANK":
            return self.zrank(str(rest[0]), rest[1])
        if cmd == "KEYS":
            return self.keys(str(rest[0]) if rest else "*")
        if cmd == "PUBLISH":
            return self.publish(str(rest[0]), str(rest[1]))
        if cmd == "INFO":
            return self.info()
        return None


_InMemoryStore = InMemoryRedisClient


class NamespacedRedis:
    """Multi-tenant Redis client using raw RESP2 TCP sockets (with thread-safe in-memory fallback)."""

    def __init__(
        self,
        namespace: str = "default",
        url: str | dict[str, Any] = "redis://127.0.0.1:6379",
        delimiter: str = ":",
        *,
        in_memory: bool = False,
        fallback_to_memory: bool = True,
        timeout: float = 2.5,
        _shared_mem: InMemoryRedisClient | None = None,
    ) -> None:
        if isinstance(url, dict):
            opts = url
            actual_url = str(opts.get("url", "redis://127.0.0.1:6379"))
            delimiter = str(opts.get("delimiter", delimiter))
            in_memory = bool(opts.get("in_memory", opts.get("inMemory", in_memory)))
            fallback_to_memory = bool(opts.get("fallback_to_memory", opts.get("fallbackToMemory", fallback_to_memory)))
            timeout = float(opts.get("timeout", timeout))
        else:
            actual_url = str(url or "redis://127.0.0.1:6379")

        self.namespace_name = namespace or "default"
        self.namespaceName = self.namespace_name
        self.delimiter = delimiter
        self.url = actual_url
        self.timeout = timeout
        self.fallback_to_memory = fallback_to_memory
        self._sock: socket.socket | None = None
        self._rfile: Any = None
        self._mem: InMemoryRedisClient | None = _shared_mem if _shared_mem is not None else (InMemoryRedisClient() if in_memory else None)

        parsed = urllib.parse.urlparse(actual_url)
        self.host = parsed.hostname or "127.0.0.1"
        self.port = parsed.port or 6379
        self.password = parsed.password
        self.db = int(parsed.path.lstrip("/") or 0) if parsed.path and parsed.path != "/" else 0

    def isMemoryFallback(self) -> bool:
        return self._mem is not None

    def isConnected(self) -> bool:
        return self._mem is not None or self._sock is not None

    @property
    def raw(self) -> Any:
        return self._mem if self._mem is not None else self._sock

    def connect(self) -> bool:
        if self._mem is not None:
            return True
        try:
            self._ensure_conn()
            return True
        except Exception:
            if self.fallback_to_memory:
                self._mem = InMemoryRedisClient()
                return True
            return False

    def namespace(self, sub_namespace: str) -> "NamespacedRedis":
        sub_name = f"{self.namespace_name}{self.delimiter}{sub_namespace}"
        child = NamespacedRedis(
            namespace=sub_name,
            url=self.url,
            delimiter=self.delimiter,
            in_memory=self._mem is not None,
            fallback_to_memory=self.fallback_to_memory,
            timeout=self.timeout,
            _shared_mem=self._mem,
        )
        child._sock = self._sock
        child._rfile = self._rfile
        return child

    def key(self, k: str) -> str:
        return f"{self.namespace_name}{self.delimiter}{k}"

    prefixKey = key

    def _strip_ns(self, full_key: str) -> str:
        prefix = f"{self.namespace_name}{self.delimiter}"
        return full_key[len(prefix) :] if full_key.startswith(prefix) else full_key

    unprefixKey = _strip_ns

    def _ensure_conn(self) -> socket.socket:
        if self._sock is not None:
            return self._sock
        sock = socket.create_connection((self.host, self.port), timeout=self.timeout)
        sock.settimeout(self.timeout)
        self._sock = sock
        self._rfile = sock.makefile("rb")
        if self.password:
            self._send_raw("AUTH", self.password)
        if self.db:
            self._send_raw("SELECT", str(self.db))
        return sock

    def _read_line(self, rfile: Any) -> bytes:
        line = rfile.readline(_REDIS_MAX_LINE + 2)
        if not line:
            raise ConnectionError("Redis connection closed")
        if len(line) > _REDIS_MAX_LINE + 1:
            raise ValueError("Redis response line exceeded maximum length")
        return line.rstrip(b"\r\n")

    def _read_resp(self, rfile: Any, depth: int = 0) -> Any:
        if depth > 16:
            raise ValueError("Redis RESP nesting depth exceeded")
        line = self._read_line(rfile)
        if not line:
            return None
        prefix = chr(line[0])
        payload = line[1:]
        if prefix == "+":
            return payload.decode("utf-8", errors="replace")
        if prefix == "-":
            raise RuntimeError(payload.decode("utf-8", errors="replace"))
        if prefix == ":":
            return int(payload)
        if prefix == "$":
            n = int(payload)
            if n == -1:
                return None
            if n < -1 or n > _REDIS_MAX_BULK:
                raise ValueError(f"Redis bulk string length out of bounds: {n}")
            data = rfile.read(n)
            rfile.read(2)  # CRLF
            return data.decode("utf-8", errors="replace")
        if prefix == "*":
            n = int(payload)
            if n == -1:
                return None
            if n < -1 or n > _REDIS_MAX_ARRAY:
                raise ValueError(f"Redis array length out of bounds: {n}")
            return [self._read_resp(rfile, depth + 1) for _ in range(n)]
        return line.decode("utf-8", errors="replace")

    def _send_raw(self, *args: Any) -> Any:
        if args and any(("\r" in str(x) or "\n" in str(x)) for x in (args[0],)):
            raise ValueError("Invalid Redis command token (contains CR/LF)")
        sock = self._ensure_conn()
        chunks = [f"*{len(args)}\r\n".encode("ascii")]
        for item in args:
            b = item if isinstance(item, (bytes, bytearray)) else str(item).encode("utf-8")
            chunks.append(f"${len(b)}\r\n".encode("ascii"))
            chunks.append(bytes(b))
            chunks.append(b"\r\n")
        sock.sendall(b"".join(chunks))
        return self._read_resp(self._rfile)

    def _cmd(self, *args: Any) -> Any:
        if self._mem is not None:
            return self._mem.command(*args)
        try:
            return self._send_raw(*args)
        except Exception:
            if self.fallback_to_memory:
                self._mem = InMemoryRedisClient()
                return self._mem.command(*args)
            raise

    # ------------------------------------------------------------------
    # Strings & JSON Cache
    # ------------------------------------------------------------------

    def ping(self, message: str | None = None) -> str:
        res = self._cmd("PING", message) if message is not None else self._cmd("PING")
        return str(res or "PONG")

    def get(self, key: str) -> str | None:
        return self._cmd("GET", self.key(key))

    def getBuffer(self, key: str) -> bytes | None:
        if self._mem is not None:
            return self._mem.getBuffer(self.key(key))
        val = self.get(key)
        return val.encode("utf-8") if val is not None else None

    def set(
        self,
        key: str,
        value: Any,
        ex: float | None = None,
        px: float | None = None,
        nx: bool = False,
        xx: bool = False,
        opts: dict[str, Any] | None = None,
    ) -> Any:
        if opts:
            ex = opts.get("ex", opts.get("EX", ex))
            px = opts.get("px", opts.get("PX", px))
            nx = bool(opts.get("nx", opts.get("NX", nx)))
            xx = bool(opts.get("xx", opts.get("XX", xx)))
        cmd_args: list[Any] = ["SET", self.key(key), value]
        if px is not None:
            cmd_args.extend(["PX", int(px)])
        elif ex is not None:
            cmd_args.extend(["EX", int(ex)])
        if nx:
            cmd_args.append("NX")
        if xx:
            cmd_args.append("XX")
        return self._cmd(*cmd_args)

    def getJson(self, key: str, default: Any = None) -> Any:
        raw = self.get(key)
        if raw is None:
            return default
        try:
            return json.loads(raw)
        except Exception:
            return default

    def setJson(
        self,
        key: str,
        value: Any,
        ex: float | None = None,
        px: float | None = None,
    ) -> Any:
        return self.set(key, json.dumps(value, default=str), ex=ex, px=px)

    def getOrSet(
        self,
        key: str,
        factory_fn: Callable[[], Any],
        ex: float | None = None,
        px: float | None = None,
    ) -> Any:
        existing = self.getJson(key, _MISSING)
        if existing is not _MISSING:
            return existing
        val = factory_fn()
        self.setJson(key, val, ex=ex, px=px)
        return val

    def mget(self, *keys: str) -> list[str | None]:
        if not keys:
            return []
        res = self._cmd("MGET", *(self.key(k) for k in keys))
        return list(res) if isinstance(res, list) else []

    def mset(self, *args: Any) -> str:
        pairs: list[Any] = []
        if len(args) == 1 and isinstance(args[0], dict):
            for k, v in args[0].items():
                pairs.extend([self.key(str(k)), str(v)])
        else:
            for i in range(0, len(args) - 1, 2):
                pairs.extend([self.key(str(args[i])), str(args[i + 1])])
        return str(self._cmd("MSET", *pairs) or "OK")

    def incrby(self, key: str, amount: int = 1) -> int:
        return int(self._cmd("INCRBY", self.key(key), int(amount)) or 0)

    def incr(self, key: str) -> int:
        return int(self._cmd("INCR", self.key(key)) or 0)

    def decrby(self, key: str, amount: int = 1) -> int:
        return int(self._cmd("DECRBY", self.key(key), int(amount)) or 0)

    def decr(self, key: str) -> int:
        return int(self._cmd("DECR", self.key(key)) or 0)

    # ------------------------------------------------------------------
    # Keys & Expiration
    # ------------------------------------------------------------------

    def delete(self, *keys: str) -> int:
        if not keys:
            return 0
        return int(self._cmd("DEL", *(self.key(k) for k in keys)) or 0)

    del_ = delete

    def exists(self, *keys: str) -> int:
        if not keys:
            return 0
        return int(self._cmd("EXISTS", *(self.key(k) for k in keys)) or 0)

    def has(self, key: str) -> bool:
        return self.exists(key) > 0

    def expire(self, key: str, seconds: float) -> int:
        return int(self._cmd("EXPIRE", self.key(key), int(seconds)) or 0)

    def pexpire(self, key: str, milliseconds: float) -> int:
        return int(self._cmd("PEXPIRE", self.key(key), int(milliseconds)) or 0)

    def ttl(self, key: str) -> int:
        res = self._cmd("TTL", self.key(key))
        return int(res) if res is not None else -2

    def pttl(self, key: str) -> int:
        res = self._cmd("PTTL", self.key(key))
        return int(res) if res is not None else -2

    def persist(self, key: str) -> int:
        return int(self._cmd("PERSIST", self.key(key)) or 0)

    def keys(self, pattern: str = "*") -> list[str]:
        res = self._cmd("KEYS", self.key(pattern)) or []
        return [self._strip_ns(str(k)) for k in res]

    def count(self) -> int:
        return len(self.keys("*"))

    def flushNamespace(self) -> int:
        ks = self.keys("*")
        return self.delete(*ks) if ks else 0

    clear = flushNamespace
    clearNamespace = flushNamespace

    # ------------------------------------------------------------------
    # Hashes
    # ------------------------------------------------------------------

    def hset(self, key: str, *args: Any) -> int:
        flat: list[Any] = []
        if len(args) == 1 and isinstance(args[0], dict):
            for f, v in args[0].items():
                flat.extend([str(f), str(v)])
        else:
            flat.extend(args)
        return int(self._cmd("HSET", self.key(key), *flat) or 0)

    def hget(self, key: str, field: str) -> str | None:
        return self._cmd("HGET", self.key(key), str(field))

    def hgetJson(self, key: str, field: str, default: Any = None) -> Any:
        raw = self.hget(key, field)
        if raw is None:
            return default
        try:
            return json.loads(raw)
        except Exception:
            return default

    def hgetall(self, key: str) -> dict[str, str]:
        res = self._cmd("HGETALL", self.key(key))
        if isinstance(res, dict):
            return dict(res)
        if isinstance(res, list):
            return {str(res[i]): str(res[i + 1]) for i in range(0, len(res) - 1, 2)}
        return {}

    def hdel(self, key: str, *fields: str) -> int:
        if not fields:
            return 0
        return int(self._cmd("HDEL", self.key(key), *(str(f) for f in fields)) or 0)

    def hexists(self, key: str, field: str) -> bool:
        return int(self._cmd("HEXISTS", self.key(key), str(field)) or 0) > 0

    def hkeys(self, key: str) -> list[str]:
        return list(self._cmd("HKEYS", self.key(key)) or [])

    def hvals(self, key: str) -> list[str]:
        return list(self._cmd("HVALS", self.key(key)) or [])

    def hlen(self, key: str) -> int:
        return int(self._cmd("HLEN", self.key(key)) or 0)

    def hincrby(self, key: str, field: str, amount: int = 1) -> int:
        return int(self._cmd("HINCRBY", self.key(key), str(field), int(amount)) or 0)

    # ------------------------------------------------------------------
    # Lists
    # ------------------------------------------------------------------

    def lpush(self, key: str, *values: Any) -> int:
        return int(self._cmd("LPUSH", self.key(key), *(str(v) for v in values)) or 0)

    def rpush(self, key: str, *values: Any) -> int:
        return int(self._cmd("RPUSH", self.key(key), *(str(v) for v in values)) or 0)

    def lpop(self, key: str) -> str | None:
        return self._cmd("LPOP", self.key(key))

    def rpop(self, key: str) -> str | None:
        return self._cmd("RPOP", self.key(key))

    def lrange(self, key: str, start: int = 0, stop: int = -1) -> list[str]:
        return list(self._cmd("LRANGE", self.key(key), int(start), int(stop)) or [])

    def llen(self, key: str) -> int:
        return int(self._cmd("LLEN", self.key(key)) or 0)

    def lindex(self, key: str, index: int) -> str | None:
        return self._cmd("LINDEX", self.key(key), int(index))

    # ------------------------------------------------------------------
    # Sets
    # ------------------------------------------------------------------

    def sadd(self, key: str, *members: Any) -> int:
        return int(self._cmd("SADD", self.key(key), *(str(m) for m in members)) or 0)

    def srem(self, key: str, *members: Any) -> int:
        return int(self._cmd("SREM", self.key(key), *(str(m) for m in members)) or 0)

    def smembers(self, key: str) -> list[str]:
        return list(self._cmd("SMEMBERS", self.key(key)) or [])

    def sismember(self, key: str, member: Any) -> bool:
        return int(self._cmd("SISMEMBER", self.key(key), str(member)) or 0) > 0

    def scard(self, key: str) -> int:
        return int(self._cmd("SCARD", self.key(key)) or 0)

    # ------------------------------------------------------------------
    # Sorted Sets
    # ------------------------------------------------------------------

    def zadd(self, key: str, *args: Any) -> int:
        if len(args) == 1 and isinstance(args[0], dict):
            flat: list[Any] = []
            for m, sc in args[0].items():
                flat.extend([float(sc), str(m)])
            return int(self._cmd("ZADD", self.key(key), *flat) or 0)
        return int(self._cmd("ZADD", self.key(key), *args) or 0)

    def zrange(self, key: str, start: int = 0, stop: int = -1, with_scores: bool = False) -> list[Any]:
        cmd = ["ZRANGE", self.key(key), int(start), int(stop)]
        if with_scores:
            cmd.append("WITHSCORES")
        return list(self._cmd(*cmd) or [])

    def zrem(self, key: str, *members: Any) -> int:
        return int(self._cmd("ZREM", self.key(key), *(str(m) for m in members)) or 0)

    def zscore(self, key: str, member: Any) -> str | None:
        return self._cmd("ZSCORE", self.key(key), str(member))

    def zcard(self, key: str) -> int:
        return int(self._cmd("ZCARD", self.key(key)) or 0)

    def zrank(self, key: str, member: Any) -> int | None:
        res = self._cmd("ZRANK", self.key(key), str(member))
        return int(res) if res is not None else None

    # ------------------------------------------------------------------
    # Locks, Pub/Sub & Info
    # ------------------------------------------------------------------

    def compareAndDel(self, key: str, expected: str) -> int:
        if self._mem is not None:
            return self._mem.compareAndDel(self.key(key), expected)
        cur = self.get(key)
        if cur == str(expected):
            return self.delete(key)
        return 0

    def acquireLock(self, lock_key: str, ttl_ms: int = 5000) -> str | None:
        token = secrets.token_hex(16)
        ok = self.set(lock_key, token, px=int(ttl_ms), nx=True)
        return token if ok == "OK" else None

    def releaseLock(self, lock_key: str, token: str) -> bool:
        return self.compareAndDel(lock_key, token) > 0

    def withLock(
        self,
        lock_key: str,
        fn: Callable[[], Any],
        ttl_ms: int = 5000,
        retry_ms: int = 25,
        timeout_ms: int = 2000,
    ) -> Any:
        deadline = time.monotonic() + max(0.05, float(timeout_ms) / 1000.0)
        token: str | None = None
        while time.monotonic() < deadline:
            token = self.acquireLock(lock_key, ttl_ms=ttl_ms)
            if token is not None:
                break
            time.sleep(max(0.005, float(retry_ms) / 1000.0))
        if token is None:
            raise TimeoutError(f"Could not acquire lock {lock_key!r} within {timeout_ms}ms")
        try:
            return fn()
        finally:
            self.releaseLock(lock_key, token)

    def publish(self, channel: str, message: str) -> int:
        return int(self._cmd("PUBLISH", self.key(channel), str(message)) or 0)

    def subscribe(self, channel: str, callback: Callable[[str, str], Any]) -> Callable[[], None]:
        full_ch = self.key(channel)
        if self._mem is not None:
            def _wrapped(ch: str, msg: str) -> Any:
                return callback(self._strip_ns(ch), msg)
            return self._mem.subscribe(full_ch, _wrapped)
        raise NotImplementedError("Pub/Sub subscribe requires in-memory fallback mode in synchronous client")

    def info(self) -> str:
        res = self._cmd("INFO")
        return str(res or "")

    def close(self) -> None:
        if self._rfile is not None:
            try:
                self._rfile.close()
            except OSError:
                pass
            self._rfile = None
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None
        if self._mem is not None:
            self._mem.close()

    def __getattr__(self, name: str) -> Any:
        camel = _camel_to_method(type(self), name)
        if camel is not None:
            return getattr(self, camel)
        raise AttributeError(f"{type(self).__name__!r} has no attribute {name!r}")


_MISSING = object()


def createRedisNamespace(
    namespace: str = "default",
    options: dict[str, Any] | str | None = None,
    **kwargs: Any,
) -> NamespacedRedis:
    if isinstance(options, dict):
        return NamespacedRedis(namespace=namespace, url=options, **kwargs)
    if isinstance(options, str):
        return NamespacedRedis(namespace=namespace, url=options, **kwargs)
    return NamespacedRedis(namespace=namespace, **kwargs)


create_redis_namespace = createRedisNamespace

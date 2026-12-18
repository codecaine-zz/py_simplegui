"""Zero-dependency synchronous RESP2 TCP NamespacedRedis client with optional in-memory fallback."""

from __future__ import annotations

import fnmatch
import socket
import time
import urllib.parse
from typing import Any


class _InMemoryStore:
    def __init__(self) -> None:
        self._data: dict[str, tuple[str, float | None]] = {}

    def _valid(self, key: str) -> tuple[str, float | None] | None:
        entry = self._data.get(key)
        if not entry:
            return None
        val, exp = entry
        if exp is not None and time.time() >= exp:
            del self._data[key]
            return None
        return val, exp

    def command(self, *args: Any) -> Any:
        if not args:
            raise ValueError("Redis command requires at least one argument")
        cmd = str(args[0]).upper()
        if cmd == "PING":
            return args[1] if len(args) > 1 else "PONG"
        if cmd == "GET" and len(args) >= 2:
            entry = self._valid(str(args[1]))
            return entry[0] if entry else None
        if cmd == "SET" and len(args) >= 3:
            key, val = str(args[1]), str(args[2])
            exp = None
            idx = 3
            while idx < len(args):
                opt = str(args[idx]).upper()
                if opt == "EX" and idx + 1 < len(args):
                    exp = time.time() + float(args[idx + 1])
                    idx += 2
                elif opt == "PX" and idx + 1 < len(args):
                    exp = time.time() + float(args[idx + 1]) / 1000.0
                    idx += 2
                else:
                    idx += 1
            self._data[key] = (val, exp)
            return "OK"
        if cmd == "DEL":
            removed = 0
            for k in args[1:]:
                if str(k) in self._data:
                    del self._data[str(k)]
                    removed += 1
            return removed
        if cmd == "EXISTS" and len(args) >= 2:
            return 1 if self._valid(str(args[1])) else 0
        if cmd == "TTL" and len(args) >= 2:
            entry = self._valid(str(args[1]))
            if not entry:
                return -2
            if entry[1] is None:
                return -1
            return max(0, int(entry[1] - time.time()))
        if cmd == "KEYS":
            pat = str(args[1]) if len(args) > 1 else "*"
            out = []
            for k in list(self._data.keys()):
                if self._valid(k) and fnmatch.fnmatchcase(k, pat):
                    out.append(k)
            return out
        if cmd == "INFO":
            return f"# Memory\nused_memory_keys:{len(self._data)}\n"
        return None


_REDIS_MAX_LINE = 1024 * 1024
_REDIS_MAX_BULK = 32 * 1024 * 1024
_REDIS_MAX_ARRAY = 100_000


class NamespacedRedis:
    """Multi-tenant Redis client using raw RESP2 TCP sockets (with optional in-memory fallback)."""

    def __init__(
        self,
        namespace: str = "default",
        url: str = "redis://127.0.0.1:6379",
        delimiter: str = ":",
        *,
        in_memory: bool = False,
        fallback_to_memory: bool = True,
        timeout: float = 2.5,
    ) -> None:
        self.namespace = namespace or "default"
        self.delimiter = delimiter
        self.url = url
        self.timeout = timeout
        self.fallback_to_memory = fallback_to_memory
        self._sock: socket.socket | None = None
        self._rfile: Any = None
        self._mem: _InMemoryStore | None = _InMemoryStore() if in_memory else None

        parsed = urllib.parse.urlparse(url)
        self.host = parsed.hostname or "127.0.0.1"
        self.port = parsed.port or 6379
        self.password = parsed.password
        self.db = int(parsed.path.lstrip("/") or 0) if parsed.path and parsed.path != "/" else 0

    def key(self, k: str) -> str:
        return f"{self.namespace}{self.delimiter}{k}"

    def _strip_ns(self, full_key: str) -> str:
        prefix = f"{self.namespace}{self.delimiter}"
        return full_key[len(prefix) :] if full_key.startswith(prefix) else full_key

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
            if len(data) != n:
                raise ConnectionError("Truncated Redis bulk string")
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
        if not args:
            raise ValueError("Redis command cannot be empty")
        cmd_name = str(args[0])
        if "\r" in cmd_name or "\n" in cmd_name:
            raise ValueError("Invalid control characters in Redis command name")
        sock = self._ensure_conn()
        chunks = [f"*{len(args)}\r\n".encode("ascii")]
        for a in args:
            b = str(a).encode("utf-8")
            chunks.append(f"${len(b)}\r\n".encode("ascii") + b + b"\r\n")
        sock.sendall(b"".join(chunks))
        rfile = self._rfile or sock.makefile("rb")
        return self._read_resp(rfile)

    def _exec(self, *args: Any) -> Any:
        if self._mem is not None:
            return self._mem.command(*args)
        try:
            return self._send_raw(*args)
        except OSError:
            self.close()
            if self.fallback_to_memory:
                self._mem = _InMemoryStore()
                return self._mem.command(*args)
            raise

    def ping(self, message: str | None = None) -> str:
        res = self._exec("PING", message) if message else self._exec("PING")
        return str(res or "PONG")

    def get(self, key: str) -> str | None:
        return self._exec("GET", self.key(key))

    def set(self, key: str, value: Any, *, ex: int | None = None, px: int | None = None) -> str:
        args: list[Any] = ["SET", self.key(key), value]
        if ex is not None:
            args.extend(["EX", int(ex)])
        if px is not None:
            args.extend(["PX", int(px)])
        return str(self._exec(*args) or "OK")

    def delete(self, *keys: str) -> int:
        if not keys:
            return 0
        return int(self._exec("DEL", *(self.key(k) for k in keys)) or 0)

    del_ = delete

    def exists(self, key: str) -> bool:
        return bool(self._exec("EXISTS", self.key(key)))

    def ttl(self, key: str) -> int:
        return int(self._exec("TTL", self.key(key)) or -2)

    def keys(self, pattern: str = "*") -> list[str]:
        raw = self._exec("KEYS", self.key(pattern)) or []
        return [self._strip_ns(str(k)) for k in raw]

    def flushNamespace(self) -> int:
        ns_keys = self.keys("*")
        if not ns_keys:
            return 0
        return self.delete(*ns_keys)

    flush_namespace = flushNamespace
    flush = flushNamespace

    def info(self) -> str:
        return str(self._exec("INFO") or "")

    def close(self) -> None:
        if self._rfile is not None:
            try:
                self._rfile.close()
            except Exception:
                pass
            self._rfile = None
        if self._sock is not None:
            try:
                self._sock.close()
            except Exception:
                pass
            self._sock = None

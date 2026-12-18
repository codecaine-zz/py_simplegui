"""RFC 6455 WebSocket helpers and interactive PTY terminal sessions with live CWD tracking.

Ported from `bun_rad_studio/src/features/filemanager/fmTerminal.ts`.
"""
from __future__ import annotations

import base64
import errno
try:
    import fcntl
except ImportError:
    fcntl = None  # type: ignore[assignment]
import hashlib
import json
import os
try:
    import pty
except ImportError:
    pty = None  # type: ignore[assignment]
import select
import shutil
import signal
import socket
import struct
import subprocess
try:
    import termios
except ImportError:
    termios = None  # type: ignore[assignment]
import threading
import time
from typing import Any, Callable, Optional

from .fm_core import FmContext, absolute_path

MAX_TERMINALS = 4
MAX_INPUT_BYTES = 64 * 1024
_WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


def terminal_supported(platform: str) -> bool:
    return platform in ("darwin", "linux") and pty is not None and fcntl is not None and termios is not None


def pick_shell(platform: str, env: Optional[dict[str, str]] = None) -> str:
    env_map = env or os.environ
    if platform == "win32":
        root = env_map.get("SystemRoot") or r"C:\Windows"
        return os.path.join(root, "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
    own = env_map.get("SHELL")
    if own and own.startswith("/") and os.path.exists(own):
        return own
    candidates = ("/bin/zsh", "/bin/bash", "/bin/sh") if platform == "darwin" else ("/bin/bash", "/bin/sh")
    return next((c for c in candidates if os.path.exists(c)), "/bin/sh")


def clamp_size(value: Any, fallback: int, lo: int, hi: int) -> int:
    if value is None or value == "":
        return fallback
    try:
        n = float(value)
    except (TypeError, ValueError):
        return fallback
    if not (n == n and abs(n) != float("inf")):
        return fallback
    return max(lo, min(hi, int(round(n))))


def shell_folder(platform: str, pid: int) -> Optional[str]:
    if not isinstance(pid, int) or pid <= 0:
        return None
    path: Optional[str] = None
    try:
        if platform == "linux":
            path = os.readlink(f"/proc/{pid}/cwd")
        elif platform == "darwin":
            lsof_bin = next((p for p in ("/usr/sbin/lsof", "/usr/bin/lsof") if os.path.exists(p)), shutil.which("lsof"))
            if not lsof_bin:
                return None
            proc = subprocess.run(
                [lsof_bin, "-a", "-d", "cwd", "-Fn", "-p", str(pid)],
                capture_output=True, text=True, timeout=1.5, check=False,
            )
            for line in proc.stdout.splitlines():
                if line.startswith("n"):
                    path = line[1:]
                    break
    except Exception:
        return None

    if not path or not path.startswith("/") or len(path) > 4096 or path.endswith(" (deleted)"):
        return None
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in path):
        return None
    try:
        if not os.path.isdir(path):
            return None
    except OSError:
        return None
    return path


# ---------------------------------------------------------------------------
# Minimal RFC 6455 WebSocket Frame Codec
# ---------------------------------------------------------------------------

def ws_accept_key(client_key: str) -> str:
    digest = hashlib.sha1((client_key.strip() + _WS_GUID).encode("ascii")).digest()
    return base64.b64encode(digest).decode("ascii")


def ws_encode_frame(opcode: int, payload: bytes) -> bytes:
    header = bytearray([0x80 | (opcode & 0x0F)])
    n = len(payload)
    if n < 126:
        header.append(n)
    elif n < 65536:
        header.append(126)
        header.extend(struct.pack("!H", n))
    else:
        header.append(127)
        header.extend(struct.pack("!Q", n))
    return bytes(header) + payload


def ws_read_exact(sock: socket.socket, n: int) -> bytes:
    buf = bytearray()
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise EOFError("WebSocket closed")
        buf.extend(chunk)
    return bytes(buf)


def ws_read_frame(
    sock: socket.socket,
    *,
    max_len: int = MAX_INPUT_BYTES * 2,
    require_mask: bool = True,
) -> tuple[int, bytes]:
    b1, b2 = ws_read_exact(sock, 2)
    opcode = b1 & 0x0F
    masked = (b2 & 0x80) != 0
    if require_mask and not masked:
        raise ValueError("Client WebSocket frames must be masked.")
    length = b2 & 0x7F
    if length == 126:
        length = struct.unpack("!H", ws_read_exact(sock, 2))[0]
    elif length == 127:
        length = struct.unpack("!Q", ws_read_exact(sock, 8))[0]
    if length > max_len:
        raise ValueError(f"WebSocket frame too large ({length} > {max_len}).")
    mask = ws_read_exact(sock, 4) if masked else b""
    payload = ws_read_exact(sock, length) if length else b""
    if masked:
        payload = bytes(payload[i] ^ mask[i % 4] for i in range(length))
    return opcode, payload


# ---------------------------------------------------------------------------
# POSIX PTY Session
# ---------------------------------------------------------------------------

class TerminalSession:
    def __init__(
        self,
        ctx: FmContext,
        cwd: str,
        cols: int,
        rows: int,
        on_data: Callable[[str], None],
        on_exit: Callable[[Optional[int]], None],
        on_close: Callable[["TerminalSession"], None],
    ) -> None:
        self.ctx = ctx
        self.shell_name = os.path.basename(pick_shell(ctx.platform))
        self._on_data = on_data
        self._on_exit = on_exit
        self._on_close = on_close
        self._closed = False
        self._lock = threading.Lock()

        master_fd, slave_fd = pty.openpty()
        self._master_fd = master_fd
        self._set_winsize(cols, rows)

        shell = pick_shell(ctx.platform)
        env = dict(os.environ)
        env["TERM"] = "xterm-256color"
        env["COLORTERM"] = "truecolor"
        cli_dir = os.path.join(ctx.data_dir, "cli_utils")
        if os.path.isdir(cli_dir) and cli_dir not in env.get("PATH", ""):
            env["PATH"] = f"{cli_dir}:{env.get('PATH', '')}"

        def _preexec() -> None:
            os.setsid()
            fcntl.ioctl(slave_fd, termios.TIOCSCTTY, 0)

        try:
            self._proc = subprocess.Popen(
                [shell, "-l"],
                cwd=cwd,
                env=env,
                stdin=slave_fd,
                stdout=slave_fd,
                stderr=slave_fd,
                preexec_fn=_preexec,
                close_fds=True,
            )
        except Exception:
            os.close(master_fd)
            os.close(slave_fd)
            raise
        os.close(slave_fd)
        self.pid = self._proc.pid
        self._reader_thread = threading.Thread(target=self._read_loop, daemon=True)
        self._reader_thread.start()

    def _set_winsize(self, cols: int, rows: int) -> None:
        try:
            winsize = struct.pack("HHHH", rows, cols, 0, 0)
            fcntl.ioctl(self._master_fd, termios.TIOCSWINSZ, winsize)
        except OSError:
            pass

    def _read_loop(self) -> None:
        try:
            while not self._closed:
                try:
                    r, _, _ = select.select([self._master_fd], [], [], 0.2)
                except (OSError, ValueError):
                    break
                if self._master_fd in r:
                    try:
                        data = os.read(self._master_fd, 8192)
                    except OSError as exc:
                        if exc.errno in (errno.EIO, errno.EBADF):
                            break
                        raise
                    if not data:
                        break
                    self._on_data(data.decode("utf-8", errors="replace"))
                elif self._proc.poll() is not None:
                    break
        finally:
            code = self._proc.poll()
            self.close()
            self._on_exit(code)

    def write(self, data: str) -> None:
        if self._closed or not data:
            return
        with self._lock:
            if not self._closed:
                try:
                    os.write(self._master_fd, data.encode("utf-8", errors="replace"))
                except OSError:
                    pass

    def resize(self, cols: int, rows: int) -> None:
        if not self._closed:
            self._set_winsize(cols, rows)

    def close(self) -> None:
        proc = getattr(self, "_proc", None)
        with self._lock:
            if self._closed:
                return
            self._closed = True
            try:
                os.close(self._master_fd)
            except OSError:
                pass
            try:
                if proc is not None and proc.poll() is None:
                    os.killpg(os.getpgid(proc.pid), signal.SIGHUP)
            except Exception:
                pass
        if proc is not None:
            try:
                proc.wait(timeout=0.15)
            except subprocess.TimeoutExpired:
                try:
                    if proc.poll() is None:
                        proc.kill()
                        proc.wait(timeout=1.0)
                except Exception:
                    pass
            except Exception:
                pass
        self._on_close(self)


class TerminalHub:
    def __init__(self, limit: int = MAX_TERMINALS) -> None:
        self._limit = limit
        self._lock = threading.Lock()
        self._sessions: set[TerminalSession] = set()
        self._pending = 0

    @property
    def count(self) -> int:
        with self._lock:
            return len(self._sessions) + self._pending

    def open(
        self,
        ctx: FmContext,
        *,
        cwd: str,
        cols: int,
        rows: int,
        on_data: Callable[[str], None],
        on_exit: Callable[[Optional[int]], None],
    ) -> Optional[TerminalSession]:
        if not terminal_supported(ctx.platform):
            raise RuntimeError("Terminals aren't supported on this system.")
        if not os.path.isdir(cwd):
            raise RuntimeError("That isn't a folder.")
        with self._lock:
            if len(self._sessions) + self._pending >= self._limit:
                return None
            self._pending += 1

        def _drop(s: TerminalSession) -> None:
            with self._lock:
                self._sessions.discard(s)

        try:
            sess = TerminalSession(ctx, cwd, cols, rows, on_data, on_exit, _drop)
        except Exception:
            with self._lock:
                self._pending = max(0, self._pending - 1)
            raise
        with self._lock:
            self._pending = max(0, self._pending - 1)
            self._sessions.add(sess)
        return sess

    def close_all(self) -> None:
        with self._lock:
            items = list(self._sessions)
        for s in items:
            s.close()


def handle_terminal_websocket(
    sock: socket.socket,
    ctx: FmContext,
    hub: TerminalHub,
    *,
    cwd: str,
    cols: int,
    rows: int,
    cwd_poll_ms: int = 1000,
) -> None:
    send_lock = threading.Lock()
    alive = threading.Event()
    alive.set()

    def _send_json(obj: dict[str, Any]) -> None:
        payload = json.dumps(obj).encode("utf-8")
        with send_lock:
            try:
                sock.sendall(ws_encode_frame(0x1, payload))
            except OSError:
                pass

    session = hub.open(
        ctx,
        cwd=cwd,
        cols=cols,
        rows=rows,
        on_data=lambda txt: _send_json({"type": "output", "data": txt}),
        on_exit=lambda code: (
            _send_json({"type": "exit", "code": code}),
            alive.clear(),
        ),
    )
    if session is None:
        _send_json({"type": "error", "message": "Too many terminals are open. Close one first."})
        try:
            sock.sendall(ws_encode_frame(0x8, struct.pack("!H", 1008) + b"Too many terminals."))
        except OSError:
            pass
        return

    try:
        last_cwd = os.path.realpath(cwd)
    except OSError:
        last_cwd = cwd

    def _check_cwd() -> None:
        nonlocal last_cwd
        if not alive.is_set():
            return
        cur = shell_folder(ctx.platform, session.pid)
        if cur and cur != last_cwd:
            last_cwd = cur
            _send_json({"type": "cwd", "path": cur})

    def _poll_loop() -> None:
        interval = max(0.08, cwd_poll_ms / 1000.0)
        while alive.is_set():
            time.sleep(interval)
            _check_cwd()

    threading.Thread(target=_poll_loop, daemon=True).start()

    cwd_timer_lock = threading.Lock()
    cwd_timer: Optional[threading.Timer] = None

    def _schedule_cwd_check() -> None:
        nonlocal cwd_timer
        with cwd_timer_lock:
            if cwd_timer is not None:
                cwd_timer.cancel()
            t = threading.Timer(0.15, _check_cwd)
            t.daemon = True
            cwd_timer = t
            t.start()

    try:
        while alive.is_set():
            opcode, payload = ws_read_frame(sock, max_len=MAX_INPUT_BYTES * 2, require_mask=True)
            if opcode == 0x8:
                break
            if opcode == 0x9:
                with send_lock:
                    sock.sendall(ws_encode_frame(0xA, payload))
                continue
            if opcode in (0x1, 0x2):
                if len(payload) > MAX_INPUT_BYTES:
                    continue
                try:
                    msg = json.loads(payload.decode("utf-8"))
                except Exception:
                    continue
                if not isinstance(msg, dict):
                    continue
                mtype = msg.get("type")
                if mtype == "input" and isinstance(msg.get("data"), str):
                    data = msg["data"]
                    session.write(data)
                    if "\r" in data or "\n" in data:
                        _schedule_cwd_check()
                elif mtype == "resize":
                    session.resize(
                        clamp_size(msg.get("cols"), 80, 2, 500),
                        clamp_size(msg.get("rows"), 24, 1, 200),
                    )
                elif mtype == "chdir" and isinstance(msg.get("path"), str):
                    raw_target = msg["path"]
                    if "\n" in raw_target or "\r" in raw_target or "\0" in raw_target:
                        continue
                    try:
                        target = absolute_path(ctx, raw_target)
                    except Exception:
                        continue
                    if os.path.isdir(target):
                        escaped = target.replace("'", "'\\''")
                        session.write(f" cd -- '{escaped}'\n")
                        _schedule_cwd_check()
    except Exception:
        pass
    finally:
        alive.clear()
        with cwd_timer_lock:
            if cwd_timer is not None:
                cwd_timer.cancel()
        session.close()
        try:
            sock.close()
        except OSError:
            pass

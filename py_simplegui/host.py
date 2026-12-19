"""Browser-Hosted HTTP + SSE runtime (`HostedSession`, `HostedHub`, `BrowserHostServer`)."""

from __future__ import annotations

import hmac
import json
import os
import queue
import re
import secrets
import threading
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import socketserver
from typing import Any, Callable

from .themes import get_theme

MAX_HOST_MESSAGE: int = 8 * 1024 * 1024

_HOST_RE = re.compile(r"^(\[[0-9a-f:.]+\]|[a-z0-9.-]+)(?::(\d{1,5}))?$", re.IGNORECASE)
_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1", "0:0:0:0:0:0:0:1", "::ffff:127.0.0.1"})


def _extract_loopback_host(raw_host: str) -> str | None:
    host = (raw_host or "").strip().lower()
    if not host:
        return None
    m = _HOST_RE.match(host)
    if not m:
        return None
    hn, port_str = m.group(1), m.group(2)
    if port_str is not None:
        port_num = int(port_str)
        if port_num < 1 or port_num > 65535:
            return None
    bare = hn[1:-1] if (hn.startswith("[") and hn.endswith("]")) else hn
    if bare in _LOOPBACK_HOSTS:
        return host
    return None


def _guard_local_request(headers: Any, method: str, req_path: str) -> tuple[int, str] | None:
    raw_host = headers.get("Host") or ""
    host = _extract_loopback_host(raw_host)
    if not host:
        return (403, "Forbidden: non-loopback Host header")
    origin = headers.get("Origin")
    if origin:
        expected = f"http://{host}"
        if origin.strip().lower() != expected:
            return (403, "Forbidden: cross-origin request blocked")
    fetch_site = (headers.get("Sec-Fetch-Site") or "").strip().lower()
    if fetch_site in ("cross-site", "same-site"):
        if method not in ("GET", "HEAD") or req_path.startswith("/__sg_"):
            return (403, "Forbidden: cross-site request blocked")
    return None


class _FastThreadingHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def server_bind(self) -> None:
        socketserver.TCPServer.server_bind(self)
        host, port = self.server_address[:2]
        self.server_name = str(host)
        self.server_port = int(port)


class HostedSession:
    """Manages SSE push queues and RPC calls for a hosted SimpleWindow."""

    def __init__(self, session_id: str = "default") -> None:
        self.id = session_id
        self.closed = False
        self._lock = threading.Lock()
        self._peers: list[queue.Queue[str | None]] = []
        self._backlog: list[str] = []

    def push_eval(self, code: str) -> None:
        if self.closed:
            return
        payload = json.dumps({"t": "eval", "code": str(code)}, ensure_ascii=False)
        with self._lock:
            if not self._peers:
                if len(self._backlog) < 1000:
                    self._backlog.append(payload)
                return
            for q in list(self._peers):
                try:
                    q.put_nowait(payload)
                except queue.Full:
                    pass

    def subscribe(self) -> queue.Queue[str | None]:
        q: queue.Queue[str | None] = queue.Queue(maxsize=500)
        with self._lock:
            for item in self._backlog:
                try:
                    q.put_nowait(item)
                except queue.Full:
                    break
            self._backlog.clear()
            self._peers.append(q)
        return q

    def unsubscribe(self, q: queue.Queue[str | None]) -> None:
        with self._lock:
            if q in self._peers:
                self._peers.remove(q)

    def close(self) -> None:
        self.closed = True
        with self._lock:
            peers = list(self._peers)
            self._peers.clear()
            self._backlog.clear()
        for q in peers:
            try:
                q.put_nowait(None)
            except queue.Full:
                pass


class HostedHub:
    """Registry for managing multiple concurrent browser-hosted SimpleWindow sessions."""

    def __init__(self, max_open: int = 8) -> None:
        self.max_open = max_open
        self._open: dict[str, tuple[HostedSession, Any]] = {}
        self._lock = threading.Lock()

    def open(self, key: str, factory: Callable[[], Any]) -> HostedSession:
        self.close(key)
        with self._lock:
            if len(self._open) >= self.max_open:
                raise RuntimeError("Too many hosted sessions open; close one first.")
            session = HostedSession(key)
            # Reserve slot atomically before invoking factory()
            self._open[key] = (session, None)
        try:
            win = factory()
            win._attach_hosted_session(session)
        except Exception:
            with self._lock:
                self._open.pop(key, None)
            session.close()
            raise
        with self._lock:
            self._open[key] = (session, win)
        return session

    def get(self, key: str) -> HostedSession | None:
        with self._lock:
            entry = self._open.get(key)
            return entry[0] if entry else None

    def close(self, key: str) -> None:
        with self._lock:
            entry = self._open.pop(key, None)
        if not entry:
            return
        session, win = entry
        session.close()
        try:
            if getattr(win, "is_window_running", False):
                win.close()
        except Exception:
            pass

    def close_all(self) -> None:
        with self._lock:
            keys = list(self._open.keys())
        for k in keys:
            self.close(k)


class BrowserHostServer:
    """Lightweight ThreadingHTTPServer serving a SimpleWindow over HTTP + SSE."""

    def __init__(self, window: Any, host: str = "127.0.0.1", port: int = 0) -> None:
        self.window = window
        self.host = host
        self.token = secrets.token_urlsafe(24)
        self.session = HostedSession(window.get_app_id())
        self._stop_event = threading.Event()
        self._render_lock = threading.Lock()

        parent = self

        class _Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def setup(self) -> None:
                super().setup()
                try:
                    self.request.settimeout(30.0)
                except OSError:
                    pass

            def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
                return

            def _send_bytes(
                self,
                status: int,
                content_type: str,
                body: bytes,
                extra_headers: dict[str, str] | None = None,
            ) -> None:
                self.send_response(status)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Referrer-Policy", "no-referrer")
                if extra_headers:
                    for k, v in extra_headers.items():
                        self.send_header(k, v)
                self.end_headers()
                if body:
                    self.wfile.write(body)

            def _token_ok(self, given: str | None) -> bool:
                return isinstance(given, str) and hmac.compare_digest(given, parent.token)

            def do_GET(self) -> None:  # noqa: N802
                parsed = urllib.parse.urlparse(self.path)
                blocked = _guard_local_request(self.headers, "GET", parsed.path)
                if blocked:
                    self._send_bytes(blocked[0], "text/plain; charset=utf-8", blocked[1].encode("utf-8"))
                    return
                if parsed.path == "/favicon.ico":
                    self._send_bytes(204, "image/x-icon", b"")
                    return
                if parsed.path == "/__sg_health":
                    self._send_bytes(200, "application/json", b'{"ok":true}')
                    return
                if parsed.path == "/__sg_events":
                    qs = urllib.parse.parse_qs(parsed.query)
                    if not self._token_ok(qs.get("token", [""])[0]):
                        self._send_bytes(401, "application/json", b'{"ok":false,"error":"unauthorized"}')
                        return
                    try:
                        self.request.settimeout(None)
                    except OSError:
                        pass
                    self.close_connection = True
                    self.send_response(200)
                    self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                    self.send_header("Cache-Control", "no-cache")
                    self.send_header("Connection", "close")
                    self.send_header("X-Content-Type-Options", "nosniff")
                    self.end_headers()
                    q = parent.session.subscribe()
                    try:
                        self.wfile.write(b": connected\n\n")
                        self.wfile.flush()
                        while not parent._stop_event.is_set() and not parent.session.closed:
                            try:
                                msg = q.get(timeout=1.0)
                            except queue.Empty:
                                self.wfile.write(b": ping\n\n")
                                self.wfile.flush()
                                continue
                            if msg is None:
                                break
                            self.wfile.write(f"data: {msg}\n\n".encode("utf-8"))
                            self.wfile.flush()
                    except (BrokenPipeError, ConnectionResetError, OSError):
                        pass
                    finally:
                        parent.session.unsubscribe(q)
                    return

                qs = urllib.parse.parse_qs(parsed.query)
                demo_flag = qs.get("demo", [""])[0] in ("1", "true")
                theme_override = qs.get("theme", [""])[0]
                with parent._render_lock:
                    prev_theme = parent.window.theme
                    prev_shot = os.environ.get("SCREENSHOT_MODE")
                    try:
                        if demo_flag:
                            os.environ["SCREENSHOT_MODE"] = "1"
                        if theme_override:
                            parent.window.theme = get_theme(theme_override)["key"]
                        html_str = parent.window.generate_html(hosted_mode=True, host_token=parent.token)
                    finally:
                        if demo_flag:
                            if prev_shot is None:
                                os.environ.pop("SCREENSHOT_MODE", None)
                            else:
                                os.environ["SCREENSHOT_MODE"] = prev_shot
                        if theme_override:
                            parent.window.theme = prev_theme
                self._send_bytes(200, "text/html; charset=utf-8", html_str.encode("utf-8"))

            def do_POST(self) -> None:  # noqa: N802
                parsed = urllib.parse.urlparse(self.path)
                blocked = _guard_local_request(self.headers, "POST", parsed.path)
                if blocked:
                    self._send_bytes(blocked[0], "text/plain; charset=utf-8", blocked[1].encode("utf-8"))
                    return
                if parsed.path != "/__sg_rpc":
                    self._send_bytes(404, "application/json", b'{"error":"not_found"}')
                    return
                if not self._token_ok(self.headers.get("X-SG-Token")):
                    self._send_bytes(401, "application/json", b'{"ok":false,"error":"unauthorized"}')
                    return
                ctype = (self.headers.get("Content-Type") or "").lower()
                if not ctype.startswith("application/json"):
                    self._send_bytes(415, "application/json", b'{"ok":false,"error":"unsupported_media_type"}')
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0") or 0)
                except ValueError:
                    self._send_bytes(400, "application/json", b'{"ok":false,"error":"invalid_content_length"}')
                    return
                if length < 0:
                    self._send_bytes(400, "application/json", b'{"ok":false,"error":"invalid_content_length"}')
                    return
                if length > MAX_HOST_MESSAGE:
                    self._send_bytes(413, "application/json", b'{"ok":false,"error":"payload_too_large"}')
                    return
                raw = self.rfile.read(length) if length > 0 else b"{}"
                try:
                    req = json.loads(raw.decode("utf-8"))
                    if not isinstance(req, dict):
                        raise ValueError("JSON body must be an object")
                    method = str(req.get("name", ""))
                    args = req.get("args") or []
                    if not isinstance(args, list):
                        args = [args]
                    res = parent.window._dispatch_ipc(method, args)
                    body = json.dumps(
                        {"ok": True, "v": res},
                        ensure_ascii=False,
                        default=lambda o: str(o) if not isinstance(o, (dict, list, str, int, float, bool, type(None))) else o,
                    ).encode("utf-8")
                    self._send_bytes(200, "application/json", body)
                except Exception as exc:
                    body = json.dumps({"ok": False, "e": str(exc)}, ensure_ascii=False).encode("utf-8")
                    self._send_bytes(500, "application/json", body)

        self._httpd = _FastThreadingHTTPServer((host, int(port)), _Handler)
        self._httpd.daemon_threads = True
        self.port = int(self._httpd.server_address[1])
        self._thread: threading.Thread | None = None

    @property
    def url(self) -> str:
        return f"http://{self.host}:{self.port}/"

    def start(self, open_browser: bool = False, block: bool = True) -> BrowserHostServer:
        self.window._attach_hosted_session(self.session)
        if block:
            if open_browser:
                threading.Timer(0.25, lambda: webbrowser.open(self.url)).start()
            try:
                self._httpd.serve_forever(poll_interval=0.25)
            except KeyboardInterrupt:
                self.stop()
        else:
            self._thread = threading.Thread(target=self._httpd.serve_forever, kwargs={"poll_interval": 0.25}, daemon=True)
            self._thread.start()
            if open_browser:
                webbrowser.open(self.url)
        return self

    def stop(self) -> None:
        self._stop_event.set()
        self.session.close()
        try:
            if hasattr(self.window, "_handle_close"):
                self.window._handle_close()
        except Exception:
            pass
        try:
            self._httpd.shutdown()
            self._httpd.server_close()
        except Exception:
            pass
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)


def create_hosted_hub(max_open: int = 6) -> HostedHub:
    """Create a `HostedHub` managing up to `max_open` concurrent browser-hosted sessions."""
    return HostedHub(max_open=max_open)


def hosted_page(window_or_html: Any, base_url: str = "") -> str:
    """Return a hosted HTML document for a `SimpleWindow`, session, or raw HTML payload."""
    if hasattr(window_or_html, "generate_html"):
        return str(window_or_html.generate_html(hosted_mode=True))
    raw = getattr(window_or_html, "html", None)
    html_str = str(raw if raw is not None else window_or_html)
    safe_base = json.dumps(str(base_url), ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e")
    script = f'<script>window.__SG_BASE_URL={safe_base};</script>'
    if "<head>" in html_str:
        return html_str.replace("<head>", f"<head>{script}", 1)
    if "<html>" in html_str:
        return html_str.replace("<html>", f"<html><head>{script}</head>", 1)
    return f"<!DOCTYPE html><html><head>{script}</head><body>{html_str}</body></html>"

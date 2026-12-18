"""Browser-Hosted HTTP + SSE runtime (`HostedSession`, `HostedHub`, `BrowserHostServer`)."""

from __future__ import annotations

import json
import os
import queue
import threading
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import socketserver
from typing import Any, Callable

MAX_HOST_MESSAGE: int = 8 * 1024 * 1024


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
        win = factory()
        win._attach_hosted_session(session)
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
        self.session = HostedSession(window.get_app_id())
        self._stop_event = threading.Event()

        parent = self

        class _Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
                return

            def _send_bytes(self, status: int, content_type: str, body: bytes) -> None:
                self.send_response(status)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self) -> None:  # noqa: N802
                parsed = urllib.parse.urlparse(self.path)
                if parsed.path == "/__sg_health":
                    self._send_bytes(200, "application/json", b'{"ok":true}')
                    return
                if parsed.path == "/__sg_events":
                    self.send_response(200)
                    self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                    self.send_header("Cache-Control", "no-cache")
                    self.send_header("Connection", "keep-alive")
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
                if qs.get("demo", [""])[0] in ("1", "true"):
                    os.environ["SCREENSHOT_MODE"] = "1"
                theme_override = qs.get("theme", [""])[0]
                if theme_override:
                    parent.window.set_theme(theme_override, persist=False)
                html_str = parent.window.generate_html(hosted_mode=True)
                self._send_bytes(200, "text/html; charset=utf-8", html_str.encode("utf-8"))

            def do_POST(self) -> None:  # noqa: N802
                parsed = urllib.parse.urlparse(self.path)
                if parsed.path != "/__sg_rpc":
                    self._send_bytes(404, "application/json", b'{"error":"not_found"}')
                    return
                length = int(self.headers.get("Content-Length", "0") or 0)
                raw = self.rfile.read(length) if length > 0 else b"{}"
                try:
                    req = json.loads(raw.decode("utf-8"))
                    method = str(req.get("name", ""))
                    args = req.get("args") or []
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
    script = f'<script>window.__SG_BASE_URL={json.dumps(str(base_url))};</script>'
    if "<head>" in html_str:
        return html_str.replace("<head>", f"<head>{script}", 1)
    if "<html>" in html_str:
        return html_str.replace("<html>", f"<html><head>{script}</head>", 1)
    return f"<!DOCTYPE html><html><head>{script}</head><body>{html_str}</body></html>"

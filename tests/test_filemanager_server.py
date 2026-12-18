"""HTTP/WebSocket server, security guards, PTY terminal, CLI, and SCREENSHOT_MODE redaction tests."""
from __future__ import annotations

import base64
import hashlib
import json
import os
import socket
import struct
import urllib.error
import urllib.request
from pathlib import Path

from py_simplegui.filemanager import (
    API_OPERATIONS_MAP,
    create_context,
    run_file_manager_cli,
    start_file_manager_server,
)


def _http_req(url: str, *, method: str = "GET", headers: dict[str, str] | None = None, body: bytes | None = None):
    req = urllib.request.Request(url, data=body, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, dict(resp.headers), resp.read()
    except urllib.error.HTTPError as err:
        return err.code, dict(err.headers), err.read()


def test_server_security_csp_raw_range_and_upload(tmp_path):
    home = tmp_path / "home"
    docs = home / "Docs"
    docs.mkdir(parents=True)
    media = docs / "sample.mp3"
    media.write_bytes(b"0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ")

    ctx = create_context(home=str(home), data_dir=str(tmp_path / "data"))
    srv = start_file_manager_server(port=0, context=ctx, start_path=str(docs))
    try:
        base = srv.url.rstrip("/")

        # 1. GET / injects token, nonce CSP, and start path
        st, hdrs, body = _http_req(f"{base}/")
        assert st == 200
        html = body.decode("utf-8")
        assert srv.token in html
        assert "Content-Security-Policy" in hdrs and "script-src 'self'" in hdrs["Content-Security-Policy"]

        # 2. Missing X-Fm-Token -> 401
        st, _, _ = _http_req(
            f"{base}/api/places",
            method="POST",
            headers={"Content-Type": "application/json"},
            body=b"{}",
        )
        assert st == 401

        # 3. Cross-origin Origin header -> 403
        st, _, _ = _http_req(
            f"{base}/api/places",
            method="POST",
            headers={
                "Content-Type": "application/json",
                "X-Fm-Token": srv.token,
                "Origin": "http://evil.example.com",
            },
            body=b"{}",
        )
        assert st == 403

        # 4. Valid POST /api/list
        st, _, raw = _http_req(
            f"{base}/api/list",
            method="POST",
            headers={"Content-Type": "application/json", "X-Fm-Token": srv.token},
            body=json.dumps({"path": str(docs)}).encode("utf-8"),
        )
        assert st == 200
        assert json.loads(raw)["total"] == 1

        # 5. Embedded app on alternate loopback origin (localhost) works & primary origin refuses it
        st_primary, _, _ = _http_req(f"{base}/app/calc/index.html")
        assert st_primary == 404
        st_alt, _, emb_body = _http_req(f"http://localhost:{srv.port}/app/calc/index.html")
        assert st_alt == 200
        assert b"codecaine-game-master-fx-script" in emb_body

        # 6. /api/raw 206 Partial Content Range streaming
        st_rng, rng_hdrs, rng_bytes = _http_req(
            f"{base}/api/raw?token={srv.token}&path={str(media)}",
            headers={"Range": "bytes=4-13"},
        )
        assert st_rng == 206
        assert rng_bytes == b"456789ABCD"
        assert rng_hdrs.get("Content-Range") == f"bytes 4-13/{media.stat().st_size}"

        # 7. Upload-drop writes file atomically without overwriting
        st_up, _, up_json = _http_req(
            f"{base}/api/upload-drop",
            method="POST",
            headers={
                "X-Fm-Token": srv.token,
                "X-Fm-Dir": str(docs),
                "X-Fm-Name": "dropped.txt",
            },
            body=b"drag-drop-content",
        )
        assert st_up == 200
        up_data = json.loads(up_json)
        assert Path(up_data["path"]).read_bytes() == b"drag-drop-content"

        # 8. Trashed previewable files cannot be read directly via /api/raw
        tr = API_OPERATIONS_MAP["trash"](ctx, {"paths": [str(media)]})
        tid = tr["results"][0]["value"]["id"]
        trashed_path = os.path.join(ctx.trash_root, "items", tid, "sample.mp3")
        st_tr, _, _ = _http_req(f"{base}/api/raw?token={srv.token}&path={trashed_path}")
        assert st_tr == 403
    finally:
        srv.stop()


def test_pty_terminal_websocket(tmp_path):
    home = tmp_path / "home"
    home.mkdir(parents=True)
    ctx = create_context(home=str(home), data_dir=str(tmp_path / "data"))
    srv = start_file_manager_server(port=0, context=ctx)
    try:
        key = base64.b64encode(os.urandom(16)).decode("ascii")
        sock = socket.create_connection(("127.0.0.1", srv.port), timeout=5)
        try:
            req = (
                f"GET /api/terminal?token={srv.token}&path={str(home)}&cols=80&rows=24 HTTP/1.1\r\n"
                f"Host: 127.0.0.1:{srv.port}\r\n"
                f"Origin: http://127.0.0.1:{srv.port}\r\n"
                "Upgrade: websocket\r\n"
                "Connection: Upgrade\r\n"
                f"Sec-WebSocket-Key: {key}\r\n"
                "Sec-WebSocket-Version: 13\r\n\r\n"
            )
            sock.sendall(req.encode("ascii"))
            resp = b""
            while b"\r\n\r\n" not in resp:
                resp += sock.recv(4096)
            assert b"101 Switching Protocols" in resp

            # Send masked client text frame running `echo PTY_OK_TOKEN`
            msg = json.dumps({"type": "input", "data": "echo PTY_OK_TOKEN\n"}).encode("utf-8")
            mask = os.urandom(4)
            masked = bytes(msg[i] ^ mask[i % 4] for i in range(len(msg)))
            frame = bytes([0x81, 0x80 | len(msg)]) + mask + masked
            sock.sendall(frame)

            collected = ""
            for _ in range(25):
                b1, b2 = sock.recv(2)
                ln = b2 & 0x7F
                if ln == 126:
                    ln = struct.unpack("!H", sock.recv(2))[0]
                payload = b""
                while len(payload) < ln:
                    payload += sock.recv(ln - len(payload))
                try:
                    ev = json.loads(payload.decode("utf-8"))
                    if ev.get("type") == "output":
                        collected += ev.get("data", "")
                        if "PTY_OK_TOKEN" in collected:
                            break
                except Exception:
                    pass
            assert "PTY_OK_TOKEN" in collected
        finally:
            sock.close()
    finally:
        srv.stop()


def test_cli_and_screenshot_redaction(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir(parents=True)
    sample = home / "demo.txt"
    sample.write_text("cli-data", encoding="utf-8")

    out_lines: list[str] = []
    rc = run_file_manager_cli(
        ["--home", str(home), "--data-dir", str(tmp_path / "data"), "hash", str(sample), "--json"],
        stdout=out_lines.append,
    )
    assert rc == 0
    digest = json.loads("\n".join(out_lines))["sha256"]
    assert digest == hashlib.sha256(b"cli-data").hexdigest()

    monkeypatch.setenv("SCREENSHOT_MODE", "1")
    ctx = create_context(home="/tmp/demo", data_dir=str(tmp_path / "shot_data"))
    tasks = API_OPERATIONS_MAP["tasks/list"](ctx, {})
    sysinfo = API_OPERATIONS_MAP["sysinfo/overview"](ctx, {})
    myip = API_OPERATIONS_MAP["ip/myip"](ctx, {})
    dump = json.dumps({"tasks": tasks, "sysinfo": sysinfo, "myip": myip})
    real_user = os.environ.get("USER") or ""
    if real_user and real_user != "demo":
        assert real_user not in dump
    assert socket.gethostname() not in dump
    assert str(Path.home()) not in dump


def test_studio_bridge_exposes_non_mangled_clipboard():
    from py_simplegui.filemanager.fm_studio import _FmJsBridge

    bridge = _FmJsBridge(lambda: None, lambda: None, lambda: None, "/tmp/demo_data")
    assert hasattr(bridge, "clipboard_write")
    assert hasattr(bridge, "clipboard_read")
    assert hasattr(bridge, "toggleNativeFullscreen")
    assert hasattr(bridge, "closeApp")

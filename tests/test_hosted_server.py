"""Integration tests for BrowserHostServer (HTTP + SSE + JSON RPC + security guards)."""

from __future__ import annotations

import json
import urllib.error
import urllib.request

from py_simplegui import create_window


def test_hosted_server_html_rpc_and_sse() -> None:
    win = create_window("Hosted Integration Test", 720, 480, theme="apple_dark", auto_save_state=False)
    win.add_text_input("Name", "Ada").id("txt_name")
    win.add_label("lbl_out", "Waiting")
    win.add_button("btn_go", "Go", lambda w: w.set_text("lbl_out", f"Hi {w.get_text('txt_name')}"))

    server = win.serve(host="127.0.0.1", port=0, open_browser=False, block=False)
    try:
        # 1. Health check
        with urllib.request.urlopen(f"{server.url}__sg_health", timeout=3) as resp:
            assert resp.status == 200
            assert json.loads(resp.read().decode("utf-8")) == {"ok": True}

        # 2. HTML page with ?demo=1 embeds session token
        with urllib.request.urlopen(f"{server.url}?demo=1", timeout=3) as resp:
            html_body = resp.read().decode("utf-8")
            assert resp.status == 200
            assert "Hosted Integration Test" in html_body
            assert "var IS_HOSTED = true;" in html_body
            assert server.token in html_body

        # 3. Authorized RPC change + click
        auth_headers = {
            "Content-Type": "application/json",
            "X-SG-Token": server.token,
        }
        req1 = urllib.request.Request(
            f"{server.url}__sg_rpc",
            data=json.dumps({"name": "handleControlEventIPC", "args": ["txt_name", "change", "Grace"]}).encode("utf-8"),
            headers=auth_headers,
            method="POST",
        )
        with urllib.request.urlopen(req1, timeout=3) as resp:
            assert resp.status == 200

        req2 = urllib.request.Request(
            f"{server.url}__sg_rpc",
            data=json.dumps({"name": "handleControlEventIPC", "args": ["btn_go", "click", "Go"]}).encode("utf-8"),
            headers=auth_headers,
            method="POST",
        )
        with urllib.request.urlopen(req2, timeout=3) as resp:
            assert resp.status == 200

        assert win.get_text("lbl_out") == "Hi Grace"

        # 4. Authorized SSE stream headers & initial comment
        with urllib.request.urlopen(f"{server.url}__sg_events?token={server.token}", timeout=3) as resp:
            assert resp.status == 200
            assert "text/event-stream" in resp.headers.get("Content-Type", "")
            first_line = resp.readline().decode("utf-8")
            assert ": connected" in first_line

        # 5. Unauthorized / invalid requests rejected
        bad_token_req = urllib.request.Request(
            f"{server.url}__sg_rpc",
            data=json.dumps({"name": "handleControlEventIPC", "args": ["txt_name", "change", "Mallory"]}).encode("utf-8"),
            headers={"Content-Type": "application/json", "X-SG-Token": "wrong-token"},
            method="POST",
        )
        try:
            urllib.request.urlopen(bad_token_req, timeout=3)
            raise AssertionError("Expected 401 for invalid token")
        except urllib.error.HTTPError as err:
            assert err.code == 401

        bad_origin_req = urllib.request.Request(
            f"{server.url}__sg_rpc",
            data=b"{}",
            headers={**auth_headers, "Origin": "https://evil.example"},
            method="POST",
        )
        try:
            urllib.request.urlopen(bad_origin_req, timeout=3)
            raise AssertionError("Expected 403 for cross-origin POST")
        except urllib.error.HTTPError as err:
            assert err.code == 403

        bad_ctype_req = urllib.request.Request(
            f"{server.url}__sg_rpc",
            data=b"{}",
            headers={"Content-Type": "text/plain", "X-SG-Token": server.token},
            method="POST",
        )
        try:
            urllib.request.urlopen(bad_ctype_req, timeout=3)
            raise AssertionError("Expected 415 for non-JSON Content-Type")
        except urllib.error.HTTPError as err:
            assert err.code == 415

        try:
            urllib.request.urlopen(f"{server.url}__sg_events?token=wrong", timeout=3)
            raise AssertionError("Expected 401 for invalid SSE token")
        except urllib.error.HTTPError as err:
            assert err.code == 401
    finally:
        server.stop()


def test_show_falls_back_to_browser_when_pywebview_missing(monkeypatch) -> None:
    import builtins

    win = create_window("Fallback Test", 640, 400, auto_save_state=False)
    called: list[tuple[bool, bool]] = []
    monkeypatch.setattr(win, "serve", lambda *, open_browser=False, block=True, **_kw: called.append((open_browser, block)))

    real_import = builtins.__import__

    def _fake_import(name: str, *args, **kwargs):
        if name == "webview":
            raise ModuleNotFoundError("No module named 'webview'")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", _fake_import)
    monkeypatch.delenv("SIMPLEGUI_BACKEND", raising=False)

    win.show()
    assert called == [(True, True)]

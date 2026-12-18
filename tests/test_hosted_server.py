"""Integration tests for BrowserHostServer (HTTP + SSE + JSON RPC)."""

from __future__ import annotations

import json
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

        # 2. HTML page with ?demo=1
        with urllib.request.urlopen(f"{server.url}?demo=1", timeout=3) as resp:
            html_body = resp.read().decode("utf-8")
            assert resp.status == 200
            assert "Hosted Integration Test" in html_body
            assert "var IS_HOSTED = true;" in html_body

        # 3. RPC change + click
        req1 = urllib.request.Request(
            f"{server.url}__sg_rpc",
            data=json.dumps({"name": "handleControlEventIPC", "args": ["txt_name", "change", "Grace"]}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req1, timeout=3) as resp:
            assert resp.status == 200

        req2 = urllib.request.Request(
            f"{server.url}__sg_rpc",
            data=json.dumps({"name": "handleControlEventIPC", "args": ["btn_go", "click", "Go"]}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req2, timeout=3) as resp:
            assert resp.status == 200

        assert win.get_text("lbl_out") == "Hi Grace"

        # 4. SSE stream headers & initial comment
        with urllib.request.urlopen(f"{server.url}__sg_events", timeout=3) as resp:
            assert resp.status == 200
            assert "text/event-stream" in resp.headers.get("Content-Type", "")
            first_line = resp.readline().decode("utf-8")
            assert ": connected" in first_line
    finally:
        server.stop()

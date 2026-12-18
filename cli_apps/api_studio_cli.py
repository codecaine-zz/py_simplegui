#!/usr/bin/env python3
"""Interactive REST API Client & Request Builder CLI."""

from __future__ import annotations

import sys
from pathlib import Path

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from py_simplegui.simplecli import SimpleCLI, Stdlib


def _parse_header(raw_header: str) -> dict[str, str] | None:
    if not raw_header or ":" not in raw_header:
        return None
    key, val = raw_header.split(":", 1)
    return {key.strip(): val.strip()}


def _send_api_request(
    app: SimpleCLI,
    method: str,
    url: str,
    body: str = "",
    headers: dict[str, str] | None = None,
) -> bool:
    app.info(f"Sending {method} {url}...")
    app.resetTimer()

    try:
        res = Stdlib.httpRequest(method, url, body or None, headers)
        elapsed = app.elapsedMs()
        status_color = (
            app.green(f"HTTP {res.status_code}")
            if 200 <= res.status_code < 300
            else app.yellow(f"HTTP {res.status_code}")
        )
        app.printKv(
            {
                "Status": status_color,
                "Latency": f"{elapsed} ms",
                "Body Size": f"{len(res.body)} bytes",
            }
        )
        preview = res.body[:1000] + ("... [truncated]" if len(res.body) > 1000 else "")
        app.panel("Response Body", preview)
        return True
    except Exception as exc:
        app.error(f"HTTP Request failed: {exc}")
        return False


def _run_interactive(app: SimpleCLI, headers: dict[str, str] | None = None) -> None:
    app.panel("REST API Studio REPL", "Build and execute HTTP requests interactively.")
    methods = ["GET", "POST", "PUT", "DELETE", "HEAD"]
    while True:
        idx = app.select("HTTP Method:", methods)
        method = methods[idx] if 0 <= idx < len(methods) else "GET"
        url = app.prompt("Request URL", "https://httpbin.org/get")
        body = ""
        if method in ("POST", "PUT", "PATCH"):
            body = app.prompt("Request JSON Body", '{"test": true}')
        _send_api_request(app, method, url, body, headers)
        if not sys.stdin.isatty():
            break
        if not app.confirm("Send another request?", True):
            break


def main(argv: list[str] | None = None) -> int:
    app = SimpleCLI.newApp("apistudio-cli", "1.0.0").setDescription(
        "Interactive REST API Client & Request Builder CLI"
    )
    app.addFlagString("url", "u", "https://httpbin.org/get", "Target REST API endpoint URL")
    app.addFlagString("method", "m", "GET", "HTTP Request Method (GET, POST, PUT, DELETE, PATCH, HEAD)")
    app.addFlagString("body", "b", "", "Request payload / JSON body string")
    app.addFlagString("header", "H", "", "Custom HTTP header")
    app.addFlagBool("interactive", "x", False, "Launch interactive REST API studio REPL")

    if not app.parseCli(argv):
        return 0

    app.banner("API Studio CLI", "v1.0.0 - REST API Client & Request Builder")

    headers = _parse_header(app.getFlagString("header"))
    if app.getFlagBool("interactive"):
        _run_interactive(app, headers)
        return 0

    url = app.getFlagString("url")
    method = app.getFlagString("method").upper()
    body = app.getFlagString("body")
    ok = _send_api_request(app, method, url, body, headers)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

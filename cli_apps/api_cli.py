#!/usr/bin/env python3
"""API Studio Pro CLI -- Native HTTP/REST Client & Benchmark Runner."""

from __future__ import annotations

import concurrent.futures
import json
import shlex
import sys
import time
import urllib.parse
from pathlib import Path
from typing import Any

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from py_simplegui.simplecli import AlertKind, Ansi, SimpleCLI, Stdlib, Sys as ScliSys, TaskStatus


def _build_app() -> SimpleCLI:
    app = SimpleCLI.newApp("api-cli", "1.0.0").setDescription(
        "Native HTTP/REST Client, cURL Generator & Concurrency Benchmarker"
    )
    app.addFlagString("url", "u", "https://jsonplaceholder.typicode.com/posts/1", "Target API endpoint URL")
    app.addFlagString("method", "m", "GET", "HTTP method: GET, POST, PUT, DELETE, PATCH, HEAD, OPTIONS")
    app.addFlagString("body", "b", "", "JSON or raw text request payload")
    app.addFlagString("header", "H", "", 'Custom HTTP header (format: "Key: Value")')
    app.addFlagString("token", "t", "", "Bearer token for Authorization header")
    app.addFlagInt("bench", "B", 0, "Run concurrency benchmark with N requests (e.g. 10)")
    app.addFlagBool("curl", "c", False, "Print executable cURL command instead of sending request")
    app.addFlagBool("json", "j", False, "Output response payload only as formatted JSON")
    return app


def _send_request(app: SimpleCLI, method: str, url: str, headers: dict[str, str], body: str, json_only: bool) -> int:
    start = time.perf_counter()
    try:
        payload = body if method in ("POST", "PUT", "PATCH") and body else None
        res = Stdlib.httpRequest(method, url, body=payload, headers=headers)
        elapsed = f"{(time.perf_counter() - start) * 1000.0:.2f}"
        text = res.body

        if json_only:
            try:
                print(json.dumps(json.loads(text), indent=2))
            except Exception:
                print(text)
            return 0

        status_badge = (
            app.green(f"HTTP {res.status_code} {res.status_text}")
            if res.ok
            else app.red(f"HTTP {res.status_code} {res.status_text}")
        )
        app.printKv(
            {
                "Endpoint": f"{method} {url}",
                "Status": status_badge,
                "Latency": f"{elapsed}ms",
                "Size": f"{len(text)} bytes",
            }
        )

        print("\n--- Response Body ---")
        try:
            print(json.dumps(json.loads(text), indent=2)[:2000])
        except Exception:
            print(text[:2000])
        return 0
    except Exception as err:
        app.error(f"HTTP request failed: {err}")
        return 1


def _run_benchmark(app: SimpleCLI, method: str, url: str, headers: dict[str, str], count: int) -> int:
    app.info(f"Benchmarking {count} concurrent requests to {url}...")
    timings: list[float] = []
    successful = 0

    def _one(_idx: int) -> tuple[float, bool]:
        s = time.perf_counter()
        try:
            res = Stdlib.httpRequest(method, url, headers=headers)
            return ((time.perf_counter() - s) * 1000.0, bool(res.ok))
        except Exception:
            return ((time.perf_counter() - s) * 1000.0, False)

    workers = max(1, min(count, 32))
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        for dur, ok in pool.map(_one, range(count)):
            timings.append(dur)
            if ok:
                successful += 1

    timings.sort()
    min_ms = f"{(timings[0] if timings else 0.0):.2f}"
    max_ms = f"{(timings[-1] if timings else 0.0):.2f}"
    avg_ms = f"{(sum(timings) / (len(timings) or 1)):.2f}"
    p95_idx = min(len(timings) - 1, int(len(timings) * 0.95)) if timings else 0
    p95_ms = f"{(timings[p95_idx] if timings else 0.0):.2f}"

    app.success(f"Completed {count} requests ({successful} successful):")
    app.table(
        ["Requests", "Min Latency", "Avg Latency", "p95 Latency", "Max Latency"],
        [[str(count), f"{min_ms}ms", f"{avg_ms}ms", f"{p95_ms}ms", f"{max_ms}ms"]],
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    app = _build_app()
    if not app.parseCli(argv):
        return 0

    url = app.getFlagString("url")
    method = app.getFlagString("method").upper()
    body = app.getFlagString("body")
    token = app.getFlagString("token")
    custom_header = app.getFlagString("header")
    bench_count = min(1000, max(0, app.getFlagInt("bench")))
    print_curl = app.getFlagBool("curl")
    json_only = app.getFlagBool("json")

    parsed_u = urllib.parse.urlparse(str(url or "").strip())
    if parsed_u.scheme.lower() not in ("http", "https") or not parsed_u.hostname:
        app.error("URL must be an http:// or https:// address")
        return 1

    headers: dict[str, str] = {}
    if token:
        headers["Authorization"] = f"Bearer {token.replace(chr(13), '').replace(chr(10), '')}"
    if method in ("POST", "PUT", "PATCH") and "Content-Type" not in headers:
        headers["Content-Type"] = "application/json"
    if custom_header and ":" in custom_header:
        k, v = custom_header.split(":", 1)
        clean_k = k.replace("\r", "").replace("\n", "").strip()
        clean_v = v.replace("\r", "").replace("\n", "").strip()
        if clean_k:
            headers[clean_k] = clean_v

    if print_curl:
        h_args = " ".join(f"-H {shlex.quote(f'{k}: {v}')}" for k, v in headers.items())
        d_arg = f"-d {shlex.quote(body)}" if body else ""
        cmd_parts = [f"curl -X {shlex.quote(method)} {shlex.quote(url)}"]
        if h_args:
            cmd_parts.append(h_args)
        if d_arg:
            cmd_parts.append(d_arg)
        print(" ".join(cmd_parts).strip())
        return 0

    if not json_only:
        app.banner("API Studio Pro CLI", "v1.0.0 - Native HTTP/REST Client")

    if bench_count > 0:
        return _run_benchmark(app, method, url, headers, bench_count)
    return _send_request(app, method, url, headers, body, json_only)


if __name__ == "__main__":
    raise SystemExit(main())
